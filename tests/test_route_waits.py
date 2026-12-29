"""Acceptance tests for specs/wait-time-real-data.md Methods 1 to 5 and specs/raw-ping-rebuild.md Methods 6 and 7:
scripts/route_waits.py.

Hand-built roots under ``tmp_path`` in the layout of ``tests/test_run_level_reader.py::_write_layout`` and the committed
``tests/fixtures/getpatterns/`` as the pattern cache. No network, nothing under ``data/``.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import route_waits  # noqa: E402

from cta import bustracker, views, waits  # noqa: E402

CACHE = REPO_ROOT / "tests" / "fixtures" / "getpatterns"
QA_DTYPES = {"route": "str", "stage": "str", "rows_in": "int64", "rows_out": "int64", "reason": "str", "count": "int64"}
SPEC = {"r1": ("6656", "Eastbound", "15334"), "r2": ("6657", "Westbound", "769")}  # pid, direction, stop id at rank 10


def _rows(route: str, times: list[str], day: str, *, source: str = "mansueto_raw", pid: str | None = None,
          stop_id: str | None = None, service_date: str | None = None) -> pd.DataFrame:
    """One row per Chicago wall-clock ``time`` on ``day``, at stop_sequence_index 10 of the route's pattern."""
    p, direction, stop = SPEC[route]
    stamps = pd.to_datetime([f"{day} {t}" for t in times]).tz_localize("America/Chicago").tz_convert("UTC").as_unit("us")
    n = len(times)
    local = [s.tz_convert("America/Chicago").strftime("%Y-%m-%d") for s in stamps]
    return pd.DataFrame({
        "run_id": [f"{route}-{source}-{t}-{i}" for i, t in enumerate(stamps.strftime("%Y%m%d%H%M"))],
        "route": route, "direction": direction, "pattern_id": pid or p, "stop_id": stop_id or stop,
        "stop_sequence_index": np.full(n, 10, dtype="int64"), "arrival_time": stamps,
        "bracket_gap_s": np.full(n, 300.0 if source == "mansueto_raw" else 60.0), "vehicle_id": "v1",
        "service_date": service_date if service_date is not None else local, "calendar_flag": "", "source": source,
    })[views.RUN_LEVEL_COLUMNS]


def _grid() -> list[str]:
    return [f"{6 + m // 60:02d}:{m % 60:02d}" for m in range(0, 121, 10)]  # 06:00 to 08:00, 13 arrivals


def _write(root: Path, rel: str, *frames: pd.DataFrame) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.concat(frames, ignore_index=True).to_parquet(path, index=False)
    return path


def _default_root(root: Path, extra: dict[str, list[pd.DataFrame]] | None = None) -> Path:
    for day in ("2026-09-20", "2026-09-21", "2026-09-22"):
        _write(root, f"source=mansueto_raw/{day}.parquet", *[_rows(r, _grid(), day) for r in SPEC],
               *(extra or {}).get(day, []))
    return root


def _archive(root: Path) -> None:
    _write(root, "source=archive/2026-10-29.parquet",
           _rows("r1", ["07:00", "07:10", "07:20", "07:30", "07:40"], "2026-10-29", source="archive"))


def _run(root: Path, out: Path, *extra: str, start: str = "2026-09-21", end: str = "2026-09-21") -> None:
    route_waits.main(["--root", str(root), "--routes", "r1", "r2", "--start", start, "--end", end,
                      "--pattern-cache", str(CACHE), "--out", str(out), *extra])


def _qa(out: Path) -> pd.DataFrame:
    return pd.read_csv(out / "qa.csv", dtype=QA_DTYPES)


def _sha(root: Path) -> dict[Path, str]:
    return {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.rglob("*")) if p.is_file()}


def test_route_waits_window(tmp_path):
    root = _default_root(tmp_path / "root")

    # Pins: specs/wait-time-real-data.md Method 1, MAX_WINDOW_DAYS, Outputs (no row, no QA row; empty-file schema).
    # Catches: counting end - start (129) as the days, or writing an empty frame with no columns.
    out = tmp_path / "out130"
    _run(root, out, start="2026-03-01", end="2026-07-08")
    cells, hist = pd.read_parquet(out / "cells.parquet"), pd.read_parquet(out / "histogram.parquet")
    assert len(cells) == 0 and list(cells.columns) == waits.WAIT_CELL_COLUMNS
    assert len(hist) == 0 and list(hist.columns) == waits.WAIT_HISTOGRAM_COLUMNS
    want_c, want_h, _ = waits.wait_cells(pd.DataFrame(columns=waits.HEADWAY_COLUMNS))
    pd.testing.assert_series_equal(cells.dtypes, want_c.dtypes)
    pd.testing.assert_series_equal(hist.dtypes, want_h.dtypes)
    qa = _qa(out)
    assert len(qa) == 0 and list(qa.columns) == waits.WAIT_QA_COLUMNS
    assert {c: str(qa[c].dtype) for c in qa.columns} == {"route": "str", "stage": "str", "rows_in": "int64",
                                                         "rows_out": "int64", "reason": "str", "count": "int64"}

    # Pins: Method 1. Catches: >= for >, or checking after reading or creating the folder.
    out = tmp_path / "out131"
    with pytest.raises(ValueError):
        _run(root, out, start="2026-03-01", end="2026-07-09")
    assert not out.exists()

    # Pins: Method 1. Catches: a negative span passing the length check and writing empty files.
    out = tmp_path / "outneg"
    with pytest.raises(ValueError):
        _run(root, out, start="2026-09-22", end="2026-09-21")
    assert not out.exists()


def _cell(out: Path, route: str, day_type: str, hour: int) -> pd.Series:
    cells = pd.read_parquet(out / "cells.parquet")
    hit = cells[(cells["route"] == route) & (cells["day_type"] == day_type) & (cells["hour_from"] == hour)]
    assert len(hit) == 1, hit
    return hit.iloc[0]


def test_route_waits_read(tmp_path):
    # Pins: Method 2, end + 1. Catches: reading only --start to --end, which loses the 00:05 arrival and the cell.
    root = _default_root(tmp_path / "a", {
        "2026-09-21": [_rows("r1", ["23:55"], "2026-09-21")],
        "2026-09-22": [_rows("r1", ["00:05"], "2026-09-22")],
    })
    _run(root, tmp_path / "oa")
    cell = _cell(tmp_path / "oa", "r1", "Mon", 23)
    assert cell["rider_s"] == pytest.approx(300, abs=0.01) and cell["mean_wait_s"] == pytest.approx(450, abs=0.01)

    # Pins: Method 2, start - 1. Catches: not reading the day before --start.
    root = _default_root(tmp_path / "b", {
        "2026-09-20": [_rows("r1", ["23:55"], "2026-09-20"), _rows("r1", ["00:05"], "2026-09-21", service_date="2026-09-20")],
    })
    _run(root, tmp_path / "ob")
    cell = _cell(tmp_path / "ob", "r1", "Mon", 0)
    assert cell["rider_s"] == pytest.approx(300, abs=0.01) and cell["mean_wait_s"] == pytest.approx(150, abs=0.01)

    # Pins: Method 2, --index. Catches: not passing the index to the reader (the archive is then open-ended and the rows
    # reach wait_arrivals as archive_held_back).
    root = _default_root(tmp_path / "c")
    _archive(root)
    index = tmp_path / "index.json"
    index.write_text(json.dumps({"days": [{"date": "2026-10-28", "files": {"bus": "x"}}]}))
    _run(root, tmp_path / "oc", "--index", str(index), start="2026-10-29", end="2026-10-29")
    qa = _qa(tmp_path / "oc")
    assert len(qa) == 1
    row = qa.iloc[0]
    assert (row["route"], row["stage"], row["rows_in"], row["rows_out"], row["reason"], row["count"]) == (
        "r1", "primary_source", 5, 0, "no_declared_source", 5)


def test_route_waits_pattern_cache(tmp_path, monkeypatch):
    # Pins: Method 3. Catches: falling back to the API for a pid the cache lacks.
    def boom(*a, **k):
        raise AssertionError("API called")

    monkeypatch.setattr(bustracker, "cta_api_get", boom)
    root = _default_root(tmp_path / "root", {
        "2026-09-21": [_rows("r1", ["07:05"], "2026-09-21", pid="99999", stop_id="s99")],
    })
    with pytest.raises(FileNotFoundError, match="99999"):
        _run(root, tmp_path / "out")


def test_route_waits_calls(tmp_path):
    # Pins: Method 4, default hold_archive; Outputs (stages a route gets). Catches: a CLI switch, hold_archive=False, or a
    # 0-in, 0-out row for a function that was given no row.
    root = tmp_path / "arch"
    _archive(root)
    _run(root, tmp_path / "o1", start="2026-10-29", end="2026-10-29")
    assert len(pd.read_parquet(tmp_path / "o1" / "cells.parquet")) == 0
    qa = _qa(tmp_path / "o1")
    got = [(r.route, r.stage, r.rows_in, r.rows_out, None if pd.isna(r.reason) else r.reason, r.count)
           for r in qa.itertuples()]
    assert got == [("r1", "primary_source", 5, 5, None, 0), ("r1", "wait_arrivals", 5, 0, "archive_held_back", 5),
                   ("r1", "headways", 0, 0, None, 0)]

    root = _default_root(tmp_path / "root")
    # Pins: Method 4, --hours. Catches: parsing 6-20 as hours 6 to 20 inclusive.
    _run(root, tmp_path / "o2", "--hours", "6-20")
    cells = pd.read_parquet(tmp_path / "o2" / "cells.parquet")
    assert cells["route"].tolist() == ["r1", "r2"]
    assert set(cells["day_type"]) == {"Mon"} and set(cells["hour_from"]) == {6} and set(cells["hour_to"]) == {20}
    assert cells["rider_s"].tolist() == pytest.approx([7200, 7200], abs=0.01)
    assert cells["mean_wait_s"].tolist() == pytest.approx([300, 300], abs=0.01)

    # Pins: Method 4, start and end passed to wait_cells. Catches: leaving the padded days' Sun and Tue cells in.
    _run(root, tmp_path / "o3")
    cells = pd.read_parquet(tmp_path / "o3" / "cells.parquet")
    for route in ("r1", "r2"):
        part = cells[cells["route"] == route]
        assert set(part["day_type"]) == {"Mon"} and part["hour_from"].tolist() == [6, 7]
        assert part["rider_s"].tolist() == pytest.approx([3600, 3600], abs=0.01)
        assert part["mean_wait_s"].tolist() == pytest.approx([300, 300], abs=0.01)


def _expected(root: Path):
    cells, hists, qas = [], [], []
    for route in ("r1", "r2"):
        view, qa = views.read_run_level(root, routes=[route], start="2026-09-20", end="2026-09-22",
                                        columns=waits.WAIT_INPUT_COLUMNS)
        stops = bustracker.pattern_stops_table(sorted(view["pattern_id"].unique()), CACHE)
        h, qa_h = waits.headways(view, stops)
        c, hist, qa_c = waits.wait_cells(h, start="2026-09-21", end="2026-09-21")
        cells.append(c)
        hists.append(hist)
        qas += [qa, qa_h, qa_c]
    return pd.concat(cells, ignore_index=True), pd.concat(hists, ignore_index=True), pd.concat(qas, ignore_index=True)


def test_route_waits_outputs(tmp_path):
    root = _default_root(tmp_path / "root")
    before_root, before_cache = _sha(root), _sha(CACHE)

    # Pins: Method 5. Catches: writing beside the root, or a cache or request log into the pattern cache.
    out = tmp_path / "out"
    _run(root, out)
    assert sorted(p.name for p in out.iterdir()) == ["cells.parquet", "extrapolated.csv", "histogram.parquet", "qa.csv"]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["out", "root"]
    assert _sha(root) == before_root and _sha(CACHE) == before_cache

    # Pins: Method 5 (replacing). Catches: refusing an existing folder, or appending to qa.csv.
    first = {p.name: p.read_bytes() for p in out.iterdir()}
    _run(root, out)
    assert {p.name: p.read_bytes() for p in out.iterdir()} == first

    # Pins: Methods 2 to 5.
    want_c, want_h, want_qa = _expected(root)
    got_c, got_h = pd.read_parquet(out / "cells.parquet"), pd.read_parquet(out / "histogram.parquet")
    pd.testing.assert_frame_equal(got_c, want_c)
    pd.testing.assert_frame_equal(got_h, want_h)
    want_qa = want_qa.assign(reason=want_qa["reason"].astype("str")).reset_index(drop=True)
    got_qa = _qa(out)
    got_qa["reason"] = got_qa["reason"].astype("str")
    pd.testing.assert_frame_equal(got_qa, want_qa[waits.WAIT_QA_COLUMNS], check_dtype=False)

    # Pins: Method 5; Outputs (QA grain and order). Catches: QA tables concatenated by stage across routes, or the
    # padded days left out of the counts.
    qa = _qa(out)
    want = []
    for route in ("r1", "r2"):
        want += [(route, "primary_source", 39, 39, None, 0), (route, "wait_arrivals", 39, 39, None, 0),
                 (route, "headways", 38, 36, "service_break", 2), (route, "wait_cells", 36, 12, "no_rider_time", 24)]
    got = [(r.route, r.stage, r.rows_in, r.rows_out, None if pd.isna(r.reason) else r.reason, r.count) for r in qa.itertuples()]
    assert got == want
    for _, part in qa.groupby(["route", "stage"], sort=False):
        assert part["count"].sum() == part["rows_in"].iloc[0] - part["rows_out"].iloc[0]


# --- specs/raw-ping-rebuild.md Methods 6 and 7 ----------------------------------------------------------------------


def _times(n: int, first: str = "07:00", step_min: int = 10) -> list[str]:
    h, m = map(int, first.split(":"))
    return [f"{(h * 60 + m + i * step_min) // 60:02d}:{(h * 60 + m + i * step_min) % 60:02d}" for i in range(n)]


def test_route_waits_dated_stops(tmp_path, monkeypatch):
    # Pins: specs/raw-ping-rebuild.md Method 6. Catches: a FileNotFoundError on every retired pid.
    day = "2026-04-15"
    stamps = pd.to_datetime([f"{day} 07:00", f"{day} 07:10"]).tz_localize("America/Chicago").tz_convert("UTC").as_unit("us")
    rows = pd.DataFrame({
        "run_id": ["a", "b"], "route": "65", "direction": "Eastbound", "pattern_id": "2095", "stop_id": "15559",
        "stop_sequence_index": np.full(2, 10, dtype="int64"), "arrival_time": stamps, "bracket_gap_s": [300.0, 300.0],
        "vehicle_id": "v1", "service_date": day, "calendar_flag": "", "source": "mansueto_raw",
    })[views.RUN_LEVEL_COLUMNS]
    root = tmp_path / "root"
    _write(root, f"source=mansueto_raw/{day}.parquet", rows)
    asked = []
    real = bustracker.pattern_stops_table

    def spy(pids, *a, **k):
        asked.extend(str(p) for p in pids)
        return real(pids, *a, **k)

    monkeypatch.setattr(bustracker, "pattern_stops_table", spy)
    out = tmp_path / "out"
    route_waits.main(["--root", str(root), "--routes", "65", "--start", day, "--end", day, "--pattern-cache", str(CACHE),
                      "--out", str(out)])
    qa = _qa(out)
    head = qa[(qa["stage"] == "headways")].iloc[0]
    assert (head["rows_in"], head["rows_out"]) == (1, 1)
    arrivals = qa[(qa["stage"] == "wait_arrivals")].iloc[0]
    assert (arrivals["rows_in"], arrivals["rows_out"]) == (2, 2)
    assert "2095" not in asked


def _extrapolated(out: Path) -> pd.DataFrame:
    return pd.read_csv(out / "extrapolated.csv", dtype={"route": "str", "direction": "str", "stop_id": "str"})


def test_route_waits_extrapolated(tmp_path):
    # Pins: specs/raw-ping-rebuild.md Method 7. Catches: counting the padded days.
    inside = _rows("r1", _times(20), "2026-09-21")
    inside.loc[[3, 11], "bracket_gap_s"] = np.nan
    early = _rows("r1", ["05:00", "05:10"], "2026-09-21").assign(bracket_gap_s=np.nan)
    before = _rows("r1", ["07:00", "07:10", "07:20"], "2026-09-20").assign(bracket_gap_s=np.nan)
    root = tmp_path / "root"
    _write(root, "source=mansueto_raw/2026-09-20.parquet", before)
    _write(root, "source=mansueto_raw/2026-09-21.parquet", inside, early)
    out = tmp_path / "out"
    route_waits.main(["--root", str(root), "--routes", "r1", "--start", "2026-09-21", "--end", "2026-09-21",
                      "--hours", "6-20", "--pattern-cache", str(CACHE), "--out", str(out)])
    got = _extrapolated(out)
    assert list(got.columns) == ["route", "direction", "stop_id", "arrivals", "extrapolated", "share", "extrapolation_dependent"]
    assert got.to_dict("records") == [{"route": "r1", "direction": "Eastbound", "stop_id": "15334", "arrivals": 20,
                                       "extrapolated": 2, "share": 0.1, "extrapolation_dependent": True}]

    # Pins: specs/raw-ping-rebuild.md Method 7. Catches: counting the parquets' arrivals as observed.
    root = tmp_path / "root2"
    parquet = _rows("r1", _times(5), "2024-07-05", source="mansueto").assign(bracket_gap_s=np.nan)
    raw = _rows("r1", _times(10), "2024-07-15")
    raw.loc[4, "bracket_gap_s"] = np.nan
    _write(root, "source=mansueto/pid=6656/year=2024.parquet", parquet)
    _write(root, "source=mansueto_raw/2024-07-15.parquet", raw)
    out = tmp_path / "out2"
    route_waits.main(["--root", str(root), "--routes", "r1", "--start", "2024-07-01", "--end", "2024-07-31",
                      "--pattern-cache", str(CACHE), "--out", str(out)])
    got = _extrapolated(out)
    assert got[["arrivals", "extrapolated", "share"]].values.tolist() == [[10, 1, 0.1]]
    assert bool(got["extrapolation_dependent"].iloc[0])

    # an empty window writes the header only
    out = tmp_path / "out3"
    route_waits.main(["--root", str(root), "--routes", "r1", "--start", "2024-07-20", "--end", "2024-07-21",
                      "--pattern-cache", str(CACHE), "--out", str(out)])
    assert (out / "extrapolated.csv").read_text().strip() == "route,direction,stop_id,arrivals,extrapolated,share,extrapolation_dependent"
