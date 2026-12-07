# CTA runs holiday service on a weekend holiday's observed weekday, not the weekend date: 2026-07-03 at Sunday level, 2026-07-04 at Saturday level (measured 2026-12-07)

Tags: `kind:measurement source:mansueto topic:calendar`

The playbook gotcha "Holidays and archive outages are flags, not drops" left open whether CTA runs its Sunday schedule on
the observed weekday of a weekend holiday ("a Sunday-like trip count on that day would show it"). On 2026-12-07 the owner
quoted CTA's schedules page and pointed at CTA's Independence Day 2026 release, and decided that `day_type` returns
`holiday` on dates of observance. This note measures what ran, for ADR-019, `specs/wait-time-distribution.md` Method 1
(`cta.calendar.day_type`) and `cta.calendar.cta_holidays`.

## Sources and their provenance

| Source | Who produced it, how it reached us | Kind | What it says |
|---|---|---|---|
| CTA schedules page, `https://www.transitchicago.com/schedules/` | CTA; quoted by the owner 2026-11-13, re-read 2026-12-07 | planned | "Sunday schedules apply on New Year's Day, Memorial Day, Independence Day, Labor Day, Thanksgiving and Christmas (and/or on their dates of observance)." |
| CTA release, `https://www.transitchicago.com/depend-on-cta-to-get-you-to-all-the-independence-day-celebrations-holiday-service-schedule-in-effect-july-3-to-july-5/`, dated 2026-07-02 | CTA; read 2026-12-07 | planned | "On Friday 7/3, CTA will operate on a Sunday/Holiday schedule in observance of Independence Day and will resume regularly scheduled service on Sat. 7/4 and Sun. 7/5." The title says "holiday service schedule in effect July 3 to July 5"; the body is the specific statement |
| Mansueto parquets (below) | Bus Tracker positions, stop arrivals imputed by Mansueto; read by range requests 2026-12-07 | observed, imputed | rows per day, tables below |

The two CTA statements and the rows agree.

## Measurement

Six parquets, the two patterns with the most rows of each route on the 2025-12-02 fixture: route 8 `9368` and `9376`,
route 65 `6656` and `6657`, route 66 `6662` and `6665`. Every row group spans the whole history (gotcha "Mansueto row groups
are not time-ordered"), so the `bus_stop_time` column chunk of every row group was range-read (47 to 119 MB per pattern,
about 550 MB per pass, three passes); no other column and no file in full. Rows were counted per Chicago wall date of
`bus_stop_time`, which is naive Chicago wall time (gotcha "Mansueto `bus_stop_time` is naive Chicago wall time, not UTC").
The parquet fills every stop of a pattern for each trip, so rows on a pattern move with trips on it. A day is compared
with the same weekday and with Sundays in the surrounding weeks of the same route, never across routes: the two-pattern
totals are not a route's whole service (route 8's Saturdays sit below its Sundays here).

Saturday holiday, Independence Day 2026. Rows per day, both patterns summed; the ranges are 2026-06-07 to 2026-07-19 without
07-03 and 07-04 (5 Fridays, 5 Saturdays, 7 Sundays):

| Route | Fri 2026-07-03 | Fridays | Sat 2026-07-04 | Saturdays | Sundays |
|---|---|---|---|---|---|
| 8 | 15,179 | 21,680 to 22,868 | 11,766 | 11,827 to 13,370 | 15,505 to 16,321 |
| 65 | 5,931 | 8,823 to 9,558 | 11,495 | 8,748 to 10,657 | 6,124 to 6,897 |
| 66 | 16,197 | 21,032 to 23,612 | 21,986 | 18,063 to 21,295 | 15,674 to 16,423 |

Sunday holidays, Christmas 2022 and New Year's Day 2023. Daily totals do not separate weekday from Sunday service in these
weeks on routes 65 and 66, so the morning is used: a weekday schedule has a peak, a Sunday one does not. Rows from 05:00 to
08:59; the ranges are 2022-12-01 to 2023-01-19 without 12-24, 12-25, 12-26, 12-31, 01-01 and 01-02 (27 Mon to Thu,
5 Sundays):

| Route | Mon 2022-12-26 | Mon 2023-01-02 | Mon to Thu | Sundays | Sun 2022-12-25 | Sun 2023-01-01 |
|---|---|---|---|---|---|---|
| 8 | 2,115 | 2,303 | 2,937 to 3,995 | 2,081 to 2,339 | 2,093 | 2,202 |
| 65 | 679 | 688 | 1,238 to 1,810 | 666 to 694 | 694 | 702 |
| 66 | 1,739 | 1,742 | 1,570 to 2,963 | 1,332 to 1,759 | 1,617 | 1,712 |

On route 8 the daily totals agree: 14,186 and 14,342 against 16,542 to 21,043 on Mon to Thu and 11,903 to 15,733 on Sundays.
These six patterns have no rows from 2021-12-01 to 2022-01-19, so New Year's Day 2022 (a Saturday, observed Friday
2021-12-31) cannot be measured on them.

## Facts confirmed

- A Saturday holiday's holiday service runs on the Friday before: 2026-07-03 ran Sunday-level service on routes 8, 65 and
  66, as CTA's release planned.
- The Saturday itself runs Saturday service: 2026-07-04 is in or above the Saturday range on all three routes and far
  above Sunday on 65 and 66, as the release planned ("resume regularly scheduled service on Sat. 7/4"). The rows above the
  Saturday range on 65 and 66 fit the release's added service to fireworks and festivals; not checked further. One case.
- A Sunday holiday's holiday service runs on the Monday after: 2022-12-26 and 2023-01-02 ran Sunday-level mornings on routes
  8 and 65; route 66's weekday and Sunday morning ranges overlap and do not decide.
- So a "date of observance" follows the federal rule (Saturday to the Friday before, Sunday to the Monday after), and a
  weekday holiday is its own date. Not yet measured: a Saturday Christmas or New Year's Day, where CTA's "and/or" leaves room
  for Sunday service on both days. The next are Christmas 2027 (Saturday, observed Friday 2027-12-24) and New Year's Day 2028
  (Saturday, observed Friday 2027-12-31, a date in the year before the holiday); the archive will hold both.

## Corrections to earlier notes

- Playbook gotcha "Holidays and archive outages are flags, not drops": its open question is answered here; the entry is
  updated.
- ADR-017 point 2 ("Observed weekdays of a weekend holiday are not flagged and keep their weekday… 2026-07-03 counts as
  `Fri`"): amended by ADR-019.
- `cta.calendar.cta_holidays` returns 2026-07-04 and not 2026-07-03, and no observed date in any year. It changes with
  `specs/wait-time-distribution.md` Method 1 (ADR-019); until then `calendar_flag` flags the weekend date.
- `docs/2026-12-01-route-65-wait-uncertainty.md`, day table: its `Fri` row (4 days) includes 2026-07-03, a Sunday-service
  day; its `holiday` row is 2026-07-04, a Saturday-service day; its `Sat` row (3 days) lacks 2026-07-04. Under ADR-019,
  `Fri` holds 3 days, `Sat` 4, and `holiday` is 2026-07-03. The Mon to Thu rows, on which its coverage results rest, do not
  change. Not recomputed.
- `docs/2026-11-13-routes-8-65-66-eda.md`, "Structure and sample sizes (2026-05-01 to 2026-07-27)": it names no holiday
  exclusion, so its Friday cells count 2026-07-03 as a Friday. Not recomputed.

## How to re-check

Per pattern: `cta.mansueto.parquet_url`, `http_head` for the size, then a read-only file object whose `readinto` calls
`cta.mansueto.http_range`, wrapped in `io.BufferedReader` and passed to `pyarrow.parquet.ParquetFile`; for every row group,
`read_row_group(i, columns=["bus_stop_time"])`, keep the window, count by `dt.date` (and by `dt.hour` in 5 to 8 for the
morning). One pass per pattern takes 10 to 35 s. Compare the day with the same weekday and with Sundays of the surrounding
weeks on the same route. For archive days (2026-09-28 on), count runs per service date and route in the run-level view
instead. If a Saturday holiday is found to run Sunday service on the Saturday as well, ADR-019's rule for the weekend date
changes: a new ADR, and `cta_holidays` and its tests follow.
