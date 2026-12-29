# Spec: Phase 1 history from raw pings: build, coverage and waits

Status: done (branch claude/project-thread-w0n1kr, 2026-12-29; `docs/2026-12-29-raw-ping-view-qa.md`)
Owner: Satoru  ·  Date: 2026-12-27  ·  TODO item: Phase 1, Next — "Rebuild the Phase 1 view from raw pings"
Tags: `kind:spec source:mansueto stage:fetch stage:view topic:metrics`

Second of two specs, after `specs/raw-ping-view.md`. It touches several files, but in one spec: coverage declared before the files exist, or waits that read the new view with the old stop
lists, would each leave the repo giving wrong answers.

## Question

How long do riders of routes 8, 65 and 66 wait, before and during the construction, on data without Mansueto's missing trips? The parquets lack 40% of route 8's Saturday trips from
December 2025 and one in six of route 65's from June 2026. This spec builds the raw-ping view for every day from 2024-07-08 to 2026-10-27 and makes `scripts/route_waits.py` read it. Route 65 waits
are not published before it.

## Inputs

| Input | Where | Schema / keys | Notes |
|---|---|---|---|
| Raw day CSVs | `full_day_data/<day>.csv`, 2024-07-08 to 2026-10-27 | `cta.mansueto_raw` | 821 files, about 31 GB; 21 days have none |
| View of a service day | `cta.views.run_level_from_raw_service_days` (`specs/raw-ping-view.md`) | `RUN_LEVEL_COLUMNS` | needs the next day's file too |
| Dated stop table | `cta.gtfs.load_pattern_stops()` | `PATTERN_STOP_TABLE_COLUMNS` | gives the last stop of a pattern on a date |

## Outputs

| Output | Path / function | Schema | Grain |
|---|---|---|---|
| Coverage | `cta.calendar.MANSUETO_RAW_FIRST_DAY` = `"2024-07-08"`; `MANSUETO_RAW_MISSING_DAYS` gains 2026-07-28 to 2026-08-12; the raw row of `_EVIDENCE` | as today, dates in order | — |
| Route cut of a day file | `cta.mansueto_raw.fetch_day_routes(day, dest_dir, routes) -> Path` | `<day>.csv.gz`: the header and the routes' lines, verbatim; `<day>.meta.json`: `fetch_day`'s keys plus `routes` (sorted list of `str`) and `rows_kept` | one file per day |
| Built view | `scripts/route_run_level.py --source mansueto_raw [--fetch] [--start] [--end] [--raw-cuts-dir]` → `data/route_run_level/source=mansueto_raw/<service day>.parquet`, `qa_mansueto_raw.csv`, `unreported_sections.csv` | the view's three outputs | one parquet per service day |
| Headways | `cta.waits.headways(view, pattern_stops, *, dated_stops=None, index=None, hold_archive=...)` | unchanged | unchanged; same QA stages and reasons |
| Waits | `scripts/route_waits.py`, one new file `extrapolated.csv` | `cta.views.extrapolated_share` columns | one row per stop key with an arrival in the window |
| Build note | `docs/<date>-raw-ping-view-qa.md` (`/finding`) | — | — |
| Docs | CLAUDE.md Data sources (raw CSV row: declared window; parquet row); README.md lines on Mansueto's coverage; `cta/calendar.py`, `scripts/route_run_level.py` and `scripts/route_waits.py` docstrings (the last: four files, not three); `docs/playbook.md`: "Live `getpatterns` no longer fits …" (Fix), "Route 65 weekdays …" and "Route 8 Saturdays …" (Fix: read the raw view), "Read the run-level view for an analysis"; TODO.md items that wait for the raw-ping view: "Travel-time method", "Travel-time profiles", "Time-series", "Block the faulty Mansueto parquet dates", "Service date of late-evening Mansueto runs", "Mansueto trips carried twice across midnight", "Keep Mansueto's arrivals before 2024-09-03", "Route 8 before / during at the closed Halsted blocks" | — | — |

## Method

Prior art to copy: `cta/mansueto_raw.py` `fetch_day` (HEAD guard, `.part`, metadata); `scripts/route_run_level.py` `build_mansueto_raw`; `cta/waits.py`
`_last_ranks`; `tests/test_mansueto_raw.py` `test_fetch_day_records_and_refuses`; `tests/test_route_waits.py`.

1. **Declare the coverage.** Set the two constants in Outputs. `SOURCE_PRIORITY` stays, so `primary_source` answers the raw pings from 2024-07-08 to 2026-07-27, nothing from
   2026-07-28 to 08-12, and what it does today after that.
2. **Fetch a day and keep its routes.** `fetch_day_routes` does the HEAD, download and size check of `fetch_day` in a temporary folder under `dest_dir`, writes the lines whose `rt`, through `cta.mansueto._id_str`, is in `routes`
   (gzip, `mtime=0`), then the metadata, and removes the full file. It returns a cached cut without a download when its bytes, Last-Modified and `routes` match. It raises `ValueError` and
   changes nothing when any of them differs, and `FileNotFoundError` on a 404.
3. **Build by route, not by pid.** `build_mansueto_raw(days, routes, *, csv_dir, out_dir, fetch)` returns (QA, sections). It calls the new view one day at a time and writes one parquet each. With `fetch` it fetches each
   day and the day after the last. The view accepts a missing next-day file without a word, so check it here: when the next day is in the declared coverage of `mansueto_raw` (`cta.calendar`) and has no file, raise
   `FileNotFoundError` naming it before writing the day (2024-07-08 without its next file loses 2,014 of 51,745 arrivals). When it is outside (2026-07-28, 2026-10-28), build the day. A day without a file gets the `coverage` / `missing_day_file` QA row it gets today. The script always builds routes 8, 65 and 66 (a constant, no option: a run
   for fewer would replace whole-day files and drop the others). Cuts live in `data/mansueto_raw_routes_8_65_66/`, a new option `--raw-cuts-dir`; `--raw-dir` stays the folder of full files that `--write-validity` reads, since a
   full file and a cut of one day in one folder make `day_file` raise. Delete
   `raw_pattern_length`, `pattern_lengths_mi` and `raw_pattern_length.csv`: `scripts/pattern_stops.py --check-pings` answers that question by date.
4. **Apply the retired-pid cut to the parquets only.** In `headways`, `run_list_incomplete` takes a row before `RETIRED_PID_FREE_FROM[route]` only when its source is `mansueto`. The dated tables hold
   every retired pid, so a raw date is complete.
5. **Look up the last stop by date.** With `dated_stops` (a dated stop table), a `mansueto_raw` row whose pid is in it is a last-stop arrival when its `stop_sequence_index` is the largest `stop_rank` in force on its
   `service_date`; no period that day raises `ValueError` naming pid and day. Every other row uses `pattern_stops`, as now, and only those rows' pids must be in it.
6. **Pass both to the waits.** `scripts/route_waits.py` passes `cta.gtfs.load_pattern_stops()` as `dated_stops`, and asks the getpatterns cache only for the pids of rows Method 5 leaves to it.
7. **Say which stops rest on extrapolation.** `scripts/route_waits.py` also reads `bracket_gap_s` and writes `extrapolated.csv`: `cta.views.extrapolated_share` over the `mansueto_raw` arrivals whose Chicago date (of `arrival_time`, not `service_date`) is from `--start` to `--end` and whose hour is in `--hours` (every hour without it),
   one route after another in `--routes` order, each in `STOP_KEY` order (a window with no such arrival writes the header only). The parquets do not say which arrivals Mansueto extrapolated, so their rows are left out rather than counted as observed.
   Waits at `extrapolation_dependent` stops are published, and any table or figure that shows one names it as such (ADR-026 point 2).
8. **Keep the parquet fixtures as parquet tests.** `cta.qa_baseline.waits_headways` stops calling `one_source_per_day`: its view has one source, which is no longer the primary one in 2025. No baseline row moves.
9. **Build, check, and write the note.** Run the script over the whole window. The note gives QA totals, time taken, the sections, and checks 1 to 6 of `docs/2026-12-25-mansueto-raw-vs-parquet.md`
   from the built files, in a new last section of `notebooks/mansueto_raw_vs_parquet.ipynb`. It adds the thinned-archive check of `notebooks/raw_ping_view_prototype.ipynb` section 1, run on the shipped functions. What must hold is in
   Thresholds. Check 6 is reported with the share of the parquets' arrivals we lack, split as in section 3 of `notebooks/raw_ping_view_prototype.ipynb` (before a trip's first ping, after its last, between), and any note that publishes route waits cites it. Fetching may take 30 minutes and building 20; `/implement` measures and reports both.

## Thresholds and exclusions

| Name | Value | Evidence (first sentence: the constant's one-line comment) | Sensitivity if changed |
|---|---|---|---|
| `MANSUETO_RAW_FIRST_DAY` | `"2024-07-08"` | ADR-023 point 1: first day of the dated stop tables. Every day from it to 2026-07-27 has a file (requested one by one, 2026-12-27) | an earlier day has no stop list |
| `MANSUETO_RAW_MISSING_DAYS` | today's five, and 2026-07-28 to 2026-08-12 | 404 on 21 days of 2024-07-08 to 2026-10-27, requested 2026-12-27 (`docs/2026-12-27-raw-ping-view-prototype.md`) | a day left out reads as "no buses" |
| Checks 1 to 5 (note, not code) | as in `docs/2026-12-25-mansueto-raw-vs-parquet.md` | ADR-023 point 6: they stay true. Fallback in ADR-023 if one fails | — |
| Thinned-archive check (note, not code) | median over the main patterns' stops within 0.1 min, for each of the five groups of stops | The bar for publishing route waits (ADR-026 point 1). Our own truth: waits from 5-minute pings against 30 s pings. The prototype has -0.07, -0.05, -0.02, 0.01, 0.01 | — |
| Check 6 (note, not code) | reported, no bar (ADR-026 point 1) | It read 0.17 to 0.34 min in the prototype | — |

## Fixtures

| Fixture | Built from (public file) | Cut | Rows / bytes | Builder |
|---|---|---|---|---|
| `tests/fixtures/mansueto_raw_2025-11-14_routes8_65_66.csv.gz`, `…2025-11-15…` | `specs/raw-ping-view.md` | | | |
| `tests/fixtures/mansueto_raw_2026-10-22_michigan.csv.gz`, `tests/fixtures/mansueto_2025-10-14_routes8_65_66.parquet`, `tests/fixtures/mansueto_2025-12-02_routes8_65_66.parquet`, `tests/fixtures/getpatterns/`, `notebooks/routes_8_65_66_pattern_stops.csv.gz` | existing | | | |

The numbers under Changed assertions were measured on 2026-12-27 by making Method 1, 4 and 8 on a scratch copy and running the test files that read coverage, and again on 2026-12-28 with the whole suite, after the view landed: the same tests move.
The cases of Methods 1 and 4 to 7 passed on 2026-12-28 on a trial build of those steps, thrown away afterwards. Hand-built numbers follow from Method; the fixture counts are
those of `specs/raw-ping-view.md`.

## Acceptance tests

Changed assertions:

- `tests/test_calendar.py` `test_source_coverage_windows`: raw window `("2026-08-13", "2026-10-27", five days)` → `("2024-07-08", "2026-10-27", 2026-07-28 to 08-12 and the five)`.
- `tests/test_calendar.py` `test_coverage_days_known_case`: `mansueto_raw` covered days 71 → 74.
- `tests/test_calendar.py` `test_coverage_days_qa`: `mansueto_raw` `{before_first_day: 19, missing_day_file: 5, after_edge: 4}` → `{missing_day_file: 21, after_edge: 4}`.
- `tests/test_run_level_reader.py` `test_primary_source_dates`: 2026-07-27 `mansueto` → `mansueto_raw`, in both lists.
- `tests/test_run_level_reader.py` `test_one_source_per_day_hand_built_qa`, `test_read_run_level_layout`, `test_read_run_level_edges`: the hand-built parquet rows move from 2026-07-20, now a raw day, to 2024-07-01, before it; the
  expected dates move with them and every count stays.
- `tests/test_waits.py` `test_waits_fixture_2025_12_02`: takes the built view without `one_source_per_day`; every number stays.
- `tests/test_route_run_level.py` `test_raw_day_equals_one_call_and_missing_day`: replaced by `test_build_raw_service_days` below.
- `tests/test_route_waits.py` `test_route_waits_outputs`: files `cells.parquet, histogram.parquet, qa.csv` → those and `extrapolated.csv`.

No other test moves, and no row of `tests/fixtures/qa_baseline.csv`.

Hand-built defaults: as `tests/test_waits.py` `_rows` (route `8`, `Northbound`, stop `S1`, pattern `P1`, rank 1 of 0 to 4, 2025-12-02), but source `mansueto_raw`. A case names only what differs.

- [ ] `test_primary_source_raw_history` (hand-built dates, `tests/test_run_level_reader.py`):
  - 2024-07-07, 2024-07-08, 2025-12-02, 2026-07-27, 2026-07-28 → `mansueto`, `mansueto_raw`, `mansueto_raw`, `mansueto_raw`, `None`. *Pins:* Method 1. *Catches:* moving the parquets' own edge.
- [ ] `test_fetch_day_routes` (hand-built: network calls replaced; `tmp_path`):
  - a day file with lines of routes `8`, `8.0`, `80` and `65`, `routes=["8"]` → the header and the first two lines, byte-identical; metadata with `routes` `["8"]`, `rows_kept` 2; no full file left; a second call downloads nothing. *Pins:* Method 2. *Catches:* a prefix match; matching the raw text only (the older scraper's files write pids as `9368.0`, though `rt` as `8`).
  - in turn: the HEAD's bytes changed; `routes=["8", "65"]` on that cut → `ValueError`, files unchanged. *Pins:* Method 2. *Catches:* reading a cut that lacks a route as a day without buses.
  - a 404 → `FileNotFoundError`. *Pins:* Method 2.
- [ ] `test_build_raw_service_days` (`tests/fixtures/mansueto_raw_2025-11-14_routes8_65_66.csv.gz` and `…2025-11-15…`):
  - `["2025-11-14", "2026-10-17"]`, no fetch → `2025-11-14.parquet` equals the view's one-day call; `2026-10-17` has the `missing_day_file` row and no parquet; 9 sections. *Pins:* Method 3.
  - the 2025-11-14 file alone in `tmp_path` → `FileNotFoundError` naming 2025-11-15, no parquet. *Pins:* Method 3. *Catches:* a day cut short at midnight without a trace.
  - hand-built: one file, 2026-07-27, one route `8` run of pid `9368` with fixes at 10:00 and 10:05 at 1,500 and 6,500 ft → its parquet is written. *Pins:* Method 3. *Catches:* refusing the last day before a declared hole.
- [ ] `test_headways_retired_pid_cut_by_source` (hand-built, route `65`, two arrivals at 07:00 and 07:10):
  - source `mansueto_raw` → 2 in, 2 out, one headway; source `mansueto` → 2 in, 0 out, `run_list_incomplete` 2. *Pins:* Method 4. *Catches:* removing the cut for both.
- [ ] `test_headways_dated_last_stop` (hand-built; `dated_stops` has `P1` with ranks 0 to 4 from 2025-11-01 to 11-22 and 0 to 2 from 2025-11-23 to 12-31; stop `S2`, rank 2; arrivals at 07:00 and 07:10):
  - on 2025-11-22 → 2 kept; on 2025-11-23 → `last_stop_arrival` 2. *Pins:* Method 5. *Catches:* one last stop per pid.
  - source `mansueto` on 2025-11-23, route `8` → 2 kept (rank 4 is `pattern_stops`' last). *Pins:* Method 5. *Catches:* dating the parquets' ranks, which come from `getpatterns`.
  - a pid only in `dated_stops` → kept; on 2026-01-05 → `ValueError` naming pid and day. *Pins:* Method 5.
- [ ] `test_route_waits_dated_stops` (hand-built root in the style of `tests/test_route_waits.py`; `tests/fixtures/getpatterns/`):
  - route `65`, retired pid `2095`, `Eastbound`, stop `15559` (its rank 10 that day, of 0 to 56), arrivals at 07:00 and 07:10 on 2026-04-15, `--start` and `--end` that day → one headway, and no request for `2095` in the cache (`bustracker.pattern_stops_table` replaced by a spy). *Pins:* Method 6. *Catches:* a `FileNotFoundError` on every retired pid.
- [ ] `test_route_waits_extrapolated` (hand-built root, `--hours 6-20`):
  - 20 arrivals at one stop from 07:00 in the window, 2 with `bracket_gap_s` NaN, and 5 more, all NaN, at 05:00 and on the day before `--start` → one row: 20 arrivals, 2 extrapolated, share 0.1, `extrapolation_dependent` True. *Pins:* Method 7. *Catches:* counting the padded days.
  - `--start 2024-07-01 --end 2024-07-31`, 5 arrivals of source `mansueto` on 2024-07-05 and 10 of `mansueto_raw` on 2024-07-15, all from 07:00, 1 of the raw ones NaN → 10 arrivals, 1 extrapolated, share 0.1. *Pins:* Method 7. *Catches:* counting the parquets' arrivals as observed.
- [ ] `test_baseline_matches_fixtures` (existing, `tests/fixtures/qa_baseline.csv`):
  - → the two waits cases keep every row. *Pins:* Method 8.

## Out of scope

- Redoing the pinned waits, the interval's coverage, the Tuesday to Thursday pool and the wait profiles on the new view: TODO.md "Redo the pinned waits on the raw-ping view", next.
- Blocking the parquets' faulty dates (TODO.md Later), or removing the parquets, their stop windows or `--source mansueto`.
- Travel times; the archive half; releasing `ARCHIVE_HELD_BACK`; the event day 2026-10-11.
- Committing any part of the view, or the cuts.
- Tuning a rule of `specs/raw-ping-view.md` so that a check passes: a failed check is reported to the owner.

## Open questions

None. Settled by the owner, 2026-12-28, and logged as ADR-026: the thinned-archive check is the bar and check 6 is reported, and waits at extrapolation-dependent stops are published with a flag.
