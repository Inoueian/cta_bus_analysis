"""Acceptance tests for specs/wait-time-distribution.md: cta.waits.headways and cta.waits.wait_cells. Offline.

Hand-built defaults (the spec's "Hand-built defaults"; a case names only what differs): route ``8``, direction
``Northbound``, stop ``S1``, source ``mansueto``, pattern ``P1`` at ``stop_sequence_index`` 1, on Tuesday 2025-12-02,
``service_date`` the Chicago date of ``arrival_time``. Times are Chicago wall clock unless they end in ``Z``. The
pattern table holds ``P1`` (ranks 0 to 4 at ``S0`` to ``S4``) and its short turn ``P2`` (ranks 0 to 3).

The ``test_pool_*`` tests and ``test_wait_cell_sums`` are the acceptance tests of specs/pooled-wait-cells.md.
``test_day_types`` and ``test_wait_day_pools`` live in tests/test_calendar.py. The fixture test reads
tests/fixtures/mansueto_2025-12-02_routes8_65_66.parquet with tests/fixtures/getpatterns/.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from cta import bustracker, gtfs, mansueto, qa_baseline, views, waits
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


# --- specs/raw-ping-rebuild.md Methods 4 and 5 --------------------------------------------------------


RAW = "mansueto_raw"


def _dated(periods: dict) -> pd.DataFrame:
    """Dated stop table (``cta.gtfs.PATTERN_STOP_TABLE_COLUMNS``): ``{pid: [(valid_from, valid_to, n_stops), ...]}``."""
    rows = []
    for pid, spans in periods.items():
        for lo, hi, n in spans:
            rows += [{"route": "8", "pid": pid, "rtdir": "Northbound", "valid_from": lo, "valid_to": hi, "stpid": f"S{r}",
                      "stpnm": f"Stop {r}", "sha1": "x", "seq": r + 1, "stop_rank": r, "lat": 41.9, "lon": -87.6,
                      "pdist_ft": 1000.0 * r} for r in range(n)]
    t = pd.DataFrame(rows, columns=gtfs.PATTERN_STOP_TABLE_COLUMNS)
    for c in ("seq", "stop_rank"):
        t[c] = t[c].astype("int64")
    for c in t.columns:
        if t[c].dtype == object:
            t[c] = t[c].astype("str")
    return t


def test_headways_retired_pid_cut_by_source():
    # Pins: specs/raw-ping-rebuild.md Method 4. Catches: removing the cut for both.
    h, qa = _headways(_rows(["07:00", "07:10"], route="65", source=RAW))
    assert _stage(qa, waits.STAGE_ARRIVALS, "65") == (2, 2, {}) and len(h) == 1
    _assert_additive(qa)
    h, qa = _headways(_rows(["07:00", "07:10"], route="65", source="mansueto"))
    assert _stage(qa, waits.STAGE_ARRIVALS, "65") == (2, 0, {waits.REASON_RUN_LIST_INCOMPLETE: 2}) and len(h) == 0
    _assert_additive(qa)


def test_headways_dated_last_stop():
    dated = _dated({"P1": [("2025-11-01", "2025-11-22", 5), ("2025-11-23", "2025-12-31", 3)]})

    # Pins: specs/raw-ping-rebuild.md Method 5. Catches: one last stop per pid.
    h, qa = _headways(_rows(["07:00", "07:10"], day="2025-11-22", stop_id="S2", rank=2, source=RAW), dated_stops=dated)
    assert _stage(qa, waits.STAGE_ARRIVALS) == (2, 2, {}) and len(h) == 1
    h, qa = _headways(_rows(["07:00", "07:10"], day="2025-11-23", stop_id="S2", rank=2, source=RAW), dated_stops=dated)
    assert _stage(qa, waits.STAGE_ARRIVALS) == (2, 0, {waits.REASON_LAST_STOP_ARRIVAL: 2})
    _assert_additive(qa)

    # Pins: specs/raw-ping-rebuild.md Method 5. Catches: dating the parquets' ranks, which come from getpatterns.
    h, qa = _headways(_rows(["07:00", "07:10"], day="2025-11-23", stop_id="S2", rank=2, source="mansueto"), dated_stops=dated)
    assert _stage(qa, waits.STAGE_ARRIVALS) == (2, 2, {}) and len(h) == 1

    # Pins: specs/raw-ping-rebuild.md Method 5: only the rows left to pattern_stops need their pid there.
    only_dated = _dated({"P9": [("2025-11-01", "2025-12-31", 5)]})
    h, qa = _headways(_rows(["07:00", "07:10"], day="2025-11-22", pattern_id="P9", source=RAW), dated_stops=only_dated)
    assert _stage(qa, waits.STAGE_ARRIVALS) == (2, 2, {}) and len(h) == 1
    with pytest.raises(ValueError, match=r"P9.*2026-01-05"):
        _headways(_rows(["07:00", "07:10"], day="2026-01-05", pattern_id="P9", source=RAW), dated_stops=only_dated)
    with pytest.raises(ValueError):  # without dated_stops, P9 is unknown to pattern_stops
        _headways(_rows(["07:00", "07:10"], day="2025-11-22", pattern_id="P9", source=RAW))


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
    # specs/raw-ping-rebuild.md Method 8: the built view has one source, no longer the primary one in 2025
    view, _, stops = _build(DAY, None)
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


# =====================================================================================================
# specs/pooled-wait-cells.md: cell sums and waits.pool_cells
# =====================================================================================================

TUE, TUE2 = "2025-12-02", "2025-12-09"
WED, WED2 = "2025-12-03", "2025-12-10"
THU, MON, FRI = "2025-12-04", "2025-12-01", "2025-12-05"
TUE_WED = {"pool": "Tue-Wed", "members": ("Tue", "Wed")}
FIXTURE_2025_10_14 = FIXTURES / "mansueto_2025-10-14_routes8_65_66.parquet"
POOL_CASE = "waits_pool_routes8_65_66"  # cta.qa_baseline.FIXTURE_CASES
POOL_KEY = KEY + ["source", "hour_from", "hour_to"]
CELL_KEY_NAMES = KEY + ["source", "day_type", "hour_from", "hour_to"]


def _between(day: str, step_min: float, start: str = "07:00", end: str = "08:00", **kw) -> pd.DataFrame:
    times = pd.date_range(f"{day} {start}", f"{day} {end}", freq=pd.Timedelta(minutes=step_min))
    return _rows([t.strftime("%H:%M:%S") for t in times], day=day, **kw)


def _v1() -> pd.DataFrame:
    return _view(_between(TUE, 10, "06:00"), _between(WED, 10, "06:00"), _between(THU, 20, "06:00"))


def _v2() -> pd.DataFrame:
    return _view(
        _between(TUE, 10),
        _rows(["07:00", "07:30"], day=TUE2),
        _between(WED, 20),
        _between(WED2, 5, end="07:20"),
        _between(THU, 15),
    )


def _v3() -> pd.DataFrame:
    return _view(_between(TUE, 10), _rows(["07:00", "07:20", "07:40"], day=WED))


def _v4() -> pd.DataFrame:
    return _view(_rows(["07:00", "07:10", "07:20"], day=TUE), _rows(["07:40", "08:40"], day=WED))


def _v5() -> pd.DataFrame:
    return _view(_between(TUE, 0.5), _between(WED, 0.5))


def _v6() -> pd.DataFrame:
    return _view(
        _rows([f"{TUE} 07:00:00", f"{TUE} 07:10:00.600"], day=TUE),
        _rows([f"{WED} 07:49:59.400", f"{WED} 08:40:00"], day=WED),
    )


def _pool(view: pd.DataFrame, pool: str = "Tue-Thu", members=None, **kw):
    cells, hist, _ = _cells(view, **kw)
    return waits.pool_cells(cells, hist, pool, members=members)


def _whole(monkeypatch: pytest.MonkeyPatch, h: pd.DataFrame, members=("Tue", "Wed", "Thu"), **kw):
    """The note's reference (A): ``wait_cells`` with the pool's other members read as its first."""
    real = cal.day_type
    with monkeypatch.context() as m:
        m.setattr(cal, "day_type", lambda dates: real(dates).replace({d: members[0] for d in members[1:]}))
        cells, hist, _ = waits.wait_cells(h, **kw)
    return cells, hist


def _assert_pool_schema(cells: pd.DataFrame, hist: pd.DataFrame) -> None:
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
    assert cells.index.equals(cells.sort_values(POOL_KEY, kind="stable").index), "pool cells not sorted"
    assert hist.index.equals(hist.sort_values(POOL_KEY + ["bin_start_s"], kind="stable").index), "pool histogram not sorted"
    if len(cells):
        by_cell = hist.groupby(POOL_KEY, sort=True)
        assert len(by_cell) == len(cells)
        assert np.allclose(by_cell["share"].sum().to_numpy(), 1.0, rtol=0, atol=1e-9)
        # bins run from 0 to the last one with a positive share
        for _, part in by_cell:
            assert part["bin_start_s"].tolist() == list(range(0, waits.WAIT_BIN_S * len(part), waits.WAIT_BIN_S))
            assert part["share"].iloc[-1] > 0


def _quantile_values(cell: pd.Series) -> tuple:
    return tuple(cell[c] for c in waits.QUANTILE_COLUMNS)


# --- test_wait_cell_sums -----------------------------------------------------------------------------


def test_wait_cell_sums():
    cells, hist, _ = _cells(_v2())
    by_day = {d: _cell(cells, 7, day_type=d) for d in ("Tue", "Wed", "Thu")}

    # Pins: specs/pooled-wait-cells.md Method 1.
    # Catches: raw sums (Tue sum of M_d^2 = 3.7908e12), (sum x_d)^2 for the sum of x_d^2 (2.916e7), or headways in place of dates as the unit.
    expected = {"Tue": (2, 1.0368e12, 1.62e7, -1.296e9), "Wed": (2, 3.2805e11, 1.44e7, 9.72e8), "Thu": (1, 0.0, 1.296e7, 0.0)}
    for day, (n_days, resid_sq, rider_sq, rider_resid) in expected.items():
        c = by_day[day]
        assert c["n_days"] == n_days, day
        assert c["sum_resid_sq"] == pytest.approx(resid_sq, rel=1e-9, abs=1e-6), day
        assert c["sum_rider_sq"] == pytest.approx(rider_sq, rel=1e-9), day
        assert c["sum_rider_resid"] == pytest.approx(rider_resid, rel=1e-9, abs=1e-6), day

    # Pins: specs/pooled-wait-cells.md Method 1, nothing else moves.
    other = {"Tue": (500, 0, 3888.32, 385.71), "Wed": (487.5, 0, 2631.67, 342.86), "Thu": (450, np.nan, np.nan, 450)}
    for day, values in other.items():
        got = [by_day[day][c] for c in ("mean_wait_s", "mean_wait_lo_s", "mean_wait_hi_s", "even_wait_s")]
        assert got == pytest.approx(values, abs=0.01, nan_ok=True), day

    # Pins: specs/pooled-wait-cells.md Method 1.
    one_day, _, _ = _cells(_v1())
    assert len(one_day) == 6 and (one_day["n_days"] == 1).all()
    assert np.allclose(one_day["sum_resid_sq"], 0, rtol=0, atol=1e-6)
    assert np.allclose(one_day["sum_rider_resid"], 0, rtol=0, atol=1e-6)
    assert np.allclose(one_day["sum_rider_sq"], 1.296e7, rtol=1e-9)
    assert np.allclose(one_day["sum_rider_sq"], one_day["rider_s"] ** 2, rtol=1e-9)

    # Pins: specs/pooled-wait-cells.md Outputs.
    assert waits.POOL_SUM_COLUMNS == ["sum_resid_sq", "sum_rider_sq", "sum_rider_resid"]
    assert waits.WAIT_CELL_COLUMNS[-3:] == waits.POOL_SUM_COLUMNS
    _assert_cells_schema(cells, hist)


# --- test_pool_inputs --------------------------------------------------------------------------------


def _assert_frames_equal(got, want) -> None:
    for g, w in zip(got, want):
        pd.testing.assert_frame_equal(g, w)


def test_pool_inputs():
    cells, hist, _ = _cells(_v1())

    # Pins: specs/pooled-wait-cells.md Method 2.
    # Catches: NaN intervals from a cells.parquet written before this spec.
    with pytest.raises(ValueError) as err:
        waits.pool_cells(cells.drop(columns=waits.POOL_SUM_COLUMNS), hist, "Tue-Thu")
    assert "sum_resid_sq" in str(err.value) and "scripts/route_waits.py" in str(err.value)

    # Pins: specs/pooled-wait-cells.md Method 2, a repeated key.
    # Catches: n_days 6 and an interval narrowed by counting each date twice.
    with pytest.raises(ValueError):
        waits.pool_cells(pd.concat([cells, cells], ignore_index=True), hist, "Tue-Thu")

    # Pins: specs/pooled-wait-cells.md Method 2, two windows (Open question 2).
    h, _ = waits.headways(_view(_between(TUE, 10), _between(TUE2, 10)), PS)
    windows = [waits.wait_cells(h, start=d, end=d)[:2] for d in (TUE, TUE2)]
    for c, g in windows:
        pooled, _, _ = waits.pool_cells(c, g, "Tue-Thu")
        assert len(pooled) == 1 and pooled["n_days"].iloc[0] == 1
    both = [pd.concat([w[i] for w in windows], ignore_index=True) for i in (0, 1)]
    with pytest.raises(ValueError):
        waits.pool_cells(both[0], both[1], "Tue-Thu")

    # Pins: specs/pooled-wait-cells.md Method 2.
    # Catches: a pool named like a day type, or a published pool name on other days.
    for pool, members in (
        ("Mon-Fri", None),
        ("Tue", ("Tue", "Wed")),
        ("Report", ("Tue",)),
        ("Report", ("Tue", "Tue")),
        ("Report", ("Tue", "Weds")),
        ("Tue-Thu", ("Mon", "Tue")),
    ):
        _raises_value_error(lambda: waits.pool_cells(cells, hist, pool, members=members), f"{pool} {members}")
    _assert_frames_equal(
        waits.pool_cells(cells, hist, "Tue-Thu", members=("Thu", "Wed", "Tue")), waits.pool_cells(cells, hist, "Tue-Thu")
    )

    # Pins: specs/pooled-wait-cells.md Method 2. Catches: quantiles read from a partial or doubled histogram.
    tue = hist.index[hist["day_type"] == "Tue"]
    stray = hist.loc[[tue[0]]].assign(hour_from=9, hour_to=10)
    for label, bad in (
        ("no Wed rows", hist[hist["day_type"] != "Wed"]),
        ("a Tue bin missing", hist.drop(tue[0])),
        ("Tue rows twice", pd.concat([hist, hist.loc[tue]], ignore_index=True)),
        ("a row without a cell", pd.concat([hist, stray], ignore_index=True)),
    ):
        _raises_value_error(lambda: waits.pool_cells(cells, bad, "Tue-Thu"), label)

    # Pins: specs/pooled-wait-cells.md Method 2.
    # Catches: a check that leaves out one column (even_wait_s, a share, sum_resid_sq), whose NaN then spreads into the pool.
    cell_columns = CELL_KEY_NAMES + ["n_days", "n_headways", "rider_s", "mean_wait_s", "even_wait_s"] + waits.SHARE_COLUMNS + waits.POOL_SUM_COLUMNS
    for frame, columns in ((cells, cell_columns), (hist, CELL_KEY_NAMES + ["bin_start_s", "share"])):
        row = frame.index[frame["day_type"] == "Tue"][0]
        for column in columns:
            bad = frame.copy()
            bad[column] = bad[column].astype(object)
            bad.loc[row, column] = None
            args = (bad, hist) if frame is cells else (cells, bad)
            _raises_value_error(lambda: waits.pool_cells(*args, "Tue-Thu"), f"null {column}")

    # Pins: specs/pooled-wait-cells.md Method 2.
    cast_cells, cast_hist = cells.copy(), hist.copy()
    for frame in (cast_cells, cast_hist):
        for c in KEY + ["source", "day_type"]:
            frame[c] = frame[c].astype(object)
    from_object = waits.pool_cells(cast_cells, cast_hist, "Tue-Thu")
    _assert_frames_equal(from_object, waits.pool_cells(cells, hist, "Tue-Thu"))
    _assert_pool_schema(*from_object[:2])

    # Pins: specs/pooled-wait-cells.md Method 2. Catches: a crash on a route with no member.
    h0, _ = waits.headways(views._empty_run_level()[waits.WAIT_INPUT_COLUMNS], PS)
    c0, g0, _ = waits.wait_cells(h0)
    pooled, ph, qa = waits.pool_cells(c0, g0, "Tue-Thu")
    assert len(pooled) == len(ph) == len(qa) == 0
    _assert_pool_schema(pooled, ph)
    _assert_additive(qa)

    pooled, ph, qa = _pool(_between(MON, 10))
    assert len(pooled) == len(ph) == 0
    _assert_pool_schema(pooled, ph)
    _assert_additive(qa)
    assert qa[["stage", "route", "rows_in", "rows_out", "count"]].values.tolist() == [
        [waits.STAGE_POOL, "8", 0, 0, 0],
        [waits.STAGE_POOL_MEMBERS, "8", 0, 0, 0],
    ]


# --- test_pool_grouping ------------------------------------------------------------------------------


def test_pool_grouping():
    # Pins: specs/pooled-wait-cells.md Method 3; Outputs.
    v1 = _pool(_v1())
    cells, hist, _ = v1
    assert list(zip(cells["hour_from"], cells["hour_to"])) == [(6, 7), (7, 8)]
    assert (cells["day_type"] == "Tue-Thu").all() and (hist["day_type"] == "Tue-Thu").all()
    assert cells["n_days"].tolist() == [3, 3]
    _assert_pool_schema(cells, hist)

    two_days = lambda **kw: _view(_between(TUE, 10), _between(WED, 10, **kw))
    for label, view in (
        # Pins: specs/pooled-wait-cells.md Method 3. Catches: grouping by route and direction without the stop.
        ("stops", two_days(stop_id="S2")),
        # Pins: specs/pooled-wait-cells.md Method 3. Catches: grouping by stop id alone.
        ("directions", two_days(direction="Southbound")),
        # Pins: specs/pooled-wait-cells.md Method 3. Catches: pooling sources (ADR-017).
        ("sources", two_days(source="mansueto_raw")),
    ):
        cells, hist, _ = _pool(view)
        assert len(cells) == 2 and cells["n_days"].tolist() == [1, 1], label
        _assert_pool_schema(cells, hist)

    # Pins: specs/pooled-wait-cells.md Method 3, exact hour ranges; Outputs, the sort.
    # Catches: matching on hour_from alone, which pools (6, 7) with (6, 20).
    one = _cells(_v1())
    day = _cells(_v1(), hours=[(6, 20)])
    cells, hist, _ = waits.pool_cells(
        pd.concat([one[0], day[0]], ignore_index=True), pd.concat([one[1], day[1]], ignore_index=True), "Tue-Thu"
    )
    assert list(zip(cells["hour_from"], cells["hour_to"])) == [(6, 7), (6, 20), (7, 8)]
    wide = _cell(cells, 6, hour_to=20)
    assert wide["n_days"] == 3 and wide["rider_s"] == pytest.approx(21600, abs=0.01)
    _assert_pool_schema(cells, hist)

    # Pins: specs/pooled-wait-cells.md Method 3, non-members ignored.
    more = _view(_v1(), _between(MON, 10, "06:00"), _between(FRI, 10, "06:00"))
    _assert_frames_equal(_pool(more)[:2], v1[:2])


# --- test_pool_cell_stats ----------------------------------------------------------------------------


def test_pool_cell_stats(monkeypatch: pytest.MonkeyPatch):
    # Pins: specs/pooled-wait-cells.md Method 4.
    # Catches: leaving out the (R_i - R')^2 Q_i term, which gives a zero-width interval from members of one day each.
    c = _cell(_pool(_v1())[0], 7)
    assert (c["n_days"], c["n_headways"]) == (3, 15)
    assert [c[x] for x in ("rider_s", "mean_wait_s", "even_wait_s", "mean_wait_lo_s")] == pytest.approx((10800, 400, 360, 0), abs=0.01)
    assert c["mean_wait_hi_s"] == pytest.approx(830.3, abs=0.1)
    assert c["sum_resid_sq"] == pytest.approx(7.776e11, rel=1e-9)
    assert c["sum_rider_sq"] == pytest.approx(3.888e7, rel=1e-9)
    assert c["sum_rider_resid"] == pytest.approx(0, abs=1e-3)

    # Pins: specs/pooled-wait-cells.md Method 4.
    # Catches: leaving out the D term (hi 747.22) or the Q term (741.95), t on the 3 members instead of the 5 days,
    # or an unweighted mean of member means (479.17).
    pooled = _pool(_v2())[0]
    c = _cell(pooled, 7)
    assert (c["n_days"], c["n_headways"]) == (5, 18)
    got = [c[x] for x in ("rider_s", "mean_wait_s", "even_wait_s", "mean_wait_lo_s", "mean_wait_hi_s")]
    assert got == pytest.approx((13800, 482.61, 383.33, 221.42, 743.80), abs=0.01)
    assert c["share_over_10_min"] == pytest.approx(7 / 23, abs=1e-6)
    assert c["share_over_15_min"] == pytest.approx(3 / 23, abs=1e-6)
    got = [c[x] for x in waits.POOL_SUM_COLUMNS]
    assert got == pytest.approx((1.348305e12, 4.356e7, -3.944348e8), rel=1e-6)

    # Pins: specs/pooled-wait-cells.md Method 4; the TODO item's acceptance.
    h, _ = waits.headways(_v2(), PS)
    whole, _ = _whole(monkeypatch, h)
    skip = ["day_type"] + waits.QUANTILE_COLUMNS
    pd.testing.assert_frame_equal(pooled.drop(columns=skip), whole.drop(columns=skip), check_exact=False, rtol=1e-9, atol=0)

    # Pins: specs/pooled-wait-cells.md Method 4, two alike days. Catches: raw sums stored in place of centered ones.
    c = _cell(_pool(_view(_between(TUE, 10), _between(WED, 10)), **TUE_WED)[0], 7)
    assert c["n_days"] == 2
    assert (c["mean_wait_lo_s"], c["mean_wait_hi_s"]) == pytest.approx((300, 300), abs=0.01)

    # Pins: specs/pooled-wait-cells.md Method 4, n_headways summed, the one column that differs from the whole cell.
    view = _view(_rows(["22:00", "22:20", "23:50"], day=TUE), _rows(["00:10", "00:30"], day=WED))
    c = _cell(_pool(view, hours=[(0, 24)], **TUE_WED)[0], 0)
    h, _ = waits.headways(view, PS)
    w = _cell(_whole(monkeypatch, h, ("Tue", "Wed"), hours=[(0, 24)])[0], 0)
    assert (c["n_headways"], w["n_headways"]) == (5, 4)
    assert c["n_days"] == 2 == w["n_days"]
    assert (c["rider_s"], c["mean_wait_s"]) == pytest.approx((9000, 1860), abs=0.01)
    assert (w["rider_s"], w["mean_wait_s"]) == pytest.approx((9000, 1860), abs=0.01)

    # Pins: specs/pooled-wait-cells.md Method 4. Catches: a t quantile on 0 degrees of freedom.
    c = _cell(_pool(_rows(["07:00", "07:10"]))[0], 7)
    assert c["n_days"] == 1 and np.isnan(c["mean_wait_lo_s"]) and np.isnan(c["mean_wait_hi_s"])


# --- test_pool_quantiles -----------------------------------------------------------------------------


def test_pool_quantiles(monkeypatch: pytest.MonkeyPatch):
    checked = []

    def one(view, **kw):
        cells, hist, _ = _pool(view, **kw)
        checked.append((cells, hist))
        return _cell(cells, 7), _hist(hist, 7)

    # Pins: specs/pooled-wait-cells.md Method 5.
    # Catches: shares averaged without rider-time weights (p50 400), or member quantiles averaged by rider time (p50 420).
    c, hh = one(_v3(), **TUE_WED)
    assert np.allclose(hh["share"], [0.08] * 10 + [0.02] * 10, rtol=0, atol=1e-9)
    assert _quantile_values(c) == pytest.approx((375, 562.5, 900, 1050), abs=0.01)

    # Pins: specs/pooled-wait-cells.md Method 5, the flat stretch and _CDF_TOLERANCE.
    # Catches: interpolating across the flat stretch (1500), taking its upper end (2400), or a float sum of ten
    # 0.05 shares falling short of 0.5 (2400).
    c, hh = one(_v4(), **TUE_WED)
    assert np.allclose(hh["share"], [0.05] * 10 + [0.0] * 30 + [0.025] * 20, rtol=0, atol=1e-9)
    assert _quantile_values(c) == pytest.approx((600, 3000, 3360, 3480), abs=0.01)

    # Pins: specs/pooled-wait-cells.md Method 5, quantiles from the pooled histogram.
    # Catches: copying or averaging the members' exact quantiles (15, 22.5, 27, 28.5).
    c, hh = one(_v5(), **TUE_WED)
    assert hh["bin_start_s"].tolist() == [0] and hh["share"].tolist() == pytest.approx([1.0])
    assert _quantile_values(c) == pytest.approx((30, 45, 54, 57), abs=0.01)

    # Pins: specs/pooled-wait-cells.md Method 5, one rule for every pool cell (Open question 3).
    # Catches: copying a one-member pool cell's quantiles from its member.
    tuesday = _between(TUE, 0.5)
    member = _cell(_cells(tuesday)[0], 7)
    assert _quantile_values(member) == pytest.approx((15, 22.5, 27, 28.5), abs=0.01)
    c, hh = one(tuesday)
    assert c["n_days"] == 1
    assert hh["bin_start_s"].tolist() == [0] and hh["share"].tolist() == pytest.approx([1.0])
    assert _quantile_values(c) == pytest.approx((30, 45, 54, 57), abs=0.01)

    # Pins: specs/pooled-wait-cells.md Method 5, _CDF_TOLERANCE on rider seconds.
    # Catches: leaving it out: half the rider time falls short of the target in float, and p50 jumps to 2400.
    c, hh = one(_v6(), **TUE_WED)
    assert len(hh) == 51
    assert c["p50_wait_s"] == pytest.approx(660, abs=0.01)
    h, _ = waits.headways(_v6(), PS)
    assert _cell(_whole(monkeypatch, h, ("Tue", "Wed"))[0], 7)["p50_wait_s"] == pytest.approx(600.6, abs=0.01)

    # Pins: specs/pooled-wait-cells.md Method 5. Catches: dropping the bins a shorter member lacks.
    c, hh = one(_v2())
    h, _ = waits.headways(_v2(), PS)
    whole, whole_hist = _whole(monkeypatch, h)
    wh = _hist(whole_hist, 7)
    assert hh["bin_start_s"].tolist() == wh["bin_start_s"].tolist()
    assert np.allclose(hh["share"], wh["share"], rtol=0, atol=1e-9)
    assert _quantile_values(c) == pytest.approx((407.14, 693.75, 1005, 1177.5), abs=0.01)
    assert _quantile_values(_cell(whole, 7)) == pytest.approx((407.14, 693.75, 1005, 1177.5), abs=0.01)

    # Pins: specs/pooled-wait-cells.md Method 5; Outputs.
    for cells, hist in checked:
        _assert_pool_schema(cells, hist)


# --- test_pool_qa ------------------------------------------------------------------------------------


def _qa_tuples(qa: pd.DataFrame) -> list[tuple]:
    return [
        (r.stage, r.route, r.rows_in, r.rows_out, None if pd.isna(r.reason) else r.reason, r.count) for r in qa.itertuples()
    ]


def test_pool_qa():
    pool, mem = waits.STAGE_POOL, waits.STAGE_POOL_MEMBERS
    assert (pool, mem) == ("wait_pool", "wait_pool_members")
    merged, missing = waits.REASON_MERGED_INTO_POOL, waits.REASON_MISSING_MEMBER
    assert (merged, missing) == ("merged_into_pool", "missing_member_day_type")

    # Pins: specs/pooled-wait-cells.md Method 6; Outputs, the QA grain and order.
    # Catches: dropping incomplete pool cells, counting the Monday cells in rows in, leaving out a route with no
    # member, or ordering by route before stage.
    view = _view(
        _between(TUE, 10),
        _between(WED, 10),
        _between(MON, 10),
        _between(TUE, 10, stop_id="S2"),
        _between(MON, 10, route="66"),
    )
    cells, _, qa = _pool(view)
    assert _qa_tuples(qa) == [
        (pool, "66", 0, 0, None, 0),
        (pool, "8", 3, 2, merged, 1),
        (mem, "66", 0, 0, None, 0),
        (mem, "8", 2, 0, missing, 2),
    ]
    assert len(cells) == 2
    _assert_additive(qa)

    # Pins: specs/pooled-wait-cells.md Method 6.
    _, _, qa = _pool(_v2())
    assert _qa_tuples(qa) == [(pool, "8", 3, 1, merged, 2), (mem, "8", 1, 1, None, 0)]
    _assert_additive(qa)


# --- test_pool_fixture_2025 --------------------------------------------------------------------------


@pytest.mark.skipif(
    not (FIXTURE_2025_10_14.is_file() and FIXTURE_2025_12_02.is_file()),
    reason="routes 8/65/66 fixtures missing; see specs/mansueto-stop-validity.md",
)
def test_pool_fixture_2025():
    days = ("2025-10-14", "2025-12-02")
    built = {}
    for day in days:
        h, _ = qa_baseline.waits_headways(day)
        cells, hist, _ = waits.wait_cells(h, start=day, end=day)
        built[day] = (h, cells, hist)

    # Pins: specs/pooled-wait-cells.md Method 1 on real rows.
    for day, total, per_route in (("2025-10-14", 7_370, {"66": 3_195, "8": 4_175}), ("2025-12-02", 7_725, {"66": 3_315, "8": 4_410})):
        _, cells, _ = built[day]
        assert len(cells) == total and cells["route"].value_counts().to_dict() == per_route, day
        assert (cells["day_type"] == "Tue").all() and (cells["n_days"] == 1).all()
        assert np.allclose(cells["sum_rider_sq"], cells["rider_s"] ** 2, rtol=1e-12, atol=0)
        assert cells["sum_resid_sq"].abs().max() <= 1e-6
        assert cells["sum_rider_resid"].abs().max() <= 1e-3

    _, c10, g10 = built["2025-10-14"]
    _, c12, g12 = built["2025-12-02"]

    # Pins: specs/pooled-wait-cells.md Method 2, a repeated key.
    with pytest.raises(ValueError):
        waits.pool_cells(pd.concat([c10, c12], ignore_index=True), pd.concat([g10, g12], ignore_index=True), "Tue-Thu")

    # Pins: specs/pooled-wait-cells.md Methods 3 and 6. 2025-10-14 stands in as a Wednesday.
    cells = pd.concat([c12, c10.assign(day_type="Wed")], ignore_index=True)
    hist = pd.concat([g12, g10.assign(day_type="Wed")], ignore_index=True)
    pooled, pooled_hist, qa = waits.pool_cells(cells, hist, **TUE_WED)
    assert len(pooled) == 7_769 and pooled["route"].value_counts().to_dict() == {"66": 3_315, "8": 4_454}
    assert pooled.loc[pooled["n_days"] == 1, "route"].value_counts().to_dict() == {"66": 120, "8": 323}
    _assert_pool_schema(pooled, pooled_hist)

    # Pins: specs/pooled-wait-cells.md Methods 4 and 5 on real rows, against the whole cells.
    both = pd.concat([built[d][0] for d in days], ignore_index=True)
    whole, whole_hist, _ = waits.wait_cells(both, start=days[0], end=days[1])
    assert (whole["day_type"] == "Tue").all()
    pd.testing.assert_frame_equal(pooled[POOL_KEY], whole[POOL_KEY])
    assert pooled["n_days"].tolist() == whole["n_days"].tolist()
    assert pooled["n_days"].value_counts().to_dict() == {2: 7_326, 1: 443}
    assert pooled["n_headways"].tolist() == whole["n_headways"].tolist()
    for c in ("rider_s", "mean_wait_s", "even_wait_s"):
        assert np.allclose(pooled[c], whole[c], rtol=1e-12, atol=0), c
    for c in waits.SHARE_COLUMNS:
        assert np.allclose(pooled[c], whole[c], rtol=0, atol=1e-10), c
    for c in ("mean_wait_lo_s", "mean_wait_hi_s"):
        assert pooled[c].isna().tolist() == whole[c].isna().tolist() and int(pooled[c].isna().sum()) == 443, c
        assert np.allclose(pooled[c], whole[c], rtol=0, atol=1e-9, equal_nan=True), c
    for c in waits.POOL_SUM_COLUMNS:
        diff = (pooled[c] - whole[c]).abs()
        assert ((diff <= 1e-9 * whole[c].abs()) | (diff <= 1e-3)).all(), c
    assert len(pooled_hist) == len(whole_hist) == 217_981
    columns = POOL_KEY + ["bin_start_s"]
    pd.testing.assert_frame_equal(pooled_hist[columns], whole_hist[columns])
    assert np.allclose(pooled_hist["share"], whole_hist["share"], rtol=0, atol=1e-9)
    for c in waits.QUANTILE_COLUMNS:
        assert (pooled[c] - whole[c]).abs().max() <= waits.WAIT_BIN_S, c

    # Pins: specs/pooled-wait-cells.md Method 4 on real rows.
    c = _cell(pooled, 8, route="66", direction="Eastbound", stop_id="525")
    assert (c["n_days"], c["n_headways"]) == (2, 25)
    got = [c[x] for x in ("rider_s", "mean_wait_s", "mean_wait_lo_s", "mean_wait_hi_s", "even_wait_s")]
    assert got == pytest.approx((7200, 249.74, 211.64, 287.84, 158.06), abs=0.01)

    # Pins: specs/pooled-wait-cells.md Methods 6 and 8.
    assert _stage(qa, waits.STAGE_POOL, "66") == (6_510, 3_315, {waits.REASON_MERGED_INTO_POOL: 3_195})
    assert _stage(qa, waits.STAGE_POOL, "8") == (8_585, 4_454, {waits.REASON_MERGED_INTO_POOL: 4_131})
    assert _stage(qa, waits.STAGE_POOL_MEMBERS, "66") == (3_315, 3_195, {waits.REASON_MISSING_MEMBER: 120})
    assert _stage(qa, waits.STAGE_POOL_MEMBERS, "8") == (4_454, 4_131, {waits.REASON_MISSING_MEMBER: 323})
    _assert_additive(qa)
    ours = qa.rename(columns={"route": "key"}).assign(case=POOL_CASE)
    ours["reason"] = ours["reason"].astype(object).where(ours["reason"].notna(), "")
    baseline_case = qa_baseline.fixture_qa(POOL_CASE)
    assert qa_baseline.diff_qa(baseline_case, ours).empty
    assert len(baseline_case) == len(ours)
