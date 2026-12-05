# Transit Almanac on routes 8 and 65, 2026-11-09 to 11-13: route 65 joins cleanly; route 8 loses its short northbound trips, so its northbound gaps read high (measured 2026-12-03)

Tags: `kind:measurement source:archive source:gtfs stage:view topic:metrics topic:identifiers`

The owner asked for Transit Almanac to be run on routes 8 and 65, after route 66
(`docs/2026-12-03-transit-almanac-route-66-run.md`, which has the method and the network table). The run used the
same build, days and browser profile: weekdays 2026-11-09 to 11-13, already analysed. Every figure in the tables
is **derived by their app**. The trip counts, pattern comparisons and the 2026-11-13 join check are ours. As for
route 66, this is not a comparison with our pipeline, which cannot read these archive days yet (TODO.md
Foundation, "Archive adapter reads the v2 manifest").

## Measurement

- **The app.** For each route, the page `&view=route&route=8` or `&route=65` in each direction: its text and four
  CSV exports, by the pattern "Run Transit Almanac on CTA days".
- **Our checks.**
  - Scheduled trips per direction and day, in both mirrored CTA versions.
  - The app's main-pattern stop lists against `tests/fixtures/getpatterns/`.
  - The 2026-11-13 archive day already downloaded for route 66, `positions/bus/2026/11/2026-11-13.cfc5f320….parquet`.
    Its runs for that service day were matched to the newer version's trips on (pid, first scheduled departure).

Whole route, five days, with route 66 from its note:

| Figure | Route 8 Halsted | Route 65 Grand | Route 66 Chicago |
|---|---|---|---|
| Operating speed | 9.2 mph (9.1 scheduled) | 9.4 mph (9.3) | 8.4 mph (8.8) |
| Peak against midday | −6% (95% interval −7% to −4%) | −15% (−17% to −13%) | −7% (−9% to −4%) |
| On time at timepoints | 55% (9% late, 36% early; n = 110,167) | 60% (14% late, 26% early; n = 60,076) | 48% (13% late, 39% early) |
| Trips observed | 227 of 257 a day (88.2%) | 190 of 204 (93.3%) | 394 of 449 (87.8%) |
| Excess wait | 1.8 min (7% bunched, 19% after a gap; n = 90,967) | 1.8 min (9% bunched, 23% after a gap; n = 33,263) | 1.9 min |
| Run time, median | 94 min (90th percentile 109, scheduled 96) | 66 min (78, 66) | 69 min (79, 69) |

By direction:

| | Trips observed | Patterns | Main pattern | Slowest stretch at peak |
|---|---|---|---|---|
| 8 southbound, to 79th | 631 of 670 (94%) | 10 | 106 stops, 14.9 mi, 467 complete runs | 4.1 mph, Halsted & Division to Division & North Branch, 0.52 mi |
| 8 northbound, to Waveland/Broadway | 503 of 615 (82%) | 8 | 102 stops, 14.8 mi, 427 complete runs | 4.4 mph, Halsted & 28th Street to Halsted Orange Line Station, 0.51 mi |
| 65 westbound, to Grand & Nordica | 441 of 465 (95%) | 8 | 76 stops, 10.5 mi, 319 complete runs | 5.0 mph, Grand & Clark to Grand & Kingsbury, 0.50 mi |
| 65 eastbound, to Navy Pier | 509 of 553 (92%) | 8 | 76 stops, 10.6 mi, 320 complete runs | 4.6 mph, Grand & Peoria to Grand & Kingsbury, 0.50 mi |

Selected hours, from the hourly CSV exports (measured against scheduled):

| Direction | Hour | mph | On time / late | Headway, min | Bunched / gaps |
|---|---|---|---|---|---|
| 8 southbound | 8–9 AM | 8.7 / 8.8 | 58% / 9% | 7.0 / 6.7 | 7% / 20% |
| 8 southbound | 4–5 PM | 7.5 / 7.9 | 52% / 34% | 8.7 / 7.7 | 16% / 27% |
| 8 southbound | 5–6 PM | 8.5 / 8.7 | 45% / 36% | 6.6 / 6.3 | 23% / 24% |
| 8 northbound | 8–9 AM | 8.7 / 8.4 | 65% / 11% | 8.5 / 7.1 | 6% / 26% |
| 8 northbound | 4–5 PM | 8.1 / 7.9 | 54% / 11% | 14.2 / 9.8 | 6% / 39% |
| 8 northbound | 5–6 PM | 8.5 / 7.5 | 48% / 20% | 13.7 / 9.0 | 7% / 48% |
| 65 westbound | 8–9 AM | 9.4 / 9.4 | 59% / 20% | 11.8 / 11.8 | 11% / 19% |
| 65 westbound | 4–5 PM | 6.8 / 6.7 | 44% / 29% | 10.1 / 9.6 | 10% / 24% |
| 65 westbound | 5–6 PM | 7.1 / 7.0 | 35% / 37% | 10.6 / 9.3 | 15% / 36% |
| 65 eastbound | 8–9 AM | 7.9 / 8.0 | 48% / 21% | 9.6 / 9.5 | 8% / 16% |
| 65 eastbound | 4–5 PM | 8.5 / 8.2 | 51% / 21% | 8.0 / 6.7 | 13% / 29% |
| 65 eastbound | 5–6 PM | 9.2 / 9.1 | 64% / 16% | 9.6 / 9.3 | 7% / 18% |

Route 65 has no headway figures at midday, where its scheduled headway is over 15 minutes.

The 2026-11-13 join check, (pid, first scheduled departure) only:

| | Route 8 | Route 65 |
|---|---|---|
| Scheduled trips (southbound or westbound + northbound or eastbound) | 134 + 123 | 93 + 111 |
| Archive runs of that service day | 257 | 206 |
| Runs matching one trip, none, more than one | 241, 16, 0 | 206, 0, 0 |
| Scheduled trips with a matching run, by direction | 131, 105 | 93, 107 |
| Trips in the app's one-day exports, by direction | 129, 105 | 91, 106 |

## Facts confirmed

- **Scheduled counts equal CTA's timetable on both routes.** In both mirrored versions:
  - Route 8 has 134 + 123 trips every day: 670 and 615 over the week, 257 a day.
  - Route 65 has 93 + 109 trips on Monday and 93 + 111 on Tuesday to Friday: 465 and 553, 203.6 a day.
- **Main patterns.**
  - Route 65's are pids 6657 (westbound) and 6656 (eastbound), stop for stop as in our `getpatterns` fixtures.
  - Route 8's are pids 9368 and 9376 as the timetable has them. They lack the stops the timetable lacks: Halsted &
    56th Street (`18871` southbound, `18872` northbound) and, northbound, Halsted & 57th Street (`5888`). The
    2026-11-21 note found the same gaps (`docs/2026-11-21-gtfs-history-access.md`). The app takes stop lists from
    the timetable, not from Bus Tracker.
- **Route 65 joins cleanly.** On 2026-11-13 every archive run matches one scheduled trip on (pid, first departure).
  The remaining unobserved trips (4 eastbound that day) have no run in the archive under their key.
- **Route 8 loses its short northbound trips in the join** (corrected 2026-12-03: one case of a network-wide miss on lead-in patterns, see `docs/2026-12-03-transit-almanac-lead-in-join-scan.md`). Pids 10949 (7 trips, starting 15:21 to 17:06) and
  10954 (8 trips, starting 07:51 to 10:06) both start at Halsted & 41st Street. On 2026-11-13:
  - The archive holds a run for all 15, and each run's `sched_start_sec` is 97 to 99 s before the timetable's
    first departure.
  - The primary rule matches none of them. The app's northbound export has 105 trips, the same as the primary
    rule finds, so its lead-in fallback did not take them either. The 16th unmatched run is a single 9376 run
    with 16 fixes.
  - That fallback accepts a tracker start up to 180 s early where the shape starts 90 m or more before the first
    pickup. Here it does: the first stop is at 929 ft (283 m) in both `stop_times.shape_dist_traveled` and
    `getpatterns`. Covering 283 m in about 98 s means 2.9 m/s. The timetable's pace between the first two stops
    is about 5.5 m/s (1,146 ft in 62 to 65 s). That is outside the 35% tolerance the review lists, so the pace
    test is the likely veto. We did not run their code to confirm it.
  - With these 15, 120 of 123 northbound trips that day have an archive run (98%), against the app's 105 (85%).
    If every weekday matches 2026-11-13, these trips are 75 of the week's 112 unobserved northbound trips.
- **The miss shows in route 8's northbound waits.** The hours with these trips have the most northbound gaps
  (26% at 8–9 AM, 39% and 48% at 4–6 PM). Headways run well over schedule (14.2 against 9.8 min at 4–5 PM) while
  bunching stays at 6% to 7%. The app counts a missing trip as a gap (`docs/2026-12-03-gtfsrt-dashboard-review.md`).
  So its route 8 northbound gap shares, and to some degree the whole-route 1.8 min excess wait, are inflated by
  trips that ran. How much is not measured here.

## Corrections to earlier notes

None. The route 66 note's conclusion, that the unobserved trips are missing from the archive rather than from the
join, holds for routes 66 and 65. It does not hold for route 8 northbound.

## How to re-check

Open `https://transitalmanac.app/?source=chicago-transit-alerts&feed=cta-bus&from=2026-11-09&to=2026-11-13&view=route&route=8`
in the persistent profile of the pattern "Run Transit Almanac on CTA days", and choose "To Halsted & Waveland/Broadway
Terminal". The fix is theirs to make: when the line "503 of 615 scheduled trips observed" moves toward 578, the
short trips are being matched. For the join check, group the archive day's rows for route 8 and that service day
by (pid, `vehicle_id`, `sched_start_sec`). Compare the runs of 10949 and 10954 with those pids' first
`departure_time` in the mirrored `stop_times`.
