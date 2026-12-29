#!/usr/bin/env python3
"""Run-level view (ADR-003) for the patterns of a route list, from the Mansueto parquets or the raw day CSVs.

TODO.md Phase 1 "Run-level view for routes 8, 65, & 66". The parquet build reads the pid list the EDA notebook committed
(notebooks/routes_8_65_66_pids.json) and calls cta.views.run_level_from_mansueto_with_qa. The raw build always takes
routes 8, 65 and 66 whole, by route not by pid, and calls cta.views.run_level_from_raw_service_days one service day at a
time (specs/raw-ping-rebuild.md, ADR-025). Both write parquet plus QA tables as CSV under --out-dir:

  source=mansueto/pid=<pid>/year=<YYYY>.parquet   the view, one file per pid and year of the run's first arrival
  qa_mansueto.csv                                 pid, year, stage, rows_in, rows_out, reason, count
  mansueto_rows_by_month.csv                      rows per pid and month for every local parquet, with in_view
  detour_stop_arrivals.csv                        arrivals at stops added to a changed pattern, before today's geometry
  source=mansueto_raw/<service day>.parquet       the view, one file per service day (04:00 to 04:00 Chicago)
  qa_mansueto_raw.csv                             day, stage, rows_in, rows_out, reason, count (missing days included)
  unreported_sections.csv                         cta.raw_service_day.SECTION_COLUMNS, every day of the run

A service day needs its own file and the next day's. When the next day is in the declared coverage of mansueto_raw
(cta.calendar) and has no file, the build stops with FileNotFoundError naming it, before writing the day.

Nothing is dropped or flagged here beyond what the adapters do: arrivals at detour stops the bus was not
serving stay in the view and are only counted (a flag is a schema change, for the stop-level spec).

--write-validity (with --source mansueto) skips the build. It finds the stops added to a changed pattern in the view under
--out-dir, measures against raw pings the first geometry period in which each is passed, and writes
notebooks/routes_8_65_66_stop_validity.json (specs/stop-validity-measurement.md). The view must be built without windows.

Examples:
  python scripts/route_run_level.py --source mansueto --fetch
  python scripts/route_run_level.py --source mansueto --write-validity --fetch
  python scripts/route_run_level.py --source mansueto_raw --fetch
  python scripts/route_run_level.py --source mansueto_raw --start 2026-09-15 --end 2026-09-15

--fetch downloads what is missing (about 2 GB of parquet; about 40 MB per raw day, cut to routes 8, 65 and 66 in
--raw-cuts-dir and the full file removed; one getpatterns call per uncached pid for the parquet build, which needs
CTA_API_KEY in .env). Without it the script reads local caches only. --raw-dir is the folder of full day files that
--write-validity reads: a full file and a cut of one day in one folder make cta.mansueto_raw.day_file raise. The archive is not
a source here yet (TODO.md Foundation, "Archive adapter reads the v2 manifest").
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import duckdb  # noqa: E402
import pandas as pd  # noqa: E402

from cta import bustracker, calendar, gtfs, mansueto, mansueto_raw, raw_service_day, stop_validity, views  # noqa: E402
from cta.qa import QA_COLUMNS, stage_totals  # noqa: E402
from cta.stop_validity import EPOCH_SLACK_DAYS, today_geometry_first_day  # noqa: E402,F401  (moved; specs/stop-validity-measurement.md)

DEFAULT_PIDS_FILE = REPO_ROOT / "notebooks" / "routes_8_65_66_pids.json"
DEFAULT_OUT_DIR = REPO_ROOT / "data" / "route_run_level"
DEFAULT_PARQUET_DIR = REPO_ROOT / "data" / "mansueto"
DEFAULT_RAW_DIR = REPO_ROOT / "data" / "mansueto_raw"  # full day files, read by --write-validity
DEFAULT_RAW_CUTS_DIR = REPO_ROOT / "data" / "mansueto_raw_routes_8_65_66"  # route cuts the raw build reads
RAW_ROUTES = ("8", "65", "66")  # always all three: a run for fewer would replace whole-day files and drop the others (specs/raw-ping-rebuild.md)

REASON_MISSING_DAY_FILE = calendar.REASON_MISSING_DAY_FILE
REASON_STOP_BEFORE_VALID_FROM = "stop_before_valid_from"  # the adapter's window reason (specs/mansueto-stop-validity.md); a view that has it is windowed

MANSUETO_QA_COLUMNS = ["pid", "year"] + QA_COLUMNS
ROWS_BY_MONTH_COLUMNS = ["pid", "month", "rows", "in_view"]
DETOUR_COLUMNS = ["pid", "first_day_today_geometry", "added_stops", "arrivals_before_today_geometry", "rows_in_period", "share_pct"]
CANDIDATE_COLUMNS = ["route", "direction", "stop_id", "from_pid", "first_arrival_day"]


# --- pid list -------------------------------------------------------------------------------------


def load_pid_file(path: Path) -> dict:
    return json.loads(Path(path).read_text())


def pids_where(pid_file: dict, flag: str) -> list[str]:
    """Pids of the committed list whose record has ``flag`` true (``usable_mansueto``, ``getpatterns_ok``)."""
    return [str(r["pid"]) for r in pid_file["pids"] if r.get(flag)]


def retired_parquet_pids(pid_file: dict) -> list[str]:
    """Pids with a published parquet that getpatterns no longer serves: their rows cannot enter the view."""
    return [str(r["pid"]) for r in pid_file["pids"] if r.get("parquet_http_status") == 200 and not r.get("getpatterns_ok")]


def day_range(start: str, end: str) -> list[str]:
    a, b = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    return [(a + dt.timedelta(days=i)).isoformat() for i in range((b - a).days + 1)]


# --- Mansueto parquet -----------------------------------------------------------------------------


def split_by_run_year(files: list[Path], pid: str, dest: Path) -> dict[str, Path]:
    """Copy the rows of ``pid`` into one directory per year of the run's first arrival; returns {year: dir}.

    Runs stay whole (a run that crosses New Year is in the year it started), so cleaning the pieces drops
    exactly what cleaning the whole file would. Rows of a run with no usable time go under year "none".
    """
    con = duckdb.connect()
    try:
        con.execute(
            f"""COPY (
                    SELECT * EXCLUDE (first_time), COALESCE(CAST(year(first_time) AS VARCHAR), 'none') AS run_year
                    FROM (SELECT *, min(bus_stop_time) OVER (PARTITION BY unique_trip_vehicle_day) AS first_time
                          FROM read_parquet(?) WHERE {mansueto._str_sql('pid')} = ?)
                ) TO '{dest}' (FORMAT parquet, PARTITION_BY (run_year))""",
            [[str(f) for f in files], str(pid)],
        )
    finally:
        con.close()
    return {p.name.split("=", 1)[1]: p for p in sorted(Path(dest).glob("run_year=*")) if p.is_dir()}


def build_mansueto(
    pids: list[str], *, parquet_dir: Path, pattern_stops: pd.DataFrame, out_dir: Path, stop_validity: pd.DataFrame | None = None
) -> pd.DataFrame:
    """Write the view per pid and year under ``out_dir/source=mansueto`` and return the QA table (pid, year, stage rows).

    ``stop_validity`` is passed to the view: ``None`` applies the committed windows and dropped run, an empty frame none.
    """
    target = Path(out_dir) / f"source={views.SOURCE_MANSUETO}"
    qas = []
    for pid in pids:
        pid_dir = target / f"pid={pid}"
        if pid_dir.exists():
            shutil.rmtree(pid_dir)
        pid_dir.mkdir(parents=True)
        stops = pattern_stops[pattern_stops["pid"] == pid]
        with tempfile.TemporaryDirectory(dir=target) as tmp:
            pieces = split_by_run_year(mansueto.parquet_files_for_pid(parquet_dir, pid), pid, Path(tmp) / "cut")
            for year, piece in pieces.items():
                view, qa = views.run_level_from_mansueto_with_qa([pid], parquet_dir=piece, pattern_stops=stops, stop_validity=stop_validity)
                qa.insert(1, "year", year)
                qas.append(qa)
                if len(view):
                    view.to_parquet(pid_dir / f"year={year}.parquet", index=False)
        done = pd.concat([q for q in qas if (q["pid"] == pid).any()])
        kept = int(done.loc[done["stage"] == mansueto.STAGES[-1]].drop_duplicates(["year"])["rows_out"].sum())
        print(f"  pid {pid}: {kept:,} view rows over {len(pieces)} years", flush=True)
    if not qas:
        return pd.DataFrame(columns=MANSUETO_QA_COLUMNS)
    return pd.concat(qas, ignore_index=True)[MANSUETO_QA_COLUMNS]


def rows_by_month(pids: list[str], view_pids: list[str], parquet_dir: Path) -> pd.DataFrame:
    """Published rows per pid and calendar month (Chicago wall time), for every pid with a local parquet."""
    con = duckdb.connect()
    parts = []
    try:
        for pid in pids:
            path = mansueto.local_parquet_path(pid, parquet_dir)
            if not path.is_file():
                continue
            part = con.execute(
                "SELECT strftime(bus_stop_time, '%Y-%m') AS month, count(*) AS rows FROM read_parquet(?) GROUP BY 1 ORDER BY 1",
                [str(path)],
            ).df()
            part.insert(0, "pid", pid)
            parts.append(part)
    finally:
        con.close()
    if not parts:
        return pd.DataFrame(columns=ROWS_BY_MONTH_COLUMNS)
    out = pd.concat(parts, ignore_index=True)
    out["in_view"] = out["pid"].isin(view_pids)
    return out[ROWS_BY_MONTH_COLUMNS]


def detour_stop_arrivals(out_dir: Path, today_first_day: dict[str, str]) -> pd.DataFrame:
    """Count view rows at stops added to a changed pattern, dated before the pattern took today's geometry.

    A stop is "added" when its first service date is more than ``EPOCH_SLACK_DAYS`` after the pid's first.
    The period runs from the first added stop's first day to the day before ``today_first_day[pid]``.
    Nothing is dropped: the parquet has these arrivals although the bus was not serving the stops
    (docs/2026-11-13-routes-8-65-66-eda.md).
    """
    con = duckdb.connect()
    rows = []
    try:
        for pid, first_today in sorted(today_first_day.items()):
            files = sorted((Path(out_dir) / f"source={views.SOURCE_MANSUETO}" / f"pid={pid}").glob("year=*.parquet"))
            if not files:
                continue
            con.execute("CREATE OR REPLACE TEMP TABLE v AS SELECT stop_id, CAST(service_date AS DATE) AS d FROM read_parquet(?)", [[str(f) for f in files]])
            added, start = con.execute(
                f"""WITH s AS (SELECT stop_id, min(d) AS first_day FROM v GROUP BY 1)
                    SELECT count(*), min(first_day) FROM s
                    WHERE first_day > (SELECT min(d) FROM v) + INTERVAL {EPOCH_SLACK_DAYS} DAY"""
            ).fetchone()
            if not added:
                rows.append({"pid": pid, "first_day_today_geometry": first_today, "added_stops": 0,
                             "arrivals_before_today_geometry": 0, "rows_in_period": 0, "share_pct": 0.0})
                continue
            at_added, in_period = con.execute(
                f"""WITH s AS (SELECT stop_id, min(d) AS first_day FROM v GROUP BY 1),
                         a AS (SELECT stop_id FROM s WHERE first_day > (SELECT min(d) FROM v) + INTERVAL {EPOCH_SLACK_DAYS} DAY)
                    SELECT count(*) FILTER (WHERE stop_id IN (SELECT stop_id FROM a)), count(*)
                    FROM v WHERE d >= ? AND d < CAST(? AS DATE)""",
                [start, first_today],
            ).fetchone()
            rows.append({"pid": pid, "first_day_today_geometry": first_today, "added_stops": int(added),
                         "arrivals_before_today_geometry": int(at_added), "rows_in_period": int(in_period),
                         "share_pct": round(100 * at_added / max(in_period, 1), 2)})
    finally:
        con.close()
    return pd.DataFrame(rows, columns=DETOUR_COLUMNS)


def detour_candidates(out_dir: Path, pids: list[str]) -> pd.DataFrame:
    """The stops added to a changed pattern: first service date more than ``EPOCH_SLACK_DAYS`` after the pid's first.

    The rule of ``detour_stop_arrivals``, one row per such stop of each pid in ``pids`` that has view files under
    ``out_dir`` (``CANDIDATE_COLUMNS``; ``first_arrival_day`` is an ISO day), ordered by first day, then stop.
    """
    con = duckdb.connect()
    rows = []
    try:
        for pid in pids:
            files = sorted((Path(out_dir) / f"source={views.SOURCE_MANSUETO}" / f"pid={pid}").glob("year=*.parquet"))
            if not files:
                continue
            con.execute(
                "CREATE OR REPLACE TEMP TABLE v AS SELECT route, direction, stop_id, CAST(service_date AS DATE) AS d FROM read_parquet(?)",
                [[str(f) for f in files]],
            )
            found = con.execute(
                f"""WITH s AS (SELECT any_value(route) AS route, any_value(direction) AS direction, stop_id, min(d) AS first_day
                                FROM v GROUP BY stop_id)
                    SELECT route, direction, stop_id, strftime(first_day, '%Y-%m-%d') FROM s
                    WHERE first_day > (SELECT min(d) FROM v) + INTERVAL {EPOCH_SLACK_DAYS} DAY ORDER BY first_day, stop_id"""
            ).fetchall()
            rows += [
                {"route": str(r[0]), "direction": str(r[1]), "stop_id": str(r[2]), "from_pid": str(pid), "first_arrival_day": r[3]}
                for r in found
            ]
    finally:
        con.close()
    return pd.DataFrame(rows, columns=CANDIDATE_COLUMNS)


def check_unwindowed_view(out_dir: Path) -> None:
    """Raise ``ValueError`` unless ``out_dir`` holds a Mansueto view built without stop windows.

    Windows are measured on each stop's first arrival in the full history; a windowed view no longer shows it.
    """
    qa_path = Path(out_dir) / "qa_mansueto.csv"
    if not qa_path.is_file():
        raise ValueError(f"{qa_path} is missing: build the view first (python scripts/route_run_level.py --source mansueto)")
    reasons = pd.read_csv(qa_path, usecols=["reason"])["reason"]
    if (reasons == REASON_STOP_BEFORE_VALID_FROM).any():
        raise ValueError(
            f"{qa_path} has {REASON_STOP_BEFORE_VALID_FROM} rows: the view is windowed, so it no longer shows each stop's "
            "first arrival; rebuild it without windows (--no-validity) before measuring"
        )


def write_validity(
    *, pid_file: dict, out_dir: Path, raw_dir: Path, pattern_cache: Path | None, fetch: bool, path: Path | None = None
) -> pd.DataFrame:
    """Measure the stop windows (specs/stop-validity-measurement.md) and write the JSON; returns its rows.

    Candidates come from the unwindowed view under ``out_dir``, positions from the getpatterns cache, pings from the raw
    day CSV of each period's sample day. Stops and reports (``SystemExit``) when a candidate distance lies within
    ``MARGIN_FACTOR`` of the threshold on either side.
    """
    check_unwindowed_view(out_dir)
    pids = sorted(today_geometry_first_day(pid_file))
    periods = pd.concat([stop_validity.geometry_periods(pid_file, p) for p in pids], ignore_index=True)
    candidates = detour_candidates(out_dir, pids)
    stops = ensure_patterns(pids, pattern_cache, fetch)
    days = sorted(set(periods["sample_day"]))
    files = [mansueto_raw.fetch_day(d, raw_dir) if fetch else mansueto_raw.day_file(raw_dir, d) for d in days]
    pings = pd.concat([mansueto_raw.read_day(f, pids=pids) for f in files], ignore_index=True)

    pinned = stop_validity.MAX_STOP_PING_DISTANCE_FT
    distances = stop_validity.pattern_stop_distances(stops, pings, pids, stop_validity.REFERENCE_DAY)
    far = distances[distances["nearest_ping_ft"] > pinned]
    print(
        f"{len(distances)} stops of pids {pids} on {stop_validity.REFERENCE_DAY}: largest nearest ping "
        f"{distances['nearest_ping_ft'].max():.0f} ft; farther than the {pinned:.0f} ft threshold: "
        + (", ".join(f"{r.pid}/{r.stpid} {r.nearest_ping_ft:.0f} ft" for r in far.itertuples()) or "none")
    )
    names ={(str(r.pid), str(r.stpid)): r.stpnm for r in stops.itertuples()}
    candidates["stop_name"] = [names.get((p, s)) for p, s in zip(candidates["from_pid"], candidates["stop_id"])]
    rows = stop_validity.stop_validity_from_pings(candidates, stops, pings, periods, pinned)
    band = stop_validity.ambiguous_distances(rows, pinned)
    if len(band):
        print(band.to_string(index=False))
        factor = stop_validity.MARGIN_FACTOR
        raise SystemExit(
            f"{len(band)} candidate distances lie between {pinned / factor:.0f} and {pinned * factor:.0f} ft, within {factor}x of "
            "the threshold: stop and report rather than choose a side (specs/stop-validity-measurement.md, Thresholds)"
        )
    order = {(str(r.pid), str(r.stpid)): r.seq for r in stops.itertuples()}
    rows = rows.assign(_seq=[order[(p, s)] for p, s in zip(rows["from_pid"], rows["stop_id"])])
    rows = rows.sort_values(["from_pid", "_seq"]).drop(columns="_seq").reset_index(drop=True)
    stop_validity.write_validity_file(rows, path, max_ft=pinned)
    print(f"{len(rows)} candidate stops, {int(rows['valid_from'].notna().sum())} with a window")
    return rows


# --- Mansueto raw day CSVs ------------------------------------------------------------------------


def next_file_check(day: str, csv_dir: Path, fetch: bool, routes: list[str]) -> None:
    """Raise ``FileNotFoundError`` naming the next day when it is in the declared coverage of ``mansueto_raw`` and has no
    file in ``csv_dir`` (fetched first with ``fetch``). The view reads a missing next-day file as the end of the day, so
    2024-07-08 without its next file loses 2,014 of 51,745 arrivals (specs/raw-ping-rebuild.md Method 3)."""
    nxt = raw_service_day.next_day(day)
    if calendar._coverage_reason(views.SOURCE_MANSUETO_RAW, nxt):
        return  # a declared hole or past the edge (2026-07-28, 2026-10-28): the day ends with its own file
    try:
        if fetch:
            mansueto_raw.fetch_day_routes(nxt, csv_dir, routes)
        else:
            mansueto_raw.day_file(csv_dir, nxt)
    except FileNotFoundError as exc:
        raise FileNotFoundError(
            f"{day} needs the file of {nxt}, which is in the declared coverage of mansueto_raw but missing from {csv_dir}: "
            "fetch it, or declare it missing in cta/calendar.py"
        ) from exc


def build_mansueto_raw(
    days: list[str], routes: list[str], *, csv_dir: Path, out_dir: Path, fetch: bool = False,
    stop_table: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Write the view of whole service days of ``routes`` under ``out_dir/source=mansueto_raw``, one parquet per day;
    returns (QA table, unreported sections) (specs/raw-ping-rebuild.md Method 3).

    ``csv_dir`` holds route cuts (``cta.mansueto_raw.fetch_day_routes``, fetched there with ``fetch``) or fixture files.
    A day with no file is a coverage gap: one QA row with stage ``coverage`` and reason ``missing_day_file``. A day whose
    next day is declared covered but has no file raises before anything of that day is written (``next_file_check``).
    ``stop_table`` defaults to ``cta.gtfs.load_pattern_stops()``, read once.
    """
    target = Path(out_dir) / f"source={views.SOURCE_MANSUETO_RAW}"
    target.mkdir(parents=True, exist_ok=True)
    if stop_table is None:
        stop_table = gtfs.load_pattern_stops()
    qas, sections = [], []
    for day in days:
        try:
            path = mansueto_raw.fetch_day_routes(day, csv_dir, routes) if fetch else mansueto_raw.day_file(csv_dir, day)
        except FileNotFoundError:
            qas.append(pd.DataFrame([{"day": day, "stage": calendar.COVERAGE_STAGE, "rows_in": 0, "rows_out": 0,
                                      "reason": REASON_MISSING_DAY_FILE, "count": 0}]))
            print(f"  {day}: no day file", flush=True)
            continue
        next_file_check(day, csv_dir, fetch, routes)
        view, qa, sec = views.run_level_from_raw_service_days([day], routes, csv_dir=path.parent, stop_table=stop_table)
        view.to_parquet(target / f"{day}.parquet", index=False)
        qas.append(qa)
        if len(sec):
            sections.append(sec)
        print(f"  {day}: {len(view):,} view rows, {view['run_id'].nunique():,} runs, {len(sec)} unreported sections", flush=True)
    qa_table = pd.concat(qas, ignore_index=True)[views.MANSUETO_RAW_QA_COLUMNS] if qas else pd.DataFrame(columns=views.MANSUETO_RAW_QA_COLUMNS)
    section_table = pd.concat(sections, ignore_index=True) if sections else raw_service_day._empty_sections()
    return qa_table, section_table


# --- CLI ------------------------------------------------------------------------------------------


def ensure_patterns(pids: list[str], cache_dir: Path | None, fetch: bool) -> pd.DataFrame:
    if fetch:
        bustracker.load_dotenv()
        bustracker.batch_pattern_stops(pids, cache_dir=cache_dir, max_requests=len(pids), progress_every=0)
    return bustracker.pattern_stops_table(pids, cache_dir)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", required=True, choices=[views.SOURCE_MANSUETO, views.SOURCE_MANSUETO_RAW])
    ap.add_argument("--pids-file", type=Path, default=DEFAULT_PIDS_FILE, help="pid list written by the EDA notebook")
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    ap.add_argument("--parquet-dir", type=Path, default=DEFAULT_PARQUET_DIR, help="trips_<pid>_full.parquet cache")
    ap.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR, help="full raw day CSVs (--write-validity)")
    ap.add_argument("--raw-cuts-dir", type=Path, default=DEFAULT_RAW_CUTS_DIR,
                    help="raw day files cut to routes 8, 65 and 66 (--source mansueto_raw); a full file of a day there makes day_file raise")
    ap.add_argument("--pattern-cache", type=Path, default=None, help="getpatterns cache dir (default data/cta_api_cache)")
    ap.add_argument("--start", metavar="YYYY-MM-DD", default=calendar.MANSUETO_RAW_FIRST_DAY, help="first raw day (mansueto_raw)")
    ap.add_argument("--end", metavar="YYYY-MM-DD", default=calendar.MANSUETO_RAW_EDGE, help="last raw day (mansueto_raw)")
    ap.add_argument("--fetch", action="store_true", help="download missing parquets, day files (cut to the routes) and patterns")
    ap.add_argument(
        "--write-validity", action="store_true",
        help="with --source mansueto: skip the build, measure the stop windows from the view under --out-dir and the raw sample "
             "days, and write notebooks/routes_8_65_66_stop_validity.json",
    )
    ap.add_argument(
        "--no-validity", action="store_true",
        help="with --source mansueto: build the view without the stop windows and the dropped run (to re-measure the windows)",
    )
    args = ap.parse_args()

    pid_file = load_pid_file(args.pids_file)
    if args.write_validity:
        if args.source != views.SOURCE_MANSUETO:
            ap.error("--write-validity measures the Mansueto view: use it with --source mansueto")
        write_validity(pid_file=pid_file, out_dir=args.out_dir, raw_dir=args.raw_dir, pattern_cache=args.pattern_cache, fetch=args.fetch)
        print(f"wrote {stop_validity.DEFAULT_PATH}")
        return
    args.out_dir.mkdir(parents=True, exist_ok=True)

    if args.source == views.SOURCE_MANSUETO:
        pids = pids_where(pid_file, "usable_mansueto")
        retired = retired_parquet_pids(pid_file)
        stops = ensure_patterns(pids, args.pattern_cache, args.fetch)
        if args.fetch:
            for pid in pids + retired:
                if not mansueto.local_parquet_path(pid, args.parquet_dir).is_file():
                    mansueto.fetch_parquet(pid, args.parquet_dir)
                    print(f"  fetched pid {pid}", flush=True)
        no_windows = stop_validity.load_stop_validity().iloc[0:0] if args.no_validity else None  # None: the committed windows
        qa = build_mansueto(pids, parquet_dir=args.parquet_dir, pattern_stops=stops, out_dir=args.out_dir, stop_validity=no_windows)
        qa.to_csv(args.out_dir / "qa_mansueto.csv", index=False)
        rows_by_month(pids + retired, pids, args.parquet_dir).to_csv(args.out_dir / "mansueto_rows_by_month.csv", index=False)
        detour = detour_stop_arrivals(args.out_dir, today_geometry_first_day(pid_file))
        detour.to_csv(args.out_dir / "detour_stop_arrivals.csv", index=False)
        route = {str(r["pid"]): str(r["route"]) for r in pid_file["pids"]}
        print(stage_totals(qa.assign(route=qa["pid"].map(route)), ["route"], ["pid", "year"]).to_string())
        print(detour.to_string(index=False))
    else:
        qa, sections = build_mansueto_raw(
            day_range(args.start, args.end), list(RAW_ROUTES), csv_dir=args.raw_cuts_dir, out_dir=args.out_dir, fetch=args.fetch,
        )
        qa.to_csv(args.out_dir / "qa_mansueto_raw.csv", index=False)
        sections.to_csv(args.out_dir / "unreported_sections.csv", index=False)
        ingested = qa[qa["stage"] != calendar.COVERAGE_STAGE]
        if len(ingested):
            print(stage_totals(ingested.assign(all="all"), ["all"], ["day"]).to_string())
        print(f"days without a file: {sorted(qa.loc[qa['stage'] == calendar.COVERAGE_STAGE, 'day'])}")
        print(f"unreported sections: {len(sections)}")
    print(f"wrote {args.out_dir}")


if __name__ == "__main__":
    main()
