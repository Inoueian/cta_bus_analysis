# Route 65: Mansueto's parquets lack about 1 daytime trip in 6 from 2026-06-08, which made the "missing hour"; on complete data spring 2026 waits are 1.3 to 1.8 min longer than spring 2025, after a 17% schedule cut (measured 2026-12-25)

Tags: `kind:measurement source:mansueto source:archive source:gtfs stage:view topic:metrics topic:calendar`

Follows the owner's comments on `notebooks/routes_8_65_66_wait_profiles.ipynb`. Closes TODO.md "Route 65's recurring weekday gaps" and gives route 65 the
before/during that `docs/2026-11-20-routes-8-65-66-first-results.md` said had no clean window. Not for riders (ADR-002).

## Measurement

Sections 5 to 7 of that notebook. Sources: every route 65 parquet, retired patterns included (18 pids); 15 raw day CSVs, all Wednesdays or Tuesdays; 22 archive
Tuesdays to Thursdays, 2026-09-29 to 2026-12-23 (v2 day files, SHA-256 checked); GTFS versions `0395f1ec` and `3fdb2739` (Transitland).

**Trips in the raw pings that the parquets lack**, starting 05:00 to 19:59, at least 5 pings and 10,000 ft, matched on vehicle, pattern and start time:

| Days | Route 65 | Route 8 | Route 66 |
|---|---|---|---|
| 5 in 2025-03-26 to 05-21 | 0 to 3 of 131 to 137 | 4 to 6 of 201 to 217 | 1 to 6 of 267 to 285 |
| 6 in 2026-03-25 to 06-02 | 0 to 4 of 100 to 123 | 1 to 7 of 208 to 219 | 4 to 11 of 265 to 286 |
| 4 in 2026-06-10 to 07-22 | **19 to 21 of 121 to 127** | 4 to 5 of 205 to 219 | 3 to 8 of 259 to 282 |

19 trips recur on 3 or 4 of the last 4 days: 15 on 6656 starting 14:30 to 19:20 and 4 on 6657 starting 09:45 to 10:59. Parquet runs per weekday on 6656 and
6657 change on 2026-06-08, the day the retired patterns end.

**Route 65 before and during, all stops, Tue to Thu, 06:00 to 19:59**, 2025-03-24 to 05-31 against 2026-03-23 to 05-31, 30 dates each:

| Direction | Mean | Even | Penalty | Stops longer beyond the interval |
|---|---|---|---|---|
| E | 9.47 → 10.74 | 6.99 → 7.76 | 36% → 38% | 75 of 75 |
| W | 10.03 → 11.79 | 7.30 → 8.00 | 37% → 47% | 75 of 75 |

Scheduled trips leaving 05:00 to 19:59 on 2025-04-09 and 2026-04-08: route 65 159 → 132 (−17%), 66 321 → 328, 8 218 → 220.

**Bunching penalty by block, all stops, Tue to Thu:**

| Route, direction | 07:00 to 08:59 | 10:00 to 13:59 | 16:00 to 18:59 |
|---|---|---|---|
| 65 E | 35% | 14% | 69% |
| 65 W | 37% | 17% | 78% |
| 66 E | 61% | 38% | 92% |
| 66 W | 48% | 44% | 110% |
| 8 N | 49% | 24% | 46% |
| 8 S | 50% | 31% | 79% |

**First stop, bunching penalty** (archive: arrival timed 200 ft along, interpolated between pings):

| Route, direction | Archive, every ping | Archive, one ping per 5 min | Mansueto (other dates) |
|---|---|---|---|
| 8 N | 30% | 32% | 57% |
| 8 S | 19% | 20% | 61% |
| 65 E | 36% | 36% | 32% |
| 65 W | 36% | 37% | 37% |
| 66 E | 43% | 46% | 65% |
| 66 W | 55% | 56% | 42% |

## Facts confirmed

- **The recurring gap is missing data.** The raw pings show those buses running. In the archive, gaps over 45 min happen on 4 of 22 days eastbound and 8 of 22
  westbound, one of them in July's hours. Westbound, the day's longest gap starts in the 11:00 hour on 9 of 22 days.
- **Route 65's hour-to-hour swings were mostly that artifact.** Longest daytime hour over shortest at the reference stops: 5.6 and 4.7 in July 2026, 1.8 and 2.3 in
  March to May 2026; routes 8 and 66 have 1.9 to 2.8.
- **Route 65's longer waits go with a schedule cut**, plus more bunching westbound. This does not show an effect of the closures.
- **A 5-minute ping alone does not make the first-stop spike.** It moves first-stop arrivals 0.5 to 1.6 min at the median and the penalty 0 to 3 points.
- **`cta.calendar.RETIRED_PID_FREE_FROM["65"]` (2026-07-01) admits only dates inside the broken stretch.** Unchanged here (Rule 2); TODO.md has the item.

## Corrections to earlier notes

- `docs/2026-12-24-routes-8-65-66-wait-profiles.md`: its route 65 row reads July 2026, so its waits are too long. March to May 2026, Tue to Thu: 10.7 E and 11.8 W, not 12.9.
- `docs/2026-11-20-routes-8-65-66-first-results.md` and `docs/2026-12-08-routes-8-65-66-waits.md`: route 65's July 2026 waits are too long for the same reason.
- `docs/2026-12-09-mansueto-route-8-saturday-trips.md` finds route 65 complete; that does not hold on weekdays from 2026-06-08.

## How to re-check

Run the notebook. Beyond the view it needs about 0.7 GB of raw CSVs and 0.45 GB of archive files, which it fetches, and the two GTFS versions, which
`fetch_version` in `notebooks/gtfs_history_routes_8_66.ipynb` fetches. About two minutes with the caches in place.
