# The wait interval holds less well at the service edges: 84% coverage at 3 or 4 days, and an effective day count does not fix it (measured 2026-12-05)

Tags: `kind:measurement source:mansueto topic:metrics topic:thresholds`

`docs/2026-12-01-route-65-wait-uncertainty.md` measured the coverage of the day-level interval on the mean wait for hours
06:00 to 19:59 only. A review of `specs/wait-time-distribution.md` asked whether it holds at the start and end of service,
where a day can bring very little rider time to an hour cell while the t-quantile still counts it as a whole day, and
whether counting effective days instead would help. This note answers both. It is evidence for `WAIT_INTERVAL_LEVEL` in that
spec and for Method 2 (f) of `specs/wait-time-real-data.md`.

## Measurement

`notebooks/route_65_wait_uncertainty.ipynb` section 10: route 65, July 2026, Mansueto, the stop-hour cells with all 15 Mon to
Thu days (2,049 in 06:00 to 19:59, 796 at the edges, 00:00 to 05:59 and 20:00 to 23:59), 150 random subsets of k days per cell
(seed 1). Coverage is the share of draws whose interval contains the 15-day value, with the specified t-quantile (n − 1
degrees of freedom) and with one using the effective day count (Σx)² / Σx², x being each day's rider time in the cell.

| Hours | k days | Covers, n − 1 | Covers, effective days | Median width ratio | Draws over 1.5 times wider |
|---|---|---|---|---|---|
| 06:00 to 19:59 | 3 | 89.6% | 89.6% | 1.00 | 0.3% |
| 06:00 to 19:59 | 4 | 90.1% | 90.2% | 1.00 | 0.2% |
| 06:00 to 19:59 | 6 | 93.2% | 93.2% | 1.00 | 0.1% |
| 06:00 to 19:59 | 8 | 95.6% | 95.6% | 1.00 | 0.0% |
| Edges | 3 | 84.4% | 84.6% | 1.00 | 1.2% |
| Edges | 4 | 84.0% | 84.2% | 1.00 | 0.4% |
| Edges | 6 | 88.0% | 88.1% | 1.00 | 0.0% |
| Edges | 8 | 90.0% | 90.0% | 1.00 | 0.0% |

A 4-of-15 subset overlaps the value it is compared with, so all of these flatter the interval a little.

## Facts confirmed

- **The edges cover about 5 points less.** 84% at 3 or 4 days and 90% at 8, against 90% and 96% in the daytime.
- **Unequal days are not the cause.** The effective day count moves coverage by 0.2 points at most and leaves the median
  width unchanged; days with little rider time are rare (over every July hourly cell with two days or more, 1% of the 14,260
  daytime cells and 3% of the 5,841 edge cells have an effective count under 80% of their days). Few headways an hour and skewed waits are the likely cause; not tested.
- **So the interval keeps its formula,** and its coverage is stated by hour range wherever it is shown.

## How to re-check

Run `notebooks/route_65_wait_uncertainty.ipynb` end to end; section 10 prints the table and the 1% and 3% shares.
