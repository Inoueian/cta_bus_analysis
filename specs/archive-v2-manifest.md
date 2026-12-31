# Spec: Read the archive's v2 manifest and parquet day files

Status: draft
Owner: Satoru  ·  Date: 2026-12-31  ·  TODO item: Foundation — "Archive adapter reads the v2 manifest and parquet day files"
Tags: `kind:spec source:archive stage:fetch stage:clean topic:fixtures topic:calendar`

## Question

What have riders waited and travelled since 2026-10-27? Only the Transit Alerts archive covers those dates, and since 2026-11-03 our
adapter cannot read any of its days. Now, because Halsted reopened to route 8 on 2026-12-24 and the comparison with the detour needs
archive days on the "after" side. This spec makes every published day readable again. It does not lift the hold on archive waits
(`cta.waits.ARCHIVE_HELD_BACK`), which waits on two other TODO items.

Evidence for the numbers below: `docs/2026-12-31-archive-v2-ingest-prototype.md` ("the note").

## Inputs

| Input | Where | Schema / keys | Notes |
|---|---|---|---|
| Pointer | `https://data.chicagotransitalerts.app/positions/index.json` | `manifest_version`, `path`, `sha256`, `bytes` | changes nightly |
| Manifest | `positions/manifests/<sha256>.json` | `manifest_version`, `schema_version`, `format`, `timezone`, `days[].date`, `days[].files.bus.{path,schema_version,sha256,bytes,rows}`, `known_gaps[].{start,end,feeds,note}` | immutable; older ones stay available; `days` newest first |
| Bus day file | `positions/bus/YYYY/MM/<date>.<sha256>.parquet` | the twelve names of `cta.archive.BUS_SCHEMA`; `heading` and `sched_start_sec` are `BIGINT` | zstd, 6 to 25 MB; a correction gets a new path |

## Outputs

| Output | Path / function | Schema | Grain |
|---|---|---|---|
| Manifest file | `cta.archive.fetch_manifest(location=INDEX_URL, raw_dir=None) -> Path` (new) | the publisher's bytes, at `<raw_dir>/manifests/<sha256>.json` | one file per manifest |
| Manifest | `cta.archive.fetch_index(location=INDEX_URL, raw_dir=None) -> dict` (signature unchanged) | the manifest's JSON, unmodified | one per call |
| Day entry | `cta.archive.day_file_meta(index, day, kind="bus") -> dict` (unchanged shape) | the file's entry plus `kind`, `date` | one per day |
| Cached day file | `cta.archive.ensure_day_file(meta, raw_dir) -> Path` | `<raw_dir>/<kind>-<date>.<sha256>.parquet` | one per published version of a day |
| Ingested day | `cta.archive.ingest_day(con, meta, path) -> dict` | tables `positions_raw`, `archive_ingest` unchanged; QA stage `ingest`, one row per day, rows_in = rows_out | one row per position |
| Outage windows | `cta.calendar.known_gaps(index, feed="bus", *, outages_only=False) -> DataFrame` | `KNOWN_GAP_COLUMNS` (`start`, `end` tz-aware UTC; `feeds` list; `note`), unchanged | one row per window |
| Run-level view | `cta.views.run_level_from_archive` | ADR-003 columns, unchanged | one row per (run, stop) |
| QA table | `cta.archive.qa(con, day)` | `stage, rows_in, rows_out, reason, count`, unchanged | one day; per stage, one row per non-zero reason or one row without a reason; stages in the order run |
| Fixture builder | `scripts/build_archive_fixtures.py` `--day-file` | Fixtures | — |
| Removed | `cta.archive.pin_index`; the gzip NDJSON reader | — | — |
| Docs | see below | — | — |

Docs, each a line that goes stale when this lands:

- `docs/playbook.md`: gotchas "Archive `index.json` has no `days` key" (the reader exists), "Archive known gaps include
  reduced-polling windows, not only outages" and "Holidays and archive outages are flags, not drops" (Method 6 and 7), "Archive days
  do not expire; the archive itself might" (`pin_index`), "Archive returns HTTP 403 to Python's default User-Agent" (hashes come from
  the manifest); patterns "Read the archive v2 manifest" (point at `cta.archive`) and "Build a committed fixture from a public file".
- `scripts/route_run_level.py` docstring, last sentence: name the item it still waits on (TODO.md, "Archive half of the run-level view").
- `scripts/archive_run_level.py` and `scripts/build_archive_fixtures.py` docstrings and `--index` help; `cta/archive.py`,
  `cta/calendar.py`, `cta/qa_baseline.py` and `run_level_from_archive` docstrings.
- `DECISIONS.md`: a new ADR through `/adr` for the two decisions under Open questions (Rule 2).
- `specs/archive-adapter.md`: an "Amended" line under Status (inputs, Method 1, reduced polling); `specs/TEMPLATE.md` example rows under Inputs and Fixtures.
- `.claude/skills/fixture/SKILL.md`: the archive row of the table, the archive manifest shape, the "source moved" guard (the manifest's `generated_at`, not `index.json`'s) and the 3.7 MB example.
- TODO.md: "Local mirror of the archive's bus day files" (`pin_index` → `fetch_manifest`) and the items that wait on this one.

## Method

Prior art to copy: `cta/archive.py` `fetch_index`, `ensure_day_file` (`.part` file, verify, rename) and `ingest_day`;
`tests/test_archive.py` `test_fetch_index_uses_curl_not_urllib`, `test_pair_spanning_known_gap_is_dropped_and_counted`. The manifest checks follow
MisterClean/gtfsrt-dashboard `src/engine/chicago.ts` `chicagoPointer` and `chicagoManifest` (MIT, read at `a38e82b`; playbook pattern
"Read the archive v2 manifest"): name the project, licence and commit in the module docstring (ADR-016 point 3).

1. **Fetch the manifest.** `fetch_manifest` takes three kinds of `location`.
   - `INDEX_URL`: download the pointer to `<raw_dir>/index.download.json`. Raise `ValueError` unless its `manifest_version` is
     `MANIFEST_VERSION` and its `path` is `positions/manifests/<its sha256>.json`. Then fetch that manifest.
   - A manifest URL (`ARCHIVE_ORIGIN` + `positions/manifests/<sha256>.json`): fetch that manifest without reading the pointer. This is how an
     analysis is repeated from the manifest path its note records.
   - A local path: return it.

   Fetching a manifest returns the local copy when its SHA-256 is right. Otherwise it downloads through `run_curl` to a `.part` file, raises
   `ValueError` and leaves nothing in `manifests/` when the size (known only from a pointer) or the SHA-256 differs, and renames it into place.
   Any other URL raises `ValueError`, as does a URL without `raw_dir`.
2. **Check the manifest.** `fetch_index` loads what `fetch_manifest` returns and raises `ValueError`, naming the key and value, unless `manifest_version` is
   `MANIFEST_VERSION`, `schema_version` is `FILE_SCHEMA_VERSION`, `format` is `parquet`, `timezone` is `America/Chicago` and no date is listed twice.
   A saved v1 index therefore raises. `cta.calendar` reads `days` and `known_gaps` from the result as it does today, so `source_coverage` needs no change.
3. **Check the day entry.** `day_file_meta` keeps its checks and also raises `ValueError` unless the file's `schema_version` is `FILE_SCHEMA_VERSION`.
4. **Fetch the day file.** `ensure_day_file` raises `ValueError` before any request unless `path` is `positions/<kind>/YYYY/MM/<date>.<sha256>.parquet`
   for the entry's own date and hash. It caches under the hashed name, so a corrected day sits beside the version an older manifest names. The rest is unchanged.
5. **Ingest the parquet.** `ingest_day` reads with DuckDB `read_parquet`, selects the `BUS_SCHEMA` columns by name and casts each to its `BUS_SCHEMA` type.
   Raise `ValueError` naming any missing column; ignore extra ones, which the publisher adds without a version change. Every other check stays:
   checksum, row count, null keys and coordinates (one such row rejects the day; the manifest allows null coordinates, but no column of the 93 files has a null), dates outside the Chicago day, and the refusal of a day whose checksum changed. Remove the NDJSON reader.
   `run_level_from_archive` still uses a day already in the database without looking at the manifest. A local `positions.duckdb` with v1 days stays valid, because the rows are the same (the note).
6. **Tell outages from reduced polling.** `known_gaps(..., outages_only=True)` leaves out the windows whose `note` starts with `REDUCED_POLLING_PREFIX`.
   Any other note is an outage, as is a window with no `note` key or a `null` note (today `known_gaps` turns the key's absence into `""` but passes `null` through as `None`). The default returns every window, so `calendar_flag` still marks those days
   `known_gap_day` and `cta.waits.headways` still drops headways across them (`specs/wait-time-distribution.md`, `spans_known_gap`).
7. **Keep pairs seen under reduced polling.** `run_level_from_archive` passes `known_gaps(index, outages_only=True)` to `fix_pairs`, which does not change.
   Pairs in those windows then face the same rules as any other, `MAX_BRACKET_GAP_S` included.
8. **Cut fixtures from the parquet.** `build_day_fixture` calls a new `cut_day(src, out, pids) -> int` in the builder: DuckDB `COPY` of the rows with a listed pid, every column
   and type as published, ordered by `route, vehicle_id, ts`, zstd. The manifest it writes has the v2 keys that Method 2 and 3 check, `known_gaps` copied
   from the source manifest, `source_day` and `filter` as today, and `source_manifest` (the manifest's path, `positions/manifests/<sha256>.json`) and `source_generated_at` (its `generated_at`) in place of `source_index_generated_at`, so `/fixture` can tell whether the source moved. Its `path` is the fixture's file name: only `ensure_day_file` checks paths. Archive fixtures go in `tests/fixtures/archive/`, because
   `cta.mansueto.parquet_files_for_pid` reads every parquet directly under `tests/fixtures/`.
9. **Re-point the scripts.** `scripts/archive_run_level.py` calls `fetch_manifest`, passes the path to `fetch_index` and prints the path in place of `pin_index`'s. Its `--index`, and `scripts/build_archive_fixtures.py`'s, take any of Method 1's three locations; say so in their help.

Order for `/implement`: the replacement fixture can only be cut once Method 1 to 5 and 8 work, so write the hand-built tests and that code first, then run `/fixture`, then move
the fixture paths. This replaces the skill's "build a missing fixture first" for this spec.

## Thresholds and exclusions

| Name | Value | Evidence (first sentence: the constant's one-line comment) | Sensitivity if changed |
|---|---|---|---|
| `MANIFEST_VERSION` (`cta/archive.py`) | 2 | The publisher's format since 2026-11-03 (data changelog). | another version means the format moved: read the changelog first |
| `FILE_SCHEMA_VERSION` (`cta/archive.py`) | 2 | Every bus file and the manifest carry 2 on all 93 days to 2026-12-29. | as above |
| `REDUCED_POLLING_PREFIX` (`cta/calendar.py`) | `"Reduced polling"` | Notes of the windows where some polls were dropped but positions exist; gtfsrt-dashboard splits on the same prefix. 3 of 13 windows on 2026-12-30 | a reworded note falls back to an outage: pairs are lost, none is wrongly kept |

Changed exclusion (Rule 2): `spans_known_gap` in the archive's pair stage no longer covers reduced-polling windows. On 2026-11-04 and 11-05, over 69 pids, arrivals go
from 103,188 to 283,344. The kept pairs' median and 90th percentile spacing (31 and 71 s, 30 and 62 s) is no worse than on a normal 60 s day (60 and 75 s, 2026-10-29). Their
share of pairs over 180 s is higher (1.1% against 0.25%), and the cap drops those. No other day changes, and neither does the `/qa` baseline.

## Fixtures

| Fixture | Built from (public file) | Cut | Rows / bytes | Builder |
|---|---|---|---|---|
| `tests/fixtures/archive/archive_2026-10-29_michigan.parquet` and `.index.json` | `positions/bus/2026/10/2026-10-29.e28b533c6191ccfff64b7cddba110012e4f1d96f6b47fcafc13e3f972f129fa5.parquet` (13,679,749 bytes, 1,083,422 rows) | the 45 pids of `notebooks/michigan_ave_kept_pids.json` | 118,995 rows; ~1.48 MB (over 1 MB because 45 pids over one day is the smallest cut that covers the corridor) | `scripts/build_archive_fixtures.py --day-file` |

It replaces `tests/fixtures/archive_2026-10-29_michigan.ndjson.gz` and its `.index.json`, which are deleted: the rows are the same (the note), and the v1
source will be removed. The repo's fixtures shrink by about 2.3 MB. The cut of routes 8, 65 and 66 that the "Archive half" item needs uses this
format and builder (65,558 rows over 23 pids, 839,276 bytes when cut by route and sorted as Method 8 says; the EDA notebook's 0.95 MB was an unsorted cut) and is built there.

How the unmarked numbers in Acceptance tests were obtained: the fixture's by the note's prototype reader and cut, which are not the implementation. Hand-built cases
follow from Method, and the prototype gave the same answers.

## Acceptance tests

No test touches the network or `data/`: `run_curl` is replaced by one that writes given bytes per URL, records the calls and fails on any other URL.

Changed assertions:

- `tests/test_archive.py` `test_fetch_index_uses_curl_not_urllib`: the pointer and the fixture manifest are served at their URLs; calls `[INDEX_URL]` → `[INDEX_URL, <manifest URL>]`;
  the two `pin_index` assertions → `fetch_index(<raw_dir>/manifests/<sha256>.json)` lists 2026-10-29 first.
- The fixture's path only, in `tests/test_archive.py`, `tests/test_calendar.py`, `tests/test_views_archive.py`, `tests/test_dlsd_run_quality.py`,
  `tests/test_michigan_segment_from_view.py` and `cta/qa_baseline.py`.
- No other test moves (CLAUDE.md rule 7), and `tests/fixtures/qa_baseline.csv` stays byte for byte the same.

Hand-built defaults:

- **Manifest**: `manifest_version` 2, `schema_version` 2, `format` `parquet`, `timezone` `America/Chicago`, no `known_gaps`, one day 2026-11-04; served at the path of its own SHA-256, with a correct pointer.
- **Day**: 2026-11-04, one parquet of six fixes of one run (route `8`, pid `p1`, vehicle `v1`, `sched_start_date` 2026-11-04, `sched_start_sec` 32400), `ts` = `vehicle_ts` (epoch milliseconds, as `BUS_SCHEMA`) every 60 s from
  09:00:00 Chicago time (15:00:00 UTC), `destination` `Test`, `heading` 0, `pdist` 0 to 5,000 ft by 1,000, `lat` from 41.88 by 0.0025, `lon` −87.62; its entry has the right rows, bytes, SHA-256 and `schema_version` 2.
- **Stops**: a getpatterns file in `tmp_path` read by `bustracker.pattern_stops_table`, as `test_run_level_from_synthetic_pattern_cache` builds one (`rtdir` `Northbound`, every point `typ` `S`).
- **Windows** (feed `bus`): W1 09:00 to 09:02 "Reduced polling: test"; W2 09:03 to 09:04 "No polls recorded"; both 2026-11-04.

- [ ] `test_fetch_manifest` (`tests/test_archive.py`, hand-built, `tmp_path`):
  - `INDEX_URL` → two calls, pointer then manifest; the file `manifests/<sha256>.json` equals the served bytes. *Pins:* Method 1. *Catches:* re-serialising the JSON, which breaks the hash.
  - the same call again → one more call, to the pointer only. *Pins:* Method 1's local copy.
  - the local copy cut one byte short, then the same call → the pointer and the manifest are fetched again and the file is whole. *Pins:* Method 1. *Catches:* trusting a cached file by its name.
  - the manifest's URL, a new empty directory as `raw_dir` → one call, not to the pointer. *Pins:* Method 1. *Catches:* a repeat that silently reads the newest manifest.
  - a local path → that path, no call. *Pins:* Method 1.
  - in turn, each `ValueError` and nothing under `manifests/`: pointer `manifest_version` 3; pointer `path` with another hash; pointer `bytes` one too many; one byte of the manifest changed. *Pins:* Method 1, `MANIFEST_VERSION`.
  - `ARCHIVE_ORIGIN` + `positions/other.json`; `INDEX_URL` without `raw_dir` → `ValueError`, no call. *Pins:* Method 1.
- [ ] `test_fetch_index_checks_manifest` (`tests/test_archive.py`; the committed fixture manifest, then hand-built local files):
  - the fixture manifest → a dict equal to its JSON, holding `source_manifest`, `source_generated_at`, `source_day` and `filter`. *Pins:* Method 2; Method 8's manifest shape.
  - in turn, `ValueError` naming the key: no `manifest_version` (a v1 index); `schema_version` 3; `format` `ndjson`; `timezone` `UTC`; 2026-11-04 listed twice. *Pins:* Method 2, `FILE_SCHEMA_VERSION`.
- [ ] `test_day_file_meta_schema_version` (`tests/test_archive.py`, hand-built):
  - an entry with `schema_version` 3, then one without the key → `ValueError`. *Pins:* Method 3.
- [ ] `test_ensure_day_file_by_hash` (`tests/test_archive.py`, hand-built, `tmp_path`):
  - an entry fetched twice → one call; the file is `bus-2026-11-04.<sha256>.parquet`. *Pins:* Method 4.
  - then the same day with other bytes and their hash → a second file, the first unchanged. *Pins:* Method 4. *Catches:* a cache by date, which an older manifest would overwrite.
  - `path` `positions/bus/2026/11/2026-11-04.ndjson.gz` → `ValueError`, no call. *Pins:* Method 4.
- [ ] `test_ingest_day_parquet` (`tests/test_archive.py`, hand-built, `tmp_path`):
  - the day → six rows, `pdist` 0 to 5,000, column types as `BUS_SCHEMA`; the same day with its columns reversed and an extra column → an equal table. *Pins:* Method 5. *Catches:* selecting by position.
  - in turn, `ValueError` and no ingested day: no `pdist` column (message names it); `rows` 7 in the entry; the last `ts` at 2026-11-05 00:00:00 Chicago time (`wrong_date=1`). *Pins:* Method 5.
- [ ] `test_known_gaps_outages_only` (`tests/test_calendar.py`, hand-built):
  - W1, W2, a window without a `note` key and one with `note` null → default 4 rows; `outages_only=True` 3 rows, all but W1. *Pins:* Method 6, `REDUCED_POLLING_PREFIX`. *Catches:* treating an unknown window as harmless.
  - W1 alone, `outages_only=True` → no rows, `KNOWN_GAP_COLUMNS`. *Pins:* Outputs.
  - `calendar_flag` of 2026-11-04 with W1 alone → `known_gap_day`. *Pins:* Method 6. *Catches:* dropping the window for every caller.
- [ ] `test_view_keeps_reduced_polling_pairs` (`tests/test_views_archive.py`, hand-built, `tmp_path`):
  - the day ingested, an index listing 2026-11-04 with windows W1 and W2, stops `A`, `B`, `C` of `p1` at 500, 3,500 and 4,500 ft → arrivals at `A` 15:00:30 UTC and `C` 15:04:30 UTC, none at `B`; both rows `known_gap_day`.
    *Pins:* Method 7. *Catches:* dropping W1's pairs (no `A`), or keeping W2's (a `B`).
  - its QA → stage `pairs` 5 in, 4 out, `spans_known_gap` 1; at every stage the reasons sum to rows_in − rows_out. *Pins:* Method 7, Outputs.
- [ ] `test_cut_day` (`tests/test_build_archive_fixtures.py`, hand-built, `tmp_path`):
  - a parquet of the day's columns with six rows each for pids `p1`, `p2` and a null pid, rows shuffled, `heading` `BIGINT`; pids `["p1"]` → returns 6; rows ordered by `route, vehicle_id, ts`; names and types as the source. *Pins:* Method 8. *Catches:* casting to `BUS_SCHEMA` in the fixture.
  - the same cut again → the same bytes. *Pins:* Method 8.
- [ ] `test_archive_run_level_script` (`tests/test_archive.py`; hand-built day under pid `6414`, `tests/fixtures/getpatterns/`, `tmp_path`):
  - `main()` with `--days 2026-11-04 --pids 6414 --pattern-cache tests/fixtures/getpatterns` (its stops 0 to 4,521 ft are the 7 the day crosses) and `--raw-dir`, `--db` and `--out` under `tmp_path` → three calls (pointer, manifest, day file), the output names
    `manifests/<sha256>.json`, no `index.pinned.json`, 7 rows in the view, and the QA CSV holds stages `ingest`, `clean`, `pairs`, `impute`. *Pins:* Method 9.

The existing tests on the fixture are the regression gate: 118,995 rows in, 118,014 clean fixes, 1,582 runs, 103,364 arrivals.
`/implement` also runs `python scripts/archive_run_level.py --days 2026-12-29 --out data/archive_run_level/2026-12-29.parquet` once against the live archive and reports the QA table and the run's time (loading the day takes about 1 s, the note; the rest is the 24 MB download and the 45 pids' stages).

## Out of scope

- The 180 s cap and the holes it leaves (TODO.md Foundation, "Settle how archive arrivals treat fix pairs over 180 s").
- Dated stop lists for archive days. `run_level_from_archive` takes one stop table for all its days, and route 8's pattern changed on 2026-12-20 (ADR-024), so a route 8 build across that date
  needs `cta.gtfs.pattern_stops_on` per day. That belongs to the "Archive half" item.
- Picking up a corrected version of a day already in the local database.
- Building the archive half of the run-level view, its fixture, or lifting `ARCHIVE_HELD_BACK`.
- The route 8 changeover, 2026-12-20 to 12-24, and other event days (TODO.md Later, "Event days").
- The mirror script, and downloading more days than a run asks for.
- Train and Metra files, the manifest's `quality` and `feeds` blocks, and `cancellations.json` (new since 2026-12-04).
- Converting an existing `positions.duckdb`, or keeping a v1 reader for old local files.
- Marking a reduced-polling day differently from an outage day in `calendar_flag`.
- Runs split at midnight between two day files: unchanged.
- `scripts/proto_archive_imputation.py`: the 2026-11-03 prototype keeps its own v1 reader and is left as it is.

## Open questions

None. The owner accepted both on 2026-12-31; `/implement` records them with `/adr`.

1. **Fix pairs inside reduced-polling windows are kept** (Method 7). It recovers about 180,000 arrivals on 2026-11-04 and 11-05 over 69 pids, spaced like a normal October day's. Waits still skip those windows.
   Dropping them as outages would lose most of two weekdays of travel times.
2. **The v1 fixture and reader are deleted** (Method 5, Fixtures). The parquet cut holds the same rows and moves no number, and nothing publishes v1 any more. Keeping them would mean a second reader that only a
   test uses.
