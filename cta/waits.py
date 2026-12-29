"""Wait-time distributions at a stop, by day type and Chicago hour (specs/wait-time-distribution.md).

The wait is the **rider's wait**: a rider turns up at a uniformly random moment and waits for the next bus of the
route and direction at that stop, so a long gap weighs by its length. Three steps, each with a QA table
(``WAIT_QA_COLUMNS``: per route, stage, reason; ``cta.qa.qa_rows``):

- ``headways(view, pattern_stops, dated_stops=)`` takes run-level rows (``WAIT_INPUT_COLUMNS``, as ``cta.views.read_run_level``
  returns them: one source per route and date, stop windows applied), drops arrivals that cannot be a rider's next
  bus or come from a run list known to be incomplete (stage ``wait_arrivals``), and pairs each kept arrival with the
  next one at its stop key (``cta.views.STOP_KEY``), across service dates, dropping pairs that are not a headway
  (stage ``headways``).
- ``wait_cells(headways)`` cuts each headway into rider-time pieces at UTC hour boundaries (Chicago's clock hours,
  its offsets being whole hours), files each piece under the Chicago date and hour of its start, and summarises each
  cell (stop key, source, ``cta.calendar.day_type``, hour range): rider-weighted mean wait with a t-interval over its
  service days (ADR-018), even-spacing wait, exact percentiles, shares over 10 and 15 minutes, a 60 s histogram
  (stage ``wait_cells``). No cell is dropped or flagged for its size (ADR-018 point 2); ``wait_cells`` never pools
  sources or day types (ADR-017).
- ``pool_cells(cells, histogram, pool)`` builds a pool of day types, such as ``Tue-Thu``, from stored day cells
  (ADR-021): the cells of one stop key, source and hour range over the pool's days, with the ADR-018 interval from
  three sums each cell carries (stages ``wait_pool`` and ``wait_pool_members``; specs/pooled-wait-cells.md).

Archive days are held back (``ARCHIVE_HELD_BACK``) until the event-day item and the 180 s cap item land. Numbers,
not rider text (ADR-002). The interval covers only the sampling of days, not missing runs (ADR-018 point 4).
"""

from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd
from scipy import stats

from cta import calendar
from cta.archive import REASON_SPANS_KNOWN_GAP
from cta.qa import QA_COLUMNS, qa_rows
from cta.views import SOURCE_ARCHIVE, SOURCE_MANSUETO, SOURCE_MANSUETO_RAW, STOP_KEY

TZ = "America/Chicago"

WAIT_INPUT_COLUMNS = STOP_KEY + ["pattern_id", "stop_sequence_index", "arrival_time", "service_date", "source"]
HEADWAY_COLUMNS = STOP_KEY + ["source", "prev_arrival_time", "arrival_time", "headway_s"]
WAIT_QA_COLUMNS = ["route"] + QA_COLUMNS

ARCHIVE_HELD_BACK = True  # 2026-10-11 ran under temporary pids, unflagged (docs/2026-11-15-routes-8-65-66-run-level-qa.md); the 180 s cap's holes raise waits up to +31% (docs/2026-12-03-archive-bracket-cap-arrival-holes.md). False when TODO "Event days" and the Foundation 180 s cap item land
MAX_HEADWAY_S = 7200  # fixture days 2025-10-14, 2025-12-02: daytime gaps reach 67.5 min, last-to-first bus 194 to 295 min; owner 2026-11-30: overnight waits are not of interest
WAIT_INTERVAL_LEVEL = 0.95  # nominal; measured coverage about 90% at 3 or 4 days over 06:00 to 19:59 (docs/2026-12-01-route-65-wait-uncertainty.md; ADR-018)
WAIT_BIN_S = 60  # histogram bin: arrival times resolve to about a minute (ADR-014 point 2)
WAIT_QUANTILES = (0.5, 0.75, 0.9, 0.95)  # the first results' 90th percentile; the 95th as for travel time
WAIT_OVER_MINUTES = (10, 15)  # the first results' "riders waiting over 15 min" and its 10-minute companion

STAGE_ARRIVALS = "wait_arrivals"
STAGE_HEADWAYS = "headways"
STAGE_CELLS = "wait_cells"
STAGE_POOL = "wait_pool"
STAGE_POOL_MEMBERS = "wait_pool_members"

REASON_RUN_LIST_INCOMPLETE = "run_list_incomplete"  # a mansueto row with service_date before cta.calendar.RETIRED_PID_FREE_FROM[route]: the parquets lack runs under retired pids
REASON_ARCHIVE_HELD_BACK = "archive_held_back"  # an archive row while ARCHIVE_HELD_BACK holds
REASON_LAST_STOP_ARRIVAL = "last_stop_arrival"  # at its pattern's largest stop_rank: a terminating bus takes no rider onward (owner, 2026-12-05)
ARRIVAL_REASONS = (REASON_RUN_LIST_INCOMPLETE, REASON_ARCHIVE_HELD_BACK, REASON_LAST_STOP_ARRIVAL)  # first that applies
REASON_SOURCE_CHANGE = "source_change"  # the pair's two sources differ: two imputations, and handoff days lose arrivals
REASON_SERVICE_BREAK = "service_break"  # headway_s > MAX_HEADWAY_S: end of service, not a wait
HEADWAY_REASONS = (REASON_SPANS_KNOWN_GAP, REASON_SOURCE_CHANGE, REASON_SERVICE_BREAK)  # first that applies; spans_known_gap as cta.archive.fix_pairs names it
REASON_NO_RIDER_TIME = "no_rider_time"  # no piece of positive length inside the date window and hours
CELL_REASONS = (REASON_NO_RIDER_TIME,)
REASON_MERGED_INTO_POOL = "merged_into_pool"  # a member cell folded into a pool cell beside another member
POOL_REASONS = (REASON_MERGED_INTO_POOL,)
REASON_MISSING_MEMBER = "missing_member_day_type"  # a pool cell without a cell of every member; still returned
POOL_MEMBER_REASONS = (REASON_MISSING_MEMBER,)

QUANTILE_COLUMNS = [f"p{round(q * 100)}_wait_s" for q in WAIT_QUANTILES]
SHARE_COLUMNS = [f"share_over_{m}_min" for m in WAIT_OVER_MINUTES]
CELL_KEY = STOP_KEY + ["source", "day_type", "hour_from", "hour_to"]
POOL_SUM_COLUMNS = ["sum_resid_sq", "sum_rider_sq", "sum_rider_resid"]  # per date d: (M_d - R x_d)^2 s^4, x_d^2 s^2, x_d (M_d - R x_d) s^3
WAIT_CELL_COLUMNS = CELL_KEY + ["n_days", "n_headways", "rider_s", "mean_wait_s", "mean_wait_lo_s", "mean_wait_hi_s",
                                "even_wait_s"] + QUANTILE_COLUMNS + SHARE_COLUMNS + POOL_SUM_COLUMNS
WAIT_HISTOGRAM_COLUMNS = CELL_KEY + ["bin_start_s", "share"]

_NS = 1_000_000_000
_HOUR_NS = 3600 * _NS
_BIN_NS = WAIT_BIN_S * _NS
_INT_COLUMNS = ("hour_from", "hour_to", "n_days", "n_headways")
_CDF_TOLERANCE = 1e-9  # relative to rider time: a mass that equals a quantile's target up to float rounding reaches it


# --- shared helpers ----------------------------------------------------------------------------------


def _empty_qa() -> pd.DataFrame:
    qa = pd.DataFrame({c: pd.Series(dtype="object") for c in WAIT_QA_COLUMNS})
    for c in ("rows_in", "rows_out", "count"):
        qa[c] = qa[c].astype("int64")
    return qa


def _qa_frame(rows: list[dict]) -> pd.DataFrame:
    if not rows:
        return _empty_qa()
    qa = pd.DataFrame(rows, columns=WAIT_QA_COLUMNS)
    for c in ("rows_in", "rows_out", "count"):
        qa[c] = qa[c].astype("int64")
    return qa


def _stage_qa(stage: str, routes, rows_in: dict, rows_out: dict, reasons: np.ndarray, reason_routes: np.ndarray,
              names: tuple[str, ...]) -> list[dict]:
    """``qa_rows`` per route, routes in sorted order; ``reasons`` holds one reason ('' for kept) per row of ``reason_routes``."""
    frame = pd.DataFrame({"route": reason_routes, "reason": reasons})
    counts = frame[frame["reason"] != ""].groupby(["route", "reason"]).size()
    out = []
    for route in sorted(routes):
        per = {r: int(counts.get((route, r), 0)) for r in names}
        out += [{"route": route, **row} for row in qa_rows(stage, rows_in.get(route, 0), rows_out.get(route, 0), per)]
    return out


def _check_columns(frame: pd.DataFrame, columns: list[str], not_null: list[str], name: str) -> None:
    missing = [c for c in columns if c not in frame.columns]
    if missing:
        raise ValueError(f"{name} needs columns {missing}")
    nulls = [c for c in not_null if frame[c].isna().any()]
    if nulls:
        raise ValueError(f"{name}: null values in {nulls}")


def _ns(values: pd.Series) -> np.ndarray:
    """Nanoseconds since the epoch of tz-aware (or UTC-naive) times, any unit, as int64."""
    ts = pd.to_datetime(values, utc=True)
    return ts.dt.tz_localize(None).dt.as_unit("ns").to_numpy().view("int64")


def _utc_series(ns: np.ndarray) -> pd.Series:
    return pd.Series(pd.to_datetime(np.asarray(ns, dtype="int64"), unit="ns", utc=True)).dt.as_unit("ns")


def _strings(values) -> pd.Series:
    return pd.Series(values, dtype="object").astype(str)


# --- headways (Methods 2 to 4) ---------------------------------------------------------------------


def _empty_headways() -> pd.DataFrame:
    out = pd.DataFrame({c: _strings([]) for c in STOP_KEY + ["source"]})
    out["prev_arrival_time"] = _utc_series(np.array([], dtype="int64"))
    out["arrival_time"] = _utc_series(np.array([], dtype="int64"))
    out["headway_s"] = pd.Series(dtype="float64")
    return out[HEADWAY_COLUMNS]


def _last_ranks(pattern_stops: pd.DataFrame) -> pd.Series:
    """Largest ``stop_rank`` per pattern id (str): its last stop (ADR-008)."""
    if len(pattern_stops) == 0:
        return pd.Series(dtype="int64")
    return pattern_stops.assign(pid=pattern_stops["pid"].astype(str)).groupby("pid")["stop_rank"].max().astype("int64")


def _dated_last_ranks(dated_stops: pd.DataFrame, pid: pd.Series, service_date: pd.Series) -> np.ndarray:
    """Largest ``stop_rank`` in force on each row's service date for its pid, from a dated stop table
    (``cta.gtfs.PATTERN_STOP_TABLE_COLUMNS``; ADR-024). Raises ``ValueError`` naming the pid and day of a row with no
    period of its pid in force that day."""
    periods = (
        dated_stops.assign(pid=dated_stops["pid"].astype(str))
        .groupby(["pid", "valid_from", "valid_to"], sort=False)["stop_rank"].max().reset_index()
    )
    keys = pd.DataFrame({"pid": pid.astype(str).to_numpy(), "day": service_date.astype(str).to_numpy()})
    lookup: dict[tuple[str, str], int] = {}
    by_pid = {p: g for p, g in periods.groupby("pid", sort=False)}
    for p, day in keys.drop_duplicates().itertuples(index=False):
        g = by_pid[p]
        hit = g[(g["valid_from"].astype(str) <= day) & (g["valid_to"].astype(str) >= day)]
        if hit.empty:
            raise ValueError(f"headways: no pattern in force for pid {p} on {day} in dated_stops")
        lookup[(p, day)] = int(hit["stop_rank"].max())
    return np.array([lookup[k] for k in zip(keys["pid"], keys["day"])], dtype="float64")


def headways(view: pd.DataFrame, pattern_stops: pd.DataFrame, *, dated_stops: pd.DataFrame | None = None,
             index: dict | None = None, hold_archive: bool = ARCHIVE_HELD_BACK) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Headways per stop key from run-level rows, and the QA table of stages ``wait_arrivals`` and ``headways``.

    ``view`` holds at least ``WAIT_INPUT_COLUMNS`` (other columns are ignored); ``pattern_stops`` is
    ``cta.bustracker.pattern_stops_table`` of every ``pattern_id`` it is asked about (below). ``dated_stops`` is a
    dated stop table (``cta.gtfs.load_pattern_stops()``, ADR-024): a ``mansueto_raw`` row whose pid is in it takes its
    last stop from the period in force on its ``service_date``, and every other row from ``pattern_stops``
    (specs/raw-ping-rebuild.md Method 5). ``index`` is the archive index whose ``known_gaps`` windows
    (``cta.calendar.known_gaps``) a headway with an archive arrival may not overlap.

    Method 3: a row leaves, for the first reason that applies, as ``run_list_incomplete`` (a ``mansueto`` row whose
    ``service_date`` is before ``cta.calendar.RETIRED_PID_FREE_FROM[route]``: the dated tables hold every retired pid, so a
    raw date is complete; specs/raw-ping-rebuild.md Method 4), ``archive_held_back`` (an archive row while
    ``hold_archive``) or ``last_stop_arrival`` (at its pattern's largest ``stop_rank``, dated as above). Method 4: per stop key, kept arrivals sorted by
    ``arrival_time`` across service dates pair with the next; a pair leaves as ``spans_known_gap`` (an archive arrival
    and a window with a < its end and b > its start), ``source_change`` or ``service_break`` (over ``MAX_HEADWAY_S``).
    A pair at equal times is a 0 s headway. The ``headways`` stage's rows in are kept arrivals minus stop keys.

    Returns ``HEADWAY_COLUMNS`` (ids and source str, times ``datetime64[ns, UTC]``, ``headway_s`` float64) sorted by
    STOP_KEY and ``arrival_time``, and the QA table (``WAIT_QA_COLUMNS``): per stage, one row per route of ``view``.
    Raises ``ValueError`` on a ``pattern_id`` of a row left to ``pattern_stops`` and absent from it, on a dated row with
    no period in force on its day (naming pid and day), or on a null key, date, time or source.
    """
    _check_columns(view, WAIT_INPUT_COLUMNS, STOP_KEY + ["service_date", "arrival_time", "source"], "headways")
    if len(view) == 0:
        return _empty_headways(), _empty_qa()
    last_rank = _last_ranks(pattern_stops)
    pid = view["pattern_id"].astype(object).where(view["pattern_id"].notna(), None).reset_index(drop=True)
    source = _strings(view["source"].to_numpy())
    service_date = _strings(view["service_date"].to_numpy()).str[:10]
    dated = np.zeros(len(view), dtype=bool)
    if dated_stops is not None and len(dated_stops):
        dated = ((source == SOURCE_MANSUETO_RAW) & pid.astype(str).isin(set(dated_stops["pid"].astype(str)))).to_numpy()
    unknown = sorted({str(p) for p, d in zip(pid, dated) if not d and (p is None or str(p) not in last_rank.index)})
    if unknown:
        raise ValueError(f"headways: pattern ids not in pattern_stops: {unknown[:10]}")

    v = pd.DataFrame({c: _strings(view[c].to_numpy()) for c in STOP_KEY + ["source"]})
    v["service_date"] = service_date
    v["t"] = _ns(view["arrival_time"].reset_index(drop=True))
    rank = pd.to_numeric(view["stop_sequence_index"], errors="coerce").to_numpy(dtype="float64")
    last = np.full(len(view), np.nan)
    if (~dated).any():
        last[~dated] = pid[~dated].astype(str).map(last_rank).to_numpy(dtype="float64")
    if dated.any():
        last[dated] = _dated_last_ranks(dated_stops, pid[dated], service_date[dated])
    at_last = rank == last

    # Method 3: arrivals, first reason that applies
    cut = v["route"].map(calendar.RETIRED_PID_FREE_FROM)
    run_list = (cut.notna() & (v["service_date"] < cut.fillna("")) & (v["source"] == SOURCE_MANSUETO)).to_numpy()
    held = (v["source"] == SOURCE_ARCHIVE).to_numpy() & bool(hold_archive)
    reason = np.select([run_list, held, at_last], list(ARRIVAL_REASONS), default="")
    routes = sorted(v["route"].unique())
    rows_in = v.groupby("route").size().to_dict()
    keep = reason == ""
    kept = v[keep].sort_values(STOP_KEY + ["t"], kind="stable").reset_index(drop=True)
    kept_n = kept.groupby("route").size().to_dict()
    qa = _stage_qa(STAGE_ARRIVALS, routes, rows_in, kept_n, reason, v["route"].to_numpy(), ARRIVAL_REASONS)

    # Method 4: consecutive kept arrivals per stop key
    gid = kept.groupby(STOP_KEY, sort=False).ngroup().to_numpy()
    b_idx = np.flatnonzero(gid[1:] == gid[:-1]) + 1
    a_idx = b_idx - 1
    t, src = kept["t"].to_numpy(), kept["source"].to_numpy()
    a, b = t[a_idx], t[b_idx]
    sa, sb = src[a_idx], src[b_idx]
    headway_s = (b - a) / _NS
    spans = np.zeros(len(b_idx), dtype=bool)
    gaps = calendar.known_gaps(index)
    for start, end in zip(gaps["start"], gaps["end"]):
        spans |= (a < pd.Timestamp(end).as_unit("ns").value) & (b > pd.Timestamp(start).as_unit("ns").value)
    spans &= (sa == SOURCE_ARCHIVE) | (sb == SOURCE_ARCHIVE)
    pair_reason = np.select([spans, sa != sb, headway_s > MAX_HEADWAY_S], list(HEADWAY_REASONS), default="")
    pair_routes = kept["route"].to_numpy()[b_idx]
    keys_n = kept.drop_duplicates(STOP_KEY).groupby("route").size().to_dict()
    pairs_in = {r: kept_n.get(r, 0) - keys_n.get(r, 0) for r in routes}
    ok = pair_reason == ""
    pairs_out = pd.Series(pair_routes[ok]).value_counts().to_dict() if ok.any() else {}
    qa += _stage_qa(STAGE_HEADWAYS, routes, pairs_in, pairs_out, pair_reason, pair_routes, HEADWAY_REASONS)

    sel = b_idx[ok]
    out = pd.DataFrame({c: _strings(kept[c].to_numpy()[sel]) for c in STOP_KEY + ["source"]})
    out["prev_arrival_time"] = _utc_series(a[ok])
    out["arrival_time"] = _utc_series(b[ok])
    out["headway_s"] = headway_s[ok].astype("float64")
    return out[HEADWAY_COLUMNS], _qa_frame(qa)


# --- wait cells (Methods 5 to 7) ---------------------------------------------------------------------


def _hour_ranges(hours: list[tuple[int, int]] | None) -> list[tuple[int, int]]:
    """``hours`` validated: each (hour_from, hour_to) with 0 <= hour_from < hour_to <= 24, none overlapping."""
    if hours is None:
        return [(h, h + 1) for h in range(24)]
    ranges = []
    for item in hours:
        if len(item) != 2 or not all(isinstance(x, (int, np.integer)) and not isinstance(x, bool) for x in item):
            raise ValueError(f"hours: {item!r} is not a pair of integer hours")
        hf, ht = int(item[0]), int(item[1])
        if not 0 <= hf < ht <= 24:
            raise ValueError(f"hours: {item!r} needs 0 <= hour_from < hour_to <= 24")
        ranges.append((hf, ht))
    ordered = sorted(ranges)
    for (_, prev_to), (nxt_from, _) in zip(ordered, ordered[1:]):
        if nxt_from < prev_to:
            raise ValueError(f"hours: ranges overlap: {ranges}")
    return ranges


def _chicago_midnight_ns(day, name: str, *, plus_days: int = 0) -> int:
    try:
        date = dt.date.fromisoformat(str(day)[:10])
    except ValueError:
        raise ValueError(f"{name} must be an ISO date (YYYY-MM-DD), got {day!r}") from None
    stamp = pd.Timestamp(date + dt.timedelta(days=plus_days)).tz_localize(TZ).tz_convert("UTC")
    return int(stamp.as_unit("ns").value)


def _empty_cells() -> pd.DataFrame:
    out = pd.DataFrame({c: _strings([]) for c in STOP_KEY + ["source", "day_type"]})
    for c in WAIT_CELL_COLUMNS[len(STOP_KEY) + 2:]:
        out[c] = pd.Series(dtype="int64" if c in _INT_COLUMNS else "float64")
    return out[WAIT_CELL_COLUMNS]


def _empty_histogram() -> pd.DataFrame:
    out = pd.DataFrame({c: _strings([]) for c in STOP_KEY + ["source", "day_type"]})
    for c in ("hour_from", "hour_to", "bin_start_s"):
        out[c] = pd.Series(dtype="int64")
    out["share"] = pd.Series(dtype="float64")
    return out[WAIT_HISTOGRAM_COLUMNS]


def _pieces(a: np.ndarray, b: np.ndarray, lo: int | None, hi: int | None) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Rider-time pieces of headways (a, b) clipped to [lo, hi), cut at UTC hours: (headway index, s, e, hour index k)."""
    ac = a if lo is None else np.maximum(a, lo)
    bc = b if hi is None else np.minimum(b, hi)
    live = np.flatnonzero(bc > ac)
    ac, bc = ac[live], bc[live]
    k0 = ac // _HOUR_NS
    k1 = -(-bc // _HOUR_NS)
    n = k1 - k0
    rep = np.repeat(np.arange(len(live)), n)
    k = k0[rep] + (np.arange(int(n.sum())) - np.repeat(np.cumsum(n) - n, n))
    s = np.maximum(ac[rep], k * _HOUR_NS)
    e = np.minimum(bc[rep], (k + 1) * _HOUR_NS)
    return live[rep], s, e, k


def _cdf_events(cell: np.ndarray, lo_w: np.ndarray, hi_w: np.ndarray) -> dict:
    """Each cell's wait CDF, piecewise linear: a piece adds slope 1 on [lo_w, hi_w] (waits in s).

    Returns the events sorted by cell then wait: ``x`` (s), ``mass`` (rider seconds with wait <= x),
    ``slope`` (pieces active just before x) and ``start`` (each cell's first event).
    """
    c = np.concatenate([cell, cell])
    x_ns = np.concatenate([lo_w, hi_w])
    d = np.concatenate([np.ones(len(cell), dtype="int64"), -np.ones(len(cell), dtype="int64")])
    order = np.lexsort((x_ns, c))
    c, x_ns, d = c[order], x_ns[order], d[order]
    first = np.r_[True, c[1:] != c[:-1]]
    slope = np.r_[0, np.cumsum(d)[:-1]]  # every cell's slopes sum to 0, so the running sum restarts at 0 per cell
    dx = np.r_[0.0, np.diff(x_ns) / _NS]
    dx[first] = 0.0
    mass = pd.Series(slope * dx).groupby(c).cumsum().to_numpy()
    return {"cell": c, "x": x_ns / _NS, "mass": mass, "slope": slope, "start": np.flatnonzero(first)}


def _quantiles(ev: dict, rider: np.ndarray, q: float) -> np.ndarray:
    """Per cell, the smallest w with P(wait <= w) >= q; on a flat stretch, its lower end."""
    target = q * rider
    reached = ev["mass"] >= target[ev["cell"]] - _CDF_TOLERANCE * rider[ev["cell"]]
    pos = np.where(reached, np.arange(len(reached)), len(reached))
    j = np.minimum.reduceat(pos, ev["start"])
    j = np.where(j >= len(reached), np.r_[ev["start"][1:], len(reached)] - 1, j)  # never: the last mass is rider time
    j = np.maximum(j, ev["start"] + 1)
    x0, m0, slope = ev["x"][j - 1], ev["mass"][j - 1], ev["slope"][j]
    step = np.divide(target - m0, slope, out=np.zeros(len(j)), where=slope > 0)
    return np.clip(x0 + np.maximum(step, 0.0), x0, ev["x"][j])


def _cdf_at(ev: dict, cells: np.ndarray, w: np.ndarray) -> np.ndarray:
    """Rider seconds with wait <= w in cell ``cells[i]`` (w in s), by interpolating each cell's events."""
    start = ev["start"]
    stop = np.r_[start[1:], len(ev["x"])] - 1
    xmin, xmax = ev["x"][start][cells], ev["x"][stop][cells]
    span = float(ev["x"].max() - ev["x"].min()) + 1.0 if len(ev["x"]) else 1.0
    key = ev["x"] + ev["cell"] * span - ev["x"].min()  # one increasing axis: cell c's waits sit in [c * span, (c + 1) * span)
    query = np.clip(w, xmin, xmax) + cells * span - ev["x"].min()
    return np.interp(query, key, ev["mass"])


def wait_cells(headways: pd.DataFrame, *, start: str | None = None, end: str | None = None,
               hours: list[tuple[int, int]] | None = None) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Rider-wait cells, their histograms and the QA table of stage ``wait_cells`` (rows are headways).

    ``headways`` is ``headways()`` output (``HEADWAY_COLUMNS``). Method 5: each headway (a, b) is clipped to
    [``start`` 00:00, ``end`` + 1 day 00:00) Chicago (inclusive ISO dates; ``None`` leaves a side open), cut at UTC
    hour boundaries, and each piece [s, e) takes the Chicago date and hour of s; pieces outside ``hours`` leave. A
    headway left with no piece is ``no_rider_time``. Method 6: cells by STOP_KEY, ``source``, ``day_type`` of the
    piece's date (``cta.calendar.day_type``) and hour range (``hours=None``: 24 one-hour cells; else one cell per
    (hour_from, hour_to), hour_to exclusive). A piece gives waits uniform on [b - e, b - s] with weight e - s.
    Method 7: ``mean_wait_lo_s`` and ``mean_wait_hi_s`` from a t-interval at ``WAIT_INTERVAL_LEVEL`` with the Chicago
    date as the unit, the lower bound floored at 0, both NaN for one day. ``POOL_SUM_COLUMNS`` are sums over the same
    dates that let ``pool_cells`` build a pool's interval (specs/pooled-wait-cells.md Method 1).

    Returns ``WAIT_CELL_COLUMNS`` (one row per cell with rider time, sorted by STOP_KEY, source, ``DAY_TYPES`` order,
    hour_from), ``WAIT_HISTOGRAM_COLUMNS`` (one row per cell and ``WAIT_BIN_S`` bin from 0 to the last bin with a
    positive share; shares sum to 1) and the QA table (``WAIT_QA_COLUMNS``, one row per route of ``headways``).
    Raises ``ValueError`` on a null key, source, time or ``headway_s``, a bad date, or a bad or overlapping hour range.
    """
    ranges = _hour_ranges(hours)
    lo = None if start is None else _chicago_midnight_ns(start, "start")
    hi = None if end is None else _chicago_midnight_ns(end, "end", plus_days=1)
    _check_columns(headways, HEADWAY_COLUMNS, HEADWAY_COLUMNS, "wait_cells")
    if len(headways) == 0:
        return _empty_cells(), _empty_histogram(), _empty_qa()

    h = pd.DataFrame({c: _strings(headways[c].to_numpy()) for c in STOP_KEY + ["source"]})
    a = _ns(headways["prev_arrival_time"].reset_index(drop=True))
    b = _ns(headways["arrival_time"].reset_index(drop=True))
    hkey = h.groupby(STOP_KEY + ["source"], sort=True).ngroup().to_numpy()

    hid, s, e, k = _pieces(a, b, lo, hi)
    uk, inv = np.unique(k, return_inverse=True)
    local = pd.DatetimeIndex(pd.to_datetime(uk * _HOUR_NS, unit="ns", utc=True)).tz_convert(TZ)
    dates_u = np.asarray(local.strftime("%Y-%m-%d"))
    rank_of = {d: i for i, d in enumerate(calendar.DAY_TYPES)}
    dtype_u = calendar.day_type(pd.Series(dates_u)).map(rank_of).to_numpy(dtype="int64")
    range_of_hour = np.full(24, -1, dtype="int64")
    for i, (hf, ht) in enumerate(ranges):
        range_of_hour[hf:ht] = i
    rng = range_of_hour[np.asarray(local.hour)][inv]
    inside = rng >= 0
    hid, s, e, rng = hid[inside], s[inside], e[inside], rng[inside]
    date_code = np.unique(dates_u, return_inverse=True)[1][inv][inside]
    day_rank = dtype_u[inv][inside]

    # QA: a headway with no piece left has no rider time
    routes = sorted(h["route"].unique())
    has_time = np.zeros(len(h), dtype=bool)
    has_time[hid] = True
    rows_in = h.groupby("route").size().to_dict()
    rows_out = h.loc[has_time].groupby("route").size().to_dict()
    reason = np.where(has_time, "", REASON_NO_RIDER_TIME)
    qa = _qa_frame(_stage_qa(STAGE_CELLS, routes, rows_in, rows_out, reason, h["route"].to_numpy(), CELL_REASONS))
    if len(hid) == 0:
        return _empty_cells(), _empty_histogram(), qa

    # cells, numbered in output order: (stop key, source), day type rank, hour range
    hour_from = np.array([r[0] for r in ranges], dtype="int64")[rng]
    hour_to = np.array([r[1] for r in ranges], dtype="int64")[rng]
    code = (hkey[hid].astype("int64") * len(calendar.DAY_TYPES) + day_rank) * 25 + hour_from
    _, first_piece, cell = np.unique(code, return_index=True, return_inverse=True)
    n_cells = len(first_piece)

    bb = b[hid]
    w = (e - s) / _NS
    rider = np.bincount(cell, weights=w, minlength=n_cells)
    mid_wait = (2 * bb - s - e) / (2 * _NS)
    numer = np.bincount(cell, weights=w * mid_wait, minlength=n_cells)
    mean_wait = numer / rider
    even = rider / (2 * np.bincount(cell, weights=w / ((bb - a[hid]) / _NS), minlength=n_cells))
    n_headways = np.bincount(np.unique(cell.astype("int64") * len(h) + hid) // len(h), minlength=n_cells)

    # Method 7: per (cell, date) sums, a t-interval over dates
    per_day = pd.DataFrame({"cell": cell, "date": date_code, "x": w, "m": w * mid_wait}).groupby(["cell", "date"], sort=True).sum()
    day_cell = per_day.index.get_level_values("cell").to_numpy()
    n_days = np.bincount(day_cell, minlength=n_cells)
    resid = per_day["m"].to_numpy() - mean_wait[day_cell] * per_day["x"].to_numpy()
    ss = np.bincount(day_cell, weights=resid**2, minlength=n_cells)
    half = np.full(n_cells, np.nan)
    many = n_days > 1
    t = stats.t.ppf((1 + WAIT_INTERVAL_LEVEL) / 2, n_days[many] - 1)
    half[many] = t * np.sqrt(n_days[many] / (n_days[many] - 1) * ss[many]) / rider[many]
    x = per_day["x"].to_numpy()
    rider_sq = np.bincount(day_cell, weights=x**2, minlength=n_cells)
    rider_resid = np.bincount(day_cell, weights=x * resid, minlength=n_cells)

    # percentiles, shares and histogram from each cell's wait CDF
    ev = _cdf_events(cell, bb - e, bb - s)
    all_cells = np.arange(n_cells)
    out = pd.DataFrame({c: _strings(h[c].to_numpy()[hid[first_piece]]) for c in STOP_KEY + ["source"]})
    out["day_type"] = _strings(np.array(calendar.DAY_TYPES, dtype=object)[day_rank[first_piece]])
    out["hour_from"] = hour_from[first_piece]
    out["hour_to"] = hour_to[first_piece]
    out["n_days"] = n_days.astype("int64")
    out["n_headways"] = n_headways.astype("int64")
    out["rider_s"] = rider
    out["mean_wait_s"] = mean_wait
    out["mean_wait_lo_s"] = np.where(many, np.maximum(0.0, mean_wait - half), np.nan)
    out["mean_wait_hi_s"] = np.where(many, mean_wait + half, np.nan)
    out["even_wait_s"] = even
    out["sum_resid_sq"], out["sum_rider_sq"], out["sum_rider_resid"] = ss, rider_sq, rider_resid
    for col, q in zip(QUANTILE_COLUMNS, WAIT_QUANTILES):
        out[col] = _quantiles(ev, rider, q)
    for col, minutes in zip(SHARE_COLUMNS, WAIT_OVER_MINUTES):
        out[col] = np.clip(1.0 - _cdf_at(ev, all_cells, np.full(n_cells, 60.0 * minutes)) / rider, 0.0, 1.0)
    for col in WAIT_CELL_COLUMNS[len(STOP_KEY) + 2:]:
        out[col] = out[col].astype("int64" if col in _INT_COLUMNS else "float64")

    max_wait_ns = np.zeros(n_cells, dtype="int64")
    np.maximum.at(max_wait_ns, cell, bb - s)
    n_bins = -(-max_wait_ns // _BIN_NS)
    bin_cell = np.repeat(all_cells, n_bins)
    bin_k = np.arange(int(n_bins.sum())) - np.repeat(np.cumsum(n_bins) - n_bins, n_bins)
    upper = _cdf_at(ev, bin_cell, (bin_k + 1) * float(WAIT_BIN_S))
    lower = _cdf_at(ev, bin_cell, bin_k * float(WAIT_BIN_S))
    hist = out.loc[bin_cell, CELL_KEY].reset_index(drop=True)
    hist["bin_start_s"] = (bin_k * WAIT_BIN_S).astype("int64")
    hist["share"] = np.maximum(upper - lower, 0.0) / rider[bin_cell]
    return out[WAIT_CELL_COLUMNS], hist[WAIT_HISTOGRAM_COLUMNS], qa


# --- pools of stored day cells (specs/pooled-wait-cells.md) ------------------------------------------


def _pool_members(pool: str, members: tuple[str, ...] | None) -> tuple[str, ...]:
    """The day types ``pool`` holds, validated against ``DAY_TYPES`` and ``WAIT_DAY_POOLS`` (Method 2)."""
    if pool in calendar.DAY_TYPES:
        raise ValueError(f"pool_cells: {pool!r} is a day type, not a pool name")
    adopted = calendar.WAIT_DAY_POOLS.get(pool)
    if members is None:
        if adopted is None:
            raise ValueError(f"pool_cells: {pool!r} is not in WAIT_DAY_POOLS; pass members")
        return adopted
    members = tuple(members)
    if len(members) < 2 or len(set(members)) != len(members) or not set(members) <= set(calendar.DAY_TYPES):
        raise ValueError(f"pool_cells: members need two or more different day types, got {members}")
    if adopted is not None and set(members) != set(adopted):
        raise ValueError(f"pool_cells: {pool!r} is {adopted} in WAIT_DAY_POOLS, got {members}")
    return members


def _member_rows(frame: pd.DataFrame, members: tuple[str, ...], not_null: list[str], name: str) -> pd.DataFrame:
    """The rows of ``frame`` whose day type is a member, checked for nulls, ids and source as str, hours int64."""
    part = frame[frame["day_type"].isin(members)].reset_index(drop=True)
    _check_columns(part, [], not_null, name)
    for c in STOP_KEY + ["source", "day_type"]:
        part[c] = _strings(part[c].to_numpy())
    for c in ("hour_from", "hour_to"):
        part[c] = part[c].astype("int64")
    return part


def pool_cells(cells: pd.DataFrame, histogram: pd.DataFrame, pool: str, *,
               members: tuple[str, ...] | None = None) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """A pool of day types from stored day cells: cells, histograms and the QA table (ADR-021).

    ``cells`` and ``histogram`` are ``wait_cells`` output (or several routes' concatenated). ``members`` defaults to
    ``cta.calendar.WAIT_DAY_POOLS[pool]``; other day types are ignored. One pool cell per (STOP_KEY, ``source``,
    ``hour_from``, ``hour_to``) with a member cell, ``day_type`` = ``pool``, never across stops or hours, whose
    same-date cross-products the sums do not hold. ``n_days``, ``n_headways`` and ``rider_s`` are summed; mean, even
    wait and shares are weighted by ``rider_s``; the interval comes from ``POOL_SUM_COLUMNS``; percentiles are read
    from the pooled ``WAIT_BIN_S`` histogram, linear within a bin, so within one bin of the pool computed whole.
    ``n_headways`` counts a headway once per member it has pieces in, which only an hour range holding both 23:00
    and 00:00 can do.

    Returns ``WAIT_CELL_COLUMNS`` and ``WAIT_HISTOGRAM_COLUMNS`` sorted by STOP_KEY, source, hour_from, hour_to
    (histogram: then bin_start_s), and the QA table (``WAIT_QA_COLUMNS``) of stages ``wait_pool`` (member cells in,
    pool cells out) and ``wait_pool_members`` (pool cells in, those with every member out; all are returned), one
    row per route of ``cells`` at least. Raises ``ValueError`` on a missing column, a null in a member row, a bad
    pool or members, a repeated cell key (two windows' cells cannot be told apart), a member cell whose histogram
    shares do not sum to 1, or a member histogram row without a cell.
    """
    missing = [c for c in WAIT_CELL_COLUMNS if c not in cells.columns]
    if missing:
        hint = ""
        if set(missing) <= set(POOL_SUM_COLUMNS):
            hint = ": cells written before specs/pooled-wait-cells.md, rerun scripts/route_waits.py"
        raise ValueError(f"pool_cells: cells needs columns {missing}{hint}")
    _check_columns(histogram, WAIT_HISTOGRAM_COLUMNS, [], "pool_cells histogram")
    members = _pool_members(pool, members)

    not_null = CELL_KEY + ["n_days", "n_headways", "rider_s", "mean_wait_s", "even_wait_s"] + SHARE_COLUMNS + POOL_SUM_COLUMNS
    c = _member_rows(cells, members, not_null, "pool_cells cells")
    h = _member_rows(histogram, members, CELL_KEY + ["bin_start_s", "share"], "pool_cells histogram")
    if c.duplicated(CELL_KEY).any():
        raise ValueError("pool_cells: two cells share a key (one window passed twice, or the cells of two windows)")
    shares = h.groupby(CELL_KEY, sort=False)["share"].sum().reset_index()
    joined = c[CELL_KEY].merge(shares, on=CELL_KEY, how="outer", indicator=True, sort=False)
    if (joined["_merge"] == "right_only").any():
        raise ValueError("pool_cells: histogram rows of a member day type have no cell")
    off = ~((joined["share"].fillna(0.0) - 1.0).abs() <= _CDF_TOLERANCE)
    if off.any():
        raise ValueError(f"pool_cells: histogram shares of {int(off.sum())} cells do not sum to 1 (rows missing or repeated)")

    if len(cells) == 0:
        return _empty_cells(), _empty_histogram(), _empty_qa()
    routes = sorted(_strings(cells["route"].dropna().to_numpy()).unique())
    key = STOP_KEY + ["source", "hour_from", "hour_to"]
    if len(c) == 0:
        qa = _stage_qa(STAGE_POOL, routes, {}, {}, np.array([], dtype=object), np.array([], dtype=object), POOL_REASONS)
        qa += _stage_qa(STAGE_POOL_MEMBERS, routes, {}, {}, np.array([], dtype=object), np.array([], dtype=object),
                        POOL_MEMBER_REASONS)
        return _empty_cells(), _empty_histogram(), _qa_frame(qa)

    # Method 3: one pool cell per group, numbered in output order
    group = c.groupby(key, sort=True).ngroup().to_numpy()
    _, first, n_members = np.unique(group, return_index=True, return_counts=True)
    n = len(first)

    def total(values: np.ndarray) -> np.ndarray:
        return np.bincount(group, weights=values, minlength=n)

    # Method 4: additive columns and the interval
    rider_i = c["rider_s"].to_numpy(dtype="float64")
    mean_i = c["mean_wait_s"].to_numpy(dtype="float64")
    rider = total(rider_i)
    mean_wait = total(rider_i * mean_i) / rider
    shift = mean_i - mean_wait[group]  # R_i - R'
    rider_sq_i = c["sum_rider_sq"].to_numpy(dtype="float64")
    rider_resid_i = c["sum_rider_resid"].to_numpy(dtype="float64")
    ss = total(c["sum_resid_sq"].to_numpy(dtype="float64") + 2 * shift * rider_resid_i + shift**2 * rider_sq_i)
    n_days = total(c["n_days"].to_numpy()).astype("int64")
    half = np.full(n, np.nan)  # NaN for one day (ADR-018 point 1), as in wait_cells
    many = n_days > 1
    t = stats.t.ppf((1 + WAIT_INTERVAL_LEVEL) / 2, n_days[many] - 1)
    half[many] = t * np.sqrt(n_days[many] / (n_days[many] - 1) * ss[many]) / rider[many]

    out = c.loc[first, STOP_KEY + ["source"]].reset_index(drop=True)
    out["day_type"] = _strings([pool] * n)
    out["hour_from"] = c["hour_from"].to_numpy()[first]
    out["hour_to"] = c["hour_to"].to_numpy()[first]
    out["n_days"] = n_days
    out["n_headways"] = total(c["n_headways"].to_numpy()).astype("int64")
    out["rider_s"] = rider
    out["mean_wait_s"] = mean_wait
    out["mean_wait_lo_s"] = np.where(many, np.maximum(0.0, mean_wait - half), np.nan)
    out["mean_wait_hi_s"] = np.where(many, mean_wait + half, np.nan)
    out["even_wait_s"] = rider / total(rider_i / c["even_wait_s"].to_numpy(dtype="float64"))
    for col in SHARE_COLUMNS:
        out[col] = total(rider_i * c[col].to_numpy(dtype="float64")) / rider
    out["sum_resid_sq"] = ss
    out["sum_rider_sq"] = total(rider_sq_i)
    out["sum_rider_resid"] = total(rider_resid_i + shift * rider_sq_i)

    # Method 5: rider seconds per pool cell and bin, then percentiles from that histogram
    of_cell = c[CELL_KEY].assign(_g=group, _r=rider_i)
    rows = h[CELL_KEY + ["bin_start_s", "share"]].merge(of_cell, on=CELL_KEY, how="inner", sort=False)
    g = rows["_g"].to_numpy()
    k = rows["bin_start_s"].to_numpy(dtype="int64") // WAIT_BIN_S
    mass_i = rows["share"].to_numpy(dtype="float64") * rows["_r"].to_numpy()
    n_bins = np.zeros(n, dtype="int64")
    np.maximum.at(n_bins, g[mass_i > 0], k[mass_i > 0] + 1)
    start = np.cumsum(n_bins) - n_bins
    inside = k < n_bins[g]  # leaves out zero-share rows past the last positive bin
    mass = np.bincount(start[g[inside]] + k[inside], weights=mass_i[inside], minlength=int(n_bins.sum()))
    bin_cell = np.repeat(np.arange(n), n_bins)
    bin_k = np.arange(len(mass)) - start[bin_cell]
    cum = pd.Series(mass).groupby(bin_cell).cumsum().to_numpy()
    for col, q in zip(QUANTILE_COLUMNS, WAIT_QUANTILES):
        target = q * rider
        reached = cum >= target[bin_cell] - _CDF_TOLERANCE * rider[bin_cell]
        j = np.minimum.reduceat(np.where(reached, np.arange(len(cum)), len(cum)), start)  # first bin that reaches q
        step = np.clip((target - (cum[j] - mass[j])) / mass[j], 0.0, 1.0)  # a first-reaching bin has mass
        out[col] = (bin_k[j] + step) * WAIT_BIN_S
    for col in WAIT_CELL_COLUMNS[len(STOP_KEY) + 2:]:
        out[col] = out[col].astype("int64" if col in _INT_COLUMNS else "float64")

    hist = out.loc[bin_cell, CELL_KEY].reset_index(drop=True)
    hist["bin_start_s"] = (bin_k * WAIT_BIN_S).astype("int64")
    hist["share"] = mass / rider[bin_cell]

    # Method 6: QA per route of cells
    member_routes = c["route"].to_numpy()
    member_reason = np.where(pd.Series(group).duplicated().to_numpy(), REASON_MERGED_INTO_POOL, "")
    pool_routes = out["route"].to_numpy()
    pool_reason = np.where(n_members < len(members), REASON_MISSING_MEMBER, "")
    cells_in = c.groupby("route").size().to_dict()
    pools = out.groupby("route").size().to_dict()
    complete = out[pool_reason == ""].groupby("route").size().to_dict()
    qa = _stage_qa(STAGE_POOL, routes, cells_in, pools, member_reason, member_routes, POOL_REASONS)
    qa += _stage_qa(STAGE_POOL_MEMBERS, routes, pools, complete, pool_reason, pool_routes, POOL_MEMBER_REASONS)
    return out[WAIT_CELL_COLUMNS], hist[WAIT_HISTOGRAM_COLUMNS], _qa_frame(qa)
