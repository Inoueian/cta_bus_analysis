# Transit Almanac on route 66, 2026-11-09 to 11-13: 8.4 mph, 48% on time, 1.9 min excess wait, 88% of trips observed; its trip join loses almost nothing (measured 2026-12-03)

Tags: `kind:measurement source:archive source:gtfs stage:view topic:metrics`

The owner asked for Transit Almanac (MisterClean/gtfsrt-dashboard, `docs/2026-12-03-gtfsrt-dashboard-review.md`)
to be run on route 66. Until now nothing in the repo was a CTA number from that app. It ran in headless Chromium in
the cloud session, on the build deployed 2026-12-03 02:23 UTC (`docs/2026-12-03-transit-almanac-cta-schedule-mirror.md`),
over the five weekdays of 2026-11-09 to 11-13. Every figure below is **derived by their app** from the Transit
Alerts archive (observed positions) and CTA's timetable (planned), and we did not recompute it. There are two
exceptions, our own checks: the scheduled-trip counts and the one-day join check. It serves the excess-wait item
(Phase 3) as a reference point and the stack ADR as a demonstration. It is not a comparison with our pipeline:
`cta.archive` reads only the v1 NDJSON days, so we have no route 66 waits for these days (TODO.md Foundation,
"Archive adapter reads the v2 manifest"). Our route 66 first results (`docs/2026-11-20-routes-8-65-66-first-results.md`)
come from Mansueto data through 2026-07 and are not compared with these.

## Measurement

- **The run.** Playwright's Chromium, through the session proxy, with a persistent profile (playbook pattern "Run
  Transit Almanac on CTA days").
  - It opened `https://transitalmanac.app/?source=chicago-transit-alerts&feed=cta-bus&from=2026-11-09&to=2026-11-13&days=wk`
    and pressed "Analyze 5 days". The app downloaded 132 MB of archive files and finished within the script's 9.5-minute
    budget.
  - Route page: `&view=route&route=66`. Its text and its four CSV exports were saved for each direction.
- **Days.** Monday to Friday, with no `known_gaps` window and no CTA holiday. They had 2,822 to 2,880 of 2,880 polls
  in the manifest.
- **Our checks.** Scheduled trips per day, from both mirrored CTA versions (`calendar`, `calendar_dates`, `trips`
  for `route_id` 66). For 2026-11-13, the archive's bus day file:
  `positions/bus/2026/11/2026-11-13.cfc5f320….parquet`, 24,311,230 bytes, SHA-256 and 2,149,607 rows as in the
  manifest. Its route 66 runs were matched to the newer version's trips on (pid, first scheduled departure), the
  primary rule of their `bus_trip_matches`, without its fallbacks.

Route 66, the app's headline figures (whole route, five days):

| Figure | Value | The app's own detail |
|---|---|---|
| Operating speed | 8.4 mph | 8.8 scheduled |
| Peak against midday | −7% | 95% interval −9% to −4%; midday 8.1, peak 7.5 mph |
| On-time performance | 48% | 13% late, 39% early, at timepoints, n = 117,659 |
| Trips observed | 394 a day | 87.8% of 449 scheduled |
| Excess wait | 1.9 min | 13% bunched, 24% after a gap, n = 112,791 headways |
| Run time, median | 69 min | 79 min at the 90th percentile, 69 min scheduled |

By direction:

| | Westbound, to Chicago & Austin | Eastbound, to Navy Pier |
|---|---|---|
| Trips observed | 1,014 of 1,158 scheduled (88%) | 957 of 1,087 (88%) |
| Patterns | 8 | 8 |
| Main pattern | pid 6665: 70 stops, 9.3 mi, 707 complete runs | pid 6662: 69 stops, 9.5 mi, 713 complete runs |
| Slowest stretch at peak | 4.6 mph, Chicago & Michigan to Wells & Huron, 0.51 mi | 4.9 mph, Milwaukee & Erie to Grand & Kingsbury, 0.53 mi |

The app labels patterns "—". Its main-pattern stop lists equal `tests/fixtures/getpatterns/getpatterns_6665.json`
and `getpatterns_6662.json` stop for stop.

Selected hours, from the hourly CSV exports. Speeds are measured against scheduled; headways are actual against
scheduled, averaged over stops with service every 15 minutes or better.

| Hour | Westbound mph | Westbound on time / late | Westbound headway, min | Westbound bunched / gaps | Eastbound mph | Eastbound on time / late | Eastbound headway, min | Eastbound bunched / gaps |
|---|---|---|---|---|---|---|---|---|
| 7–8 AM | 9.5 / 9.7 | 54% / 7% | 6.5 / 6.3 | 8% / 21% | 7.9 / 8.2 | 52% / 3% | 4.2 / 3.8 | 14% / 27% |
| 8–9 AM | 8.8 / 8.8 | 55% / 8% | 6.9 / 6.4 | 9% / 22% | 7.3 / 7.6 | 50% / 14% | 4.7 / 4.2 | 14% / 28% |
| noon–1 PM | 8.1 / 8.2 | 48% / 5% | 8.1 / 7.1 | 8% / 29% | 7.7 / 8.1 | 53% / 6% | 7.7 / 7.0 | 8% / 25% |
| 4–5 PM | 6.7 / 7.3 | 44% / 24% | 4.8 / 4.3 | 20% / 29% | 7.6 / 8.1 | 47% / 32% | 6.6 / 6.2 | 22% / 26% |
| 5–6 PM | 7.1 / 7.4 | 38% / 34% | 4.3 / 3.8 | 20% / 26% | 7.7 / 8.0 | 47% / 33% | 6.3 / 5.8 | 22% / 30% |

The whole CTA bus network, the app's day-by-day table:

| Day | Speed, mph | Peak, mph | On time | Trips observed | Trips scheduled | Share | Capture gaps |
|---|---|---|---|---|---|---|---|
| Mon, Nov 9 | 10.1 | 9.1 | 58% | 16,802 | 19,264 | 87% | none |
| Tue, Nov 10 | 9.9 | 8.8 | 58% | 16,731 | 19,294 | 87% | 20 min |
| Wed, Nov 11 | 10.2 | 9.5 | 58% | 17,170 | 19,297 | 89% | none |
| Thu, Nov 12 | 10.0 | 9.0 | 58% | 17,149 | 19,294 | 89% | 10 min |
| Fri, Nov 13 | 10.0 | 9.2 | 58% | 17,005 | 19,295 | 88% | none |

At peak, route 66 is the 11th slowest of all routes (7.5 mph). Route 124 Navy Pier is the slowest, at 5.7.

## Facts confirmed

- **The app's scheduled trips are CTA's timetable exactly.** Route 66 has 230 + 215 trips on Monday and 232 + 218
  on Tuesday to Friday, in both mirrored versions. That is 1,158 westbound and 1,087 eastbound over the five days,
  449 a day: the app's figures.
- **The unobserved 12% is missing from the archive, not lost in the join.** On 2026-11-13 the archive holds 402
  route 66 runs of that service day: (pid, vehicle, first scheduled departure). No two scheduled trips share a
  (pid, first departure).
  - The primary rule matches 401 runs to exactly one trip and leaves one unmatched: pid 4355 at 08:28:30, 32 fixes.
  - The matched runs cover 396 of the 450 scheduled trips (206 westbound, 190 eastbound). The app's one-day exports
    list 398 trips (205 and 193), which its fallbacks and runs into the next day's file can explain.
  - So about 54 scheduled trips that day have no archive run under their own key.
- **The app reads both CTA versions for a date both cover.** For 2026-11-09 it fetched the tables of `v1:1ea4c069…`
  and `v1:9286560d…`. Which one it uses is decided in `chooseSchedule`, which we did not read. For route 66 on these
  days the two give the same trips.
- **CSV exports use metres and seconds, whatever the header says.**
  - "Headway, min" and "Scheduled headway, min" hold seconds: 956.6 for a 15.9-minute headway.
  - "Mean deviation" is in seconds (52.204 shows as +0:52).
  - "Along the route" and "Gap to next stop" are in metres (192 shows as 630 ft).
  - "Speed, mph" is in mph.
- **The numbers need three hosts.** Every number and chart loads from `transitalmanac.app`,
  `data.transitalmanac.app` and `data.chicagotransitalerts.app`. The basemap comes from `tiles.openfreemap.org`,
  which answers curl with 200 here. In the first runs the page said "The street basemap could not load" and drew
  speeds without streets; a later screenshot showed street labels. The cause, a timing or WebGL matter in
  headless Chromium, is not established, and it touches no number.

## How to re-check

Re-run the pattern "Run Transit Almanac on CTA days" with the URL above. Analysed days stay in the browser profile,
so a fresh profile re-downloads them. A new deploy can move every figure. A different headline with the same asset
names means the archive days changed, and the archive says its days are immutable
(`docs/2026-11-20-archive-retention.md`). For the scheduled counts, count route 66 trips active on each date in
`trips` joined to `calendar` and `calendar_dates` of either mirrored version.
