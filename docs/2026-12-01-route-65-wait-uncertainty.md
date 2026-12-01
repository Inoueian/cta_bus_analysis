# Route 65 waits from few service days: a day-level interval holds about 90% to 96%, and a width gate keeps the luckiest cells (measured 2026-12-01)

Tags: `kind:measurement source:mansueto topic:metrics topic:thresholds`

Under ADR-016 a wait cell is one day of the week, and `RETIRED_PID_FREE_FROM` starts route 65 at 2026-07-01, so a route 65
cell from the Mansueto history holds 3 or 4 service days. The wait spec's first draft gated cells on 30 headways, which almost
no route 65 cell reaches. The owner asked for numbers and a way to state the uncertainty instead of a gate. This note measures
both. It is the evidence for `WAIT_INTERVAL_LEVEL` in `specs/wait-time-distribution.md`, for `MIN_DAYS_FOR_COMPARISON` in
`specs/wait-time-real-data.md`, and for ADR-017. Not for riders (ADR-002).

## Measurement

- **Source.** The parquets of route 65's seven `getpatterns_ok` pids (6656, 6657, 6655, 3213, 6652, 6653, 3258), fetched
  2026-12-01 into `data/mansueto/`, through `cta.views.run_level_from_mansueto_with_qa` with patterns from the committed
  `getpatterns` copies. 840,744 arrivals, service dates 2026-04-27 to 2026-07-27; the pattern join drops 20 rows.
- **Method.** The wait spec's: arrivals per stop key in time order across service dates; pairs over 7,200 s are not waits;
  rider time cut at UTC hour boundaries into pieces whose waits are uniform; per service day d, rider time `x_d` and
  wait numerator `M_d`; mean R = ΣM / Σx; 95% half-width t(0.975, n − 1) · √(n/(n − 1) · Σ(M_d − R·x_d)²) / Σx.
  Daytime is 06:00 to 19:59 Chicago. `notebooks/route_65_wait_uncertainty.ipynb` holds the code and outputs.
- **Check.** The first results' Mon to Thu July waits reproduce at one decimal: 12.7 and 12.9 min mean, 8.9 and 7.5 even
  spacing (`docs/2026-11-20-routes-8-65-66-first-results.md`).

Route 65, July 2026, daytime, mean wait ± 95% half-width (minutes) [days]:

| Day | 65 E, Fullerton & Grand (`15516`) | 65 W, Grand & Cicero (`821`) |
|---|---|---|
| Mon–Thu pooled | 12.7 ± 0.6 [15] | 12.9 ± 0.8 [15] |
| Mon | 12.2 ± 1.3 [4] | 12.6 ± 3.0 [4] |
| Tue | 13.1 ± 1.7 [3] | 12.7 ± 0.9 [3] |
| Wed | 12.1 ± 2.1 [4] | 12.1 ± 1.4 [4] |
| Thu | 13.4 ± 1.8 [4] | 14.2 ± 2.7 [4] |
| Fri | 12.7 ± 2.6 [4] | 12.1 ± 2.8 [4] |
| Sat | 9.6 ± 2.7 [3] | 12.7 ± 4.4 [3] |
| Sun | 11.3 ± 3.5 [4] | 11.8 ± 3.0 [4] |
| holiday (2026-07-04) | 8.0 [1] | 9.7 [1] |

How often an interval from k of the 15 Mon to Thu days contains the 15-day value. The 2,049 stop-hour cells are every route 65
stop and daytime hour with all 15 days, 150 random subsets per k (seed 1); "kept" are the draws a rule "half-width at most 25%
of the mean" would keep:

| k days | Daytime cell, reference stops (every subset) | Stop-hour cells, all draws | Kept by the 25% rule | Covered among kept |
|---|---|---|---|---|
| 3 | 94% and 97% | 90% | 33% | 70% |
| 4 | 92% and 98% | 90% | 45% | 79% |
| 6 | — | 93% | 67% | 90% |
| 8 | 95% and 100% | 96% | 84% | 95% |

At 15% the kept draws are covered in 56% (3 days) to 90% (8 days); at 40%, 80% to 95%. A 4-of-15 subset overlaps the value
it is compared with, so these coverages flatter the interval a little.

## Facts confirmed

- **A 3- or 4-day cell says something.** Over all route 65 stops, the median daytime half-width is 2.6 min (20% of the mean)
  and the median hourly one 3.3 min (32%). At the reference stops a 3- or 4-day daytime estimate lies within −9% to +11% of the
  15-day one (5th to 95th percentile of subsets).
- **The day is the unit.** The day-to-day coefficient of variation of a cell's mean wait has a median of 0.11 for daytime
  cells and 0.18 for hourly ones (75th percentiles 0.14 and 0.28). At a CV of 0.15 a 25% half-width needs 4 days; at 0.25 it
  needs 7; at 0.40, 13. A count of headways does not measure this: one day's headways share its traffic and bunching.
- **A width rule selects lucky cells.** With 3 or 4 days, the cells whose intervals look narrow are mostly those whose days
  happened to agree, so their intervals cover 70% to 79%, against 90% overall. From 8 days the selection stops mattering (95%).
- **More months add days but not the same quantity.** June adds 4 or 5 of each weekday, May and June together 8 or 9, and
  they halve the intervals, but the Mon to Thu mean moves by month: east 10.9 (May), 12.0 (June), 12.7 (July); west 13.2, 12.7, 12.9. East
  rises while the share of runs missing under retired pids falls (5.08% to 7.50% before June, 1.55% in June, none in July),
  the opposite of what the missing runs would cause.
- **The long gaps weigh more than the sample size.** 11.6% (east) and 14.1% (west) of daytime Mon to Thu rider time sits in
  headways over 45 minutes, on all 15 days; over the shorter headways alone the mean is 10.2 and 9.6 min against 12.7 and
  12.9. An interval over days says nothing about whether those gaps are real (TODO.md Later, route 65's recurring gaps).
- **Westbound Thursdays may differ.** Grand & Cicero westbound is 14.2, 13.6 and 14.4 min on Thursdays in the July,
  June-to-July and May-to-July windows, against 12.1 to 12.8 on the other weekdays. One stop and one direction; not tested.
- **Cutting at local hours fails.** `pd.Timestamp.floor("h")` on 2025-11-02 01:30 Chicago, CDT or CST, raises `ValueError`;
  cutting at UTC hour boundaries puts both halves of the repeated hour in one hour-1 cell (playbook gotcha).

## Corrections to earlier notes

- The review of `specs/wait-time-distribution.md` on 2026-12-01 estimated 10 to 16 headways per route 65 weekday-hour cell at
  the reference stops; measured, the median is 17 and 6 of 140 cells reach 30. The conclusion (almost none pass a 30-headway
  gate) stands.

## How to re-check

Run `notebooks/route_65_wait_uncertainty.ipynb` end to end. It fetches any of the seven parquets missing from
`data/mansueto/` (about 335 MB) and needs no API call. Section 3 must reproduce 12.7 and 12.9; sections 5 and 6 give the
coverage and width tables. If the Mansueto files moved past 2026-07-28 (`cta.calendar.source_freshness`), the windows here
still hold, but check the row count of section 1 first.
