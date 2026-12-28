"""Whole service days of routes 8, 65 and 66 from the Mansueto raw day CSVs: read, clean, extrapolate trip ends,
drop unreported sections (specs/raw-ping-view.md, ADR-025).

A service day runs 04:00 to 04:00 Chicago time and needs two day files: its own and the next day's. A run is a
vehicle, pid, trip id and service day (ADR-025 point 1): fixes of one trip id no more than ``MAX_RAW_BRACKET_GAP_S``
apart form a chain that takes the service day of its first fix, so a trip is never cut at midnight. ``data_date``
drops nothing: the rows a file holds dated the evening before are that evening's 23:59 poll.

Stops come from the dated GTFS table (``cta.gtfs.pattern_stops_on``, ADR-024). Arrivals between fixes go through the
archive's pair and imputation stages unchanged (``cta.mansueto_raw.fix_pairs``, ``cta.archive.impute_arrivals``).
``extrapolate_ends`` adds arrivals before a run's first fix and after its last, at the run's own pace over its
nearest mile, for at most ``MAX_EXTRAPOLATION_S`` (ADR-025 point 2); they carry ``bracket_gap_s`` NaN, and in this
source nothing else does (point 3). ``drop_unreported`` removes the day's arrivals at stops inside a stretch of a
pattern that many runs crossed with no ping in it (point 4). Gaps over 660 s inside a trip stay empty (point 5).

Each stage records its QA rows on a ``cta.mansueto_raw.open_db`` connection (stages ``read``, ``clean``, ``pairs``,
``impute``, ``extrapolate``, ``unreported``); ``cta.views.run_level_from_raw_service_days`` assembles the
ADR-003 view. Identifiers are strings; timestamps are tz-aware UTC at every boundary.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from cta import archive, gtfs, mansueto_raw
from cta.mansueto_raw import MAX_RAW_BRACKET_GAP_S
from cta.stop_validity import MAX_STOP_PING_DISTANCE_FT

# One poll: of arrivals extrapolated by 240 to 300 s, half exist in 30 s data; past that, a third (docs/2026-12-27-raw-ping-view-prototype.md).
MAX_EXTRAPOLATION_S = 300.0
# A mile of the run's own fixes gives the pace, long enough to span two polls (median error 56 s against 64 to 70 s for one constant).
PACE_SPAN_FT = 5280.0
# For a run with no fix a mile away: about the median run's speed (8.6 mph over first to last fix, runs over a mile, 2025-11-14).
DEFAULT_PACE_MPH = 8.0
# The shortest ping-free stretch at which hits on ordinary days level off: 305, 83, 55, 42, 30 pattern-days at 1,200 to 2,000 ft.
MIN_SECTION_FT = 1500.0
# Enough crossings with no ping inside that luck is ruled out (about 1 in 6,000 for a section if pings fall evenly).
MIN_CROSSING_RUNS = 40
# ADR-023 point 3: a stop with under 95% of its runs observed between pings is extrapolation-dependent.
MAX_EXTRAPOLATED_SHARE = 0.05

SERVICE_DAY_STAGES = ("read", "clean", "pairs", "impute", "extrapolate", "unreported")
REASON_OTHER_ROUTE = gtfs.REASON_OTHER_ROUTE
REASON_NULL_KEY = archive.REASON_NULL_KEY
REASON_DST_AMBIGUOUS = mansueto_raw.REASON_DST_AMBIGUOUS
REASON_OTHER_SERVICE_DAY = "other_service_day"
REASON_NO_PATTERN_ON_DAY = gtfs.REASON_NO_PATTERN_ON_DAY
REASON_DUPLICATE_FIX = archive.REASON_DUPLICATE_FIX
REASON_RUN_UNOBSERVED = "run_unobserved"
REASON_ALREADY_ARRIVED = "already_arrived"
REASON_OVER_MAX_EXTRAPOLATION = "over_max_extrapolation"
REASON_UNREPORTED_SECTION = "unreported_section"

SECTION_COLUMNS = ["service_date", "route", "pattern_id", "from_ft", "to_ft", "runs", "stops"]
_RUN_KEY = ["vehicle_id", "pid", "origtatripno"]
_SEC_PER_FT_DEFAULT = 3600.0 / (DEFAULT_PACE_MPH * archive.FT_PER_MILE)


def next_day(day: str) -> str:
    return (dt.date.fromisoformat(day) + dt.timedelta(days=1)).isoformat()


def _empty_positions() -> pd.DataFrame:
    out = pd.DataFrame({c: pd.Series(dtype="object") for c in mansueto_raw.POSITION_COLUMNS})
    out["vehicle_ts"] = pd.to_datetime(out["vehicle_ts"], utc=True)
    for c in ("pdist", "lat", "lon"):
        out[c] = out[c].astype("float64")
    return out


def _empty_fixes() -> pd.DataFrame:
    out = pd.DataFrame({c: pd.Series(dtype="object") for c in archive.CLEAN_FIX_COLUMNS})
    out["vehicle_ts"] = pd.to_datetime(out["vehicle_ts"], utc=True)
    for c in ("pdist", "lat", "lon"):
        out[c] = out[c].astype("float64")
    return out


def _empty_sections() -> pd.DataFrame:
    out = pd.DataFrame({c: pd.Series(dtype="str") for c in SECTION_COLUMNS[:3]})
    out["from_ft"] = pd.Series(dtype="float64")
    out["to_ft"] = pd.Series(dtype="float64")
    out["runs"] = pd.Series(dtype="int64")
    out["stops"] = pd.Series(dtype="int64")
    return out


def _seconds(ts: pd.Series) -> np.ndarray:
    """Epoch seconds (float) of a tz-aware column."""
    return (ts.dt.tz_convert("UTC").dt.tz_localize(None).astype("datetime64[us]").astype("int64") / 1e6).to_numpy()


# --- stages ---------------------------------------------------------------------------------------


def read_positions(con: duckdb.DuckDBPyConnection, day: str, routes: list[str], csv_dir: Path) -> pd.DataFrame:
    """Rows of ``routes`` in the day's file and the next day's (``POSITION_COLUMNS``), nothing else dropped.

    A missing file for ``day`` raises ``FileNotFoundError``; a missing next-day file is allowed (the day then ends
    with its own file's last poll). Stage ``read``: rows of both files in, rows of the routes out (``other_route``).
    """
    mansueto_raw.check_db(con)
    frames = [mansueto_raw.read_day(mansueto_raw.day_file(csv_dir, day))]
    try:
        frames.append(mansueto_raw.read_day(mansueto_raw.day_file(csv_dir, next_day(day))))
    except FileNotFoundError:
        pass
    frames = [f for f in frames if len(f)]
    positions = pd.concat(frames, ignore_index=True) if frames else _empty_positions()
    wanted = {str(r) for r in routes}
    kept = positions[positions["route"].isin(wanted)].reset_index(drop=True)
    archive._record_qa(con, day, "read", len(positions), len(kept), {REASON_OTHER_ROUTE: len(positions) - len(kept)})
    return kept


def clean_fixes(
    con: duckdb.DuckDBPyConnection, day: str, positions: pd.DataFrame, stop_table: pd.DataFrame, dropped_runs: pd.DataFrame | None
) -> pd.DataFrame:
    """``read_positions`` output to ``cta.archive.CLEAN_FIX_COLUMNS`` for service day ``day`` (Method 2 and 3).

    Stage ``clean`` drops, in order: a null vehicle, pid, trip, ``tmstmp`` or ``pdist``; a time in the hour the clocks go
    back; fixes of another service day (a chain of one trip's fixes no more than ``MAX_RAW_BRACKET_GAP_S`` apart takes the
    service day of its first fix); a pid with no pattern in force that day; a second fix of a run at the same time
    (the smallest ``pdist`` is kept); runs on the ADR-015 list (``dropped_runs``).
    """
    mansueto_raw.check_db(con)
    n = len(positions)
    reasons: dict[str, int] = {}
    p = positions

    def cut(keep, reason: str) -> None:
        nonlocal p
        keep = np.asarray(keep, dtype=bool)
        reasons[reason] = int((~keep).sum())
        p = p[keep]

    cut(p[_RUN_KEY + ["tmstmp", "pdist"]].notna().all(axis=1), REASON_NULL_KEY)
    cut(p["vehicle_ts"].notna(), REASON_DST_AMBIGUOUS)
    p = p.sort_values(_RUN_KEY + ["vehicle_ts", "pdist"], kind="stable").reset_index(drop=True)
    same_trip = (p[_RUN_KEY] == p[_RUN_KEY].shift()).all(axis=1)
    near = p["vehicle_ts"].diff().dt.total_seconds() <= MAX_RAW_BRACKET_GAP_S
    chain = (~(same_trip & near)).cumsum()
    service_date = gtfs.service_day(p["vehicle_ts"]).groupby(chain).transform("first")
    p = p.assign(service_date=service_date)
    cut(p["service_date"] == day, REASON_OTHER_SERVICE_DAY)
    in_force = set(gtfs.pattern_stops_on(stop_table, day)["pid"])
    cut(p["pid"].isin(in_force), REASON_NO_PATTERN_ON_DAY)
    p = p.assign(run_id=p["vehicle_id"].astype(str) + "-" + p["pid"].astype(str) + "-" + p["origtatripno"].astype(str)
                 + "-" + p["service_date"].astype(str))
    cut(~p.duplicated(["run_id", "vehicle_ts"], keep="first"), REASON_DUPLICATE_FIX)  # sorted by pdist within a time
    gone = np.zeros(len(p), dtype=bool)
    if dropped_runs is not None and len(dropped_runs) and len(p):
        first = p.groupby("run_id")["vehicle_ts"].transform("min").dt.tz_convert(archive.CHICAGO).dt.strftime("%H:%M")
        for e in dropped_runs.to_dict("records"):
            one = (
                (p["route"] == str(e["route"])) & (p["pid"] == str(e["pid"])) & (p["vehicle_id"] == str(e["vehicle_id"]))
                & (p["service_date"] == str(e["service_date"]))
                & (first >= str(e["first_arrival_from"])) & (first <= str(e["first_arrival_to"]))
            )
            gone |= one.to_numpy(dtype=bool)
    cut(~gone, REASON_RUN_UNOBSERVED)
    if len(p):
        fixes = p.sort_values(["run_id", "vehicle_ts"], kind="stable").reset_index(drop=True)[archive.CLEAN_FIX_COLUMNS]
        for c in ("route", "pid", "vehicle_id", "run_id", "service_date"):
            fixes[c] = fixes[c].astype("object")
    else:
        fixes = _empty_fixes()
    archive._record_qa(con, day, "clean", n, len(fixes), reasons)
    return fixes


def _pace(d: np.ndarray, t: np.ndarray, lead: bool) -> float:
    """Seconds per foot from the run's first (``lead``) or last fix to the nearest fix at least ``PACE_SPAN_FT`` away."""
    d0, t0 = (d[0], t[0]) if lead else (d[-1], t[-1])
    far = np.flatnonzero((d - d0 if lead else d0 - d) >= PACE_SPAN_FT)
    if not len(far):
        return _SEC_PER_FT_DEFAULT
    k = far[0] if lead else far[-1]
    return abs(t[k] - t0) / abs(d[k] - d0)


def extrapolate_ends(
    con: duckdb.DuckDBPyConnection, day: str, fixes: pd.DataFrame, arrivals: pd.DataFrame, pattern_stops: pd.DataFrame
) -> pd.DataFrame:
    """Arrivals before each run's first fix and after its last (``ARRIVAL_COLUMNS``, the added ones only; Method 5).

    Only runs with at least one arrival in ``arrivals``. Candidates are the stops before the first fix's ``pdist``
    and those at or past the last fix's; each is timed from that fix at the run's pace (``_pace``). Stage
    ``extrapolate`` drops, in order, a stop the run already has an arrival at and one more than
    ``MAX_EXTRAPOLATION_S`` from the fix. ``bracket_gap_s`` is NaN.
    """
    mansueto_raw.check_db(con)
    stops = pattern_stops.sort_values(["pid", "stop_rank"], kind="stable").reset_index(drop=True)
    by_pid = {pid: (g["pdist_ft"].to_numpy(dtype="float64"), g.index.to_numpy(), g["stpid"].to_numpy())
              for pid, g in stops.groupby("pid", sort=False)}
    done = set(zip(arrivals["run_id"], arrivals["stpid"]))
    f = fixes[fixes["run_id"].isin(set(arrivals["run_id"]))].sort_values(["run_id", "vehicle_ts"], kind="stable")
    run, pid = f["run_id"].to_numpy(), f["pid"].to_numpy()
    d_all, t_all = f["pdist"].to_numpy(dtype="float64"), _seconds(f["vehicle_ts"]) if len(f) else np.empty(0)
    starts = np.flatnonzero(np.r_[True, run[1:] != run[:-1]]) if len(f) else np.empty(0, dtype=int)
    ends = np.r_[starts[1:], len(f)].astype(int)
    first_row, stop_row, when = [], [], []
    n = have = over = 0
    for a, b in zip(starts, ends):
        if pid[a] not in by_pid:
            continue
        at, index, names = by_pid[pid[a]]
        d, t = d_all[a:b], t_all[a:b]
        for lead in (True, False):
            d0, t0 = (d[0], t[0]) if lead else (d[-1], t[-1])
            seconds = np.abs(at - d0) * _pace(d, t, lead)
            for i in np.flatnonzero(at < d0 if lead else at >= d0):
                n += 1
                if (run[a], names[i]) in done:
                    have += 1
                elif seconds[i] > MAX_EXTRAPOLATION_S:
                    over += 1
                else:
                    done.add((run[a], names[i]))
                    first_row.append(a)
                    stop_row.append(index[i])
                    when.append(t0 - seconds[i] if lead else t0 + seconds[i])
    runs = f.iloc[first_row][["route", "pid", "vehicle_id", "run_id", "service_date"]].reset_index(drop=True)
    st = stops.loc[stop_row, ["stpid", "seq", "stop_rank", "rtdir", "pdist_ft"]].reset_index(drop=True)
    added = pd.concat([runs, st.rename(columns={"pdist_ft": "stop_pdist_ft"})], axis=1)
    added["arrival_time"] = pd.to_datetime(np.round(np.asarray(when, dtype="float64") * 1e6).astype("int64"), unit="us", utc=True)
    if len(arrivals):
        added["arrival_time"] = added["arrival_time"].astype(arrivals["arrival_time"].dtype)
    added["bracket_gap_s"] = np.full(len(added), np.nan, dtype="float64")
    added = added[archive.ARRIVAL_COLUMNS]
    for c in ("seq", "stop_rank"):
        added[c] = added[c].astype("int64")
    added["stop_pdist_ft"] = added["stop_pdist_ft"].astype("float64")
    archive._record_qa(
        con, day, "extrapolate", n, len(added), {REASON_ALREADY_ARRIVED: have, REASON_OVER_MAX_EXTRAPOLATION: over}
    )
    return added


def unreported_sections(day: str, fixes: pd.DataFrame, pattern_stops: pd.DataFrame) -> tuple[pd.DataFrame, set]:
    """The day's unreported sections (``SECTION_COLUMNS``) and the (route, direction, stop) keys inside them (Method 6).

    On each pid, the day's fixes sorted by ``pdist``: two neighbours at least ``MIN_SECTION_FT`` apart that at least
    ``MIN_CROSSING_RUNS`` pairs of consecutive fixes of one run span, whatever the time between them. A stop of the
    pattern more than ``MAX_STOP_PING_DISTANCE_FT`` from both ends is unreported.
    """
    keys: set = set()
    rows = []
    f = fixes.sort_values(["run_id", "vehicle_ts"], kind="stable")
    for pid, g in f.groupby("pid", sort=True):
        d = g["pdist"].to_numpy()
        at = np.sort(d)
        wide = np.flatnonzero(np.diff(at) >= MIN_SECTION_FT)
        if not len(wide):
            continue
        run = g["run_id"].to_numpy()
        same = run[:-1] == run[1:]
        p0, p1 = d[:-1], d[1:]
        route = str(g["route"].iloc[0])
        st = pattern_stops[pattern_stops["pid"] == pid]
        for lo, hi in zip(at[wide], at[wide + 1]):
            crossing = int((same & (p0 <= lo) & (p1 >= hi)).sum())
            if crossing < MIN_CROSSING_RUNS:
                continue
            inside = st[(st["pdist_ft"] > lo + MAX_STOP_PING_DISTANCE_FT) & (st["pdist_ft"] < hi - MAX_STOP_PING_DISTANCE_FT)]
            keys |= {(route, str(r), str(s)) for r, s in zip(inside["rtdir"], inside["stpid"])}
            rows.append({"service_date": day, "route": route, "pattern_id": str(pid), "from_ft": float(lo), "to_ft": float(hi),
                         "runs": crossing, "stops": len(inside)})
    sections = _empty_sections()
    if rows:
        sections = pd.DataFrame(rows, columns=SECTION_COLUMNS).astype(sections.dtypes.to_dict())
        sections = sections.sort_values(["service_date", "pattern_id", "from_ft"], kind="stable").reset_index(drop=True)
    return sections, keys


def drop_unreported(
    con: duckdb.DuckDBPyConnection, day: str, fixes: pd.DataFrame, arrivals: pd.DataFrame, pattern_stops: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(the arrivals kept, the day's sections): arrivals at an unreported (route, direction, stop) dropped from every
    pattern, extrapolated ones too. Stage ``unreported``: arrivals in, arrivals kept out (``unreported_section``)."""
    mansueto_raw.check_db(con)
    sections, keys = unreported_sections(day, fixes, pattern_stops)
    if keys and len(arrivals):
        bad = np.array([k in keys for k in zip(arrivals["route"].astype(str), arrivals["rtdir"].astype(str), arrivals["stpid"].astype(str))])
    else:
        bad = np.zeros(len(arrivals), dtype=bool)
    kept = arrivals[~bad].reset_index(drop=True)
    archive._record_qa(con, day, "unreported", len(arrivals), len(kept), {REASON_UNREPORTED_SECTION: int(bad.sum())})
    return kept, sections


def qa(con: duckdb.DuckDBPyConnection, day: str) -> pd.DataFrame:
    """The day's QA rows, stages in ``SERVICE_DAY_STAGES`` order."""
    q = mansueto_raw.qa(con, day)
    order = {s: i for i, s in enumerate(SERVICE_DAY_STAGES)}
    q = q.assign(_o=q["stage"].map(order)).sort_values("_o", kind="stable").drop(columns="_o")
    return q.reset_index(drop=True)


def build_day(
    day: str, routes: list[str], csv_dir: Path, stop_table: pd.DataFrame, dropped_runs: pd.DataFrame | None
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """(arrivals in ``ARRIVAL_COLUMNS``, QA, sections) of one service day, on its own connection (Method 1 to 6)."""
    con = mansueto_raw.open_db()
    try:
        positions = read_positions(con, day, routes, csv_dir)
        fixes = clean_fixes(con, day, positions, stop_table, dropped_runs)
        pattern_stops = gtfs.pattern_stops_on(stop_table, day)
        pairs = mansueto_raw.fix_pairs(con, day, fixes)
        between = archive.impute_arrivals(con, day, pairs, pattern_stops)
        ends = extrapolate_ends(con, day, fixes, between, pattern_stops)
        both = pd.concat([x for x in (between, ends) if len(x)], ignore_index=True) if len(between) or len(ends) else between
        kept, sections = drop_unreported(con, day, fixes, both, pattern_stops)
        return kept, qa(con, day), sections
    finally:
        con.close()
