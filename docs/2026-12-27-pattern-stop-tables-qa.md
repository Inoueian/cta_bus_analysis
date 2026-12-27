# Dated pattern stop tables, routes 8, 65 and 66: 28 versions → 16,406 rows, 284 periods, 48 pids; every raw ping under a regular pid has a stop list (measured 2026-12-27)

Tags: `kind:qa source:gtfs stage:clean topic:pattern-catalog topic:qa-table`

Contains data from [Transitland](https://www.transit.land/terms) (ADR-013).

The QA record of `specs/pattern-stop-tables.md`, implemented as `cta/gtfs.py` and `scripts/pattern_stops.py`. It records the
build QA of the committed table, the ping check over every cached raw day, the new `/qa` case `gtfs_routes8_65_66` (a new
case, so no existing row moved) and the time taken. The implementation reproduces every number the prototype measured
(`docs/2026-12-26-gtfs-pattern-stop-tables.md`).

## Build

`python scripts/pattern_stops.py --fetch --last-day 2026-12-25`. On 2026-12-27 Transitland listed 185 versions of
`f-dp3-cta`; 28 are in force from 2024-07-08 to 2026-12-25 (the same 28 as the prototype). The 28 zips were downloaded
once each (28 of the 500 a month; 45 to 100 MB, 2.0 GB in all, 6 to 14 s each with four at a time, no resume needed).

| stage | rows in | rows out | reason | count |
|---|---:|---:|---|---:|
| `trips` (summed over 28 versions) | 2,228,737 | 98,843 | `other_route` | 2,129,894 |
| `patterns` | 98,843 | 1,316 | `same_shape` | 97,527 |
| `days` | 70,202 | 29,147 | `outside_version_days` | 41,055 |
| `periods` | 29,147 | 284 | `continues_period` | 28,863 |

The table: 16,406 rows, 284 periods, 48 pids, 2024-07-08 to 2026-12-25, `notebooks/routes_8_65_66_pattern_stops.csv.gz`
(242,791 bytes; the spec estimated about 170 KB) and `.json` (5,188 bytes). No pid has two shapes on one day and no shape
breaks a Method 5 rule. `geometry_changes` lists 27 changes on the five (route, date) pairs of `DRIVING_CHECKED`, so the
write passed the driving guard: route 8 on 2025-08-17 (8 pids), 2025-11-23 (8) and 2026-12-20 (9368, 9376); route 66 on
2025-09-28 (6) and 2025-11-23 (3).

## Ping check

`--check-pings data/raw_routes_8_65_66`: 821 raw day files, 2024-07-08 to 2026-10-27, each the routes 8, 65 and 66 lines
of `full_day_data/<day>.csv` (the prototype's awk cut; 21 days answer 404). 8,679,723 fixes.

| route | stage | rows in | rows out | reason | count |
|---|---|---:|---:|---|---:|
| 65 | `coverage` | 1,573,517 | 1,572,859 | `no_pattern_on_day` | 658 |
| 66 | `coverage` | 3,736,394 | 3,735,001 | `no_time` / `before_first_day` / `no_pattern_on_day` | 163 / 218 / 1,012 |
| 8 | `coverage` | 3,369,812 | 3,368,296 | `no_time` / `before_first_day` / `no_pattern_on_day` | 27 / 96 / 1,393 |
| 65 | `length` | 1,572,859 | 1,572,859 | | 0 |
| 66 | `length` | 3,735,001 | 3,734,991 | `past_last_stop` | 10 |
| 8 | `length` | 3,368,296 | 3,356,701 | `past_last_stop` | 11,595 |

All as the spec accepts: `no_pattern_on_day` is the six temporary pids of Marathon Sunday 2026-10-11 (502231, 502242,
502354, 502357, 502367, 502369; 3,063 fixes); `no_time` is the hour the clocks go back (190 fixes, one day per pid);
`before_first_day` is the night of 2024-07-07 in the first file (314); `past_last_stop` is 9343, 9344 and 9345 (11,594 on
283 to 564 days) plus 11 single fixes on five pids, each on one day. No regular pid lacks a stop list on any service day.

## `/qa` case

`gtfs_routes8_65_66`: the two version cuts (`tests/fixtures/gtfs_64cb6b84_routes8_65_66.zip`, 64,625 bytes;
`gtfs_d86d2943_routes8_65_66.zip`, 112,481 bytes; byte-identical on a second build) over 2026-10-29 to 2026-12-25, key
= version. `trips` 74 → 74 and 143 → 143, `patterns` → 25 and 44, `days` 1,600 → 1,075 and 1,574 → 339, `periods` → 25
and 17: 42 periods, 2,511 rows, 30 pids. Recorded as a new case; `python scripts/qa.py` shows no other difference.

## Time

Cloud container, one run each: listing plus reading the 28 cached versions, building and writing, 65 s (spec: under 3
minutes); the ping check over 821 files, 203 s (spec estimate: under 10 minutes). One version reads in about 2.5 s.

## How to re-check

```
python scripts/pattern_stops.py --last-day 2026-12-25 --check-pings data/raw_routes_8_65_66
python scripts/qa.py gtfs_routes8_65_66
```
