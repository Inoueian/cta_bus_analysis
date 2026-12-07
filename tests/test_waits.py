"""Acceptance tests for specs/wait-time-distribution.md: cta.waits.headways and cta.waits.wait_cells. Offline.

Hand-built defaults (the spec's "Hand-built defaults"; a case names only what differs): route ``8``, direction
``Northbound``, stop ``S1``, source ``mansueto``, pattern ``P1`` at ``stop_sequence_index`` 1, on Tuesday 2025-12-02,
``service_date`` the Chicago date of ``arrival_time``. Times are Chicago wall clock unless they end in ``Z``. The
pattern table holds ``P1`` (ranks 0 to 4 at ``S0`` to ``S4``) and its short turn ``P2`` (ranks 0 to 3).

``test_day_types`` lives in tests/test_calendar.py. The fixture test reads
tests/fixtures/mansueto_2025-12-02_routes8_65_66.parquet with tests/fixtures/getpatterns/.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from cta import bustracker, mansueto, qa_baseline, views, waits
from cta import calendar as cal

FIXTURES = Path(__file__).resolve().parent / "fixtures"
GETPATTERNS_DIR = FIXTURES / "getpatterns"
ROUTES_8_65_66_PIDS = Path(__file__).resolve().parent.parent / "notebooks" / "routes_8_65_66_pids.json"
FIXTURE_2025_12_02 = FIXTURES / "mansueto_2025-12-02_routes8_65_66.parquet"
TZ = "America/Chicago"
DAY = "2025-12-02"
KEY = list(views.STOP_KEY)
STR = pd.Series(["x"]).astype(str).dtype  # the "str" the spec's Outputs name: StringDtype under pandas 3, object under 2
UTC_NS = "datetime64[ns, UTC]"
WAITS_CASE = "waits_2025_12_02_routes8_65_66"  # cta.qa_baseline.FIXTURE_CASES
KG = {"known_gaps": [{"start": "2026-10-29T07:15-05:00", "end": "2026-10-29T07:30-05:00", "feeds": ["bus"], "note": "test"}]}


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch):
    def _refuse(*args, **kwargs):
        raise AssertionError(f"network call attempted in tests: {args[:1]}")

    monkeypatch.setattr(mansueto, "http_head", _refuse)
    monkeypatch.setattr(mansueto, "http_range", _refuse)
    monkeypatch.setattr(mansueto, "download", _refuse)


# --- hand-built inputs -------------------------------------------------------------------------------


def _ts(value: str, day: str = DAY) -> pd.Timestamp:
    """``HH:MM[:SS]`` on ``day``, or ``YYYY-MM-DD HH:MM[:SS]``, Chicago wall clock; a trailing ``Z`` means UTC."""
    if value.endswith("Z"):
        return pd.Timestamp(value[:-1], tz="UTC")
    text = value if len(value) > 8 else f"{day} {value}"
    return pd.Timestamp(text, tz=TZ).tz_convert("UTC")


def _rows(times, *, day: str = DAY, route: str = "8", direction: str = "Northbound", stop_id: str = "S1",
          source: str = "mansueto", pattern_id: str = "P1", rank: int = 1, service_date: str | None = None) -> pd.DataFrame:
    """One view row (``WAIT_INPUT_COLUMNS``) per time, in the order given."""
    arrivals = pd.Series([_ts(t, day) for t in times], dtype=UTC_NS)
    dates = arrivals.dt.tz_convert(TZ).dt.strftime("%Y-%m-%d") if service_date is None else pd.Series([service_date] * len(times))
    out = pd.DataFrame(
        {
            "route": route,
            "direction": direction,
            "stop_id": stop_id,
            "pattern_id": pattern_id,
            "stop_sequence_index": np.full(len(times), rank, dtype="int64"),
            "arrival_time": arrivals,
            "service_date": list(dates),
            "source": source,
        }
    )
    for c in KEY + ["pattern_id", "service_date", "source"]:
        out[c] = out[c].astype(str)
    return out[waits.WAIT_INPUT_COLUMNS]


def _view(*parts: pd.DataFrame) -> pd.DataFrame:
    return pd.concat(parts, ignore_index=True)


def _pattern_stops() -> pd.DataFrame:
    rows = [("P1", r) for r in range(5)] + [("P2", r) for r in range(4)]
    df = pd.DataFrame(
        {
            "pid": [p for p, _ in rows],
            "rtdir": "Northbound",
            "seq": [r + 1 for _, r in rows],
            "stpid": [f"S{r}" for _, r in rows],
            "stpnm": [f"Stop {r}" for _, r in rows],
            "lat": 41.9,
            "lon": -87.6,
            "pdist_ft": [1000.0 * r for _, r in rows],
            "stop_rank": np.array([r for _, r in rows], dtype="int64"),
        }
    )
    return df[bustracker.PATTERN_STOP_COLUMNS]


PS = _pattern_stops()


def _headways(view: pd.DataFrame, **kw):
    return waits.headways(view, PS, **kw)


def _cells(view: pd.DataFrame, **kw):
    """``headways`` at its defaults, then ``wait_cells`` with ``kw``."""
    h, _ = waits.headways(view, PS)
    return waits.wait_cells(h, **kw)


# --- QA and schema checks ----------------------------------------------------------------------------


def _stage(qa: pd.DataFrame, stage: str, route: str = "8") -> tuple[int, int, dict]:
    part = qa[(qa["stage"] == stage) & (qa["route"] == route)]
    assert len(part) > 0, (stage, route)
    assert part["rows_in"].nunique() == 1 and part["rows_out"].nunique() == 1
    reasons = {r: int(c) for r, c in zip(part["reason"], part["count"]) if not pd.isna(r)}
    return int(part["rows_in"].iloc[0]), int(part["rows_out"].iloc[0]), reasons


def _assert_additive(qa: pd.DataFrame) -> None:
    assert list(qa.columns) == waits.WAIT_QA_COLUMNS
    for col in ("rows_in", "rows_out", "count"):
        assert qa[col].dtype == "int64", col
    for (route, stage), part in qa.groupby(["route", "stage"], sort=False):
        assert part["rows_in"].nunique() == 1 and part["rows_out"].nunique() == 1, (route, stage)
        assert int(part["count"].sum()) == int(part["rows_in"].iloc[0] - part["rows_out"].iloc[0]), (route, stage)


def _assert_headways_schema(h: pd.DataFrame) -> None:
    assert list(h.columns) == waits.HEADWAY_COLUMNS
    for c in KEY + ["source"]:
        assert h[c].dtype == STR, c
    for c in ("prev_arrival_time", "arrival_time"):
        assert str(h[c].dtype) == UTC_NS, c
    assert h["headway_s"].dtype == "float64"
    order = h.sort_values(KEY + ["arrival_time"], kind="stable")
    assert h.index.equals(order.index), "headways not sorted by STOP_KEY, arrival_time"


def _assert_cells_schema(cells: pd.DataFrame, hist: pd.DataFrame) -> None:
    assert list(cells.columns) == waits.WAIT_CELL_COLUMNS
    assert list(hist.columns) == waits.WAIT_HISTOGRAM_COLUMNS
    for frame in (cells, hist):
        for c in KEY + ["source", "day_type"]:
            assert frame[c].dtype == STR, c
        for c in ("hour_from", "hour_to"):
            assert frame[c].dtype == "int64", c
    for c in ("n_days", "n_headways"):
        assert cells[c].dtype == "int64", c
    for c in waits.WAIT_CELL_COLUMNS[len(KEY) + 6:]:
        assert cells[c].dtype == "float64", c
    assert hist["bin_start_s"].dtype == "int64" and hist["share"].dtype == "float64"
    assert (cells["rider_s"] > 0).all()
    if len(hist):
        sums = hist.groupby(KEY + ["source", "day_type", "hour_from", "hour_to"])["share"].sum()
        assert np.allclose(sums.to_numpy(), 1.0), sums
    # sorted by STOP_KEY, source, DAY_TYPES order, hour_from (histogram: then bin_start_s)
    rank = {d: i for i, d in enumerate(cal.DAY_TYPES)}
    order = cells.assign(_d=cells["day_type"].map(rank)).sort_values(KEY + ["source", "_d", "hour_from"], kind="stable")
    assert cells.index.equals(order.index), "cells not sorted"
    order = hist.assign(_d=hist["day_type"].map(rank)).sort_values(KEY + ["source", "_d", "hour_from", "bin_start_s"], kind="stable")
    assert hist.index.equals(order.index), "histogram not sorted"


def _cell(cells: pd.DataFrame, hour_from: int, **match) -> pd.Series:
    part = cells[cells["hour_from"] == hour_from]
    for col, value in match.items():
        part = part[part[col] == value]
    assert len(part) == 1, (hour_from, match, cells)
    return part.iloc[0]


def _hist(hist: pd.DataFrame, hour_from: int) -> pd.DataFrame:
    return hist[hist["hour_from"] == hour_from].reset_index(drop=True)


# --- test_wait_inputs --------------------------------------------------------------------------------


def _raises_value_error(fn, label: str) -> None:
    try:
        fn()
    except ValueError:
        return
    raise AssertionError(f"no ValueError: {label}")


def test_wait_inputs():
    # Pins: specs/wait-time-distribution.md Method 2. Catches: treating an unknown pattern as never at its last stop.
    _raises_value_error(lambda: _headways(_rows(["07:00"], pattern_id="P9")), "pattern P9")

    # Pins: specs/wait-time-distribution.md Method 2. Catches: a null key forming its own group, or NaT sorting first.
    for column in ("route", "direction", "stop_id", "service_date", "arrival_time", "source"):
        view = _rows(["07:00"])
        view[column] = view[column].astype(object)
        view.loc[0, column] = None
        _raises_value_error(lambda: _headways(view), f"headways, null {column}")

    # Pins: specs/wait-time-distribution.md Method 2.
    # Catches: a null key forming its own group, or a NaN headway_s turning into a NaN mean.
    for column in ("route", "direction", "stop_id", "source", "prev_arrival_time", "arrival_time", "headway_s"):
        h, _ = _headways(_rows(["07:00", "07:10"]))
        assert len(h) == 1
        h[column] = h[column].astype(object)
        h.loc[h.index[0], column] = None
        _raises_value_error(lambda: waits.wait_cells(h), f"wait_cells, null {column}")

    # Pins: specs/wait-time-distribution.md Method 2.
    # Catches: passing input dtypes through, which changes the script's dtypes when routes are concatenated.
    view = _rows(["07:00", "07:10", "07:20"])
    cast = view.copy()
    for c in KEY + ["pattern_id", "service_date", "source"]:
        cast[c] = cast[c].astype(object)
    cast["arrival_time"] = cast["arrival_time"].dt.as_unit("us")
    assert str(cast["arrival_time"].dtype) == "datetime64[us, UTC]" and cast["route"].dtype == object
    h, qa = _headways(view)
    h_cast, qa_cast = _headways(cast)
    _assert_headways_schema(h)
    pd.testing.assert_frame_equal(h_cast, h)
    pd.testing.assert_frame_equal(qa_cast, qa)
    h_obj = h.copy()
    for c in KEY + ["source"]:
        h_obj[c] = h_obj[c].astype(object)
    for c in ("prev_arrival_time", "arrival_time"):
        h_obj[c] = h_obj[c].dt.as_unit("us")
    for got, want in zip(waits.wait_cells(h_obj), waits.wait_cells(h)):
        pd.testing.assert_frame_equal(got, want)
    cells, hist, _ = waits.wait_cells(h)
    _assert_cells_schema(cells, hist)

    # Pins: specs/wait-time-distribution.md Method 2. Catches: a crash, or object columns, on an empty route.
    empty = views._empty_run_level()[waits.WAIT_INPUT_COLUMNS]
    h0, qa0 = _headways(empty)
    assert len(h0) == 0 and len(qa0) == 0
    _assert_headways_schema(h0)
    _assert_additive(qa0)
    cells0, hist0, qa_cells0 = waits.wait_cells(h0)
    assert len(cells0) == len(hist0) == len(qa_cells0) == 0
    _assert_cells_schema(cells0, hist0)
    _assert_additive(qa_cells0)

    # Pins: specs/wait-time-distribution.md Method 2. Catches: returning the bare empty QA table when rows were dropped.
    h65, qa65 = _headways(_rows(["07:00", "07:10", "07:20"], route="65", day="2026-06-30"))
    assert len(h65) == 0
    _assert_headways_schema(h65)
    assert _stage(qa65, waits.STAGE_ARRIVALS, "65") == (3, 0, {waits.REASON_RUN_LIST_INCOMPLETE: 3})
    _assert_additive(qa65)


# --- test_arrival_exclusions -------------------------------------------------------------------------


def test_arrival_exclusions():
    cases = []

    # Pins: specs/wait-time-distribution.md Method 3; RETIRED_PID_FREE_FROM["65"].
    # Catches: cutting on the arrival's Chicago date, or <= for <.
    late = _rows(["2026-07-01 00:30"], route="65", service_date="2026-06-30")
    h, qa = _headways(late)
    assert _stage(qa, waits.STAGE_ARRIVALS, "65") == (1, 0, {waits.REASON_RUN_LIST_INCOMPLETE: 1})
    cases.append(qa)
    first_day = _rows(["2026-07-01 00:30"], route="65", service_date="2026-07-01")
    h, qa = _headways(first_day)
    assert _stage(qa, waits.STAGE_ARRIVALS, "65") == (1, 1, {})
    cases.append(qa)

    # Pins: RETIRED_PID_FREE_FROM["66"].
    h, qa = _headways(_rows(["07:00", "07:10"], route="66", day="2025-06-30"))
    assert _stage(qa, waits.STAGE_ARRIVALS, "66") == (2, 0, {waits.REASON_RUN_LIST_INCOMPLETE: 2})
    cases.append(qa)
    h, qa = _headways(_rows(["07:00", "07:10"], route="66", day="2025-07-01"))
    assert _stage(qa, waits.STAGE_ARRIVALS, "66") == (2, 2, {}) and len(h) == 1
    cases.append(qa)

    # Pins: specs/wait-time-distribution.md Method 3, a route with no cut. Catches: a KeyError, or dropping a route missing from the dict.
    h, qa = _headways(_rows(["07:00", "07:10"], day="2022-06-01"))
    assert _stage(qa, waits.STAGE_ARRIVALS) == (2, 2, {}) and len(h) == 1
    cases.append(qa)

    # Pins: specs/wait-time-distribution.md Method 3, dropped rows take no part in Method 4.
    # Catches: pairing before dropping, which leaves a 23:50 to 00:10 headway.
    view = _view(
        _rows(["2026-06-30 23:50"], route="65", service_date="2026-06-30"),
        _rows(["2026-07-01 00:10", "2026-07-01 00:20"], route="65", service_date="2026-07-01"),
    )
    h, qa = _headways(view)
    assert len(h) == 1
    assert h["prev_arrival_time"].iloc[0] == _ts("2026-07-01 00:10") and h["arrival_time"].iloc[0] == _ts("2026-07-01 00:20")
    assert h["headway_s"].iloc[0] == 600.0
    assert _stage(qa, waits.STAGE_ARRIVALS, "65") == (3, 2, {waits.REASON_RUN_LIST_INCOMPLETE: 1})
    cases.append(qa)

    # Pins: ARCHIVE_HELD_BACK.
    assert waits.ARCHIVE_HELD_BACK is True
    archive_row = _rows(["07:00"], day="2026-10-29", source="archive")
    h, qa = _headways(archive_row)
    assert _stage(qa, waits.STAGE_ARRIVALS) == (1, 0, {waits.REASON_ARCHIVE_HELD_BACK: 1})
    cases.append(qa)
    h, qa = _headways(archive_row, hold_archive=False)
    assert _stage(qa, waits.STAGE_ARRIVALS) == (1, 1, {})
    cases.append(qa)

    # Pins: specs/wait-time-distribution.md Method 3. Catches: holding back every source but mansueto.
    h, qa = _headways(_rows(["07:00"], day="2026-09-27", source="mansueto_raw"))
    assert _stage(qa, waits.STAGE_ARRIVALS) == (1, 1, {})
    cases.append(qa)

    # Pins: specs/wait-time-distribution.md Method 3, last_stop_arrival.
    # Catches: judging "last" per direction (rank 4 of P1), which keeps the P2 row, or per stop (S3 ends P2),
    # which drops the P1 rows too and leaves no headway.
    view = _view(
        _rows(["07:00"], stop_id="S3", rank=3),
        _rows(["07:10"], stop_id="S3", rank=3, pattern_id="P2"),
        _rows(["07:20"], stop_id="S3", rank=3),
    )
    h, qa = _headways(view)
    assert _stage(qa, waits.STAGE_ARRIVALS) == (3, 2, {waits.REASON_LAST_STOP_ARRIVAL: 1})
    assert len(h) == 1 and h["headway_s"].iloc[0] == 1200.0
    assert h["prev_arrival_time"].iloc[0] == _ts("07:00") and h["arrival_time"].iloc[0] == _ts("07:20")
    cases.append(qa)

    # Pins: specs/wait-time-distribution.md Method 3, first reason that applies.
    h, qa = _headways(_rows(["07:00"], day="2026-10-29", source="archive", stop_id="S3", rank=3, pattern_id="P2"))
    assert _stage(qa, waits.STAGE_ARRIVALS) == (1, 0, {waits.REASON_ARCHIVE_HELD_BACK: 1})
    cases.append(qa)

    # each case: per route, the wait_arrivals reasons sum to rows_in - rows_out
    for qa in cases:
        _assert_additive(qa)


# --- test_headways_sequence_and_breaks ---------------------------------------------------------------


def test_headways_sequence_and_breaks():
    checked = []

    # Pins: specs/wait-time-distribution.md Method 4, sort by time across service dates.
    # Catches: pairing within a service date (one 1200 s headway), or in input order (1200 s, then -600 s).
    view = _view(_rows(["23:00", "23:20"], service_date="2025-12-02"), _rows(["23:10"], service_date="2025-12-03"))
    h, qa = _headways(view)
    assert h["headway_s"].tolist() == [600.0, 600.0]
    assert h["prev_arrival_time"].tolist() == [_ts("23:00"), _ts("23:10")]
    assert h["arrival_time"].tolist() == [_ts("23:10"), _ts("23:20")]
    checked.append((view, h, qa))

    # Pins: specs/wait-time-distribution.md Method 4. Catches: grouping by stop alone.
    view = _view(_rows(["07:00", "07:10"]), _rows(["07:05"], direction="Southbound"))
    h, qa = _headways(view)
    assert len(h) == 1 and h["headway_s"].iloc[0] == 600.0
    assert tuple(h.loc[h.index[0], KEY]) == ("8", "Northbound", "S1")
    checked.append((view, h, qa))

    # Pins: specs/wait-time-distribution.md Method 4, spans_known_gap.
    # Catches: testing only whether an arrival falls inside the window (neither does).
    view = _rows(["07:00", "07:45"], day="2026-10-29", source="archive")
    h, qa = _headways(view, index=KG, hold_archive=False)
    assert len(h) == 0
    assert _stage(qa, waits.STAGE_HEADWAYS) == (1, 0, {waits.REASON_SPANS_KNOWN_GAP: 1})
    checked.append((view, h, qa))

    # Pins: specs/wait-time-distribution.md Method 4, first reason that applies.
    view = _view(_rows(["07:00"], day="2026-10-29", source="mansueto_raw"), _rows(["07:45"], day="2026-10-29", source="archive"))
    h, qa = _headways(view, index=KG, hold_archive=False)
    assert len(h) == 0
    assert _stage(qa, waits.STAGE_HEADWAYS) == (1, 0, {waits.REASON_SPANS_KNOWN_GAP: 1})
    checked.append((view, h, qa))

    # Pins: specs/wait-time-distribution.md Method 4. Catches: applying archive windows to other sources.
    view = _rows(["07:00", "07:45"], day="2026-10-29", source="mansueto")
    h, qa = _headways(view, index=KG, hold_archive=False)
    assert h["headway_s"].tolist() == [2700.0]
    checked.append((view, h, qa))

    # Pins: specs/wait-time-distribution.md Method 4, a window's edge. Catches: <= for <, which drops pairs that only touch the window.
    for times in (["07:00", "07:15"], ["07:30", "07:45"]):
        view = _rows(times, day="2026-10-29", source="archive")
        h, qa = _headways(view, index=KG, hold_archive=False)
        assert h["headway_s"].tolist() == [900.0], times
        checked.append((view, h, qa))

    # Pins: specs/wait-time-distribution.md Method 4, source_change.
    view = _view(_rows(["2026-09-27 23:50"], source="mansueto_raw"), _rows(["2026-09-28 00:05"], source="archive"))
    h, qa = _headways(view, hold_archive=False)
    assert len(h) == 0 and _stage(qa, waits.STAGE_HEADWAYS) == (1, 0, {waits.REASON_SOURCE_CHANGE: 1})
    checked.append((view, h, qa))

    # Pins: specs/wait-time-distribution.md Method 4, first reason that applies.
    # Catches: checking MAX_HEADWAY_S first, which moves every stop's pair at the handover into service_break.
    view = _view(_rows(["2026-07-27 22:00"], source="mansueto"), _rows(["2026-08-13 05:00"], source="mansueto_raw"))
    h, qa = _headways(view)
    assert len(h) == 0 and _stage(qa, waits.STAGE_HEADWAYS) == (1, 0, {waits.REASON_SOURCE_CHANGE: 1})
    checked.append((view, h, qa))

    # Pins: MAX_HEADWAY_S. Catches: >= for >.
    assert waits.MAX_HEADWAY_S == 7200
    view = _rows(["07:00", "09:00"])
    h, qa = _headways(view)
    assert h["headway_s"].tolist() == [7200.0]
    checked.append((view, h, qa))
    view = _rows(["07:00", "09:00:01"])
    h, qa = _headways(view)
    assert len(h) == 0 and _stage(qa, waits.STAGE_HEADWAYS) == (1, 0, {waits.REASON_SERVICE_BREAK: 1})
    checked.append((view, h, qa))

    # Pins: specs/wait-time-distribution.md Method 4. Catches: dropping equal times as duplicates.
    view = _rows(["07:00", "07:00"])
    h, qa = _headways(view)
    assert h["headway_s"].tolist() == [0.0]
    checked.append((view, h, qa))

    # each case: HEADWAY_COLUMNS with their dtypes, sorted; per route, rows_in is kept arrivals minus stop keys
    for view, h, qa in checked:
        _assert_headways_schema(h)
        _assert_additive(qa)
        for route in qa["route"].unique():
            _, kept, _ = _stage(qa, waits.STAGE_ARRIVALS, route)
            rows_in, rows_out, _ = _stage(qa, waits.STAGE_HEADWAYS, route)
            keys = view[view["route"] == route][KEY].drop_duplicates()  # every case above keeps all its arrivals
            assert kept == int((view["route"] == route).sum())
            assert rows_in == kept - len(keys)
            assert rows_out == int((h["route"] == route).sum())


# --- test_rider_time_pieces --------------------------------------------------------------------------


def test_rider_time_pieces():
    checked = []  # (cells, qa, expected rider seconds)

    # Pins: specs/wait-time-distribution.md Method 5. Catches: putting the whole headway in the hour it starts or ends in.
    cells, hist, qa = _cells(_rows(["14:45", "15:45"]))
    assert len(cells) == 2
    c14, c15 = _cell(cells, 14), _cell(cells, 15)
    assert c14["rider_s"] == pytest.approx(900, abs=0.01) and c14["mean_wait_s"] == pytest.approx(3150, abs=0.01)
    assert c15["rider_s"] == pytest.approx(2700, abs=0.01) and c15["mean_wait_s"] == pytest.approx(1350, abs=0.01)
    checked.append((cells, qa, 3600))

    # Pins: specs/wait-time-distribution.md Method 5, the window.
    # Catches: clipping at the UTC date, or dropping a headway that crosses the window's edge.
    midnight = _rows(["2025-12-02 23:50", "2025-12-03 00:10"])
    cells, hist, qa = _cells(midnight, start=DAY, end=DAY)
    assert len(cells) == 1
    c = _cell(cells, 23)
    assert c["day_type"] == "Tue" and c["hour_to"] == 24
    assert c["rider_s"] == pytest.approx(600, abs=0.01) and c["mean_wait_s"] == pytest.approx(900, abs=0.01)
    checked.append((cells, qa, 600))

    # Pins: specs/wait-time-distribution.md Method 5, an open side. Catches: closing an open end at start.
    cells, hist, qa = _cells(midnight, start=DAY, end=None)
    assert len(cells) == 2
    c = _cell(cells, 0)
    assert c["day_type"] == "Wed"
    assert c["rider_s"] == pytest.approx(600, abs=0.01) and c["mean_wait_s"] == pytest.approx(300, abs=0.01)
    checked.append((cells, qa, 1200))

    # Pins: specs/wait-time-distribution.md Method 5, no_rider_time. Catches: a headway outside the window leaving a zero-width cell.
    cells, hist, qa = _cells(_rows(["07:00", "07:10"], day="2025-12-03"), start=DAY, end=DAY)
    assert len(cells) == 0 and len(hist) == 0
    assert _stage(qa, waits.STAGE_CELLS) == (1, 0, {waits.REASON_NO_RIDER_TIME: 1})
    checked.append((cells, qa, 0))

    # Pins: specs/wait-time-distribution.md Method 5, no_rider_time. Catches: a cell with rider_s 0 and a NaN mean.
    cells, hist, qa = _cells(_rows(["07:00", "07:00"]))
    assert len(cells) == 0 and len(hist) == 0
    assert _stage(qa, waits.STAGE_CELLS) == (1, 0, {waits.REASON_NO_RIDER_TIME: 1})
    checked.append((cells, qa, 0))

    # Pins: specs/wait-time-distribution.md Method 5, hours. Catches: keeping the headway in a cell outside hours.
    cells, hist, qa = _cells(_rows(["02:00", "03:00"]), hours=[(6, 20)])
    assert len(cells) == 0
    assert _stage(qa, waits.STAGE_CELLS) == (1, 0, {waits.REASON_NO_RIDER_TIME: 1})
    checked.append((cells, qa, 0))

    # Pins: specs/wait-time-distribution.md Method 5, UTC-hour cuts.
    # Catches: Timestamp.floor("h") on local time (raises), or two hour-1 rows.
    cells, hist, qa = _cells(_rows(["2025-11-02 06:30Z", "2025-11-02 07:30Z"]), start="2025-11-02", end="2025-11-02")
    assert len(cells) == 1
    c = _cell(cells, 1)
    assert c["rider_s"] == pytest.approx(3600, abs=0.01) and c["mean_wait_s"] == pytest.approx(1800, abs=0.01)
    checked.append((cells, qa, 3600))

    # Pins: specs/wait-time-distribution.md Method 5. Catches: cutting at local hours.
    cells, hist, qa = _cells(_rows(["2026-03-08 07:30Z", "2026-03-08 08:30Z"]))
    assert sorted(cells["hour_from"]) == [1, 3]
    c1, c3 = _cell(cells, 1), _cell(cells, 3)
    assert c1["rider_s"] == pytest.approx(1800, abs=0.01) and c1["mean_wait_s"] == pytest.approx(2700, abs=0.01)
    assert c3["rider_s"] == pytest.approx(1800, abs=0.01) and c3["mean_wait_s"] == pytest.approx(900, abs=0.01)
    checked.append((cells, qa, 3600))

    # Pins: specs/wait-time-distribution.md Method 5. Catches: counting a cut twice, or rider time before a key's first arrival.
    for cells, qa, seconds in checked:
        assert float(cells["rider_s"].sum()) == pytest.approx(seconds, abs=0.01)
        _assert_additive(qa)


# --- test_wait_cell_stats ----------------------------------------------------------------------------


def _every(step_min: int, start: str = "06:00", end: str = "08:00") -> list[str]:
    times = pd.date_range(f"{DAY} {start}", f"{DAY} {end}", freq=f"{step_min}min")
    return [t.strftime("%H:%M") for t in times]


def test_wait_cell_stats():
    with_cells = []

    # Pins: specs/wait-time-distribution.md Method 6. Catches: quantiles of headways (p50 600) instead of waits.
    cells, hist, _ = _cells(_rows(_every(10)))
    assert cells["hour_from"].tolist() == [6, 7] and (cells["day_type"] == "Tue").all()
    for hour in (6, 7):
        c = _cell(cells, hour)
        assert c["rider_s"] == pytest.approx(3600, abs=0.01)
        assert c["mean_wait_s"] == pytest.approx(300, abs=0.01) and c["even_wait_s"] == pytest.approx(300, abs=0.01)
        assert (c["p50_wait_s"], c["p75_wait_s"], c["p90_wait_s"], c["p95_wait_s"]) == pytest.approx((300, 450, 540, 570), abs=1)
        assert c["share_over_10_min"] == pytest.approx(0, abs=1e-9) and c["share_over_15_min"] == pytest.approx(0, abs=1e-9)
        assert (c["n_headways"], c["n_days"]) == (6, 1)
        hh = _hist(hist, hour)
        assert hh["bin_start_s"].tolist() == list(range(0, 600, 60))
        assert np.allclose(hh["share"], 0.1)
    with_cells.append((cells, hist))

    # Pins: specs/wait-time-distribution.md Method 6, WAIT_QUANTILES, WAIT_OVER_MINUTES, WAIT_BIN_S.
    # Catches: an unweighted mean of half-headways (300) for the rider's mean wait.
    assert waits.WAIT_QUANTILES == (0.5, 0.75, 0.9, 0.95) and waits.WAIT_OVER_MINUTES == (10, 15) and waits.WAIT_BIN_S == 60
    cells, hist, _ = _cells(_rows(["07:00", "07:02", "07:20", "07:22", "07:40", "07:42", "08:00"]))
    c = _cell(cells, 7)
    assert c["mean_wait_s"] == pytest.approx(492, abs=0.01) and c["even_wait_s"] == pytest.approx(300, abs=0.01)
    assert (c["p50_wait_s"], c["p75_wait_s"], c["p90_wait_s"], c["p95_wait_s"]) == pytest.approx((480, 780, 960, 1020), abs=1)
    assert c["share_over_10_min"] == pytest.approx(0.4, abs=1e-9) and c["share_over_15_min"] == pytest.approx(0.15, abs=1e-9)
    hh = _hist(hist, 7)
    assert hh["bin_start_s"].tolist() == list(range(0, 1080, 60))
    assert np.allclose(hh["share"], [0.1, 0.1] + [0.05] * 16)
    with_cells.append((cells, hist))

    # Pins: specs/wait-time-distribution.md Method 6, the percentile rule.
    # Catches: interpolating across the flat stretch (2250) or taking its upper end (2700).
    cells, hist, _ = _cells(_rows(["14:00", "14:15", "14:45", "15:45"]))
    assert _cell(cells, 14)["p75_wait_s"] == pytest.approx(1800, abs=1)
    with_cells.append((cells, hist))

    # Pins: specs/wait-time-distribution.md Method 6, histogram. Catches: dropping leading zero bins.
    one = _rows(["14:45", "15:45"])
    cells, hist, _ = _cells(one)
    hh = _hist(hist, 14)
    assert hh["bin_start_s"].tolist() == list(range(0, 3600, 60))
    assert np.allclose(hh.loc[hh["bin_start_s"] <= 2640, "share"], 0)
    assert np.allclose(hh.loc[hh["bin_start_s"] >= 2700, "share"], 1 / 15)
    # Pins: specs/wait-time-distribution.md Method 6, even_wait_s.
    # Catches: dividing by the piece's length instead of the headway's (450 and 1350).
    assert _cell(cells, 14)["even_wait_s"] == pytest.approx(1800, abs=0.01)
    assert _cell(cells, 15)["even_wait_s"] == pytest.approx(1800, abs=0.01)
    with_cells.append((cells, hist))

    # Pins: specs/wait-time-distribution.md Method 6, hour ranges. Catches: an inclusive hour_to.
    day_cells, day_hist, _ = _cells(one, hours=[(6, 20)])
    assert len(day_cells) == 1
    c = _cell(day_cells, 6)
    assert c["hour_to"] == 20 and c["rider_s"] == pytest.approx(3600, abs=0.01) and c["mean_wait_s"] == pytest.approx(1800, abs=0.01)
    with_cells.append((day_cells, day_hist))
    split = _cells(one, hours=[(14, 15), (15, 16)])
    for got, want in zip(split, _cells(one)):
        pd.testing.assert_frame_equal(got, want)

    # Pins: specs/wait-time-distribution.md Method 6.
    for bad in ([(14, 16), (15, 17)], [(20, 6)], [(6, 6)], [(-1, 3)], [(6, 25)]):
        with pytest.raises(ValueError):
            _cells(one, hours=bad)

    # Pins: specs/wait-time-distribution.md Method 6, n_headways. Catches: counting pieces.
    cells, hist, _ = _cells(_rows(["2025-11-02 06:30Z", "2025-11-02 07:30Z"]))
    assert _cell(cells, 1)["n_headways"] == 1
    with_cells.append((cells, hist))

    # Pins: specs/wait-time-distribution.md Method 6. Catches: pooling sources.
    view = _view(_rows(["07:00", "07:10", "07:20"], day="2026-07-23", source="mansueto"),
                 _rows(["07:00", "07:10", "07:20"], day="2026-08-13", source="mansueto_raw"))
    cells, hist, _ = _cells(view)
    assert len(cells) == 2 and (cells["day_type"] == "Thu").all() and (cells["hour_from"] == 7).all()
    assert sorted(cells["source"]) == ["mansueto", "mansueto_raw"]
    assert np.allclose(cells["rider_s"], 1200) and (cells["n_days"] == 1).all()
    with_cells.append((cells, hist))

    # Pins: specs/wait-time-distribution.md Method 6, day_type of the piece's Chicago date (Method 1).
    # Catches: taking the day from service_date (Fri).
    cells, hist, _ = _cells(_rows(["00:20", "00:40"], day="2025-12-06", service_date="2025-12-05"))
    assert len(cells) == 1 and _cell(cells, 0)["day_type"] == "Sat"
    with_cells.append((cells, hist))

    # Pins: specs/wait-time-distribution.md Method 6, sort order.
    # Catches: sorting day_type alphabetically (Fri, Mon, Sun, holiday) or by date (Fri, Sun, Mon, holiday).
    view = _view(*[_rows(["07:00", "07:10"], day=d) for d in ("2025-12-05", "2025-12-07", "2025-12-08", "2025-12-25")])
    cells, hist, _ = _cells(view)
    assert cells["day_type"].tolist() == ["Mon", "Fri", "Sun", "holiday"]
    with_cells.append((cells, hist))

    # Pins: specs/wait-time-distribution.md Method 6; Outputs.
    for cells, hist in with_cells:
        _assert_cells_schema(cells, hist)


# --- test_wait_interval ------------------------------------------------------------------------------


def test_wait_interval():
    # Pins: specs/wait-time-distribution.md Method 7. Catches: an infinite or zero-width interval from one day.
    cells, _, _ = _cells(_rows(_every(10)))
    assert cells["mean_wait_lo_s"].isna().all() and cells["mean_wait_hi_s"].isna().all()

    # Pins: specs/wait-time-distribution.md Method 7; WAIT_INTERVAL_LEVEL.
    # Catches: the headway as the unit (n = 15), a normal quantile (mean_wait_hi_s 596.0), or no floor at 0.
    assert waits.WAIT_INTERVAL_LEVEL == 0.95
    view = _view(_rows(_every(10), day="2025-12-02"), _rows(_every(10), day="2025-12-09"), _rows(_every(20), day="2025-12-16"))
    cells, _, _ = _cells(view)
    c = _cell(cells, 7)
    assert (c["n_days"], c["n_headways"]) == (3, 15)
    assert c["mean_wait_s"] == pytest.approx(400, abs=0.01) and c["even_wait_s"] == pytest.approx(360, abs=0.01)
    assert c["mean_wait_lo_s"] == 0
    assert c["mean_wait_hi_s"] == pytest.approx(830.3, abs=0.1)


# --- test_waits_fixture_2025_12_02 -------------------------------------------------------------------


def _routes_8_65_66() -> tuple[list[str], dict[str, str], pd.DataFrame]:
    """Copied from tests/test_views_mansueto.py (test modules do not import each other)."""
    pids = json.loads(ROUTES_8_65_66_PIDS.read_text())["pids"]
    ok = [p for p in pids if p.get("getpatterns_ok")]
    ids = [str(p["pid"]) for p in ok]
    return ids, {str(p["pid"]): str(p["route"]) for p in ok}, bustracker.pattern_stops_table(ids, GETPATTERNS_DIR)


def _build(day: str, validity: pd.DataFrame | None):
    """Copied from tests/test_views_mansueto.py: the Mansueto view of ``day``; ``validity=None`` applies the committed windows."""
    pids, route_of, stops = _routes_8_65_66()
    end = str((pd.Timestamp(day) + pd.Timedelta(days=1)).date())
    view, qa = views.run_level_from_mansueto_with_qa(pids, parquet_dir=FIXTURES, pattern_stops=stops, start=day, end=end, stop_validity=validity)
    return view, qa.assign(route=qa["pid"].map(route_of)), stops


@pytest.mark.skipif(not FIXTURE_2025_12_02.is_file(), reason="routes 8/65/66 fixture missing; see specs/mansueto-stop-validity.md")
def test_waits_fixture_2025_12_02():
    built, _, stops = _build(DAY, None)
    view, _ = views.one_source_per_day(built)
    h, qa = waits.headways(view, stops)
    _assert_headways_schema(h)

    # Pins: specs/wait-time-distribution.md Method 3; RETIRED_PID_FREE_FROM.
    arrivals = qa[qa["stage"] == waits.STAGE_ARRIVALS]
    per_route = arrivals.drop_duplicates("route").set_index("route")
    assert int(per_route["rows_in"].sum()) == 57_917 and len(view) == 57_917
    assert int(per_route["rows_out"].sum()) == 47_631
    rows_in_65, _, reasons_65 = _stage(qa, waits.STAGE_ARRIVALS, "65")
    assert reasons_65.get(waits.REASON_RUN_LIST_INCOMPLETE) == 9_650 == rows_in_65

    # Pins: specs/wait-time-distribution.md Method 3, last_stop_arrival.
    last_rank = stops.assign(pid=stops["pid"].astype(str)).groupby("pid")["stop_rank"].max()
    at_last = view["stop_sequence_index"].to_numpy() == view["pattern_id"].map(last_rank).to_numpy()
    cut = view["route"].map(cal.RETIRED_PID_FREE_FROM)
    not_cut = (cut.isna() | (view["service_date"] >= cut.fillna(""))).to_numpy()  # rows run_list_incomplete did not take
    expected = {"66": 399, "8": 237, "65": 0}
    for route, count in expected.items():
        counted = int((at_last & not_cut & (view["route"] == route).to_numpy()).sum())
        assert counted == count, route
        assert _stage(qa, waits.STAGE_ARRIVALS, route)[2].get(waits.REASON_LAST_STOP_ARRIVAL, 0) == count, route

    # Pins: specs/wait-time-distribution.md Method 4.
    stage = qa[qa["stage"] == waits.STAGE_HEADWAYS]
    totals = stage.drop_duplicates("route")
    assert int(totals["rows_in"].sum()) == 47_273
    assert int(totals["rows_out"].sum()) == 47_059 == len(h)
    breaks = stage[stage["reason"] == waits.REASON_SERVICE_BREAK].set_index("route")["count"]
    assert int(breaks.sum()) == 214 and int(breaks["8"]) == 206 and int(breaks["66"]) == 8
    assert (h["headway_s"] >= 0).all() and (h["headway_s"] <= waits.MAX_HEADWAY_S).all()

    # Pins: specs/wait-time-distribution.md Method 5.
    cells, hist, qa_cells = waits.wait_cells(h, start=DAY, end=DAY)
    _assert_cells_schema(cells, hist)
    totals = qa_cells.drop_duplicates("route")
    assert int(totals["rows_in"].sum()) == 47_059
    assert int(totals["rows_in"].sum() - totals["rows_out"].sum()) == 4
    no_time = qa_cells[qa_cells["reason"] == waits.REASON_NO_RIDER_TIME].set_index("route")["count"]
    assert int(no_time["66"]) == 2 and int(no_time["8"]) == 2 and int(no_time.sum()) == 4
    lo = pd.Timestamp(DAY, tz=TZ).tz_convert("UTC")
    hi = (pd.Timestamp(DAY, tz=TZ) + pd.Timedelta(days=1)).tz_convert("UTC")
    inside = (h["arrival_time"].clip(upper=hi) - h["prev_arrival_time"].clip(lower=lo)).dt.total_seconds().clip(lower=0)
    assert float(cells["rider_s"].sum()) == pytest.approx(float(inside.sum()), abs=0.5)

    # Pins: specs/wait-time-distribution.md Methods 5 to 7 on real rows.
    day_cells, _, _ = waits.wait_cells(h, start=DAY, end=DAY, hours=[(6, 20)])
    c = _cell(day_cells, 6, route="66", direction="Eastbound", stop_id="525", day_type="Tue")
    assert c["hour_to"] == 20 and c["n_days"] == 1 and c["n_headways"] == 139
    assert np.isnan(c["mean_wait_lo_s"]) and np.isnan(c["mean_wait_hi_s"])
    assert c["mean_wait_s"] == pytest.approx(295.4, abs=0.5) and c["even_wait_s"] == pytest.approx(182.3, abs=0.5)

    # Pins: Outputs, QA baseline case. Each stage: per route, reasons sum to rows_in - rows_out.
    _assert_additive(qa)
    _assert_additive(qa_cells)
    ours = pd.concat([qa, qa_cells], ignore_index=True)
    assert set(ours["stage"]) == {waits.STAGE_ARRIVALS, waits.STAGE_HEADWAYS, waits.STAGE_CELLS}
    ours = ours.rename(columns={"route": "key"}).assign(case=WAITS_CASE)
    ours["reason"] = ours["reason"].astype(object).where(ours["reason"].notna(), "")
    baseline_case = qa_baseline.fixture_qa(WAITS_CASE)
    assert qa_baseline.diff_qa(baseline_case, ours).empty
    assert len(baseline_case) == len(ours)
