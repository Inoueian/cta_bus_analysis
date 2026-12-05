# Transit Almanac drops CTA trips whose first stop is past the pattern start: about 530 trips that ran on 2026-11-13, half of routes 82, 3, 56 and 24 (measured 2026-12-03)

Tags: `kind:measurement source:archive source:gtfs stage:view topic:identifiers topic:metrics`

The routes 8 and 65 run (`docs/2026-12-03-transit-almanac-routes-8-65-run.md`) found that Transit Almanac leaves 15
route 8 trips a day unmatched, though they ran. The owner asked for a network-wide scan. It shows the same miss on
23 routes, and the app's exports confirm it on 12. In each case the timetable's first stop lies some way along the
route shape (a lead-in). The timetable's first departure is the time at that stop. Bus Tracker's scheduled start
(`sched_start_sec`) is earlier, by the time the lead-in takes. The (route, pid, first departure) key therefore
misses every trip on such a pattern. The app's lead-in fallback recovers some patterns and not others. This bears on
any use of the app's CTA figures, and on our own join for excess wait (TODO.md Phase 3). As in the earlier notes, the
app's figures are **derived by their app**; the scan and the timetable counts are ours.

## Measurement

- **Inputs.** The archive bus day 2026-11-13 (`positions/bus/2026/11/2026-11-13.cfc5f320….parquet`, already
  downloaded and checked against the manifest). The newer mirrored CTA timetable, `v1:9286560d…`, which is CTA's zip
  `64cb6b84…`. The app also reads the older version for this date; on routes 8, 65 and 66 the two give the same trips.
- **Runs.** One per (route, pid, `vehicle_id`, `sched_start_sec`) with `sched_start_date` 2026-11-13. No other
  filters.
- **Trips.** Bus trips active that day. For each: its first departure (the `departure_time` at its lowest
  `stop_sequence`), its lead-in (that stop's `shape_dist_traveled`, in feet, converted to metres), and its timetable
  pace (from the first stop to the first stop at least 180 m further on).
- **Classes.** A run that misses the exact key is an *early start* when exactly one trip of its route and pid
  departs 1 to 180 s after its `sched_start_sec`.
- **Predicted fallback outcome.** From the rules in `docs/2026-12-03-gtfsrt-dashboard-review.md`, a run passes when
  three things hold:
  - the lead-in is at least 90 m;
  - covering it in the offset means 2 to 15 m/s;
  - the offset is within 35% (or 12 s) of the time the timetable's pace gives for the lead-in.

  This approximates their test. Theirs measures the lead-in and pace on their own map-matched geometry, over the
  first 180 to 750 m.
- **Confirmation in the app.** The one-day trips export for 2026-11-13 of 11 routes, both directions (82, 3, 56,
  20, J14, 24, 85, 94, 52, 73, 35), from the profile analysed for weekdays 2026-11-09 to 11-13. Route 8's export
  was already checked in the routes 8 and 65 note. The exports list trips by timetable `trip_id`.

Archive runs of service day 2026-11-13:

| Class | Runs |
|---|---|
| Exact (route, pid, first departure), one trip | 16,926 |
| Early start: one same-pid trip 1 to 180 s later | 1,114 |
| pid not in the timetable for the route that day (routes 49: 126, J14: 114, 15: 72, X49: 42, 19: 8) | 362 |
| Same pid, start matching no trip | 15 |
| Total | 18,417 |

Scheduled bus trips that day, 19,295 (all starting before 24:00): 16,672 have an exact run, 1,094 only an
early-start run, and 1,529 no run. The early-start runs fall on 38 pids of 23 routes. Their offsets run 9 to 176 s
(median 33 s), and are near-constant within a pid (route 8's 10949: 98 to 99 s; route 82's 28344: 9 to 14 s). In
the newer timetable version, 3,009 of 45,598 bus trips (6.6%) have a first stop past the shape's start. Only 26 of
those first departures fall on a whole minute; the early-start trips' do 1.6% of the time.

The confirmation, 11 routes:

| Scan class | Trips | In the app's export |
|---|---|---|
| Exact match (control) | 1,238 | 1,232 (99.5%) |
| Early start, fallback predicted to reject | 363 | 0 |
| Early start, fallback predicted to accept | 564 | 445 (79%); without route 3's pid 18415, 445 of 462 (96%) |
| No run | 218 | 43 (42 on J14, whose runs mostly carry pids not in the timetable) |

Per route on 2026-11-13. A trip "with a run" has an exact or an early-start run:

| Route | Scheduled | In the app's export | With a run | Ran, not in the app | Lead-in pids |
|---|---|---|---|---|---|
| 82 Kimball/Homan | 280 | 145 (52%) | 271 (97%) | 127 | 28344, 1656: 45 m, offsets 9 to 14 s |
| 3 King Drive | 243 | 123 (51%) | 239 (98%) | 116 | 18415: 110 m, 28 to 57 s |
| 56 Milwaukee | 167 | 81 (49%) | 156 (93%) | 75 | 1970, 8695: 59 m, 13 to 22 s |
| 20 Madison | 338 | 254 (75%) | 308 (91%) | 54 | 954, 953: 59 m, 12 to 13 s |
| J14 Jeffery Jump | 242 | 108 (45%) | 113 (47%) | 47 | 4275: 45 m, 13 to 18 s |
| 24 Wentworth | 101 | 54 (53%) | 100 (99%) | 46 | 6776 to 6779: 203 m, 46 to 71 s |
| 85 Central | 244 | 227 (93%) | 237 (97%) | 10 | 7570: 415 m, 77 to 125 s |
| 94 California | 170 | 150 (88%) | 155 (91%) | 5 | 14118: 241 m |
| 52 Kedzie | 190 | 183 (96%) | 187 (98%) | 4 | 14120: 448 m |
| 73 Armitage | 187 | 183 (98%) | 185 (99%) | 2 | 2169: 141 m |
| 35 31st/35th | 221 | 212 (96%) | 214 (97%) | 2 | 7101 to 7103: 91 m |

Predicted rejects on routes not opened in the app: route 147 (7724, 15 trips), 8 (10949 and 10954, 15; confirmed
in the earlier note), 76 (13247, 10), 4 (8130, 1) and 55 (1300, 1).

The app's own five-day headline for the worst routes, weekdays 2026-11-09 to 11-13:

| Route | Trips observed | Excess wait | After a gap |
|---|---|---|---|
| 82 | 133 a day, 47.6% of 280 | 3.1 min | 25% |
| 3 | 118, 48.5% of 243 | 1.7 min | 16% |
| 56 | 82, 48.9% of 167 | 1.6 min | 21% |
| 24 | 51, 50.1% of 101 | 7.3 min | 47% (n = 1,436 headways) |
| 20 | 247, 73.2% of 338 | 1.3 min | 24% |

## Facts confirmed

- **Cause.** On these patterns the timetable's first stop is past the shape's start. Its first departure is later
  than Bus Tracker's `sched_start_sec` by about the lead-in's running time, so the exact key cannot meet. The
  offset is planned against planned (two schedules), not the bus starting early.
- **Two kinds of rejection** (predicted, and confirmed where checked):
  - **Short lead-in.** Under 90 m, the fallback never applies, though the offset is only 9 to 22 s: 311 runs, on
    routes 82, 56, 20 and J14.
  - **Lead-in over 90 m, rejected by the pace or speed test.** Bus Tracker's offset implies a pace unlike the
    timetable's: 105 runs (73 pace only, 24 speed only, 8 both). They are on routes 24 (45), 3 (17 of 18415's
    runs), 147 (15), 8 (15), 76 (10), 4 (2) and 55 (1).
  - Every predicted rejection the exports could check is absent: 363 of 363, plus route 8's 15.
- **One case the prediction does not explain.** Route 3's pid 18415 has a 110 m lead-in and a pace equal to the
  timetable's (2.7 m/s). The app still drops 99 of its 99 predicted-accept trips. Their geometry may put the lead-in
  under 90 m, or a rival-departure or destination veto may apply; this was not established.
- **Size on 2026-11-13.** About 530 trips that ran are missing from the app. That is the 405 predicted rejects,
  99 on 18415, and about 4% of the remaining 590 early-start trips. The 12 routes opened confirm 497 of them by
  `trip_id` (482 on the 11 routes, 15 on route 8). Network-wide the app reports 17,005 of 19,295 trips observed
  (88.1%); with them it would be about 90.9%.
- **The damage is to route-level reliability.** On routes 82, 3, 56 and 24 the app counts about half the trips as
  missing; 93% to 99% have a run. It counts each missing trip as a gap, so those routes' gap shares and excess
  waits are inflated: route 24 shows 7.3 min with 47% after a gap. Speeds and run times come from the trips it did
  match, so they are less affected; that was not measured.
- **For our own join.** 6.6% of the trips in the current timetable have a lead-in. A join on exact first departure
  loses them. It should key on the time at the pattern's start, or accept a start shortly before the first
  departure when only one trip of the pid fits. Their fallback's lead-in floor and pace test are what fail here.

## Corrections to earlier notes

- `docs/2026-12-03-transit-almanac-routes-8-65-run.md` treats the route 8 miss as route 8's. It is one case of a
  network-wide miss, and its likely veto (the pace test) is one of two kinds. Its figures stand.
- `docs/2026-12-03-transit-almanac-route-66-run.md` says route 66's unobserved trips are missing from the archive.
  That holds for route 66, where one run (pid 4355) is an early start, but not network-wide.

## How to re-check

The scan logic is in the Measurement section above, with the inputs and thresholds. To re-check one route in the
app, open `https://transitalmanac.app/?source=chicago-transit-alerts&feed=cta-bus&from=2026-11-09&to=2026-11-13&view=route&route=82`.
If "Trips observed" moves from about 48% toward 97%, the lead-in trips are being matched, and the app's figures for
these routes need reading again.
