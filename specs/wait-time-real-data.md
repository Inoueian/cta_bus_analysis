# Spec: Wait-time script and the first read of the real view

Status: draft
Owner: Satoru  ·  Date: 2026-12-01 (split from `specs/wait-time-distribution.md`); revised through 2026-12-06 (`git log specs/wait-time-real-data.md` has the history).  ·  TODO item: Phase 1, Next — "Wait-time script and the first read of the real view — `scripts/route_waits.py` over a rebuilt `data/route_run_level/`, a notebook with a Findings cell and a dated `docs/` note (`/finding`): the reader's first run on real data, which confirms its QA and pins the estimate in `specs/run-level-reader.md` Method 2 (about 1.3M of the 3,631,433 raw-CSV rows leave as `primary_source_absent` until the archive half lands); the first results' wait table reproduced from day cells (route 65's already reproduces, `docs/2026-12-01-route-65-wait-uncertainty.md`); raw-CSV waits for 2026-08-13 to 2026-09-27; whether Mon to Thu are alike on routes 8 and 66 ([ADR-017](DECISIONS.md) point 4); the interval's coverage on routes 8 and 66 ([ADR-018](DECISIONS.md)). After the wait-time item, whose functions it calls. Spec: specs/wait-time-real-data.md (draft)"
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
sections 3 to 5 (the reproduction and the coverage draws); `tests/test_run_level_reader.py` `test_read_run_level_layout` and
`_write_layout` (a root under `tmp_path`).

Methods 1 to 5 are `scripts/route_waits.py`; Methods 6 and 7 are the notebook and the note, run once on `data/`.

1. **Window.** Raise `ValueError` before reading anything when `--start` to `--end`, both inclusive, spans more than
   `MAX_WINDOW_DAYS` days: whole-history runs need a chunking this spec does not define.
2. **Read.** For each route in turn, call `read_run_level(root, routes=[route], start=start − 1 day, end=end + 1 day,
   columns=WAIT_INPUT_COLUMNS, index=index)`, `index` being the JSON file `--index` names (none when absent). The padding
   makes a late-evening run filed under `end` + 1 and a post-midnight one filed under `start` − 1 neighbours of the window's
   arrivals (playbook gotchas on Mansueto's next-day run ids and the raw CSVs' midnight split). One route at a time bounds
   memory (`MAX_WINDOW_DAYS`).
3. **Patterns.** Build `pattern_stops` with `cta.bustracker.pattern_stops_table` of the view's pattern ids and
   `--pattern-cache`. Make no API call: a pid missing from the cache raises that function's `FileNotFoundError`.
4. **Waits.** Call `headways(view, pattern_stops, index=index)` with the default `hold_archive` (the script has no switch for
   it), then `wait_cells(h, start=start, end=end, hours=hours)`, `hours` being `--hours` as one tuple (`6-20` is
   `[(6, 20)]`; absent, `None`).
5. **Write.** Concatenate cells, histograms and QA tables over routes, the QA of each route being the reader's
   `primary_source` stage, then `wait_arrivals`, `headways` and `wait_cells`, and write `cells.parquet`, `histogram.parquet`
   and `qa.csv` under `--out`, and nothing anywhere else.
6. **Report**, in the notebook, on the rebuilt view (checked by the owner's reading of the Findings cell, not by pytest:
   Open questions):
   - (a) the reader's QA over the whole root, which pins the ~1.3M of `specs/run-level-reader.md` Method 2;
   - (b) the first results' wait table (Mon to Thu, `DAYTIME_HOURS`, its windows) pooled from the four day cells: mean =
     Σ `rider_s` × `mean_wait_s` / Σ `rider_s`, even = Σ `rider_s` ÷ Σ(`rider_s` / `even_wait_s`), exact because both are
     additive in rider time; within `REPRODUCE_TOLERANCE_MIN` of the note;
   - (c) the first results' year-apart table for routes 8 and 66, the same way;
   - (d) waits from the raw CSVs, 2026-08-13 to 2026-09-27, by day of the week, labelled `mansueto_raw`;
   - (e) whether Mon to Thu are alike, on routes 8 and 66 over `COMPARISON_WINDOW` (route 65 is left out: its 3 or 4 days
     cannot tell a weekday effect from noise): per stop key and hour, over cells with at least `MIN_DAYS_FOR_COMPARISON`
     days on both sides, z = (mean A − mean B) / √(se A² + se B²), se = (`mean_wait_hi_s` − `mean_wait_s`) / t; per route,
     direction and weekday pair (the six Mon to Thu pairs and the four Fri pairs), the share of cells with |z| > 2, against
     about 5% if the days are alike. Cells of one stop share days, so the shares are descriptive, not a test. Set no
     threshold for "alike"; the owner decides whether a pooling ADR follows;
   - (f) the interval's coverage on routes 8 and 66, as the route 65 note measured it: per weekday type, every stop-hour
     cell with all of that weekday's days in `COMPARISON_WINDOW`, 150 random subsets of 3, 4, 6 and 8 days (seed 1), the
     share whose interval contains the all-days value, overall and among subsets whose half-width is at most
     `WIDTH_RULE_CHECK` of the mean, reported separately for `DAYTIME_HOURS` and the service edges (route 65: 90% to 96%
     against 84% to 90%, `docs/2026-12-05-route-65-interval-edge-hours.md`).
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
     where fix pairs are over 180 s apart…").

## Thresholds and exclusions

`MAX_WINDOW_DAYS` is a constant of `scripts/route_waits.py`; the others are named at the top of the notebook. None is a
published exclusion.

| Name | Value | Evidence | Sensitivity if changed |
|---|---|---|---|
| `MAX_WINDOW_DAYS` | 92 | the longest window the report needs is 88 days (`COMPARISON_WINDOW`); route 65's 92 days are 840,744 arrivals (route 65 note), routes 8 and 66 about 2.4 times as many (estimate: their two main parquets are 2.4 times route 65's in bytes) | a longer window raises instead of running out of memory; raise it with a measurement |
| `DAYTIME_HOURS` | (6, 20) | the EDA's and first results' daytime span | changes which headways (b) and (c) clip |
| `REPRODUCE_TOLERANCE_MIN` | 0.1 | route 65 measured: equal at one decimal (`docs/2026-12-01-route-65-wait-uncertainty.md`); routes 8 and 66 an estimate: only headways across 06:00 and 20:00 move, as the first results cut them per service date | a looser tolerance hides a method change |
| `COMPARISON_WINDOW` | 2026-05-01 to 2026-07-27 | the first results' window for routes 8 and 66: no retired-pid rows on route 66, under 0.5% on route 8; 12 or 13 of each weekday | a longer window adds days and mixes months (route 65 note) |
| `MIN_DAYS_FOR_COMPARISON` | 8 | route 65 note: from 8 days the interval covers the 15-day value in 96% of draws, and 95% even among draws a 25% width rule keeps (70% at 3 days, 79% at 4): a count of days has no selection by luck (ADR-018 point 3) | at 6 days, 93% and 90% |
| `WIDTH_RULE_CHECK` | 0.25 | the rule the route 65 note tested, repeated so the two notes compare | descriptive only |
| Mon to Thu "alike" criterion | unknown | measured in (e); the owner decides from the reported shares | decides whether ADR-017 point 4 is amended |

## Fixtures

None committed. Hand-built roots under `tmp_path` in the layout `_write_layout` writes
(`tests/test_run_level_reader.py`), and the existing `tests/fixtures/getpatterns/` as the pattern cache.

## Acceptance tests

`tests/test_route_waits.py`. Times are Chicago wall-clock, stored tz-aware UTC; seconds ± 0.01 s.

Hand-built defaults (a case names only what differs):

- Root: under `tmp_path`, one parquet per source and day at `source=<source>/<day>.parquet`, in `RUN_LEVEL_COLUMNS`, the
  columns the cases do not name filled as `_write_layout` fills them.
- Rows: routes `r1` (pattern `6656`, `Eastbound`) and `r2` (pattern `6657`, `Westbound`), neither in
  `RETIRED_PID_FREE_FROM`; each at its pattern's `stop_rank` 10 (75 is the last of both), with the `stop_id` the pattern
  table of `tests/fixtures/getpatterns/` gives that rank; source `mansueto_raw`; arrivals every 600 s from 06:00 to 08:00
  on each of Sunday 2026-09-20, Monday 2026-09-21 and Tuesday 2026-09-22, one run per arrival; `service_date` the Chicago
  date of `arrival_time`.
- Call: `main(["--root", root, "--routes", "r1", "r2", "--start", "2026-09-21", "--end", "2026-09-21", "--pattern-cache",
  "tests/fixtures/getpatterns", "--out", out])`, `out` under `tmp_path`; no `--index`, no `--hours`.

- [ ] `test_route_waits_window` (hand-built):
  - `--start 2026-05-01 --end 2026-07-31`, 92 days → runs and writes the three files, the cells empty (the root has no rows
    then). *Pins:* Method 1; `MAX_WINDOW_DAYS`. *Catches:* counting `end − start` (91) as the window's days.
  - `--end 2026-08-01`, 93 days → `ValueError`, and nothing under `--out`. *Pins:* Method 1. *Catches:* `>=` for `>`, or
    checking after reading or writing.
- [ ] `test_route_waits_read` (hand-built):
  - add an `r1` arrival at 23:55 on 2026-09-21 and the next at 00:05 on 2026-09-22 (its `service_date` 2026-09-22) → `r1`'s
    `Mon` hour-23 cell: `rider_s` 300, `mean_wait_s` 450. *Pins:* Method 2, `end` + 1. *Catches:* reading only `--start` to
    `--end`, which loses the 00:05 arrival and the cell.
  - add `r1` arrivals at 23:55 on 2026-09-20 and 00:05 on 2026-09-21, both with `service_date` 2026-09-20 → `r1`'s `Mon`
    hour-0 cell: `rider_s` 300, `mean_wait_s` 150. *Pins:* Method 2, `start` − 1. *Catches:* not reading the day before
    `--start`.
  - an `archive` file of five `r1` rows on 2026-10-29 at 07:00 to 07:40, `--start 2026-10-29 --end 2026-10-29 --index` a
    JSON file whose only bus day is 2026-10-28 (`{"days": [{"date": "2026-10-28", "files": {"bus": "x"}}]}`) → `qa.csv`'s
    `primary_source` stage drops the five as `no_declared_source`, and `wait_arrivals` has no `archive_held_back`. *Pins:*
    Method 2, `--index`. *Catches:* not passing the index to the reader (without it the archive is open-ended and the rows
    reach `wait_arrivals`).
- [ ] `test_route_waits_pattern_cache` (hand-built):
  - one `r1` row on pattern `99999`, absent from `tests/fixtures/getpatterns/`, with `cta.bustracker.cta_api_get`
    monkeypatched to fail the test if called → `FileNotFoundError` naming `99999`, and no API call. *Pins:* Method 3.
    *Catches:* falling back to the API for a pid the cache lacks.
- [ ] `test_route_waits_calls` (hand-built):
  - the `archive` file of `test_route_waits_read`, `--start 2026-10-29 --end 2026-10-29`, no `--index` → no cell, and
    `qa.csv`'s `archive_held_back` for `r1` is 5. *Pins:* Method 4, default `hold_archive`. *Catches:* a CLI switch, or
    `hold_archive=False`.
  - the default call with `--hours 6-20` → one cell per route, `Mon`, `hour_from` 6, `hour_to` 20, `rider_s` 7200,
    `mean_wait_s` 300. *Pins:* Method 4, `--hours`. *Catches:* parsing `6-20` as hours 6 to 20 inclusive.
  - the default call → for each route only `Mon` cells, hours 6 and 7, each `rider_s` 3600 and `mean_wait_s` 300. *Pins:*
    Method 4, `start` and `end` passed to `wait_cells`. *Catches:* leaving the padded days' `Sun` and `Tue` cells in.
- [ ] `test_route_waits_outputs` (hand-built; the end-to-end and QA-table test, spanning Methods 2 to 5):
  - the default call → `cells.parquet`, `histogram.parquet` and `qa.csv` under `--out` and nothing else; the root's files
    unchanged (SHA-256 as `test_read_run_level_layout` checks). *Pins:* Method 5. *Catches:* writing beside the root or a
    cache under `data/`.
  - the files → equal, dtypes checked, to concatenating over `r1` and `r2` the frame of `read_run_level(root, routes=[r],
    start="2026-09-20", end="2026-09-22", columns=WAIT_INPUT_COLUMNS)` passed through `headways`, with the pattern table of
    its pids, and `wait_cells(start="2026-09-21", end="2026-09-21")`; `qa.csv` to the reader's QA table followed by the two
    functions'. *Pins:* Methods 2 to 5.
  - `qa.csv` → per route, the stages `primary_source`, `wait_arrivals`, `headways` and `wait_cells` in that order, each
    stage's reasons summing to `rows_in − rows_out`. *Pins:* Method 5.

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
  Findings cell, since (b) checks itself against the first results (`REPRODUCE_TOLERANCE_MIN`) and (e) and (f) are
  measurements, which CLAUDE.md lets a notebook carry without a spec. The alternative is a third spec that moves (b)'s
  pooling, (e)'s z-shares and (f)'s draws into a tested helper; worth it only if the Phase 3 refresh repeats them.
