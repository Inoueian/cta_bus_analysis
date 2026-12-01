# Spec: Wait-time distribution at a stop, by day of the week and hour

Status: draft
Owner: Satoru  ·  Date: 2026-11-30. Revised the same day: days of the week, not Mon to Thu pooled, and the open questions
answered by the owner (see the end). Revised 2026-12-01 after review: calendar facts move to `cta/calendar.py`, the run-list constant
is renamed, the Mon to Thu likeness check is scoped, the archive hold is a constant with its own QA reason, and rider time is cut at UTC hours. Revised 2026-12-01 (owner): the count gate is dropped for `n_days` and an interval on the mean wait.  ·  TODO item: Phase 1, Next — "Wait-time distribution — compute from the run-level reader ([ADR-011](DECISIONS.md)) grouped by the stop key (route, direction, start_stop), filter by day_of_week / time_of_day. Measured inputs (`docs/2026-11-13-routes-8-65-66-eda.md`): a three-month window clears the 30-run gate at the busiest stop of each direction for 21 to 24 hours Mon to Thu (smallest daytime cell 22 runs, route 65 west, Fridays), so hour by day-type cells are feasible; a wait is only as good as the run list, so the spec sets the history window from the retired-pid share by month, now measured (`docs/2026-11-15-routes-8-65-66-run-level-qa.md`): route 65 is missing 5.08% to 7.50% of its rows every month to 2026-05 and none from 2026-07, route 66 2% to 3% to 2025-05 and none from 2025-07, route 8 under 0.5% and none from 2026-01; it excludes or marks event days (item under Later); arrivals at detour stops outside their window are already gone (`specs/mansueto-stop-validity.md`); a gap that spans an archive `known_gaps` window is not a headway (the reader takes the archive on overlap days, so the afternoons lost 2026-10-12 to 2026-10-17 stay empty although the raw CSV has four of those days); the Mansueto parquet fills every stop of a pattern for each trip (99.98% or more of each dominant pattern's runs have at least 90% of its stops), so short-turns are invisible there and waits near trip ends rest on extrapolated arrivals. The first results measured the wait for a rider who turns up at a random time (sum of h² over 2 × sum of h), which is 38% to 78% above half the mean headway at the reference stops (`docs/2026-11-20-routes-8-65-66-first-results.md`), so the spec says which wait it reports. Route 65's July 2026 waits are dominated by recurring hour-long gaps (item under Later). Its first read of the real view (`cta.views.read_run_level` on a rebuilt `data/route_run_level/`) is the reader's first run on real data: it confirms the QA and pins the estimate in `specs/run-level-reader.md` Method 2 (about 1.3M of the 3,631,433 raw-CSV rows leave as `primary_source_absent` until the archive half lands). Spec: to write."
Tags: `kind:spec source:mansueto stage:view topic:metrics topic:calendar`

## Question

A rider turns up at a stop of route R heading in direction D at a random moment of hour H on a day of the week, or on a
holiday: how long until the next bus of that route and direction, as a distribution? It is the wait half of the app (README)
and the first metric on the run-level reader. The wait reported is the **rider's wait**: arrival uniformly at random, so a long gap weighs by its length.
Half the mean headway understates its mean by 38% to 78% at the reference stops (`docs/2026-11-20-routes-8-65-66-first-results.md`),
so each cell also carries the even-spacing wait, and the cost of bunching stays visible; and it carries `n_days` and an interval on the mean, so a cell built from a few days shows how little it knows. Now: the reader landed 2026-11-30.

## Inputs

| Input | Where | Schema / keys | Notes |
|---|---|---|---|
| Run-level rows | `cta.views.read_run_level(root, routes=, start=, end=, columns=WAIT_INPUT_COLUMNS, index=)` | `WAIT_INPUT_COLUMNS = STOP_KEY + ["arrival_time", "run_id", "pattern_id", "service_date", "source"]` | one source per route and date, stop windows applied (ADR-011, ADR-014, ADR-015) |
| Archive outages, holidays | `cta.calendar.known_gaps(index)`, `cta.calendar.cta_holidays(year)` | `start`, `end` tz-aware UTC; date → name | `index=None`: no gap known |
| Retired-pid share by month | `docs/2026-11-15-routes-8-65-66-run-level-qa.md` | route, month, share | sets `cta.calendar.RETIRED_PID_FREE_FROM` |

## Outputs

| Output | Path / function | Schema | Grain |
|---|---|---|---|
| Headways | `cta.waits.headways(view, *, index=None, hold_archive=ARCHIVE_HELD_BACK) -> (DataFrame, DataFrame)` | `HEADWAY_COLUMNS = STOP_KEY + ["source", "prev_arrival_time", "arrival_time", "headway_s", "prev_run_id", "run_id", "prev_pattern_id", "pattern_id"]`; ids and `source` str, times `datetime64[ns, UTC]`, `headway_s` float64. QA: `WAIT_QA_COLUMNS = ["route"] + cta.qa.QA_COLUMNS`, stages `STAGE_ARRIVALS = "wait_arrivals"`, `STAGE_HEADWAYS = "headways"` | one row per kept headway, sorted by STOP_KEY, `arrival_time`; QA one row per route, stage and reason (`cta.qa.qa_rows`) |
| Wait cells | `cta.waits.wait_cells(headways, *, start=None, end=None, hours=None) -> (DataFrame, DataFrame)` | `WAIT_CELL_COLUMNS = STOP_KEY + ["source", "day_type", "hour_from", "hour_to", "n_days", "n_headways", "rider_s", "mean_wait_s", "mean_wait_lo_s", "mean_wait_hi_s", "even_wait_s", "p50_wait_s", "p75_wait_s", "p90_wait_s", "p95_wait_s", "share_over_10_min", "share_over_15_min"]` (hours, counts int64; seconds, shares float64; the two bounds NaN when `n_days` is 1; the percentiles and shares carry no interval); histogram `WAIT_HISTOGRAM_COLUMNS = STOP_KEY + ["source", "day_type", "hour_from", "hour_to", "bin_start_s", "share"]` | one row per (STOP_KEY, `source`, `day_type`, `hour_from`, `hour_to`) with `rider_s` > 0; histogram one row per cell and `WAIT_BIN_S` bin from 0 to the bin of its longest wait, zeros kept, shares summing to 1 |
| Day type | `cta.calendar.day_type(dates) -> Series`, `cta.calendar.DAY_TYPES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun", "holiday")` (ADR-016; travel time reuses both) | str values of `DAY_TYPES`, the input's index; a date in `cta_holidays` is `holiday`, else the weekday | one per date |
| Retired-pid cut | `cta.calendar.RETIRED_PID_FREE_FROM = {"65": "2026-07-01", "66": "2025-07-01"}` (route 8: none) | route → first service date from which no run of the route is missing under a retired pid | one per route |
| Script | `scripts/route_waits.py --root --routes --start --end [--hours 6-20] [--index] [--out data/waits/]` | `cells.parquet`, `histogram.parquet`, `qa.csv` (reader QA then wait QA) | — |
| QA baseline case | `cta.qa_baseline.FIXTURE_CASES["waits_2025_12_02_routes8_65_66"]`, key = route | `BASELINE_COLUMNS` | — |
| Docs | `cta/__init__.py` `waits` line and the `calendar` line (names the three additions); `docs/<date>-routes-8-65-66-waits.md` (Method 6) | — | — |

## Method

Prior art to copy: `notebooks/routes_8_65_66_first_results.ipynb` section 4 `headways`, `rider_wait`, `wait_table` (steps 2
and 3 change its method); `cta/views.py` `one_source_per_day` (a frame and a per-route QA table); `tests/test_views_mansueto.py`
`_build`; `tests/test_run_level_reader.py` `test_read_run_level_layout`; `scripts/route_run_level.py` (playbook "Add a CLI entry point").

1. **Arrivals.** A row whose `service_date` is before `cta.calendar.RETIRED_PID_FREE_FROM[route]` leaves as `run_list_incomplete`: runs
   under retired pids are not in the view (playbook "`rt_to_pid.csv` is stale and incomplete"), and a missing run merges two
   headways. While `ARCHIVE_HELD_BACK` is True (`hold_archive`, default), a row whose `source` is `archive` leaves as
   `archive_held_back` (owner, 2026-11-30): 2026-10-11 ran half under temporary pids and nothing flags it (Thresholds). The two
   reasons cannot overlap (archive days start 2026-09-28, after every cut date). A null key, time or source raises `ValueError`.
2. **Headways.** Per STOP_KEY, kept arrivals in time order across service dates (the first results went per service date), so
   no wait depends on the date a run is filed under: Mansueto's next-day run ids and the raw CSVs' midnight split (playbook
   gotchas) interleave in time, and the Later item on late-evening service dates does not gate this spec. A consecutive pair is
   a headway unless, first that applies: `spans_known_gap` (it overlaps an archive `known_gaps` window, whose arrivals are
   missing; `cta.archive.REASON_SPANS_KNOWN_GAP`; no archive pair exists while the hold is on); `source_change` (handoff days lose after-midnight arrivals,
   `specs/run-level-reader.md` Method 6, and the imputations differ); `service_break` (`headway_s > MAX_HEADWAY_S`, end of
   service). Equal times give 0 s, kept. QA: `wait_arrivals` counts arrivals, `headways` counts consecutive pairs (`rows_in` =
   kept arrivals − stop keys).
3. **Rider time.** A headway (a, b) is clipped to [`start` 00:00, `end` + 1 day 00:00) Chicago (`None`: unclipped) and cut at
   UTC hour boundaries, which are Chicago's clock-hour boundaries because its offsets are whole hours (cutting at local time fails on
   the repeated hour when clocks go back: pandas `floor("h")` raises there), each piece then taking its Chicago date and hour; a piece [s, e) gives waits uniform on [b − e, b − s] with weight e − s. Per cell: `rider_s` = Σ(e − s);
   `mean_wait_s` = Σ(e − s)(b − (s + e)/2) / `rider_s`; P(wait > w) = Σ max(0, min(e, b − w) − s) / `rider_s` gives the shares
   and the histogram; quantiles are exact to 1 s by a sweep over piece endpoints; `even_wait_s` = `rider_s` / (2 Σ(e − s)/h),
   half the mean headway when nothing is clipped. The first results put a headway in its midpoint's hour; here route 65's
   64-minute gap from 14:45 puts 15 rider-minutes in hour 14. Time before a key's first arrival or after its last is not rider time.
4. **Cells.** `hours=None`: 24 one-hour cells; `hours=[(6, 20)]`: one cell, 06:00 to 19:59. `day_type` follows the Chicago
   calendar date of the rider time (Saturday 00:30 is `Sat`, though Friday's service day): `holiday` on a `cta_holidays` date
   (playbook "Day slices do not exclude holidays"), else the weekday's name; no days are pooled (ADR-016, owner 2026-11-30:
   whether Mon to Thu are alike is measured in step 6, not assumed). Hours are local: the fall-back day's hour 1 holds two clock hours and the spring-forward day has no hour 2.
   Sources never pool. `n_headways`, `n_days`: headways and Chicago dates with rider time in the cell. No cell is dropped or flagged
   for being small (owner, 2026-12-01); it carries `n_days` and an interval instead. The service day is the independent unit,
   since a day's headways share its traffic and bunching. Per day d of the cell, `x_d` is its rider time and `M_d` its
   Σ(e − s)(b − (s + e)/2); R = Σ`M_d` / Σ`x_d` is `mean_wait_s`; with n = `n_days`, the half-width is
   t · √(n/(n − 1) · Σ(`M_d` − R·`x_d`)²) / Σ`x_d`, t the two-sided quantile for `WAIT_INTERVAL_LEVEL` with n − 1 degrees of freedom (4.30 for n = 3), `mean_wait_lo_s` is R minus it (not below 0) and
   `mean_wait_hi_s` R plus it. It covers only the sampling of days: not runs missing from the view, not pid 29292, not whether
   route 65's long gaps are real (Method 6).
5. **Script.** Reads one service date either side of the window (late-evening runs filed under `end` + 1, post-midnight ones
   under `start` − 1), runs steps 1 to 4 with the default `hold_archive` (the script has no switch for it) and writes only under `--out`.
6. **Real data** (a report, not a pytest), on a rebuilt `data/route_run_level/` (`docs/2026-11-20-routes-8-65-66-view-rebuild.md`):
   (a) the reader QA over the whole root, pinning the ~1.3M of `specs/run-level-reader.md` Method 2; (b) the first results' wait
   table (Mon to Thu, `hours=[(6, 20)]`, its windows), mean and even wait within 0.1 minute (estimate; measure, then pin: only
   headways across 06:00 and 20:00 move), pooled from the four day cells exactly, since both are additive in rider time (Σ
   `rider_s` × `mean_wait_s`; Σ `rider_s` / `even_wait_s`); (c) its year-apart table for routes 8 and 66; (d) raw-CSV waits,
   2026-08-13 to 2026-09-27; (e) whether Mon to Thu are alike, on routes 8 and 66 over 2026-05-01 to 2026-07-27 (12 or 13 of each weekday; route 65 is left
   out, its 3 or 4 days per weekday cannot tell a weekday effect from noise): per stop key and hour, over cells with at least `MIN_DAYS_FOR_COMPARISON` days in both weekdays,
   the difference in `mean_wait_s` between two weekdays, in units of the noise floor (the 90th percentile of one weekday's odd
   against even weeks), for the six Mon to Thu pairs and the four Fri pairs. No threshold for "alike" is set (unknown): the note
   reports those distributions per route and direction, and the owner decides whether a pooling ADR follows (ADR-016 point 4).
   (f) the interval's coverage, as measured on route 65 (Thresholds): on routes 8 and 66, for each stop-hour cell of one weekday type, the
   share of random 3-, 4-, 6- and 8-day subsets whose interval contains the all-days value, overall and among subsets passing a
   25% width rule. A dated note with `/finding` states the caveats: short-turns are invisible in
   Mansueto and trip ends are extrapolated (playbook gotcha); a run can span the overnight layover (on 2025-10-14 one 9368 run
   dated 2025-10-13 has 64 arrivals from 00:01 to 04:58); route 65's July 2026 waits rest on its recurring gaps; on 28 raw-CSV
   days route 65 has 0.6% to 1.8% of its fixes under pids the view lacks (29292, 28316; `docs/2026-11-15-routes-8-65-66-run-level-qa.md`),
   which `RETIRED_PID_FREE_FROM` does not cover (Later item "Add pid 29292").

Other matching gotchas are handled upstream (time zones, `6410.0` ids, direction, backwards times, stop windows, unreported
days: adapters and reader) or do not apply (`bracket_gap_s`, unread since sources never pool; `speed_mph`; Michigan, DLSD).

## Thresholds and exclusions

| Name | Value | Evidence | Sensitivity if changed |
|---|---|---|---|
| `RETIRED_PID_FREE_FROM` (`cta/calendar.py`) | `{"65": "2026-07-01", "66": "2025-07-01"}`; route 8 whole history | first month whose rows under retired pids are under 0.5% of the route's (route 8 0.16% to 0.44% while present; 66 0.97% in 2025-06, none from 2025-07; 65 1.55% in 2026-06, none from 2026-07). A missing share p raises an evenly spaced mean wait by about 2p (a merged pair adds 2h² to Σh²): 0.5% is about 1%, under 0.1 minute at the reference stops of routes 8 and 66. Every date lies in the Mansueto history, so only Mansueto rows leave by it (owner accepted, 2026-11-30). Necessary, not sufficient: the share counts only pids that have a parquet and no pattern; pid 29292 has no Mansueto parquet, so its runs cannot show in it, and route 65's completeness from 2026-07-01 stays unverified until the Later item "Route 65's recurring weekday gaps" (owner, 2026-12-01) | at 1% route 66 gains 2025-06 (0.97%, too close to call); route 65 has no earlier month under 1.5% |
| `MAX_HEADWAY_S` | 7200 | fixture days 2025-10-14 and 2025-12-02: daytime gaps (06:00 to 20:59) reach 67.5 min (route 8 north from 17:40); last-to-first-bus gaps 194 to 295 min on all three routes; route 66's owl headways at Chicago & Kilbourn (`525`) reach 35 min; every gap between 70 and 194 min touches the one layover-spanning run; route 65's recurring July gaps are about 64 min (first results). Owner, 2026-11-30: overnight waits are not of interest, since a rider who knows service has stopped does not wait | under about 68 min it drops real daytime gaps and flatters waits; 70 to 194 min moves only route 8's 00:00 to 04:59 cells on the fixtures |
| `WAIT_INTERVAL_LEVEL` | 0.95 | route 65, July 2026 Mansueto, the 2,049 stop-hours with all 15 Mon to Thu days (for the daytime cell at the two reference stops the same draws gave 92% to 98%): the interval from a random 3-, 4-, 6- or 8-day subset contains the 15-day value in 90%, 90%, 93% and 96% of draws (a 4-of-15 sample favours it; true coverage is likely a little lower) | a lower level narrows every interval; report only |
| `MIN_DAYS_FOR_COMPARISON` | 8 | same draws: among subsets a 25% width rule passes, the interval covers the 15-day value in 70% (3 days), 79% (4), 90% (6) and 95% (8) of draws, because a few days that happen to agree look precise; a count of days has no such selection. Routes 8 and 66 have 12 or 13 of each weekday in 2026-05-01 to 2026-07-27; route 65 has 3 or 4 in July 2026. Used by Method 6 (e) only; no cell is dropped or flagged by it (owner, 2026-12-01; it replaces the 30-headway gate, which counted headways, not days) | at 6 days a width-passing cell's interval covers 90%; at 4, 79% |
| `ARCHIVE_HELD_BACK` (`cta/waits.py`) | `True` | 2026-10-11 (the Chicago Marathon): 56.6% of route 8's raw fixes, 48.0% of route 65's and 32.6% of route 66's were under temporary pids from about 07:20 to 18:55, the view has 327 runs against 521 to 570 on other Sundays, and `calendar_flag` is empty (`docs/2026-11-15-routes-8-65-66-run-level-qa.md`; playbook "A pid list built from a few sampled days misses event days and occasional patterns"). Moot until the archive half of the view lands: the reader returns no row from 2026-09-28 to 2026-10-27 (`specs/run-level-reader.md`) | set False when the Later item "Event days" lands (Rule 2: spec and QA table); archive days then enter waits from 2026-09-28 |
| Mon to Thu "alike" criterion | unknown | measured in Method 6 (e); the owner decides from the reported distributions | decides whether ADR-016 point 4 is amended |
| `WAIT_BIN_S` | 60 | arrival times resolve to about a minute (ADR-014 point 2) | display only |
| `WAIT_QUANTILES` | (0.5, 0.75, 0.9, 0.95) | the first results' 90th percentile; the 95th as for travel time | report only |

New exclusions: `run_list_incomplete`, `archive_held_back`, `spans_known_gap` (at this stage), `source_change`, `service_break`
(Rule 2: this spec and its QA table).

## Fixtures

None new: `tests/fixtures/mansueto_2025-12-02_routes8_65_66.parquet` with `tests/fixtures/getpatterns/` (a Tuesday cut by
Chicago calendar day, so service dates 2025-12-01 to 2025-12-03 appear), plus hand-built frames and roots. The new baseline case
is recorded with `/qa --record` (a new case). Measured by the spec's prototype on that fixture: 57,917 arrivals in (route 8
22,931; 65 9,650; 66 25,336); `run_list_incomplete` 9,650 (all of route 65); 47,904 pairs; `service_break` 217 (route 8 208,
one per stop key; route 66 9); 47,687 headways.

## Acceptance tests

`tests/test_waits.py`, except `test_day_types` (`tests/test_calendar.py`). Times are Chicago unless marked; quantiles ± 1 s.

- [ ] `test_headways_sequence_and_breaks` (hand-built; `hold_archive=False` wherever a row is `archive`): at one key, 23:00 (service date D), 23:10 (D + 1), 23:20 (D) give 600 and
      600 s; two keys never pair; a 45-minute pair overlapping a hand-built `known_gaps` window (index as in `tests/test_calendar.py`)
      is `spans_known_gap`, once, even when it also changes source; `mansueto_raw` 2026-09-27 23:50 then `archive` 2026-09-28 00:05
      is `source_change`; 7200 s is kept, 7201 s is `service_break`; equal times give 0 s; `HEADWAY_COLUMNS` and dtypes; reasons
      sum to `rows_in − rows_out` per route and stage.
- [ ] `test_arrival_exclusions` (hand-built): route 65 on 2026-06-30 and route 66 on 2025-06-30 leave as `run_list_incomplete`,
      2026-07-01, 2025-07-01 and route 8 on 2022-06-01 stay; a dropped arrival is nobody's neighbour; an `archive` row on 2026-10-29
      leaves as `archive_held_back` by default and stays with `hold_archive=False`, a `mansueto_raw` row on 2026-09-27 stays either
      way; reasons sum to `rows_in − rows_out` per route.
- [ ] `test_rider_wait_even_spacing` (analytic): arrivals every 600 s from 06:00 to 08:00 on Tuesday 2025-12-02 give two `Tue`
      cells (hours 6, 7), each `rider_s` 3600, `mean_wait_s` 300, `even_wait_s` 300, p50 300, p75 450, p90 540, p95 570,
      `share_over_10_min` 0, `n_headways` 6, `n_days` 1, both interval bounds NaN, ten histogram bins of 0.1; with Tuesdays 2025-12-09
      (also every 600 s) and 2025-12-16 (every 1200 s, 06:00 to 08:00) added, the `Tue` hour-7 cell has `n_days` 3, `n_headways` 15,
      `mean_wait_s` 400, `even_wait_s` 360, `mean_wait_lo_s` 0 (−30.3 before the clip) and `mean_wait_hi_s` 830.3 ± 0.1.
- [ ] `test_rider_wait_bunched` (analytic): arrivals at 07:00, 07:02, 07:20, 07:22, 07:40, 07:42, 08:00 give an hour-7 cell with
      `mean_wait_s` 492, `even_wait_s` 300, p50 480, p75 780, p90 960, p95 1020, `share_over_10_min` 0.4, `share_over_15_min`
      0.15; histogram 0.1 in bins 0 and 60, 0.05 in bins 120 to 1020.
- [ ] `test_rider_wait_clipping` (analytic): one headway 14:45 to 15:45 gives hour 14 `rider_s` 900 and mean 3150, hour 15 `rider_s`
      2700 and mean 1350, and with `hours=[(6, 20)]` one cell of 3600 and 1800; 23:50 on 2025-12-02 to 00:10 next day with
      `start=end="2025-12-02"` gives `rider_s` 600 and mean 900; 2025-11-02 06:30Z to 07:30Z (01:30 CDT to 01:30 CST) with
      `start=end="2025-11-02"` gives one `Sun` hour-1 cell of `rider_s` 3600 and mean 1800, and 2026-03-08 07:30Z to 08:30Z (01:30 CST
      to 03:30 CDT) gives hour 1 (`rider_s` 1800, mean 2700) and hour 3 (1800, mean 900) and no hour 2; Σ `rider_s` equals the
      headways' seconds inside the window.
- [ ] `test_day_types` (hand-built; `cta.calendar.day_type`): rider time on 2025-12-01 to 2025-12-04 is `Mon`, `Tue`, `Wed`, `Thu`, Friday 2026-07-03
      `Fri`, Saturday 2026-07-04 and Thursday 2025-12-25 `holiday`, Saturday 2025-12-06 00:30 `Sat`, Sunday 2025-12-07 `Sun`; a
      key with two sources gives two cells.
- [ ] `test_waits_fixture_2025_12_02`: on `tests/fixtures/mansueto_2025-12-02_routes8_65_66.parquet`, its view built as
      `tests/test_views_mansueto.py` `_build` builds it, then `cta.views.one_source_per_day`, route 65's
      `run_list_incomplete` equals its `rows_in`; reasons sum per route and stage; the headway stage's `rows_in` is kept arrivals
      minus stop keys; no headway exceeds `MAX_HEADWAY_S`; Σ `rider_s` of the hourly cells with `start=end="2025-12-02"` equals
      the headways' seconds inside that day; the 06:00 to 20:00 `Tue` cell at (`66`, `Eastbound`, `525`) has `n_days` 1, NaN bounds and `n_headways`
      139, `mean_wait_s` 295.4 ± 0.5, `even_wait_s` 182.3 ± 0.5; `cta.qa_baseline.fixture_qa("waits_2025_12_02_routes8_65_66")`
      equals the wait QA table.
- [ ] `test_route_waits_script`: `main([...])` on a hand-built root under `tmp_path` (layout of `test_read_run_level_layout`) writes
      the three files under `--out` and nothing else; `qa.csv` holds the reader's stage and both wait stages; an arrival at 00:05
      on `end` + 1 closes the last headway of `end`; the files equal `wait_cells(headways(read_run_level(...)))`.

## Out of scope

- Per-pattern or destination-aware waits (pooled per ADR-011; the Next item on direction-only destinations); scheduled
  headways, excess wait, reliability (Phase 3, GTFS); waits for a rider who reads predictions.
- Marking event days; deciding whether route 65's Mansueto waits can be published (both Later items).
- Pooling sources, or days of the week (Mon to Thu waits on step 6 (e)); stitching the raw CSVs' midnight split; flagging
  extrapolated trip ends or layover-spanning runs.
- A stored stop-level table (ADR-011 point 4, the Phase 2 serving decision); figures (Phase 2 frontend); rider text (ADR-002).
- Intervals on percentiles or shares; intervals that cover bias (missing runs, pid 29292, the long gaps).
- Any change to `cta.views` or an adapter, or to `cta.calendar` beyond `DAY_TYPES`, `day_type` and `RETIRED_PID_FREE_FROM`; writing to
  `data/` from tests (Rule 4).

## Open questions

One. ADR-016 point 5 says the per-cell gate (`MIN_HEADWAYS_PER_CELL`) stays a flag; this spec drops it for `n_days` and an interval
(owner, 2026-12-01), so the ADR needs amending: propose ADR-017 (amends ADR-016; the travel-time spec reuses it). Answered by the
owner on 2026-11-30:

1. Event days: ship now; no wait result reads an archive day until the event-day item lands (Method 1, `ARCHIVE_HELD_BACK`). No day the reader
   returns today is a known event day (2026-10-11 lies in the October hole); the Mansueto history is unchecked.
2. Holidays are their own day type, and the other days are not pooled (Method 4); Mon to Thu likeness is measured (Method 6).
3. Gaps over `MAX_HEADWAY_S` are dropped and counted: overnight waits are not of interest.
4. `RETIRED_PID_FREE_FROM` at the 0.5% rule is accepted; it only drops Mansueto rows (route 65's raw-CSV gap is a caveat,
   Method 6). Recorded here, not as an ADR.
