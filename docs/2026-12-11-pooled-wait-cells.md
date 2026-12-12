# Pooling stored wait day cells: with three sums per cell, a Tue to Thu pool of the stored Tue, Wed and Thu cells equals the pool computed from headway pieces, interval included; its quantiles, from the pooled histogram, land within 6.2 s in daytime (measured 2026-12-11)

Tags: `kind:measurement source:mansueto stage:view topic:metrics`

ADR-021 (Proposed, 2026-12-09) pools Tuesday to Thursday for rider waits. Its first draft made `Tue-Thu` a ninth day
type that `cta.waits.wait_cells` computes from headway pieces, because a pool of stored day cells was taken to have no
interval: `WAIT_CELL_COLUMNS` hold each cell's mean and bounds, not the per-date sums the ADR-018 interval is built
from. ADR-017's Consequences already say a pool's mean, even-spacing wait and histogram shares are exact from day cells
and its quantiles are not. This note measures two things for the ADR's revision and the spec it calls for: whether three
more sums per cell give a pool's interval exactly, and how far quantiles from the pooled 60 s histogram land from the
quantiles of the pool computed whole. Not for riders (ADR-002).

## Measurement

In a cloud container on 2026-12-11, on the view built 2026-12-08 (`docs/2026-12-08-routes-8-65-66-waits.md`,
Measurement) and the stored cells of its `comparison_8_66_all_hours` run (routes 8 and 66, `COMPARISON_WINDOW`
2026-03-23 to 2026-07-27, 24 one-hour cells, `source` `mansueto`; 62,892 cells, 2,274,469 histogram rows):

```
python scripts/route_waits.py --routes 8 66 --start 2026-03-23 --end 2026-07-27 --out data/waits/comparison_8_66_all_hours
```

Each Tue to Thu cell (stop key, source, hour) was built two ways:

- **(A) from headway pieces**, as ADR-021's first draft would: `cta.waits.headways`, then `cta.waits.wait_cells` over the
  window with `cta.calendar.day_type` patched to label Wednesday and Thursday dates `Tue`, so each `Tue` cell holds the
  union of the three weekdays' dates.
- **(B) from the stored day cells**: the `Tue`, `Wed` and `Thu` cells of the run, each given three sums over its dates d,
  with x_d the date's rider time (s), M_d its rider-time-weighted wait (x_d × the date's mean wait) and R = ΣM_d / Σx_d
  the cell's `mean_wait_s`:

  ss = Σ(M_d − R·x_d)²,  Q = Σx_d²,  D = Σx_d·(M_d − R·x_d).

  The per-date x_d and M_d (969,521 rows: route 8 548,414, route 66 421,107) were computed with the lines of
  `wait_cells`' Method 7; they reproduce all 62,892 stored cells (`n_days` equal, half-width within 1.3e-11 s). A
  member i of the pool then contributes `n_days`, `n_headways`, `rider_s` (Σx), R_i, ss_i, Q_i, D_i and its histogram:
  - `n_days`, `n_headways`, `rider_s`: summed;
  - mean R′ = Σ `rider_s` × `mean_wait_s` / Σ `rider_s`; even-spacing wait Σ `rider_s` / Σ(`rider_s` / `even_wait_s`);
    shares weighted by `rider_s`;
  - interval: SS′ = Σ_i [ss_i + 2(R_i − R′)·D_i + (R_i − R′)²·Q_i], from M_d − R′x_d = (M_d − R_i x_d) + (R_i − R′)x_d;
    half-width t·√(n/(n − 1)·SS′) / Σx with n = Σ `n_days` and t at `WAIT_INTERVAL_LEVEL`, n − 1 degrees of freedom,
    lower bound floored at 0, as `wait_cells` does;
  - quantiles: the members' histograms as rider seconds per 60 s bin (`share` × `rider_s`), summed, and each quantile
    read linearly within its bin.

| Column of the Tue to Thu cell | (B) against (A) |
|---|---|
| cells | 8,006 and 8,006, all matched; 169 pools lack one of the three weekdays, all at 01:00 to 04:59 (none 06:00 to 19:59) |
| `n_days`, `n_headways` | identical |
| `rider_s`, `mean_wait_s`, `even_wait_s` | relative difference at most 5e-15 |
| `share_over_10_min`, `share_over_15_min` | absolute difference at most 1.4e-11 |
| `mean_wait_lo_s`, `mean_wait_hi_s` (7,895 cells with 2 or more dates) | absolute difference at most 2e-12 s |
| the same interval with SS′ from raw sums (Σ M_d², Σ M_d·x_d, Σ x_d²) | SS′ within 1.4e-11 relative of the centered SS′ in every pool of 2 or more dates; the 20 pools that get SS′ < 0 from cancellation (down to −0.06 s⁴, against exactly 0 centered) all have one date, where the interval is NaN anyway |

| Quantile | 06:00 to 19:59: median, p99, max of abs. difference (s); max relative | All hours: median, p99, max (s) |
|---|---|---|
| `p50_wait_s` | 0.44, 1.39, 1.84; 1.25% | 0.31, 1.40, 28.58 |
| `p75_wait_s` | 0.79, 2.33, 3.06; 1.47% | 0.61, 2.36, 42.86 |
| `p90_wait_s` | 1.07, 3.31, 4.94; 1.13% | 0.95, 3.55, 51.44 |
| `p95_wait_s` | 1.22, 3.91, 6.24; 1.25% | 1.12, 4.37, 54.30 |

The largest all-hours differences are one-date cells at 01:00 to 02:59 whose waits are all under 10 s (route 8 `p95_wait_s`
2.7 to 8.0 s computed whole, 57 s from a histogram whose first bin is 0 to 60 s). The run took 44 s, peak memory 3.5 GB.

## Facts confirmed

- **Three sums per cell make a pool of stored day cells exact, quantiles aside.** With ss, Q and D stored beside each
  cell's `n_days`, `rider_s` and `mean_wait_s`, a pool of cells with the same stop key, source and hour range over
  disjoint sets of dates has the `n_days`, `n_headways`, rider time, mean wait, even-spacing wait, shares and ADR-018
  interval of the pool computed from headway pieces, to float rounding (table). The pool's numbers are those of ADR-021's
  first draft; only where they are computed moves.
- **Centered sums are the safer form, though raw sums held here.** From Σ M_d², Σ M_d·x_d and Σ x_d², SS′ is within
  1.4e-11 relative in every pool of 2 or more dates; only the 20 one-date pools come out negative (no interval there,
  ADR-018 point 1). The centered form gives those exactly 0 and does not subtract large near-equal terms, so it is the one
  to store; nothing here shows raw sums failing where an interval exists.
- **A pool's quantiles, from the pooled 60 s histogram, are within 6.24 s (1.47% at most) in daytime** and within one bin
  (54.3 s) at any hour, the worst in one-date overnight cells with waits under 10 s. ADR-017's Consequences named the
  pooled histogram as the way; this is its error. `WAIT_BIN_S` is 60 s because arrival times resolve to about a minute
  (ADR-014 point 2).
- **Pools of the three weekdays are complete in daytime:** the 169 Tue to Thu cells missing a weekday are all at 01:00
  to 04:59.
- **Derived, not measured here: the sums do not pool across stops or hours.** Two cells that share dates (two stops on
  the same day, or two hours of it) add their per-date terms before squaring, so the pooled sum needs the cross-products
  Σ_d (M_i,d − R_i x_i,d)(M_j,d − R_j x_j,d), which per-cell sums do not hold; such a pool, such as a rider-weighted mean
  over all stops with its interval, needs per-date rows. Pools over disjoint dates (day types, or windows such as months)
  are covered.

## Corrections to earlier notes

- ADR-021 (Proposed) Context, as drafted 2026-12-09: "Pooling stored day cells gives a pool's mean, even-spacing wait and
  histogram shares exactly (ADR-017 consequences) but not its interval, which needs per-date sums (ADR-018 point 1)." True
  of today's `WAIT_CELL_COLUMNS` only: with the three sums per cell the interval pools exactly. The ADR is revised in the
  same commit as this note. ADR-017's Consequences ("quantiles are not, and are recomputed from the pooled histogram or
  headways") stand.

## How to re-check

With the view built and the `comparison_8_66_all_hours` run above in `data/`: get each date's x_d and M_d per stop key
and hour, either from the per-date `wait_cells(h_d, start=d, end=d)` calls of `notebooks/routes_8_65_66_waits.ipynb`
section 5 (e) (its table `D`, which its check ties to the stored cells), or from `wait_cells`' Method 7 lines; form
ss, Q and D per stored cell; pool the Tue, Wed and Thu cells as under Measurement; and compare with
`wait_cells` run with `cta.calendar.day_type` relabelling Wednesday and Thursday as `Tue`. Every column but the
quantiles should agree to about 1e-11; if they do not, check first that the per-date rows still reproduce the stored
cells (a moved `cta.waits` or a rebuilt view), then the pooling arithmetic. Once the spec ADR-021 calls for lands, its
acceptance test is this comparison.
