# Spec: Wait-time script and the first read of the real view

Status: draft
Owner: Satoru  ·  Date: 2026-12-01 (split from `specs/wait-time-distribution.md`, whose Method 5 and 6 it was). Revised
2026-12-05 after main's PR #39: ADRs renumbered, the script passes pattern stops for the last-stop rule, two caveats added; (f) splits daytime from the service edges.  ·  TODO item: Phase 1, Next — "Wait-time script and the first read of the real view — `scripts/route_waits.py` over a rebuilt `data/route_run_level/`, a notebook with a Findings cell and a dated `docs/` note (`/finding`): the reader's first run on real data, which confirms its QA and pins the estimate in `specs/run-level-reader.md` Method 2 (about 1.3M of the 3,631,433 raw-CSV rows leave as `primary_source_absent` until the archive half lands); the first results' wait table reproduced from day cells (route 65's already reproduces, `docs/2026-12-01-route-65-wait-uncertainty.md`); raw-CSV waits for 2026-08-13 to 2026-09-27; whether Mon to Thu are alike on routes 8 and 66 ([ADR-017](DECISIONS.md) point 4); the interval's coverage on routes 8 and 66 ([ADR-018](DECISIONS.md)). After the wait-time item, whose functions it calls. Spec: specs/wait-time-real-data.md (draft)"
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
| Run-level view | `data/route_run_level/` rebuilt with `scripts/route_run_level.py` (how: `docs/2026-11-20-routes-8-65-66-view-rebuild.md`) | `cta.views.RUN_LEVEL_COLUMNS` | read only through `cta.views.read_run_level` |
| Wait functions | `cta.waits.headways`, `cta.waits.wait_cells` | `specs/wait-time-distribution.md` | defaults, including `hold_archive` |
| Reference values | `docs/2026-11-20-routes-8-65-66-first-results.md` wait tables | route, direction, stop, mean and even wait | Mon to Thu, 06:00 to 19:59 |

## Outputs

| Output | Path / function | Schema | Grain |
|---|---|---|---|
| Script | `scripts/route_waits.py --root data/route_run_level --routes 8 65 66 --start --end [--hours 6-20] [--index <pinned manifest>] [--pattern-cache data/cta_api_cache] [--out data/waits/<start>_<end>/]`; `main(argv)` | `cells.parquet` (`WAIT_CELL_COLUMNS`), `histogram.parquet` (`WAIT_HISTOGRAM_COLUMNS`), `qa.csv` (`WAIT_QA_COLUMNS`: per route the reader's `primary_source` stage, then `wait_arrivals`, `headways`, `wait_cells`) | as `cta.waits` |
| Notebook | `notebooks/routes_8_65_66_waits.ipynb`, Findings cell | — | — |
| Note | `docs/<date>-routes-8-65-66-waits.md` (`/finding`) | — | — |
| Pinned estimate | `specs/run-level-reader.md` Method 2: the ~1.3M `primary_source_absent` rows replaced by the measured count | — | — |

## Method

Prior art to copy: `scripts/route_run_level.py` (playbook "Add a CLI entry point"); `notebooks/route_65_wait_uncertainty.ipynb`
sections 3 to 5 (the reproduction and the coverage draws); `tests/test_run_level_reader.py` `test_read_run_level_layout` (a
root under `tmp_path`).

1. **Script.** For each route in turn (memory: one route of a few months, route 65's three months being 840,744 arrivals):
   `read_run_level(root, routes=[route], start=start − 1 day, end=end + 1 day, columns=WAIT_INPUT_COLUMNS, index=index)`, so
   late-evening runs filed under `end` + 1 and post-midnight ones under `start` − 1 are neighbours; then `headways(view,
   pattern_stops, index=index)` with the default `hold_archive` (the script has no switch for it), `pattern_stops` being
   `cta.bustracker.pattern_stops_table` of the view's pattern ids read from `--pattern-cache` (no API call; a pid missing from
   the cache raises); then `wait_cells(h, start=start, end=end,
   hours=hours)`. Results and QA tables are concatenated over routes and written only under `--out`. A window longer than
   `MAX_WINDOW_DAYS` raises `ValueError`: whole-history runs need a chunking this spec does not define.
2. **Report**, in the notebook, on the rebuilt view:
   - (a) the reader's QA over the whole root, which pins the ~1.3M of `specs/run-level-reader.md` Method 2;
   - (b) the first results' wait table (Mon to Thu, `DAYTIME_HOURS`, its windows) pooled from the four day cells: mean =
     Σ `rider_s` × `mean_wait_s` / Σ `rider_s`, even = Σ `rider_s` ÷ Σ(`rider_s` / `even_wait_s`), exact because both are
     additive in rider time; within 0.1 minute of the note (route 65 measured: equal at one decimal; routes 8 and 66 an
     estimate: only headways across 06:00 and 20:00 move);
   - (c) the first results' year-apart table for routes 8 and 66, the same way;
   - (d) waits from the raw CSVs, 2026-08-13 to 2026-09-27, by day of the week, labelled `mansueto_raw`;
   - (e) whether Mon to Thu are alike, on routes 8 and 66 over `COMPARISON_WINDOW` (12 or 13 of each weekday; route 65 is
     left out, its 3 or 4 days cannot tell a weekday effect from noise): per stop key and hour, over cells with at least
     `MIN_DAYS_FOR_COMPARISON` days on both sides, z = (mean A − mean B) / √(se A² + se B²), se = (`mean_wait_hi_s` −
     `mean_wait_s`) / t; per route, direction and weekday pair (the six Mon to Thu pairs and the four Fri pairs), the share
     of cells with |z| > 2, against about 5% if the days are alike. Cells of one stop share days, so the shares are
     descriptive, not a test. No threshold for "alike" is set; the owner decides whether a pooling ADR follows;
   - (f) the interval's coverage on routes 8 and 66, as the route 65 note measured it: per weekday type, every stop-hour cell
     with all of that weekday's days in `COMPARISON_WINDOW`, 150 random subsets of 3, 4, 6 and 8 days (seed 1), the share
     whose interval contains the all-days value, overall and among subsets whose half-width is at most `WIDTH_RULE_CHECK` of
     the mean, reported separately for `DAYTIME_HOURS` and the service edges (route 65: 90% to 96% against 84% to 90%,
     `docs/2026-12-05-route-65-interval-edge-hours.md`).
3. **Note.** The Findings cell and a dated note state the results and these caveats: short-turns are invisible in Mansueto and
   trip ends are extrapolated (playbook gotcha); a run can span the overnight layover (on 2025-10-14 one 9368 run dated
   2025-10-13 has 64 arrivals from 00:01 to 04:58); on the fixture days 11.3% and 11.6% of consecutive arrivals at a stop are
   under a minute apart, an upper bound on bunching from imputation; route 65's July waits carry its recurring gaps (12% to
   14% of daytime rider time); on 28 raw-CSV days route 65 has 0.6% to 1.8% of its fixes under pids the view lacks (29292,
   28316; `docs/2026-11-15-routes-8-65-66-run-level-qa.md`), which `RETIRED_PID_FREE_FROM` does not cover; the Mon to Thu
   means of route 65 move by month (10.9, 12.0, 12.7 min east, May to July), so a window spanning months averages a moving
   quantity; until the adapter drops them, Mansueto's midnight duplicates put a phantom bus in the cells of about 22:00 to
   01:00 (`docs/2026-12-05-mansueto-midnight-duplicate-trips.md`; (b), (c), (e) and (f) are daytime and barely touched); and
   the raw CSVs, like the archive, leave arrival holes where fix pairs are over their cap (660 s), so a raw-CSV headway can
   span a missed arrival (`docs/2026-12-03-gtfsrt-dashboard-review.md` method table; playbook "Archive arrivals go missing
   where fix pairs are over 180 s apart…").

## Thresholds and exclusions

`MAX_WINDOW_DAYS` is a constant of `scripts/route_waits.py`; the others are named at the top of the notebook. None is a
published exclusion.

| Name | Value | Evidence | Sensitivity if changed |
|---|---|---|---|
| `MAX_WINDOW_DAYS` | 92 | the longest window the report needs is 88 days (`COMPARISON_WINDOW`); route 65's 92 days are 840,744 arrivals (route 65 note), routes 8 and 66 about 2.4 times as many (estimate: their two main parquets are 2.4 times route 65's in bytes) | a longer window raises instead of running out of memory; raise it with a measurement |
| `DAYTIME_HOURS` | (6, 20) | the EDA's and first results' daytime span | changes which headways (b) and (c) clip |
| `COMPARISON_WINDOW` | 2026-05-01 to 2026-07-27 | the first results' window for routes 8 and 66: no retired-pid rows on route 66, under 0.5% on route 8; 12 or 13 of each weekday | a longer window adds days and mixes months (route 65 note) |
| `MIN_DAYS_FOR_COMPARISON` | 8 | route 65 note: from 8 days the interval covers the 15-day value in 96% of draws, and 95% even among draws a 25% width rule keeps (70% at 3 days, 79% at 4): a count of days has no selection by luck (ADR-018 point 3) | at 6 days, 93% and 90% |
| `WIDTH_RULE_CHECK` | 0.25 | the rule the route 65 note tested, repeated so the two notes compare | descriptive only |
| Mon to Thu "alike" criterion | unknown | measured in (e); the owner decides from the reported shares | decides whether ADR-017 point 4 is amended |

## Fixtures

None. Hand-built roots under `tmp_path` in the layout of `test_read_run_level_layout`; no committed file is read.

## Acceptance tests

`tests/test_route_waits.py`.

- [ ] `test_route_waits_outputs`: on a hand-built root with routes `r1` and `r2` (`mansueto_raw` rows, 2026-09-20 to
      2026-09-22, on patterns `6656` and `6657` at ranks below their last, `--pattern-cache tests/fixtures/getpatterns`), `main([...])` for 2026-09-21 writes `cells.parquet`, `histogram.parquet` and `qa.csv` under `--out` and nothing
      else, and leaves the root unchanged; the files equal concatenating, per route, `wait_cells(headways(read_run_level(...)))`
      with the padded dates; `qa.csv` has, per route, the stages `primary_source`, `wait_arrivals`, `headways` and `wait_cells`,
      and its reasons sum to `rows_in − rows_out` per route and stage; a window of `MAX_WINDOW_DAYS` + 1 days raises `ValueError`.
- [ ] `test_route_waits_padding_and_hold`: in that root, an arrival at 23:55 on 2026-09-21 and the next at 00:05 on 2026-09-22
      give the hour-23 cell of 2026-09-21 `rider_s` 300 and mean 450 (without the padded day there is no such headway); an
      `archive` file for 2026-10-29 read with `--start 2026-10-29 --end 2026-10-29` gives no cell and a `qa.csv` whose
      `archive_held_back` count equals that file's rows.

## Out of scope

- Any change to `cta.waits`, `cta.views` or `cta.calendar` (their specs); a size gate or a pooled day in the outputs (ADR-017,
  ADR-018); intervals on percentiles.
- Whole-history runs and their chunking; scheduled refresh (Phase 3); a stored stop-level table (Phase 2 serving decision).
- Publishing route 65's waits, which waits on the Later item on its recurring gaps; marking event days; figures for riders
  (ADR-002, Phase 2 frontend).

## Open questions

None.
