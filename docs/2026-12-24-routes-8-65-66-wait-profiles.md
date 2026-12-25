# Wait profiles on routes 8, 65 and 66: afternoon buses run closer together but bunch, so waits barely fall; waits grow along the route; route 8 waits were shorter during its closure than a year earlier (measured 2026-12-24)

Tags: `kind:measurement source:mansueto stage:view topic:metrics`

TODO.md Phase 1, "Wait profiles by hour and stop by stop". Until now waits were read at one stop per direction, Mon to Thu, 06:00 to
19:59 (`docs/2026-11-20-routes-8-65-66-first-results.md`, `docs/2026-12-08-routes-8-65-66-waits.md`). This note reads every hour and
every stop, and repeats the year-apart comparison at every stop served in both periods. Not for riders (ADR-002).

**Corrected 2026-12-25:** route 65's rows here come from July 2026, when Mansueto's parquets lack about 1 daytime trip in 6, so they read too long; the
notebook now reads March to May 2026 and splits the route by distance. See `docs/2026-12-25-route-65-missing-trips-and-before-during.md`.

## Measurement

`notebooks/routes_8_65_66_wait_profiles.ipynb`, run end to end in a cloud container on 2026-12-24. The view was built with
`python scripts/route_run_level.py --source mansueto --fetch` in three parts, one per route, after copying the committed
`tests/fixtures/getpatterns/` files into `data/cta_api_cache/`: 69,673,421 rows, as in `docs/2026-12-08-routes-8-65-66-waits.md`.
Seven `scripts/route_waits.py` runs, `Tue-Thu` from `cta.waits.pool_cells` (ADR-021). The notebook asserts that note's twelve Mon to Thu
mean and even waits within 0.1 min; the largest gap is 0.005.

Tue to Thu, minutes. "Even" is the wait if the same buses were evenly spaced; the penalty is mean ÷ even − 1. Means over all stops weight
by time covered, not boardings, and carry no interval.

**By hour, all stops** (routes 8 and 66, 2026-03-23 to 07-27, 54 dates), mean (even, penalty):

| Route, direction | 07:00 | 12:00 | 17:00 | 18:00 | 21:00 |
|---|---|---|---|---|---|
| 8 N | 4.3 (3.1, 41%) | 6.1 (5.1, 21%) | 7.1 (4.9, 44%) | 8.8 (6.2, 42%) | 12.6 (10.0, 26%) |
| 8 S | 6.6 (4.5, 48%) | 7.0 (5.3, 33%) | 6.0 (3.3, 81%) | 5.8 (3.2, 82%) | 9.5 (7.5, 27%) |
| 66 E | 3.0 (2.0, 54%) | 4.9 (3.6, 35%) | 6.3 (3.3, 91%) | 7.6 (3.8, 99%) | 6.2 (4.5, 38%) |
| 66 W | 4.8 (3.5, 40%) | 5.2 (3.7, 40%) | 5.2 (2.2, 132%) | 4.6 (2.3, 96%) | 5.9 (4.2, 38%) |

**By day type, 06:00 to 19:59, all stops**, mean (route 65: July 2026 only, with its recurring gaps, not for publishing):

| Route, direction | Mon | Tue-Thu | Fri | Sat | Sun |
|---|---|---|---|---|---|
| 8 N | 6.4 | 6.6 | 6.7 | source incomplete | 9.7 |
| 8 S | 6.3 | 6.6 | 7.1 | source incomplete | 10.7 |
| 65 E | 12.8 | 12.9 | 12.5 | 9.5 | 11.1 |
| 65 W | 12.7 | 12.9 | 12.6 | 11.9 | 11.7 |
| 66 E | 4.7 | 5.2 | 5.4 | 5.9 | 6.7 |
| 66 W | 4.8 | 5.3 | 5.3 | 6.4 | 6.9 |

**Along the route, 06:00 to 19:59**, first tenth of the stops → last tenth:

| Route, direction | Mean | Even | Penalty |
|---|---|---|---|
| 8 N | 6.9 → 7.0 | 5.0 → 5.1 | 37% → 39% |
| 8 S | 5.9 → 7.8 | 4.6 → 4.6 | 30% → 69% |
| 66 E | 4.6 → 5.7 | 3.1 → 3.2 | 47% → 78% |
| 66 W | 4.5 → 5.8 | 3.2 → 3.1 | 41% → 84% |

**Before → during, 06:00 to 19:59**, stops served in both periods. Route 8 is 2025-05-01 to 07-27 against 2026-05-01 to 07-27 (37 and 36
dates), route 66 is July 2025 against July 2026 to the 27th (12 and 11). The last two columns count stops whose change is larger than its
interval (the two periods' half-widths combined as independent):

| Route, direction, stops | Mean | Even | Penalty | Longer | Shorter |
|---|---|---|---|---|---|
| 8 N ahead of the closure (71) | 6.88 → 6.61 | 4.78 → 4.67 | 44% → 41% | 0 | 22 |
| 8 N beyond (25) | 7.74 → 6.83 | 4.96 → 5.05 | 56% → 35% | 0 | 25 |
| 8 S ahead (26) | 6.59 → 6.01 | 4.62 → 4.59 | 42% → 31% | 0 | 26 |
| 8 S beyond (73) | 7.56 → 6.87 | 4.52 → 4.30 | 67% → 60% | 0 | 73 |
| 66 E ahead (47) | 4.57 → 4.87 | 3.08 → 3.20 | 48% → 52% | 20 | 0 |
| 66 E beyond (12) | 5.33 → 5.40 | 3.16 → 3.19 | 69% → 69% | 0 | 0 |
| 66 W ahead (11) | 4.19 → 4.30 | 3.15 → 3.09 | 33% → 39% | 0 | 0 |
| 66 W beyond (47) | 5.38 → 5.28 | 3.17 → 3.17 | 70% → 67% | 0 | 0 |

## Facts confirmed

- **The afternoon's extra buses are mostly lost to bunching.** Route 66 westbound at 17:00 has the day's shortest even wait (2.2 min) and
  midday's mean (5.2).
- **Waits grow along the route through bunching, not fewer buses,** on route 66 both ways and route 8 southbound. Route 8 northbound shows
  no steady growth.
- **Route 8's short-turn trips serve the middle.** The even wait is about 0.7 min shorter between Pershing and Division; southbound the mean
  steps up from 6.4 to 7.2 min at Pershing, where those trips end.
- **Waits next to the closed blocks did not get longer.** The four route 8 edge stops fell by 0.5 to 0.7 min and the four route 66 ones moved
  by 0.1 or less. The route 8 drop holds on every weekday; on Sundays it holds southbound only.
- **What this cannot say.** The closed blocks have no comparable stops: the detour stops have no arrivals before the detour. One year against
  another does not isolate the closures, the cause of route 8's drop is not established, and event days in 2025 are unchecked. Neighbouring
  stops share buses, so the stop counts are not independent confirmations.
- **Pooled cells at the ends are weak.** At the first stop the penalty is 57% to 65% on route 8 and 66 eastbound against 24% to 44% a few
  stops on; Mansueto extrapolates arrivals there.

## Corrections to earlier notes

`docs/2026-11-20-routes-8-65-66-first-results.md` says waits outside the area were unchanged, from one reference stop per direction. Over all
stops, route 8's fell by 0.3 to 0.9 min, more beyond the closure northbound than its reference stop (Halsted & Monroe, ahead of it) shows.
"Did not get worse" stands for route 8 and for route 66 westbound; route 66 eastbound is 0.3 min longer ahead of the closure, on 12 and 11 dates.

## How to re-check

Build the view as above, then run the notebook; section 1 fails if the reference values move. It takes about a minute with the view in place.
