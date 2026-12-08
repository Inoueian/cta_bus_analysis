# Spec: Wait-time script and the first read of the real view

Status: draft
Owner: Satoru  ·  Date: 2026-12-01 (split from `specs/wait-time-distribution.md`); revised through 2026-12-08 (`git log specs/wait-time-real-data.md` has the history).  ·  TODO item: Phase 1, Next — "Wait-time script and the first read of the real view"
Tags: `kind:spec source:mansueto stage:view topic:metrics topic:qa-table`

## Question

What do routes 8, 65 and 66 wait on real data, and does the method hold up there? This is the first run of the run-level
reader (`specs/run-level-reader.md`) and of `cta.waits` (`specs/wait-time-distribution.md`) on the rebuilt view. It confirms
the reader's QA, reproduces the first results' waits from day cells, adds the raw-CSV period after the Mansueto edge, and
measures two things the earlier decisions left open: whether Mon to Thu are alike (ADR-017 point 4), and whether the interval
on the mean wait holds its level where days are plenty (ADR-018; measured so far only on route 65,
`docs/2026-12-01-route-65-wait-uncertainty.md`).

## Inputs

| Input | Where | Schema / keys | Notes |
|---|---|---|---|
| Run-level view | `data/route_run_level/` rebuilt with today's `scripts/route_run_level.py`, `--source mansueto` without `--no-validity` (stop windows applied, `specs/mansueto-stop-validity.md`, in the script since 2026-11-28) and `--source mansueto_raw`; the commands are those of `docs/2026-11-20-routes-8-65-66-view-rebuild.md`, which predates the windows. The note records the build date and commands | `cta.views.RUN_LEVEL_COLUMNS` | read only through `cta.views.read_run_level` |
| Wait functions | `cta.waits.headways`, `cta.waits.wait_cells` | `specs/wait-time-distribution.md` | defaults, including `hold_archive` |
| Reference values | `docs/2026-11-20-routes-8-65-66-first-results.md` wait tables; windows and stops from `notebooks/routes_8_65_66_first_results.ipynb` cell 1 (`WAIT_WINDOWS`, `WAIT_COMPARE`, `REF_STOPS`) | route, direction, stop id, mean and even wait, riders waiting over 15 min | Mon to Thu, headways with midpoint 06:00 to 19:59 |

## Outputs

| Output | Path / function | Schema | Grain |
|---|---|---|---|
| Script | `scripts/route_waits.py --root data/route_run_level --routes 8 65 66 --start --end [--hours 6-20] [--index <pinned manifest>] [--pattern-cache data/cta_api_cache] [--out data/waits/<start>_<end>/]`; `main(argv)` | `cells.parquet` (`WAIT_CELL_COLUMNS`, dtypes as `cta.waits.wait_cells`), `histogram.parquet` (`WAIT_HISTOGRAM_COLUMNS`, same), `qa.csv` (`WAIT_QA_COLUMNS`), read back with `pd.read_csv(path, dtype={"route": "str", "stage": "str", "rows_in": "int64", "rows_out": "int64", "reason": "str", "count": "int64"})`: without it route `8` comes back `int64`, and a header-only file comes back `object` | cells and histogram: as `cta.waits`, routes in `--routes` order, each route's rows in `wait_cells`'s order. QA: per route in `--routes` order, the stages `primary_source`, `wait_arrivals`, `headways`, `wait_cells` in that order, each with `cta.qa.qa_rows`'s rows (one per non-zero reason, one null-reason row when nothing dropped). A route gets a stage's rows only when that stage's input for it has a row: no row in the padded window, no QA row at all; every row dropped by the reader, only `primary_source`; no kept arrival, `wait_arrivals` and a 0-in, 0-out `headways`, no `wait_cells`. Counts include the padded days (Method 2), so `wait_cells` counts their headways as `no_rider_time` |
| Notebook | `notebooks/routes_8_65_66_waits.ipynb`, Findings cell | — | — |
| Note | `docs/<date>-routes-8-65-66-waits.md` (`/finding`) | — | — |
| Pinned estimate | `specs/run-level-reader.md` Method 2: the ~1.3M `primary_source_absent` rows replaced by the measured count | — | — |
| Docs | `specs/run-level-reader.md` notes at the end, "Not yet run on real data: the ~1.3M raw rows…" (the measured count, and this note); `specs/wait-time-distribution.md` Method, "the caller splits anything larger" (the caller raises over `MAX_WINDOW_DAYS` instead); the TODO.md item (`/todo` closes it) | — | — |

## Method

Prior art to copy: `scripts/archive_run_level.py` (playbook "Add a CLI entry point": argparse, a docstring `-h` prints) and
`scripts/route_run_level.py` (its QA as CSV); `notebooks/route_65_wait_uncertainty.ipynb` sections 3 to 5 (the reproduction
and the coverage draws) and 10 (the service edges); `notebooks/routes_8_65_66_first_results.ipynb` section 1 (a reproduction
that ends in an `assert`); `tests/test_run_level_reader.py` `test_read_run_level_layout` and `_write_layout` (a root under
`tmp_path`).

Methods 1 to 5 are `scripts/route_waits.py`; Methods 6 and 7 are the notebook and the note, run once on `data/`.

1. **Window.** Raise `ValueError` before reading or creating anything when `--start` to `--end`, both inclusive, spans more
   than `MAX_WINDOW_DAYS` days, or `--end` is before `--start`: whole-history runs need a chunking this spec does not define.
2. **Read.** For each route of `--routes` in turn, call `read_run_level(root, routes=[route], start=start − 1 day,
   end=end + 1 day, columns=WAIT_INPUT_COLUMNS, index=index)`, `index` being the JSON file `--index` names (none when absent).
   The padding makes a late-evening run filed under `end` + 1 and a post-midnight one filed under `start` − 1 neighbours of
   the window's arrivals (playbook gotchas on Mansueto's next-day run ids and the raw CSVs' midnight split). One route at a
   time bounds memory (`MAX_WINDOW_DAYS`). Budget: a 92-day call for route 8 or 66, about 2.0M arrivals, takes under 2 minutes
   and 4 GB, Methods 2 to 5 together (estimate; measure on `data/`, then pin: `headways` and `wait_cells` took about 18 s on
   2.9M arrivals, `docs/2026-12-07-wait-time-fixture-qa.md`).
3. **Patterns.** Build `pattern_stops` with `cta.bustracker.pattern_stops_table` of the view's pattern ids and
   `--pattern-cache`. Make no API call: a pid missing from the cache raises that function's `FileNotFoundError`.
4. **Waits.** Call `headways(view, pattern_stops, index=index)` with the default `hold_archive` (the script has no switch for
   it), then `wait_cells(h, start=start, end=end, hours=hours)`, `hours` being `--hours` as one tuple (`6-20` is
   `[(6, 20)]`; absent, `None`). While `ARCHIVE_HELD_BACK` holds, no archive arrival reaches the pairing, so passing `index`
   here changes nothing yet and no case can see it; it is passed for the day the hold lifts.
5. **Write.** Concatenate cells, histograms and QA tables over routes in `--routes` order, the QA of each route being the
   reader's `primary_source` stage, then `wait_arrivals`, `headways` and `wait_cells` (Outputs gives which stages a route
   gets), and write `cells.parquet`, `histogram.parquet` and `qa.csv` (no index column) under `--out`, creating it, and
   nothing anywhere else.
6. **Report**, in the notebook, on the rebuilt view (checked by the owner's reading of the Findings cell, not by pytest:
   Open questions):
   - (a) the reader's QA over the whole root, which pins the ~1.3M of `specs/run-level-reader.md` Method 2: one
     `read_run_level(root, routes=[route], start=, end=, columns=["route"], index=index)` call per route and calendar year,
     `index` the pinned manifest the script runs take, the QA tables summed with `cta.qa.stage_totals(qa, by=["route"],
     call_keys=["route", "year"])` (exact: the reader labels each route, service date and source on its own); never one
     whole-root read (the windowed Mansueto view is 69,673,421 rows, playbook "Read the run-level view for an analysis").
     Say whether the root holds a `source=archive/` folder;
   - (b) the first results' wait table (Mon to Thu, `DAYTIME_HOURS`, `FIRST_RESULTS_WINDOWS`, its reference stops) pooled
     from the four day cells: mean = Σ `rider_s` × `mean_wait_s` / Σ `rider_s`, even = Σ `rider_s` ÷ Σ(`rider_s` /
     `even_wait_s`), riders waiting over 15 min = Σ `rider_s` × `share_over_15_min` / Σ `rider_s`, exact because all three
     are additive in rider time. The cell `assert`s mean and even within `REPRODUCE_TOLERANCE_MIN` of the note; the share is
     shown beside the note's, without a tolerance;
   - (c) the first results' year-apart table for routes 8 and 66, the same way, over `YEAR_APART_WINDOWS` (route 66's
     2026 side is July only, not `FIRST_RESULTS_WINDOWS`);
   - (d) waits from the raw CSVs, 2026-08-13 to 2026-09-27, by day of the week, labelled `mansueto_raw`, over
     `DAYTIME_HOURS` only: late-night raw-CSV numbers wait for stitching across day files (playbook "Mansueto raw day files
     are calendar days, not service days");
   - (e) whether Mon to Thu are alike, on routes 8 and 66 over `COMPARISON_WINDOW` (route 65 is left out: its 3 or 4 days
     cannot tell a weekday effect from noise): per stop key and each hour of `DAYTIME_HOURS` (one-hour cells), over cells
     with at least `MIN_DAYS_FOR_COMPARISON` days on both sides, z = (mean A − mean B) / √(se A² + se B²), se =
     (`mean_wait_hi_s` − `mean_wait_s`) / t, t = `scipy.stats.t.ppf((1 + WAIT_INTERVAL_LEVEL) / 2, n_days − 1)` (the upper
     bound, as the lower one is floored at 0); per route, direction and weekday pair (the six Mon to Thu pairs and the four
     Fri pairs), the share of cells with |z| > `Z_FLAG`, against about 5% if the days are alike. Cells of one stop share
     days, so the shares are descriptive, not a test. Set no threshold for "alike"; the owner decides whether a pooling ADR
     follows. ADR-017 point 4 names a different benchmark (Open questions);
   - (f) the interval's coverage on routes 8 and 66, as the route 65 note measured it: per weekday type, every stop-hour
     cell with all of that weekday's days in `COMPARISON_WINDOW`, `DRAWS` random subsets of each size in `SUBSET_DAYS`
     (seed `DRAW_SEED`), the share whose interval contains the all-days value, overall and among subsets whose half-width is
     at most `WIDTH_RULE_CHECK` of the mean, reported separately for `DAYTIME_HOURS` and the service edges (route 65: 90% to
     96% against 84% to 90%, `docs/2026-12-05-route-65-interval-edge-hours.md`). State beside each size the share of the
     reference's days a subset holds (8 of 12 is 67%; route 65's 8 of 15 was 53%): the more a subset overlaps its
     reference, the more the coverage flatters the interval (route 65 note).
7. **Note.** State the results in the Findings cell and a dated note (`/finding`), with these caveats:
   - short-turns are invisible in Mansueto and trip ends are extrapolated (playbook gotcha);
   - a run can span the overnight layover (on 2025-10-14 one 9368 run dated 2025-10-13 has 64 arrivals from 00:01 to
     04:58);
   - on the fixture days 11.3% and 11.6% of consecutive arrivals at a stop are under a minute apart, an upper bound on
     bunching from imputation;
   - route 65's July waits carry its recurring gaps (12% to 14% of daytime rider time);
   - on 28 raw-CSV days route 65 has 0.6% to 1.8% of its fixes under pids the view lacks (29292, 28316;
     `docs/2026-11-15-routes-8-65-66-run-level-qa.md`), which `RETIRED_PID_FREE_FROM` does not cover;
   - the Mon to Thu means of route 65 move by month (10.9, 12.0, 12.7 min east, May to July), so a window spanning months
     averages a moving quantity;
   - until the adapter drops them, Mansueto's midnight duplicates put a phantom bus in the cells of about 22:00 to 01:00
     (`docs/2026-12-05-mansueto-midnight-duplicate-trips.md`; (b), (c), (e) and (f) are daytime and barely touched);
   - the raw CSVs, like the archive, leave arrival holes where fix pairs are over their cap (660 s), so a raw-CSV headway can
     span a missed arrival (`docs/2026-12-03-gtfsrt-dashboard-review.md` method table; playbook "Archive arrivals go missing
     where fix pairs are over 180 s apart…");
   - where a padded day has no rows the window can use, the window's first or last overnight headway is lost: 2026-08-12 has
     no declared source, and 2026-09-28 belongs to the archive (the reader drops its raw-CSV rows, and `headways` holds archive
     rows back), so (d) loses the headways across 2026-08-13 00:00 and 2026-09-28 00:00 (daytime cells untouched);
   - the interval covers the sampling of days only, not runs missing from the view or gaps that may be artefacts, and its
     measured coverage at few days is about 90% at 3 or 4 days over 06:00 to 19:59 and 84% at the service edges (ADR-018
     point 4), updated by (f).

## Thresholds and exclusions

`MAX_WINDOW_DAYS` is a constant of `scripts/route_waits.py`; the others are named at the top of the notebook. None is a
published exclusion.

| Name | Value | Evidence | Sensitivity if changed |
|---|---|---|---|
| `MAX_WINDOW_DAYS` | 92 | the longest window the report needs is 88 days (`COMPARISON_WINDOW`); route 65's 92 days are 840,744 arrivals (route 65 note), routes 8 and 66 about 2.4 times as many (estimate: their two main parquets are 2.4 times route 65's in bytes) | a longer window raises instead of running out of memory; raise it with a measurement |
| `DAYTIME_HOURS` | (6, 20) | the EDA's and first results' daytime span | changes which headways (b) and (c) clip |
| `REPRODUCE_TOLERANCE_MIN` | 0.1 | route 65 measured: equal at one decimal (`docs/2026-12-01-route-65-wait-uncertainty.md`); routes 8 and 66 an estimate: only headways across 06:00 and 20:00 move, as the first results cut them per service date | a looser tolerance hides a method change |
| `FIRST_RESULTS_WINDOWS` | routes 8 and 66: 2026-05-01 to 2026-07-27; route 65: 2026-07-01 to 2026-07-27 | the first results' wait windows, copied from its `WAIT_WINDOWS` (`notebooks/routes_8_65_66_first_results.ipynb` cell 1) | another window is not a reproduction |
| `YEAR_APART_WINDOWS` | route 8: 2025-05-01 to 2025-07-27 against 2026-05-01 to 2026-07-27; route 66: 2025-07-01 to 2025-07-27 against 2026-07-01 to 2026-07-27 | the first results' year-apart windows, copied from its `WAIT_COMPARE` (same cell): route 8 under 0.5% retired-pid rows in 2025, route 66 none from 2025-07 | as above |
| `COMPARISON_WINDOW` | 2026-05-01 to 2026-07-27 | the first results' window for routes 8 and 66: no retired-pid rows on route 66, under 0.5% on route 8; 12 of each weekday Mon to Fri (2026-05-25 and 2026-07-03 are `holiday`), 13 Sat and Sun, counted with `cta.calendar.day_type` | a longer window adds days and mixes months (route 65 note) |
| `MIN_DAYS_FOR_COMPARISON` | 8 | route 65 note: from 8 days the interval covers the 15-day value in 96% of draws, and 95% even among draws a 25% width rule keeps (70% at 3 days, 79% at 4): a count of days has no selection by luck (ADR-018 point 3) | at 6 days, 93% and 90% |
| `Z_FLAG` | 2 | a difference over 2 standard errors: about 5% of cells if the days are alike and the intervals hold their level (4.6% for a normal, 5.8% for a t with 22 degrees of freedom, about two 12-day cells) | descriptive only; the shares move with it |
| `WIDTH_RULE_CHECK` | 0.25 | the rule the route 65 note tested, repeated so the two notes compare | descriptive only |
| `DRAWS`, `DRAW_SEED`, `SUBSET_DAYS` | 150; 1; (3, 4, 6, 8) | the route 65 note's draws, repeated so the two notes compare | more draws narrow the coverage estimates |
| Mon to Thu "alike" criterion | unknown | measured in (e); the owner decides from the reported shares | decides whether ADR-017 point 4 is amended |

## Fixtures

None committed. Hand-built roots under `tmp_path` in the layout `_write_layout` writes
(`tests/test_run_level_reader.py`), and the existing `tests/fixtures/getpatterns/` as the pattern cache.

How the unmarked numbers in Acceptance tests were obtained: derived by hand from Methods 1 to 4 and the formulas of
`cta.waits` (a rider's wait is uniform over each piece of a headway), and checked on 2026-12-08 by a direct pass of each
case's root through `cta.views.read_run_level`, `cta.bustracker.pattern_stops_table`, `cta.waits.headways` and
`cta.waits.wait_cells` (a prototype, not the script). The fixture facts: in `tests/fixtures/getpatterns/`, pattern `6656` is
`Eastbound` and `6657` `Westbound`, both with largest `stop_rank` 75; rank 10 is stop `15334` (Grand & Melvina) on `6656`
and `769` (Grand & Franklin) on `6657`.

## Acceptance tests

`tests/test_route_waits.py`. Times are Chicago wall-clock, stored tz-aware UTC; seconds ± 0.01 s.

Hand-built defaults (a case names only what differs):

- Root: under `tmp_path`, one parquet per source and day at `source=<source>/<day>.parquet`, in `RUN_LEVEL_COLUMNS`, the
  columns the cases do not name filled as `_write_layout` fills them.
- Rows: routes `r1` (pattern `6656`, `Eastbound`) and `r2` (pattern `6657`, `Westbound`), neither in
  `RETIRED_PID_FREE_FROM`; each at its pattern's `stop_rank` 10 (75 is the last of both), with the `stop_id` the pattern
  table of `tests/fixtures/getpatterns/` gives that rank (`15334` and `769`); source `mansueto_raw`; arrivals every 600 s
  from 06:00 to 08:00, both included (13 a day), on each of Sunday 2026-09-20, Monday 2026-09-21 and Tuesday 2026-09-22,
  one run per arrival; `service_date` the Chicago date of `arrival_time`. All three days are in the raw CSVs' declared
  coverage and before the archive's, so the reader keeps every row.
- Archive file, only where a case names it: `source=archive/2026-10-29.parquet`, five `r1` rows at 07:00, 07:10, 07:20,
  07:30 and 07:40 on 2026-10-29, source `archive`, otherwise as the rows above.
- Call: `main(["--root", root, "--routes", "r1", "r2", "--start", "2026-09-21", "--end", "2026-09-21", "--pattern-cache",
  "tests/fixtures/getpatterns", "--out", out])`, `out` under `tmp_path` and not yet created; no `--index`, no `--hours`.
- `qa.csv` is read with the `dtype` map of Outputs.

- [ ] `test_route_waits_window` (hand-built):
  - `--start 2026-05-01 --end 2026-07-31`, 92 days → runs and writes the three files, the cells and histogram empty and
    `qa.csv` a header only (the root has no rows then). *Pins:* Method 1; `MAX_WINDOW_DAYS`; Outputs (a route with no row
    gets no QA row). *Catches:* counting `end − start` (91) as the window's days.
  - `--start 2026-05-01 --end 2026-08-01`, 93 days → `ValueError`, and `--out` not created. *Pins:* Method 1. *Catches:*
    `>=` for `>`, or checking after reading or creating the folder.
  - `--start 2026-09-22 --end 2026-09-21` → `ValueError`, and `--out` not created. *Pins:* Method 1. *Catches:* a
    negative span passing the length check and writing empty files.
- [ ] `test_route_waits_read` (hand-built):
  - add an `r1` arrival at 23:55 on 2026-09-21 and the next at 00:05 on 2026-09-22 (its `service_date` 2026-09-22) → `r1`'s
    `Mon` hour-23 cell: `rider_s` 300, `mean_wait_s` 450. *Pins:* Method 2, `end` + 1. *Catches:* reading only `--start` to
    `--end`, which loses the 00:05 arrival and the cell.
  - add `r1` arrivals at 23:55 on 2026-09-20 and 00:05 on 2026-09-21, both with `service_date` 2026-09-20 → `r1`'s `Mon`
    hour-0 cell: `rider_s` 300, `mean_wait_s` 150. *Pins:* Method 2, `start` − 1. *Catches:* not reading the day before
    `--start`.
  - the archive file, `--start 2026-10-29 --end 2026-10-29 --index` a JSON file whose only bus day is 2026-10-28
    (`{"days": [{"date": "2026-10-28", "files": {"bus": "x"}}]}`) → `qa.csv` is one row: `r1`, `primary_source`, 5 in,
    0 out, `no_declared_source` 5; no `wait_arrivals` row and no `r2` row. *Pins:* Method 2, `--index`; Outputs (stages a
    route gets). *Catches:* not passing the index to the reader (without it the archive is open-ended and the rows reach
    `wait_arrivals` as `archive_held_back`).
- [ ] `test_route_waits_pattern_cache` (hand-built):
  - one more `r1` row, at 07:05 on 2026-09-21 on pattern `99999` (absent from `tests/fixtures/getpatterns/`), stop `s99`,
    with `cta.bustracker.cta_api_get` monkeypatched to fail the test if called → `FileNotFoundError` naming `99999`, and no
    API call. *Pins:* Method 3. *Catches:* falling back to the API (`cta.bustracker.batch_pattern_stops`) for a pid the
    cache lacks.
- [ ] `test_route_waits_calls` (hand-built):
  - the archive file, `--start 2026-10-29 --end 2026-10-29`, no `--index` → no cell, and `qa.csv`'s `archive_held_back`
    for `r1` is 5. *Pins:* Method 4, default `hold_archive`. *Catches:* a CLI switch, or `hold_archive=False`.
  - the default call with `--hours 6-20` → one cell per route, `Mon`, `hour_from` 6, `hour_to` 20, `rider_s` 7200,
    `mean_wait_s` 300. *Pins:* Method 4, `--hours`. *Catches:* parsing `6-20` as hours 6 to 20 inclusive.
  - the default call → for each route only `Mon` cells, hours 6 and 7, each `rider_s` 3600 and `mean_wait_s` 300. *Pins:*
    Method 4, `start` and `end` passed to `wait_cells`. *Catches:* leaving the padded days' `Sun` and `Tue` cells in.
- [ ] `test_route_waits_outputs` (hand-built; the end-to-end and QA-table test, spanning Methods 2 to 5):
  - the default call → `cells.parquet`, `histogram.parquet` and `qa.csv` under `--out` and nothing else; the root's files
    and the files under `tests/fixtures/getpatterns/` unchanged (SHA-256 as `test_read_run_level_layout` checks). *Pins:*
    Method 5. *Catches:* writing beside the root, or a cache or request log into the pattern cache.
  - the files → equal, dtypes checked, to concatenating over `r1` and `r2` the frame of `read_run_level(root, routes=[r],
    start="2026-09-20", end="2026-09-22", columns=WAIT_INPUT_COLUMNS)` passed through `headways`, with the pattern table of
    its pids, and `wait_cells(start="2026-09-21", end="2026-09-21")`; `qa.csv` to the reader's QA table followed by the two
    functions', per route, with `reason` cast to `str`. *Pins:* Methods 2 to 5.
  - `qa.csv` → for each of `r1` then `r2`: `primary_source` 39 in, 39 out; `wait_arrivals` 39, 39; `headways` 38, 36,
    `service_break` 2 (Sunday 08:00 to Monday 06:00 and Monday 08:00 to Tuesday 06:00); `wait_cells` 36, 12,
    `no_rider_time` 24 (the padded days' headways); each stage's reasons summing to `rows_in − rows_out`. *Pins:* Method 5;
    Outputs (QA grain and order). *Catches:* QA tables concatenated by stage across routes, or the padded days left out of
    the counts.

## Out of scope

- Any change to `cta.waits`, `cta.views` or `cta.calendar` (their specs); a size gate or a pooled day in the outputs (ADR-017,
  ADR-018); intervals on percentiles.
- Whole-history runs and their chunking; scheduled refresh (Phase 3); a stored stop-level table (Phase 2 serving decision).
- Publishing route 65's waits, which waits on the Later item on its recurring gaps; marking event days; figures for riders
  (ADR-002, Phase 2 frontend).
- A pytest for Methods 6 and 7, or moving their computations into `cta/` (Open questions).

## Open questions

- Methods 6 and 7 are a notebook and a note run once on `data/`, which is gitignored, so no offline case can pin them, and
  `/spec` asks that every Method step be pinned or cut. Proposed: keep them here, checked by the owner's reading of the
  Findings cell, since (b) and (c) `assert` their reproduction of the first results (`REPRODUCE_TOLERANCE_MIN`, as the
  first results notebook's section 1 does) and (e) and (f) are measurements, which CLAUDE.md lets a notebook carry without
  a spec. The alternative is a third spec that moves (b)'s pooling, (e)'s z-shares and (f)'s draws into a tested helper;
  worth it only if the Phase 3 refresh repeats them.
- (e) does not measure what ADR-017 point 4 (Accepted) names. The ADR compares the difference between two weekdays
  "against the noise floor of one weekday's odd against even weeks"; (e) compares the share of |z| > `Z_FLAG` with a
  nominal 5%. The nominal share holds only if the intervals hold their level, which the route 65 note measured at 90% to 96%
  (3 to 8 days): alike weekdays can pass 5% from that alone, and a split of one weekday's own days measures the floor
  directly. In `COMPARISON_WINDOW` the floor cannot meet `MIN_DAYS_FOR_COMPARISON` (8, named in ADR-018 point 3): 12 of each
  weekday split into halves of about 6 (by ISO week parity, Mondays 7 and 5, Memorial Day being a `holiday`). Options:
  1. (Proposed) `COMPARISON_WINDOW` 2026-03-23 to 2026-07-27, 127 days, Monday to Monday: 18 of each weekday Mon to Thu
     and 17 Fri, after both routes' `RETIRED_PID_FREE_FROM` (route 66 2025-07-01, route 8 none), all inside the closures
     (the first results' "during"). Split each weekday's dates by ISO week parity: every weekday then has 8 to 10 in each
     half (Mon 10 and 8, Tue to Thu 9 and 9, Fri 8 and 9; measured with `cta.calendar.day_type`). Floor: per weekday, its
     odd weeks against its even weeks. Pair A, B: A's odd weeks against B's even weeks, and A's even against B's odd, so
     floor and pair both compare 8 to 10 days with 8 to 10 on other weeks and differ only in the weekday (halves cut by
     alternate dates instead would put the two weekdays on the same weeks after a holiday). Report each pair's share beside
     the floor of its route and direction. The window mixes March to July (route 65 note: monthly means move), but
     alternate weeks put every month in both halves. `MAX_WINDOW_DAYS` becomes 130 (about 2.8M arrivals for route 8 or 66, estimate). No ADR
     changes; (f)'s 8-day subsets then hold 44% to 47% of their 17- or 18-day reference, below route 65's 8 of 15 (53%).
  2. Keep 88 days and build the floor from halves of about 6, exempt from `MIN_DAYS_FOR_COMPARISON`: amends ADR-018
     point 3.
  3. Keep (e) as written, against the nominal 5%: amends ADR-017 point 4.
