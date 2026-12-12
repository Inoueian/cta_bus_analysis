# Spec: Wait-time script and the first read of the real view

Status: done (script 2026-12-08, `tests/test_route_waits.py`; the owner's run of Methods 6 and 7 on 2026-12-08 in `notebooks/routes_8_65_66_waits.ipynb` and `docs/2026-12-08-routes-8-65-66-waits.md`; closed 2026-12-12)
Owner: Satoru  ·  Date: 2026-12-01 (split from `specs/wait-time-distribution.md`); revised through 2026-12-08 (`git log specs/wait-time-real-data.md` has the history).  ·  TODO item: Phase 1, Next — "Wait-time script and the first read of the real view"
Tags: `kind:spec source:mansueto stage:view topic:metrics topic:qa-table`

## Question

How long do riders wait on routes 8, 65 and 66 in the real view, and does the method hold up there? This is the first
run of the run-level reader (`specs/run-level-reader.md`) and of `cta.waits` (`specs/wait-time-distribution.md`) on the
rebuilt view. It confirms the reader's QA, reproduces the first results' waits from day cells, adds the raw-CSV period
after the Mansueto edge, and measures two things the earlier decisions left open: whether Mon to Thu are alike (ADR-017
point 4), and whether the interval on the mean wait holds its level where days are plenty (ADR-018; measured so far only
on route 65, `docs/2026-12-01-route-65-wait-uncertainty.md`).

## Inputs

| Input | Where | Schema / keys | Notes |
|---|---|---|---|
| Run-level view | `data/route_run_level/` rebuilt with today's `scripts/route_run_level.py`, `--source mansueto` without `--no-validity` (stop windows applied, `specs/mansueto-stop-validity.md`, in the script since 2026-11-28) and `--source mansueto_raw`; the commands are those of `docs/2026-11-20-routes-8-65-66-view-rebuild.md`, which predates the windows. This spec's note (Outputs) records the build date and commands | `cta.views.RUN_LEVEL_COLUMNS` | read only through `cta.views.read_run_level` |
| Wait functions | `cta.waits.headways`, `cta.waits.wait_cells` | `specs/wait-time-distribution.md` | defaults, including `hold_archive` |
| Reference values | `docs/2026-11-20-routes-8-65-66-first-results.md` wait tables; windows and stops from `notebooks/routes_8_65_66_first_results.ipynb` cell 1 (`WAIT_WINDOWS`, `WAIT_COMPARE`, `REF_STOPS`) | route, direction, stop id, mean and even wait, riders waiting over 15 min | Mon to Thu, headways with midpoint 06:00 to 19:59 |

## Outputs

| Output | Path / function | Schema | Grain |
|---|---|---|---|
| Script | `scripts/route_waits.py --routes 8 65 66 --start --end --out <dir> [--root data/route_run_level] [--hours 6-20] [--index <pinned manifest>] [--pattern-cache data/cta_api_cache]`; `--routes`, `--start`, `--end` and `--out` are required, `--root` defaults to `data/route_run_level` (`scripts/route_run_level.py`'s `DEFAULT_OUT_DIR`) and `--pattern-cache` to `data/cta_api_cache`, neither default pinned by a case (both name the gitignored `data/`); `main(argv)` | `cells.parquet` (`WAIT_CELL_COLUMNS`, dtypes as `cta.waits.wait_cells`), `histogram.parquet` (`WAIT_HISTOGRAM_COLUMNS`, same), `qa.csv` (`WAIT_QA_COLUMNS`), read back with `pd.read_csv(path, dtype={"route": "str", "stage": "str", "rows_in": "int64", "rows_out": "int64", "reason": "str", "count": "int64"})`: without it route `8` comes back `int64`, and a header-only file comes back `object` | cells and histogram: as `cta.waits`, routes in `--routes` order, each route's rows in `wait_cells`'s order. QA: per route in `--routes` order, the stages `primary_source`, `wait_arrivals`, `headways`, `wait_cells` in that order, each with `cta.qa.qa_rows`'s rows (one per non-zero reason, one null-reason row when nothing dropped). A route gets a stage's rows only when the `cta` function that emits the stage is given a row for that route (`read_run_level` emits `primary_source`; `headways` emits `wait_arrivals` and `headways`; `wait_cells` emits `wait_cells`): no row in the padded window, no QA row at all; every row dropped by the reader, only `primary_source`; no kept arrival, `wait_arrivals` and a 0-in, 0-out `headways`, no `wait_cells`. Counts include the padded days (Method 2), so `wait_cells` counts their headways as `no_rider_time` |
| Notebook | `notebooks/routes_8_65_66_waits.ipynb`, Findings cell (the owner's run, Order of work) | — | — |
| Note | `docs/<date>-routes-8-65-66-waits.md` (`/finding`; the owner's run) | — | — |
| Pinned estimate | `specs/run-level-reader.md` Method 2: the ~1.3M `primary_source_absent` rows replaced by the measured count (the owner's run) | — | — |
| Docs | by `/implement`: `specs/wait-time-distribution.md` Method, "the caller splits anything larger" (the caller raises over `MAX_WINDOW_DAYS` instead). By the owner, after Methods 6 and 7: `specs/run-level-reader.md` notes at the end, "Not yet run on real data: the ~1.3M raw rows…" (the measured count, and this note); the remaining TODO.md item (`/todo` closes it) and this spec's Status | — | — |

## Method

Prior art to copy: `scripts/archive_run_level.py` (playbook "Add a CLI entry point": argparse, a docstring `-h` prints) and
`scripts/route_run_level.py` (its QA as CSV); `notebooks/route_65_wait_uncertainty.ipynb` sections 3 to 5 (the reproduction
and the coverage draws) and 10 (the service edges); `notebooks/routes_8_65_66_first_results.ipynb` section 1 (a reproduction
that ends in an `assert`); `tests/test_run_level_reader.py` `test_read_run_level_layout` and `_write_layout` (a root under
`tmp_path`).

Methods 1 to 5 are `scripts/route_waits.py`; Methods 6 and 7 are the notebook and the note, run once on `data/`.

Order of work (owner, 2026-12-08). `/implement` builds Methods 1 to 5, that is `scripts/route_waits.py` and
`tests/test_route_waits.py`, and the Docs row's `specs/wait-time-distribution.md` line: it does not touch notebooks, and
`data/` is local. The owner runs Methods 6 and 7 on `data/` once the script has landed: the notebook, the note, the measured
count pinned in `specs/run-level-reader.md` and its "Not yet run on real data" line. `/implement` leaves Status `ready` and
splits the TODO.md item with `/todo` ("Partially done"): a Done line for the script, with the date, this spec's path and its
test counts, and the item reworded to the owner's run of Methods 6 and 7, its marker still `(ready)`. The owner closes that
item and flips Status to `done` after the Findings cell and the note exist.

1. **Window.** Raise `ValueError` before reading or creating anything when `--start` to `--end`, both inclusive, spans more
   than `MAX_WINDOW_DAYS` days, or `--end` is before `--start`: whole-history runs need a chunking this spec does not define.
2. **Read.** For each route of `--routes` in turn, call `read_run_level(root, routes=[route], start=start − 1 day,
   end=end + 1 day, columns=WAIT_INPUT_COLUMNS, index=index)`, `index` being the JSON file `--index` names (none when absent).
   The padding makes a late-evening run filed under `end` + 1 and a post-midnight one filed under `start` − 1 neighbours of
   the window's arrivals (playbook gotchas on Mansueto's next-day run ids and the raw CSVs' midnight split). One route at a
   time bounds memory (`MAX_WINDOW_DAYS`). Budget: a `COMPARISON_WINDOW` call for route 8 or 66, about 2.8M arrivals, takes
   under 2 minutes and 4 GB, Methods 2 to 5 together (estimate; measure on `data/`, then pin: `headways` and `wait_cells`
   took about 18 s on 2.9M arrivals, `docs/2026-12-07-wait-time-fixture-qa.md`).
3. **Patterns.** Build `pattern_stops` with `cta.bustracker.pattern_stops_table` of the view's pattern ids and
   `--pattern-cache`. Make no API call: a pid missing from the cache raises that function's `FileNotFoundError`.
4. **Waits.** Call `headways(view, pattern_stops, index=index)` with the default `hold_archive` (the script has no switch for
   it), then `wait_cells(h, start=start, end=end, hours=hours)`, `hours` being `--hours` as one tuple (`6-20` is
   `[(6, 20)]`; absent, `None`). While `ARCHIVE_HELD_BACK` holds, no archive arrival reaches the pairing, so passing `index`
   here changes nothing yet and no case can see it; it is passed for the day the hold lifts.
5. **Write.** Concatenate cells, histograms and QA tables over routes in `--routes` order, the QA of each route being the
   reader's `primary_source` stage, then `wait_arrivals`, `headways` and `wait_cells` (Outputs gives which stages a route
   gets), and write `cells.parquet`, `histogram.parquet` and `qa.csv` (no index column) under `--out`, creating it if
   absent and replacing those three files if present, and nothing anywhere else. `--out` has no default: one named by the
   dates alone would let a daytime and an all-hours run over the same dates overwrite each other.
6. **Report**, in the notebook, on the rebuilt view (checked by the owner's reading of the Findings cell, not by pytest:
   owner, 2026-12-08). It reads six script runs, each with its own `--out` under `data/waits/`, with the windows of
   Thresholds: `--routes 8 66 --start 2026-05-01 --end 2026-07-27 --hours 6-20` ((b), and route 8's 2026 side of (c));
   `--routes 65 66 --start 2026-07-01 --end 2026-07-27 --hours 6-20` ((b) for route 65, and route 66's 2026 side of (c));
   `--routes 8 --start 2025-05-01 --end 2025-07-27 --hours 6-20` and `--routes 66 --start 2025-07-01 --end 2025-07-27
   --hours 6-20` (the 2025 sides of (c)); `--routes 8 65 66 --start 2026-08-13 --end 2026-09-27 --hours 6-20` ((d));
   `--routes 8 66 --start 2026-03-23 --end 2026-07-27` ((e)'s assert). No run and no call in this step passes an index:
   the reader then gives the archive every day from 2026-09-28, which is what the ~1.3M estimate counts (all 25 overlap
   days), whereas a pinned index would hand whole-day archive gaps back to the raw CSVs and move the count.
   - (a) the reader's QA over the whole root, which pins the ~1.3M of `specs/run-level-reader.md` Method 2: one
     `read_run_level(root, routes=[route], start=, end=, columns=["route"])` call per route and calendar year the root
     holds (`start` and `end` the year's 1 January and 31 December), each call's QA given a `year` column, the QA tables
     summed with `cta.qa.stage_totals(qa, by=["route"], call_keys=["route", "year"])` (exact: the reader labels each
     route, service date and source on its own); never one whole-root read (the windowed Mansueto view is 69,673,421
     rows, playbook "Read the run-level view for an analysis"). Say whether the root holds a `source=archive/` folder.
     Budget: under 10 minutes for all of (a) (estimate);
   - (b) the first results' wait table (Mon to Thu, `DAYTIME_HOURS`, `FIRST_RESULTS_WINDOWS`, its reference stops) pooled
     from the four day cells: mean = Σ `rider_s` × `mean_wait_s` / Σ `rider_s`, even = Σ `rider_s` ÷ Σ(`rider_s` /
     `even_wait_s`), riders waiting over 15 min = Σ `rider_s` × `share_over_15_min` / Σ `rider_s`, exact because all three
     are additive in rider time. The cell `assert`s mean and even within `REPRODUCE_TOLERANCE_MIN` of the note; the share is
     shown beside the note's, without a tolerance. `cta.waits` and the first results differ in method and in input in ways
     that can each move a number (`REPRODUCE_TOLERANCE_MIN`'s evidence lists them). So before the assert the cell checks
     whether a reference stop is the last stop (largest `stop_rank`) of any pattern in the view, and counts the arrivals
     `last_stop_arrival` drops there. A failed assert is reported with its measured cause, never answered by loosening
     `REPRODUCE_TOLERANCE_MIN`;
   - (c) the first results' year-apart table for routes 8 and 66, the same way, over `YEAR_APART_WINDOWS` (route 66's
     2026 side is July only, not `FIRST_RESULTS_WINDOWS`);
   - (d) waits from the raw CSVs, 2026-08-13 to 2026-09-27, at the reference stops by `day_type`: mean and even wait,
     riders waiting over 15 min, `n_days` and the interval (`mean_wait_lo_s`, `mean_wait_hi_s`), labelled `mansueto_raw`,
     over `DAYTIME_HOURS` only: late-night raw-CSV numbers wait for stitching across day files (playbook "Mansueto raw
     day files are calendar days, not service days");
   - (e) whether Mon to Thu are alike, on routes 8 and 66 over `COMPARISON_WINDOW`, against the floor ADR-017 point 4 sets
     (design: owner, 2026-12-08; route 65 is left out: its 3 or 4 days cannot tell a weekday effect from noise):
     - the notebook builds the headways itself, with the calls of Methods 2 to 4 and the script's arguments
       (`read_run_level` of `COMPARISON_WINDOW` padded a day each side, `pattern_stops_table`, `headways`): the script has
       only `main`, and no notebook imports from `scripts/` or holds importable code (CLAUDE.md). Per route and date d of
       `COMPARISON_WINDOW`, one `wait_cells(h_d, start=d, end=d)` with `hours=None` (24 one-hour cells), `h_d` the headways
       overlapping d's Chicago day, gives each stop key and hour its rider time x_d (`rider_s`) and wait numerator M_d
       (`rider_s` × `mean_wait_s`); prior art: the route 65 notebook's sections 5 and 10. The sums are kept for every hour:
       (e) reads the cells of `DAYTIME_HOURS` (hours 6 to 19), (f) those and `EDGE_HOURS`. A date belongs to the weekday
       `cta.calendar.day_type` gives; a `holiday` date belongs to none. Budget: the 127 per-date calls take under 1 minute
       per route when each gets only its date's headways (12 s on 3.4M synthetic arrivals, 2026-12-08; given the whole
       window's headways, each call takes about 3 s);
     - a cell's dates, here and in (f), are those with rider time in it, as `cta.waits` counts `n_days`. A set of n
       dates has mean R = ΣM / Σx and standard error se = √(n / (n − 1) · Σ(M_d − R · x_d)²) / Σx, the formula of
       `cta.waits` Method 7 without its t-quantile. First `assert` that these sums give the cells of
       `scripts/route_waits.py` run over `COMPARISON_WINDOW` without `--hours` (`cells.parquet`), every cell and the
       `holiday` ones too (their two dates belong to no weekday below, but the script's cells hold them), within 1e-6 s:
       `n_days` as n, `mean_wait_s` as R, `mean_wait_hi_s` as R + t · se and `mean_wait_lo_s` as R − t · se floored at
       0, t at `WAIT_INTERVAL_LEVEL` with n − 1 degrees of freedom. Where n is 1 the bounds are NaN (ADR-018 point 1) and
       the assert checks that instead, since the formula divides by zero there (a cell of the two holiday dates, or of a
       thin night hour, can hold one date);
     - split each weekday's dates in the window by the parity of their ISO week number;
     - floor: per weekday Mon to Fri, its odd weeks against its even weeks. Pair A, B (the six Mon to Thu pairs, and the
       four Fri pairs, which show beside the floor how a weekday the first results kept apart compares): A's odd weeks
       against B's even weeks, and A's even weeks against B's odd. Floor and pair then both compare 8 to 10 dates with 8
       to 10 on other weeks and differ only in the weekday, and alternate weeks put every month of the window in both
       halves. Halves cut by alternate dates would put two weekdays on the same weeks after a
       holiday, and same-week days share weather, detours and events;
     - over cells with at least `MIN_DAYS_FOR_COMPARISON` dates on each side, z = (R_A − R_B) / √(se_A² + se_B²). Per
       route and direction, report for each pair, beside the floor (the five weekdays' splits pooled; each weekday's own
       split shown too): the share of cells with |z| > `Z_FLAG` (the pair's two comparisons pooled), which says how
       detectable a difference is, and the median |R_A − R_B| in seconds and as a share of (R_A + R_B) / 2, which says how
       large it is (ADR-017 point 4 names the difference itself);
     - the notebook also prints each date's run count per route beside its day type's median, for the owner to read: no
       threshold and no exclusion (how days are marked is the Event days item's, TODO.md Phase 1, Later). A run count is
       the distinct `run_id`s per `service_date`, from a second `read_run_level(root, routes=[route], start=, end=,
       columns=["route", "service_date", "run_id"])` over `COMPARISON_WINDOW`, since `WAIT_INPUT_COLUMNS` has no `run_id`.
       The counts are approximate: Mansueto dates 2.02% of runs a day late and carries some midnight-crossing trips twice
       (playbook "Mansueto run ids date some late-evening runs to the next day" and "Mansueto carries some
       midnight-crossing trips twice, under run ids dated D and D + 1").

     Cells of one stop share days, so the shares are descriptive, not a test. Set no threshold for "alike"; the owner
     decides whether a pooling ADR follows (ADR-017 point 4);
   - (f) the interval's coverage on routes 8 and 66, as the route 65 note measured it: per weekday Mon to Fri, every
     stop-hour cell with all of that weekday's days in `COMPARISON_WINDOW` (17 or 18), `DRAWS` random subsets of each size
     in `SUBSET_DAYS` (seed `DRAW_SEED`) taken from (e)'s per-day sums, the share whose interval contains the all-days
     value, overall and among subsets whose half-width is at most `WIDTH_RULE_CHECK` of the mean, reported separately for
     the cells of `DAYTIME_HOURS` and of `EDGE_HOURS` (route 65: 90% to 96% against 84% to 90%,
     `docs/2026-12-05-route-65-interval-edge-hours.md`). State beside each size the share of the reference's days a subset
     holds (8 of 17 or 18 is 44% to 47%; route 65's 8 of 15 was 53%): the more a subset overlaps its reference, the more
     the coverage flatters the interval (route 65 note). Budget: under 5 minutes per route (estimate).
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
     (`docs/2026-12-05-mansueto-midnight-duplicate-trips.md`; (b), (c), (d) and (e) are daytime and barely touched, but
     (f)'s `EDGE_HOURS` cells hold those hours, so its edge coverage carries the phantom bus);
   - event days are not flagged (TODO.md Phase 1, Later): the first results vouched for 2026-05-01 onward, and
     `COMPARISON_WINDOW` starts 2026-03-23, so its March and April dates are unchecked; they enter the floor and the
     pairs alike, and the run counts printed in (e) are the only look at them;
   - the raw CSVs, like the archive, leave arrival holes where fix pairs are over their cap (660 s), so a raw-CSV headway can
     span a missed arrival (`docs/2026-12-03-gtfsrt-dashboard-review.md` method table; playbook "Archive arrivals go missing
     where fix pairs are over 180 s apart…");
   - where a padded day has no rows the window can use, the window's first or last overnight headway is lost: 2026-08-12 has
     no declared source, and 2026-09-28 belongs to the archive (the reader drops its raw-CSV rows, and `headways` holds archive
     rows back), so (d) loses the headways across 2026-08-13 00:00 and 2026-09-28 00:00 (daytime cells untouched);
   - the interval covers the sampling of days only, not runs missing from the view or gaps that may be artefacts, and its
     measured coverage at few days is about 90% at 3 or 4 days over 06:00 to 19:59 and 84% at the service edges (ADR-018
     point 4). The note states (f)'s figures beside these; whether ADR-018 point 4 quotes them is the owner's call
     (`/adr`), not this spec's.

## Thresholds and exclusions

`MAX_WINDOW_DAYS` is a constant of `scripts/route_waits.py`; the others are named at the top of the notebook. None is a
published exclusion.

| Name | Value | Evidence | Sensitivity if changed |
|---|---|---|---|
| `MAX_WINDOW_DAYS` | 130 | the longest window the report needs is 127 days (`COMPARISON_WINDOW`); route 65's 92 days are 840,744 arrivals (route 65 note), routes 8 and 66 about 2.4 times as many (estimate: their two main parquets are 2.4 times route 65's in bytes), so about 2.8M in 127 days | a longer window raises instead of running out of memory; raise it with a measurement |
| `DAYTIME_HOURS` | (6, 20) | the EDA's and first results' daytime span | changes which headways (b) and (c) clip, and which hour cells (e) and (f) read |
| `EDGE_HOURS` | ((0, 6), (20, 24)) | the hours outside `DAYTIME_HOURS`, where a day can bring little rider time to a cell: the route 65 edge note's "service edges", 796 of its 2,845 stop-hour cells (`docs/2026-12-05-route-65-interval-edge-hours.md`) | changes which cells (f) reports as edges |
| `REPRODUCE_TOLERANCE_MIN` | 0.1 | a mean or even wait within 0.1 min is the first results' number at its one decimal. `cta.waits` differs from them in three ways, any of which can move a number: it clips headways at 06:00 and 20:00 (the first results counted a headway whole by its midpoint's hour), drops arrivals at a pattern's last stop (`last_stop_arrival`; they kept them) and takes the day type from the rider's date (they took `service_date`). Their input differs too: they read each reference stop alone from the parquet through `cta.mansueto.clean_trips`, so its run-order check (`nonmonotone_time`) saw one stop where the view's sees the whole pattern, and they paired headways only within a `service_date`, which moves late-evening and overnight headways (playbook "Mansueto run ids date some late-evening runs to the next day"). Stop windows cannot move them: none of the six reference stops has one (`notebooks/routes_8_65_66_stop_validity.json`, checked 2026-12-08). Route 65 measured: equal at one decimal (`docs/2026-12-01-route-65-wait-uncertainty.md`); routes 8 and 66 an estimate | a looser tolerance hides a method change; a failed assert is explained, not loosened |
| `FIRST_RESULTS_WINDOWS` | routes 8 and 66: 2026-05-01 to 2026-07-27; route 65: 2026-07-01 to 2026-07-27 | the first results' wait windows, copied from its `WAIT_WINDOWS` (`notebooks/routes_8_65_66_first_results.ipynb` cell 1) | another window is not a reproduction |
| `YEAR_APART_WINDOWS` | route 8: 2025-05-01 to 2025-07-27 against 2026-05-01 to 2026-07-27; route 66: 2025-07-01 to 2025-07-27 against 2026-07-01 to 2026-07-27 | the first results' year-apart windows, copied from its `WAIT_COMPARE` (same cell): route 8 under 0.5% retired-pid rows in 2025, route 66 none from 2025-07 | as above |
| `COMPARISON_WINDOW` | 2026-03-23 to 2026-07-27 | the shortest window from a Monday to the Mansueto edge in which each weekday's odd and even ISO weeks hold `MIN_DAYS_FOR_COMPARISON` dates (owner, 2026-12-08): Mon 10 and 8, Tue to Thu 9 and 9, Fri 8 and 9 (2026-05-25 and 2026-07-03 are `holiday`; counted with `cta.calendar.day_type`); 18 of each weekday Mon to Thu, 17 Fri. After both routes' `RETIRED_PID_FREE_FROM` (route 66 2025-07-01; route 8 none, under 0.5% retired-pid rows throughout) and inside the first results' "during" (2025-09-29 to 2026-07-27). No stop window starts or ends in it, so no cell loses dates to one: the latest `valid_from` is 2025-11-25, the latest `not_served` interval ends 2025-11-22, the latest dropped run is 2025-11-24 (`notebooks/routes_8_65_66_stop_validity.json`, checked 2026-12-08). The first results' 2026-05-01 start gives Mondays 7 and 5 | a later start leaves a half under 8 dates; an earlier one adds dates and mixes more months (route 65 note), which alternate weeks spread over both halves |
| `MIN_DAYS_FOR_COMPARISON` | 8 | route 65 note: from 8 days the interval covers the 15-day value in 96% of draws, and 95% even among draws a 25% width rule keeps (70% at 3 days, 79% at 4): a count of days has no selection by luck (ADR-018 point 3) | at 6 days, 93% and 90% |
| `Z_FLAG` | 2 | a difference over 2 standard errors, counted for the pairs and for the floor alike: if the se were exact, 4.6% of alike cells for a normal and 6.3% for a t with 16 degrees of freedom (two 9-date halves); the floor measures the share the real intervals give | descriptive only; the shares move with it, the pair's and the floor's together |
| `WIDTH_RULE_CHECK` | 0.25 | the rule the route 65 note tested, repeated so the two notes compare | descriptive only |
| `DRAWS`, `DRAW_SEED`, `SUBSET_DAYS` | 150; 1; (3, 4, 6, 8) | the route 65 note's draws, repeated so the two notes compare | more draws narrow the coverage estimates |
| Mon to Thu "alike" criterion | unknown | measured in (e); the owner decides from the pairs' shares against the floor | decides whether a pooling ADR amends ADR-017 point 4 |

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
  - `--start 2026-03-01 --end 2026-07-08`, 130 days → runs and writes the three files: the cells and histogram empty but
    with `WAIT_CELL_COLUMNS` and `WAIT_HISTOGRAM_COLUMNS` in the dtypes of Outputs, and `qa.csv` a header only (the root
    has no rows then). *Pins:* Method 1; `MAX_WINDOW_DAYS`; Outputs (a route with no row gets no QA row; the schema of an
    empty file). *Catches:* counting `end − start` (129) as the window's days, or writing an empty frame with no columns.
  - `--start 2026-03-01 --end 2026-07-09`, 131 days → `ValueError`, and `--out` not created. *Pins:* Method 1. *Catches:*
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
  - the archive file, `--start 2026-10-29 --end 2026-10-29`, no `--index` → no cell, and `qa.csv` is three rows, all
    `r1`: `primary_source` 5 in, 5 out, no reason; `wait_arrivals` 5, 0, `archive_held_back` 5; `headways` 0, 0, no
    reason; no `wait_cells` row and no `r2` row. *Pins:* Method 4, default `hold_archive`; Outputs (stages a route gets).
    *Catches:* a CLI switch, or `hold_archive=False`; or a script that writes a 0-in, 0-out row for a function it gave no
    row.
  - the default call with `--hours 6-20` → one cell per route, `Mon`, `hour_from` 6, `hour_to` 20, `rider_s` 7200,
    `mean_wait_s` 300. *Pins:* Method 4, `--hours`. *Catches:* parsing `6-20` as hours 6 to 20 inclusive.
  - the default call → for each route only `Mon` cells, hours 6 and 7, each `rider_s` 3600 and `mean_wait_s` 300. *Pins:*
    Method 4, `start` and `end` passed to `wait_cells`. *Catches:* leaving the padded days' `Sun` and `Tue` cells in.
- [ ] `test_route_waits_outputs` (hand-built; the end-to-end and QA-table test, spanning Methods 2 to 5):
  - the default call → `cells.parquet`, `histogram.parquet` and `qa.csv` under `--out` and nothing else; the root's files
    and the files under `tests/fixtures/getpatterns/` unchanged (SHA-256 as `test_read_run_level_layout` checks). *Pins:*
    Method 5. *Catches:* writing beside the root, or a cache or request log into the pattern cache.
  - the default call twice with the same `--out` → the second run succeeds, and the three files equal the first run's and
    are the only files there. *Pins:* Method 5 (replacing). *Catches:* refusing an existing folder, or appending to
    `qa.csv`.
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
- A pytest for Methods 6 and 7, or moving their computations into `cta/`: they are a notebook and a note run once on
  `data/`, which is gitignored, so no offline case can pin them; the owner checks them by reading the Findings cell
  (owner, 2026-12-08), and (b) and (c) `assert` their reproduction of the first results.

## Open questions

None. Resolved by the owner 2026-12-08: Methods 6 and 7 stay a notebook and a note the owner checks (Out of scope).
