# Spec: Pooled wait cells from stored day cells

Status: done (implemented 2026-12-22 on branch `claude/sleepy-galileo-qp4v57`; QA in `docs/2026-12-22-pooled-wait-cells-qa.md`)
Owner: Satoru  ·  Date: 2026-12-21  ·  TODO item: Phase 1, Next — "Pooled wait cells from stored day cells"
Tags: `kind:spec source:mansueto stage:view topic:metrics topic:qa-table`

## Question

A rider at a stop at 08:00 on a Tuesday, Wednesday or Thursday should see one wait distribution for the three weekdays
(ADR-021). It should have the mean, even-spacing wait, shares, day count and interval of a cell computed over
all three days' dates at once, and quantiles within a minute of that cell's. Building it from the stored day cells
(`cells.parquet`, `histogram.parquet`) means the `Tue`, `Wed` and `Thu` cells stay the stored data (ADR-017 points 1 and 4)
and a change of pool is an edit of a day list, with no recompute (ADR-021 Consequences). Today a cell holds its mean and
bounds but not the per-date sums the ADR-018 interval is built from, so a pool of stored cells has no interval. Three
centered sums per cell make it exact (`docs/2026-12-11-pooled-wait-cells.md`: 8,006 Tue to Thu cells of routes 8 and 66,
within 2e-12 s of the pool computed from headway pieces). Now: the wait-profile item's Tue to Thu pool and the Phase 2
serving and comparison items take their pools from this function (TODO.md).

## Inputs

| Input | Where | Schema / keys | Notes |
|---|---|---|---|
| Wait cells and histogram | `cta.waits.wait_cells(...)` output, or `cells.parquet` and `histogram.parquet` written by `scripts/route_waits.py` after this spec lands | `WAIT_CELL_COLUMNS` with the three sums (Outputs), `WAIT_HISTOGRAM_COLUMNS` | one call's cells, or several routes' concatenated as the script writes them. Files written before this spec lack the sums: rerun the script |
| Pool day lists | `cta.calendar.WAIT_DAY_POOLS` (new) | pool name → member day types | ADR-021 point 1: the list lives in `cta/calendar.py` beside `DAY_TYPES`, never inline |
| Evidence | `docs/2026-12-11-pooled-wait-cells.md` | the sums, the pooled interval, quantiles from the pooled histogram | its "How to re-check" is the real-data check at the end of Method |

## Outputs

| Output | Path / function | Schema | Grain |
|---|---|---|---|
| Cell sums | `cta.waits.wait_cells` (changed): `WAIT_CELL_COLUMNS` ends with `POOL_SUM_COLUMNS = ["sum_resid_sq", "sum_rider_sq", "sum_rider_resid"]` | float64. Over the cell's `n_days` Chicago dates d, with x_d the date's rider time (s), M_d its rider-time-weighted wait (Σ(e − s)(b − (s + e)/2) over d's pieces, s²) and R the cell's `mean_wait_s` (`specs/wait-time-distribution.md` Method 7): `sum_resid_sq` = Σ(M_d − R·x_d)² (s⁴), `sum_rider_sq` = Σx_d² (s²), `sum_rider_resid` = Σx_d·(M_d − R·x_d) (s³) | one row per cell, as before |
| Pool cells | `cta.waits.pool_cells(cells, histogram, pool: str, *, members: tuple[str, ...] \| None = None) -> (pool_cells, pool_histogram, qa)` | `WAIT_CELL_COLUMNS` and `WAIT_HISTOGRAM_COLUMNS` with dtypes as `wait_cells` returns them (ids, `source` and `day_type` str; hours and counts int64; the rest float64); `day_type` holds `pool`, a value outside `DAY_TYPES`, so pool cells and day cells concatenate into one frame (ADR-021 point 2). QA: `WAIT_QA_COLUMNS`, stages `STAGE_POOL = "wait_pool"` (rows are member cells: in, the cells whose `day_type` is a member; out, the pool cells; reason `REASON_MERGED_INTO_POOL = "merged_into_pool"`) and `STAGE_POOL_MEMBERS = "wait_pool_members"` (rows are pool cells: out, those holding a cell of every member; reason `REASON_MISSING_MEMBER = "missing_member_day_type"`; every pool cell is returned all the same) | pool cells: one row per (STOP_KEY, `source`, `hour_from`, `hour_to`) with at least one member cell, sorted by STOP_KEY, `source`, `hour_from`, `hour_to`. Histogram: one row per pool cell and `WAIT_BIN_S` bin from 0 to its last bin with a positive share, zeros between kept, shares summing to 1, sorted likewise then by `bin_start_s`. QA: per stage, one row per route of `cells` and reason (`cta.qa.qa_rows`), a route with no member cell getting one row with 0 in and 0 out; rows ordered by stage (`wait_pool`, then `wait_pool_members`), then route in sorted string order; `cells` with no rows gives an empty QA table |
| Pool day lists | `cta.calendar.WAIT_DAY_POOLS = {"Tue-Thu": ("Tue", "Wed", "Thu")}` | dict, str → tuple of `DAY_TYPES` values | one entry per adopted pool |
| QA baseline case | `cta.qa_baseline.FIXTURE_CASES["waits_pool_routes8_65_66"]` (Method 8) | `BASELINE_COLUMNS`, key = route | — |
| Docs | `cta/__init__.py`: the `waits` line names `pool_cells` and the three sums, the `calendar` line names `WAIT_DAY_POOLS`. `cta/waits.py` module docstring: "Two steps, each with a QA table" → three, with a `pool_cells` bullet (stages `wait_pool` and `wait_pool_members`); "sources and day types are never pooled (ADR-017)" → `wait_cells` never pools; `pool_cells` builds a pool from stored day cells (ADR-021). `cta/calendar.py`: the module docstring's "Day types" paragraph names `WAIT_DAY_POOLS` (ADR-021); `DAY_TYPES`' comment "ADR-017 point 1: no days pooled" → each day type is one kind of day, and pools are `WAIT_DAY_POOLS` (ADR-021). `docs/playbook.md` pattern "Compute rider waits at a stop": "Cells are never pooled; a Mon to Thu figure pools day cells itself: … quantiles are not (ADR-017 consequences)" → call `cta.waits.pool_cells` (interval included, quantiles within one bin, never across stops or hours). `specs/wait-time-distribution.md` Outputs, "Wait cells" row: the schema gains `POOL_SUM_COLUMNS`, citing this spec (ADR-021 Consequences). TODO.md Phase 1 Next, "Wait profiles by hour and stop by stop": "its interval needs the per-cell sums of the pooled-cells item above, so until that lands the notebook takes it from per-date rows … or shows the pool without one" → the notebook pools with `cta.waits.pool_cells` on a `cells.parquet` rerun with the sums (the all-stops mean still needs per-date rows). The pooled-cells item moves to Done (`/todo`). A dated `docs/` QA note (`/finding`, `kind:qa`) with the fixture QA tables and the real-data check's result (end of Method) | — | — |

## Method

Prior art to copy: `cta/waits.py` `wait_cells`, its Method 7 lines (`per_day`, `resid`, `ss`, the t-interval and its floor
at 0) for Methods 1 and 4, and `_check_columns`, `_strings`, `_empty_cells`, `_empty_histogram`, `_stage_qa`, `_quantiles`
(`_CDF_TOLERANCE`, the flat-stretch rule) for Methods 2, 5 and 6; `cta/calendar.py` `coverage_days` for a QA stage that
counts rows it still returns (Method 6); `cta/qa_baseline.py` `_waits_case` for Method 8;
`docs/2026-12-11-pooled-wait-cells.md` Measurement (B) for the arithmetic; `tests/test_waits.py` `_rows`, `_cells`,
`_assert_cells_schema`, `_assert_additive`.

Preparatory refactor: `cta/qa_baseline.py` `_waits_case`: its build (Mansueto view, `one_source_per_day`, `headways`)
moves into `waits_headways(day) -> (headways, qa)`, cached per day with `functools.lru_cache`; callers do not modify what
it returns. A build takes about 5 s, and the new case (Method 8) and the fixture test then add one instead of four.

Use pandas and numpy, as `wait_cells` does. On the fixture test's input (15,095 member cells, 368,067 histogram rows)
`pool_cells` takes under 5 s. At the note's scale (the 62,892 cells and 2,274,469 histogram rows of one routes 8 and 66
all-hours run over 2026-03-23 to 07-27, `COMPARISON_WINDOW` of `specs/wait-time-real-data.md`) it takes under 30 s;
`/implement` measures both and reports them (the real-data check below).

1. **Cell sums.** In `wait_cells` Method 7, compute two more sums per cell from the same per-(cell, date) frame that
   gives `ss`: Σx_d² and Σx_d·(M_d − R·x_d), with M_d − R·x_d the `resid` already there. Write them with `ss` as
   `sum_resid_sq`, `sum_rider_sq` and `sum_rider_resid`, float64, appended to `WAIT_CELL_COLUMNS` as `POOL_SUM_COLUMNS`.
   Store the centered form, not raw sums (Σ M_d², Σ M_d·x_d): it gives exactly 0 where raw sums cancel to a small
   negative (note, "Centered sums are the safer form"). Every cell carries them; a one-day cell has 0, x², 0. No other
   column and no QA table of `wait_cells` moves.
2. **Inputs.** `pool_cells` raises `ValueError` when:
   - a column of `WAIT_CELL_COLUMNS` is missing from `cells`, or one of `WAIT_HISTOGRAM_COLUMNS` from `histogram`; when the
     missing ones are `POOL_SUM_COLUMNS`, the message names them and says to rerun `scripts/route_waits.py` (cells written
     before this spec);
   - a member cell holds a null in a CELL_KEY column, `n_days`, `n_headways`, `rider_s`, `mean_wait_s`, `even_wait_s`, a
     share or a sum, or a member histogram row a null in a CELL_KEY column, `bin_start_s` or `share`;
   - `pool` is in `DAY_TYPES`; `members` is None and `pool` is not a key of `WAIT_DAY_POOLS`; `members` is given with
     fewer than two values, a repeat, or a value not in `DAY_TYPES`; `pool` is a key of `WAIT_DAY_POOLS` and `members`
     names other days than its entry (in any order);
   - two member rows of `cells` share a CELL_KEY. That is one window's cells passed twice, or the cells of two windows.
     Cells carry no dates, so the function cannot tell disjoint windows from overlapping ones and refuses both (ADR-021
     point 1: "over disjoint dates and refuses any other"; Open question 2);
   - the histogram shares of a member cell do not sum to 1 within `_CDF_TOLERANCE`: its rows are missing, partly missing
     or passed twice;
   - a histogram row of a member day type has no cell in `cells`.

   Ids, `source` and `day_type` may come in as `str` or `object`; they go out as `str`. `cells` with no rows gives
   empty frames and an empty QA table. `cells` with no member cell gives empty frames and a QA table of 0 in, 0 out for
   every route.
3. **Members and keys.** Keep the rows of `cells` and `histogram` whose `day_type` is in `members` (from
   `WAIT_DAY_POOLS[pool]` when `members` is None); ignore the rest, without counting them. Group the member cells by
   STOP_KEY, `source`, `hour_from` and `hour_to`: one pool cell per group, `day_type` = `pool`. Hour ranges match exactly,
   so (6, 20) and (6, 7) are two groups. There is no argument that widens the key. A pool across stops, directions,
   routes, sources or hour ranges would need the cross-products of dates the members share, which the sums do not hold
   (note, "Derived, not measured here"; Out of scope).
4. **Additive columns and interval.** For each pool cell, over its member cells i:
   - `n_days`, `n_headways` and `rider_s` summed;
   - `mean_wait_s` R′ = Σ `rider_s`_i·R_i / Σ `rider_s`_i; `even_wait_s` = Σ `rider_s`_i / Σ(`rider_s`_i / `even_wait_s`_i);
     each share = Σ `rider_s`_i·share_i / Σ `rider_s`_i;
   - SS′ = Σ_i [ss_i + 2(R_i − R′)·D_i + (R_i − R′)²·Q_i], with ss, Q and D the member's `sum_resid_sq`, `sum_rider_sq`
     and `sum_rider_resid` (from M_d − R′x_d = (M_d − R_i x_d) + (R_i − R′)x_d);
     with n = Σ `n_days`, the half-width t·√(n/(n − 1)·SS′) / Σ `rider_s`_i, t the two-sided Student t quantile at
     `WAIT_INTERVAL_LEVEL` on n − 1 degrees of freedom; `mean_wait_lo_s` = max(0, R′ − half-width), `mean_wait_hi_s`
     = R′ + half-width, both NaN when n is 1 (ADR-018 point 1; `specs/wait-time-distribution.md` Method 7);
   - the pool cell's own sums: `sum_resid_sq` = SS′, `sum_rider_sq` = Σ Q_i, `sum_rider_resid` = Σ_i [D_i + (R_i − R′)·Q_i].

   Every column above then equals the cell `wait_cells` computes when the members' day types are read as one, to float
   rounding (note, table). `n_days` adds exactly because a date has one day type (ADR-017 point 1). `n_headways` adds
   exactly unless a headway has pieces in two member day types inside one hour range, which needs a range holding both
   23:00 and 00:00, that is (0, 24): there a headway across midnight counts once per member. Cells carry no headway
   ids, so the sum stands and the acceptance tests pin the difference.
5. **Histogram and quantiles.** For each pool cell and `WAIT_BIN_S` bin from 0 to the last bin any member has, the share
   is Σ_i share_i,b·`rider_s`_i / Σ `rider_s`_i, a member without that bin adding 0. Read each `p<q>_wait_s` of
   `WAIT_QUANTILES` from this histogram, in every pool cell, those with one member included (Open question 3): the
   smallest w whose pooled CDF reaches q, the CDF linear within each bin (waits spread evenly over a bin). A cumulative
   mass within `_CDF_TOLERANCE` × `rider_s` of the target counts as reaching it, and on a flat stretch (zero bins) the
   quantile is its lower end, as `_quantiles` does. Shares come from Method 4, not from the histogram. The quantiles
   land within one bin of those computed whole (note: 6.24 s at most in daytime, 54.3 s at any hour).
6. **QA.** Per route of `cells`, in sorted order, with `_stage_qa`:
   - stage `wait_pool`: rows in, the route's member cells; rows out, its pool cells; `merged_into_pool` = rows in − rows
     out, the member cells folded into a pool cell beside another member (as the Mansueto `dedup` stage counts
     `duplicate_stop_visit`);
   - stage `wait_pool_members`: rows in, the route's pool cells; rows out, those holding a cell of every member;
     `missing_member_day_type`, the rest. These are returned like the others: no cell is dropped for its size (ADR-018
     point 2; playbook "A rule that keeps only narrow intervals keeps the luckiest cells"), and `cta.calendar.coverage_days`
     likewise counts uncovered days it still returns.
7. **Calendar.** Add `WAIT_DAY_POOLS` to `cta/calendar.py` beside `DAY_TYPES` (Thresholds). `pool_cells` reads it when
   `members` is None. A report pool that is not adopted, such as the Mon to Thu comparison with the first results (ADR-017
   Consequences), passes `members` and its own name and says so. Nothing else reads `WAIT_DAY_POOLS` here:
   `scripts/route_waits.py` keeps writing day cells only (ADR-021 point 2 leaves storing pool cells to the Phase 2
   serving item).
8. **QA baseline case.** Add `"waits_pool_routes8_65_66"` at the end of `cta.qa_baseline.FIXTURE_CASES`. For each of
   2025-10-14 and 2025-12-02, take `waits_headways(day)` (the preparatory refactor) and `wait_cells(start=end=day)`. Relabel
   2025-10-14's cells and histogram `day_type` `Wed`, a stand-in member, since both committed fixture days are Tuesdays.
   The case returns the QA table of `pool_cells(cells, histogram, "Tue-Wed", members=("Tue", "Wed"))`, key = route.
   Record it with `/qa --record waits_pool_routes8_65_66` (a new case); no other case moves.

**Real-data check** (in `/implement`'s report, not a test: Rule 3). If `data/` holds the view of
`docs/2026-12-08-routes-8-65-66-waits.md`, first rerun
`python scripts/route_waits.py --routes 8 66 --start 2026-03-23 --end 2026-07-27 --out data/waits/comparison_8_66_all_hours`.
Then pool its cells with `pool_cells(cells, histogram, "Tue-Thu")` and repeat
the note's comparison as its "How to re-check" says. Report:
- pool cells and those missing a member against the note's 8,006 and 169 (all 01:00 to 04:59);
- the largest differences per column against the note's two tables;
- the time `pool_cells` takes against the budget above.

If the view is not in `data/`, say so in the report.

## Thresholds and exclusions

| Name | Value | Evidence (first sentence: the constant's one-line comment) | Sensitivity if changed |
|---|---|---|---|
| `WAIT_DAY_POOLS` (`cta/calendar.py`) | `{"Tue-Thu": ("Tue", "Wed", "Thu")}` | ADR-021 point 1: Tue to Thu's true spread in mean wait is 0% to 3.9% against one weekday's noise of 4.9% to 6.2%; Monday and Friday stay their own (docs/2026-12-08-routes-8-65-66-waits.md). Routes 8 and 66, 2026-03-23 to 07-27, daytime stop-hours, 17 or 18 days a weekday: route 66 0%, route 8 3.6% to 3.9%; a pooled value estimates a weekday's mean better than the weekday's own cell in 9 of 10 direction-windows; Monday's mean wait sits 2% to 12% below Tue and Wed, lower at 91% to 100% of stops | adding Monday raises route 66's spread to 5.6% to 7.5%, adding Friday raises routes 8 and 66's to 3.5% to 7.9% (ADR-021 Context). A change is an edit of this dict, with no recompute, interval included (ADR-021 fallback) |
| `WAIT_INTERVAL_LEVEL`, `WAIT_BIN_S`, `WAIT_QUANTILES`, `WAIT_OVER_MINUTES`, `_CDF_TOLERANCE` (`cta/waits.py`) | unchanged | `specs/wait-time-distribution.md` Thresholds. A pool's quantiles read from the 60 s histogram land within 6.24 s (1.47%) of those computed whole in daytime and 54.3 s at any hour (note). `_CDF_TOLERANCE` also bounds Method 2's share sum, which is within 2.5e-12 of 1 in every fixture cell | a narrower bin tightens pooled quantiles and lengthens every histogram. Without `_CDF_TOLERANCE` one fixture pool cell's `p95_wait_s` lands 93.75 s from the whole cell's, past the one-bin bound |

New exclusions: none. `pool_cells` drops no cell (ADR-018 point 2). `merged_into_pool` and `missing_member_day_type` are
counts, in two new QA stages, `wait_pool` and `wait_pool_members` (Rule 2: this spec, its QA tables and its new `/qa`
case). The refusals of Method 2 are input errors, not exclusions. No QA table of `wait_cells` or `headways` moves, and
no existing `/qa` case.

## Fixtures

None new: `tests/fixtures/mansueto_2025-10-14_routes8_65_66.parquet` and
`tests/fixtures/mansueto_2025-12-02_routes8_65_66.parquet` (both Tuesdays, each cut by Chicago calendar day) with
`tests/fixtures/getpatterns/`, plus hand-built frames. The new `/qa` case is recorded with `--record` (a new case).

How the unmarked numbers were obtained, on 2026-12-21 and 2026-12-22:

- Fixture counts, the `525` cell and the 217,981 histogram rows were measured on the committed fixtures by a scratch
  pandas prototype, not committed. It builds each day through `tests/test_waits.py` `_build(day, None)`,
  `one_source_per_day`, `headways` and `wait_cells` as they are. It forms one-day cells' sums as 0, x² and 0, pools the
  2025-12-02 cells with the 2025-10-14 cells relabelled `Wed` by the note's arithmetic (B), and compares the result with
  `wait_cells` over both days' headways at once (A). Every count and column matched as the fixture test requires; the
  largest quantile difference was 45.53 s (37.42 s over 06:00 to 19:59).
- Hand-built numbers were derived by hand from the formulas of Methods 1, 4 and 5 (in V1 to V4 every wait range starts
  and ends on a minute, so the pooled histogram's CDF is the exact one; V5's and V6's quantiles are read within one bin
  by Method 5). The same prototype checked them, against `wait_cells` with `cta.calendar.day_type` patched to read the pooled
  weekdays as one. The member cells' columns other than the sums (`test_wait_cell_sums`) are what `wait_cells` returns
  today.
- The float tolerances of the sums in `test_pool_fixture_2025` were measured on 2026-12-22 with a second scratch build,
  not committed: Methods 1 to 8 written into a copy of `cta/` from this spec. It passed every hand-built case and every
  fixture number below. The hand-built cases were then run against 48 wrong versions of it (a term, a check, a sort or a
  weight changed), one or more for each *Catches* below: 47 failed a case, and the other, nulls checked on member rows
  only, refuses the same inputs.

## Acceptance tests

New functions in `tests/test_waits.py`, except `test_wait_day_pools` (`tests/test_calendar.py`). Times are Chicago wall
clock, stored tz-aware UTC. Seconds ± 0.01 s, quantiles ± 0.01 s in hand-built cases (each follows from the formulas
exactly), sums to a relative 1e-9, unless a case says otherwise.

No existing assertion changes. `_assert_cells_schema`, `tests/test_route_waits.py` and the fixture test compare with
`WAIT_CELL_COLUMNS`, which gains the three float64 columns, and no QA table moves.

Hand-built defaults: as `tests/test_waits.py` (route `8`, direction `Northbound`, stop `S1`, source `mansueto`, pattern
`P1` at `stop_sequence_index` 1, `service_date` the Chicago date of `arrival_time`). The member cells are
`_cells(view)`: `headways` at its defaults, then `wait_cells` with `start=None`, `end=None` and `hours=None`.
`pool_cells` takes those cells and their histogram with `pool="Tue-Thu"` and `members=None`. A case names only what
differs. Dates are Tuesdays 2025-12-02 and 12-09, Wednesdays 2025-12-03 and 12-10, Thursday 2025-12-04, Monday
2025-12-01 and Friday 2025-12-05, none a holiday. Days of one view are over `MAX_HEADWAY_S` apart, so no headway joins
two of them, except in the one case that crosses midnight on purpose. "Whole" means `wait_cells` of the same view with
`cta.calendar.day_type` monkeypatched to read the pool's other members as its first (`Wed` and `Thu` as `Tue`), the
note's reference (A). Named views:

- **V1**: arrivals every 10 min from 06:00 to 08:00 on Tue 12-02 and Wed 12-03, every 20 min on Thu 12-04 (the three
  days of `test_wait_interval`, on three weekdays).
- **V2**, hour 7: every 10 min from 07:00 to 08:00 on Tue 12-02; 07:00 and 07:30 on Tue 12-09; every 20 min from 07:00
  to 08:00 on Wed 12-03; every 5 min from 07:00 to 07:20 on Wed 12-10; every 15 min from 07:00 to 08:00 on Thu 12-04.
  Its day cells: `Tue` x_d 3,600 and 1,800, R 500; `Wed` x_d 3,600 and 1,200, R 487.5; `Thu` one day, R 450.
- **V3**: every 10 min from 07:00 to 08:00 on Tue 12-02; 07:00, 07:20 and 07:40 on Wed 12-03 (`Wed` rider time 2,400 s).
- **V4**: 07:00, 07:10 and 07:20 on Tue 12-02; 07:40 and 08:40 on Wed 12-03.
- **V5**: every 30 s from 07:00 to 08:00 on Tue 12-02 and on Wed 12-03.
- **V6**: 07:00:00 and 07:10:00.600 on Tue 12-02; 07:49:59.400 and 08:40:00 on Wed 12-03 (600.6 s of rider time each in
  hour 7, `Wed`'s waits from 2,400 s).

V3 to V6 pool with `pool="Tue-Wed"`, `members=("Tue", "Wed")`.

- [ ] `test_wait_day_pools` (hand-built; `tests/test_calendar.py`):
  - `cta.calendar.WAIT_DAY_POOLS` → `{"Tue-Thu": ("Tue", "Wed", "Thu")}`; every member is in `DAY_TYPES`, no key is.
    *Pins:* Method 7; Thresholds, `WAIT_DAY_POOLS`.
- [ ] `test_wait_cell_sums` (hand-built; `wait_cells`):
  - V2 → hour-7 `Tue` cell: `n_days` 2, `sum_resid_sq` 1.0368e12, `sum_rider_sq` 1.62e7, `sum_rider_resid` −1.296e9;
    `Wed`: 2, 3.2805e11, 1.44e7, 9.72e8; `Thu`: 1, 0 (± 1e-6), 1.296e7, 0 (± 1e-6). *Pins:* Method 1. *Catches:* raw
    sums (`Tue` Σ M_d² = 3.7908e12), (Σ x_d)² for Σ x_d² (2.916e7), or headways in place of dates as the unit.
  - V2 → the other columns as `wait_cells` gives them before this spec: `Tue` `mean_wait_s` 500, `mean_wait_lo_s` 0,
    `mean_wait_hi_s` 3888.32, `even_wait_s` 385.71; `Wed` 487.5, 0, 2631.67, 342.86; `Thu` 450, NaN, NaN, 450. *Pins:*
    Method 1, nothing else moves.
  - V1 → each of the six one-day cells (hours 6 and 7): `sum_resid_sq` and `sum_rider_resid` 0 (± 1e-6),
    `sum_rider_sq` 1.296e7 = `rider_s`². *Pins:* Method 1.
  - `WAIT_CELL_COLUMNS[-3:]` → `POOL_SUM_COLUMNS`; V2's cells pass `_assert_cells_schema` (the sums float64). *Pins:*
    Outputs.
- [ ] `test_pool_inputs` (hand-built; Method 2), in turn:
  - V1's cells without `POOL_SUM_COLUMNS` → `ValueError` whose message names `sum_resid_sq` and
    `scripts/route_waits.py`. *Pins:* Method 2. *Catches:* NaN intervals from a `cells.parquet` written before this
    spec.
  - V1's cells concatenated with themselves, its histogram once → `ValueError`. *Pins:* Method 2, a repeated key.
    *Catches:* `n_days` 6 and an interval narrowed by counting each date twice. (With the histogram doubled too, the share
    sum refuses it first and hides a missing key check.)
  - every 10 min from 07:00 to 08:00 on Tue 12-02 and on Tue 12-09, cut into cells by two calls,
    `wait_cells(start=end="2025-12-02")` and `wait_cells(start=end="2025-12-09")` → each call's cells pool alone (one
    pool cell, `n_days` 1); the two concatenated → `ValueError`. *Pins:* Method 2, two windows (Open question 2).
  - V1 with `pool="Mon-Fri"` and `members=None`; `pool="Tue"` with `members=("Tue", "Wed")`; `members` `("Tue",)`,
    `("Tue", "Tue")` and `("Tue", "Weds")` with `pool="Report"`; `pool="Tue-Thu"` with `members=("Mon", "Tue")` → each
    `ValueError`; `pool="Tue-Thu"` with `members=("Thu", "Wed", "Tue")` → the frames of `members=None`. *Pins:* Method 2.
    *Catches:* a pool named like a day type, or a published pool name on other days.
  - V1's histogram without its `Wed` rows; without one `Tue` bin; with its `Tue` rows twice; and plus one `Tue` row at
    hour 9 (no such cell) → each `ValueError`. *Pins:* Method 2. *Catches:* quantiles read from a partial or doubled
    histogram.
  - V1 with a null in one `Tue` row, in turn, in every column Method 2 lists for `cells` and for `histogram` → each
    `ValueError`. *Pins:* Method 2. *Catches:* a check that leaves out one column (`even_wait_s`, a share, `sum_resid_sq`),
    whose NaN then spreads into the pool.
  - V1's cells and histogram with ids, `source` and `day_type` cast to `object` → the same pool frames as from `str`,
    dtypes checked. *Pins:* Method 2.
  - the cells and histogram of `wait_cells` on no headways → empty pool frames with `WAIT_CELL_COLUMNS` and
    `WAIT_HISTOGRAM_COLUMNS` and their dtypes, and an empty QA table with int64 counts; the cells of every 10 min from
    07:00 to 08:00 on Mon 12-01 alone → empty pool frames and, for route `8`, a `wait_pool` and a `wait_pool_members` row
    of 0 in, 0 out. *Pins:* Method 2. *Catches:* a crash on a route with no member.
- [ ] `test_pool_grouping` (hand-built; Method 3):
  - V1 → two pool cells, (6, 7) and (7, 8), `day_type` `Tue-Thu` in both frames, `n_days` 3 each; `WAIT_CELL_COLUMNS` and
    `WAIT_HISTOGRAM_COLUMNS` with their dtypes, sorted as Outputs says; histogram shares sum to 1 per pool cell.
    *Pins:* Method 3; Outputs.
  - every 10 min from 07:00 to 08:00 on Tue 12-02 at `S1` and on Wed 12-03 at `S2` → two hour-7 pool cells, `n_days` 1
    each. *Pins:* Method 3. *Catches:* grouping by route and direction without the stop.
  - the same at `S1` `Northbound` and `S1` `Southbound` → two pool cells. *Pins:* Method 3. *Catches:* grouping by stop
    id alone.
  - the same at `S1`, Tuesday `mansueto` and Wednesday `mansueto_raw` → two pool cells, one per source. *Pins:* Method 3.
    *Catches:* pooling sources (ADR-017).
  - V1's cells with `hours=None` and with `hours=[(6, 20)]`, concatenated with their histograms → three pool cells in the
    order (6, 7), (6, 20), (7, 8); the (6, 20) cell `n_days` 3, `rider_s` 21,600. *Pins:* Method 3, exact hour ranges;
    Outputs, the sort. *Catches:* matching on `hour_from` alone, which pools (6, 7) with (6, 20).
  - V1 plus every 10 min from 06:00 to 08:00 on Mon 12-01 and Fri 12-05 → the same two pool cells as V1 alone. *Pins:*
    Method 3, non-members ignored.
- [ ] `test_pool_cell_stats` (hand-built; Method 4):
  - V1 → hour-7 pool cell: `n_days` 3, `n_headways` 15, `rider_s` 10,800, `mean_wait_s` 400, `even_wait_s` 360,
    `mean_wait_lo_s` 0, `mean_wait_hi_s` 830.3 ± 0.1 (the three-Tuesday cell of `test_wait_interval`), `sum_resid_sq`
    7.776e11, `sum_rider_sq` 3.888e7, `sum_rider_resid` 0 (± 1e-3). *Pins:* Method 4. *Catches:* leaving out the
    (R_i − R′)²·Q_i term, which gives a zero-width interval from members of one day each.
  - V2 → `n_days` 5, `n_headways` 18, `rider_s` 13,800, `mean_wait_s` 482.61, `even_wait_s` 383.33, `mean_wait_lo_s`
    221.42, `mean_wait_hi_s` 743.80, `share_over_10_min` 0.304348 (7/23), `share_over_15_min` 0.130435 (3/23) (± 1e-6),
    `sum_resid_sq` 1.348305e12, `sum_rider_sq` 4.356e7, `sum_rider_resid` −3.944348e8 (relative 1e-6). *Pins:* Method 4.
    *Catches:* leaving out the D term (`mean_wait_hi_s` 747.22) or the Q term (741.95), t on the 3 members (2 degrees of
    freedom) instead of the 5 days, or an unweighted mean of member means (479.17).
  - V2 → every column but the quantiles equal to the whole cell (relative 1e-9, NaN in the same places, counts exact).
    *Pins:* Method 4; the TODO item's acceptance.
  - every 10 min from 07:00 to 08:00 on Tue 12-02 and on Wed 12-03, `pool="Tue-Wed"`, `members=("Tue", "Wed")` →
    `n_days` 2, `mean_wait_lo_s` = `mean_wait_hi_s` = 300. *Pins:* Method 4, two alike days. *Catches:* raw sums stored in
    place of centered ones.
  - 22:00, 22:20 and 23:50 on Tue 12-02, then 00:10 and 00:30 on Wed 12-03, `hours=[(0, 24)]`, `pool="Tue-Wed"`,
    `members=("Tue", "Wed")` → `n_headways` 5 (`Tue` 3 + `Wed` 2), against 4 whole; `n_days` 2, `rider_s` 9,000 and
    `mean_wait_s` 1,860 equal to the whole cell. *Pins:* Method 4, `n_headways` summed, the one column that differs from
    the whole cell.
  - 07:00 and 07:10 on Tue 12-02 alone → a pool cell with `n_days` 1 and both bounds NaN. *Pins:* Method 4. *Catches:* a
    t quantile on 0 degrees of freedom.
- [ ] `test_pool_quantiles` (hand-built; Method 5):
  - V3 → histogram of 20 bins, share 0.08 at `bin_start_s` 0 to 540 and 0.02 at 600 to 1,140; `p50_wait_s` 375, `p75`
    562.5, `p90` 900, `p95` 1,050. *Pins:* Method 5. *Catches:* shares averaged without rider-time weights (`p50` 400),
    or member quantiles averaged by rider time (`p50` 420).
  - V4, hour 7 → histogram of 60 bins: 0.05 at 0 to 540, 0 at 600 to 2,340, 0.025 at 2,400 to 3,540; `p50` 600, `p75`
    3,000, `p90` 3,360, `p95` 3,480. *Pins:* Method 5, the flat stretch and `_CDF_TOLERANCE`. *Catches:* interpolating
    across the flat stretch (1,500), taking its upper end (2,400), or a float sum of ten 0.05 shares falling short of 0.5
    (2,400).
  - V5 → hour-7 histogram of one bin, `bin_start_s` 0, share 1; `p50` 30, `p75` 45, `p90` 54, `p95` 57, read linearly
    within the bin, against 15, 22.5, 27 and 28.5 whole: each within `WAIT_BIN_S`. *Pins:* Method 5, quantiles from the
    pooled histogram. *Catches:* copying or averaging the members' exact quantiles.
  - V5's Tuesday alone (every 30 s from 07:00 to 08:00 on Tue 12-02) → one hour-7 pool cell with one member, `n_days` 1,
    histogram of one bin (`bin_start_s` 0, share 1), `p50` 30, `p75` 45, `p90` 54, `p95` 57, against the `Tue` cell's
    own 15, 22.5, 27 and 28.5. *Pins:* Method 5, one rule for every pool cell (Open question 3). *Catches:* copying a
    one-member pool cell's quantiles from its member.
  - V6 → hour-7 histogram of 51 bins, `p50` 660 against 600.6 whole. *Pins:* Method 5, `_CDF_TOLERANCE` on rider seconds.
    *Catches:* leaving it out: half the rider time falls short of the target in float, and `p50` jumps the flat stretch
    to 2,400.
  - V2 → the pool histogram equal to the whole cell's (same bins, shares ± 1e-9), and `p50` to `p95` 407.14, 693.75,
    1,005 and 1,177.5, equal to the whole cell's. *Pins:* Method 5. *Catches:* dropping the bins a shorter member lacks.
  - each case above → shares sum to 1 per pool cell, and bins run from 0 to the last positive one. *Pins:* Method 5;
    Outputs.
- [ ] `test_pool_qa` (hand-built; Method 6, the QA-table test):
  - every 10 min from 07:00 to 08:00 at route `8` `S1` on Tue 12-02, Wed 12-03 and Mon 12-01, at route `8` `S2` on Tue
    12-02, and at route `66` `S1` on Mon 12-01 → QA rows, in this order: (`wait_pool`, `66`, 0, 0, None, 0),
    (`wait_pool`, `8`, 3, 2, `merged_into_pool`, 1), (`wait_pool_members`, `66`, 0, 0, None, 0), (`wait_pool_members`,
    `8`, 2, 0, `missing_member_day_type`, 2); both route 8 pool cells are returned. *Pins:* Method 6; Outputs, the QA
    grain and order. *Catches:* dropping incomplete pool cells, counting the Monday cells in rows in, leaving out a route
    with no member, or ordering by route before stage.
  - V2 → (`wait_pool`, `8`, 3, 1, `merged_into_pool`, 2), (`wait_pool_members`, `8`, 1, 1, None, 0). *Pins:* Method 6.
  - each case → `WAIT_QA_COLUMNS`, int64 counts, per route and stage reasons summing to rows in − rows out
    (`_assert_additive`).
- [ ] `test_pool_fixture_2025` (`tests/fixtures/mansueto_2025-10-14_routes8_65_66.parquet`,
  `tests/fixtures/mansueto_2025-12-02_routes8_65_66.parquet`, `tests/fixtures/getpatterns/`; spans Methods 1 to 6 and 8).
  Each day D's cells are `waits.wait_cells(h, start=D, end=D)` with `h` from `cta.qa_baseline.waits_headways(D)`.
  - → 7,370 cells on 2025-10-14 (route 66 3,195, route 8 4,175) and 7,725 on 2025-12-02 (66 3,315, 8 4,410), all `Tue`
    with `n_days` 1; `sum_rider_sq` = `rider_s`² (relative 1e-12); `sum_resid_sq` ≤ 1e-6 and |`sum_rider_resid`| ≤
    1e-3 (measured: 3.5e-18 and 6.7e-6 at most). *Pins:* Method 1 on real rows.
  - the two days' cells and histograms concatenated as they are → `ValueError`. *Pins:* Method 2, a repeated key.
  - 2025-12-02's cells and histogram with 2025-10-14's relabelled `Wed`, `pool="Tue-Wed"`, `members=("Tue", "Wed")` →
    7,769 pool cells (66 3,315, 8 4,454), 443 of them with one member (66 120, 8 323). *Pins:* Methods 3 and 6.
  - against the whole cells, `wait_cells` of the two days' headways concatenated with `start="2025-10-14"`,
    `end="2025-12-02"` (all `Tue`):
    - the same 7,769 keys in the same order; `n_days` equal (7,326 cells with 2, 443 with 1) and `n_headways` equal;
    - `rider_s`, `mean_wait_s` and `even_wait_s` within a relative 1e-12; shares within 1e-10;
    - bounds within 1e-9 s, NaN in the same 443 cells; the three sums within a relative 1e-9 or 1e-3 absolute
      (measured: `sum_resid_sq` 7.5e-13 relative, `sum_rider_sq` equal, `sum_rider_resid` 1.2e-5 absolute);
    - the histograms the same 217,981 rows in the same order, shares within 1e-9;
    - every quantile within `WAIT_BIN_S` of the whole cell's (measured: 45.53 s at most, 37.42 s over 06:00 to 19:59;
      93.75 s without `_CDF_TOLERANCE`).

    *Pins:* Methods 4 and 5 on real rows.
  - the pool cell (`66`, `Eastbound`, `525`), hour 8 → `n_days` 2, `n_headways` 25, `rider_s` 7,200, `mean_wait_s` 249.74,
    `mean_wait_lo_s` 211.64, `mean_wait_hi_s` 287.84, `even_wait_s` 158.06. *Pins:* Method 4 on real rows.
  - its QA → `wait_pool`: route 66 6,510 in, 3,315 out, `merged_into_pool` 3,195; route 8 8,585, 4,454, 4,131.
    `wait_pool_members`: route 66 3,315 in, 3,195 out, `missing_member_day_type` 120; route 8 4,454, 4,131, 323. Per
    route and stage, reasons sum to rows in − rows out. `cta.qa_baseline.diff_qa` finds no difference from
    `fixture_qa("waits_pool_routes8_65_66")`, compared as `test_waits_fixture_2025_12_02` does. *Pins:* Methods 6 and 8.

## Out of scope

- Writing or storing pool cells from `scripts/route_waits.py` or anywhere else (ADR-021 point 2: the Phase 2 serving item
  decides); computing `Tue-Thu` as a ninth day type from headways (ADR-021's first draft, replaced by its revision).
- Pools across stops, directions, routes, sources or hour ranges, such as a rider-weighted mean over all stops with an
  interval: those need per-date rows (note, "Derived, not measured here").
- Pooling windows of the same day type: cells carry no dates (Open question 2); adding dates to cells.
- Deduplicating `n_headways` across member day types; copying a member's exact quantiles (Open question 3); intervals on
  quantiles or shares; a finer histogram to tighten pooled quantiles.
- Travel-time pools (ADR-021 point 4); the archive re-test of the pool (ADR-021 point 5).
- Editing DECISIONS.md (the owner's); the wait-profile notebook itself; rewriting `data/` outputs
  from tests (Rule 4); any change to `headways`, to `wait_cells` beyond Method 1, to `cta.views` or to an adapter.
- Rider text about pools (ADR-002); displays saying a cell pools three weekdays (Phase 2 frontend).
- Handling the view's source gotchas again (playbook entries tagged `source:mansueto stage:view`, such as "Mansueto raw day
  files are calendar days, not service days" and "A pid list built from a few sampled days misses event days and
  occasional patterns"): `headways` and `wait_cells` deal with them before cells exist (`specs/wait-time-distribution.md`),
  and `pool_cells` reads cells only. A pool inherits its members' caveats, event days and Mansueto's midnight duplicates
  among them (TODO.md Later).

## Open questions

None open. The owner answered all three on 2026-12-21 and 2026-12-22.

1. **ADR-021 is accepted** (2026-12-21), so `WAIT_DAY_POOLS` lands with `Tue-Thu` as written. The other option was an
   empty dict, with every caller passing `members`.
2. **Pools of windows are refused for now** (2026-12-22). ADR-021's Consequences say the function also serves "any union
   of … windows over disjoint dates". This spec refuses a repeated cell key, which rules windows out: cells carry no
   dates, so the function cannot tell disjoint windows from overlapping ones, or one window's cells passed twice, and an
   overlap counts its dates twice in `n_days`, the mean and the interval without any error. ADR-021's Decision requires
   disjoint dates and refuses any other pool, so this is a stricter reading of it, not a reversal. Pooling windows
   needs each cell's dates (its first and last Chicago date, say), a change to the cell schema and an overlap check, and
   is left to a later spec, if the Phase 2 serving item or the Phase 3 refresh builds windows from stored cells. Windows
   of different sources never pool in any case: `source` is in the key.
3. **One quantile rule for every pool cell** (2026-12-22). A pool cell with one member reads its quantiles from the
   pooled histogram like any other, up to one bin off its member's exact quantiles, as ADR-021's Decision says;
   copying the member's was declined. The error comes from cells with little rider time, not from the member count:
   on the fixture pool of Method 8 (measured 2026-12-21 with a scratch prototype of Methods 4 and 5), the largest
   quantile difference from the pool computed whole is 45.5 s in one-member cells and 37.4 s in two-member cells (a
   daytime cell of 9 headways), so copying would fix only part of it. A finer histogram or stored exact quantile points
   is the fix if overnight quantiles come to matter, and is out of scope here.
