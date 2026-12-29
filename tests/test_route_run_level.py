"""scripts/route_run_level.py on the committed fixtures: the per-pid, per-year and per-day outputs equal one
call of the existing views, and the QA tables add up. No network; everything is written under tmp_path."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from cta import bustracker, calendar, gtfs, mansueto, views
from scripts import route_run_level as rrl

FIXTURES = Path(__file__).resolve().parent / "fixtures"
GETPATTERNS_DIR = FIXTURES / "getpatterns"
LAST30D = FIXTURES / "mansueto_6410_last30d.parquet"
PID = "6410"
SORT = ["service_date", "pattern_id", "run_id", "stop_sequence_index"]


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch):
    def _refuse(*args, **kwargs):
        raise AssertionError(f"network call attempted in tests: {args[:1]}")

    for name in ("http_head", "http_range", "download"):
        monkeypatch.setattr(mansueto, name, _refuse)


@pytest.fixture()
def two_year_parquet(tmp_path: Path) -> Path:
    """The PID 6410 fixture with every other run moved back 200 days, so runs start in 2025 and in 2026."""
    df = pd.read_parquet(LAST30D)
    runs = sorted(df["unique_trip_vehicle_day"].unique())
    early = df["unique_trip_vehicle_day"].isin(runs[::2])
    df.loc[early, "bus_stop_time"] = df.loc[early, "bus_stop_time"] - pd.Timedelta(days=200)
    src = tmp_path / "src"
    src.mkdir()
    df.to_parquet(src / f"trips_{PID}_full.parquet", index=False)
    return src


def read_view(out_dir: Path, source: str) -> pd.DataFrame:
    files = sorted((out_dir / f"source={source}").rglob("*.parquet"))
    return pd.concat([pd.read_parquet(f) for f in files], ignore_index=True).sort_values(SORT).reset_index(drop=True)


def test_mansueto_pieces_equal_one_call(two_year_parquet: Path, tmp_path: Path):
    stops = bustracker.pattern_stops_table([PID], GETPATTERNS_DIR)
    whole, whole_qa = views.run_level_from_mansueto_with_qa([PID], parquet_dir=two_year_parquet, pattern_stops=stops)
    out = tmp_path / "out"
    qa = rrl.build_mansueto([PID], parquet_dir=two_year_parquet, pattern_stops=stops, out_dir=out)

    assert sorted(p.name for p in (out / "source=mansueto" / f"pid={PID}").iterdir()) == ["year=2025.parquet", "year=2026.parquet"]
    got = read_view(out, "mansueto")
    want = whole.sort_values(SORT).reset_index(drop=True)
    assert list(got.columns) == views.RUN_LEVEL_COLUMNS
    pd.testing.assert_frame_equal(got, want, check_dtype=False)

    assert list(qa.columns) == rrl.MANSUETO_QA_COLUMNS
    totals = rrl.stage_totals(qa, ["pid"], ["pid", "year"])
    one = rrl.stage_totals(whole_qa.assign(year="all"), ["pid"], ["pid", "year"])
    assert totals[["rows_in", "rows_out"]].equals(one[["rows_in", "rows_out"]])
    for reason in [c for c in one.columns if c not in ("rows_in", "rows_out")]:
        assert totals[reason].equals(one[reason])
    assert int(totals.loc[(PID, "order"), "rows_out"]) == len(got)


def test_split_keeps_runs_whole(two_year_parquet: Path, tmp_path: Path):
    pieces = rrl.split_by_run_year([two_year_parquet / f"trips_{PID}_full.parquet"], PID, tmp_path / "cut")
    frames = {y: pd.concat([pd.read_parquet(f) for f in d.glob("*.parquet")]) for y, d in pieces.items()}
    assert set(frames) == {"2025", "2026"}
    assert not set(frames["2025"]["unique_trip_vehicle_day"]) & set(frames["2026"]["unique_trip_vehicle_day"])
    assert sum(len(f) for f in frames.values()) == len(pd.read_parquet(LAST30D))
    assert "run_year" not in frames["2025"].columns and "first_time" not in frames["2025"].columns


def test_rows_by_month_and_pid_lists(two_year_parquet: Path):
    months = rrl.rows_by_month([PID, "999"], [PID], two_year_parquet)
    assert list(months.columns) == rrl.ROWS_BY_MONTH_COLUMNS
    assert int(months["rows"].sum()) == len(pd.read_parquet(LAST30D))
    assert months["in_view"].all() and set(months["pid"]) == {PID}

    pid_file = rrl.load_pid_file(rrl.DEFAULT_PIDS_FILE)
    assert len(rrl.pids_where(pid_file, "usable_mansueto")) == 24
    assert len(rrl.pids_where(pid_file, "getpatterns_ok")) == 24
    assert len(rrl.retired_parquet_pids(pid_file)) == 17
    assert rrl.today_geometry_first_day(pid_file) == {"6662": "2025-09-27", "6665": "2025-11-24", "9368": "2025-11-25", "9376": "2025-11-23"}


def test_detour_stop_arrivals(tmp_path: Path):
    """Two stops from day one, a third added on day 100; arrivals at it before today's geometry are counted."""
    days = pd.date_range("2025-01-01", periods=200).strftime("%Y-%m-%d")
    rows = [{"stop_id": s, "service_date": d} for d in days for s in ("a", "b")]
    rows += [{"stop_id": "c", "service_date": d} for d in days[100:]]
    target = tmp_path / "source=mansueto" / "pid=1"
    target.mkdir(parents=True)
    pd.DataFrame(rows).to_parquet(target / "year=2025.parquet", index=False)
    got = rrl.detour_stop_arrivals(tmp_path, {"1": days[150], "2": days[150]})
    assert list(got.columns) == rrl.DETOUR_COLUMNS
    assert got.to_dict("records") == [{
        "pid": "1", "first_day_today_geometry": days[150], "added_stops": 1,
        "arrivals_before_today_geometry": 50, "rows_in_period": 150, "share_pct": 33.33,
    }]


RAW_HEADER = [
    "vid", "tmstmp", "lat", "lon", "hdg", "pid", "rt", "des", "pdist", "dly", "tatripid", "origtatripno", "tablockid", "zone",
    "scrape_file", "data_time", "data_hour", "data_date",
]


def _hand_stop_table(valid=("2026-07-01", "2026-07-31")) -> pd.DataFrame:
    """Dated stop table of pid 9368, route 8 Southbound, stops S0 to S6 (as tests/test_raw_service_day.py ``stop_table``)."""
    rows = [{"route": "8", "pid": "9368", "rtdir": "Southbound", "valid_from": valid[0], "valid_to": valid[1], "stpid": f"S{i}",
             "stpnm": f"S{i}", "sha1": "x", "seq": i + 1, "stop_rank": i, "lat": 41.8 + d / 364_000, "lon": -87.6, "pdist_ft": float(d)}
            for i, d in enumerate([0, 1000, 2500, 6000, 9000, 12000, 15000])]
    t = pd.DataFrame(rows, columns=gtfs.PATTERN_STOP_TABLE_COLUMNS)
    for c in ("seq", "stop_rank"):
        t[c] = t[c].astype("int64")
    for c in ("lat", "lon", "pdist_ft"):
        t[c] = t[c].astype("float64")
    for c in t.columns:
        if t[c].dtype == object:
            t[c] = t[c].astype("str")
    return t


def test_build_raw_service_days(tmp_path: Path):
    # Pins: specs/raw-ping-rebuild.md Method 3.
    days = ["2025-11-14", "2026-10-17"]
    want, want_qa, want_sec = views.run_level_from_raw_service_days(["2025-11-14"], list(rrl.RAW_ROUTES), csv_dir=FIXTURES)
    out = tmp_path / "out"
    qa, sections = rrl.build_mansueto_raw(days, list(rrl.RAW_ROUTES), csv_dir=FIXTURES, out_dir=out)
    assert sorted(p.name for p in (out / "source=mansueto_raw").iterdir()) == ["2025-11-14.parquet"]
    got = pd.read_parquet(out / "source=mansueto_raw" / "2025-11-14.parquet")
    pd.testing.assert_frame_equal(got, want, check_dtype=False)
    assert list(qa.columns) == views.MANSUETO_RAW_QA_COLUMNS
    pd.testing.assert_frame_equal(qa[qa["day"] == "2025-11-14"].reset_index(drop=True), want_qa, check_dtype=False)
    missing = qa[qa["day"] == "2026-10-17"]
    assert missing[["stage", "reason"]].values.tolist() == [[calendar.COVERAGE_STAGE, calendar.REASON_MISSING_DAY_FILE]]
    assert len(sections) == 9
    pd.testing.assert_frame_equal(sections, want_sec, check_dtype=False)
    assert rrl.RAW_ROUTES == ("8", "65", "66")

    # Pins: specs/raw-ping-rebuild.md Method 3. Catches: a day cut short at midnight without a trace.
    alone = tmp_path / "alone"
    alone.mkdir()
    (alone / "mansueto_raw_2025-11-14_routes8_65_66.csv.gz").write_bytes((FIXTURES / "mansueto_raw_2025-11-14_routes8_65_66.csv.gz").read_bytes())
    out2 = tmp_path / "out2"
    with pytest.raises(FileNotFoundError, match="2025-11-15"):
        rrl.build_mansueto_raw(["2025-11-14"], list(rrl.RAW_ROUTES), csv_dir=alone, out_dir=out2)
    assert not list(out2.rglob("*.parquet"))

    # Pins: specs/raw-ping-rebuild.md Method 3. Catches: refusing the last day before a declared hole.
    hole = tmp_path / "hole"
    hole.mkdir()
    fixes = [("20260727 10:00", 1500), ("20260727 10:05", 6500)]
    lines = [",".join(RAW_HEADER)]
    for stamp, d in fixes:
        row = {"vid": "100", "tmstmp": stamp, "lat": 41.8 + d / 364_000, "lon": -87.6, "pid": "9368", "rt": "8", "pdist": d,
               "origtatripno": "1", "data_date": "2026-07-27"}
        lines.append(",".join(str(row.get(c, "")) for c in RAW_HEADER))
    (hole / "2026-07-27.csv").write_text("\n".join(lines) + "\n")
    out3 = tmp_path / "out3"
    qa3, _ = rrl.build_mansueto_raw(["2026-07-27"], list(rrl.RAW_ROUTES), csv_dir=hole, out_dir=out3, stop_table=_hand_stop_table())
    assert (out3 / "source=mansueto_raw" / "2026-07-27.parquet").is_file()
    assert len(pd.read_parquet(out3 / "source=mansueto_raw" / "2026-07-27.parquet")) > 0
    assert calendar.COVERAGE_STAGE not in set(qa3["stage"])
