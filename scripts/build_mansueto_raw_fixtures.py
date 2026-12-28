#!/usr/bin/env python3
"""Build the committed Mansueto raw-positions fixtures: a list of cuts, each one day file, a filter and a manifest.

Cut ``michigan`` (the default; specs/mansueto-raw-adapter.md) writes under tests/fixtures/:
  mansueto_raw_2026-10-22_michigan.csv.gz   header plus every line of full_day_data/2026-10-22.csv whose
                                            pid is one of the 45 in notebooks/michigan_ave_kept_pids.json,
                                            byte-for-byte, in source order; gzip with mtime 0 and no file name
  mansueto_raw.manifest.json                source URL, HEAD bytes / Last-Modified, fetch time; rows / bytes /
                                            SHA-256 / cut and self-checks for the fixture

Cut ``service_day`` (specs/raw-ping-view.md) writes:
  mansueto_raw_2025-11-14_routes8_65_66.csv.gz   every line of full_day_data/2025-11-14.csv with rt 8, 65 or 66
  mansueto_raw_2025-11-15_routes8_65_66.csv.gz   the same of 2025-11-15, tmstmp before 20251115 06:00
  mansueto_raw_service_day.manifest.json         both files, same shape as mansueto_raw.manifest.json

Each source day file (32 to 44 MB) is downloaded into --csv-dir (default data/mansueto_raw, gitignored) unless
already there. The bucket publishes no manifest (ADR-009), so the guard is the HEAD recorded per day below: the
builder refuses if the bucket's Content-Length or Last-Modified differs from the recorded values, or if the
local copy's size differs from them.

Examples:
  python scripts/build_mansueto_raw_fixtures.py
  python scripts/build_mansueto_raw_fixtures.py --cut service_day
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import json
import sys
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from cta import mansueto  # noqa: E402

FIXTURES = REPO_ROOT / "tests" / "fixtures"
DEFAULT_CSV_DIR = REPO_ROOT / "data" / "mansueto_raw"
KEPT_PIDS = REPO_ROOT / "notebooks" / "michigan_ave_kept_pids.json"

PID_COLUMN = "pid"
MAX_FIXTURE_BYTES = 1_000_000  # CLAUDE.md Rule 3 per-file budget


@dataclass(frozen=True)
class Source:
    """One public day file and the HEAD it was measured with (the source-moved guard, ADR-009)."""

    day: str
    bytes: int
    last_modified: str
    rows: int  # data rows, the self-check of the cut


@dataclass(frozen=True)
class Cut:
    """One fixture file: the lines of ``source`` whose ``column`` is in ``values`` (and ``tmstmp`` before ``before``)."""

    source: Source
    fixture_file: str
    column: str
    values: frozenset[str]
    values_from: str
    before: str | None = None  # tmstmp bound, compared as published (YYYYMMDD HH:MM)


MICHIGAN_SOURCE = Source(
    "2026-10-22",  # a Thursday in both sources, outside archive known_gaps and missing CSV days (spec Fixtures)
    43_877_441,  # HEAD 2026-11-10 and 2026-11-11 (specs/mansueto-raw-adapter.md Fixtures)
    "2026-10-23T10:02:16+00:00",  # same HEADs
    212_797,  # data rows, docs/2026-11-10-mansueto-raw-day-profile.md
)
DAY = MICHIGAN_SOURCE.day
SERVICE_DAY_ROUTES = frozenset({"8", "65", "66"})  # specs/raw-ping-view.md: the three routes the view serves
SERVICE_DAY_SOURCES = (
    # 2025-11-14 (Friday): route 8 unreported at the Halsted closure, route 66 west at the Chicago Ave bridge (spec Fixtures)
    Source("2025-11-14", 43_962_329, "2025-11-16T10:04:14+00:00", 212_342),
    Source("2025-11-15", 32_121_274, "2025-11-17T10:04:19+00:00", 155_842),  # the next day's file, for runs past midnight
)
SERVICE_DAY_BEFORE = "20251115 06:00"  # keeps the 2025-11-14 23:59 rows and every run of that service day (ends 04:47)

MANIFEST_FILE = "mansueto_raw.manifest.json"
FIXTURE_FILE = f"mansueto_raw_{DAY}_michigan.csv.gz"


def _michigan_cuts() -> list[Cut]:
    pids = frozenset(str(r["pid"]) for r in json.loads(KEPT_PIDS.read_text())["pids"])
    return [Cut(MICHIGAN_SOURCE, FIXTURE_FILE, "pid", pids, "notebooks/michigan_ave_kept_pids.json")]


def _service_day_cuts() -> list[Cut]:
    return [
        Cut(src, f"mansueto_raw_{src.day}_routes8_65_66.csv.gz", "rt", SERVICE_DAY_ROUTES, "specs/raw-ping-view.md",
            before=SERVICE_DAY_BEFORE if i else None)
        for i, src in enumerate(SERVICE_DAY_SOURCES)
    ]


CUTS = {
    # name: (cuts, manifest file, manifest title)
    "michigan": (_michigan_cuts, MANIFEST_FILE, "Fixture manifest: Mansueto raw day-CSV cut for specs/mansueto-raw-adapter.md"),
    "service_day": (_service_day_cuts, "mansueto_raw_service_day.manifest.json",
                    "Fixture manifest: Mansueto raw day-CSV cuts of one service day for specs/raw-ping-view.md"),
}


def source_url(day: str) -> str:
    return f"{mansueto.BASE}/full_day_data/{day}.csv"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_source(csv_dir: Path, force: bool, source: Source = MICHIGAN_SOURCE) -> tuple[Path, dict]:
    """Local copy of the day file; refuses if the bucket's HEAD moved from the recorded values (ADR-009)."""
    url = source_url(source.day)
    head = mansueto.http_head(url)
    if head["bytes"] != source.bytes or head["last_modified"] != source.last_modified:
        raise SystemExit(
            f"{url} moved: bucket says bytes={head['bytes']} Last-Modified={head['last_modified']}, builder records "
            f"bytes={source.bytes} Last-Modified={source.last_modified}. Re-measure (ADR-009, "
            "docs/2026-11-10-mansueto-raw-day-profile.md) before rebuilding."
        )
    csv_dir.mkdir(parents=True, exist_ok=True)
    path = csv_dir / f"{source.day}.csv"
    fetched_at = None
    if force or not path.is_file():
        print(f"fetching {url} ...")
        temp = path.with_suffix(".part")
        try:
            mansueto.download(url, temp)
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)
        fetched_at = dt.datetime.now(dt.timezone.utc).isoformat()
    if path.stat().st_size != source.bytes:
        raise SystemExit(f"{path} is {path.stat().st_size} bytes, expected {source.bytes}; refetch with --force-fetch")
    if fetched_at is None:
        fetched_at = dt.datetime.fromtimestamp(path.stat().st_mtime, dt.timezone.utc).isoformat()
    return path, {"url": url, "bytes": head["bytes"], "last_modified": head["last_modified"], "fetched_at": fetched_at}


def cut(source: Path, values: set[str], out: Path, *, column: str = PID_COLUMN, before: str | None = None,
        source_rows: int = MICHIGAN_SOURCE.rows) -> dict:
    """Header plus lines whose ``column`` is in ``values`` (and ``tmstmp`` < ``before``), verbatim, source order; returns self-checks."""
    rows_in = rows_out = 0
    seen: set[str] = set()
    with source.open("rb") as f, out.open("wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0, compresslevel=9) as gz:
            header = f.readline()
            columns = header.decode().rstrip("\r\n").split(",")
            idx = columns.index(column)
            tm = columns.index("tmstmp")
            gz.write(header)
            for line in f:
                rows_in += 1
                fields = line.decode().split(",")
                if len(fields) != len(columns):
                    raise SystemExit(f"line {rows_in + 1} has {len(fields)} fields, header has {len(columns)}")
                if fields[idx] in values and (before is None or fields[tm] < before):
                    gz.write(line)
                    rows_out += 1
                    seen.add(fields[idx])
    if rows_in != source_rows:
        raise SystemExit(f"source has {rows_in} data rows, expected {source_rows}")
    name = "pids" if column == PID_COLUMN else "values"
    return {
        "source_rows": rows_in,
        "rows": rows_out,
        f"{name}_requested": len(values),
        f"{name}_present": len(seen),
        f"{name}_absent": sorted(values - seen),
        "columns": columns,
    }


def _file_entry(c: Cut, checks: dict, size: int, digest: str) -> dict:
    if c.column == PID_COLUMN:  # the Michigan entry, key for key as first built (its manifest stays byte-identical)
        cut_desc = {
            "day": c.source.day,
            "pids_from": c.values_from,
            "pids": sorted(c.values),
            "lines": "header plus lines whose pid column is in pids, verbatim, source order",
            "gzip": "mtime 0, no file name, level 9",
        }
    else:
        cut_desc = {
            "day": c.source.day,
            "column": c.column,
            "values_from": c.values_from,
            "values": sorted(c.values),
            "tmstmp_before": c.before,
            "lines": f"header plus lines whose {c.column} column is in values"
                     + (" and whose tmstmp sorts before tmstmp_before" if c.before else "") + ", verbatim, source order",
            "gzip": "mtime 0, no file name, level 9",
        }
    return {
        "rows": checks["rows"], "bytes": size, "sha256": digest, "cut": cut_desc,
        "self_checks": {k: v for k, v in checks.items() if k != "rows"},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--csv-dir", type=Path, default=DEFAULT_CSV_DIR, help="where the full day files are cached")
    parser.add_argument("--force-fetch", action="store_true", help="download the day files even if cached")
    parser.add_argument("--cut", choices=sorted(CUTS), default="michigan", help="which fixture set to build (default michigan)")
    args = parser.parse_args(argv)

    make_cuts, manifest_file, title = CUTS[args.cut]
    sources, files = {}, {}
    for c in make_cuts():
        source, source_meta = ensure_source(args.csv_dir, args.force_fetch, c.source)
        sources[c.source.day] = source_meta
        out = FIXTURES / c.fixture_file
        checks = cut(source, set(c.values), out, column=c.column, before=c.before, source_rows=c.source.rows)
        size = out.stat().st_size
        if size > MAX_FIXTURE_BYTES:
            raise SystemExit(f"{out} is {size} bytes, over the {MAX_FIXTURE_BYTES} byte budget")
        files[c.fixture_file] = _file_entry(c, checks, size, sha256(out))
        name = "pids" if c.column == PID_COLUMN else "values"
        print(f"{out.relative_to(REPO_ROOT)}: {checks['rows']} rows, {size} bytes, sha256 {files[c.fixture_file]['sha256']}")
        print(f"{name} present {checks[name + '_present']} of {checks[name + '_requested']}; absent: {checks[name + '_absent']}")
    manifest = {
        "title": title,
        "built_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "builder": "scripts/build_mansueto_raw_fixtures.py",
        "timezone": "America/Chicago",
        "sources": sources,
        "files": files,
    }
    (FIXTURES / manifest_file).write_text(json.dumps(manifest, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
