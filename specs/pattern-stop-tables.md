# Spec: Dated pattern stop tables from the archived GTFS

Status: done (implemented 2026-12-27 on branch `claude/project-thread-be9cz4`, PR #53; QA in `docs/2026-12-27-pattern-stop-tables-qa.md`; notes at the end)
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
| Raw day CSVs | `cta.mansueto_raw.read_day` | `POSITION_COLUMNS` | for the ping check only; a file holds every route, and `vehicle_ts` is NaT in the hour the clocks go back |

Credit: anything built from this table names Transitland and links to `https://www.transit.land/terms` (ADR-013).

## Outputs

| Output | Path / function | Schema | Grain |
|---|---|---|---|
| Version list | `cta.gtfs.fetch_version_list() -> DataFrame` | `sha1`, `fetched_at`, `earliest_calendar_date`, `latest_calendar_date`: `str` (dates ISO) | one row per published version |
| Versions in force | `cta.gtfs.versions_in_force(versions, first_day, last_day) -> DataFrame` | `sha1`, `fetched_at`, `first_day`, `last_day`: `str`; ordered by `first_day` | one row per version applying to at least one day of the range |
| Cached zip | `cta.gtfs.fetch_version(sha1, dest_dir) -> Path` | `<sha1>.zip` | one per version |
| Patterns of a version | `cta.gtfs.read_version(path, sha1, routes) -> (patterns, qa)` | `sha1`, `route`, `pid`, `rtdir`, `shape_id`, `start`, `end` (ISO), `stpid`, `stpnm`: `str`; `seq`, `stop_rank`: `int64`; `lat`, `lon`, `pdist_ft`: `float64` | one row per (shape, stop) |
| **Pattern stop table** | `cta.gtfs.dated_pattern_stops(in_force, patterns) -> (table, qa)` | `PATTERN_STOP_TABLE_COLUMNS`: `route`, `pid`, `rtdir`, `valid_from`, `valid_to` (ISO, both inclusive), `stpid`, `stpnm`, `sha1`: `str`; `seq`, `stop_rank`: `int64`; `lat`, `lon`, `pdist_ft`: `float64`; ordered by `route`, `pid`, `valid_from`, `stop_rank` | one row per (pid, period, stop); a period is consecutive days with the same stops at the same distances |
| Stops on a day | `cta.gtfs.pattern_stops_on(table, service_date, pids=None) -> DataFrame` | `cta.bustracker.PATTERN_STOP_COLUMNS`, with the dtypes of `cta.bustracker.pattern_stops_table`; ordered by `pid`, `stop_rank`, fresh index | one row per (pid, stop) in force that day; replaces `pattern_stops_table` for a past date |
| Geometry changes | `cta.gtfs.geometry_changes(table) -> DataFrame` | `route`, `pid`, `first_day`: `str`; `old_ft`, `new_ft`: `float64`; ordered as the table | one row per pid and change |
| Driving guard | `cta.gtfs.require_driving_checked(changes) -> None` | raises `ValueError` | — |
| Ping check | `cta.gtfs.check_pings(table, fixes) -> (exceptions, qa)` | `service_day`, `route`, `pid`, `reason`: `str`; `fixes`: `int64`; `service_day` is missing for `no_time` | one row per (service day, route, pid, reason) with failing fixes |
| QA, build | second value of `read_version` and `dated_pattern_stops` | `["sha1"] + cta.qa.QA_COLUMNS` | every version passed in gets rows at every stage, 0 in and 0 out when nothing reaches it; ordered by stage as Method lists them, then version by `first_day` (`read_version` holds one version) |
| QA, pings | second value of `check_pings` | `["route"] + cta.qa.QA_COLUMNS` | every route in the table gets rows at both stages; ordered by stage, then route |
| Committed table | `notebooks/routes_8_65_66_pattern_stops.csv.gz` (about 170 KB) and `notebooks/routes_8_65_66_pattern_stops.json`; `cta.gtfs.write_pattern_stops(table, in_force, path) -> None`, `cta.gtfs.load_pattern_stops(path=None) -> DataFrame` | the table, loaded with the dtypes above; the JSON holds the title, Transitland credit, `routes`, `first_day` and `last_day` (first and last day the table covers), and `versions` (the in-force frame) | committed, so a fresh container needs no download |
| CLI | `scripts/pattern_stops.py` | `--fetch` (allow downloads; prints how many it will spend first), `--last-day`, `--out`, `--check-pings RAW_DIR` | writes the two files and prints the QA |
| Docs | `cta/__init__.py` (module list); CLAUDE.md Data sources, GTFS row (name `cta.gtfs`); README.md "This repository includes data from Transitland" (add the committed table); `docs/playbook.md`: "GTFS `arrival_time` runs past 24:00" ("nothing in `cta/` reads GTFS yet"), "Live `getpatterns` no longer fits …" (the tables "replace this"), "Transit.land feed downloads need archive access …" (Fix: point at `cta.gtfs.fetch_version`), "A GTFS shape id's prefix changes …" (Fix: `cta.gtfs.PID_SHAPE_MODULUS`), "Read the stop list a pattern had on a past date" ("Not yet in `cta/`"); TODO.md Phase 1, "Rebuild the Phase 1 view from raw pings" ("until the dated tables land"), and "Keep Mansueto's arrivals before 2024-09-03" ("After the dated tables") | — | — |
| QA note | `docs/<date>-pattern-stop-tables-qa.md` (`/finding`): build QA, ping check over every cached raw day, time taken | — | — |

## Method

Prior art to copy: `notebooks/pattern_stop_tables_prototype.ipynb` sections 1 to 3 and 5; `fetch_version` in
`notebooks/gtfs_history_routes_8_66.ipynb` (signed URL, Range resume); `cta/mansueto_raw.py` `fetch_day` (cache and refuse); `cta/stop_validity.py`
`load_stop_validity` (committed data with a loader); `tests/test_mansueto_raw.py` `test_fetch_day_records_and_refuses`.

1. **Choose the versions.** Order by `earliest_calendar_date`, then `fetched_at`. Among versions with the same first calendar day keep the one fetched
   last (ADR-024 point 2). Each version applies from its first calendar day to the day before the next kept version's, or to its own `latest_calendar_date` when that is earlier or it is the last. Clip to
   the requested range and drop versions left with no day. Every published version is considered (note, "The 22 versions … were not enough").
2. **List the versions, and fetch each once.** Request the list page after page until an answer has no `meta.after`. For a version, return `<sha1>.zip` when it exists. Otherwise request `/download` without following the redirect (one quota hit), read the
   signed URL into `<sha1>.zip.part`, resuming with Range requests up to `MAX_BLOB_ATTEMPTS`, and rename it only when its SHA-1 equals the version id.
   On a mismatch raise `ValueError` and delete the part file. Raise `RuntimeError` on any answer but a redirect, naming the status (playbook "Transit.land feed
   downloads need archive access …"). Never retry `/download` itself.
3. **Read one version's patterns.** Keep trips on `routes`. The pid is `shape_id % PID_SHAPE_MODULUS` as a string. A shape's stops are its trips'
   `stop_times` rows in `stop_sequence` order: `stop_id` is `stpid`, `shape_dist_traveled` is `pdist_ft`, `stop_sequence` is `seq`, and `stop_rank`
   counts from 0. Take distances from `stop_times.txt`, never `shapes.txt` (playbook "GTFS `shapes.txt` distances can run far past the last stop").
   `rtdir` is `RTDIR[direction]`. Names and positions come from the same version's `stops.txt`. Read no times.
4. **Date the shape.** `start` and `end` are the earliest `start_date` and latest `end_date` of its trips' services in `calendar.txt`. A pattern
   that runs on some weekdays only is in force on every day of the span.
5. **Refuse what the archive has never shown.** Raise `ValueError` naming version and shape for: two stop lists, routes or directions in one shape; a stop twice; distances
   that do not strictly increase; a direction not in `RTDIR`; a service absent from `calendar.txt`; a `calendar_dates.txt` addition outside the span.
   None occurs in 1,699 shapes, so each would mean the feed's shape changed.
6. **Build the table.** For each version take each shape's days inside both its span and the version's days in force. Raise `ValueError` naming pid and
   day if a pid has two shapes on one day. Join consecutive days of a pid into one period while stops and distances are equal, across versions too.
   `sha1`, names and positions come from the version holding the period's first day (ADR-013 point 3).
7. **Look up a day.** `pattern_stops_on` returns the rows with `valid_from <= service_date <= valid_to`, shaped as `pattern_stops_table` output so that
   `cta.archive.impute_arrivals` takes it unchanged. With `pids` given, raise `ValueError` naming any pid without a pattern that day; without,
   raise naming the day when no pattern is in force, so a date outside the table never reads as a day without arrivals. `seq` and `stop_rank` are the schedule's, not `getpatterns`'.
8. **List the geometry changes.** One row where a pid's last stop moves by `GEOMETRY_TOLERANCE_FT` or more between one period and its next. The schedule's date
   stays the table's date (ADR-024 point 3): Bus Tracker measures `pdist` along the pattern in force, whichever street the bus is on. ADR-014's driving check is
   recorded per (route, date) in `DRIVING_CHECKED`. `write_pattern_stops` passes `geometry_changes(table)` to `require_driving_checked` before it writes anything;
   that raises naming each pair missing from it.
9. **Check pings.** Keep the fixes whose `route` is in the table; the others are not rows in. A fix's service day is its Chicago date, or the day before when it is earlier than `SERVICE_DAY_START_HOUR`. Stage `coverage` removes
   fixes with no `vehicle_ts` (`no_time`), then those earlier than the table's first `valid_from` (`before_first_day`), then those whose pid has no pattern that day (`no_pattern_on_day`). Stage `length`
   removes those with `pdist` more than `GEOMETRY_TOLERANCE_FT` past the pattern's last stop (`past_last_stop`). It reports and changes nothing.
10. **Report the build in QA stages.** `trips`: `trips.txt` rows in, trips on `routes` out (`other_route`). `patterns`: those trips in, shapes out (`same_shape`).
    `days`: pattern-days of every shape's span in, those the version is in force for out (`outside_version_days`). `periods`: those in, periods starting in
    the version out (`continues_period`). `read_version` returns the first two, `dated_pattern_stops` the last two.
11. **Write the committed table.** `FIRST_DAY` to `--last-day` (default: yesterday, Chicago), gzip with `mtime=0` and no file name, so a rebuild from the
    same versions gives the same bytes. Every run builds the whole range: a version is published 1 to 86 days after its
    first calendar day (median 3), so it can change days already in the table. Reading 28 cached versions takes under 3 minutes; checking 821 raw days takes
    under 10 minutes (estimate; reading them takes about 2.5). `/implement` measures and reports both.

## Thresholds and exclusions

| Name | Value | Evidence (first sentence: the constant's one-line comment) | Sensitivity if changed |
|---|---|---|---|
| `FIRST_DAY` | `"2024-07-08"` | First calendar day of the version fetched 2024-07-11, where ADR-023 starts the raw-ping history. | earlier needs another version and the older scraper's files |
| `PID_SHAPE_MODULUS` | 100,000 | A shape id is a three-digit schedule prefix plus the five-digit pid; the prefix changes each generation. Checked on 48 pids in 31 versions, and against 24 `getpatterns` pids (`docs/2026-12-26-gtfs-pattern-stop-tables.md`) | another rule gives pids no ping has |
| `RTDIR` | North, South, East, West → Northbound, … | GTFS direction equals `getpatterns` `rtdir` without "bound" on 24 of 24 pids. The four are the only values on these routes | an unknown value raises |
| `SERVICE_DAY_START_HOUR` | 4 | With a 04:00 start no regular pid lacks a pattern on 821 raw days; by calendar date 41 owl fixes up to 03:34 do. | 0 loses those 41; a much later start would put morning trips on the day before |
| `GEOMETRY_TOLERANCE_FT` | 264 (0.05 mi) | Between periods a pattern's length moves by 145 ft or less, or by 546 ft or more. 0.05 mi is the playbook's length rule ("A detour keeps the pid and changes its geometry") | any value from 146 to 546 ft lists the same 27 changes. No other change moves a shared stop by more than 229 ft, so the length alone finds them all |
| `DRIVING_CHECKED` | (`8`, `2025-08-17`), (`8`, `2025-11-23`), (`66`, `2025-09-28`), (`66`, `2025-11-23`): `"same day"`; (`8`, `2026-12-20`): `"buses moved 2026-12-24"` | Ping positions put the buses on the schedule's route the same day in all seven 2025 changes of the main patterns (ADR-014; three followed 13 to 23 days of unreported detours), and on Halsted four days late in December 2026. Shorter patterns share the main patterns' streets and dates | a pair left out blocks the write. By date alone, a new route changing on a listed date would pass unchecked |
| `MAX_BLOB_ATTEMPTS` | 8 | The archive once dropped a transfer at 64 MiB (`docs/2026-11-22-gtfs-history-routes-8-66.md`). 8 is the prototype's value | fewer may fail a 100 MB file; retries cost no quota |

Known and accepted, reported by the ping check: temporary event pids have no stop list (3,063 fixes on 2026-10-11; TODO.md "Event days"); 9343, 9344 and
9345 run about 3,700 ft past their last stop (11,594 fixes); 190 fixes on routes 8, 65 and 66 fall in the hour the clocks go back (`no_time`).

## Fixtures

| Fixture | Built from (public file) | Cut | Rows / bytes | Builder |
|---|---|---|---|---|
| `tests/fixtures/gtfs_64cb6b84_routes8_65_66.zip` | version `64cb6b84288a34196e3b7edf5ac5e79b5dfe1b7d` (fetched 2026-11-11, from 2026-10-29) | one trip, the smallest `trip_id`, per (`shape_id`, `service_id`) of routes 8, 65 and 66, with its `stop_times`, `stops`, `calendar` and `calendar_dates` rows; lines verbatim; no `shapes.txt`; fixed zip timestamps | 74 trips, 25 shapes, 4,459 `stop_times`; 64,625 bytes, SHA-256 `72c7f9e3…` (built 2026-12-27) | `scripts/build_gtfs_fixtures.py` (new; refuses a zip whose SHA-1 is not the version id) |
| `tests/fixtures/gtfs_d86d2943_routes8_65_66.zip` | version `d86d29439860f632b3cbb4f933a46f545c26909c` (fetched 2026-12-17, from 2026-12-11) | the same; it holds route 8's return to Halsted | 143 trips, 44 shapes, 8,529 `stop_times`; 112,481 bytes, SHA-256 `952f7ebf…` (built 2026-12-27) | the same |
| `tests/fixtures/gtfs.manifest.json` | — | per fixture: version id, `fetched_at`, first and last calendar dates, source bytes, SHA-256, rows, cut | — | the same |
| `tests/fixtures/getpatterns/` | existing | | | |
| `notebooks/routes_8_65_66_pattern_stops.csv.gz` and `.json` | the 28 versions in force, built with `--last-day 2026-12-25` | Method 1 to 11 | 16,406 rows; 242,791 bytes (measured; estimate was ~170 KB) | `scripts/pattern_stops.py --fetch` |

Two versions rather than one: joining periods across versions is what the table adds. The unmarked numbers below were measured by
`notebooks/pattern_stop_tables_prototype.ipynb` (committed table) and by a scratch pandas pass over the two cuts (fixtures), neither of them the
implementation. A second scratch implementation, written from the Method above on 2026-12-27, gave the same numbers. Those of hand-built cases follow from Method.

## Acceptance tests

`tests/test_gtfs.py`. No test touches the network or `data/`.

Hand-built defaults: a zip written under `tmp_path` for version `v1`, with one route 8 trip `t1` on service `s1` (calendar 2025-08-01 to 2025-08-31),
direction `South`, shape `67409368`, stops `A`, `B`, `C` at 0, 1,000 and 2,000 ft with `stop_sequence` 1, 2, 3, and an empty `calendar_dates.txt`; `routes=["8"]`;
version `v1` in force 2025-08-01 to 2025-08-31. A case names only what differs.

- [ ] `test_versions_in_force` (hand-built version lists; range 2025-01-01 to 2025-03-31 unless named):
  - first days 01-01, 02-01, 03-01, last calendar dates 60 days later → `last_day` 01-31, 02-28, 03-31. *Pins:* Method 1. *Catches:* running each version to its own last calendar date.
  - two versions first on 02-01, fetched 01-30 and 02-20, listed in either order → only the one fetched 02-20. *Pins:* Method 1's tie rule.
  - range 02-10 to 02-20 → one row, `first_day` 02-10, `last_day` 02-20. *Pins:* Method 1's clip.
  - the versions of the first case, with the second's calendar ending 02-20 and the last's 03-15 → `last_day` 01-31, 02-20, 03-15. *Pins:* Method 1. *Catches:* stretching a schedule past its calendar.
- [ ] `test_fetch_version` (hand-built: the network calls replaced; `tmp_path`):
  - a version list in two pages → `fetch_version_list` returns the rows of both, dates as `str`. *Pins:* Method 2. *Catches:* reading the first page only, which drops the oldest versions.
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
  - in turn: a second trip of the shape skipping `B`; `A` twice; `C` at 1,000 ft; direction `Loop`; a second trip of the shape with direction `North`; service `s1` missing from `calendar.txt`; `s1` added on 2025-09-05 → `ValueError` naming `v1` and `67409368`. *Pins:* Method 5.
- [ ] `test_dated_pattern_stops_periods` (hand-built pattern frames; `v1` in force 08-01 to 08-31, `v2` 09-01 to 09-30; every shape is
  route 8, pid `9368`, `Southbound`, with the default stops `A`, `B`, `C` and distances; a second shape of `v1` is `68209368`):
  - `v1` and `v2` hold the same stops, each spanning 08-01 to 09-30 → one period 08-01 to 09-30 with `sha1` `v1`. *Pins:* Method 6. *Catches:* cutting at a version boundary; counting overlap days twice.
  - `v1` alone, with two shapes, 08-01 to 08-16 and 08-17 to 09-30, the second with stop `D` for `B` at the same 1,000 ft → periods 08-01 to 08-16 and 08-17 to 08-31. *Pins:* Method 6. *Catches:* dating by version instead of by shape.
  - the second shape differs only in `C` at 2,010 ft → still two periods. *Pins:* Method 6. *Catches:* comparing stop ids alone.
  - `v1` alone, shapes 08-01 to 08-05 and 08-10 to 08-31, same stops → two periods. *Pins:* Method 6. *Catches:* bridging days the pattern did not run.
  - `v1` alone, two shapes of the pid overlapping on 08-10 → `ValueError` naming `9368` and 2025-08-10. *Pins:* Method 6.
- [ ] `test_geometry_changes_known_case` (hand-built table: route 8, pid `9368`, `sha1` `v1`, periods 2025-08-01 to 08-16 and 08-17 to 08-31, each with the default
  stops, `C`'s distance as named; `in_force` is `v1` alone; files under `tmp_path`):
  - `C` at 2,000 then 2,264 ft → one row (`8`, `9368`, 2025-08-17, 2000.0, 2264.0); 2,000 then 2,263 ft → none; 2,264 then 2,000 ft → one row. *Pins:* Method 8, `GEOMETRY_TOLERANCE_FT`. *Catches:* missing a pattern that got shorter.
  - `write_pattern_stops` on the first table → writes; on the same table with the second period from 2025-08-18, and on 2025-08-17 under route `66` → `ValueError` naming route and date, no file written. *Pins:* Method 8, `DRIVING_CHECKED`. *Catches:* a check by date alone.
- [ ] `test_check_pings_known_case` (hand-built table: `9368` with last stop at 2,000 ft from 2025-08-01 to 2025-08-16, and at 5,000 ft from 2025-08-17 to 2025-08-31, route 8, `sha1` `v1`; every fix route 8 at noon Chicago unless named):
  - `9368` at 2025-08-17 03:59 Chicago, `pdist` 1,900 → fits; at 03:59 and 2,300 → `past_last_stop` on service day 2025-08-16; at 04:00 and 2,300 → fits. *Pins:* Method 9, `SERVICE_DAY_START_HOUR`. *Catches:* using the calendar or UTC date.
  - on 2025-08-10, `pdist` 2,264 → fits; 2,265 → `past_last_stop`. *Pins:* `GEOMETRY_TOLERANCE_FT`.
  - pid `502231` on 2025-08-10 → `no_pattern_on_day`; `9368` at 2025-08-01 02:00 → `before_first_day`. *Pins:* Method 9.
  - a `9368` fix with `vehicle_ts` NaT → `no_time`, `service_day` missing; a route 9 fix → in neither output. *Pins:* Method 9. *Catches:* counting every route of the day file.
  - all nine fixes together → QA for route 8 only: `coverage` 8 in, 5 out, `length` 5 in, 3 out; reasons sum to rows in minus rows out. *Pins:* Method 9, Outputs.
- [ ] `test_tables_from_fixtures` (`tests/fixtures/gtfs_64cb6b84_routes8_65_66.zip`, `tests/fixtures/gtfs_d86d2943_routes8_65_66.zip`, `tests/fixtures/getpatterns/`; versions from the manifest, range 2026-10-29 to 2026-12-25):
  - the table → 42 periods, 2,511 rows, 30 pids. *Pins:* Method 1, 3, 4, 6.
  - `pattern_stops_on(table, "2026-11-13")` against `cta.bustracker.pattern_stops_table` for the 24 `getpatterns_ok` pids of routes 8, 65 and 66 → same columns and dtypes, same `rtdir` (`seq`, `stop_rank` and `stpnm` may differ); all 1,356 stops of the table in `getpatterns`, same order, 0 ft apart; only in `getpatterns`: (`10951`, `8959`, `9368`; `18871`), (`9250`, `9376`; `5888`, `18872`), (`4355`; `15562`). *Pins:* Method 3, 7. *Catches:* any other pid or distance rule.
  - 9368 has 107 stops ending at 78,822 ft on 2026-12-19, and 104 ending at 74,736 ft on 2026-12-20, with `15273`, `16125`, `15347`, `5788`, `5790` at ranks 25 to 29. *Pins:* Method 6, 7. *Catches:* one stop list per version.
  - `pids=["9368", "502549"]` on 2026-12-23 → `ValueError` naming `502549`; no `pids` on 2026-12-26 → `ValueError` naming the day. *Pins:* Method 7.
  - one hand-built `9368` pair (`cta.archive.PAIR_COLUMNS`; `t0` 18:00 UTC that day, `t1` 300 s later) from 27,900 to 28,200 ft, passed with the table's stops to `cta.archive.impute_arrivals` on a `cta.archive.open_archive_db()` connection → one arrival each day: `15350` after 60 s on 2026-12-19, `4638` after 168 s on 2026-12-20. *Pins:* Method 7. *Catches:* a table the imputation cannot read; one stop list for both days.
  - QA → `trips` 74 to 74 and 143 to 143; `patterns` to 25 and 44; `days` 1,600 to 1,075 and 1,574 to 339; `periods` to 25 and 17; reasons sum to rows in minus rows out at every stage. *Pins:* Method 10. The case joins `cta.qa_baseline.FIXTURE_CASES` as `gtfs_routes8_65_66`; no other case's rows move.
- [ ] `test_committed_table` (`notebooks/routes_8_65_66_pattern_stops.csv.gz` and `.json`):
  - → 16,406 rows, 284 periods, 48 pids, 28 versions, 2024-07-08 to 2026-12-25; no (pid, day) in two periods; every `sha1` in the JSON's versions; the credit holds "Transitland" and its terms URL. *Pins:* Method 1, 6, 11, `FIRST_DAY`.
  - `geometry_changes` → 27 rows on exactly the five (route, date) pairs of `DRIVING_CHECKED`. *Pins:* Method 8.
  - dtypes as Outputs, and 6662 holds `512` and `513` on 2024-07-20, neither on 2024-07-21 nor 2024-08-15. *Pins:* Method 1. *Catches:* skipping a version that adds no new day; ids read back as integers.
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

None. Settled by the owner, 2026-12-27, and logged as ADR-024: the table keeps the schedule's date for each period, driving decides only which arrivals
count, stops the schedule lacks are left out, every version is read, and the later-fetched of two versions starting on one day applies.

## Implementation notes (2026-12-27)

- Every pinned number held on the first build: the committed table, the fixture cuts, the build QA, the getpatterns
  comparison and the ping check all equal the prototype's. Built by `scripts/build_gtfs_fixtures.py` (byte-identical on
  a second run) and `scripts/pattern_stops.py --fetch --last-day 2026-12-25` (28 Transitland downloads).
- Measured against estimates: the committed table is 242,791 bytes, not about 170 KB (positions are written at full
  precision); reading 28 versions and writing takes 65 s, checking 821 raw days 203 s.
- Choices the spec left open: `fetch_version` keeps a `.part` after every blob attempt fails, so a later call resumes it
  (a SHA-1 mismatch deletes it); a stop missing from `stops.txt` raises like the Method 5 refusals; `check_pings`
  orders exceptions by reason in Method order, then service day, route and pid; the JSON's credit holds the terms URL
  and also carries it as `credit_url`. `cta.gtfs.build` runs Methods 1 to 6 for the CLI and for the new `/qa` case.
- The fixture QA case is built by `cta.qa_baseline.gtfs_fixture_build`, which `tests/test_gtfs.py` reuses.
