"""Fixture QA tables against a committed baseline: the cases, the diff and the baseline file (specs/qa-skill.md).

A development tool tied to the repo checkout: every case reads ``tests/fixtures/`` and
``notebooks/michigan_ave_kept_pids.json``, so it works from a clone, not from an installed package.
``FIXTURE_CASES`` maps a case name to a callable returning the QA table its adapter produces on a
committed fixture; ``fixture_qa`` runs one and normalises it; ``diff_qa`` compares it with the rows of
``tests/fixtures/qa_baseline.csv``. ``scripts/qa.py`` is the CLI and the only writer of that file
(``--record``); ``tests/test_qa_baseline.py`` fails on any difference, which is how a threshold or
exclusion change becomes visible (CLAUDE.md Rule 2). A new adapter adds a case, and so does a metric with its
own exclusions (``waits_2025_12_02_routes8_65_66``, specs/wait-time-distribution.md).

Nothing here touches the network or ``data/``: patterns come from ``tests/fixtures/getpatterns/`` by
explicit directory, never the local getpatterns cache, and the archive case reads the committed fixture index.
"""

from __future__ import annotations

import functools
import json
from pathlib import Path

import pandas as pd

from cta import archive, bustracker, gtfs, mansueto_raw, views, waits
from cta.qa import QA_COLUMNS

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURES = REPO_ROOT / "tests" / "fixtures"
GETPATTERNS_DIR = FIXTURES / "getpatterns"
KEPT_PIDS_FILE = REPO_ROOT / "notebooks" / "michigan_ave_kept_pids.json"
BASELINE_PATH = FIXTURES / "qa_baseline.csv"

ARCHIVE_DAY = "2026-10-29"
ARCHIVE_DAY_FILE = FIXTURES / f"archive_{ARCHIVE_DAY}_michigan.ndjson.gz"
ARCHIVE_DAY_INDEX = FIXTURES / f"archive_{ARCHIVE_DAY}_michigan.index.json"
ROUTE3_PIDS = ["18414", "18415"]  # on mansueto_2026-07-27_route3.parquet
PID_6410 = ["6410"]  # on mansueto_6410_last30d.parquet
ROUTES_8_65_66_PIDS = REPO_ROOT / "notebooks" / "routes_8_65_66_pids.json"
RAW_DAY = "2026-10-22"  # mansueto_raw_2026-10-22_michigan.csv.gz
RAW_SERVICE_DAY = "2025-11-14"  # mansueto_raw_2025-11-14 and 2025-11-15_routes8_65_66.csv.gz (specs/raw-ping-view.md Fixtures)
WAITS_DAY = "2025-12-02"  # mansueto_2025-12-02_routes8_65_66.parquet (specs/wait-time-distribution.md, Fixtures)
GTFS_MANIFEST = FIXTURES / "gtfs.manifest.json"  # specs/pattern-stop-tables.md Fixtures
GTFS_ROUTES = ["8", "65", "66"]
GTFS_RANGE = ("2026-10-29", "2026-12-25")  # specs/pattern-stop-tables.md test_tables_from_fixtures
POOL_STAND_IN_DAY = "2025-10-14"  # mansueto_2025-10-14_routes8_65_66.parquet, read as a Wed by the pool case

BASELINE_COLUMNS = ["case", "key"] + QA_COLUMNS
ROW_KEY = ["case", "key", "stage", "reason"]
COUNT_COLUMNS = ["rows_in", "rows_out", "count"]
DIFF_COLUMNS = ROW_KEY + ["field", "baseline", "observed"]
FIELD_MISSING_ROW = "missing_row"  # in the baseline, not observed; ``baseline`` holds its count
FIELD_NEW_ROW = "new_row"  # observed, not in the baseline; ``observed`` holds its count


def kept_pids() -> list[str]:
    """The 45 Michigan Ave kept pids, as strings."""
    return [str(r["pid"]) for r in json.loads(KEPT_PIDS_FILE.read_text())["pids"]]


# --- cases: each returns (QA table, name of its key column or None, key value when there is no column) ---


def _archive_case() -> pd.DataFrame:
    pids = kept_pids()
    index = json.loads(ARCHIVE_DAY_INDEX.read_text())
    con = archive.open_archive_db()
    try:
        archive.ingest_day(con, archive.day_file_meta(index, ARCHIVE_DAY), ARCHIVE_DAY_FILE)
        stops = bustracker.pattern_stops_table(pids, GETPATTERNS_DIR)
        views.run_level_from_archive([ARCHIVE_DAY], pids, con=con, index=index, pattern_stops=stops)
        return archive.qa(con, ARCHIVE_DAY).assign(key=ARCHIVE_DAY)
    finally:
        con.close()


def _mansueto_case(pids: list[str], day: str | None = None) -> pd.DataFrame:
    """QA of the Mansueto view on the fixtures; ``day`` (Chicago, ISO) keeps that day only (``start=day``, ``end`` the next day)."""
    stops = bustracker.pattern_stops_table(pids, GETPATTERNS_DIR)
    bounds = {} if day is None else {"start": day, "end": str(pd.Timestamp(day).date() + pd.Timedelta(days=1))}
    _, qa = views.run_level_from_mansueto_with_qa(pids, parquet_dir=FIXTURES, pattern_stops=stops, **bounds)
    return qa.rename(columns={"pid": "key"})


def _mansueto_raw_case() -> pd.DataFrame:
    pids = kept_pids()
    stops = bustracker.pattern_stops_table(pids, GETPATTERNS_DIR)
    con = mansueto_raw.open_db()  # its own connection: check_db refuses one shared with archive days
    try:
        _, qa = views.run_level_from_mansueto_raw_with_qa([RAW_DAY], pids, csv_dir=FIXTURES, pattern_stops=stops, con=con)
    finally:
        con.close()
    return qa.rename(columns={"day": "key"})


def _raw_service_day_case() -> pd.DataFrame:
    """QA of the whole-service-day raw view on its two fixture files and the committed stop table; key = day."""
    _, qa, _ = views.run_level_from_raw_service_days([RAW_SERVICE_DAY], GTFS_ROUTES, csv_dir=FIXTURES)
    return qa.rename(columns={"day": "key"})


def _routes_8_65_66_pids() -> list[str]:
    """The 24 ``getpatterns_ok`` pids of ``notebooks/routes_8_65_66_pids.json`` (the Mansueto stop-validity fixtures)."""
    data = json.loads(ROUTES_8_65_66_PIDS.read_text())
    return [str(p["pid"]) for p in data["pids"] if p.get("getpatterns_ok")]


@functools.lru_cache(maxsize=None)
def waits_headways(day: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Headways and their QA on the routes 8, 65, 66 fixture of ``day``: its Mansueto view (committed stop windows)
    through ``waits.headways`` with default keywords. Cached per day: callers do not modify what it returns.

    The view has one source, so it does not pass through ``views.one_source_per_day``: from 2024-07-08 the parquets are
    no longer the primary source (specs/raw-ping-rebuild.md Method 8)."""
    pids = _routes_8_65_66_pids()
    stops = bustracker.pattern_stops_table(pids, GETPATTERNS_DIR)
    end = str(pd.Timestamp(day).date() + pd.Timedelta(days=1))
    view, _ = views.run_level_from_mansueto_with_qa(pids, parquet_dir=FIXTURES, pattern_stops=stops, start=day, end=end)
    return waits.headways(view, stops)


def _waits_case(day: str = WAITS_DAY) -> pd.DataFrame:
    """Wait QA on the routes 8, 65, 66 fixture day: ``waits_headways`` and ``waits.wait_cells`` for ``day``
    (specs/wait-time-distribution.md, Outputs); key = route."""
    headways, qa = waits_headways(day)
    _, _, qa_cells = waits.wait_cells(headways, start=day, end=day)
    return pd.concat([qa, qa_cells], ignore_index=True).rename(columns={"route": "key"})


def _waits_pool_case() -> pd.DataFrame:
    """Pool QA on the two routes 8, 65, 66 fixture days (specs/pooled-wait-cells.md Method 8); key = route. Both are
    Tuesdays, so the first day's cells stand in as ``Wed``."""
    cells, hists = [], []
    for day, label in ((POOL_STAND_IN_DAY, "Wed"), (WAITS_DAY, "Tue")):
        headways, _ = waits_headways(day)
        c, h, _ = waits.wait_cells(headways, start=day, end=day)
        cells.append(c.assign(day_type=label))
        hists.append(h.assign(day_type=label))
    _, _, qa = waits.pool_cells(pd.concat(cells, ignore_index=True), pd.concat(hists, ignore_index=True), "Tue-Wed",
                                members=("Tue", "Wed"))
    return qa.rename(columns={"route": "key"})


def gtfs_fixture_versions() -> tuple[pd.DataFrame, dict[str, Path]]:
    """The versions of the GTFS fixtures (``cta.gtfs.VERSION_COLUMNS``, from the manifest) and each one's fixture zip."""
    files = json.loads(GTFS_MANIFEST.read_text())["files"]
    versions = pd.DataFrame([{c: e[c] for c in gtfs.VERSION_COLUMNS} for e in files.values()], columns=gtfs.VERSION_COLUMNS)
    return versions.astype("str"), {e["sha1"]: FIXTURES / name for name, e in files.items()}


@functools.lru_cache(maxsize=None)
def gtfs_fixture_build() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """``cta.gtfs.build`` on the two GTFS fixtures over ``GTFS_RANGE``: (table, versions in force, build QA). Cached:
    callers do not modify what it returns."""
    versions, zips = gtfs_fixture_versions()
    return gtfs.build(GTFS_ROUTES, *GTFS_RANGE, versions, fetch=zips.__getitem__)


def _gtfs_case() -> pd.DataFrame:
    """Build QA of the dated pattern stop table on the GTFS fixtures (specs/pattern-stop-tables.md Method 10); key = sha1."""
    return gtfs_fixture_build()[2].rename(columns={"sha1": "key"})


FIXTURE_CASES = {
    "archive": _archive_case,
    "mansueto_route3": functools.partial(_mansueto_case, ROUTE3_PIDS),
    "mansueto_6410": functools.partial(_mansueto_case, PID_6410),
    "mansueto_raw": _mansueto_raw_case,
    "mansueto_2025_10_14_routes8_65_66": lambda: _mansueto_case(_routes_8_65_66_pids(), day="2025-10-14"),  # specs/mansueto-stop-validity.md
    "waits_2025_12_02_routes8_65_66": _waits_case,  # specs/wait-time-distribution.md
    "waits_pool_routes8_65_66": _waits_pool_case,  # specs/pooled-wait-cells.md
    "gtfs_routes8_65_66": _gtfs_case,  # specs/pattern-stop-tables.md
    "raw_service_day_2025_11_14": _raw_service_day_case,  # specs/raw-ping-view.md
}


def _normalise(df: pd.DataFrame) -> pd.DataFrame:
    """``BASELINE_COLUMNS`` with string keys, ``reason`` None as ``""`` and int64 counts; row order kept."""
    out = df.reset_index(drop=True).copy()
    for col in ("case", "key", "stage"):
        out[col] = out[col].astype(str)
    out["reason"] = out["reason"].astype(object).where(out["reason"].notna(), "").astype(str)
    for col in COUNT_COLUMNS:
        out[col] = out[col].astype("int64")
    return out[BASELINE_COLUMNS]


@functools.lru_cache(maxsize=None)
def _fixture_qa(name: str) -> pd.DataFrame:
    return _normalise(FIXTURE_CASES[name]().assign(case=name))


def fixture_qa(name: str) -> pd.DataFrame:
    """QA table of one case on its committed fixture, one row per (case, key, stage, reason), in the adapter's order.

    Each case runs once per session; a copy is returned.
    """
    if name not in FIXTURE_CASES:
        raise KeyError(f"unknown QA case {name!r}; cases: {list(FIXTURE_CASES)}")
    return _fixture_qa(name).copy()


def empty_baseline() -> pd.DataFrame:
    return _normalise(pd.DataFrame({c: pd.Series(dtype="object") for c in BASELINE_COLUMNS}))


def read_baseline(path: Path = BASELINE_PATH) -> pd.DataFrame:
    """The baseline CSV with keys and reasons as strings (``6410`` stays ``"6410"``, ``""`` stays ``""``)."""
    df = pd.read_csv(path, dtype={c: str for c in ROW_KEY}, keep_default_na=False)
    if list(df.columns) != BASELINE_COLUMNS:
        raise ValueError(f"{path}: columns {list(df.columns)}, expected {BASELINE_COLUMNS}")
    return _normalise(df)


def write_baseline(df: pd.DataFrame, path: Path = BASELINE_PATH) -> None:
    """Write ``df`` as the baseline CSV (``\\n`` line ends). Only ``scripts/qa.py --record`` writes the committed file."""
    _normalise(df).to_csv(path, index=False, lineterminator="\n")


def diff_qa(observed: pd.DataFrame, baseline: pd.DataFrame) -> pd.DataFrame:
    """One row per differing cell between two QA tables, matched on (case, key, stage, reason); empty when equal.

    ``field`` is ``rows_in``, ``rows_out`` or ``count`` for a changed number, ``missing_row`` for a row only
    in ``baseline`` and ``new_row`` for a row only in ``observed`` (the count on the side that has it).
    It compares exactly the rows it is given: callers filter the baseline by case. Row order is ignored.
    """
    obs, base = _normalise(observed), _normalise(baseline)
    for name, table in (("observed", obs), ("baseline", base)):
        if table.duplicated(ROW_KEY).any():
            raise ValueError(f"{name} QA table repeats a (case, key, stage, reason) row")
    both = base.merge(obs, on=ROW_KEY, how="outer", suffixes=("_base", "_obs"), indicator=True, sort=False)
    rows = []
    for r in both.to_dict("records"):
        key = [r[c] for c in ROW_KEY]
        if r["_merge"] == "left_only":
            rows.append(key + [FIELD_MISSING_ROW, int(r["count_base"]), pd.NA])
        elif r["_merge"] == "right_only":
            rows.append(key + [FIELD_NEW_ROW, pd.NA, int(r["count_obs"])])
        else:
            rows += [key + [c, int(r[f"{c}_base"]), int(r[f"{c}_obs"])] for c in COUNT_COLUMNS if r[f"{c}_base"] != r[f"{c}_obs"]]
    out = pd.DataFrame(rows, columns=DIFF_COLUMNS)
    for col in ("baseline", "observed"):
        out[col] = out[col].astype("Int64")
    return out
