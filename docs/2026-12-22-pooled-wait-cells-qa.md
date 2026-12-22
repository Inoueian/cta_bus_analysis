# Pooled wait cells on the two routes 8, 65, 66 fixture days: 15,095 member cells → 7,769 pool cells, 443 missing a member (measured 2026-12-22)

Tags: `kind:qa source:mansueto stage:view topic:qa-table topic:metrics`

The QA record of `specs/pooled-wait-cells.md`, implemented as `cta.waits.pool_cells` with `cta.calendar.WAIT_DAY_POOLS`
(ADR-021) and three sums per wait cell. It records the new `/qa` case `waits_pool_routes8_65_66` (a new case, so no
existing row moved), the fixture comparison and the timings. The real-data check of the spec was not run.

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

## Facts confirmed

- **The tolerance on the quantile target is load-bearing.** Without `_CDF_TOLERANCE` in `pool_cells`' quantile rule, the
  hand-built case V6 reads `p50_wait_s` 2,400 s instead of 660 s, and one fixture pool cell's `p95_wait_s` lands 93.75 s
  from the whole cell's. Both tests fail.
- **The real-data check is still open.** `data/` did not hold the view of `docs/2026-12-08-routes-8-65-66-waits.md` in this
  container, so the 8,006 and 169 counts and the note's two difference tables were not repeated with `pool_cells`.

## How to re-check

`python -m pytest tests/test_waits.py -k pool` and `python scripts/qa.py`. For the real data, with the view in `data/`:
`python scripts/route_waits.py --routes 8 66 --start 2026-03-23 --end 2026-07-27 --out data/waits/comparison_8_66_all_hours`,
then `pool_cells(cells, histogram, "Tue-Thu")` and the comparison under "How to re-check" of
`docs/2026-12-11-pooled-wait-cells.md`.
