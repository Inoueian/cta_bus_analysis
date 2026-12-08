#!/usr/bin/env python3
"""Wait-time cells, histograms and QA for routes over a date window (specs/wait-time-real-data.md).

Reads the run-level view under --root through the reader (one source per route and service date, ADR-011), pairs the
arrivals into headways and cuts them into rider-wait cells with cta.waits, and writes cells.parquet, histogram.parquet
and qa.csv under --out. One route at a time. Makes no API call: every pattern id must be in the getpatterns cache.

Examples:
  python scripts/route_waits.py --routes 8 66 --start 2026-05-01 --end 2026-07-27 --hours 6-20 --out data/waits/r8_66_daytime
  python scripts/route_waits.py --routes 65 --start 2026-07-01 --end 2026-07-27 --out data/waits/r65_all_hours

--start and --end are inclusive. The view is read a day wider on each side so headways across midnight pair up, and
the padded days' headways count in the QA as no_rider_time. --out has no default (a daytime and an all-hours run over
the same dates would overwrite each other); its three files are replaced if present.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import pandas as pd  # noqa: E402

from cta import bustracker, views, waits  # noqa: E402

DEFAULT_ROOT = REPO_ROOT / "data" / "route_run_level"  # scripts/route_run_level.py DEFAULT_OUT_DIR
DEFAULT_PATTERN_CACHE = REPO_ROOT / "data" / "cta_api_cache"
MAX_WINDOW_DAYS = 130  # the longest report window is 127 days (specs/wait-time-real-data.md); about 2.8M arrivals for routes 8 and 66, so longer raises rather than runs out of memory


def _date(text: str) -> dt.date:
    return dt.date.fromisoformat(text)


def _hours(text: str) -> tuple[int, int]:
    lo, sep, hi = text.partition("-")
    if not sep:
        raise argparse.ArgumentTypeError(f"--hours wants FROM-TO such as 6-20, got {text!r}")
    return int(lo), int(hi)


def check_window(start: str, end: str) -> None:
    a, b = _date(start), _date(end)
    if b < a:
        raise ValueError(f"--end {end} is before --start {start}")
    days = (b - a).days + 1
    if days > MAX_WINDOW_DAYS:
        raise ValueError(f"window of {days} days is over MAX_WINDOW_DAYS ({MAX_WINDOW_DAYS}): split the run")


def _concat(parts: list[pd.DataFrame]) -> pd.DataFrame:
    full = [p for p in parts if len(p)]
    return pd.concat(full, ignore_index=True) if full else parts[0]


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--routes", nargs="+", required=True, help="route ids, in output order")
    ap.add_argument("--start", required=True, metavar="YYYY-MM-DD", help="first date of the window, inclusive")
    ap.add_argument("--end", required=True, metavar="YYYY-MM-DD", help="last date of the window, inclusive")
    ap.add_argument("--out", type=Path, required=True, help="folder for cells.parquet, histogram.parquet, qa.csv")
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="run-level view root")
    ap.add_argument("--hours", type=_hours, default=None, metavar="FROM-TO", help="Chicago hours to keep, FROM inclusive, TO exclusive (default: all 24 one-hour cells)")
    ap.add_argument("--index", type=Path, default=None, help="pinned archive index JSON (default: none)")
    ap.add_argument("--pattern-cache", type=Path, default=DEFAULT_PATTERN_CACHE, help="getpatterns cache dir")
    args = ap.parse_args(argv)

    check_window(args.start, args.end)  # before reading or creating anything
    root = args.root
    index = json.loads(args.index.read_text()) if args.index is not None else None
    hours = None if args.hours is None else [args.hours]
    lo = (_date(args.start) - dt.timedelta(days=1)).isoformat()
    hi = (_date(args.end) + dt.timedelta(days=1)).isoformat()

    cells, hists, qas = [], [], []
    for route in args.routes:
        view, qa_read = views.read_run_level(
            root, routes=[route], start=lo, end=hi, columns=waits.WAIT_INPUT_COLUMNS, index=index
        )
        qas.append(qa_read)
        if len(view) == 0:
            continue
        stops = bustracker.pattern_stops_table(sorted(view["pattern_id"].unique()), args.pattern_cache)
        h, qa_h = waits.headways(view, stops, index=index)  # default hold_archive: no switch here
        c, hist, qa_c = waits.wait_cells(h, start=args.start, end=args.end, hours=hours)
        cells.append(c)
        hists.append(hist)
        qas += [qa_h, qa_c]
        print(f"route {route}: {len(view)} arrivals, {len(h)} headways, {len(c)} cells")

    if not cells:  # typed empties
        empty_c, empty_h, _ = waits.wait_cells(pd.DataFrame(columns=waits.HEADWAY_COLUMNS))
        cells, hists = [empty_c], [empty_h]
    qa = _concat(qas) if qas else waits._empty_qa()
    # per route, stages in order: primary_source, wait_arrivals, headways, wait_cells
    order = {r: i for i, r in enumerate(args.routes)}
    stage_order = {s: i for i, s in enumerate([views.READER_STAGE, waits.STAGE_ARRIVALS, waits.STAGE_HEADWAYS, waits.STAGE_CELLS])}
    qa = qa.assign(_r=qa["route"].map(order), _s=qa["stage"].map(stage_order)).sort_values(["_r", "_s"], kind="stable").drop(columns=["_r", "_s"])

    args.out.mkdir(parents=True, exist_ok=True)
    _concat(cells).to_parquet(args.out / "cells.parquet", index=False)
    _concat(hists).to_parquet(args.out / "histogram.parquet", index=False)
    qa[waits.WAIT_QA_COLUMNS].to_csv(args.out / "qa.csv", index=False)


if __name__ == "__main__":
    main()
