"""Acceptance tests for specs/pattern-stop-tables.md: dated pattern stop tables from the archived GTFS. Offline.

Hand-built defaults (spec, Acceptance tests): a zip for version ``v1`` with one route 8 trip ``t1`` on service ``s1``
(calendar 2025-08-01 to 2025-08-31), direction ``South``, shape ``67409368``, stops A, B, C at 0, 1,000 and 2,000 ft
with ``stop_sequence`` 1, 2, 3, and an empty ``calendar_dates.txt``; ``routes=["8"]``; ``v1`` in force 2025-08-01 to
2025-08-31. A case names only what differs.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import zipfile
from pathlib import Path

import pandas as pd
import pytest

from cta import archive, bustracker, gtfs, mansueto_raw, qa_baseline
from cta.qa import QA_COLUMNS

FIXTURES = Path(__file__).resolve().parent / "fixtures"
COMMITTED = gtfs.DEFAULT_TABLE_PATH
V1 = "v1"
SHAPE = "67409368"
CHI = "America/Chicago"


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch):
    def _refuse(*args, **kwargs):
        raise AssertionError(f"network call attempted in tests: {args[:1]}")

    for name in ("_get_json", "_request_download", "_read_blob"):
        monkeypatch.setattr(gtfs, name, _refuse)


# --- hand-built zips -------------------------------------------------------------------------------

DEFAULT_TRIPS = [("8", "s1", "t1", "South", SHAPE)]
DEFAULT_STOP_TIMES = [("t1", "A", 1, 0), ("t1", "B", 2, 1000), ("t1", "C", 3, 2000)]
DEFAULT_CALENDAR = [("s1", "20250801", "20250831")]
DEFAULT_STOPS = [("A", "Stop A", 41.90, -87.65), ("B", "Stop B", 41.89, -87.65), ("C", "Stop C", 41.88, -87.65), ("D", "Stop D", 41.885, -87.65)]


def make_zip(path: Path, trips=None, stop_times=None, calendar=None, calendar_dates=(), stops=None, shapes=None) -> Path:
    trips = DEFAULT_TRIPS if trips is None else trips
    stop_times = DEFAULT_STOP_TIMES if stop_times is None else stop_times
    calendar = DEFAULT_CALENDAR if calendar is None else calendar
    stops = DEFAULT_STOPS if stops is None else stops
    files = {
        "trips.txt": ["route_id,service_id,trip_id,direction_id,shape_id,direction"]
        + [f"{r},{s},{t},0,{sh},{d}" for r, s, t, d, sh in trips],
        "stop_times.txt": ["trip_id,arrival_time,departure_time,stop_id,stop_sequence,shape_dist_traveled"]
        + [f"{t},08:00:00,08:00:00,{s},{q},{f}" for t, s, q, f in stop_times],
        "stops.txt": ["stop_id,stop_code,stop_name,stop_lat,stop_lon"] + [f'{s},{s},"{n}",{la},{lo}' for s, n, la, lo in stops],
        "calendar.txt": ["service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date"]
        + [f"{s},1,1,1,1,1,1,1,{a},{b}" for s, a, b in calendar],
        "calendar_dates.txt": ["service_id,date,exception_type"] + [f"{s},{d},{e}" for s, d, e in calendar_dates],
    }
    if shapes is not None:
        files["shapes.txt"] = ["shape_id,shape_pt_lat,shape_pt_lon,shape_pt_sequence,shape_dist_traveled"] + list(shapes)
    with zipfile.ZipFile(path, "w") as z:
        for name, lines in files.items():
            z.writestr(name, "\n".join(lines) + "\n")
    return path


def in_force(*rows) -> pd.DataFrame:
    return pd.DataFrame([{"sha1": s, "fetched_at": "x", "first_day": a, "last_day": b} for s, a, b in rows], columns=gtfs.IN_FORCE_COLUMNS)


# --- test_versions_in_force ------------------------------------------------------------------------


def _versions(rows):
    return pd.DataFrame(
        [{"sha1": s, "fetched_at": f, "earliest_calendar_date": a, "latest_calendar_date": b} for s, f, a, b in rows],
        columns=gtfs.VERSION_COLUMNS,
    )


def test_versions_in_force():
    # Pins: specs/pattern-stop-tables.md Method 1. Catches: running each version to its own last calendar date.
    three = [("a", "2024-12-30T00:00:00Z", "2025-01-01", "2025-03-02"), ("b", "2025-01-30T00:00:00Z", "2025-02-01", "2025-04-02"),
             ("c", "2025-02-27T00:00:00Z", "2025-03-01", "2025-04-30")]
    got = gtfs.versions_in_force(_versions(three), "2025-01-01", "2025-03-31")
    assert list(got.columns) == gtfs.IN_FORCE_COLUMNS
    assert list(got["sha1"]) == ["a", "b", "c"]
    assert list(got["first_day"]) == ["2025-01-01", "2025-02-01", "2025-03-01"]
    assert list(got["last_day"]) == ["2025-01-31", "2025-02-28", "2025-03-31"]
    assert (got.dtypes == "str").all()

    # Pins: specs/pattern-stop-tables.md Method 1's tie rule.
    tie = [("early", "2025-01-30T00:00:00Z", "2025-02-01", "2025-04-01"), ("late", "2025-02-20T00:00:00Z", "2025-02-01", "2025-04-01")]
    for rows in (tie, tie[::-1]):
        got = gtfs.versions_in_force(_versions(rows), "2025-01-01", "2025-03-31")
        assert list(got["sha1"]) == ["late"]

    # Pins: specs/pattern-stop-tables.md Method 1's clip.
    got = gtfs.versions_in_force(_versions(three), "2025-02-10", "2025-02-20")
    assert got[["sha1", "first_day", "last_day"]].values.tolist() == [["b", "2025-02-10", "2025-02-20"]]

    # Pins: Method 1. Catches: stretching a schedule past its calendar.
    short = [three[0], ("b", three[1][1], "2025-02-01", "2025-02-20"), ("c", three[2][1], "2025-03-01", "2025-03-15")]
    got = gtfs.versions_in_force(_versions(short), "2025-01-01", "2025-03-31")
    assert list(got["last_day"]) == ["2025-01-31", "2025-02-20", "2025-03-15"]


# --- test_fetch_version ----------------------------------------------------------------------------


def test_fetch_version(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    # Pins: Method 2. Catches: reading the first page only, which drops the oldest versions.
    pages = {
        None: {"feed_versions": [{"sha1": "new", "fetched_at": "2026-12-17T11:48:52Z", "earliest_calendar_date": "2026-12-11",
                                  "latest_calendar_date": "2027-02-28", "url": "x"}], "meta": {"after": 7}},
        "7": {"feed_versions": [{"sha1": "old", "fetched_at": "2024-07-11T18:30:15Z", "earliest_calendar_date": "2024-07-08",
                                 "latest_calendar_date": "2024-09-01", "url": "y"}], "meta": {}},
    }
    monkeypatch.setattr(gtfs, "_get_json", lambda url: pages[url.split("after=")[1] if "after=" in url else None])
    got = gtfs.fetch_version_list()
    assert list(got.columns) == gtfs.VERSION_COLUMNS and list(got["sha1"]) == ["new", "old"]
    assert (got.dtypes == "str").all() and got.loc[1, "earliest_calendar_date"] == "2024-07-08"

    blob = b"a GTFS zip, or close enough" * 1000
    sha1 = hashlib.sha1(blob).hexdigest()
    downloads, reads = [], []

    def request_download(url):
        downloads.append(url)
        return request_download.answer

    request_download.answer = (302, "https://blob.example/signed")
    monkeypatch.setattr(gtfs, "_request_download", request_download)

    def read_blob(url, start):
        reads.append(start)
        yield from read_blob.behaviour(start)

    read_blob.behaviour = lambda start: iter([blob[start:]])
    monkeypatch.setattr(gtfs, "_read_blob", read_blob)

    # Pins: Method 2. Catches: spending quota on a cached version.
    out = gtfs.fetch_version(sha1, tmp_path)
    assert out == tmp_path / f"{sha1}.zip" and out.read_bytes() == blob and not list(tmp_path.glob("*.part"))
    assert gtfs.fetch_version(sha1, tmp_path) == out
    assert len(downloads) == 1

    # Pins: Method 2, MAX_BLOB_ATTEMPTS: a transfer that breaks half way resumes from the bytes on disk.
    blob2 = blob + b"2"
    sha2 = hashlib.sha1(blob2).hexdigest()
    half = len(blob2) // 2
    downloads.clear(), reads.clear()

    def breaks(start):
        if start == 0:
            yield blob2[:half]
            raise ConnectionResetError("dropped")
        yield blob2[start:]

    read_blob.behaviour = breaks
    out = gtfs.fetch_version(sha2, tmp_path)
    assert out.read_bytes() == blob2 and reads == [0, half] and len(downloads) == 1

    # Pins: MAX_BLOB_ATTEMPTS: every blob attempt fails.
    blob3 = blob + b"3"
    sha3 = hashlib.sha1(blob3).hexdigest()
    downloads.clear(), reads.clear()

    def fails(start):
        raise TimeoutError("timed out")
        yield b""  # pragma: no cover

    read_blob.behaviour = fails
    with pytest.raises(RuntimeError, match="8"):
        gtfs.fetch_version(sha3, tmp_path)
    assert len(reads) == gtfs.MAX_BLOB_ATTEMPTS == 8 and len(downloads) == 1
    assert not (tmp_path / f"{sha3}.zip").exists()

    # Pins: Method 2: a blob with another SHA-1.
    read_blob.behaviour = lambda start: iter([b"something else"])
    with pytest.raises(ValueError, match="hashes"):
        gtfs.fetch_version("0" * 40, tmp_path)
    assert not (tmp_path / f"{'0' * 40}.zip").exists() and not (tmp_path / f"{'0' * 40}.zip.part").exists()

    # Pins: Method 2. Catches: a retry loop on the quota.
    downloads.clear()
    request_download.answer = (401, None)
    with pytest.raises(RuntimeError, match="401"):
        gtfs.fetch_version("1" * 40, tmp_path)
    assert len(downloads) == 1


# --- test_read_version_* ---------------------------------------------------------------------------


def test_read_version_known_case(tmp_path: Path):
    # Pins: Method 3, PID_SHAPE_MODULUS, RTDIR. Catches: file order instead of stop_sequence; subtracting a fixed prefix.
    trips = DEFAULT_TRIPS + [("9", "s1", "t9", "North", "67400009")]
    stop_times = [DEFAULT_STOP_TIMES[2], ("t9", "A", 1, 0), DEFAULT_STOP_TIMES[0], ("t9", "B", 2, 500), DEFAULT_STOP_TIMES[1]]
    patterns, qa = gtfs.read_version(make_zip(tmp_path / "v1.zip", trips=trips, stop_times=stop_times), V1, ["8"])
    assert list(patterns.columns) == gtfs.PATTERN_COLUMNS and len(patterns) == 3
    assert (patterns["pid"] == "9368").all() and (patterns["rtdir"] == "Southbound").all()
    assert list(patterns["stpid"]) == ["A", "B", "C"]
    assert list(patterns["stop_rank"]) == [0, 1, 2] and list(patterns["pdist_ft"]) == [0.0, 1000.0, 2000.0]
    assert (patterns["start"] == "2025-08-01").all() and (patterns["end"] == "2025-08-31").all()
    for c in ("sha1", "route", "pid", "rtdir", "shape_id", "start", "end", "stpid", "stpnm"):
        assert patterns[c].dtype == "str", c
    for c in ("seq", "stop_rank"):
        assert patterns[c].dtype == "int64", c
    for c in ("lat", "lon", "pdist_ft"):
        assert patterns[c].dtype == "float64", c
    assert list(qa.columns) == gtfs.BUILD_QA_COLUMNS
    assert qa[["stage", "rows_in", "rows_out"]].values.tolist() == [["trips", 2, 1], ["patterns", 1, 1]]

    # Pins: Method 3: distances from stop_times.txt, never shapes.txt.
    shapes = [f"{SHAPE},41.9,-87.65,1,0", f"{SHAPE},41.8,-87.65,2,9000"]
    patterns, _ = gtfs.read_version(make_zip(tmp_path / "v1s.zip", shapes=shapes), V1, ["8"])
    assert patterns.loc[patterns["stpid"] == "C", "pdist_ft"].item() == 2000.0


def test_read_version_dates(tmp_path: Path):
    # Pins: Method 4. Catches: taking the first service's dates.
    trips = DEFAULT_TRIPS + [("8", "s2", "t2", "South", SHAPE)]
    stop_times = DEFAULT_STOP_TIMES + [("t2", s, q, f) for _, s, q, f in DEFAULT_STOP_TIMES]
    zpath = make_zip(tmp_path / "v1.zip", trips=trips, stop_times=stop_times, calendar=DEFAULT_CALENDAR + [("s2", "20250815", "20250920")])
    patterns, _ = gtfs.read_version(zpath, V1, ["8"])
    assert len(patterns) == 3 and (patterns["end"] == "2025-09-20").all() and (patterns["start"] == "2025-08-01").all()


def test_read_version_refusals(tmp_path: Path):
    # Pins: Method 5.
    second = [("t2", "A", 1, 0), ("t2", "C", 3, 2000)]
    cases = {
        "skips B": dict(trips=DEFAULT_TRIPS + [("8", "s1", "t2", "South", SHAPE)], stop_times=DEFAULT_STOP_TIMES + second),
        "A twice": dict(stop_times=DEFAULT_STOP_TIMES + [("t1", "A", 4, 3000)]),
        "C at 1000": dict(stop_times=DEFAULT_STOP_TIMES[:2] + [("t1", "C", 3, 1000)]),
        "Loop": dict(trips=[("8", "s1", "t1", "Loop", SHAPE)]),
        "North": dict(trips=DEFAULT_TRIPS + [("8", "s1", "t2", "North", SHAPE)],
                      stop_times=DEFAULT_STOP_TIMES + [("t2", s, q, f) for _, s, q, f in DEFAULT_STOP_TIMES]),
        "no calendar": dict(calendar=[("s9", "20250801", "20250831")]),
        "added outside": dict(calendar_dates=[("s1", "20250905", "1")]),
    }
    for name, kwargs in cases.items():
        zpath = make_zip(tmp_path / f"{name}.zip", **kwargs)
        with pytest.raises(ValueError, match=f"{V1}.*{SHAPE}"):
            gtfs.read_version(zpath, V1, ["8"])


# --- test_dated_pattern_stops_periods --------------------------------------------------------------

ABC = [("A", 0.0), ("B", 1000.0), ("C", 2000.0)]


def pattern(sha1: str, shape_id: str, start: str, end: str, stops=ABC) -> pd.DataFrame:
    rows = [{"sha1": sha1, "route": "8", "pid": str(int(shape_id) % 100_000), "rtdir": "Southbound", "shape_id": shape_id,
             "start": start, "end": end, "stpid": s, "stpnm": f"Stop {s}", "seq": i + 1, "stop_rank": i, "lat": 41.9 - i / 100,
             "lon": -87.65, "pdist_ft": f} for i, (s, f) in enumerate(stops)]
    return gtfs._typed(pd.DataFrame(rows), gtfs.PATTERN_COLUMNS)


def periods(table: pd.DataFrame) -> list[list[str]]:
    return table.drop_duplicates(["pid", "valid_from"])[["valid_from", "valid_to", "sha1"]].values.tolist()


def test_dated_pattern_stops_periods():
    two = in_force(("v1", "2025-08-01", "2025-08-31"), ("v2", "2025-09-01", "2025-09-30"))
    v1 = in_force(("v1", "2025-08-01", "2025-08-31"))

    # Pins: Method 6. Catches: cutting at a version boundary; counting overlap days twice.
    pats = pd.concat([pattern("v1", SHAPE, "2025-08-01", "2025-09-30"), pattern("v2", "68209368", "2025-08-01", "2025-09-30")])
    table, qa = gtfs.dated_pattern_stops(two, pats)
    assert list(table.columns) == gtfs.PATTERN_STOP_TABLE_COLUMNS
    assert periods(table) == [["2025-08-01", "2025-09-30", "v1"]] and len(table) == 3
    assert list(qa.columns) == gtfs.BUILD_QA_COLUMNS
    assert qa[["sha1", "stage", "rows_in", "rows_out"]].values.tolist() == [
        ["v1", "days", 61, 31], ["v2", "days", 61, 30], ["v1", "periods", 31, 1], ["v2", "periods", 30, 0]]

    # Pins: Method 6. Catches: dating by version instead of by shape.
    abd = [("A", 0.0), ("D", 1000.0), ("C", 2000.0)]
    pats = pd.concat([pattern("v1", SHAPE, "2025-08-01", "2025-08-16"), pattern("v1", "68209368", "2025-08-17", "2025-09-30", abd)])
    table, _ = gtfs.dated_pattern_stops(v1, pats)
    assert periods(table) == [["2025-08-01", "2025-08-16", "v1"], ["2025-08-17", "2025-08-31", "v1"]]
    assert list(table["stpid"]) == ["A", "B", "C", "A", "D", "C"]

    # Pins: Method 6. Catches: comparing stop ids alone.
    abc2 = ABC[:2] + [("C", 2010.0)]
    pats = pd.concat([pattern("v1", SHAPE, "2025-08-01", "2025-08-16"), pattern("v1", "68209368", "2025-08-17", "2025-09-30", abc2)])
    assert len(periods(gtfs.dated_pattern_stops(v1, pats)[0])) == 2

    # Pins: Method 6. Catches: bridging days the pattern did not run.
    pats = pd.concat([pattern("v1", SHAPE, "2025-08-01", "2025-08-05"), pattern("v1", "68209368", "2025-08-10", "2025-08-31")])
    assert periods(gtfs.dated_pattern_stops(v1, pats)[0]) == [["2025-08-01", "2025-08-05", "v1"], ["2025-08-10", "2025-08-31", "v1"]]

    # Pins: Method 6: two shapes of one pid on one day.
    pats = pd.concat([pattern("v1", SHAPE, "2025-08-01", "2025-08-10"), pattern("v1", "68209368", "2025-08-10", "2025-08-31")])
    with pytest.raises(ValueError, match="9368.*2025-08-10"):
        gtfs.dated_pattern_stops(v1, pats)


# --- test_geometry_changes_known_case --------------------------------------------------------------


def table_of(*periods_, route="8") -> pd.DataFrame:
    """A table of pid 9368 with the default stops, one period per (valid_from, valid_to, last stop's distance)."""
    frames = []
    for a, b, c_ft in periods_:
        p = pattern("v1", SHAPE, a, b, ABC[:2] + [("C", float(c_ft))]).assign(valid_from=a, valid_to=b, route=route)
        frames.append(p)
    return gtfs._typed(pd.concat(frames, ignore_index=True), gtfs.PATTERN_STOP_TABLE_COLUMNS)


def test_geometry_changes_known_case(tmp_path: Path):
    # Pins: Method 8, GEOMETRY_TOLERANCE_FT. Catches: missing a pattern that got shorter.
    first = table_of(("2025-08-01", "2025-08-16", 2000), ("2025-08-17", "2025-08-31", 2264))
    got = gtfs.geometry_changes(first)
    assert list(got.columns) == gtfs.GEOMETRY_CHANGE_COLUMNS
    assert got.values.tolist() == [["8", "9368", "2025-08-17", 2000.0, 2264.0]]
    assert gtfs.geometry_changes(table_of(("2025-08-01", "2025-08-16", 2000), ("2025-08-17", "2025-08-31", 2263))).empty
    shorter = gtfs.geometry_changes(table_of(("2025-08-01", "2025-08-16", 2264), ("2025-08-17", "2025-08-31", 2000)))
    assert shorter.values.tolist() == [["8", "9368", "2025-08-17", 2264.0, 2000.0]]

    # Pins: Method 8, DRIVING_CHECKED. Catches: a check by date alone.
    v1 = in_force(("v1", "2025-08-01", "2025-08-31"))
    out = tmp_path / "ok.csv.gz"
    gtfs.write_pattern_stops(first, v1, out)
    assert out.is_file() and gtfs.meta_path(out).is_file()
    later = table_of(("2025-08-01", "2025-08-17", 2000), ("2025-08-18", "2025-08-31", 2264))
    other_route = table_of(("2025-08-01", "2025-08-16", 2000), ("2025-08-17", "2025-08-31", 2264), route="66")
    for table, route, day in ((later, "8", "2025-08-18"), (other_route, "66", "2025-08-17")):
        bad = tmp_path / f"bad_{route}.csv.gz"
        with pytest.raises(ValueError, match=f"route {route} on {day}"):
            gtfs.write_pattern_stops(table, v1, bad)
        assert not bad.exists() and not gtfs.meta_path(bad).exists()


# --- test_check_pings_known_case -------------------------------------------------------------------


def fix(local: str | None, pdist: float, pid: str = "9368", route: str = "8") -> dict:
    ts = pd.NaT if local is None else pd.Timestamp(local, tz=CHI).tz_convert("UTC")
    return {"route": route, "pid": pid, "vehicle_id": "1", "origtatripno": "1", "data_date": "x", "tmstmp": "x",
            "vehicle_ts": ts, "pdist": pdist, "lat": 41.9, "lon": -87.65}


def fixes(*rows) -> pd.DataFrame:
    df = pd.DataFrame(list(rows), columns=mansueto_raw.POSITION_COLUMNS)
    df["vehicle_ts"] = pd.to_datetime(df["vehicle_ts"], utc=True)
    return df


def test_check_pings_known_case():
    table = table_of(("2025-08-01", "2025-08-16", 2000), ("2025-08-17", "2025-08-31", 5000))

    # Pins: Method 9, SERVICE_DAY_START_HOUR. Catches: using the calendar or UTC date.
    exc, _ = gtfs.check_pings(table, fixes(fix("2025-08-17 03:59", 1900), fix("2025-08-17 03:59", 2300), fix("2025-08-17 04:00", 2300)))
    assert exc.values.tolist() == [["2025-08-16", "8", "9368", "past_last_stop", 1]]

    # Pins: GEOMETRY_TOLERANCE_FT.
    exc, _ = gtfs.check_pings(table, fixes(fix("2025-08-10 12:00", 2264), fix("2025-08-10 12:00", 2265)))
    assert exc.values.tolist() == [["2025-08-10", "8", "9368", "past_last_stop", 1]]

    # Pins: Method 9.
    exc, _ = gtfs.check_pings(table, fixes(fix("2025-08-10 12:00", 100, pid="502231"), fix("2025-08-01 02:00", 100)))
    assert exc.values.tolist() == [["2025-07-31", "8", "9368", "before_first_day", 1], ["2025-08-10", "8", "502231", "no_pattern_on_day", 1]]

    # Pins: Method 9. Catches: counting every route of the day file.
    exc, qa = gtfs.check_pings(table, fixes(fix(None, 100), fix("2025-08-10 12:00", 100, pid="9999", route="9")))
    assert len(exc) == 1 and exc.loc[0, "reason"] == "no_time" and pd.isna(exc.loc[0, "service_day"]) and exc.loc[0, "fixes"] == 1
    assert list(exc.columns) == gtfs.EXCEPTION_COLUMNS and exc["fixes"].dtype == "int64"

    # Pins: Method 9, Outputs.
    nine = fixes(
        fix("2025-08-17 03:59", 1900), fix("2025-08-17 03:59", 2300), fix("2025-08-17 04:00", 2300),
        fix("2025-08-10 12:00", 2264), fix("2025-08-10 12:00", 2265),
        fix("2025-08-10 12:00", 100, pid="502231"), fix("2025-08-01 02:00", 100),
        fix(None, 100), fix("2025-08-10 12:00", 100, pid="9999", route="9"),
    )
    exc, qa = gtfs.check_pings(table, nine)
    assert list(qa.columns) == gtfs.PING_QA_COLUMNS and set(qa["route"]) == {"8"}
    stages = qa.drop_duplicates("stage")
    assert stages[["stage", "rows_in", "rows_out"]].values.tolist() == [["coverage", 8, 5], ["length", 5, 3]]
    for stage, g in qa.groupby("stage"):
        assert g["count"].sum() == g["rows_in"].iloc[0] - g["rows_out"].iloc[0]
    assert exc["fixes"].sum() == 5


# --- test_tables_from_fixtures ---------------------------------------------------------------------


@pytest.fixture(scope="module")
def fixture_build():
    return qa_baseline.gtfs_fixture_build()


def test_tables_from_fixtures(fixture_build):
    table, in_force_, qa = fixture_build
    # Pins: Method 1, 3, 4, 6.
    assert table.groupby(["pid", "valid_from"]).ngroups == 42 and len(table) == 2511 and table["pid"].nunique() == 30

    # Pins: Method 3, 7. Catches: any other pid or distance rule.
    pids = qa_baseline._routes_8_65_66_pids()
    assert len(pids) == 24
    gp = bustracker.pattern_stops_table(pids, FIXTURES / "getpatterns")
    day = gtfs.pattern_stops_on(table, "2026-11-13", pids)
    assert list(day.columns) == list(gp.columns) and (day.dtypes == gp.dtypes).all()
    assert len(day) == 1356 and list(day.index) == list(range(len(day)))
    only_getpatterns = {}
    for pid in pids:
        a, b = day[day["pid"] == pid], gp[gp["pid"] == pid]
        assert set(a["rtdir"]) == set(b["rtdir"]), pid
        assert set(a["stpid"]) <= set(b["stpid"]), pid
        assert list(b.loc[b["stpid"].isin(a["stpid"]), "stpid"]) == list(a["stpid"]), pid
        assert (b.set_index("stpid").loc[list(a["stpid"]), "pdist_ft"].to_numpy() == a["pdist_ft"].to_numpy()).all(), pid
        only = sorted(set(b["stpid"]) - set(a["stpid"]))
        if only:
            only_getpatterns[pid] = only
    assert only_getpatterns == {"10951": ["18871"], "8959": ["18871"], "9368": ["18871"], "9250": ["18872", "5888"],
                                "9376": ["18872", "5888"], "4355": ["15562"]}

    # Pins: Method 6, 7. Catches: one stop list per version.
    before, after = (gtfs.pattern_stops_on(table, d, ["9368"]) for d in ("2026-12-19", "2026-12-20"))
    assert len(before) == 107 and before["pdist_ft"].iloc[-1] == 78822.0
    assert len(after) == 104 and after["pdist_ft"].iloc[-1] == 74736.0
    assert list(after.loc[after["stop_rank"].between(25, 29), "stpid"]) == ["15273", "16125", "15347", "5788", "5790"]

    # Pins: Method 7.
    with pytest.raises(ValueError, match="502549"):
        gtfs.pattern_stops_on(table, "2026-12-23", ["9368", "502549"])
    with pytest.raises(ValueError, match="2026-12-26"):
        gtfs.pattern_stops_on(table, "2026-12-26")

    # Pins: Method 7. Catches: a table the imputation cannot read; one stop list for both days.
    expected = {"2026-12-19": ("15350", 60.0), "2026-12-20": ("4638", 168.0)}
    for d, (stpid, seconds) in expected.items():
        t0 = pd.Timestamp(f"{d} 18:00", tz="UTC")
        pairs = pd.DataFrame([{"route": "8", "pid": "9368", "vehicle_id": "1", "run_id": "r", "service_date": d, "t0": t0,
                               "t1": t0 + pd.Timedelta(seconds=300), "p0": 27900.0, "p1": 28200.0, "bracket_gap_s": 300.0}],
                             columns=archive.PAIR_COLUMNS)
        con = archive.open_archive_db()
        arrivals = archive.impute_arrivals(con, d, pairs, gtfs.pattern_stops_on(table, d, ["9368"]))
        con.close()
        assert len(arrivals) == 1 and arrivals.loc[0, "stpid"] == stpid, d
        assert (pd.Timestamp(arrivals.loc[0, "arrival_time"]) - t0).total_seconds() == pytest.approx(seconds, abs=0.5), d

    # Pins: Method 10.
    assert list(qa.columns) == gtfs.BUILD_QA_COLUMNS
    got = qa[["sha1", "stage", "rows_in", "rows_out"]].drop_duplicates()
    s1, s2 = list(in_force_["sha1"])
    assert got.values.tolist() == [
        [s1, "trips", 74, 74], [s2, "trips", 143, 143], [s1, "patterns", 74, 25], [s2, "patterns", 143, 44],
        [s1, "days", 1600, 1075], [s2, "days", 1574, 339], [s1, "periods", 1075, 25], [s2, "periods", 339, 17],
    ]
    for _, g in qa.groupby(["sha1", "stage"]):
        assert g["count"].sum() == g["rows_in"].iloc[0] - g["rows_out"].iloc[0]


# --- test_committed_table --------------------------------------------------------------------------


@pytest.fixture(scope="module")
def committed():
    return gtfs.load_pattern_stops(), json.loads(gtfs.meta_path(COMMITTED).read_text())


def test_committed_table(committed, tmp_path: Path):
    table, meta = committed
    # Pins: Method 1, 6, 11, FIRST_DAY.
    assert len(table) == 16406 and table.groupby(["pid", "valid_from"]).ngroups == 284 and table["pid"].nunique() == 48
    assert len(meta["versions"]) == 28 and meta["first_day"] == gtfs.FIRST_DAY == "2024-07-08" and meta["last_day"] == "2026-12-25"
    assert table["valid_from"].min() == "2024-07-08" and table["valid_to"].max() == "2026-12-25"
    per = table.drop_duplicates(["pid", "valid_from"]).sort_values(["pid", "valid_from"])
    prev_to = per.groupby("pid")["valid_to"].shift()
    assert (prev_to.isna() | (prev_to < per["valid_from"])).all()  # no (pid, day) in two periods
    assert set(table["sha1"]) <= {v["sha1"] for v in meta["versions"]}
    assert "Transitland" in meta["credit"] and "https://www.transit.land/terms" in meta["credit"]

    # Pins: Method 8.
    changes = gtfs.geometry_changes(table)
    assert len(changes) == 27
    assert set(zip(changes["route"], changes["first_day"])) == set(gtfs.DRIVING_CHECKED)

    # Pins: Method 1. Catches: skipping a version that adds no new day; ids read back as integers.
    assert list(table.columns) == gtfs.PATTERN_STOP_TABLE_COLUMNS
    for c in ("route", "pid", "rtdir", "valid_from", "valid_to", "stpid", "stpnm", "sha1"):
        assert table[c].dtype == "str", c
    for c, t in (("seq", "int64"), ("stop_rank", "int64"), ("lat", "float64"), ("lon", "float64"), ("pdist_ft", "float64")):
        assert table[c].dtype == t, c
    stops_on = {d: set(gtfs.pattern_stops_on(table, d, ["6662"])["stpid"]) for d in ("2024-07-20", "2024-07-21", "2024-08-15")}
    assert {"512", "513"} <= stops_on["2024-07-20"]
    assert not {"512", "513"} & stops_on["2024-07-21"] and not {"512", "513"} & stops_on["2024-08-15"]

    # Pins: the Question.
    for pid in ("2095", "3963", "7908", "7909", "24001"):
        assert len(gtfs.pattern_stops_on(table, "2026-04-15", [pid])) > 0, pid

    # Pins: Method 11.
    in_force_ = pd.DataFrame(meta["versions"], columns=gtfs.IN_FORCE_COLUMNS)
    a, b = tmp_path / "a" / "t.csv.gz", tmp_path / "b" / "t.csv.gz"
    gtfs.write_pattern_stops(table, in_force_, a)
    gtfs.write_pattern_stops(gtfs.load_pattern_stops(a), in_force_, b)
    assert a.read_bytes() == b.read_bytes() == COMMITTED.read_bytes()
    assert gzip.decompress(a.read_bytes()).startswith(b"route,pid,rtdir,valid_from")
