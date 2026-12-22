# Pooled wait cells on the two routes 8, 65, 66 fixture days: 15,095 member cells → 7,769 pool cells, 443 missing a member (measured 2026-12-22)

Tags: `kind:qa source:mansueto stage:view topic:qa-table topic:metrics`

The QA record of `specs/pooled-wait-cells.md`, implemented as `cta.waits.pool_cells` with `cta.calendar.WAIT_DAY_POOLS`
(ADR-021) and three sums per wait cell. It records the new `/qa` case `waits_pool_routes8_65_66` (a new case, so no
existing row moved), the fixture comparison, the timings and the spec's real-data check.

## Measurement

`tests/fixtures/mansueto_2025-10-14_routes8_65_66.parquet` and `tests/fixtures/mansueto_2025-12-02_routes8_65_66.parquet`
with `tests/fixtures/getpatterns/`, each day through `cta.qa_baseline.waits_headways` and `cta.waits.wait_cells`. Both are
Tuesdays, so 2025-10-14's cells are relabelled `Wed` and pooled as `"Tue-Wed"`, `members=("Tue", "Wed")`.
`python scripts/qa.py waits_pool_routes8_65_66` prints the table.

| route | stage | rows in | rows out | reason | count |
|---|---|---:|---:|---|---:|
| 66 | `wait_pool` | 6,510 | 3,315 | `merged_into_pool` | 3,195 |
| 8 | `wait_pool` | 8,585 | 4,454 | `merged_into_pool` | 4,131 |
| 66 | `wait_pool_members` | 3,315 | 3,195 | `missing_member_day_type` | 120 |
| 8 | `wait_pool_members` | 4,454 | 4,131 | `missing_member_day_type` | 323 |

`tests/test_waits.py` `test_pool_fixture_2025` compares the 7,769 pool cells with `wait_cells` over both days' headways at
once and passes at the spec's tolerances. Route 65 has no cells on these dates (`run_list_incomplete`), so the case has no
row for it.

| `pool_cells` input | Cells | Histogram rows | Time (s, 3 runs, cloud container) | Budget |
|---|---:|---:|---|---|
| the fixture case | 15,095 | 368,067 | 0.47 to 0.52 | under 5 s |
| the fixture case copied 7 times under new stop ids (synthetic) | 105,665 | 2,576,469 | 2.7 to 3.2 | under 30 s at 62,892 and 2,274,469 |

## Real-data check

Run later the same day in the cloud container. The view was rebuilt for routes 8 and 66 only (17 pids, a filtered copy of
`notebooks/routes_8_65_66_pids.json`, the committed getpatterns files, so no API call; 24 min):

```
python scripts/route_run_level.py --source mansueto --fetch --pids-file <the filtered pid list>
python scripts/route_waits.py --routes 8 66 --start 2026-03-23 --end 2026-07-27 --out data/waits/comparison_8_66_all_hours
```

The view holds 29,037,238 rows on route 8 and 27,550,730 on route 66, which with route 65's 13,085,453 makes the
69,673,421 of `docs/2026-12-08-routes-8-65-66-waits.md`. The run gave the note's 62,892 cells and 2,274,469 histogram rows.
`pool_cells(cells, histogram, "Tue-Thu")` (B) was then compared with `wait_cells` with Wednesday and Thursday dates
relabelled `Tue` (A), as `docs/2026-12-11-pooled-wait-cells.md` does.

| Column | (B) against (A) |
|---|---|
| cells | 8,006 and 8,006, same keys; 169 miss a weekday (8: 150, 66: 19), all at 01:00 to 04:59 |
| `n_days`, `n_headways` | identical |
| `rider_s`, `mean_wait_s`, `even_wait_s` | relative difference at most 4.4e-15 |
| shares over 10 and 15 min | absolute difference at most 1.4e-11 |
| interval bounds (7,895 cells) | absolute difference at most 2.1e-12 s |
| `sum_resid_sq`, `sum_rider_sq` | relative difference at most 1.4e-14 |
| `sum_rider_resid` | absolute difference at most 0.0011 s³ (relative differences are large only where the value is near 0) |
| histogram | the same 338,616 rows; shares within 6.0e-11 |

| Quantile | 06:00 to 19:59: median, p99, max of abs. difference (s); max relative | All hours: median, p99, max (s) |
|---|---|---|
| `p50_wait_s` | 0.44, 1.39, 1.84; 1.25% | 0.31, 1.40, 28.58 |
| `p75_wait_s` | 0.79, 2.33, 3.06; 1.47% | 0.61, 2.36, 42.86 |
| `p90_wait_s` | 1.07, 3.31, 4.94; 1.13% | 0.95, 3.55, 51.44 |
| `p95_wait_s` | 1.22, 3.91, 6.24; 1.25% | 1.12, 4.37, 54.30 |

Both quantile tables equal the note's. `pool_cells` took 0.76 to 0.83 s on this input (62,892 cells, 2,274,469 histogram
rows), against the spec's budget of 30 s.

## Facts confirmed

- **The tolerance on the quantile target is load-bearing.** Without `_CDF_TOLERANCE` in `pool_cells`' quantile rule, the
  hand-built case V6 reads `p50_wait_s` 2,400 s instead of 660 s, and one fixture pool cell's `p95_wait_s` lands 93.75 s
  from the whole cell's. Both tests fail.
- **`pool_cells` reproduces the note on real data:** the same 8,006 pools and 169 incomplete ones, every column but the
  quantiles to float rounding, and quantiles within the note's figures.

## How to re-check

`python -m pytest tests/test_waits.py -k pool` and `python scripts/qa.py`. For the real data, with the view in `data/`:
`python scripts/route_waits.py --routes 8 66 --start 2026-03-23 --end 2026-07-27 --out data/waits/comparison_8_66_all_hours`,
then `pool_cells(cells, histogram, "Tue-Thu")` and the comparison under "How to re-check" of
`docs/2026-12-11-pooled-wait-cells.md`.
