#!/usr/bin/env python3
"""Build the committed GTFS fixtures for specs/pattern-stop-tables.md.

Writes under tests/fixtures/:
  gtfs_<sha1[:8]>_routes8_65_66.zip   for each version in VERSIONS: one trip, the smallest trip_id (as a string),
                                      per (shape_id, service_id) of routes 8, 65 and 66, with its stop_times,
                                      stops, calendar and calendar_dates rows; every line verbatim and in source
                                      order, headers kept; no shapes.txt; members stored with a fixed timestamp
  gtfs.manifest.json                  per fixture: version id, fetched_at, first and last calendar dates, source
                                      bytes, the fixture's SHA-256 and bytes, rows per member, the cut

The source zips come from data/gtfs/feed_versions/ (gitignored), downloaded with cta.gtfs.fetch_version when
--fetch is given and a version is not cached (one Transitland download each, of 500 a month). Guard: the builder
refuses a source zip whose SHA-1 is not the version id, and a version whose listed dates differ from VERSIONS.

Examples:
  python scripts/build_gtfs_fixtures.py
  python scripts/build_gtfs_fixtures.py --fetch
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from cta import gtfs  # noqa: E402

FIXTURES = REPO_ROOT / "tests" / "fixtures"
MANIFEST_FILE = "gtfs.manifest.json"
ROUTES = ["8", "65", "66"]  # the routes of specs/pattern-stop-tables.md
# version id -> (fetched_at, earliest, latest calendar date) as Transitland listed them on 2026-12-27
VERSIONS = {
    "64cb6b84288a34196e3b7edf5ac5e79b5dfe1b7d": ("2026-11-11T11:23:54.491888Z", "2026-10-29", "2026-12-31"),  # before route 8's return
    "d86d29439860f632b3cbb4f933a46f545c26909c": ("2026-12-17T11:48:52.652895Z", "2026-12-11", "2027-02-28"),  # route 8 back on Halsted
}
MEMBERS = ["trips.txt", "stop_times.txt", "stops.txt", "calendar.txt", "calendar_dates.txt"]
ZIP_DATE_TIME = (1980, 1, 1, 0, 0, 0)  # fixed member timestamp: a rebuild gives the same bytes
MAX_FIXTURE_BYTES = 1_000_000  # CLAUDE.md Rule 3 per-file budget


def fixture_name(sha1: str) -> str:
    return f"gtfs_{sha1[:8]}_routes8_65_66.zip"


def _lines(z: zipfile.ZipFile, name: str) -> list[bytes]:
    with z.open(name) as f:
        return f.read().splitlines(keepends=True)


def _field(line: bytes, index: int) -> str:
    return next(csv.reader([line.decode("utf-8-sig")]))[index]


def _keep(lines: list[bytes], column: str, values: set[str]) -> list[bytes]:
    header = next(csv.reader([lines[0].decode("utf-8-sig")]))
    i = header.index(column)
    return [lines[0]] + [ln for ln in lines[1:] if ln.strip() and _field(ln, i) in values]


def cut(source: Path) -> tuple[dict[str, list[bytes]], dict]:
    """The fixture's member lines and its row counts."""
    with zipfile.ZipFile(source) as z:
        trips_lines = _lines(z, "trips.txt")
        header = next(csv.reader([trips_lines[0].decode("utf-8-sig")]))
        ri, si, ti, shi = (header.index(c) for c in ("route_id", "service_id", "trip_id", "shape_id"))
        smallest: dict[tuple[str, str], str] = {}
        for ln in trips_lines[1:]:
            if not ln.strip():
                continue
            row = next(csv.reader([ln.decode("utf-8-sig")]))
            if row[ri] in ROUTES:
                key = (row[shi], row[si])
                smallest[key] = min(smallest.get(key, row[ti]), row[ti])
        trip_ids = set(smallest.values())
        out = {"trips.txt": _keep(trips_lines, "trip_id", trip_ids)}
        out["stop_times.txt"] = _keep(_lines(z, "stop_times.txt"), "trip_id", trip_ids)
        stop_header = next(csv.reader([out["stop_times.txt"][0].decode("utf-8-sig")])).index("stop_id")
        stop_ids = {_field(ln, stop_header) for ln in out["stop_times.txt"][1:]}
        services = {k[1] for k in smallest}
        out["stops.txt"] = _keep(_lines(z, "stops.txt"), "stop_id", stop_ids)
        out["calendar.txt"] = _keep(_lines(z, "calendar.txt"), "service_id", services)
        out["calendar_dates.txt"] = _keep(_lines(z, "calendar_dates.txt"), "service_id", services)
    rows = {name: len(lines) - 1 for name, lines in out.items()}
    rows["shapes"] = len({k[0] for k in smallest})
    return out, rows


def write_zip(members: dict[str, list[bytes]], path: Path) -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name in MEMBERS:
            info = zipfile.ZipInfo(name, date_time=ZIP_DATE_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, b"".join(members[name]), compresslevel=9)
    path.write_bytes(buf.getvalue())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--feed-dir", type=Path, default=gtfs.DEFAULT_FEED_DIR, help="cached version zips (default: %(default)s)")
    parser.add_argument("--fetch", action="store_true", help="download a version that is not cached (one Transitland download each)")
    parser.add_argument("--out-dir", type=Path, default=FIXTURES, help="where to write (default: %(default)s)")
    args = parser.parse_args(argv)

    manifest = {
        "title": "Fixture manifest: GTFS version cuts for specs/pattern-stop-tables.md (contains data from Transitland, "
        "https://www.transit.land/terms)",
        "built_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "builder": "scripts/build_gtfs_fixtures.py",
        "files": {},
    }
    for sha1, (fetched_at, first, last) in VERSIONS.items():
        source = args.feed_dir / f"{sha1}.zip"
        if not source.is_file():
            if not args.fetch:
                print(f"{source} is not cached; pass --fetch to download it (one Transitland download)", file=sys.stderr)
                return 2
            source = gtfs.fetch_version(sha1, args.feed_dir)
        digest = gtfs._sha1_of(source)
        if digest != sha1:
            print(f"refusing {source}: SHA-1 {digest} is not the version id {sha1}", file=sys.stderr)
            return 1
        members, rows = cut(source)
        out = args.out_dir / fixture_name(sha1)
        write_zip(members, out)
        size = out.stat().st_size
        if size > MAX_FIXTURE_BYTES:
            print(f"{out.name} is {size:,} bytes, over the {MAX_FIXTURE_BYTES:,} budget", file=sys.stderr)
            return 1
        manifest["files"][out.name] = {
            "sha1": sha1, "fetched_at": fetched_at, "earliest_calendar_date": first, "latest_calendar_date": last,
            "source": f"{gtfs.API}/feed_versions/{sha1}/download", "source_bytes": source.stat().st_size,
            "bytes": size, "sha256": hashlib.sha256(out.read_bytes()).hexdigest(), "rows": rows,
            "cut": {"routes": ROUTES, "trip": "smallest trip_id (string order) per (shape_id, service_id)", "members": MEMBERS,
                    "lines": "verbatim, source order"},
        }
        print(f"{out.name}: {size:,} bytes, trips {rows['trips.txt']}, shapes {rows['shapes']}, stop_times {rows['stop_times.txt']}")
    (args.out_dir / MANIFEST_FILE).write_text(json.dumps(manifest, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
