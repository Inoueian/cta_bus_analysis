# Spec: Run-level reader: one source per route and service date

Status: done (implemented 2026-11-30 on branch `claude/optimistic-fermi-mgba5l`; notes at the end)
Owner: Satoru  ·  Date: 2026-11-19. Revised 2026-11-29 after four reviews: DuckDB dtypes, `union_by_name` and hive
detection, the 2026-09-28 handoff, the October hole, empty results, `columns=`, `None` dtype, sort keys. Ready
2026-11-30 (owner asked for it): `/spec` review checklist passes; one gap fixed, the QA table's grain.  ·  TODO item: Phase 1, Next — "Run-level reader: one source per route and service date ([ADR-011](DECISIONS.md)): `cta.calendar.primary_source` picks the first of archive, raw CSVs, Mansueto parquet whose declared coverage holds the date (owner, 2026-11-19: the archive wins wherever it exists), and `cta.views.read_run_level` reads `data/route_run_level/` keeping only that source, so the 25 days the archive and the raw CSVs share (2026-09-28 to 2026-10-27 less five missing raw days) do not hold every bus twice; it also defines `STOP_KEY`. Hand-built tests only. Until the archive half below lands, the raw-CSV rows of those 25 days leave as `primary_source_absent`, so the reader has no data from 2026-09-28 to 2026-10-27 (ADR-011 point 2: not filled from another source; owner kept the hole 2026-11-29, `specs/run-level-reader.md` Method 2)."
Tags: `kind:spec source:archive source:mansueto stage:view topic:calendar topic:dedup`

## Question

Analyses of routes 8, 65 and 66 read run-level views from up to three sources whose coverage overlaps: the archive and
the raw CSVs both cover 25 days, 2026-09-28 to 2026-10-27 less the five raw days missing. Reading the source folders
together puts every bus in twice on those days: headways about halve and run counts double. The owner decided on
2026-11-19 that the archive wins wherever it covers a date (60 s fixes against 300 s; ADR-009 already makes it the
primary source), so which source to read on a date is a calendar fact. This spec puts that fact in `cta/calendar.py`,
gives analyses one reader that applies it, and names the stop key the wait-time spec groups by (ADR-011).

## Inputs

| Input | Where | Schema / keys | Notes |
|---|---|---|---|
| Run-level views on disk | `data/route_run_level/source=<s>/**/*.parquet` (`scripts/route_run_level.py`: `source=mansueto/pid=<pid>/year=<YYYY>.parquet`, `source=mansueto_raw/<day>.parquet`; the archive half sets its own layout under `source=archive/`) | `cta.views.RUN_LEVEL_COLUMNS` | per-source views keep overlap days for the cross-source checks |
| Declared coverage | `cta.calendar._window` / `_coverage_reason` (`specs/calendar-module.md`) | first day, last day, missing days per source | the archive's last day and whole-day gaps need its index; scripts pass a pinned manifest's index once one exists (playbook "Archive days do not expire; the archive itself might"). `None` leaves the archive open-ended, so it differs from an index on a whole-day gap (none: 52 of 52 bus days, 2026-09-28 to 2026-11-18, `docs/2026-11-20-archive-retention.md`) and on days after the index's last day (`no_declared_source`: that is the pin) |

## Outputs

| Output | Path / function | Schema | Grain |
|---|---|---|---|
| Priority | `cta.calendar.SOURCE_PRIORITY = (SOURCE_ARCHIVE, SOURCE_MANSUETO_RAW, SOURCE_MANSUETO)` | tuple of str | — |
| Primary source | `cta.calendar.primary_source(service_dates, *, index=None) -> Series` | dtype `object` (a `str` Series turns `None` into NaN under pandas 3; `cta.calendar.source_coverage` does the same), the input's index, `None` where no source's declared coverage holds the date | one per input date |
| Rule on a frame | `cta.views.one_source_per_day(view, *, index=None) -> (DataFrame, DataFrame)` | `RUN_LEVEL_COLUMNS` and dtypes unchanged, order kept. QA: `cta.views.READER_QA_COLUMNS = ["route"] + cta.qa.QA_COLUMNS`, one stage `READER_STAGE = "primary_source"`, reasons `REASON_NOT_PRIMARY_SOURCE`, `REASON_PRIMARY_SOURCE_ABSENT`, `REASON_NO_DECLARED_SOURCE` (values as in Method 2) | frame: one row per kept (run, stop), index labels kept; QA: one row per route, stage and reason (one `None` reason row for a route that lost nothing, as `cta.qa.qa_rows`) |
| Reader | `cta.views.read_run_level(root, *, routes=None, start=None, end=None, columns=None, index=None) -> (DataFrame, DataFrame)` | as `one_source_per_day`, restricted to `columns` (a subset of `RUN_LEVEL_COLUMNS`, kept in that order; `None` is all), `arrival_time` tz-aware UTC, sorted by `service_date`, `pattern_id`, `run_id`, `stop_sequence_index` with the index reset, as each adapter sorts its view. `start`/`end` are ISO date strings, as `service_date` is | as above |
| Stop key | `cta.views.STOP_KEY = ["route", "direction", "stop_id"]` | — | ADR-011's definition of the stop-level view |
| Docs | `cta/__init__.py` `views` and `calendar` lines; the `cta/calendar.py` docstring's "Rows are flagged, never dropped, by the views" names the reader as the exception (README "Data Model" and CLAUDE.md already state ADR-011) | — | — |

## Method

Prior art to copy: `cta/calendar.py` `coverage_days` (declared coverage per date, with a QA stage);
`cta/views.py` `mansueto_view_from_trips` (a view and a per-key QA table out); `tests/test_calendar.py`
`test_archive_coverage_from_index` (a hand-built index).

1. `primary_source`: the first source in `SOURCE_PRIORITY` whose `_coverage_reason(source, date, index)` is empty,
   from declared coverage, not what happens to be loaded: Mansueto parquet through 2026-07-27; none 2026-07-28 to
   2026-08-12; raw CSVs 2026-08-13 to 2026-09-27; the archive from 2026-09-28 (with an index, through its last day; a
   whole-day archive gap falls back to the raw CSVs where they cover it).
2. `one_source_per_day` keeps a row when its `source` is the primary source of its `service_date`. A dropped row
   gets one reason: `no_declared_source` (no source covers the date; such rows also carry `coverage_gap`);
   `primary_source_absent` (the primary source has no rows for that route and date, so an ingestion hole shows
   instead of being filled); otherwise `not_primary_source`, which means another source is primary for that service
   date, not that a copy of the row was kept (step 6). Reasons sum to `rows_in − rows_out` per route. Until the
   archive half lands, the raw rows of the 25 overlap days (25 of 71 raw days, 1,294,336 of 3,631,433 rows; measured
   2026-12-08, `docs/2026-12-08-routes-8-65-66-waits.md`)
   leave as `primary_source_absent`: no data from 2026-09-28 to 2026-10-27 (owner kept the hole, 2026-11-29).
3. `read_run_level` reads `root/source=*/**/*.parquet` with DuckDB (CLAUDE.md: over ~1M rows) on a connection
   (playbook "DuckDB 2 relations have no fetchone()") with `union_by_name=true` (by default each column takes the
   first file's type, and `source=archive/` sorts first) and `hive_partitioning=false` (a one-source root otherwise
   returns a `pid` column), selecting `RUN_LEVEL_COLUMNS` by name. It pushes `routes` and `start`/`end` (inclusive)
   into the scan, joins a (service_date → primary source) table from `primary_source` over the dates present, sorts,
   then projects to `columns` (`route`, `service_date` and `source` are still scanned; an unknown column raises
   `ValueError`). A root with no parquet file raises `FileNotFoundError` (assumed: a mistyped root must not read as
   empty); a result with no rows (a window inside the October hole, or filters matching nothing) is
   `_empty_run_level()` with its QA table, counted or typed empty. `columns` serves whole-history consumers: the
   windowed Mansueto view is 69,673,421 rows (`docs/2026-11-28-routes-8-65-66-stop-validity-qa.md`). After `.df()`,
   `arrival_time` goes through `pd.to_datetime(..., utc=True)` and each column takes the dtype `pd.concat` of
   `pd.read_parquet` gives (playbook "DuckDB returns tz-aware view timestamps as naive";
   `docs/2026-11-29-duckdb-timestamp-units.md`). Its QA equals `one_source_per_day` on the same rows.
4. `STOP_KEY` pools every pattern of a route and direction at a stop, each arrival keeping its `pattern_id`; a stop
   in both directions is two keys, a stop on two routes one key per route (ADR-011). Nothing here groups by it.
5. Archive `known_gaps` days stay with the archive (owner, 2026-11-18): the afternoons lost 2026-10-12 to 2026-10-17
   stay empty; `calendar_flag` carries `known_gap_day`, and consumers must not take a headway across a gap.
6. Handoff days lose the after-midnight arrivals of trips that started the evening before (owner accepted,
   2026-11-29; size unmeasured; stitching is the Later item "Service date of late-evening Mansueto runs"). The raw
   CSVs date a row by calendar day and split runs at midnight (playbook "Mansueto raw day files are calendar days,
   not service days"); the archive uses `sched_start_date` (`cta/archive.py` `clean_fixes`). On 2026-09-28 the
   archive files those arrivals under 2026-09-27 (raw primary) and the raw CSVs under 2026-09-28 (archive primary):
   both leave as `not_primary_source`. Likewise after any whole-day archive gap that falls back to raw (none today).

## Thresholds and exclusions

| Name | Value | Evidence | Sensitivity if changed |
|---|---|---|---|
| `SOURCE_PRIORITY` | `("archive", "mansueto_raw", "mansueto")` | ADR-009: the archive is primary, the raw CSVs fill the hole; 60 s fixes against 300 s; owner 2026-11-19 | swapping the first two changes the 25 overlap days only |

New exclusions: `not_primary_source`, `primary_source_absent`, `no_declared_source` (Rule 2; this spec and its QA table).

## Fixtures

None new: hand-built frames and parquet files written under `tmp_path`; a hand-built archive index as in
`tests/test_calendar.py`. Real overlap days arrive with the archive half of the run-level view. The reader adds no
case to `cta/qa_baseline.py`, and `tests/fixtures/qa_baseline.csv` stays unchanged until a committed overlap day exists.

## Acceptance tests

`tests/test_run_level_reader.py`.

- [ ] `test_primary_source_dates`: without an index, 2026-07-27 → `mansueto`; 2026-07-28 and 2026-08-12 → None;
      2026-08-13 and 2026-09-27 → `mansueto_raw`; 2026-09-28, 2026-09-30 (raw file missing) and 2026-11-13 →
      `archive`. With a hand-built index listing 2026-09-28 to 2026-11-12 except 2026-10-02 and 2026-10-05:
      2026-10-05 → `mansueto_raw`; 2026-10-02 (an archive gap on a raw-missing day) and 2026-11-13 → None. The Series
      has dtype `object`, keeps the input's index, and holds `None` (`is None`), not NaN.
- [ ] `test_one_source_per_day_hand_built_qa`: rows (columns exactly `RUN_LEVEL_COLUMNS`) for 2026-10-01 from `archive`
      and `mansueto_raw` on route `r1` → the raw rows are `not_primary_source`; `mansueto_raw` only on route `r2` that
      day → `primary_source_absent`; `mansueto_raw` on 2026-09-20 → kept; `mansueto` on 2026-07-28 →
      `no_declared_source`. The output never holds two sources for one (`route`, `service_date`); dtypes unchanged, a
      `mansueto` row's NaN `bracket_gap_s` still NaN; reasons sum to `rows_in − rows_out` per route.
- [ ] `test_read_run_level_layout`: under `tmp_path`, files in the script's layout for `mansueto` (one pid, one year),
      `mansueto_raw` (two days) and `archive` (one day overlapping a raw day; `source=archive/<day>.parquet` is an
      assumed layout), the `mansueto` file storing `arrival_time` as `timestamp[ns, tz=UTC]` and the others as
      `timestamp[us, tz=UTC]`: `read_run_level` equals `one_source_per_day` on the files concatenated with
      `pd.read_parquet` and sorted by the four keys with the index reset, frame (`assert_frame_equal`, dtypes checked,
      so a naive or session-zone `arrival_time` fails) and QA table; `routes` and `start`/`end` filter; `columns=["route",
      "arrival_time"]` returns those two columns on the same rows; an unknown column raises `ValueError`; the files are
      unchanged.
- [ ] `test_read_run_level_edges`: a root holding only `source=mansueto/pid=<pid>/year=<YYYY>.parquet` returns exactly
      `RUN_LEVEL_COLUMNS` (no `pid`); a root with one `mansueto_raw` file for 2026-10-01 and no archive file, read for
      that day, returns zero rows with `_empty_run_level()`'s columns and dtypes and a QA table whose
      `primary_source_absent` count is the file's row count; filters matching nothing return the same empty frame and a
      typed empty QA table (`READER_QA_COLUMNS`, int64 counts); a root with no parquet file raises `FileNotFoundError`.
- [ ] `test_stop_key`: `STOP_KEY == ["route", "direction", "stop_id"]`; on a hand-built frame, grouping by it gives one
      key for a stop served by two patterns of a direction and two keys for a stop served by two routes.

## Out of scope

- The stop windows (`specs/mansueto-stop-validity.md`); building or changing any run-level view.
- Preferring the raw CSVs on archive `known_gaps` days; per-route source choice; any source other than the three.
- Waits, headways, gap handling across `known_gaps` (the wait-time spec).
- A stored combined or stop-sorted table (ADR-011: only as a cache, when a consumer measures the need).

## Open questions

None. ADR-011 was accepted on 2026-11-19; on 2026-11-29 the owner accepted the 2026-09-28 handoff loss (Method 6)
and kept the October hole until the archive half lands (Method 2). Assumed, not objected to: a root with no parquet
file raises `FileNotFoundError` (Method 3).

## Implementation notes (2026-11-30)

- Where the spec was silent: `routes=[]` matches nothing and a bare string is one route; `columns=[]`, an unknown column and a
  malformed `start` or `end` raise `ValueError`; a null `route`, `service_date` or `source` raises `ValueError` (the QA would
  count fewer rows than were read); `primary_source` gives `None` for a null date and takes a Series or any list of dates.
- The files are listed with `Path.glob("source=*/**/*.parquet")` and passed to DuckDB as a list, so the `FileNotFoundError`
  check does not depend on DuckDB's own error. `one_source_per_day` and the reader share `_label_groups`, so their QA tables
  agree by construction; the reader scans twice (counts, then the kept rows) and never holds the dropped sources' rows.
- `hive_partitioning=false` is a guard no test can see: the reader selects `RUN_LEVEL_COLUMNS` by name, so a `pid` column
  cannot reach the output either way (probed: without it a one-source `SELECT *` does return `pid`). Dropping `union_by_name`,
  the UTC normalisation, the sort or the reason split fails `test_read_run_level_layout` or its neighbours.
- `_empty_run_level()` stores strings as `object` and `arrival_time` as `datetime64[s, UTC]`, unlike a non-empty read under
  pandas 3 (`str`, `datetime64[ns, UTC]`); the spec asks for it as it is. Measured: `pd.concat` of an empty read with a
  non-empty one turns the string columns from `str` into `object` and leaves `arrival_time` at `datetime64[ns, UTC]`;
  `.dt` and `.str` still work, so no action.
- First run on real data 2026-12-08 (`docs/2026-12-08-routes-8-65-66-waits.md`): the rebuilt `data/route_run_level/`,
  one call per route and calendar year, 73,304,854 rows in, 72,010,518 out, 1,294,336 `primary_source_absent` (route 8
  509,897; 65 257,354; 66 527,085) against the estimate of about 1.3M; the whole-root `count(*)` equals the summed
  `rows_in`, and the 15 calls took 0.2 min. The scale check before it was 2.1M synthetic rows.
