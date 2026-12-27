# Spec: Dated pattern stop tables from the archived GTFS

Status: draft
Owner: Satoru  ·  Date: 2026-12-26  ·  TODO item: Phase 1, Next — "Dated pattern stop tables from the archived GTFS"
Tags: `kind:spec source:gtfs stage:fetch stage:clean topic:pattern-catalog`

## Question

Which stops did a route 8, 65 or 66 bus serve on a given day, and how far along its route was each? Every wait and travel time read from raw pings
rests on that answer, because an arrival is the moment a bus passed a stop's distance. Live `getpatterns` answers it for today only: route 8 left
Halsted in August 2025 and came back in December 2026 under the same pids, and five route 65 patterns are no longer served. ADR-023 point 2 takes the
stop lists from CTA's archived schedules instead. Now, because the raw-ping rebuild (TODO.md Phase 1, next item) cannot start without them.

## Inputs

| Input | Where | Schema / keys | Notes |
|---|---|---|---|
| Version list | `https://transit.land/api/v2/rest/feeds/f-dp3-cta/feed_versions` (paged by `meta.after`) | `sha1`, `fetched_at`, `earliest_calendar_date`, `latest_calendar_date` | metadata, no download quota; the proxy adds the key (Rule 5) |
| Feed version | `…/rest/feed_versions/<sha1>/download`, cached as `data/gtfs/feed_versions/<sha1>.zip` | `trips.txt`, `stop_times.txt`, `stops.txt`, `calendar.txt`, `calendar_dates.txt` | 45 to 100 MB; each request counts against 500 a month; 302 to a signed URL on `transitland.blob.core.windows.net` |
| Raw day CSVs | `cta.mansueto_raw.read_day` | `POSITION_COLUMNS` | for the ping check only |

Credit: anything built from this table names Transitland and links to `https://www.transit.land/terms` (ADR-013).

## Outputs

| Output | Path / function | Schema | Grain |
|---|---|---|---|
| Version list | `cta.gtfs.fetch_version_list() -> DataFrame` | `sha1`, `fetched_at`, `earliest_calendar_date`, `latest_calendar_date`: `str` (dates ISO) | one row per published version |
| Versions in force | `cta.gtfs.versions_in_force(versions, first_day, last_day) -> DataFrame` | `sha1`, `fetched_at`, `first_day`, `last_day`: `str`; ordered by `first_day` | one row per version applying to at least one day of the range |
| Cached zip | `cta.gtfs.fetch_version(sha1, dest_dir) -> Path` | `<sha1>.zip` | one per version |
| Patterns of a version | `cta.gtfs.read_version(path, sha1, routes) -> (patterns, qa)` | `sha1`, `route`, `pid`, `rtdir`, `shape_id`, `start`, `end` (ISO), `stpid`, `stpnm`: `str`; `seq`, `stop_rank`: `int64`; `lat`, `lon`, `pdist_ft`: `float64` | one row per (shape, stop) |
| **Pattern stop table** | `cta.gtfs.dated_pattern_stops(in_force, patterns) -> (table, qa)` | `PATTERN_STOP_TABLE_COLUMNS`: `route`, `pid`, `rtdir`, `valid_from`, `valid_to` (ISO, both inclusive), `stpid`, `stpnm`, `sha1`: `str`; `seq`, `stop_rank`: `int64`; `lat`, `lon`, `pdist_ft`: `float64`; ordered by `route`, `pid`, `valid_from`, `stop_rank` | one row per (pid, period, stop); a period is consecutive days with the same stops at the same distances |
| Stops on a day | `cta.gtfs.pattern_stops_on(table, service_date, pids=None) -> DataFrame` | `cta.bustracker.PATTERN_STOP_COLUMNS`, with the dtypes of `cta.bustracker.pattern_stops_table` | one row per (pid, stop) in force that day; replaces `pattern_stops_table` for a past date |
| Geometry changes | `cta.gtfs.geometry_changes(table) -> DataFrame` | `pid`, `first_day`: `str`; `old_ft`, `new_ft`: `float64` | one row per pid and change |
| Ping check | `cta.gtfs.check_pings(table, fixes) -> (exceptions, qa)` | `service_day`, `route`, `pid`, `reason`: `str`; `fixes`: `int64` | one row per (service day, route, pid, reason) with failing fixes |
| QA, build | second value of `read_version` and `dated_pattern_stops` | `["sha1"] + cta.qa.QA_COLUMNS` | every version passed in gets rows at every stage, 0 in and 0 out when nothing reaches it; ordered by stage as Method lists them, then version by `first_day` (`read_version` holds one version) |
| QA, pings | second value of `check_pings` | `["route"] + cta.qa.QA_COLUMNS` | every route in `fixes` gets rows at both stages; ordered by stage, then route |
| Committed table | `notebooks/routes_8_65_66_pattern_stops.csv.gz` (about 170 KB) and `notebooks/routes_8_65_66_pattern_stops.json`; `cta.gtfs.load_pattern_stops(path=None) -> DataFrame` | the table; the JSON holds the title, Transitland credit, `routes`, `first_day`, `last_day`, and `versions` (the in-force frame) | committed, so a fresh container needs no download |
| CLI | `scripts/pattern_stops.py` | `--fetch` (allow downloads; prints how many it will spend first), `--last-day`, `--out`, `--check-pings RAW_DIR` | writes the two files and prints the QA |
| Docs | `cta/__init__.py` (module list); CLAUDE.md Data sources, GTFS row (name `cta.gtfs`); README.md "This repository includes data from Transitland" (add the committed table); `docs/playbook.md`: "GTFS `arrival_time` runs past 24:00" ("nothing in `cta/` reads GTFS yet"), "Live `getpatterns` no longer fits …" (the tables "replace this"), "Transit.land feed downloads need archive access …" (Fix: point at `cta.gtfs.fetch_version`), "A GTFS shape id's prefix changes …" (Fix: `cta.gtfs.PID_SHAPE_MODULUS`), "Read the stop list a pattern had on a past date" ("Not yet in `cta/`"); TODO.md Phase 1, "Rebuild the Phase 1 view from raw pings" ("until the dated tables land") | — | — |
| ADR | `/adr`, once the owner accepts the text under Open questions | — | — |
| QA note | `docs/<date>-pattern-stop-tables-qa.md` (`/finding`): build QA, ping check over every cached raw day, time taken | — | — |

## Method

Prior art to copy: `notebooks/pattern_stop_tables_prototype.ipynb` sections 1 to 3 and 5; `fetch_version` in
`notebooks/gtfs_history_routes_8_66.ipynb` (signed URL, Range resume); `cta/mansueto_raw.py` `fetch_day` (cache and refuse); `cta/stop_validity.py`
`load_stop_validity` (committed data with a loader); `tests/test_mansueto_raw.py` `test_fetch_day_records_and_refuses`.

1. **Choose the versions.** Order by `earliest_calendar_date`, then `fetched_at`. Among versions with the same first calendar day keep the one fetched
   last. Each version applies from its first calendar day to the day before the next kept version's; the last one to its `latest_calendar_date`. Clip to
   the requested range and drop versions left with no day. Every published version is considered (note, "The 22 versions … were not enough").
2. **Fetch a version once.** Return `<sha1>.zip` when it exists. Otherwise request `/download` without following the redirect (one quota hit), read the
   signed URL into `<sha1>.zip.part`, resuming with Range requests up to `MAX_BLOB_ATTEMPTS`, and rename it only when its SHA-1 equals the version id.
   On a mismatch raise `ValueError` and delete the part file. Raise `RuntimeError` on any answer but a redirect, naming the status (playbook "Transit.land feed
   downloads need archive access …"). Never retry `/download` itself.
3. **Read one version's patterns.** Keep trips on `routes`. The pid is `shape_id % PID_SHAPE_MODULUS` as a string. A shape's stops are its trips'
   `stop_times` rows in `stop_sequence` order: `stop_id` is `stpid`, `shape_dist_traveled` is `pdist_ft`, `stop_sequence` is `seq`, and `stop_rank`
   counts from 0. Take distances from `stop_times.txt`, never `shapes.txt` (playbook "GTFS `shapes.txt` distances can run far past the last stop").
   `rtdir` is `RTDIR[direction]`. Names and positions come from the same version's `stops.txt`. Read no times.
4. **Date the shape.** `start` and `end` are the earliest `start_date` and latest `end_date` of its trips' services in `calendar.txt`. A pattern
   that runs on some weekdays only is in force on every day of the span.
5. **Refuse what the archive has never shown.** Raise `ValueError` naming version and shape for: two stop lists in one shape; a stop twice; distances
   that do not strictly increase; a direction not in `RTDIR`; a service absent from `calendar.txt`; a `calendar_dates.txt` addition outside the span.
   None occurs in 1,699 shapes, so each would mean the feed's shape changed.
6. **Build the table.** For each version take each shape's days inside both its span and the version's days in force. Raise `ValueError` naming pid and
   day if a pid has two shapes on one day. Join consecutive days of a pid into one period while stops and distances are equal, across versions too.
   `sha1`, names and positions come from the version holding the period's first day (ADR-013 point 3).
7. **Look up a day.** `pattern_stops_on` returns the rows with `valid_from <= service_date <= valid_to`, shaped as `pattern_stops_table` output so that
   `cta.archive.impute_arrivals` takes it unchanged. With `pids` given, raise `ValueError` naming any pid without a pattern that day.
8. **List the geometry changes.** One row where a pid's last stop moves by `GEOMETRY_TOLERANCE_FT` or more between one period and its next. The schedule's date
   stays the table's date: Bus Tracker measures `pdist` along the pattern in force, whichever street the bus is on. ADR-014's driving check is
   recorded per date in `DRIVING_CHECKED`. The CLI refuses to write a table with a change date missing from it, and names the date.
9. **Check pings.** A fix's service day is its Chicago date, or the day before when it is earlier than `SERVICE_DAY_START_HOUR`. Stage `coverage` removes
   fixes earlier than the table's first `valid_from` (`before_first_day`), then those whose pid has no pattern that day (`no_pattern_on_day`). Stage `length`
   removes those with `pdist` more than `GEOMETRY_TOLERANCE_FT` past the pattern's last stop (`past_last_stop`). It reports and changes nothing.
10. **Report the build in QA stages.** `trips`: `trips.txt` rows in, trips on `routes` out (`other_route`). `patterns`: those trips in, shapes out (`same_shape`).
    `days`: pattern-days of every shape's span in, those the version is in force for out (`outside_version_days`). `periods`: those in, periods starting in
    the version out (`continues_period`). `read_version` returns the first two, `dated_pattern_stops` the last two.
11. **Write the committed table.** `FIRST_DAY` to `--last-day` (default: yesterday, Chicago), gzip with `mtime=0` and no file name, so a rebuild from the
    same versions gives the same bytes. Reading 28 cached versions takes under 3 minutes; checking 821 raw days takes under 10 (estimate;
    `/implement` measures and reports both).

## Thresholds and exclusions

| Name | Value | Evidence (first sentence: the constant's one-line comment) | Sensitivity if changed |
|---|---|---|---|
| `FIRST_DAY` | `"2024-07-08"` | First calendar day of the version fetched 2024-07-11, where ADR-023 starts the raw-ping history. | earlier needs another version and the older scraper's files |
| `PID_SHAPE_MODULUS` | 100,000 | A shape id is a three-digit schedule prefix plus the five-digit pid; the prefix changes each generation. Checked on 48 pids in 31 versions, and against 24 `getpatterns` pids (`docs/2026-12-26-gtfs-pattern-stop-tables.md`) | another rule gives pids no ping has |
| `RTDIR` | North, South, East, West → Northbound, … | GTFS direction equals `getpatterns` `rtdir` without "bound" on 24 of 24 pids. The four are the only values on these routes | an unknown value raises |
| `SERVICE_DAY_START_HOUR` | 4 | With a 04:00 start no regular pid lacks a pattern on 821 raw days; by calendar date 41 owl fixes up to 03:34 do. | 0 loses those 41; a much later start would put morning trips on the day before |
| `GEOMETRY_TOLERANCE_FT` | 264 (0.05 mi) | Between periods a pattern's length moves by 145 ft or less, or by 546 ft or more. 0.05 mi is the playbook's length rule ("A detour keeps the pid and changes its geometry") | any value from 146 to 546 ft lists the same 27 changes |
| `DRIVING_CHECKED` | `2025-08-17`, `2025-09-28`, `2025-11-23`: `"same day"`; `2026-12-20`: `"buses moved 2026-12-24"` | Ping positions put the buses on the schedule's route the same day in all seven 2025 changes of the main patterns (ADR-014; three followed 13 to 23 days of unreported detours), and on Halsted four days late in December 2026. Shorter patterns share the main patterns' streets and dates | a date left out blocks the build |
| `MAX_BLOB_ATTEMPTS` | 8 | The archive once dropped a transfer at 64 MiB (`docs/2026-11-22-gtfs-history-routes-8-66.md`). 8 is the prototype's value | fewer may fail a 100 MB file; retries cost no quota |

Known and accepted, reported by the ping check: temporary event pids have no stop list (3,063 fixes on 2026-10-11; TODO.md "Event days"); 9343, 9344 and
9345 run about 3,700 ft past their last stop (11,594 fixes).

## Fixtures

| Fixture | Built from (public file) | Cut | Rows / bytes | Builder |
|---|---|---|---|---|
| `tests/fixtures/gtfs_64cb6b84_routes8_65_66.zip` | version `64cb6b84288a34196e3b7edf5ac5e79b5dfe1b7d` (fetched 2026-11-11, from 2026-10-29) | one trip, the smallest `trip_id`, per (`shape_id`, `service_id`) of routes 8, 65 and 66, with its `stop_times`, `stops`, `calendar` and `calendar_dates` rows; lines verbatim; no `shapes.txt`; fixed zip timestamps | 74 trips, 25 shapes, 4,459 `stop_times`; ~65 KB | `scripts/build_gtfs_fixtures.py` (new; refuses a zip whose SHA-1 is not the version id) |
| `tests/fixtures/gtfs_d86d2943_routes8_65_66.zip` | version `d86d29439860f632b3cbb4f933a46f545c26909c` (fetched 2026-12-17, from 2026-12-11) | the same; it holds route 8's return to Halsted | 143 trips, 44 shapes, 8,529 `stop_times`; ~114 KB | the same |
| `tests/fixtures/gtfs.manifest.json` | — | per fixture: version id, `fetched_at`, first and last calendar dates, source bytes, SHA-256, rows, cut | — | the same |
| `tests/fixtures/getpatterns/` | existing | | | |
| `notebooks/routes_8_65_66_pattern_stops.csv.gz` and `.json` | the 28 versions in force, built with `--last-day 2026-12-25` | Method 1 to 11 | 16,406 rows; ~170 KB | `scripts/pattern_stops.py --fetch` |

Two versions rather than one: joining periods across versions is what the table adds. The unmarked numbers below were measured by
`notebooks/pattern_stop_tables_prototype.ipynb` (committed table) and by a scratch pandas pass over the two cuts (fixtures), neither of them the
implementation; those of hand-built cases follow from Method.

## Acceptance tests

`tests/test_gtfs.py`. No test touches the network or `data/`.

Hand-built defaults: a zip written under `tmp_path` for version `v1`, with one route 8 trip `t1` on service `s1` (calendar 2025-08-01 to 2025-08-31),
direction `South`, shape `67409368`, stops `A`, `B`, `C` at 0, 1,000 and 2,000 ft with `stop_sequence` 1, 2, 3, and an empty `calendar_dates.txt`; `routes=["8"]`;
version `v1` in force 2025-08-01 to 2025-08-31. A case names only what differs.

- [ ] `test_versions_in_force` (hand-built version lists; range 2025-01-01 to 2025-03-31 unless named):
  - first days 01-01, 02-01, 03-01, last calendar dates 60 days later → `last_day` 01-31, 02-28, 03-31. *Pins:* Method 1. *Catches:* running each version to its own last calendar date.
  - two versions first on 02-01, fetched 01-30 and 02-20, listed in either order → only the one fetched 02-20. *Pins:* Method 1's tie rule.
  - range 02-10 to 02-20 → one row, `first_day` 02-10, `last_day` 02-20. *Pins:* Method 1's clip.
  - a last version whose calendar ends 03-15 → `last_day` 03-15. *Pins:* Method 1. *Catches:* stretching a schedule past its calendar.
- [ ] `test_fetch_version` (hand-built: the two network calls replaced; `tmp_path`):
  - a blob whose SHA-1 is the id → `<sha1>.zip`, no `.part`; a second call returns the path and `/download` was requested once. *Pins:* Method 2. *Catches:* spending quota on a cached version.
  - a transfer that breaks half way → resumed from the bytes on disk, `/download` still requested once. *Pins:* Method 2, `MAX_BLOB_ATTEMPTS`.
  - every blob attempt fails → raises after 8 attempts, no `.zip`. *Pins:* `MAX_BLOB_ATTEMPTS`.
  - a blob with another SHA-1 → `ValueError`, neither `.zip` nor `.part` left. *Pins:* Method 2.
  - `/download` answers 401 → `RuntimeError` holding "401", requested once. *Pins:* Method 2. *Catches:* a retry loop on the quota.
- [ ] `test_read_version_known_case` (hand-built):
  - the default zip plus a route 9 trip, `stop_times` rows shuffled → three rows, pid `9368`, `rtdir` `Southbound`, `stop_rank` 0, 1, 2, `pdist_ft` 0.0, 1000.0, 2000.0, `start` 2025-08-01, `end` 2025-08-31, dtypes as Outputs. *Pins:* Method 3, `PID_SHAPE_MODULUS`, `RTDIR`. *Catches:* file order instead of `stop_sequence`; subtracting a fixed prefix.
  - a `shapes.txt` whose last distance is 9,000 → `pdist_ft` of `C` still 2000.0. *Pins:* Method 3.
- [ ] `test_read_version_dates` (hand-built):
  - a second trip of the shape on service `s2`, Saturdays only, 2025-08-15 to 2025-09-20 → `end` 2025-09-20, one row per stop. *Pins:* Method 4. *Catches:* taking the first service's dates.
- [ ] `test_read_version_refusals` (hand-built):
  - in turn: a second trip of the shape skipping `B`; `A` twice; `C` at 1,000 ft; direction `Loop`; service `s1` missing from `calendar.txt`; `s1` added on 2025-09-05 → `ValueError` naming `v1` and `67409368`. *Pins:* Method 5.
- [ ] `test_dated_pattern_stops_periods` (hand-built pattern frames; `v1` in force 08-01 to 08-31, `v2` 09-01 to 09-30, pid `9368`):
  - `v1` and `v2` hold the same stops, each spanning 08-01 to 09-30 → one period 08-01 to 09-30 with `sha1` `v1`. *Pins:* Method 6. *Catches:* cutting at a version boundary; counting overlap days twice.
  - `v1` alone, with two shapes, 08-01 to 08-16 and 08-17 to 09-30, the second with stop `D` for `B` → periods 08-01 to 08-16 and 08-17 to 08-31. *Pins:* Method 6. *Catches:* dating by version instead of by shape.
  - the second shape differs only in `C` at 2,010 ft → still two periods. *Pins:* Method 6. *Catches:* comparing stop ids alone.
  - `v1` alone, shapes 08-01 to 08-05 and 08-10 to 08-31, same stops → two periods. *Pins:* Method 6. *Catches:* bridging days the pattern did not run.
  - `v1` alone, two shapes of the pid overlapping on 08-10 → `ValueError` naming `9368` and 2025-08-10. *Pins:* Method 6.
- [ ] `test_check_pings_known_case` (hand-built table: `9368` with last stop at 2,000 ft from 2025-08-01 to 2025-08-16, and at 5,000 ft from 2025-08-17 to 2025-08-31; every fix route 8):
  - `9368` at 2025-08-17 03:59 Chicago, `pdist` 1,900 → fits; at 03:59 and 2,300 → `past_last_stop` on service day 2025-08-16; at 04:00 and 2,300 → fits. *Pins:* Method 9, `SERVICE_DAY_START_HOUR`. *Catches:* using the calendar or UTC date.
  - on 2025-08-10, `pdist` 2,264 → fits; 2,265 → `past_last_stop`. *Pins:* `GEOMETRY_TOLERANCE_FT`.
  - pid `502231` on 2025-08-10 → `no_pattern_on_day`; `9368` at 2025-08-01 02:00 → `before_first_day`. *Pins:* Method 9.
  - all seven fixes together → QA `coverage` 7 in, 5 out, `length` 5 in, 3 out; reasons sum to rows in minus rows out. *Pins:* Method 9, Outputs.
- [ ] `test_tables_from_fixtures` (`tests/fixtures/gtfs_64cb6b84_routes8_65_66.zip`, `tests/fixtures/gtfs_d86d2943_routes8_65_66.zip`, `tests/fixtures/getpatterns/`; versions from the manifest, range 2026-10-29 to 2026-12-25):
  - the table → 42 periods, 2,511 rows, 30 pids. *Pins:* Method 1, 3, 4, 6.
  - `pattern_stops_on(table, "2026-11-13")` against `cta.bustracker.pattern_stops_table` for the 24 `getpatterns_ok` pids of routes 8, 65 and 66 → same columns and dtypes, same `rtdir`; all 1,356 stops of the table in `getpatterns`, same order, 0 ft apart; only in `getpatterns`: (`10951`, `8959`, `9368`; `18871`), (`9250`, `9376`; `5888`, `18872`), (`4355`; `15562`). *Pins:* Method 3, 7. *Catches:* any other pid or distance rule.
  - 9368 has 107 stops ending at 78,822 ft on 2026-12-19, and 104 ending at 74,736 ft on 2026-12-20, with `15273`, `16125`, `15347`, `5788`, `5790` at ranks 25 to 29. *Pins:* Method 6, 7. *Catches:* one stop list per version.
  - `pids=["9368", "502549"]` on 2026-12-23 → `ValueError` naming `502549`. *Pins:* Method 7.
  - QA → `trips` 74 to 74 and 143 to 143; `patterns` to 25 and 44; `days` 1,600 to 1,075 and 1,574 to 339; `periods` to 25 and 17; reasons sum to rows in minus rows out at every stage. *Pins:* Method 10. The case joins `cta.qa_baseline.FIXTURE_CASES` as `gtfs_routes8_65_66`; no other case's rows move.
- [ ] `test_committed_table` (`notebooks/routes_8_65_66_pattern_stops.csv.gz` and `.json`):
  - → 16,406 rows, 284 periods, 48 pids, 28 versions, 2024-07-08 to 2026-12-25; no (pid, day) in two periods; every `sha1` in the JSON's versions; the credit holds "Transitland" and its terms URL. *Pins:* Method 1, 6, 11, `FIRST_DAY`.
  - `geometry_changes` → 27 rows on exactly the four dates of `DRIVING_CHECKED`; a table with a 300 ft change on another date makes the CLI's guard raise, naming it. *Pins:* Method 8.
  - 6662 without `512` and `513` from 2024-07-21 to 2024-08-15. *Pins:* Method 1. *Catches:* skipping a version that adds no new day.
  - route 65's `2095`, `3963`, `7908`, `7909` and `24001` on 2026-04-15 → a stop list each. *Pins:* the Question.
  - writing the loaded table twice → identical bytes. *Pins:* Method 11.

## Out of scope

- The raw-ping rebuild (its own spec): declaring coverage in `cta/calendar.py`, giving each run a service day, passing each day's stops to
  `cta.views`, and arrivals at trip ends. It must also change `cta.waits._last_ranks`, which assumes one last stop per pid for all dates.
- Dropping arrivals on days the buses were off their pattern (ADR-015, applied by the rebuild).
- Changing the parquet adapter, its stop windows, or any existing view, threshold or QA row.
- Routes other than 8, 65 and 66, though nothing in `cta.gtfs` names a route; days before 2024-07-08. Before a route is added, compare its stops with
  `getpatterns`: the schedule may lack more of them there (owner, 2026-12-27).
- Filling a stop the schedule lacks from `getpatterns`; matching corners whose stop id changed (ADR-014 point 2).
- Schedule times, headways, excess wait or on-time results (ADR-016); a scheduled refresh of the table (Phase 3).

## Open questions

For the owner, before `ready`. The spec is written for the recommended answer.

1. **Days when the buses and the pattern disagree**, and part (c) of the ADR. The table answers "which stop is at this `pdist`", not "did the bus serve
   it". `pdist` is a position on the pattern in force, not an odometer: on 2026-12-20 to 12-22, with buses still on the detour, a fix at Halsted & Harrison
   read 28,121 ft, the restored pattern's value (28,068), not the detour's (32,154) (`docs/2026-12-26-gtfs-pattern-stop-tables.md`). Recommended: keep the
   schedule's date, and let the rebuild drop arrivals across the unreported section (ADR-015). Dating by driving would put every fix past the section
   4,086 ft short of its stop.

Settled by the owner, 2026-12-27: stops the schedule lacks are left out (route 8 at Halsted & 56th and 57th from 2026-09-20 to 2026-12-10, the start of
4355), to be measured again before adding routes; ADR parts (a) and (b) below.

Proposed ADR, amending ADR-008, ADR-009 point 6 and ADR-011 point 3, logged once (c) is settled: (a) for a past date, stops, distances and
`stop_sequence_index` come from the pattern in force on the run's service day, so the index is comparable only within one period, and `stop_id` addresses a
stop across time; (b) every published version is read, and of two starting the same day the later-fetched one applies; (c) a period starts on the schedule's
date, because `pdist` is measured along that pattern, and each geometry change records when the buses moved, which decides whether arrivals count.
