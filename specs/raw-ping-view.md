# Spec: Run-level view of whole service days from raw pings

Status: done (2026-12-28, branch `claude/project-thread-b862tn`)
Owner: Satoru  ·  Date: 2026-12-27  ·  TODO item: Phase 1, Next — "Raw-ping view of whole service days"
Tags: `kind:spec source:mansueto source:gtfs stage:impute stage:view`

First of two specs for the raw-ping rebuild; `specs/raw-ping-rebuild.md` runs this view over the history and hands it to the waits.

## Question

When did each route 8, 65 or 66 bus reach each stop of its route, from the first stop to the last, on any day since July 2024? The raw pings answer it
between a trip's first and last ping only, which makes waits at the first three and last three stops read 3 to 5 minutes long. They also cut every trip at midnight, and
some days show buses crossing a closed street without a report. This view fills the ends by a checked rule and labels them, keeps trips whole, and drops what no ping supports.
The rules are ADR-025. Now, because Phase 1 reads its history from the raw pings (ADR-023) and the dated stop lists it needs landed on 2026-12-27.

## Inputs

| Input | Where | Schema / keys | Notes |
|---|---|---|---|
| Raw day CSV of the day and of the next day | `csv_dir`, found by `cta.mansueto_raw.day_file`, read by `cta.mansueto_raw.read_day` | `cta.mansueto_raw.POSITION_COLUMNS` | each file is a calendar day; `tmstmp` is cut to the minute |
| Dated stop table | `cta.gtfs.load_pattern_stops()`, looked up with `cta.gtfs.pattern_stops_on` | `cta.gtfs.PATTERN_STOP_TABLE_COLUMNS` | 2024-07-08 to 2026-12-25, 48 pids, retired ones included |
| Runs to drop whole | `cta.stop_validity.load_dropped_runs()` | `DROPPED_RUN_COLUMNS` | one run (ADR-015 point 2) |

## Outputs

| Output | Path / function | Schema | Grain |
|---|---|---|---|
| Stages | new module `cta/raw_service_day.py`: `read_positions(con, day, routes, csv_dir)`, `clean_fixes(con, day, positions, stop_table, dropped_runs)`, `extrapolate_ends(con, day, fixes, arrivals, pattern_stops)`, `drop_unreported(con, day, fixes, arrivals, pattern_stops)` | `read_positions`: `POSITION_COLUMNS`; `clean_fixes`: `cta.archive.CLEAN_FIX_COLUMNS`; `extrapolate_ends`: `cta.archive.ARRIVAL_COLUMNS`, the added arrivals only; `drop_unreported`: (the arrivals it keeps, `ARRIVAL_COLUMNS`; the sections below). Each records its QA stage on `con` | positions: one per CSV row; fixes: one per (run, time); arrivals: one per (run, stop) |
| **View** | `cta.views.run_level_from_raw_service_days(days, routes, *, csv_dir, stop_table=None) -> (view, qa, sections)`; `stop_table=None` loads the committed table | `cta.views.RUN_LEVEL_COLUMNS` with the dtypes of `run_level_from_mansueto_raw`, also when no row is left; `source` is `"mansueto_raw"`; `run_id` is `<vid>-<pid>-<origtatripno>-<service day>`; `service_date` is the service day; `bracket_gap_s` is NaN on an extrapolated arrival and on no other; `stop_sequence_index` is the dated table's `stop_rank`; sorted as that view | one row per (run, stop) |
| Unreported sections | third value of the view | `service_date`, `route`, `pattern_id`: `str`; `from_ft`, `to_ft`: `float64`; `runs`, `stops`: `int64` (runs that crossed it; stops of the pattern dropped), the same with no section; ordered by `service_date`, `pattern_id`, `from_ft` | one row per (day, pid, section) |
| QA | second value of the view | `cta.views.MANSUETO_RAW_QA_COLUMNS` (`day` + `cta.qa.QA_COLUMNS`) | every day passed in gets every stage, 0 in and 0 out when nothing reaches it; within a stage one row per reason that dropped something, or one with `reason` missing and `count` 0 (`cta.qa.qa_rows`); ordered by day as passed, then stage `read`, `clean`, `pairs`, `impute`, `extrapolate`, `unreported` |
| Label | `cta.views.is_extrapolated(view) -> Series` | `bool`, the view's index | one per row; True where `source` is `"mansueto_raw"` and `bracket_gap_s` is NaN |
| Extrapolated share | `cta.views.extrapolated_share(view) -> DataFrame` | `STOP_KEY` (`str`), `arrivals`, `extrapolated`: `int64`; `share`: `float64`; `extrapolation_dependent`: `bool`; ordered by `STOP_KEY` | one row per stop key in the view |
| Fixture builder | `scripts/build_mansueto_raw_fixtures.py`: a list of cuts, each with its day, route list, optional `tmstmp` bound and manifest name; the Michigan cut stays the default and byte-identical | — | — |
| QA baseline | `cta.qa_baseline.FIXTURE_CASES["raw_service_day_2025_11_14"]`, key = day, recorded with `/qa` | — | — |
| Docs | `cta/__init__.py` (module list and the `views` line); `cta/views.py` docstring (three sources, "dense getpatterns `stop_rank`"); `docs/playbook.md`: "Raw pings give no arrival before a trip's first ping or after its last" ("nothing in `cta/` adds them yet"), "Mansueto raw day files are calendar days, not service days" (name this view, which stitches the files and keeps the 23:59 rows), "`bracket_gap_s` NaN means unknown, not zero" (add this source's meaning), "Bus Tracker stops reporting buses that are off their pattern" (name `drop_unreported`), "Live `getpatterns` no longer fits …" ("though the views do not read it until the raw-ping rebuild") | — | — |

## Method

Prior art to copy: `notebooks/raw_ping_view_prototype.ipynb` section 0 (the whole view, once); `cta/views.py` `run_level_from_mansueto_raw_with_qa`
(assembly); `cta/mansueto_raw.py` `clean_fixes` (reasons in order, `archive._record_qa`); `tests/test_views_mansueto_raw.py`.

The view passes `cta.stop_validity.load_dropped_runs()` to `clean_fixes`. The existing `run_level_from_mansueto_raw`, its run key and its tests stay as they are: the Michigan work reads other routes, for which there is no dated table.
Each day uses its own `cta.mansueto_raw.open_db()` connection.

1. **Read the day's file and the next day's.** Keep the rows of `routes`. A missing file for the day raises
   `FileNotFoundError`. A missing file for the next day is allowed: the day then ends with its own file's last poll, near 23:55 (5 days: 2026-07-27, 09-29, 10-01, 10-15 and 10-27).
   Stage `read`: rows of both files in, rows of the routes out (`other_route`).
2. **Drop fixes that cannot be placed**, in this order: a null vehicle, pid, trip, `tmstmp` or `pdist` (`null_run_key_or_pdist`); a time in the hour the clocks go
   back (`dst_ambiguous_time`). Read no meaning into `data_date` and drop nothing for it: the rows a file holds from the evening before are each bus's 23:59 poll,
   absent from that day's own file (9,941 rows over 821 files, 4 of them repeated there; `docs/2026-12-27-raw-ping-view-prototype.md`). Steps 2 and 3 are stage `clean`, reasons in the order given. With no fix left, return `CLEAN_FIX_COLUMNS` with their usual dtypes (`vehicle_ts` UTC, `pdist`, `lat`, `lon` float): `fix_pairs` fails on an untyped empty frame.
3. **Give each fix a service day.** Within one (vehicle, pid, trip), in time order, fixes no more than `MAX_RAW_BRACKET_GAP_S` apart form a chain. The whole
   chain takes `cta.gtfs.service_day` of its first fix. Then drop, in this order: fixes of another service day (`other_service_day`); a pid with no pattern in force that day
   (`no_pattern_on_day`); a second fix of a run at the same time, keeping the smallest `pdist` (`duplicate_fix`); and runs on the ADR-015 list (`run_unobserved`), matched on route, pid,
   vehicle and service day, with the Chicago clock time of the run's first fix inside the listed bounds, ends included.
4. **Pair and impute** with `cta.mansueto_raw.fix_pairs` and `cta.archive.impute_arrivals`, both unchanged, on the stops of `pattern_stops_on(stop_table, day)`.
5. **Extrapolate the ends of each run that has at least one arrival from step 4.** "Fix" here means the run's fixes from step 3 in time order, those whose pairs step 4 dropped included. The candidates are the stops before the first fix's `pdist`, and the stops at or
   past the last fix's `pdist`. A candidate's time is the first fix's time minus, or the last fix's time plus, its distance from that fix times the run's pace.
   The pace at the start is seconds per foot from the first fix to the earliest fix at least `PACE_SPAN_FT` farther along; at the end, from the latest fix at least that far back to the last fix.
   With no such fix it is `DEFAULT_PACE_MPH`. Drop, in this order: a stop that already has an arrival of the run (`already_arrived`); a stop more than `MAX_EXTRAPOLATION_S`
   from the fix (`over_max_extrapolation`). Set `bracket_gap_s` to NaN. Stage `extrapolate`: candidates in, added arrivals out.
6. **Drop arrivals in unreported sections.** On each pid, sort the day's fixes by `pdist`. A section is two neighbours at least `MIN_SECTION_FT` apart that at least
   `MIN_CROSSING_RUNS` pairs of consecutive fixes of one run span, whatever the time between them. A stop of that pattern more than
   `cta.stop_validity.MAX_STOP_PING_DISTANCE_FT` from both ends is unreported: drop that day's arrivals at its (route, direction, stop) from every pattern, extrapolated ones too
   (`unreported_section`). Every section goes in the sections output, also one with no stop. Stage `unreported`: the arrivals of steps 4 and 5 in, the view's rows out.
7. **Assemble the view.** Columns and order as Outputs; `calendar_flag` from `cta.calendar.calendar_flag(..., source="mansueto_raw")`. Until `specs/raw-ping-rebuild.md` lands, dates before
   2026-08-13 carry `coverage_gap`. All 821 days in one process may take up to 20 minutes from files that hold only the three routes; `/implement` measures and reports it.
8. **Flag stops from the view itself.** `extrapolated_share` counts arrivals and extrapolated arrivals per stop key. `extrapolation_dependent` is True when the share is over
   `MAX_EXTRAPOLATED_SHARE` (ADR-023 point 3).

## Thresholds and exclusions

Evidence is `docs/2026-12-27-raw-ping-view-prototype.md` unless another source is named.

| Name | Value | Evidence (first sentence: the constant's one-line comment) | Sensitivity if changed |
|---|---|---|---|
| `MAX_RAW_BRACKET_GAP_S` | 660 s (existing) | One missed poll is bridged, two are not. Owner, 2026-11-10; here it also joins fixes into one run | larger joins two trips of a reused trip id |
| `MAX_EXTRAPOLATION_S` | 300 s | One poll: of arrivals extrapolated by 240 to 300 s, half exist in 30 s data; past that, a third. The cap keeps 95% served at the start, 92% at the end (an arrival in the 30 s data, or within 1,000 ft of one of its pings) | 600 s adds arrivals of which most never happened; 0 leaves end-stop waits 3 to 5 min long |
| `PACE_SPAN_FT` | 5,280 | A mile of the run's own fixes gives the pace, long enough to span two polls. The run's own pace beats one constant: median error 56 s against 64 to 70 s before the first ping, with no cap | not measured for other spans |
| `DEFAULT_PACE_MPH` | 8 | For a run with no fix a mile away: about the median run's speed (8.6 mph over first to last fix, runs over a mile, 2025-11-14). Not fitted further | 1% to 3% of runs span under a mile (3 days checked, 2026-12-27) |
| `MIN_SECTION_FT` | 1,500 | The shortest ping-free stretch at which hits on ordinary days level off: 305, 83, 55, 42 and 30 pattern-days outside the known periods at 1,200, 1,350, 1,500, 1,750 and 2,000 ft. It finds 28 of route 8's 29 known days | 1,500 to 2,000 ft are all defensible; under 1,350 ft adds hundreds of ordinary pattern-days |
| `MIN_CROSSING_RUNS` | 40 | Enough crossings with no ping inside that luck is ruled out (at most about 1 in 6,000 for a section, if pings fall evenly along the ground). The result hardly depends on it: 30, 40 and 50 give the same known days and 57, 55 and 50 others | a closure on a pattern with fewer than 40 trips a day is missed |
| `MAX_STOP_PING_DISTANCE_FT` | 328 (existing) | A stop within 100 m of a ping was observed. ADR-015 point 1 | — |
| `MAX_EXTRAPOLATED_SHARE` | 0.05 | ADR-023 point 3: under 95% of runs observed between pings. Over the daytime arrivals of 20 days it flags 70 of the main patterns' 498 stops, 9 to 14 per direction, all among the 134 flagged against the parquets | 0.10 flags fewer; not measured |

## Fixtures

| Fixture | Built from (public file) | Cut | Rows / bytes | Builder |
|---|---|---|---|---|
| `tests/fixtures/mansueto_raw_2025-11-14_routes8_65_66.csv.gz` | `full_day_data/2025-11-14.csv` (43,962,329 bytes, Last-Modified 2025-11-16T10:04:14Z, 212,342 rows) | header and every line with `rt` 8, 65 or 66, verbatim, in source order; gzip `mtime=0`, no file name | 10,704 rows; 324,190 bytes | `scripts/build_mansueto_raw_fixtures.py`, extended to a list of cuts; the Michigan cut and its manifest stay byte-identical |
| `tests/fixtures/mansueto_raw_2025-11-15_routes8_65_66.csv.gz` | `full_day_data/2025-11-15.csv` (32,121,274 bytes, Last-Modified 2025-11-17T10:04:19Z, 155,842 rows) | the same, with `tmstmp` before `20251115 06:00` (so the 19 rows of 2025-11-14 23:59 stay) | 631 rows; 20,274 bytes | the same |
| `tests/fixtures/mansueto_raw_service_day.manifest.json` | new, same shape as `mansueto_raw.manifest.json`, for these two files only: `test_calendar.py` counts the days in the existing one (`files` 1), which stays as it is | — | — | the same |
| `notebooks/routes_8_65_66_pattern_stops.csv.gz` | existing | | | |

Built 2026-12-28 by `scripts/build_mansueto_raw_fixtures.py --cut service_day`: 10,704 rows, 324,190 bytes, SHA-256 `9d55e5d3…`; 631 rows, 20,274 bytes, `45b3444a…`; both HEADs as recorded above, and a second build gave the same bytes.

Two day files because a service day needs both. 2025-11-14 (a Friday) has route 8 unreported around the Halsted closure and route 66 west unreported near the Chicago Avenue bridge.
Every unmarked number below comes from code other than the implementation: the fixture numbers from section 4 of `notebooks/raw_ping_view_prototype.ipynb`, the hand-built ones from
a scratch run of the same prototype on those inputs, checked by hand from Method.

## Acceptance tests

`tests/test_raw_service_day.py`. No network, nothing under `data/`. No existing assertion moves.

Hand-built defaults: day files written under `tmp_path`; `routes=["8"]`; service day 2025-11-14 (a Friday); every fix route `8`, pid `9368`, vehicle `100`, trip `1`, `data_date` the file's
day, `lat` 41.8 + `pdist` / 364,000, `lon` -87.6 (so the ground distance agrees with `pdist`); the committed dropped-run list, which names no default run; a stop table with `9368` Southbound, 2025-11-01 to 2025-11-30, stops `S0` to
`S6` at 0, 1,000, 2,500, 6,000, 9,000, 12,000 and 15,000 ft; a next-day file with a header and no rows. The default run has fixes at 10:00, 10:05 and 10:10 at 1,500, 6,500 and 12,500 ft. Times are Chicago, ± 0.1 s. A case names only what differs, and a time with no date is on the file's day.

- [ ] `test_service_day_of_runs` (hand-built):
  - fixes at 23:50 and 23:55 in the day's file and 00:00 in the next → one run `100-9368-1-2025-11-14`, `service_date` 2025-11-14, seven arrivals, `S5` at 23:59:35, `S6` on 11-15 at 00:02:05. *Pins:* Method 1, 3. *Catches:* cutting at midnight; `data_date` in the key.
  - the 00:00 fix replaced by one at 2025-11-14 23:59 in the next day's file, `data_date` 2025-11-14 → the same run; `S4` 23:56:40 and `S5` 23:58:40 with `bracket_gap_s` 240, `S6` on 11-15 at 00:00:40, extrapolated (`bracket_gap_s` NaN). *Pins:* Method 2. *Catches:* dropping a row by `data_date` or by the file it sits in.
  - fixes at 03:55, 04:00 and 04:05 → none in 2025-11-14's view. *Pins:* Method 3. *Catches:* splitting a run that crosses 04:00.
  - fixes at 03:50 and 03:55, then 04:06 and 04:11 (a 660 s gap), at 1,500, 3,000, 6,500 and 12,500 ft → none in 2025-11-14's view; with the last two at 04:07 and 04:12 → six arrivals (`S0` is over the cap), `other_service_day` 2. *Pins:* Method 3's chain at `MAX_RAW_BRACKET_GAP_S`. *Catches:* `<` for `<=`; one service day per trip id.
- [ ] `test_clean_exclusions` (hand-built, one fix added to the default run in each case):
  - in turn: a null trip; vehicle `777` at 2025-11-13 23:59, `data_date` 2025-11-13; a second fix at 10:05 at 7,000 ft; a fix of pid `9999` → one row counted under `null_run_key_or_pdist`, `other_service_day`, `duplicate_fix`, `no_pattern_on_day`; the arrivals are the default run's. *Pins:* Method 2, 3. *Catches:* keeping the larger `pdist`.
  - service day 2025-11-02, the default run at 10:00, and a fix at 01:30 → `dst_ambiguous_time` 1. *Pins:* Method 2.
  - route 8, pid `9368`, vehicle `1286`, service day 2025-11-24 (the committed list's one run): the default run starting 18:19 → no row, `run_unobserved` 3; starting 18:14 → seven arrivals. *Pins:* Method 3. *Catches:* dropping every trip of that bus.
- [ ] `test_extrapolate_ends` (hand-built):
  - the default run → `S0` 09:58:38.2, `S1` 09:59:32.7, `S2` 10:01:00, `S3` 10:04:30, `S4` 10:07:05, `S5` 10:09:35, `S6` 10:12:05; `bracket_gap_s` 300 on `S2` to `S5`, NaN on the other three. *Pins:* Method 5, `PACE_SPAN_FT`. *Catches:* the pace of the nearest pair (5,000 ft away, too near); one pace for both ends.
  - fixes at 10:00 and 10:05 at 1,500 and 4,500 ft → `S0` 09:57:52.2, `S1` 09:59:17.4, `S2` 10:01:40, `S3` 10:07:07.8, no `S4` to `S6` (`over_max_extrapolation` 3). *Pins:* Method 5, `DEFAULT_PACE_MPH`, `MAX_EXTRAPOLATION_S`.
  - the default run with `S6` at 18,500 ft and `S7` at 18,520 → `S6` at 10:15:00 (300 s), no `S7`. *Pins:* `MAX_EXTRAPOLATION_S`. *Catches:* `>=` for `>`.
  - the last fix at 12,000 ft → `S5` at 10:10:00, NaN. *Pins:* Method 5. *Catches:* losing a stop exactly at the last fix, which step 4 leaves out.
  - fixes at 10:00, 10:05, 10:10, 10:15 at 1,500, 800, 6,500, 12,500 ft → one `S1`, at 10:05:10.5 with `bracket_gap_s` 300; `already_arrived` 1. *Pins:* Method 5. *Catches:* two arrivals of a run at a stop.
  - one fix → no row; `extrapolate` 0 in, 0 out. *Pins:* Method 5's condition.
- [ ] `test_unreported_sections` (hand-built; instead of the default run, `n` runs, vehicles 200 up, with fixes at 10:00 at 2,000 ft and 10:10 at 8,000 ft; and two runs that fill the rest: vehicle 901, trip `9`,
  0, 1,000 and 2,000 ft at 10:00, 10:01 and 10:02; vehicle 902, trip `9`, every 1,000 ft from 8,000 to 15,000 ft, a minute apart from 11:00):
  - `n` = 40 → 125 rows: 41 at each of `S0`, `S1` and `S4`, one at `S5` and `S6`, none at `S2` or `S3`; `unreported_section` 82; one section, 2,000 to 8,000 ft, 40 runs, 2 stops. *Pins:* Method 6. *Catches:* keeping an extrapolated arrival inside the section (vehicle 901's at `S2` and `S3`).
  - `n` = 39 → 202 rows, no section. *Pins:* `MIN_CROSSING_RUNS`.
  - `n` = 40, the second fix at 10:15 → the same section; `S2` and `S3` empty. *Pins:* Method 6. *Catches:* counting only pairs that passed the 660 s cap.
  - `n` = 40, the second fix at 3,500 ft and vehicle 902 from 3,500 ft (then 4,000, 5,000, … 15,000) → one section, `S2` empty; both at 3,499 ft → no section. *Pins:* `MIN_SECTION_FT`.
  - `n` = 40, stops at 0, 1,000, 2,328, 2,329, 7,671, 7,672 and 15,000 ft → only those at 2,329 and 7,671 ft are empty. *Pins:* `MAX_STOP_PING_DISTANCE_FT`.
  - `n` = 40; pids `9367` (Southbound) and `9376` (Northbound) also serve `S3`, at 3,000 ft of 6,000, each with one run passing it → `9367`'s arrival at `S3` is dropped, `9376`'s is kept. *Pins:* Method 6. *Catches:* dropping by pattern only, or by stop id alone.
- [ ] `test_extrapolated_share` (hand-built view rows, stop `S1`, source `mansueto_raw`):
  - 100 rows, 5 with `bracket_gap_s` NaN → share 0.05, `extrapolation_dependent` False; 6 → 0.06, True. *Pins:* Method 8, `MAX_EXTRAPOLATED_SHARE`.
  - 10 rows of source `mansueto`, all NaN → `is_extrapolated` all False. *Pins:* the label. *Catches:* reading the parquets' NaN as ours.
- [ ] `test_view_fixture_2025_11_14` (the two new fixtures, the committed stop table, routes 8, 65 and 66):
  - the view → 54,023 rows, 799 runs; 20,430, 9,927 and 23,666 rows on routes 8, 65 and 66; no (run, stop) twice; columns and dtypes as Outputs; sorted as `run_level_from_mansueto_raw`'s view; `service_date` 2025-11-14 on every row; `calendar_flag` equal to `cta.calendar.calendar_flag(view["service_date"], source="mansueto_raw")`, so the rebuild's new coverage moves no assertion. *Pins:* Method 1 to 7, Outputs.
  - 3,988 rows extrapolated; no other row over 660 s. *Pins:* Method 5.
  - 2,558 arrivals on 2025-11-15, the last at 04:47:20.9. *Pins:* Method 3. *Catches:* a calendar-day view.
  - 9 sections: 1 on `6665`, 5 on `9368`, 3 on `9376`; no row at Northbound `18402`, `2043`, `2045`, `6715`, `6716`, `741`, `742`, Southbound `15672`, `2028`, `2032`, `772`, or route 66 Westbound `18792`. *Pins:* Method 6.
- [ ] `test_view_missing_files` (hand-built):
  - no next-day file → the default run's seven rows. *Pins:* Method 1. *Catches:* skipping the last day before a hole.
  - no file for the day → `FileNotFoundError` naming it. *Pins:* Method 1.
- [ ] `test_view_qa` (the two new fixtures; also the `/qa` case):
  - rows in and out → `read` 11,335, 11,335; `clean` 11,335, 10,705; `pairs` 9,861, 9,629; `impute` 50,477, 50,477; `extrapolate` 6,946, 4,027; `unreported` 54,504, 54,023. *Pins:* Method 1 to 6.
  - reasons over 0 → `other_service_day` 619, `duplicate_fix` 11; `gap_over_max` 206, `backward_pdist` 19, `geometry_unsupported` 7; `already_arrived` 8, `over_max_extrapolation` 2,911; `unreported_section` 481; at every stage they sum to rows in minus rows out. *Pins:* Method 1 to 6.
  - hand-built: a day file of three route `9` rows, `routes=["8"]` → `read` 3 in, 0 out, `other_route` 3; every later stage one row, 0 in, 0 out, `reason` missing, `count` 0; an empty view and an empty sections frame with the Outputs columns. *Pins:* the QA grain in Outputs. *Catches:* leaving out a stage nothing reached; an untyped empty frame in `fix_pairs`.

## Out of scope

- Declaring coverage, fetching the history, and anything that reads the view (`specs/raw-ping-rebuild.md`).
- Filling gaps over 660 s inside a trip (measured: errors of 5 to 18 minutes, and waits move away from the truth), or adding the arrivals the parquets hold where the bus sent no ping.
- Changing `run_level_from_mansueto_raw`, `cta.mansueto_raw`'s stages, the archive or parquet adapters, or the ADR-003 columns.
- Correcting the truncated minute (owner, 2026-11-10), or choosing a departure time at a terminal.
- Routes other than 8, 65 and 66, and archive days, whose 30 s pings need no 300 s rule.
- Temporary event pids (TODO.md "Event days"): they have no stop list and leave as `no_pattern_on_day`.

## Open questions

None. Settled by the owner, 2026-12-28, and logged as ADR-025: the four rules (whole service days with each evening's 23:59 poll, ends extrapolated for up to 300 s, NaN as the label, unreported sections at 1,500 ft and 40 runs), and gaps over 660 s
inside a trip stay empty.
