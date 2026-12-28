"""Canonical views (ADR-003): ``run_level_from_archive``, ``run_level_from_mansueto`` and
``run_level_from_mansueto_raw`` produce the same run-level table (ADR-004, ADR-009) from the three sources; ``stop_sequence_index`` is the dense getpatterns ``stop_rank``
on all three (specs/mansueto-adapter.md). ``run_level_from_raw_service_days`` builds the same table from the raw day CSVs as
whole service days, with trip ends extrapolated and labelled (``is_extrapolated``, ``extrapolated_share``) and
``stop_sequence_index`` the dated GTFS table's ``stop_rank`` (ADR-025, specs/raw-ping-view.md).

Analyses read that table through ``read_run_level``, which keeps one source per route and service date
(``one_source_per_day``, the source ``cta.calendar.primary_source`` names) and counts the rest; ``STOP_KEY`` is
the grouping that makes the run-level rows the stop-level view (ADR-011, specs/run-level-reader.md)."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from cta import archive, bustracker, calendar, gtfs, mansueto, mansueto_raw, raw_service_day, stop_validity as _stop_validity
from cta.qa import QA_COLUMNS, qa_rows

SOURCE_ARCHIVE = "archive"
SOURCE_MANSUETO = mansueto.SOURCE_MANSUETO
SOURCE_MANSUETO_RAW = mansueto_raw.SOURCE_MANSUETO_RAW
MANSUETO_RAW_QA_COLUMNS = ["day"] + QA_COLUMNS
MANSUETO_QA_COLUMNS = ["pid"] + QA_COLUMNS

RUN_LEVEL_COLUMNS = [
    "run_id",
    "route",
    "direction",
    "pattern_id",
    "stop_id",
    "stop_sequence_index",
    "arrival_time",
    "bracket_gap_s",
    "vehicle_id",
    "service_date",
    "calendar_flag",
    "source",
]

STOP_KEY = ["route", "direction", "stop_id"]  # ADR-011 point 1: the stop-level view is the run-level rows grouped by this key, every pattern pooled

READER_STAGE = "primary_source"  # the one QA stage of the reader (specs/run-level-reader.md)
REASON_NOT_PRIMARY_SOURCE = "not_primary_source"  # another source is primary on the row's service date; not a claim that a copy was kept
REASON_PRIMARY_SOURCE_ABSENT = "primary_source_absent"  # the primary source has no rows for the route and date: an ingestion hole, not filled
REASON_NO_DECLARED_SOURCE = "no_declared_source"  # no source's declared coverage holds the date (the row also carries coverage_gap)
READER_REASONS = (REASON_NOT_PRIMARY_SOURCE, REASON_PRIMARY_SOURCE_ABSENT, REASON_NO_DECLARED_SOURCE)
READER_QA_COLUMNS = ["route"] + QA_COLUMNS
READER_GLOB = "source=*/**/*.parquet"  # scripts/route_run_level.py layout: a folder per source, mansueto with pid=<pid>/ below it
_READER_SCAN = "read_parquet(?, union_by_name=true, hive_partitioning=false)"  # union_by_name: docs/2026-11-29-duckdb-timestamp-units.md; hive off: one-source roots grow a pid column
_READER_KEYS = ["route", "service_date", "source"]  # the grain the rule and its QA are counted at
_READER_ORDER = ["service_date", "pattern_id", "run_id", "stop_sequence_index"]  # the sort of each adapter's view


LEGACY_TRIP_COLUMNS = {
    "run_id": "unique_trip_vehicle_day",
    "stop_id": "stpid",
    "arrival_time": "bus_stop_time",
    "pattern_id": "pid",
    "direction": "rtdir",
    "stop_sequence_index": "stop_sequence",
}  # the Mansueto parquet names that cta.michigan_ave_segment's legacy helpers read (specs/michigan-segment-from-view.md)


def legacy_trip_columns(view: pd.DataFrame) -> pd.DataFrame:
    """``view`` with the six ADR-003 columns renamed to the legacy trip-table names; values and other columns untouched."""
    return view.rename(columns=LEGACY_TRIP_COLUMNS)


def _empty_run_level() -> pd.DataFrame:
    df = pd.DataFrame({c: pd.Series(dtype="object") for c in RUN_LEVEL_COLUMNS})
    df["stop_sequence_index"] = df["stop_sequence_index"].astype("int64")
    df["bracket_gap_s"] = df["bracket_gap_s"].astype("float64")
    df["arrival_time"] = pd.to_datetime(df["arrival_time"], utc=True)
    return df


def run_level_from_archive(
    days: list[str],
    pids: list[str],
    *,
    con: duckdb.DuckDBPyConnection | None = None,
    index: dict | None = None,
    raw_dir: Path | None = None,
    pattern_stops: pd.DataFrame | None = None,
    pattern_cache_dir: Path | None = None,
) -> pd.DataFrame:
    """One row per (run, stop) with an imputed arrival time, for ``days`` and ``pids`` (ADR-003 run-level view).

    Days already in ``con`` (``archive_ingest``) are used as they are; any other day is downloaded
    into ``raw_dir`` from ``index`` (which also supplies ``known_gaps``) and ingested first.
    ``pattern_stops`` defaults to the getpatterns cache under ``pattern_cache_dir``. ``calendar_flag``
    adds ``coverage_gap`` outside the archive's coverage (``cta.calendar.source_coverage(index)``).
    """
    pids = list(dict.fromkeys(str(p) for p in pids))
    if con is None:
        con = archive.open_archive_db()
    if pattern_stops is None:
        pattern_stops = bustracker.pattern_stops_table(pids, pattern_cache_dir)
    gaps = calendar.known_gaps(index)
    frames = []
    for day in days:
        if day not in archive.ingested_days(con):
            if index is None or raw_dir is None:
                raise ValueError(f"{day} is not ingested and no index/raw_dir was given to fetch it")
            meta = archive.day_file_meta(index, day)
            archive.ingest_day(con, meta, archive.ensure_day_file(meta, raw_dir))
        fixes = archive.clean_fixes(con, day, pids)
        pairs = archive.fix_pairs(con, day, fixes, known_gaps=gaps)
        frames.append(archive.impute_arrivals(con, day, pairs, pattern_stops))
    if not frames or all(f.empty for f in frames):
        return _empty_run_level()
    arr = pd.concat(frames, ignore_index=True)
    view = pd.DataFrame(
        {
            "run_id": arr["run_id"].astype(str),
            "route": arr["route"].astype(str),
            "direction": arr["rtdir"].astype(str),
            "pattern_id": arr["pid"].astype(str),
            "stop_id": arr["stpid"].astype(str),
            "stop_sequence_index": arr["stop_rank"].astype("int64"),
            "arrival_time": arr["arrival_time"],
            "bracket_gap_s": arr["bracket_gap_s"].astype("float64"),
            "vehicle_id": arr["vehicle_id"].astype(str),
            "service_date": arr["service_date"].astype(str),
        }
    )
    view["calendar_flag"] = calendar.calendar_flag(view["service_date"], index=index, source=SOURCE_ARCHIVE)
    view["source"] = SOURCE_ARCHIVE
    view = view.sort_values(["service_date", "pattern_id", "run_id", "stop_sequence_index"]).reset_index(drop=True)
    return view[RUN_LEVEL_COLUMNS]


def _empty_mansueto_qa() -> pd.DataFrame:
    qa = pd.DataFrame({c: pd.Series(dtype="object") for c in MANSUETO_QA_COLUMNS})
    for c in ("rows_in", "rows_out", "count"):
        qa[c] = qa[c].astype("int64")
    return qa


def _validity_inputs(stop_validity: pd.DataFrame | None) -> tuple[pd.DataFrame | None, pd.DataFrame | None]:
    """The windows and dropped runs the Mansueto view applies (specs/mansueto-stop-validity.md).

    ``None`` loads the committed windows (reviewed, ADR-014) and dropped runs (ADR-015). A frame is the windows alone,
    with no dropped runs, so an empty frame builds the view without either, as ``--no-validity`` does.
    """
    if stop_validity is None:
        return _stop_validity.load_stop_validity(), _stop_validity.load_dropped_runs()
    return stop_validity, None


def mansueto_view_from_trips(
    trips: pd.DataFrame, pattern_stops: pd.DataFrame, *, pids: list[str] | None = None, stop_validity: pd.DataFrame | None = None
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run-level view and QA table from ``cta.mansueto.read_trips`` output (any number of pids).

    Cleaning runs per pid through ``cta.mansueto.clean_trips``; the QA table gets a ``pid`` column in
    front of the stage rows. ``pids`` lists the pids that must appear in the QA table even with no rows.
    ``bracket_gap_s`` is NaN: Mansueto does not publish ping times, so downstream code must treat NaN
    as unknown, not zero. ``calendar_flag`` carries holidays and ``coverage_gap`` (a run dated on or after
    ``MANSUETO_DATA_EDGE``), never ``known_gap_day``: archive ``known_gaps`` are Transit Alerts outages.
    ``stop_validity`` is the windows frame (``_validity_inputs``): ``None`` loads the committed table, an empty frame applies none.
    """
    windows, dropped = _validity_inputs(stop_validity)
    pattern_stops = bustracker.with_stop_rank(pattern_stops)
    wanted = list(dict.fromkeys(str(p) for p in (pids or [])))
    present = list(dict.fromkeys(trips["pid"].astype(str))) if len(trips) else []
    frames, qas = [], []
    null_time = trips.attrs.get(mansueto.ATTR_NULL_TIME_ROWS, 0)  # int for the whole frame, or {pid: int}
    for pid in wanted + [p for p in present if p not in wanted]:
        part = trips[trips["pid"].astype(str) == pid].copy() if len(trips) else trips.copy()
        part.attrs[mansueto.ATTR_NULL_TIME_ROWS] = null_time.get(pid, 0) if isinstance(null_time, dict) else null_time
        clean, qa = mansueto.clean_trips(part, pattern_stops, stop_validity=windows, dropped_runs=dropped)
        qa.insert(0, "pid", pid)
        qas.append(qa)
        if len(clean):
            frames.append(clean)
    qa_table = pd.concat(qas, ignore_index=True)[MANSUETO_QA_COLUMNS] if qas else _empty_mansueto_qa()
    if not frames:
        return _empty_run_level(), qa_table
    clean = pd.concat(frames, ignore_index=True)
    view = pd.DataFrame(
        {
            "run_id": clean["run_id"].astype(str),
            "route": clean["route"].astype(str),
            "direction": clean["rtdir"].astype(str),
            "pattern_id": clean["pid"].astype(str),
            "stop_id": clean["stpid"].astype(str),
            "stop_sequence_index": clean["stop_rank"].astype("int64"),
            "arrival_time": clean["bus_stop_time"],
            "bracket_gap_s": np.full(len(clean), np.nan, dtype="float64"),
            "vehicle_id": clean["vehicle_id"].astype(str),
            "service_date": clean["service_date"].astype(str),
        }
    )
    view["calendar_flag"] = calendar.calendar_flag(view["service_date"], index=None, source=SOURCE_MANSUETO)
    view["source"] = SOURCE_MANSUETO
    view = view.sort_values(["service_date", "pattern_id", "run_id", "stop_sequence_index"]).reset_index(drop=True)
    return view[RUN_LEVEL_COLUMNS], qa_table


def run_level_from_mansueto_with_qa(
    pids: list[str],
    *,
    parquet_dir: Path,
    pattern_stops: pd.DataFrame | None = None,
    pattern_cache_dir: Path | None = None,
    start=None,
    end=None,
    stop_validity: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """``run_level_from_mansueto`` plus its QA table (one row per pid, stage, reason).

    Each pid is read from ``trips_<pid>_full.parquet`` under ``parquet_dir`` when that file exists,
    otherwise from every parquet there filtered to the pid (the committed fixtures hold several pids
    per file). ``pattern_stops`` defaults to the getpatterns cache under ``pattern_cache_dir``.
    """
    pids = list(dict.fromkeys(str(p) for p in pids))
    if pattern_stops is None:
        pattern_stops = bustracker.pattern_stops_table(pids, pattern_cache_dir)
    frames = []
    null_time: dict[str, int] = {}
    for pid in pids:
        for path in mansueto.parquet_files_for_pid(parquet_dir, pid):
            trips = mansueto.read_trips(path, pid=pid, start=start, end=end)
            null_time[pid] = null_time.get(pid, 0) + int(trips.attrs.get(mansueto.ATTR_NULL_TIME_ROWS, 0))
            if len(trips):
                frames.append(trips)
    if frames:
        trips = pd.concat(frames, ignore_index=True)
    else:
        trips = pd.DataFrame({c: pd.Series(dtype="object") for c in mansueto.TRIP_COLUMNS})
    trips.attrs[mansueto.ATTR_NULL_TIME_ROWS] = null_time
    return mansueto_view_from_trips(trips, pattern_stops, pids=pids, stop_validity=stop_validity)


def run_level_from_mansueto(
    pids: list[str],
    *,
    parquet_dir: Path,
    pattern_stops: pd.DataFrame | None = None,
    pattern_cache_dir: Path | None = None,
    start=None,
    end=None,
    stop_validity: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """One row per (run, stop) from the Mansueto StopWatch parquets (ADR-003 run-level view, ``source='mansueto'``)."""
    view, _ = run_level_from_mansueto_with_qa(
        pids, parquet_dir=parquet_dir, pattern_stops=pattern_stops, pattern_cache_dir=pattern_cache_dir, start=start, end=end,
        stop_validity=stop_validity,
    )
    return view


def run_level_from_mansueto_raw_with_qa(
    days: list[str],
    pids: list[str],
    *,
    csv_dir: Path,
    pattern_stops: pd.DataFrame | None = None,
    pattern_cache_dir: Path | None = None,
    con: duckdb.DuckDBPyConnection | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """``run_level_from_mansueto_raw`` plus its QA table (one row per day, stage, reason).

    Each day is read from its one file in ``csv_dir`` (``cta.mansueto_raw.day_file``); never touches the
    network. ``pattern_stops`` defaults to the getpatterns cache under ``pattern_cache_dir``. ``con`` must
    come from ``cta.mansueto_raw.open_db`` (in-memory one when None).
    """
    pids = list(dict.fromkeys(str(p) for p in pids))
    if con is None:
        con = mansueto_raw.open_db()
    mansueto_raw.check_db(con)
    if pattern_stops is None:
        pattern_stops = bustracker.pattern_stops_table(pids, pattern_cache_dir)
    frames, qas = [], []
    for day in days:
        positions = mansueto_raw.read_day(mansueto_raw.day_file(csv_dir, day), pids)
        fixes = mansueto_raw.clean_fixes(con, day, positions)
        pairs = mansueto_raw.fix_pairs(con, day, fixes)
        frames.append(archive.impute_arrivals(con, day, pairs, pattern_stops))
        q = mansueto_raw.qa(con, day)
        q.insert(0, "day", day)
        qas.append(q)
    qa_table = pd.concat(qas, ignore_index=True)[MANSUETO_RAW_QA_COLUMNS] if qas else pd.DataFrame(columns=MANSUETO_RAW_QA_COLUMNS)
    if not frames or all(f.empty for f in frames):
        return _empty_run_level(), qa_table
    arr = pd.concat([f for f in frames if len(f)], ignore_index=True)
    view = pd.DataFrame(
        {
            "run_id": arr["run_id"].astype(str),
            "route": arr["route"].astype(str),
            "direction": arr["rtdir"].astype(str),
            "pattern_id": arr["pid"].astype(str),
            "stop_id": arr["stpid"].astype(str),
            "stop_sequence_index": arr["stop_rank"].astype("int64"),
            "arrival_time": arr["arrival_time"],
            "bracket_gap_s": arr["bracket_gap_s"].astype("float64"),
            "vehicle_id": arr["vehicle_id"].astype(str),
            "service_date": arr["service_date"].astype(str),
        }
    )
    # No index: archive known_gaps are Transit Alerts outages, not Mansueto ones.
    view["calendar_flag"] = calendar.calendar_flag(view["service_date"], index=None, source=SOURCE_MANSUETO_RAW)
    view["source"] = SOURCE_MANSUETO_RAW
    view = view.sort_values(["service_date", "pattern_id", "run_id", "stop_sequence_index"]).reset_index(drop=True)
    return view[RUN_LEVEL_COLUMNS], qa_table


def run_level_from_mansueto_raw(
    days: list[str],
    pids: list[str],
    *,
    csv_dir: Path,
    pattern_stops: pd.DataFrame | None = None,
    pattern_cache_dir: Path | None = None,
    con: duckdb.DuckDBPyConnection | None = None,
) -> pd.DataFrame:
    """One row per (run, stop) from Mansueto raw day CSVs through our imputation (ADR-003 view, ``source='mansueto_raw'``).

    ``bracket_gap_s`` is populated (~300 s), never NaN: filter this source by ``source`` as well (ADR-009, ADR-010).
    ``calendar_flag`` adds ``coverage_gap`` on a day outside the declared raw-CSV window or declared missing.
    """
    view, _ = run_level_from_mansueto_raw_with_qa(
        days, pids, csv_dir=csv_dir, pattern_stops=pattern_stops, pattern_cache_dir=pattern_cache_dir, con=con
    )
    return view


# --- whole service days from raw pings (ADR-025, specs/raw-ping-view.md) -----------------------------


def _raw_service_day_view(arr: pd.DataFrame) -> pd.DataFrame:
    """ADR-003 columns from ``ARRIVAL_COLUMNS`` rows, with the dtypes of ``run_level_from_mansueto_raw`` also when empty."""
    view = pd.DataFrame(
        {
            "run_id": arr["run_id"].astype(str),
            "route": arr["route"].astype(str),
            "direction": arr["rtdir"].astype(str),
            "pattern_id": arr["pid"].astype(str),
            "stop_id": arr["stpid"].astype(str),
            "stop_sequence_index": arr["stop_rank"].astype("int64"),
            "arrival_time": pd.to_datetime(arr["arrival_time"], utc=True),
            "bracket_gap_s": arr["bracket_gap_s"].astype("float64"),
            "vehicle_id": arr["vehicle_id"].astype(str),
            "service_date": arr["service_date"].astype(str),
        }
    )
    view["calendar_flag"] = calendar.calendar_flag(view["service_date"], index=None, source=SOURCE_MANSUETO_RAW).astype(str)
    view["source"] = pd.Series(SOURCE_MANSUETO_RAW, index=view.index, dtype=str)
    view = view.sort_values(_READER_ORDER).reset_index(drop=True)
    return view[RUN_LEVEL_COLUMNS]


def run_level_from_raw_service_days(
    days: list[str], routes: list[str], *, csv_dir: Path, stop_table: pd.DataFrame | None = None
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """(view, QA, unreported sections) of whole service days of ``routes`` from the raw day CSVs (ADR-025).

    Each service day reads its own file and the next day's from ``csv_dir`` (``cta.raw_service_day.build_day``) on
    its own connection; never touches the network. ``stop_table`` is the dated stop table
    (``cta.gtfs.load_pattern_stops()`` when None). ``run_id`` is ``<vid>-<pid>-<origtatripno>-<service day>``;
    ``bracket_gap_s`` is NaN on an extrapolated arrival and on no other (``is_extrapolated``). The QA table has every
    stage of every day passed in (``MANSUETO_RAW_QA_COLUMNS``), ordered by day as passed, then stage.
    """
    if stop_table is None:
        stop_table = gtfs.load_pattern_stops()
    dropped = _stop_validity.load_dropped_runs()
    frames, qas, sections = [], [], []
    for day in days:
        arr, qa, sec = raw_service_day.build_day(day, routes, csv_dir, stop_table, dropped)
        frames.append(arr)
        qas.append(qa.assign(day=day))
        sections.append(sec)
    qa_table = pd.concat(qas, ignore_index=True)[MANSUETO_RAW_QA_COLUMNS] if qas else pd.DataFrame(columns=MANSUETO_RAW_QA_COLUMNS)
    nonempty = [f for f in frames if len(f)]
    arr = pd.concat(nonempty, ignore_index=True) if nonempty else (frames[0] if frames else None)
    if arr is None:
        arr = pd.DataFrame({c: pd.Series(dtype="object") for c in archive.ARRIVAL_COLUMNS})
        arr["arrival_time"] = pd.to_datetime(arr["arrival_time"], utc=True)
    nonempty_sec = [s for s in sections if len(s)]
    sec = pd.concat(nonempty_sec, ignore_index=True) if nonempty_sec else raw_service_day._empty_sections()
    return _raw_service_day_view(arr), qa_table, sec.reset_index(drop=True)


def is_extrapolated(view: pd.DataFrame) -> pd.Series:
    """True where the arrival was extrapolated past a run's first or last ping (ADR-025 point 3): source
    ``mansueto_raw`` and ``bracket_gap_s`` NaN. The parquets' NaN means "no ping times published", not this."""
    return ((view["source"] == SOURCE_MANSUETO_RAW) & view["bracket_gap_s"].isna()).astype(bool)


def extrapolated_share(view: pd.DataFrame) -> pd.DataFrame:
    """Per stop key: arrivals, extrapolated arrivals, their share, and ``extrapolation_dependent`` (share over
    ``cta.raw_service_day.MAX_EXTRAPOLATED_SHARE``, ADR-023 point 3); ordered by ``STOP_KEY``."""
    keys = view[STOP_KEY].astype(str).assign(_x=is_extrapolated(view).astype("int64"))
    out = keys.groupby(STOP_KEY, sort=True)["_x"].agg(arrivals="size", extrapolated="sum").reset_index()
    for c in STOP_KEY:
        out[c] = out[c].astype(str)
    out["arrivals"] = out["arrivals"].astype("int64")
    out["extrapolated"] = out["extrapolated"].astype("int64")
    out["share"] = (out["extrapolated"] / out["arrivals"]).astype("float64")
    out["extrapolation_dependent"] = (out["share"] > raw_service_day.MAX_EXTRAPOLATED_SHARE).astype(bool)
    return out


# --- one source per route and service date (ADR-011, specs/run-level-reader.md) ---------------------


def _empty_reader_qa() -> pd.DataFrame:
    qa = pd.DataFrame({c: pd.Series(dtype="object") for c in READER_QA_COLUMNS})
    for c in ("rows_in", "rows_out", "count"):
        qa[c] = qa[c].astype("int64")
    return qa


def _check_keys(groups: pd.DataFrame) -> None:
    """Raise unless every (route, service_date, source) key is present: a null key would leave the QA counting fewer rows than were read."""
    if groups[_READER_KEYS].isna().any().any():
        raise ValueError(f"run-level rows need a {', '.join(_READER_KEYS)} on every row")


def _label_groups(groups: pd.DataFrame, index: dict | None) -> pd.DataFrame:
    """``groups`` (one row per distinct route, service_date and source, with its row count ``n``) plus ``keep`` and ``reason``.

    A group is kept when its source is the primary source of its date. A dropped group gets one reason
    (Method 2): ``no_declared_source`` when no source covers the date; else ``primary_source_absent`` when the
    primary source has no rows for that route and date; else ``not_primary_source``.
    """
    dates = list(dict.fromkeys(groups["service_date"]))
    primary = dict(zip(dates, calendar.primary_source(dates, index=index)))
    routes, days, sources = list(groups["route"]), list(groups["service_date"]), list(groups["source"])
    wanted = [primary[d] for d in days]
    served = {(r, d) for r, d, s, p in zip(routes, days, sources, wanted) if s == p}  # route-dates the primary source has rows for
    keep, reason = [], []
    for r, d, s, p in zip(routes, days, sources, wanted):
        if p is None:
            keep.append(False)
            reason.append(REASON_NO_DECLARED_SOURCE)
        elif s == p:
            keep.append(True)
            reason.append(None)
        else:
            keep.append(False)
            reason.append(REASON_NOT_PRIMARY_SOURCE if (r, d) in served else REASON_PRIMARY_SOURCE_ABSENT)
    return groups.assign(keep=np.array(keep, dtype=bool), reason=pd.Series(reason, index=groups.index, dtype="object"))


def _reader_qa(labeled: pd.DataFrame) -> pd.DataFrame:
    """The QA table of ``_label_groups`` output: one stage, one row per route and non-zero reason (``cta.qa.qa_rows``)."""
    rows = []
    for route, part in labeled.groupby("route", sort=True):
        dropped = part.loc[~part["keep"]].groupby("reason")["n"].sum()
        counts = {r: int(dropped.get(r, 0)) for r in READER_REASONS}
        rows_in, rows_out = int(part["n"].sum()), int(part.loc[part["keep"], "n"].sum())
        rows += [{"route": str(route), **row} for row in qa_rows(READER_STAGE, rows_in, rows_out, counts)]
    if not rows:
        return _empty_reader_qa()
    qa = pd.DataFrame(rows, columns=READER_QA_COLUMNS)
    for c in ("rows_in", "rows_out", "count"):
        qa[c] = qa[c].astype("int64")
    return qa


def one_source_per_day(view: pd.DataFrame, *, index: dict | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Keep each row whose ``source`` is the primary source of its ``service_date`` (``cta.calendar.primary_source``).

    ``view`` is a run-level frame (``RUN_LEVEL_COLUMNS``). The first frame holds the kept rows in their order, with
    the input's index labels and dtypes; the second is the QA table (``READER_QA_COLUMNS``, stage ``READER_STAGE``):
    per route, rows in, rows out and one count per dropped reason (``READER_REASONS``), summing to rows in - rows out.
    ``index`` is the archive index of ``cta.calendar.source_coverage``. Nothing is filled from another source.
    """
    _check_keys(view)
    groups = view.groupby(_READER_KEYS, sort=False).size().rename("n").reset_index()
    labeled = _label_groups(groups, index)
    kept = labeled.loc[labeled["keep"], ["service_date", "source"]]
    mask = pd.MultiIndex.from_arrays([view["service_date"], view["source"]]).isin(list(zip(kept["service_date"], kept["source"])))
    return view[mask], _reader_qa(labeled)


def _iso_day(value, name: str) -> str:
    try:
        return dt.date.fromisoformat(str(value)[:10]).isoformat()
    except ValueError:
        raise ValueError(f"{name} must be an ISO date (YYYY-MM-DD), got {value!r}") from None


def _scan_filter(routes, start, end, alias: str = "") -> tuple[str, list]:
    """The WHERE clause and parameters of the route and date filters; ``start`` and ``end`` are inclusive."""
    prefix = f"{alias}." if alias else ""
    clauses, params = [], []
    if routes is not None:
        wanted = [str(r) for r in dict.fromkeys([routes] if isinstance(routes, str) else routes)]
        clauses.append(f"{prefix}route IN ({', '.join('?' for _ in wanted)})" if wanted else "FALSE")  # an empty list matches nothing
        params += wanted
    if start is not None:
        clauses.append(f"{prefix}service_date >= ?")
        params.append(_iso_day(start, "start"))
    if end is not None:
        clauses.append(f"{prefix}service_date <= ?")
        params.append(_iso_day(end, "end"))
    return ("WHERE " + " AND ".join(clauses)) if clauses else "", params


def _reader_columns(columns) -> list[str]:
    if columns is None:
        return list(RUN_LEVEL_COLUMNS)
    asked = [columns] if isinstance(columns, str) else list(columns)
    unknown = [c for c in asked if c not in RUN_LEVEL_COLUMNS]
    if unknown:
        raise ValueError(f"unknown run-level column(s) {unknown}; columns must be a subset of {RUN_LEVEL_COLUMNS}")
    if not asked:
        raise ValueError("columns is empty; pass None for every column")
    return [c for c in RUN_LEVEL_COLUMNS if c in asked]


def read_run_level(
    root: Path,
    *,
    routes: list[str] | None = None,
    start: str | None = None,
    end: str | None = None,
    columns: list[str] | None = None,
    index: dict | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The run-level view under ``root`` (``source=*/**/*.parquet``) with one source per route and service date, and its QA.

    The reader every analysis calls (ADR-011): rows of the other sources are counted, never used, so the days the
    archive and the raw CSVs share do not hold every bus twice. The frame equals ``one_source_per_day`` of the files
    read together, restricted to ``columns`` (a subset of ``RUN_LEVEL_COLUMNS``, kept in that order; ``None`` is all),
    sorted by service date, pattern, run and stop with the index reset, ``arrival_time`` tz-aware UTC. The QA table is
    ``one_source_per_day``'s on the same rows. ``routes`` is a list of route ids, ``start`` and ``end`` are inclusive
    ISO dates, ``index`` is the archive index of ``cta.calendar.source_coverage``. A result with no rows is
    ``_empty_run_level()`` (restricted to ``columns``) with its QA table; a root with no parquet file raises ``FileNotFoundError``.
    """
    wanted = _reader_columns(columns)
    files = [str(p) for p in sorted(Path(root).glob(READER_GLOB))]
    if not files:
        raise FileNotFoundError(f"no run-level parquet file under {root} (looked for {READER_GLOB})")
    where, params = _scan_filter(routes, start, end)
    con = duckdb.connect()
    try:
        counts = con.execute(
            f"SELECT route, service_date, source, count(*) AS n FROM {_READER_SCAN} {where} GROUP BY ALL", [files] + params
        ).df()
        if counts.empty:
            return _empty_run_level()[wanted], _empty_reader_qa()
        _check_keys(counts)
        labeled = _label_groups(counts, index)
        qa = _reader_qa(labeled)
        kept = labeled.loc[labeled["keep"], ["service_date", "source"]].drop_duplicates()  # the (date -> primary source) table
        if kept.empty:
            return _empty_run_level()[wanted], qa
        where_s, params_s = _scan_filter(routes, start, end, alias="s")
        out = con.execute(
            f"""SELECT {', '.join('s.' + c for c in wanted)} FROM {_READER_SCAN} AS s
                JOIN (SELECT unnest(?::VARCHAR[]) AS service_date, unnest(?::VARCHAR[]) AS source) AS k
                  ON s.service_date = k.service_date AND s.source = k.source
                {where_s}
                ORDER BY {', '.join('s.' + c for c in _READER_ORDER)}""",
            [files, kept["service_date"].tolist(), kept["source"].tolist()] + params_s,
        ).df()
    finally:
        con.close()
    if "arrival_time" in out.columns:  # DuckDB returns it naive (ns) or in the session zone (us); the instant is right either way
        out["arrival_time"] = pd.to_datetime(out["arrival_time"], utc=True)
    return out, qa
