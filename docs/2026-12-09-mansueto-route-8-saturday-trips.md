# Mansueto's route 8 parquets miss about 40% of Saturday trips from 2025-12-27, mostly 12:00 to 20:59; the raw positions have them (measured 2026-12-09)

Tags: `kind:measurement source:mansueto topic:calendar topic:metrics`

Found while summarising the weekday waits of `docs/2026-12-08-routes-8-65-66-waits.md`. In its `COMPARISON_WINDOW`
(2026-03-23 to 2026-07-27, Mansueto), route 8's Saturday daytime mean wait was 15.10 min northbound and 17.76 min
southbound, against 9.72 and 10.71 on Sundays, and the notebook's run counts showed about 110 route 8 runs on a
Saturday against about 150 on a Sunday. This note measures where the Saturday runs went. It concerns any route 8
Saturday read from the Mansueto source after 2025-12-26; the waits note's weekday results (Mon to Fri) do not read
Saturdays.

## Measurement

In a cloud container, on the parquets that `scripts/route_run_level.py --source mansueto --fetch` downloaded on
2026-12-08 (`trips_9368_full.parquet` and `trips_9376_full.parquet`, the two route 8 patterns that carry every
Saturday trip) and on three Mansueto raw day files fetched with `cta.mansueto_raw.fetch_day` into a scratch directory.

Provenance of the two counts. The parquet count is Mansueto's: trips its pipeline built and imputed from Bus Tracker
positions (derived), counted here as distinct `unique_trip_vehicle_day` per Chicago wall date of the trip's first
`bus_stop_time`. The raw count is ours, from the same Bus Tracker positions as Mansueto's scraper saved them
(observed): distinct runs on the key `cta.mansueto_raw` uses (`vid`, `pid`, `origtatripno`, `data_date`), route 8.

Parquet trips per day, pids 9368 and 9376:

| Month | Saturday | Sunday | Wednesday |
|---|---|---|---|
| 2025-05 to 2025-11 (monthly range) | 176 to 185 | 140 to 146 | 195 to 211 |
| 2025-12 | 164 | 142 | 201 |
| 2026-01 | 109 | 145 | 208 |
| 2026-02 | 108 | 148 | 211 |
| 2026-03 | 109 | 142 | 207 |
| 2026-04 | 110 | 148 | 208 |
| 2026-05 | 111 | 146 | 211 |
| 2026-06 | 118 | 146 | 205 |
| 2026-07 | 113 | 148 | 206 |

By Saturday: 177 to 186 from 2025-10-04 to 2025-12-20 (170 on 2025-11-01), then 109 on 2025-12-27 and 104 to 113 on
every Saturday to 2026-04-11 (the last date listed; the monthly figures above carry it to July).

Raw against parquet, route 8, pids 9368 and 9376:

| Date | Raw runs | Parquet trips |
|---|---|---|
| Sat 2025-12-20 | 196 (98 + 98) | 186 |
| Sat 2026-03-14 | 188 (93 + 95) | 111 |
| Wed 2026-03-11 | 211 (104 + 107; 251 on all route 8 pids) | about 207 (March Wednesdays) |

By start hour (Chicago), the same two Saturdays:

| Hours | Parquet 2025-12-20 | Raw 2025-12-20 | Parquet 2026-03-14 | Raw 2026-03-14 |
|---|---|---|---|---|
| 00 to 02 | 3 | 10 | 4 | 12 |
| 03 to 05 | 11 | 11 | 13 | 14 |
| 06 to 08 | 25 | 24 | 25 | 22 |
| 09 to 11 | 31 | 32 | 26 | 32 |
| 12 to 14 | 32 | 31 | 10 | 31 |
| 15 to 17 | 33 | 33 | 5 | 31 |
| 18 to 20 | 25 | 27 | 4 | 27 |
| 21 to 23 | 26 | 28 | 24 | 19 |
| All | 186 | 196 | 111 | 188 |

On 2026-03-14 the raw file has 48 vehicles on those pids and the parquet 47 (one only in the raw file).

The run-level view carries the same shape (distinct runs per `service_date` through `cta.views.read_run_level`, route 8,
median per day type): Saturday 183.5 in 2025-03-23 to 2025-07-27 (Mansueto), 110 in 2026-03-23 to 2026-07-27
(Mansueto), 185 in 2026-08-13 to 2026-09-27 (raw CSVs); Sunday 148, 150 and 150; weekdays 246 to 262 in all three.

Routes 65 and 66, same parquet count over 2025-09 to 2026-07 (pids 6656 and 6657; 6662 and 6665): Saturday 118 to 142
and 283 to 305 a day as monthly averages, no step.

## Facts confirmed

- **Mansueto's route 8 parquets lose about 40% of Saturday trips from 2025-12-27 to the data edge.** 108 to 118 a
  Saturday as monthly averages (2026-01 to 2026-07) against 176 to 185 before; Sundays and weekdays do not move.
- **The buses ran.** The raw positions of 2026-03-14 hold 188 runs on the same two pids, as many as before the step
  and as the raw CSVs of August and September 2026 (median 185). Raw and parquet agree within 6% on a Saturday before
  the step and on a Wednesday after it, so the 77-trip gap is not a counting difference.
- **The missing trips are the afternoon's.** On 2026-03-14 the parquet has 19 trips starting 12:00 to 20:59 against
  the raw file's 89; mornings and late evenings are complete, and the vehicles are all there but one. Whole blocks are
  not missing, and the raw fixes carry the pattern's own pid, so a detour under a new pid is not the cause. The cause
  inside Mansueto's pipeline is not determined.
- **Only route 8 of the three routes is affected.**
- **The effect on waits:** route 8 Saturday cells from the Mansueto source after 2025-12-26 are built on about 60% of
  the buses, most of the daytime with fewer still. `COMPARISON_WINDOW` Saturday means 15.10 and 17.76 min (even-spacing
  8.11 and 11.64) against 8.67 and 9.84 in the raw-CSV window. The run counts the waits notebook prints for route 8
  Saturdays (103 to 125) are this, not service.

## How to re-check

The parquet count, from the repository root with the two parquets under `data/mansueto/`:

```
SELECT strftime(d, '%Y-%m') AS month, count(*) / count(DISTINCT d) AS trips_per_saturday
FROM (SELECT unique_trip_vehicle_day, CAST(min(bus_stop_time) AS DATE) AS d
      FROM read_parquet(['data/mansueto/trips_9368_full.parquet', 'data/mansueto/trips_9376_full.parquet'])
      GROUP BY 1)
WHERE dayname(d) = 'Saturday' GROUP BY 1 ORDER BY 1
```

The raw count: `cta.mansueto_raw.fetch_day("2026-03-14", <scratch dir>)`, then distinct
`vid || '-' || pid || '-' || origtatripno || '-' || data_date` where `rt = '8'`. A different parquet count means the
parquet changed: check `trips_<pid>_full.meta.json` and `cta.calendar.source_freshness` before anything else (ADR-007).
Other routes are unchecked; the same query on a route's main pids answers it.
