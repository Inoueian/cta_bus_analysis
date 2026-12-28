"""Acceptance tests for specs/raw-ping-view.md: whole service days from Mansueto raw pings (cta.raw_service_day,
cta.views.run_level_from_raw_service_days, is_extrapolated, extrapolated_share). No network, nothing under data/."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from cta import calendar, gtfs, mansueto, raw_service_day as rsd, views

FIXTURES = Path(__file__).resolve().parent / "fixtures"
DAY = "2025-11-14"  # a Friday
CHI = "America/Chicago"
HEADER = [
    "vid", "tmstmp", "lat", "lon", "hdg", "pid", "rt", "des", "pdist", "dly", "tatripid", "origtatripno", "tablockid", "zone",
    "scrape_file", "data_time", "data_hour", "data_date",
]
DEFAULT_STOPS = [0, 1000, 2500, 6000, 9000, 12000, 15000]
DEFAULT_RUN = [("10:00", 1500), ("10:05", 6500), ("10:10", 12500)]


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch):
    def _refuse(url, *args, **kwargs):
        raise AssertionError(f"network call attempted in tests: {url}")

    monkeypatch.setattr(mansueto, "_request", _refuse)


# --- hand-built inputs ------------------------------------------------------------------------------


def _next(day: str) -> str:
    return (dt.date.fromisoformat(day) + dt.timedelta(days=1)).isoformat()


def fix(time: str, pdist: float, *, day: str = DAY, vid="100", pid="9368", trip="1", rt="8", data_date=None) -> dict:
    """One raw row; ``time`` is ``HH:MM`` on ``day`` or ``YYYY-MM-DD HH:MM``. ``data_date`` defaults to the file's day (set on write)."""
    when = time if " " in time else f"{day} {time}"
    stamp = dt.datetime.strptime(when, "%Y-%m-%d %H:%M").strftime("%Y%m%d %H:%M")
    return {"vid": vid, "tmstmp": stamp, "lat": 41.8 + pdist / 364_000, "lon": -87.6, "pid": pid, "rt": rt, "pdist": pdist,
            "origtatripno": trip, "data_date": data_date}


def write_day(csv_dir: Path, day: str, rows: list[dict]) -> Path:
    path = csv_dir / f"{day}.csv"
    lines = [",".join(HEADER)]
    for r in rows:
        r = {**r, "data_date": r.get("data_date") or day}
        lines.append(",".join("" if r.get(c) is None else str(r.get(c)) for c in HEADER))
    path.write_text("\n".join(lines) + "\n")
    return path


def stop_table(patterns: dict | None = None, valid=("2025-11-01", "2025-11-30")) -> pd.DataFrame:
    """Dated stop table: ``{pid: (route, rtdir, [(stpid, pdist_ft), ...])}``; default 9368 Southbound, S0 to S6."""
    patterns = patterns or {"9368": ("8", "Southbound", [(f"S{i}", d) for i, d in enumerate(DEFAULT_STOPS)])}
    rows = []
    for pid, (route, rtdir, stops) in patterns.items():
        for i, (stpid, d) in enumerate(stops):
            rows.append({"route": route, "pid": pid, "rtdir": rtdir, "valid_from": valid[0], "valid_to": valid[1], "stpid": stpid,
                         "stpnm": stpid, "sha1": "x", "seq": i + 1, "stop_rank": i, "lat": 41.8 + d / 364_000, "lon": -87.6,
                         "pdist_ft": float(d)})
    t = pd.DataFrame(rows, columns=gtfs.PATTERN_STOP_TABLE_COLUMNS)
    for c in ("seq", "stop_rank"):
        t[c] = t[c].astype("int64")
    for c in ("lat", "lon", "pdist_ft"):
        t[c] = t[c].astype("float64")
    for c in t.columns:
        if t[c].dtype == object:
            t[c] = t[c].astype("str")
    return t


def run_rows(points, **kw) -> list[dict]:
    return [fix(t, d, **kw) for t, d in points]


def build(tmp_path: Path, rows: list[dict], *, day: str = DAY, next_rows: list[dict] | None = None, table=None, next_file=True,
          routes=("8",)):
    write_day(tmp_path, day, rows)
    if next_file:
        write_day(tmp_path, _next(day), next_rows or [])
    return views.run_level_from_raw_service_days([day], list(routes), csv_dir=tmp_path, stop_table=table if table is not None else stop_table())


def local(view: pd.DataFrame, stop: str) -> pd.Series:
    return view.loc[view["stop_id"] == stop, "arrival_time"].dt.tz_convert(CHI)


def at(view: pd.DataFrame, stop: str) -> pd.Timestamp:
    s = local(view, stop)
    assert len(s) == 1, (stop, len(s))
    return s.iloc[0]


def near(ts: pd.Timestamp, when: str, day: str = DAY) -> bool:
    w = pd.Timestamp(when if " " in when else f"{day} {when}", tz=CHI)
    return abs((ts - w).total_seconds()) <= 0.1


def reasons(qa: pd.DataFrame, stage: str) -> dict:
    q = qa[(qa["stage"] == stage) & qa["reason"].notna()]
    return dict(zip(q["reason"], q["count"]))


def gap(view: pd.DataFrame, stop: str) -> float:
    return view.loc[view["stop_id"] == stop, "bracket_gap_s"].iloc[0]


# --- tests ------------------------------------------------------------------------------------------


def test_service_day_of_runs(tmp_path):
    # Pins: specs/raw-ping-view.md Method 1, 3. Catches: cutting at midnight; data_date in the key.
    d = tmp_path / "a"
    d.mkdir()
    view, _, _ = build(d, run_rows([("23:50", 1500), ("23:55", 6500)]), next_rows=[fix("2025-11-15 00:00", 12500)])
    assert set(view["run_id"]) == {"100-9368-1-2025-11-14"}
    assert (view["service_date"] == DAY).all()
    assert len(view) == 7
    assert near(at(view, "S5"), "23:59:35")
    assert near(at(view, "S6"), "2025-11-15 00:02:05")

    # Pins: specs/raw-ping-view.md Method 2. Catches: dropping a row by data_date or by the file it sits in.
    d = tmp_path / "b"
    d.mkdir()
    view, _, _ = build(d, run_rows([("23:50", 1500), ("23:55", 6500)]),
                       next_rows=[fix("2025-11-14 23:59", 12500, data_date="2025-11-14")])
    assert set(view["run_id"]) == {"100-9368-1-2025-11-14"}
    assert near(at(view, "S4"), "23:56:40") and gap(view, "S4") == 240
    assert near(at(view, "S5"), "23:58:40") and gap(view, "S5") == 240
    assert near(at(view, "S6"), "2025-11-15 00:00:40") and np.isnan(gap(view, "S6"))

    # Pins: specs/raw-ping-view.md Method 3. Catches: splitting a run that crosses 04:00.
    d = tmp_path / "c"
    d.mkdir()
    view, _, _ = build(d, run_rows([("03:55", 1500), ("04:00", 6500), ("04:05", 12500)]))
    assert view.empty

    # Pins: specs/raw-ping-view.md Method 3's chain at MAX_RAW_BRACKET_GAP_S. Catches: < for <=; one service day per trip id.
    d = tmp_path / "d"
    d.mkdir()
    view, _, _ = build(d, run_rows([("03:50", 1500), ("03:55", 3000), ("04:06", 6500), ("04:11", 12500)]))
    assert view.empty
    d = tmp_path / "e"
    d.mkdir()
    view, qa, _ = build(d, run_rows([("03:50", 1500), ("03:55", 3000), ("04:07", 6500), ("04:12", 12500)]))
    assert len(view) == 6 and "S0" not in set(view["stop_id"])
    assert reasons(qa, "clean") == {"other_service_day": 2}


def test_clean_exclusions(tmp_path):
    # Pins: specs/raw-ping-view.md Method 2, 3. Catches: keeping the larger pdist.
    base = run_rows(DEFAULT_RUN)
    (tmp_path / "ref").mkdir()
    reference, _, _ = build(tmp_path / "ref", base)
    extra = {
        "null_run_key_or_pdist": fix("10:07", 8000, trip=None),
        "other_service_day": fix("2025-11-13 23:59", 3000, vid="777", data_date="2025-11-13"),
        "duplicate_fix": fix("10:05", 7000),
        "no_pattern_on_day": fix("10:07", 8000, pid="9999"),
    }
    for reason, row in extra.items():
        d = tmp_path / reason
        d.mkdir()
        view, qa, _ = build(d, base + [row])
        assert reasons(qa, "clean") == {reason: 1}, reason
        pd.testing.assert_frame_equal(view, reference)

    # Pins: specs/raw-ping-view.md Method 2.
    d = tmp_path / "dst"
    d.mkdir()
    view, qa, _ = build(d, run_rows(DEFAULT_RUN, day="2025-11-02") + [fix("01:30", 3000, day="2025-11-02", vid="300")], day="2025-11-02")
    assert reasons(qa, "clean") == {"dst_ambiguous_time": 1}
    assert len(view) == 7

    # Pins: specs/raw-ping-view.md Method 3 (the committed ADR-015 run). Catches: dropping every trip of that bus.
    day = "2025-11-24"
    d = tmp_path / "dropped"
    d.mkdir()
    view, qa, _ = build(d, run_rows([("18:19", 1500), ("18:24", 6500), ("18:29", 12500)], day=day, vid="1286"), day=day)
    assert view.empty
    assert reasons(qa, "clean") == {"run_unobserved": 3}
    d = tmp_path / "kept"
    d.mkdir()
    view, qa, _ = build(d, run_rows([("18:14", 1500), ("18:19", 6500), ("18:24", 12500)], day=day, vid="1286"), day=day)
    assert len(view) == 7
    assert reasons(qa, "clean") == {}


def test_extrapolate_ends(tmp_path):
    # Pins: specs/raw-ping-view.md Method 5, PACE_SPAN_FT. Catches: the pace of the nearest pair; one pace for both ends.
    (tmp_path / "a").mkdir()
    view, _, _ = build(tmp_path / "a", run_rows(DEFAULT_RUN))
    expected = {"S0": "09:58:38.2", "S1": "09:59:32.7", "S2": "10:01:00", "S3": "10:04:30", "S4": "10:07:05", "S5": "10:09:35", "S6": "10:12:05"}
    for stop, when in expected.items():
        assert near(at(view, stop), when), (stop, at(view, stop))
    for stop in ("S2", "S3", "S4", "S5"):
        assert gap(view, stop) == 300
    for stop in ("S0", "S1", "S6"):
        assert np.isnan(gap(view, stop))

    # Pins: specs/raw-ping-view.md Method 5, DEFAULT_PACE_MPH, MAX_EXTRAPOLATION_S.
    (tmp_path / "b").mkdir()
    view, qa, _ = build(tmp_path / "b", run_rows([("10:00", 1500), ("10:05", 4500)]))
    for stop, when in {"S0": "09:57:52.2", "S1": "09:59:17.4", "S2": "10:01:40", "S3": "10:07:07.8"}.items():
        assert near(at(view, stop), when), (stop, at(view, stop))
    assert not set(view["stop_id"]) & {"S4", "S5", "S6"}
    assert reasons(qa, "extrapolate") == {"over_max_extrapolation": 3}

    # Pins: MAX_EXTRAPOLATION_S. Catches: >= for >.
    (tmp_path / "c").mkdir()
    stops = [(f"S{i}", d) for i, d in enumerate([0, 1000, 2500, 6000, 9000, 12000, 18500])] + [("S7", 18520)]
    view, _, _ = build(tmp_path / "c", run_rows(DEFAULT_RUN), table=stop_table({"9368": ("8", "Southbound", stops)}))
    assert near(at(view, "S6"), "10:15:00")
    assert "S7" not in set(view["stop_id"])

    # Pins: Method 5. Catches: losing a stop exactly at the last fix, which step 4 leaves out.
    (tmp_path / "d").mkdir()
    view, _, _ = build(tmp_path / "d", run_rows([("10:00", 1500), ("10:05", 6500), ("10:10", 12000)]))
    assert near(at(view, "S5"), "10:10:00") and np.isnan(gap(view, "S5"))

    # Pins: Method 5. Catches: two arrivals of a run at a stop.
    (tmp_path / "e").mkdir()
    view, qa, _ = build(tmp_path / "e", run_rows([("10:00", 1500), ("10:05", 800), ("10:10", 6500), ("10:15", 12500)]))
    assert near(at(view, "S1"), "10:05:10.5") and gap(view, "S1") == 300
    assert reasons(qa, "extrapolate") == {"already_arrived": 1}

    # Pins: Method 5's condition (a run with an arrival).
    (tmp_path / "f").mkdir()
    view, qa, _ = build(tmp_path / "f", [fix("10:00", 1500)])
    assert view.empty
    row = qa[qa["stage"] == "extrapolate"].iloc[0]
    assert (row["rows_in"], row["rows_out"]) == (0, 0)


def _section_rows(n: int, *, second="10:10", far=8000) -> list[dict]:
    """``n`` runs (vehicles 200 up) from 2,000 ft at 10:00 to ``far`` at ``second``; vehicle 901 fills 0 to 2,000 ft and
    vehicle 902 from ``far`` (then every 1,000 ft past it) to 15,000 ft, a minute apart from 11:00."""
    rows = []
    for k in range(n):
        rows += run_rows([("10:00", 2000), (second, far)], vid=str(200 + k))
    rows += run_rows([("10:00", 0), ("10:01", 1000), ("10:02", 2000)], vid="901", trip="9")
    d902 = [far] + [x for x in range(1000, 15001, 1000) if x > far]
    rows += [fix(f"11:{i:02d}", x, vid="902", trip="9") for i, x in enumerate(d902)]
    return rows


def test_unreported_sections(tmp_path):
    # Pins: specs/raw-ping-view.md Method 6. Catches: keeping an extrapolated arrival inside the section (vehicle 901's at S2 and S3).
    (tmp_path / "a").mkdir()
    view, qa, sections = build(tmp_path / "a", _section_rows(40))
    assert len(view) == 125
    counts = view["stop_id"].value_counts().to_dict()
    assert counts == {"S0": 41, "S1": 41, "S4": 41, "S5": 1, "S6": 1}
    assert reasons(qa, "unreported") == {"unreported_section": 82}
    assert sections[["pattern_id", "from_ft", "to_ft", "runs", "stops"]].values.tolist() == [["9368", 2000.0, 8000.0, 40, 2]]
    assert list(sections.columns) == rsd.SECTION_COLUMNS

    # Pins: MIN_CROSSING_RUNS.
    (tmp_path / "b").mkdir()
    view, _, sections = build(tmp_path / "b", _section_rows(39))
    assert len(view) == 202 and sections.empty

    # Pins: Method 6. Catches: counting only pairs that passed the 660 s cap.
    (tmp_path / "c").mkdir()
    view, _, sections = build(tmp_path / "c", _section_rows(40, second="10:15"))
    assert sections[["from_ft", "to_ft"]].values.tolist() == [[2000.0, 8000.0]]
    assert not set(view["stop_id"]) & {"S2", "S3"}

    # Pins: MIN_SECTION_FT.
    (tmp_path / "d").mkdir()
    view, _, sections = build(tmp_path / "d", _section_rows(40, far=3500))
    assert len(sections) == 1 and "S2" not in set(view["stop_id"])
    (tmp_path / "e").mkdir()
    view, _, sections = build(tmp_path / "e", _section_rows(40, far=3499))
    assert sections.empty

    # Pins: MAX_STOP_PING_DISTANCE_FT.
    (tmp_path / "f").mkdir()
    stops = [(f"S{i}", d) for i, d in enumerate([0, 1000, 2328, 2329, 7671, 7672, 15000])]
    view, _, _ = build(tmp_path / "f", _section_rows(40), table=stop_table({"9368": ("8", "Southbound", stops)}))
    # S3 (2,329 ft) and S4 (7,671 ft) are empty; S2 (2,328) and S5 (7,672) keep theirs. S6 (15,000 ft) is empty here for
    # another reason: vehicle 902 has no arrival between its fixes on this table, so Method 5 extrapolates nothing for it.
    assert {"S0", "S1", "S2", "S5"} <= set(view["stop_id"])
    assert not set(view["stop_id"]) & {"S3", "S4"}

    # Pins: Method 6. Catches: dropping by pattern only, or by stop id alone.
    (tmp_path / "g").mkdir()
    table = stop_table({
        "9368": ("8", "Southbound", [(f"S{i}", d) for i, d in enumerate(DEFAULT_STOPS)]),
        "9367": ("8", "Southbound", [("A0", 0), ("S3", 3000), ("A2", 6000)]),
        "9376": ("8", "Northbound", [("B0", 0), ("S3", 3000), ("B2", 6000)]),
    })
    rows = _section_rows(40) + run_rows([("12:00", 0), ("12:05", 6000)], vid="500", pid="9367") + run_rows(
        [("12:00", 0), ("12:05", 6000)], vid="501", pid="9376")
    view, _, _ = build(tmp_path / "g", rows, table=table)
    s3 = view[view["stop_id"] == "S3"]
    assert s3["pattern_id"].tolist() == ["9376"]


def test_extrapolated_share():
    # Pins: specs/raw-ping-view.md Method 8, MAX_EXTRAPOLATED_SHARE.
    def rows(n, n_nan, source="mansueto_raw"):
        return pd.DataFrame({"route": "8", "direction": "Southbound", "stop_id": "S1", "source": source,
                             "bracket_gap_s": [np.nan] * n_nan + [300.0] * (n - n_nan)})

    for n_nan, share, dependent in ((5, 0.05, False), (6, 0.06, True)):
        out = views.extrapolated_share(rows(100, n_nan))
        assert list(out.columns) == views.STOP_KEY + ["arrivals", "extrapolated", "share", "extrapolation_dependent"]
        assert out[["arrivals", "extrapolated"]].values.tolist() == [[100, n_nan]]
        assert out["share"].iloc[0] == pytest.approx(share)
        assert bool(out["extrapolation_dependent"].iloc[0]) is dependent
        assert out["arrivals"].dtype == "int64" and out["share"].dtype == "float64" and out["extrapolation_dependent"].dtype == bool

    # Pins: the label. Catches: reading the parquets' NaN as ours.
    label = views.is_extrapolated(rows(10, 10, source="mansueto"))
    assert label.dtype == bool and not label.any()


@pytest.fixture(scope="module")
def fixture_view():
    return views.run_level_from_raw_service_days([DAY], ["8", "65", "66"], csv_dir=FIXTURES)


def test_view_fixture_2025_11_14(fixture_view):
    view, _, sections = fixture_view
    # Pins: specs/raw-ping-view.md Method 1 to 7, Outputs.
    assert len(view) == 54_023 and view["run_id"].nunique() == 799
    assert view.groupby("route").size().to_dict() == {"8": 20_430, "65": 9_927, "66": 23_666}
    assert not view.duplicated(["run_id", "stop_id"]).any()
    assert list(view.columns) == views.RUN_LEVEL_COLUMNS
    for c in ("run_id", "route", "direction", "pattern_id", "stop_id", "vehicle_id", "service_date", "calendar_flag", "source"):
        assert view[c].dtype == "str", c
    assert view["stop_sequence_index"].dtype == "int64" and view["bracket_gap_s"].dtype == "float64"
    assert str(view["arrival_time"].dt.tz) == "UTC"
    order = ["service_date", "pattern_id", "run_id", "stop_sequence_index"]
    pd.testing.assert_frame_equal(view, view.sort_values(order).reset_index(drop=True))
    assert (view["service_date"] == DAY).all() and (view["source"] == "mansueto_raw").all()
    pd.testing.assert_series_equal(view["calendar_flag"], calendar.calendar_flag(view["service_date"], source="mansueto_raw"),
                                   check_names=False, check_dtype=False)

    # Pins: Method 5.
    extrapolated = views.is_extrapolated(view)
    assert extrapolated.sum() == 3_988
    assert view.loc[~extrapolated, "bracket_gap_s"].max() <= 660

    # Pins: Method 3. Catches: a calendar-day view.
    t = view["arrival_time"].dt.tz_convert(CHI)
    late = t[t.dt.strftime("%Y-%m-%d") == "2025-11-15"]
    assert len(late) == 2_558
    assert near(late.max(), "2025-11-15 04:47:20.9")

    # Pins: Method 6.
    assert sections.groupby("pattern_id").size().to_dict() == {"6665": 1, "9368": 5, "9376": 3}
    gone = {("8", "Northbound", s) for s in ("18402", "2043", "2045", "6715", "6716", "741", "742")}
    gone |= {("8", "Southbound", s) for s in ("15672", "2028", "2032", "772")} | {("66", "Westbound", "18792")}
    assert not set(zip(view["route"], view["direction"], view["stop_id"])) & gone


def test_view_missing_files(tmp_path):
    # Pins: specs/raw-ping-view.md Method 1. Catches: skipping the last day before a hole.
    view, _, _ = build(tmp_path, run_rows(DEFAULT_RUN), next_file=False)
    assert len(view) == 7
    # Pins: Method 1.
    with pytest.raises(FileNotFoundError, match="2025-11-20"):
        views.run_level_from_raw_service_days(["2025-11-20"], ["8"], csv_dir=tmp_path, stop_table=stop_table())


QA_IN_OUT = {"read": (11_335, 11_335), "clean": (11_335, 10_705), "pairs": (9_861, 9_629), "impute": (50_477, 50_477),
             "extrapolate": (6_946, 4_027), "unreported": (54_504, 54_023)}
QA_REASONS = {"clean": {"other_service_day": 619, "duplicate_fix": 11},
              "pairs": {"gap_over_max": 206, "backward_pdist": 19, "geometry_unsupported": 7},
              "extrapolate": {"already_arrived": 8, "over_max_extrapolation": 2_911}, "unreported": {"unreported_section": 481}}


def test_view_qa(fixture_view, tmp_path):
    _, qa, _ = fixture_view
    # Pins: specs/raw-ping-view.md Method 1 to 6.
    assert list(qa.columns) == views.MANSUETO_RAW_QA_COLUMNS
    assert list(dict.fromkeys(qa["stage"])) == list(rsd.SERVICE_DAY_STAGES)
    for stage, (n_in, n_out) in QA_IN_OUT.items():
        part = qa[qa["stage"] == stage]
        assert (part["rows_in"].iloc[0], part["rows_out"].iloc[0]) == (n_in, n_out), stage
        assert part["count"].sum() == n_in - n_out, stage
        assert reasons(qa, stage) == QA_REASONS.get(stage, {}), stage

    # Pins: the QA grain in Outputs. Catches: leaving out a stage nothing reached; an untyped empty frame in fix_pairs.
    rows = [fix("10:00", 1500, rt="9"), fix("10:05", 6500, rt="9"), fix("10:10", 12500, rt="9")]
    view, qa, sections = build(tmp_path, rows)
    read = qa[qa["stage"] == "read"]
    assert read[["rows_in", "rows_out", "reason", "count"]].values.tolist() == [[3, 0, "other_route", 3]]
    later = qa[qa["stage"] != "read"]
    assert list(later["stage"]) == list(rsd.SERVICE_DAY_STAGES[1:])
    assert (later["rows_in"] == 0).all() and (later["rows_out"] == 0).all() and (later["count"] == 0).all()
    assert later["reason"].isna().all()
    assert view.empty and list(view.columns) == views.RUN_LEVEL_COLUMNS
    assert view["stop_sequence_index"].dtype == "int64" and view["run_id"].dtype == "str"
    assert sections.empty and list(sections.columns) == rsd.SECTION_COLUMNS
    assert sections["runs"].dtype == "int64" and sections["from_ft"].dtype == "float64"
