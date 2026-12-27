#!/usr/bin/env python3
"""Build the dated pattern stop table of routes 8, 65 and 66 from every archived CTA GTFS version (specs/pattern-stop-tables.md).

Lists Transitland's versions of the CTA feed (metadata, no quota), picks those in force from cta.gtfs.FIRST_DAY to
--last-day, reads each cached zip under --feed-dir, and writes the table (gzip CSV) and its JSON beside it, then prints
the build QA. Every run builds the whole range: a version can change days already in the table. The write refuses a
geometry change with no recorded driving check (cta.gtfs.DRIVING_CHECKED, ADR-024 point 3).

Downloads happen only with --fetch, which first prints how many it will spend (each counts against Transitland's 500 a
month). --check-pings RAW_DIR also checks every raw day file there (<day>.csv or .csv.gz, as cta.mansueto_raw.read_day
reads) against the table and prints the exceptions and QA; it changes nothing.

Contains data from Transitland (https://www.transit.land/terms): credit it wherever the table is used (ADR-013).

Examples:
  python scripts/pattern_stops.py                               # cached versions only, through yesterday (Chicago)
  python scripts/pattern_stops.py --fetch --last-day 2026-12-25
  python scripts/pattern_stops.py --last-day 2026-12-25 --check-pings data/raw_routes_8_65_66
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import pandas as pd  # noqa: E402

from cta import gtfs, mansueto_raw  # noqa: E402
from cta.qa import qa_rows  # noqa: E402

ROUTES = ["8", "65", "66"]  # the routes of specs/pattern-stop-tables.md; add one only after comparing its stops with getpatterns


def check_raw_days(table: pd.DataFrame, raw_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame, int]:
    """Exceptions and QA summed over every raw day file in ``raw_dir``, and the number of files read."""
    files = sorted(p for p in Path(raw_dir).iterdir() if p.name.endswith((".csv", ".csv.gz")))
    exceptions, qa = [], []
    for path in files:
        exc, q = gtfs.check_pings(table, mansueto_raw.read_day(path))
        exceptions.append(exc)
        qa.append(q)
    if not files:
        return pd.DataFrame(columns=gtfs.EXCEPTION_COLUMNS), pd.DataFrame(columns=gtfs.PING_QA_COLUMNS), 0
    exc = pd.concat(exceptions, ignore_index=True)
    exc = exc.groupby(["service_day", "route", "pid", "reason"], dropna=False, sort=False)["fixes"].sum().reset_index()
    per_file = pd.concat([q.drop_duplicates(["stage", "route"]) for q in qa], ignore_index=True)
    io_ = per_file.groupby(["route", "stage"])[["rows_in", "rows_out"]].sum()
    q = pd.concat(qa, ignore_index=True).dropna(subset=["reason"])
    reasons = q.groupby(["route", "stage", "reason"])["count"].sum()
    rows = []
    for stage in (gtfs.STAGE_COVERAGE, gtfs.STAGE_LENGTH):
        for route in sorted(set(per_file["route"])):
            n_in, n_out = (int(x) for x in io_.loc[(route, stage)])
            counts = {r: int(c) for (rt, st, r), c in reasons.items() if rt == route and st == stage}
            rows += [dict(route=route, **r) for r in qa_rows(stage, n_in, n_out, counts)]
    return exc[gtfs.EXCEPTION_COLUMNS], pd.DataFrame(rows, columns=gtfs.PING_QA_COLUMNS), len(files)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fetch", action="store_true", help="download versions that are not cached (prints the count first)")
    parser.add_argument("--last-day", default=None, help="last service day of the table, ISO (default: yesterday, Chicago)")
    parser.add_argument("--out", type=Path, default=gtfs.DEFAULT_TABLE_PATH, help="table path; the JSON goes beside it (default: %(default)s)")
    parser.add_argument("--feed-dir", type=Path, default=gtfs.DEFAULT_FEED_DIR, help="cached version zips (default: %(default)s)")
    parser.add_argument("--check-pings", metavar="RAW_DIR", type=Path, default=None, help="check every raw day file in RAW_DIR against the table")
    args = parser.parse_args(argv)
    last_day = args.last_day or gtfs.chicago_yesterday()

    t0 = time.monotonic()
    versions = gtfs.fetch_version_list()
    in_force = gtfs.versions_in_force(versions, gtfs.FIRST_DAY, last_day)
    missing = [s for s in in_force["sha1"] if not (args.feed_dir / f"{s}.zip").is_file()]
    print(f"{len(versions)} versions listed; {len(in_force)} in force from {gtfs.FIRST_DAY} to {last_day}; {len(missing)} not cached")
    if missing and not args.fetch:
        print("not cached: " + " ".join(missing) + "\npass --fetch to download them", file=sys.stderr)
        return 2
    if missing:
        print(f"downloading {len(missing)} versions: {len(missing)} of Transitland's 500 a month", flush=True)
        for sha1 in missing:
            gtfs.fetch_version(sha1, args.feed_dir)

    table, in_force, qa = gtfs.build(ROUTES, gtfs.FIRST_DAY, last_day, versions, feed_dir=args.feed_dir)
    gtfs.write_pattern_stops(table, in_force, args.out)
    built = time.monotonic() - t0
    periods = table.groupby(["pid", "valid_from"]).ngroups
    print(f"wrote {args.out} and {gtfs.meta_path(args.out).name}: {len(table):,} rows, {periods} periods, {table['pid'].nunique()} pids, "
          f"{len(in_force)} versions, {table['valid_from'].min()} to {table['valid_to'].max()}; {built:.0f} s")
    with pd.option_context("display.width", 200, "display.max_rows", 500):
        totals = qa.groupby("stage", sort=False)[["rows_in", "rows_out"]].apply(lambda g: g.drop_duplicates().sum())
        print("build QA, summed over versions:\n" + totals.to_string())
        print("geometry changes:\n" + gtfs.geometry_changes(table).to_string(index=False))
        if args.check_pings is not None:
            t1 = time.monotonic()
            exc, pqa, n = check_raw_days(table, args.check_pings)
            print(f"ping check over {n} raw day files in {time.monotonic() - t1:.0f} s:\n" + pqa.to_string(index=False))
            summary = exc.groupby(["reason", "route", "pid"])["fixes"].agg(["sum", "size"]).rename(columns={"size": "days"})
            print("exceptions by reason, route and pid:\n" + summary.to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
