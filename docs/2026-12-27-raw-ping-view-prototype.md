# Raw-ping view prototype: extrapolating trip ends by up to 5 minutes brings waits at the end stops from 3 to 5 min off to within 0.1 (median); ADR-023's check 6 still reads 0.17 to 0.34 min (measured 2026-12-27)

Tags: `kind:measurement source:mansueto source:archive stage:impute stage:view`

Measured for `specs/raw-ping-view.md` and `specs/raw-ping-rebuild.md` (TODO.md Phase 1, "Rebuild the Phase 1 view from raw pings"; ADR-023, ADR-024).
It follows `docs/2026-12-25-mansueto-raw-vs-parquet.md`, which found that raw pings give no arrival before a trip's first ping or after its last.
Not for riders (ADR-002). Contains data from [Transitland](https://www.transit.land/terms) (ADR-013).

Provenance. Raw pings (Mansueto, every 5 minutes) and archive positions (Transit Alerts, every 30 seconds) are the same Bus Tracker feed: position
observed, `pdist` derived by Bus Tracker. Stops are CTA's schedule (planned). Our arrivals are derived by `cta.archive.impute_arrivals`; the parquets' by Mansueto.

## Measurement

`notebooks/raw_ping_view_prototype.ipynb`, four parts: (1) eight archive days (2026-11-17, 18, 20, 21, 22, 12-07, 10, 12) thinned to one poll in ten at
three offsets, times cut to the minute, against the arrivals of every 30 s ping; (2) all 821 raw days, 2024-07-08 to 2026-10-27; (3) the 20 days of the
parquet comparison; (4) the fixture day 2025-11-14.

**Mean wait at the main patterns' stops, 06:00 to 20:00, thinned minus 30 s pings (min, median over stops)**

| Stops | Pings only | With extrapolated ends |
|---|---|---|
| First 3 | 4.64 | -0.07 |
| 4 to 10 | 0.28 | -0.05 |
| Middle | 0.02 | -0.02 |
| The 7 before the last 3 | 0.26 | 0.01 |
| Last 3 | 2.86 | 0.01 |

**Extrapolated arrivals by length**: share with an arrival in the 30 s data (in brackets: or within 1,000 ft of a 30 s ping)

| Seconds past the ping | Before the first ping | After the last |
|---|---|---|
| 0 to 60 | 82% (100%) | 95% (100%) |
| 120 to 180 | 75% (93%) | 84% (90%) |
| 240 to 300 | 49% (78%) | 53% (63%) |
| 300 to 360 | 34% (61%) | 30% (38%) |
| 600 to 660 | 2% (9%) | 2% (4%) |
| **All up to 300** | 76% (95%) | 87% (92%) |
| Error at the median, 90th percentile, up to 300 | 48 s, 107 s | 38 s, 78 s |

Arrivals between pings are 41 s and 78 s off at the same quantiles, most of it the truncated minute (playbook "Mansueto raw `tmstmp` is truncated to the minute").

**All raw days** (rerun 2026-12-28 keeping each bus's 23:59 poll, below): 624,450 runs, 40,105,179 arrivals between pings, 2,696,427 extrapolated (1,227,799 more were over
300 s), 21,467 dropped in unreported sections, 42,780,139 kept. 13,762 runs have pings on both sides of midnight.

**Check 6 of ADR-023** (20 days; stops not flagged; our stop mean wait minus the parquet's, min, median over stops)

| | 65 E | 65 W | 66 E | 66 W | 8 N | 8 S |
|---|---|---|---|---|---|---|
| Pings only | 0.29 | 0.45 | 0.20 | 0.36 | 0.37 | 0.26 |
| With extrapolated ends | 0.22 | 0.34 | 0.17 | 0.32 | 0.30 | 0.22 |

The parquets hold 3.24% more daytime arrivals (22,868 of 706,689 without one of ours for the same bus and stop within 15 minutes):

| Where the bus's pings were | % of the parquet's arrivals |
|---|---|
| Over 5 min from any ping of the trip, and the bus silent under every pattern | 1.69 |
| Inside a trip, between pings over 660 s apart | 0.67 |
| Over 5 min from the trip's pings, while the bus pinged on another pattern | 0.37 |
| Inside a trip, other | 0.34 |
| Outside the trip, within 5 min of a ping of it | 0.17 |

The same arrivals against their own trip's pings (added 2026-12-28; trips matched by `tatripid`):

| Where in the trip | % of the parquet's arrivals | Minutes from that ping, quartiles |
|---|---|---|
| Before its first ping | 1.07 | 9, 15, 27 |
| After its last ping | 1.10 | 9, 19, 40 |
| Between two pings over 660 s apart | 0.66 | |
| Between pings, other | 0.27 | |
| No ping of the trip found | 0.13 | |

683 of 9,763 trips miss 10 or more arrivals and hold 86% of the total. The other way round, 562 of our 682,712 arrivals have none in the parquets.

## Facts confirmed

- **300 s is the length at which an extrapolated arrival is about as likely wrong as right.** The run's own pace over its nearest mile is used, 8 mph when it has none.
- **The remaining gap to the parquets does not come from the 5-minute spacing.** Mid-route, thinned pings give the 30 s wait to within 0.02 min. The gap is arrivals the
  parquets hold where the bus sent no ping. Nearly all of them belong to trips that do have pings, on part of the route (added 2026-12-28), so the bus was out. Whether it served the silent part is not
  established: it may have started late, turned back early, or kept going unreported.
- **The first stop has no truth here.** Buses often start pinging past it, so the 30 s data miss trips there too (route 65 eastbound: a 32 min mean wait).
- **A ping-free stretch of 1,500 ft or more crossed by 40 or more runs in a day marks an unreported section.** It finds route 8 on 12 of the 13 days of 2025-08-04 to
  08-16 and on all 16 of 2025-11-07 to 11-22, and route 66 west on 12 days of 2025-10-31 to 11-22. Outside those periods it finds 55 pattern-days, among them route 66 west from 2025-01-17
  to 01-28 and summer weekends on routes 8 and 66, which look like street closures (not checked against notices).
- **The section's length limit matters; its run limit hardly does** (added 2026-12-28, notebook section 2). At 40 runs, 1,200, 1,350, 1,500, 1,750 and 2,000 ft find 29, 29, 28, 28 and 28 of route 8's 29
  known days, and 305, 83, 55, 42 and 30 pattern-days outside the known periods. At 1,500 ft, 30, 40 and 50 runs find the same known days and 57, 55 and 50 others. If pings fall evenly along the
  ground, the weakest section outside the known periods had about a 1 in 100,000 chance of arising by luck. A stretch buses cross fast also draws fewer pings, so that is not proof of a closure.
- **Cutting runs at 04:00 instead of keeping them whole would split 3,294 of 624,450**; cutting at midnight splits 13,762.
- **A stop can be flagged from our own view.** 70 of the 498 stops on the main patterns have over 5% of daytime arrivals extrapolated (9 to 14 per direction), all among the 134 the comparison
  with the parquets flags. The other 64 miss arrivals for other reasons.

- **A file's rows dated the evening before are each bus's 23:59 poll, not stale rows** (added 2026-12-28). 9,941 such rows over the 821 files, about 16 a day, almost all at
  23:59. Only 4 of them are also in that evening's own file (same vehicle and minute), and they come a median 5 minutes after the bus's last fix there. The view keeps them.

## Tried and left out

These ran while prototyping and are not in the notebook. Filling gaps over 660 s inside a trip: errors of 5 to 18 min at the 90th percentile, and mid-route waits move away from the 30 s
ones (-0.02 to -0.06 min). Limiting an extrapolated arrival by the bus's previous or next trip: almost no effect. One constant pace for every run: median error before
the first ping 64 to 70 s against 56 on the same uncapped set.

## Corrections to earlier notes

- `docs/2026-12-25-mansueto-raw-vs-parquet.md` expected the end arrivals to bring check 6 near 0.1 min. They close about a fifth of the gap.
- The playbook gotcha "Mansueto raw day files are calendar days, not service days" and `specs/mansueto-raw-adapter.md` call a file's rows dated the evening before stale.
  They are the evening's last poll, found in no other file (Facts confirmed). The Michigan adapter still drops them; the 2026-10-22 count of 4 is unchanged.
- ADR-015 lists route 8 and route 66 west as the unreported periods of 2025. Route 66 west in January 2025, and single weekends, fit the same description.

## How to re-check

Run the notebook; with the caches in `data/` it takes about 3.5 minutes, without them it streams 31 GB. If CTA or Mansueto revise a day file, the fixture day's HEAD in section 4 shows it.
