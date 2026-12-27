"""Dated pattern stop tables from every archived CTA GTFS version (specs/pattern-stop-tables.md, ADR-023 point 2, ADR-024).

For a past service day, which stops did each pattern (pid) serve, and how far along it was each? Live ``getpatterns``
answers for today only. This module reads the schedule CTA published for that day instead:

- ``fetch_version_list`` and ``fetch_version``: Transitland's version list (metadata, no quota) and one cached zip per
  version (``data/gtfs/feed_versions/<sha1>.zip``; each ``/download`` request counts against 500 a month, so a cached
  version is never requested again and ``/download`` is never retried).
- ``versions_in_force``: which version applies to each day (ADR-024 point 2).
- ``read_version``: one version's patterns of some routes, stops and distances from ``stop_times.txt``; refuses a feed
  whose shape the archive has never shown (Method 5).
- ``dated_pattern_stops``: the table, one row per (pid, period, stop), a period being consecutive days with the same
  stops at the same distances, joined across versions.
- ``pattern_stops_on``: the stops in force on one service day, shaped as ``cta.bustracker.pattern_stops_table`` output
  so that ``cta.archive.impute_arrivals`` takes it unchanged.
- ``geometry_changes`` and ``require_driving_checked``: a pattern whose length moved needs a recorded driving check
  (ADR-014, ADR-024 point 3) before the table is written.
- ``check_pings``: raw fixes against the table (coverage and length); reports, changes nothing.
- ``write_pattern_stops`` and ``load_pattern_stops``: the committed table under ``notebooks/``.

Every build stage returns a QA table (``["sha1"] + cta.qa.QA_COLUMNS``); the ping check's is by route. Identifiers are
strings; days are ISO strings. Nothing here names a route: routes are arguments.

Anything built from this module's output credits Transitland and links to its terms (ADR-013): ``CREDIT``.
"""

from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import http.client
import io
import json
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable, Iterable, Iterator

import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pacsv

from cta import bustracker
from cta.qa import QA_COLUMNS, qa_rows

# --- constants ------------------------------------------------------------------------------------

API = "https://transit.land/api/v2/rest"
FEED = "f-dp3-cta"
CHICAGO = "America/Chicago"
CREDIT = "Contains data from Transitland (https://www.transit.land/terms): CTA schedules from the Transitland Feed Archive."
TERMS_URL = "https://www.transit.land/terms"

# First calendar day of the version fetched 2024-07-11, where ADR-023 starts the raw-ping history.
FIRST_DAY = "2024-07-08"
# A shape id is a three-digit schedule prefix plus the five-digit pid; the prefix changes each generation
# (48 pids in 31 versions, 24 getpatterns pids; docs/2026-12-26-gtfs-pattern-stop-tables.md).
PID_SHAPE_MODULUS = 100_000
# GTFS direction equals getpatterns rtdir without "bound" on 24 of 24 pids; the only four values on routes 8, 65, 66.
RTDIR = {"North": "Northbound", "South": "Southbound", "East": "Eastbound", "West": "Westbound"}
# With a 04:00 start no regular pid lacks a pattern on 821 raw days; by calendar date 41 owl fixes up to 03:34 do.
SERVICE_DAY_START_HOUR = 4
# Between periods a pattern's length moves by 145 ft or less, or by 546 ft or more; 0.05 mi is the playbook's length rule.
GEOMETRY_TOLERANCE_FT = 264.0
# ADR-014 driving check per (route, first day of the changed period): ping positions put the buses on the schedule's
# route the same day in all seven 2025 changes of the main patterns, and on Halsted four days late in December 2026.
DRIVING_CHECKED = {
    ("8", "2025-08-17"): "same day",
    ("8", "2025-11-23"): "same day",
    ("66", "2025-09-28"): "same day",
    ("66", "2025-11-23"): "same day",
    ("8", "2026-12-20"): "buses moved 2026-12-24",
}
# The archive once dropped a transfer at 64 MiB (docs/2026-11-22-gtfs-history-routes-8-66.md); the prototype's value.
MAX_BLOB_ATTEMPTS = 8

DEFAULT_FEED_DIR = bustracker.repo_root() / "data" / "gtfs" / "feed_versions"
DEFAULT_TABLE_PATH = bustracker.repo_root() / "notebooks" / "routes_8_65_66_pattern_stops.csv.gz"

VERSION_COLUMNS = ["sha1", "fetched_at", "earliest_calendar_date", "latest_calendar_date"]
IN_FORCE_COLUMNS = ["sha1", "fetched_at", "first_day", "last_day"]
PATTERN_COLUMNS = [
    "sha1", "route", "pid", "rtdir", "shape_id", "start", "end", "stpid", "stpnm", "seq", "stop_rank", "lat", "lon", "pdist_ft",
]
PATTERN_STOP_TABLE_COLUMNS = [
    "route", "pid", "rtdir", "valid_from", "valid_to", "stpid", "stpnm", "sha1", "seq", "stop_rank", "lat", "lon", "pdist_ft",
]
GEOMETRY_CHANGE_COLUMNS = ["route", "pid", "first_day", "old_ft", "new_ft"]
EXCEPTION_COLUMNS = ["service_day", "route", "pid", "reason", "fixes"]
BUILD_QA_COLUMNS = ["sha1"] + QA_COLUMNS
PING_QA_COLUMNS = ["route"] + QA_COLUMNS

_STR = ["route", "pid", "rtdir", "stpid", "stpnm", "sha1", "shape_id", "start", "end", "valid_from", "valid_to"]
_INT = ["seq", "stop_rank"]
_FLOAT = ["lat", "lon", "pdist_ft"]

STAGE_TRIPS, STAGE_PATTERNS, STAGE_DAYS, STAGE_PERIODS = "trips", "patterns", "days", "periods"
REASON_OTHER_ROUTE = "other_route"
REASON_SAME_SHAPE = "same_shape"
REASON_OUTSIDE_VERSION_DAYS = "outside_version_days"
REASON_CONTINUES_PERIOD = "continues_period"
STAGE_COVERAGE, STAGE_LENGTH = "coverage", "length"
REASON_NO_TIME = "no_time"
REASON_BEFORE_FIRST_DAY = "before_first_day"
REASON_NO_PATTERN_ON_DAY = "no_pattern_on_day"
REASON_PAST_LAST_STOP = "past_last_stop"
_PING_REASONS = [REASON_NO_TIME, REASON_BEFORE_FIRST_DAY, REASON_NO_PATTERN_ON_DAY, REASON_PAST_LAST_STOP]


def _typed(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    """``df[columns]`` with the module's dtypes: ``str`` identifiers and dates, int64 ranks, float64 positions."""
    out = df[columns].copy()
    for c in columns:
        if c in _STR:
            out[c] = out[c].astype("str")
        elif c in _INT:
            out[c] = out[c].astype("int64")
        elif c in _FLOAT:
            out[c] = out[c].astype("float64")
    return out


def _iso(day) -> str:
    return pd.Timestamp(day).date().isoformat()


def _day_range(first: str, last: str) -> list[str]:
    return [d.date().isoformat() for d in pd.date_range(first, last)] if first <= last else []


# --- Method 2: version list and downloads ---------------------------------------------------------


def _get_json(url: str) -> dict:
    """GET ``url`` as JSON. Tests replace this; the proxy adds Transitland's key (Rule 5)."""
    with urllib.request.urlopen(url, timeout=60) as r:
        return json.load(r)


def fetch_version_list(api: str = API, feed: str = FEED) -> pd.DataFrame:
    """Every published version of ``feed``: ``VERSION_COLUMNS`` as ``str`` (dates ISO). Pages until no ``meta.after``."""
    versions, after = [], None
    while True:
        url = f"{api}/feeds/{feed}/feed_versions?limit=100" + (f"&after={after}" if after is not None else "")
        page = _get_json(url)
        versions += page.get("feed_versions") or []
        after = (page.get("meta") or {}).get("after")
        if after is None:
            break
    df = pd.DataFrame(versions, columns=None if versions else VERSION_COLUMNS)
    df = df.reindex(columns=VERSION_COLUMNS)
    for c in ("earliest_calendar_date", "latest_calendar_date"):
        df[c] = df[c].map(_iso)
    return df.astype("str").reset_index(drop=True)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _request_download(url: str) -> tuple[int, str | None]:
    """One request to ``/download`` without following the redirect: (status, Location). Tests replace this."""
    try:
        with urllib.request.build_opener(_NoRedirect).open(url, timeout=60) as r:
            return r.status, r.headers.get("Location")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.headers.get("Location")


def _read_blob(url: str, start: int) -> Iterator[bytes]:
    """Chunks of the signed blob from byte ``start`` (a Range request when > 0). Tests replace this."""
    req = urllib.request.Request(url, headers={"Range": f"bytes={start}-"} if start else {})
    with urllib.request.urlopen(req, timeout=300) as r:
        if start and r.status != 206:
            raise RuntimeError(f"the feed archive ignored a Range request (status {r.status})")
        while chunk := r.read(1 << 20):
            yield chunk


def _sha1_of(path: Path) -> str:
    h = hashlib.sha1()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_version(sha1: str, dest_dir: Path | None = None, api: str = API) -> Path:
    """``<dest_dir>/<sha1>.zip``, downloaded once and checked against the version id (Method 2).

    A cached file is returned without a request. Otherwise ``/download`` is requested once, not followed (one quota
    hit), and the signed URL read into ``<sha1>.zip.part``, resuming with Range requests up to ``MAX_BLOB_ATTEMPTS``.
    Raises ``RuntimeError`` on any answer but a redirect (a 401 means the key lacks archive access) or when every
    attempt fails, and ``ValueError`` when the bytes do not hash to ``sha1`` (the part file is deleted).
    """
    dest_dir = Path(dest_dir) if dest_dir is not None else DEFAULT_FEED_DIR
    out = dest_dir / f"{sha1}.zip"
    if out.is_file():
        return out
    dest_dir.mkdir(parents=True, exist_ok=True)
    status, blob = _request_download(f"{api}/feed_versions/{sha1}/download")
    if status not in (301, 302, 303, 307, 308) or not blob:
        raise RuntimeError(
            f"Transitland /download for {sha1} answered {status}, not a redirect; a 401 means the key lacks Feed Archive "
            "access (playbook 'Transit.land feed downloads need archive access ...'). Not retried: each request counts."
        )
    part = dest_dir / f"{sha1}.zip.part"
    errors = []
    for _ in range(MAX_BLOB_ATTEMPTS):
        have = part.stat().st_size if part.exists() else 0
        try:
            with part.open("ab") as f:
                for chunk in _read_blob(blob, have):
                    f.write(chunk)
            break
        except (OSError, http.client.HTTPException) as exc:
            errors.append(repr(exc))
    else:
        raise RuntimeError(f"{sha1}: every one of {MAX_BLOB_ATTEMPTS} blob attempts failed; last: {errors[-1]}; kept {part}")
    digest = _sha1_of(part)
    if digest != sha1:
        part.unlink()
        raise ValueError(f"download of version {sha1} hashes to {digest}; deleted")
    part.rename(out)
    return out


# --- Method 1: versions in force -----------------------------------------------------------------


def versions_in_force(versions: pd.DataFrame, first_day: str, last_day: str) -> pd.DataFrame:
    """The versions applying to at least one day of ``first_day`` to ``last_day`` (ISO, inclusive): ``IN_FORCE_COLUMNS``.

    Ordered by first calendar day, then ``fetched_at``; of versions with the same first day the one fetched last is kept
    (ADR-024 point 2). Each applies from its first calendar day to the day before the next kept one's, or to its own
    last calendar day when that is earlier or it is the last; then clipped to the range.
    """
    v = versions[VERSION_COLUMNS].astype("str").sort_values(["earliest_calendar_date", "fetched_at"], kind="stable")
    v = v.drop_duplicates("earliest_calendar_date", keep="last").reset_index(drop=True)
    rows = []
    for i, r in v.iterrows():
        last = r["latest_calendar_date"]
        if i + 1 < len(v):
            last = min(last, _iso(pd.Timestamp(v.loc[i + 1, "earliest_calendar_date"]) - pd.Timedelta(days=1)))
        a, b = max(r["earliest_calendar_date"], first_day), min(last, last_day)
        if a <= b:
            rows.append({"sha1": r["sha1"], "fetched_at": r["fetched_at"], "first_day": a, "last_day": b})
    return pd.DataFrame(rows, columns=IN_FORCE_COLUMNS).astype("str")


# --- Methods 3 to 5: one version's patterns --------------------------------------------------------


def _read_table(z: zipfile.ZipFile, name: str, cols: list[str], filter_col: str | None = None, keep: Iterable[str] = ()) -> pd.DataFrame:
    """Columns ``cols`` of ``name`` as strings; with ``filter_col``, only rows whose value is in ``keep``."""
    convert = pacsv.ConvertOptions(column_types={c: pa.string() for c in cols}, include_columns=cols, strings_can_be_null=False)
    with z.open(name) as f:
        reader = pacsv.open_csv(f, read_options=pacsv.ReadOptions(block_size=64 << 20), convert_options=convert)
        wanted = pa.array(sorted(set(keep)), pa.string()) if filter_col else None
        batches = []
        for batch in reader:
            if wanted is not None:
                batch = batch.filter(pc.is_in(batch.column(filter_col), value_set=wanted))
            batches.append(batch)
    table = pa.Table.from_batches(batches, schema=reader.schema) if batches else reader.schema.empty_table()
    return table.to_pandas().astype("str")


def _refuse(sha1: str, shape: str, why: str):
    raise ValueError(f"version {sha1}, shape {shape}: {why} (specs/pattern-stop-tables.md Method 5)")


def read_version(path: Path, sha1: str, routes: list[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Patterns of ``routes`` in one version zip: ``PATTERN_COLUMNS``, one row per (shape, stop), and the QA of stages
    ``trips`` and ``patterns``.

    A shape's stops are its trips' ``stop_times`` in ``stop_sequence`` order, distances from ``stop_times.txt`` (never
    ``shapes.txt``); the pid is ``shape_id % PID_SHAPE_MODULUS``; ``start`` and ``end`` are the earliest ``start_date``
    and latest ``end_date`` of the shape's services. Reads no times. Raises ``ValueError`` naming version and shape for
    anything Method 5 lists.
    """
    routes = [str(r) for r in routes]
    with zipfile.ZipFile(path) as z:
        all_trips = _read_table(z, "trips.txt", ["route_id", "service_id", "trip_id", "direction", "shape_id"])
        trips = all_trips[all_trips["route_id"].isin(routes)].copy()
        st = _read_table(z, "stop_times.txt", ["trip_id", "stop_id", "stop_sequence", "shape_dist_traveled"], "trip_id", trips["trip_id"])
        stops = _read_table(z, "stops.txt", ["stop_id", "stop_name", "stop_lat", "stop_lon"], "stop_id", st["stop_id"])
        cal = _read_table(z, "calendar.txt", ["service_id", "start_date", "end_date"])
        cal_dates = _read_table(z, "calendar_dates.txt", ["service_id", "date", "exception_type"])

    st["stop_sequence"] = st["stop_sequence"].astype("int64")
    st["pdist_ft"] = pd.to_numeric(st["shape_dist_traveled"], errors="coerce").astype("float64")
    st = st.sort_values(["trip_id", "stop_sequence"], kind="stable")
    per_trip = st.groupby("trip_id", sort=False).agg(
        stops=("stop_id", tuple), ft=("pdist_ft", tuple), seq=("stop_sequence", tuple)
    )
    cal = cal.drop_duplicates("service_id").set_index("service_id")
    added = cal_dates[cal_dates["exception_type"] == "1"]

    rows = []
    for shape_id, g in trips.groupby("shape_id", sort=True):
        if g["route_id"].nunique() > 1:
            _refuse(sha1, shape_id, f"trips on routes {sorted(g['route_id'].unique())}")
        if g["direction"].nunique() > 1:
            _refuse(sha1, shape_id, f"trips in directions {sorted(g['direction'].unique())}")
        direction = g["direction"].iloc[0]
        if direction not in RTDIR:
            _refuse(sha1, shape_id, f"direction {direction!r} not in RTDIR")
        missing = sorted(set(g["service_id"]) - set(cal.index))
        if missing:
            _refuse(sha1, shape_id, f"services {missing} absent from calendar.txt")
        lists = per_trip.reindex(g["trip_id"])
        if lists["stops"].isna().any():
            _refuse(sha1, shape_id, "a trip with no stop_times")
        patterns = set(zip(lists["stops"], lists["ft"]))
        if len(patterns) > 1:
            _refuse(sha1, shape_id, f"{len(patterns)} stop lists")
        stop_ids, ft = lists["stops"].iloc[0], lists["ft"].iloc[0]
        if len(set(stop_ids)) < len(stop_ids):
            _refuse(sha1, shape_id, "a stop twice")
        if not all(b > a for a, b in zip(ft, ft[1:])) or any(pd.isna(x) for x in ft):
            _refuse(sha1, shape_id, "distances that do not strictly increase")
        services = cal.loc[sorted(set(g["service_id"]))]
        start = _iso(pd.Timestamp(services["start_date"].min()))
        end = _iso(pd.Timestamp(services["end_date"].max()))
        extra = added[added["service_id"].isin(g["service_id"])]["date"].map(lambda d: _iso(pd.Timestamp(d)))
        outside = sorted(d for d in extra if d < start or d > end)
        if outside:
            _refuse(sha1, shape_id, f"calendar_dates additions outside {start} to {end}: {outside}")
        for rank, (stpid, d, seq) in enumerate(zip(stop_ids, ft, lists["seq"].iloc[0])):
            rows.append({
                "sha1": sha1, "route": g["route_id"].iloc[0], "pid": str(int(shape_id) % PID_SHAPE_MODULUS),
                "rtdir": RTDIR[direction], "shape_id": shape_id, "start": start, "end": end, "stpid": stpid,
                "seq": seq, "stop_rank": rank, "pdist_ft": d,
            })
    out = pd.DataFrame(rows, columns=[c for c in PATTERN_COLUMNS if c not in ("stpnm", "lat", "lon")])
    names = stops.drop_duplicates("stop_id").set_index("stop_id")
    out["stpnm"] = out["stpid"].map(names["stop_name"])
    out["lat"] = out["stpid"].map(names["stop_lat"]).astype("float64")
    out["lon"] = out["stpid"].map(names["stop_lon"]).astype("float64")
    if out["stpnm"].isna().any():
        _refuse(sha1, out.loc[out["stpnm"].isna(), "shape_id"].iloc[0], "a stop absent from stops.txt")
    patterns = _typed(out, PATTERN_COLUMNS).reset_index(drop=True)

    n_shapes = patterns["shape_id"].nunique()
    qa = pd.DataFrame(
        qa_rows(STAGE_TRIPS, len(all_trips), len(trips), {REASON_OTHER_ROUTE: len(all_trips) - len(trips)})
        + qa_rows(STAGE_PATTERNS, len(trips), n_shapes, {REASON_SAME_SHAPE: len(trips) - n_shapes}),
        columns=QA_COLUMNS,
    )
    qa.insert(0, "sha1", sha1)
    return patterns, qa


# --- Method 6: the dated table ---------------------------------------------------------------------


def dated_pattern_stops(in_force: pd.DataFrame, patterns: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """One row per (pid, period, stop): ``PATTERN_STOP_TABLE_COLUMNS``, and the QA of stages ``days`` and ``periods``.

    Each shape of a version is in force on the days inside both its span and the version's days. Consecutive days of a
    pid join into one period while stops and distances are equal, across versions too; ``sha1``, names, positions and
    ranks come from the version holding the period's first day. Raises ``ValueError`` naming pid and day where a pid
    has two shapes on one day.
    """
    in_force = in_force[IN_FORCE_COLUMNS].astype("str").sort_values("first_day", kind="stable").reset_index(drop=True)
    shapes = {}  # (sha1, shape_id) -> stop frame
    for key, g in patterns.groupby(["sha1", "shape_id"], sort=False):
        shapes[key] = g.sort_values("stop_rank")
    days, qa = [], []
    for v in in_force.itertuples(index=False):
        n_in = n_out = 0
        for (sha1, shape_id), g in shapes.items():
            if sha1 != v.sha1:
                continue
            start, end = g["start"].iloc[0], g["end"].iloc[0]
            n_in += len(_day_range(start, end))
            for d in _day_range(max(start, v.first_day), min(end, v.last_day)):
                days.append((g["pid"].iloc[0], d, sha1, shape_id))
                n_out += 1
        qa.append((v.sha1, STAGE_DAYS, n_in, n_out, {REASON_OUTSIDE_VERSION_DAYS: n_in - n_out}))
    day_frame = pd.DataFrame(days, columns=["pid", "day", "sha1", "shape_id"]).sort_values(["pid", "day"], kind="stable")
    dup = day_frame[day_frame.duplicated(["pid", "day"], keep=False)]
    if len(dup):
        pid, day = dup.iloc[0]["pid"], dup.iloc[0]["day"]
        raise ValueError(f"pid {pid} has two shapes on {day}: {sorted(dup[(dup['pid'] == pid) & (dup['day'] == day)]['shape_id'])}")

    signature = {k: (tuple(g["stpid"]), tuple(g["pdist_ft"])) for k, g in shapes.items()}
    day_frame = day_frame.reset_index(drop=True)
    sig = [signature[(s, sh)] for s, sh in zip(day_frame["sha1"], day_frame["shape_id"])]
    day_ts = pd.to_datetime(day_frame["day"])
    new = (
        (day_frame["pid"] != day_frame["pid"].shift())
        | (day_ts.diff() != pd.Timedelta(days=1))
        | pd.Series([i == 0 or sig[i] != sig[i - 1] for i in range(len(sig))], index=day_frame.index)
    )
    day_frame["period"] = new.cumsum()
    periods = day_frame.groupby("period", sort=True).agg(
        pid=("pid", "first"), valid_from=("day", "first"), valid_to=("day", "last"), sha1=("sha1", "first"), shape_id=("shape_id", "first")
    )
    starts = periods.groupby("sha1").size()
    pattern_days = day_frame.groupby("sha1").size()
    qa_periods = []
    for v in in_force.itertuples(index=False):
        n_in, n_out = int(pattern_days.get(v.sha1, 0)), int(starts.get(v.sha1, 0))
        qa_periods.append((v.sha1, STAGE_PERIODS, n_in, n_out, {REASON_CONTINUES_PERIOD: n_in - n_out}))
    qa_frames = []
    for sha1, stage, n_in, n_out, reasons in qa + qa_periods:
        qa_frames.append(pd.DataFrame(qa_rows(stage, n_in, n_out, reasons), columns=QA_COLUMNS).assign(sha1=sha1))
    qa_table = pd.concat(qa_frames, ignore_index=True)[BUILD_QA_COLUMNS] if qa_frames else pd.DataFrame(columns=BUILD_QA_COLUMNS)

    rows = []
    for p in periods.itertuples(index=False):
        g = shapes[(p.sha1, p.shape_id)]
        rows.append(g.assign(valid_from=p.valid_from, valid_to=p.valid_to))
    if rows:
        table = pd.concat(rows, ignore_index=True)
    else:
        table = pd.DataFrame(columns=PATTERN_STOP_TABLE_COLUMNS)
    table = _typed(table, PATTERN_STOP_TABLE_COLUMNS)
    table = table.sort_values(["route", "pid", "valid_from", "stop_rank"], kind="stable").reset_index(drop=True)
    return table, qa_table


# --- Method 7: one day ----------------------------------------------------------------------------


def pattern_stops_on(table: pd.DataFrame, service_date: str, pids: list[str] | None = None) -> pd.DataFrame:
    """The stops in force on ``service_date`` (ISO): ``cta.bustracker.PATTERN_STOP_COLUMNS`` with the dtypes of
    ``cta.bustracker.pattern_stops_table``, ordered by ``pid``, ``stop_rank``.

    Raises ``ValueError`` naming any of ``pids`` without a pattern that day, or, without ``pids``, naming the day when
    no pattern is in force: a date outside the table never reads as a day without arrivals. ``seq`` and ``stop_rank``
    are the schedule's, not ``getpatterns``'.
    """
    day = _iso(service_date)
    rows = table[(table["valid_from"] <= day) & (table["valid_to"] >= day)]
    if pids is not None:
        pids = [str(p) for p in pids]
        missing = [p for p in dict.fromkeys(pids) if p not in set(rows["pid"])]
        if missing:
            raise ValueError(f"no pattern in force on {day} for pids {missing}")
        rows = rows[rows["pid"].isin(pids)]
    elif rows.empty:
        raise ValueError(f"no pattern in force on {day}: the day is outside the table")
    out = _typed(rows, bustracker.PATTERN_STOP_COLUMNS)
    return out.sort_values(["pid", "stop_rank"], kind="stable").reset_index(drop=True)


# --- Method 8: geometry changes and the driving guard ----------------------------------------------


def geometry_changes(table: pd.DataFrame) -> pd.DataFrame:
    """One row per pid and change where the last stop moves by ``GEOMETRY_TOLERANCE_FT`` or more from one period to its
    next: ``GEOMETRY_CHANGE_COLUMNS``, ``first_day`` being the next period's ``valid_from``."""
    last = (
        table.sort_values(["route", "pid", "valid_from", "stop_rank"], kind="stable")
        .groupby(["pid", "valid_from"], sort=False)
        .agg(route=("route", "first"), last_ft=("pdist_ft", "last"))
        .reset_index()
    )
    prev = last.groupby("pid", sort=False)["last_ft"].shift()
    moved = prev.notna() & ((last["last_ft"] - prev).abs() >= GEOMETRY_TOLERANCE_FT)
    out = pd.DataFrame({
        "route": last["route"], "pid": last["pid"], "first_day": last["valid_from"], "old_ft": prev, "new_ft": last["last_ft"],
    })[moved]
    return _typed(out, ["route", "pid"]).assign(
        first_day=out["first_day"].astype("str"), old_ft=out["old_ft"].astype("float64"), new_ft=out["new_ft"].astype("float64")
    )[GEOMETRY_CHANGE_COLUMNS].reset_index(drop=True)


def require_driving_checked(changes: pd.DataFrame) -> None:
    """Raise ``ValueError`` naming each (route, first day) of ``changes`` absent from ``DRIVING_CHECKED`` (ADR-024 point 3)."""
    pairs = sorted({(str(r), str(d)) for r, d in zip(changes["route"], changes["first_day"])})
    missing = [p for p in pairs if p not in DRIVING_CHECKED]
    if missing:
        listed = ", ".join(f"route {r} on {d}" for r, d in missing)
        raise ValueError(
            f"geometry changes with no recorded driving check: {listed}. Read where the buses drove (ADR-014 point 1) and "
            "add each to DRIVING_CHECKED before writing the table"
        )


# --- Method 9: ping check -------------------------------------------------------------------------


def service_day(vehicle_ts: pd.Series) -> pd.Series:
    """The service day (ISO ``str``, missing for NaT) of UTC instants: the Chicago date, or the day before when the
    Chicago clock reads earlier than ``SERVICE_DAY_START_HOUR``."""
    ts = pd.to_datetime(vehicle_ts, utc=True)
    wall = ts.dt.tz_convert(CHICAGO).dt.tz_localize(None) - pd.Timedelta(hours=SERVICE_DAY_START_HOUR)
    out = wall.dt.strftime("%Y-%m-%d")
    return out.where(ts.notna())


def check_pings(table: pd.DataFrame, fixes: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Raw fixes (``cta.mansueto_raw.POSITION_COLUMNS``) against the table: exceptions (``EXCEPTION_COLUMNS``) and QA by route.

    Fixes on routes outside the table are not rows in. Stage ``coverage`` removes fixes with no ``vehicle_ts``, then
    those before the table's first day, then those whose pid has no pattern on its service day; stage ``length``
    removes those more than ``GEOMETRY_TOLERANCE_FT`` past the pattern's last stop. Reports; changes nothing.
    """
    routes = sorted(table["route"].astype("str").unique())
    f = fixes[fixes["route"].astype("str").isin(routes)]
    f = pd.DataFrame({
        "route": f["route"].astype("str").to_numpy(), "pid": f["pid"].astype("str").to_numpy(),
        "pdist": f["pdist"].astype("float64").to_numpy(), "service_day": service_day(f["vehicle_ts"]).to_numpy(),
    })
    first_day = table["valid_from"].min()
    last = (
        table.sort_values("stop_rank", kind="stable").groupby(["pid", "valid_from", "valid_to"], sort=False)["pdist_ft"].last().reset_index()
    )
    reason = pd.Series(None, index=f.index, dtype="object")
    reason[f["service_day"].isna()] = REASON_NO_TIME
    reason[reason.isna() & (f["service_day"] < first_day)] = REASON_BEFORE_FIRST_DAY
    # last stop's distance on the fix's service day, by pid; periods of one pid never overlap
    merged = f.reset_index().merge(last, on="pid", how="left")
    merged = merged[(merged["valid_from"] <= merged["service_day"]) & (merged["service_day"] <= merged["valid_to"])]
    last_ft = merged.set_index("index")["pdist_ft"].reindex(f.index)
    reason[reason.isna() & last_ft.isna()] = REASON_NO_PATTERN_ON_DAY
    after_coverage = reason.isna()
    reason[after_coverage & (f["pdist"] > last_ft + GEOMETRY_TOLERANCE_FT)] = REASON_PAST_LAST_STOP

    qa = []
    for stage, reasons in ((STAGE_COVERAGE, _PING_REASONS[:3]), (STAGE_LENGTH, _PING_REASONS[3:])):
        for route in routes:
            on = f["route"] == route
            if stage == STAGE_COVERAGE:
                n_in = int(on.sum())
            else:
                n_in = int((on & after_coverage).sum())
            counts = {r: int((on & (reason == r)).sum()) for r in reasons}
            n_out = n_in - sum(counts.values())
            qa.append(pd.DataFrame(qa_rows(stage, n_in, n_out, counts), columns=QA_COLUMNS).assign(route=route))
    qa_table = pd.concat(qa, ignore_index=True)[PING_QA_COLUMNS] if qa else pd.DataFrame(columns=PING_QA_COLUMNS)

    bad = f.assign(reason=reason)[reason.notna()]
    exceptions = (
        bad.groupby(["service_day", "route", "pid", "reason"], dropna=False, sort=False).size().rename("fixes").reset_index()
    )
    exceptions["order"] = exceptions["reason"].map({r: i for i, r in enumerate(_PING_REASONS)})
    exceptions = exceptions.sort_values(["order", "service_day", "route", "pid"], kind="stable", na_position="first")
    exceptions = exceptions[EXCEPTION_COLUMNS].reset_index(drop=True)
    for c in ("route", "pid", "reason"):
        exceptions[c] = exceptions[c].astype("str")
    exceptions["service_day"] = exceptions["service_day"].astype("str")
    exceptions["fixes"] = exceptions["fixes"].astype("int64")
    return exceptions, qa_table


# --- Method 11: the committed table ---------------------------------------------------------------


def meta_path(path: Path) -> Path:
    """The JSON beside a table file: ``x.csv.gz`` -> ``x.json``."""
    path = Path(path)
    return path.with_name(path.name.split(".")[0] + ".json")


def write_pattern_stops(table: pd.DataFrame, in_force: pd.DataFrame, path: Path | None = None) -> None:
    """Write the table as gzip CSV (``mtime=0``, no file name: the same table gives the same bytes) and its JSON
    (title, Transitland credit, routes, first and last day covered, the versions in force).

    Refuses, before writing anything, a table with a geometry change that has no recorded driving check.
    """
    require_driving_checked(geometry_changes(table))
    path = Path(path) if path is not None else DEFAULT_TABLE_PATH
    table = _typed(table, PATTERN_STOP_TABLE_COLUMNS)
    csv = table.to_csv(index=False, lineterminator="\n").encode()
    buf = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buf, mtime=0) as gz:
        gz.write(csv)
    meta = {
        "title": "Dated pattern stop tables from the archived CTA GTFS (specs/pattern-stop-tables.md)",
        "credit": CREDIT,
        "credit_url": TERMS_URL,
        "builder": "scripts/pattern_stops.py",
        "routes": sorted(table["route"].unique(), key=lambda r: (len(r), r)),
        "first_day": table["valid_from"].min(),
        "last_day": table["valid_to"].max(),
        "versions": in_force[IN_FORCE_COLUMNS].astype("str").to_dict("records"),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(buf.getvalue())
    meta_path(path).write_text(json.dumps(meta, indent=1) + "\n")


def load_pattern_stops(path: Path | None = None) -> pd.DataFrame:
    """The committed table with the dtypes of ``PATTERN_STOP_TABLE_COLUMNS`` (identifiers stay strings)."""
    path = Path(path) if path is not None else DEFAULT_TABLE_PATH
    dtypes = {c: ("str" if c in _STR else "int64" if c in _INT else "float64") for c in PATTERN_STOP_TABLE_COLUMNS}
    return pd.read_csv(path, dtype=dtypes, keep_default_na=False, na_values={c: [""] for c in _FLOAT})[PATTERN_STOP_TABLE_COLUMNS]


def build(
    routes: list[str], first_day: str, last_day: str, versions: pd.DataFrame, feed_dir: Path | None = None,
    fetch: Callable[[str], Path] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Methods 1 to 6 over a version list: (table, in-force versions, build QA ordered by stage then version).

    ``fetch`` maps a sha1 to its zip (default: the cached file under ``feed_dir``, ``FileNotFoundError`` if absent).
    """
    feed_dir = Path(feed_dir) if feed_dir is not None else DEFAULT_FEED_DIR
    in_force = versions_in_force(versions, first_day, last_day)

    def cached(sha1: str) -> Path:
        p = feed_dir / f"{sha1}.zip"
        if not p.is_file():
            raise FileNotFoundError(f"version {sha1} is not cached under {feed_dir}; pass --fetch to download it")
        return p

    fetch = fetch or cached
    patterns, read_qa = [], []
    for sha1 in in_force["sha1"]:
        p, q = read_version(fetch(sha1), sha1, routes)
        patterns.append(p)
        read_qa.append(q)
    table, qa = dated_pattern_stops(in_force, pd.concat(patterns, ignore_index=True))
    order = {s: i for i, s in enumerate([STAGE_TRIPS, STAGE_PATTERNS, STAGE_DAYS, STAGE_PERIODS])}
    vorder = {s: i for i, s in enumerate(in_force["sha1"])}
    allqa = pd.concat(read_qa + [qa], ignore_index=True)
    allqa = allqa.assign(_s=allqa["stage"].map(order), _v=allqa["sha1"].map(vorder)).sort_values(["_s", "_v"], kind="stable")
    return table, in_force, allqa.drop(columns=["_s", "_v"]).reset_index(drop=True)


def chicago_yesterday() -> str:
    """Yesterday's date in Chicago, ISO: the CLI's default last day."""
    return (pd.Timestamp.now(tz=CHICAGO).date() - dt.timedelta(days=1)).isoformat()
