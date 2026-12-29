"""Acceptance tests for specs/run-level-reader.md: one source per route and service date (ADR-011).

Hand-built frames and parquet files under ``tmp_path`` only: no committed fixture, no network, nothing under ``data/``.
"""

from __future__ import annotations

import datetime as dt
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from cta import calendar as cal
from cta import views

KEYS = ["service_date", "pattern_id", "run_id", "stop_sequence_index"]  # the sort keys of every adapter's view
ARCHIVE, RAW, MANSUETO = views.SOURCE_ARCHIVE, views.SOURCE_MANSUETO_RAW, views.SOURCE_MANSUETO


def _hand_index() -> dict:
    """Archive index listing 2026-09-28 to 2026-11-12 except 2026-10-02 and 2026-10-05 (tests/test_calendar.py shape)."""
    listed = [str(d.date()) for d in pd.date_range("2026-09-28", "2026-11-12") if str(d.date()) not in ("2026-10-02", "2026-10-05")]
    return {"known_gaps": [], "days": [{"date": d, "files": {"bus": {"path": f"{d}.parquet"}}} for d in listed]}


def _rows(source: str, day: str, *, route: str = "r1", n: int = 2, unit: str = "ns", nanos: int = 0, run: str = "run") -> pd.DataFrame:
    """``n`` run-level rows in the adapters' dtypes (``cta.views.RUN_LEVEL_COLUMNS``), one stop each, ids unique per source."""
    stamp = pd.Timestamp(f"{day}T12:00:00Z") + pd.Timedelta(nanoseconds=nanos)
    return pd.DataFrame(
        {
            "run_id": [f"{run}-{source}-{route}-{day}-{i}" for i in range(n)],
            "route": route,
            "direction": "Northbound",
            "pattern_id": f"p-{route}",
            "stop_id": [f"s{i}" for i in range(n)],
            "stop_sequence_index": np.arange(n, dtype="int64"),
            "arrival_time": pd.to_datetime([stamp + pd.Timedelta(seconds=60 * i) for i in range(n)], utc=True).as_unit(unit),
            "bracket_gap_s": np.full(n, np.nan) if source == MANSUETO else np.full(n, 60.0 if source == ARCHIVE else 300.0),
            "vehicle_id": "v1",
            "service_date": day,
            "calendar_flag": "",
            "source": source,
        }
    )[views.RUN_LEVEL_COLUMNS]


def _frame(*parts: pd.DataFrame) -> pd.DataFrame:
    return pd.concat(parts, ignore_index=True)


def _qa_counts(qa: pd.DataFrame, route: str) -> dict:
    part = qa[qa["route"] == route]
    return {r: int(c) for r, c in zip(part["reason"], part["count"]) if r is not None and not pd.isna(r)}


# --- cta.calendar.primary_source ---------------------------------------------------------------------------------


def test_primary_source_dates():
    assert cal.SOURCE_PRIORITY == ("archive", "mansueto_raw", "mansueto")
    dates = pd.Series(
        ["2026-07-27", "2026-07-28", "2026-08-12", "2026-08-13", "2026-09-27", "2026-09-28", "2026-09-30", "2026-11-13"],
        index=list("abcdefgh"),
    )
    got = cal.primary_source(dates)
    assert got.dtype == object and list(got.index) == list("abcdefgh")
    assert got.tolist() == [RAW, None, None, RAW, RAW, ARCHIVE, ARCHIVE, ARCHIVE]  # 09-30: raw file missing, archive wins
    assert got["b"] is None and got["c"] is None  # None itself, not NaN (pandas 3 str columns turn None into NaN)

    index = _hand_index()
    with_index = cal.primary_source(pd.Series(["2026-10-05", "2026-10-02", "2026-11-13", "2026-10-06"]), index=index)
    assert with_index.dtype == object
    assert with_index.tolist() == [RAW, None, None, ARCHIVE]  # 10-05 archive gap falls back to raw; 10-02 raw is missing too
    assert with_index[1] is None and with_index[2] is None
    # a plain list, a null date, a datetime.date and a Timestamp are read the same way
    mixed = cal.primary_source(["2026-10-01", None, dt.date(2026, 9, 27), pd.Timestamp("2026-07-27")])
    assert mixed.tolist() == [ARCHIVE, None, RAW, RAW] and mixed[1] is None


def test_primary_source_raw_history():
    # Pins: specs/raw-ping-rebuild.md Method 1. Catches: moving the parquets' own edge.
    got = cal.primary_source(["2024-07-07", "2024-07-08", "2025-12-02", "2026-07-27", "2026-07-28"])
    assert got.tolist() == [MANSUETO, RAW, RAW, RAW, None]
    assert got.iloc[4] is None


# --- cta.views.one_source_per_day ------------------------------------------------------------------------------------


def test_one_source_per_day_hand_built_qa():
    view = _frame(
        _rows(ARCHIVE, "2026-10-01", route="r1", n=2),
        _rows(RAW, "2026-10-01", route="r1", n=3),  # not_primary_source: the archive is primary and has r1
        _rows(RAW, "2026-10-01", route="r2", n=2),  # primary_source_absent: the archive has no r2 rows that day
        _rows(RAW, "2026-09-20", route="r1", n=2),  # kept: the raw CSVs are primary before 2026-09-28
        _rows(MANSUETO, "2024-07-01", route="r1", n=3),  # kept, bracket_gap_s stays NaN
        _rows(MANSUETO, "2026-07-28", route="r1", n=4),  # no_declared_source: nothing covers 2026-07-28
    )
    before = view.copy()
    kept, qa = views.one_source_per_day(view)
    pd.testing.assert_frame_equal(view, before)  # the input is not touched

    assert list(kept.columns) == views.RUN_LEVEL_COLUMNS
    pd.testing.assert_series_equal(kept.dtypes, view.dtypes)
    assert len(kept) == 2 + 2 + 3
    assert kept.index.tolist() == [0, 1, 7, 8, 9, 10, 11]  # order and index labels kept
    assert kept.groupby(["route", "service_date"])["source"].nunique().max() == 1
    assert sorted(set(zip(kept["service_date"], kept["source"]))) == [
        ("2024-07-01", MANSUETO), ("2026-09-20", RAW), ("2026-10-01", ARCHIVE)
    ]
    gaps = kept.loc[kept["source"] == MANSUETO, "bracket_gap_s"]
    assert gaps.isna().all() and kept["bracket_gap_s"].dtype == "float64"

    assert list(qa.columns) == views.READER_QA_COLUMNS == ["route"] + views.QA_COLUMNS
    assert set(qa["stage"]) == {views.READER_STAGE} == {"primary_source"}
    assert {c: qa[c].dtype for c in ("rows_in", "rows_out", "count")} == {c: np.dtype("int64") for c in ("rows_in", "rows_out", "count")}
    assert _qa_counts(qa, "r1") == {views.REASON_NOT_PRIMARY_SOURCE: 3, views.REASON_NO_DECLARED_SOURCE: 4}
    assert _qa_counts(qa, "r2") == {views.REASON_PRIMARY_SOURCE_ABSENT: 2}
    for route, rows_in, rows_out in (("r1", 14, 7), ("r2", 2, 0)):
        part = qa[qa["route"] == route]
        assert set(part["rows_in"]) == {rows_in} and set(part["rows_out"]) == {rows_out}
        assert part["count"].sum() == rows_in - rows_out  # reasons sum to rows_in - rows_out per route
    assert [r for r in views.READER_REASONS] == ["not_primary_source", "primary_source_absent", "no_declared_source"]

    # a route that loses nothing gets the one None-reason row, as cta.qa.qa_rows gives
    clean, clean_qa = views.one_source_per_day(_rows(ARCHIVE, "2026-10-01", route="r3", n=2))
    assert len(clean) == 2 and clean_qa["reason"].isna().all() and clean_qa["count"].tolist() == [0]
    assert clean_qa[["rows_in", "rows_out"]].iloc[0].tolist() == [2, 2]

    # with an index that lacks 2026-10-05, the raw rows of that day are primary and the archive's are not
    day = _frame(_rows(ARCHIVE, "2026-10-05", n=2), _rows(RAW, "2026-10-05", n=3))
    fell_back, fell_back_qa = views.one_source_per_day(day, index=_hand_index())
    assert set(fell_back["source"]) == {RAW} and len(fell_back) == 3
    assert _qa_counts(fell_back_qa, "r1") == {views.REASON_NOT_PRIMARY_SOURCE: 2}
    assert set(views.one_source_per_day(day)[0]["source"]) == {ARCHIVE}  # no index: the archive is open-ended

    # an empty view gives an empty view and a typed empty QA table
    empty, empty_qa = views.one_source_per_day(views._empty_run_level())
    assert len(empty) == 0 and list(empty_qa.columns) == views.READER_QA_COLUMNS and len(empty_qa) == 0


# --- cta.views.read_run_level ----------------------------------------------------------------------------------------


def _write_layout(root: Path) -> list[Path]:
    """The script's layout (scripts/route_run_level.py) plus the assumed ``source=archive/<day>.parquet``.

    ``mansueto`` stores ``timestamp[ns, tz=UTC]`` with nanosecond digits; ``mansueto_raw`` and ``archive`` store
    ``timestamp[us, tz=UTC]``, and ``source=archive/`` sorts first, the order in which a us file sets a DuckDB scan's type.
    """
    plan = {
        "source=mansueto/pid=6414/year=2026.parquet": _frame(
            _rows(MANSUETO, "2024-07-01", route="r1", n=3, unit="ns", nanos=123456789),
            _rows(MANSUETO, "2024-07-01", route="r2", n=2, unit="ns", nanos=123456789),
            _rows(MANSUETO, "2026-07-28", route="r1", n=2, unit="ns", nanos=123456789),  # no_declared_source
        ),
        "source=mansueto_raw/2026-09-20.parquet": _rows(RAW, "2026-09-20", route="r1", n=3, unit="us", nanos=123456000),
        "source=mansueto_raw/2026-10-01.parquet": _frame(
            _rows(RAW, "2026-10-01", route="r1", n=4, unit="us", nanos=123456000),  # archive overlaps r1: not_primary_source
            _rows(RAW, "2026-10-01", route="r2", n=2, unit="us", nanos=123456000),  # archive has no r2: primary_source_absent
        ),
        "source=archive/2026-10-01.parquet": _rows(ARCHIVE, "2026-10-01", route="r1", n=5, unit="us", nanos=123456000),
    }
    paths = []
    for rel, frame in plan.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        frame.to_parquet(path, index=False)
        paths.append(path)
    return paths


def _sha(paths: list[Path]) -> dict[Path, str]:
    return {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def _expected(paths: list[Path], **kwargs) -> tuple[pd.DataFrame, pd.DataFrame]:
    view = pd.concat([pd.read_parquet(p) for p in sorted(paths)], ignore_index=True)
    kept, qa = views.one_source_per_day(view, **kwargs)
    return kept.sort_values(KEYS, kind="stable").reset_index(drop=True), qa


def test_read_run_level_layout(tmp_path: Path):
    paths = _write_layout(tmp_path)
    before = _sha(paths)
    stored = {p.parent.name: pd.read_parquet(p)["arrival_time"].dtype for p in paths}
    assert str(stored["pid=6414"]).startswith("datetime64[ns") and str(stored["source=archive"]).startswith("datetime64[us")

    got, qa = views.read_run_level(tmp_path)
    want, want_qa = _expected(paths)
    pd.testing.assert_frame_equal(got, want, check_dtype=True)  # a naive or session-zone arrival_time fails here
    pd.testing.assert_frame_equal(qa, want_qa, check_dtype=True)
    assert str(got["arrival_time"].dtype) == "datetime64[ns, UTC]"
    # the nanosecond digits of the 5 mansueto rows survive although a us file sorts first (union_by_name widens the scan)
    assert (got["arrival_time"].dt.nanosecond == 789).sum() == 5 and (got["arrival_time"].dt.nanosecond == 0).sum() == len(got) - 5
    assert got["arrival_time"].dt.microsecond.iloc[0] == 123456
    # by hand: what survives per (route, date), and what each reason counted
    assert got.groupby(["route", "service_date"])["source"].agg(["nunique", "first", "size"]).reset_index().values.tolist() == [
        ["r1", "2024-07-01", 1, MANSUETO, 3],
        ["r1", "2026-09-20", 1, RAW, 3],
        ["r1", "2026-10-01", 1, ARCHIVE, 5],
        ["r2", "2024-07-01", 1, MANSUETO, 2],
    ]
    assert _qa_counts(qa, "r1") == {views.REASON_NOT_PRIMARY_SOURCE: 4, views.REASON_NO_DECLARED_SOURCE: 2}
    assert _qa_counts(qa, "r2") == {views.REASON_PRIMARY_SOURCE_ABSENT: 2}
    for route in ("r1", "r2"):
        part = qa[qa["route"] == route]
        assert part["count"].sum() == int(part["rows_in"].iloc[0] - part["rows_out"].iloc[0])
    assert got.index.equals(pd.RangeIndex(len(got)))
    assert got.sort_values(KEYS, kind="stable").index.equals(got.index)

    # filters
    r2, r2_qa = views.read_run_level(tmp_path, routes=["r2"])
    assert set(r2["route"]) == {"r2"} and len(r2) == 2
    assert _qa_counts(r2_qa, "r2") == {views.REASON_PRIMARY_SOURCE_ABSENT: 2} and set(r2_qa["route"]) == {"r2"}
    assert len(views.read_run_level(tmp_path, routes="r2")[0]) == 2  # one route as a plain string
    window, window_qa = views.read_run_level(tmp_path, start="2026-09-01", end="2026-09-30")  # both bounds inclusive
    assert set(window["service_date"]) == {"2026-09-20"} and len(window) == 3
    assert window_qa["rows_in"].iloc[0] == 3 and window_qa["count"].sum() == 0
    both, _ = views.read_run_level(tmp_path, start="2024-07-01", end="2026-10-01")
    pd.testing.assert_frame_equal(both, want)
    day, _ = views.read_run_level(tmp_path, start="2026-10-01", end="2026-10-01")
    assert set(day["source"]) == {ARCHIVE}

    # columns: a subset in RUN_LEVEL_COLUMNS order, the same rows, the same QA
    slim, slim_qa = views.read_run_level(tmp_path, columns=["arrival_time", "route"])
    assert list(slim.columns) == ["route", "arrival_time"]
    pd.testing.assert_frame_equal(slim, want[["route", "arrival_time"]])
    pd.testing.assert_frame_equal(slim_qa, qa)
    assert list(views.read_run_level(tmp_path, columns=["stop_id"])[0].columns) == ["stop_id"]
    with pytest.raises(ValueError, match="not_a_column"):
        views.read_run_level(tmp_path, columns=["route", "not_a_column"])
    with pytest.raises(ValueError):
        views.read_run_level(tmp_path, columns=[])

    assert _sha(paths) == before  # the reader never writes


def test_read_run_level_edges(tmp_path: Path):
    # one source only, the script's hive-looking layout: no pid column, exactly the run-level columns
    solo = tmp_path / "solo"
    path = solo / "source=mansueto" / "pid=6414" / "year=2026.parquet"
    path.parent.mkdir(parents=True)
    _rows(MANSUETO, "2024-07-01", n=3).to_parquet(path, index=False)
    got, qa = views.read_run_level(solo)
    assert list(got.columns) == views.RUN_LEVEL_COLUMNS and len(got) == 3
    assert got["bracket_gap_s"].isna().all()
    assert _qa_counts(qa, "r1") == {} and qa[["rows_in", "rows_out"]].iloc[0].tolist() == [3, 3]

    # the October hole: a raw day with no archive file reads as nothing, and the QA says why
    hole = tmp_path / "hole"
    raw = hole / "source=mansueto_raw" / "2026-10-01.parquet"
    raw.parent.mkdir(parents=True)
    _rows(RAW, "2026-10-01", n=4, unit="us").to_parquet(raw, index=False)
    for kwargs in ({"start": "2026-10-01", "end": "2026-10-01"}, {}):
        empty, empty_qa = views.read_run_level(hole, **kwargs)
        pd.testing.assert_frame_equal(empty, views._empty_run_level(), check_dtype=True)
        assert _qa_counts(empty_qa, "r1") == {views.REASON_PRIMARY_SOURCE_ABSENT: 4}
        assert empty_qa[["rows_in", "rows_out"]].iloc[0].tolist() == [4, 0]
    slim, _ = views.read_run_level(hole, columns=["route", "arrival_time"])
    pd.testing.assert_frame_equal(slim, views._empty_run_level()[["route", "arrival_time"]])
    # a whole-day archive gap (the index lacks the day) hands the day to the raw CSVs
    index = {"days": [{"date": d, "files": {"bus": {"path": d}}} for d in ("2026-09-28", "2026-09-29", "2026-10-02")]}
    fell_back, fell_back_qa = views.read_run_level(hole, index=index)
    assert len(fell_back) == 4 and set(fell_back["source"]) == {RAW} and _qa_counts(fell_back_qa, "r1") == {}
    assert cal.primary_source(["2026-10-01"], index=index).tolist() == [RAW]

    # filters that match nothing: the same empty frame, a typed empty QA table
    _write_layout(tmp_path / "full")
    for kwargs in ({"routes": ["nope"]}, {"routes": []}, {"start": "2030-01-01"}, {"start": "2026-10-02", "end": "2026-09-01"}):
        empty, empty_qa = views.read_run_level(tmp_path / "full", **kwargs)
        pd.testing.assert_frame_equal(empty, views._empty_run_level(), check_dtype=True)
        assert list(empty_qa.columns) == views.READER_QA_COLUMNS and len(empty_qa) == 0
        assert {c: empty_qa[c].dtype for c in ("rows_in", "rows_out", "count")} == {c: np.dtype("int64") for c in ("rows_in", "rows_out", "count")}

    # a root with no parquet file is an error, not an empty result
    (tmp_path / "bare" / "source=archive").mkdir(parents=True)
    for missing in (tmp_path / "bare", tmp_path / "does-not-exist"):
        with pytest.raises(FileNotFoundError):
            views.read_run_level(missing)
    with pytest.raises(ValueError):
        views.read_run_level(solo, start="not-a-date")


# --- cta.views.STOP_KEY ----------------------------------------------------------------------------------------------


def test_stop_key():
    assert views.STOP_KEY == ["route", "direction", "stop_id"]
    view = _frame(
        _rows(ARCHIVE, "2026-10-01", route="r1", n=2),  # pattern p-r1, stops s0 and s1
        _rows(ARCHIVE, "2026-10-01", route="r1", n=2).assign(pattern_id="p-r1-short"),  # a second pattern of the direction
        _rows(ARCHIVE, "2026-10-01", route="r2", n=1),  # stop s0 again, on another route
        _rows(ARCHIVE, "2026-10-01", route="r1", n=1).assign(direction="Southbound"),  # stop s0, the other direction
    )
    groups = view.groupby(views.STOP_KEY)
    assert groups.ngroups == 4  # (r1, N, s0), (r1, N, s1), (r2, N, s0), (r1, S, s0)
    pooled = groups.get_group(("r1", "Northbound", "s0"))
    assert sorted(pooled["pattern_id"]) == ["p-r1", "p-r1-short"]  # both patterns pooled, each arrival keeps its pattern_id
    assert groups.size().loc[("r2", "Northbound", "s0")] == 1
    assert {k for k in groups.groups if k[2] == "s0"} == {("r1", "Northbound", "s0"), ("r2", "Northbound", "s0"), ("r1", "Southbound", "s0")}
