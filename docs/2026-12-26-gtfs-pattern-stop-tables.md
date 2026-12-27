# Pattern stop tables from every archived GTFS version cover every raw ping of routes 8, 65 and 66 under a regular pid; route 8's buses returned to Halsted on 2026-12-24, four days after the schedule (measured 2026-12-26)

Tags: `kind:measurement source:gtfs source:mansueto source:archive topic:pattern-catalog topic:calendar`

Contains data from [Transitland](https://www.transit.land/terms) (ADR-013). This note measures what `specs/pattern-stop-tables.md` pins (TODO.md
Phase 1, "Dated pattern stop tables from the archived GTFS"; ADR-023 point 2). It extends `docs/2026-11-22-gtfs-history-routes-8-66.md`, which read
22 versions and four pids, to every version, every pattern and every raw ping. Not for riders (ADR-002).

Provenance. Stop lists and dates are CTA's schedule (planned). Raw pings are Bus Tracker fixes saved by Mansueto every 5 minutes, and archive
positions the same feed every 30 to 60 seconds: latitude and longitude observed, `pdist` derived by Bus Tracker.

## Measurement

`notebooks/pattern_stop_tables_prototype.ipynb`. Transitland lists 185 versions of `f-dp3-cta`, 31 of them fetched from 2024-07-11 to 2026-12-17
(2.24 GB, SHA-1 checked). 30 cost one Transitland download each; the newest came from CTA's site, byte-identical.

| Check | Result |
|---|---|
| Versions in force, 2024-07-08 to 2026-12-25 | 28 (26 to 2026-10-27). Three pairs start on the same day (2024-12-16, 2025-09-24, 2026-01-06), each pair with identical patterns |
| Shapes | 1,699 in 31 versions: one stop list each, distances strictly increasing, no stop twice, `stop_sequence` 1 to n |
| Calendars | every trip's service in `calendar.txt`; no added date outside its shape's span |
| Patterns per pid and day | never two; 48 pids (14, 18, 16 on routes 8, 65, 66), 29,147 pattern-days |
| Periods of unchanged stops and distances | 284, holding 16,406 (period, stop) rows |
| Length changes between periods | 27 of 546 ft or more, on 2025-08-17, 2025-09-28, 2025-11-23 and 2026-12-20; all others 145 ft or less |
| Against `getpatterns` of 2026-11-13, 24 pids | 1,356 shared stops, 0 ft apart, same order; 8 (pid, stop) rows only in `getpatterns` |
| Raw fixes, 821 day files, 2024-07-08 to 2026-10-27 | 8,679,723 under 49 pids; 3,377 without a stop list |
| Fixes more than 264 ft past the last stop | 11, plus 11,594 on 9343, 9344 and 9345 |

**Route 8, December 2026** (archive; "on Halsted" is a fix in the closed section, between Grand and Division):

| Chicago time | Pids | Longest `pdist` | Reported where |
|---|---|---|---|
| to 2026-12-19 | 9368, 9376 | 78,783 and 78,219 ft (detour) | on the detour, 832 and 840 fixes on 12-19 |
| 2026-12-20 to 12-22 late morning | 9368, 9376 | 74,685 and 74,194 ft (Halsted) from the start of service on 12-20 | almost no fix in the section: 0 to 16 a day |
| 2026-12-22 10:13 to 12-24 15:02 | 502549, 502550 (temporary) | 78,167 and 78,834 ft (detour) | on the detour, about 1,180 fixes each on 12-23 |
| from 2026-12-24 about 13:30 | 9368, 9376 | 74,685 and 74,172 ft (Halsted) | on Halsted, 383 and 339 fixes on 12-24, 416 and 418 on 12-25 |

**What `pdist` measured while route 8 was off its pattern** (southbound, median of the fixes at each corner, feet; added 2026-12-27):

| Corner | Detour pattern, to 12-19 | Halsted pattern, buses on the detour, 12-20 to 12-22 | Temporary pid, 12-22 to 12-24 | Halsted pattern, buses on Halsted |
|---|---|---|---|---|
| Armitage, before the section | 12,015 | 12,012 | 12,029 | 12,098 |
| Randolph/Washington, past it | 28,602 | 24,515 | 28,610 | 24,514 |
| Harrison | 32,206 | 28,121 | 32,218 | 28,118 |
| 73rd Street | 74,301 | 70,151 | 74,422 | 70,337 |

The 287 southbound trips across the section in the middle period have no fix inside it: 299 s or more between the fixes on either side, median 451 s.

## Facts confirmed
- **`pdist` is a position on the pattern in force, not an odometer.** Past the closed section it lost the detour's extra 4,086 ft on the day the pattern
  switched, while the buses still drove them. So a stop table must follow the pattern's date for distances, and driving decides only whether the stops in
  the section were served. The archive's 180 s pair cap drops all 287 gaps; a 660 s cap (the raw CSVs') would keep 228 and invent arrivals there.

- **The 22 versions of 2026-11-22 were not enough.** They cover every day, but a skipped version (fetched 2024-07-22) has 6661, 6662 and 6982 without
  `512` and `513` (Chicago & Menard, Chicago & Waller) from 2024-07-21 to 2024-08-15, before `18720` and `18721` replaced them. They also keep 28316 from 2026-08-23 to 09-10, which a later version withdrew. Read every version.
- **Every raw ping under a regular pid has a stop list**, route 65's retired patterns included. The 3,377 without one are 3,063 fixes of six temporary
  pids on 2026-10-11 (Chicago Marathon) and 314 in the night of 2024-07-07, before the first version's first day.
- **The lookup needs the service day, not the calendar date.** With a day that starts at 04:00 no other fix is uncovered. By calendar date, 41 owl fixes
  of 4344 and 4353 on 2025-06-15 (01:09 to 03:34) lose their pattern, because its generation ended the evening before.
- **9343, 9344 and 9345 run on about 3,700 ft past their last stop.** `getpatterns` ends 9343 and 9345 at the same stop.
- **The schedule lacks a few stops Bus Tracker serves.** At Halsted & 56th and 57th it dropped `5838` (9368) and `5889` and `17400` (9376) after
  2026-09-19 and has `18871` and `18872` from 2026-12-11, so it holds no stop there in between; `getpatterns` had `18871`, `18872` and `5888` by
  2026-11-13 (also on 8959, 10951 and 9250). `15562`, the start of 4355, is never in the schedule.
- **Route 8's viaduct reopening is dated: buses are on Halsted from the early afternoon of 2026-12-24.** The schedule and Bus Tracker's patterns had
  switched on 2026-12-20. Until 12-22 the pattern was the restored one while the section went unreported, the signature of buses off their pattern
  (playbook gotcha "Bus Tracker stops reporting buses that are off their pattern"). Then the detour ran under temporary pids.
- This is the first measured change on which driving and the schedule differ by more than a day (ADR-014).
- Added 2026-12-27, reviewing the spec. A second implementation of the spec's Method gave the same 16,406 rows, 284 periods, 48 pids and 27 length changes.
  Between periods without a length change no shared stop moves by more than 229 ft. A version is published 1 to 86 days after its first calendar day
  (median 3, 31 versions). The raw day files hold every route, and 190 fixes of routes 8, 65 and 66 fall in the hour the clocks go back, where `read_day`
  gives no time. On archive day 2026-12-08, `cta.archive.impute_arrivals` gave the same 59,594 arrivals from these tables as from `getpatterns`, to the
  same instant; `getpatterns` adds 309, all at `18871`, `18872` and `5888`, the stops the schedule lacks.

## Corrections to earlier notes

- `docs/2026-11-22-gtfs-history-routes-8-66.md`: "one for each service day" holds, but with 28 versions in force the lists of 6661, 6662 and 6982 differ
  for 26 days in July and August 2024. Its other dates for the four main pids stand.
- `docs/2026-12-25-mansueto-raw-vs-parquet.md` left the reopening date unmeasured: 2026-12-24.

## How to re-check

Run `notebooks/pattern_stop_tables_prototype.ipynb`. On an empty `data/` it spends about 30 Transitland downloads and streams 28.6 GB of raw day files,
keeping the three routes' rows. A new feed version moves only days from its first calendar day.
