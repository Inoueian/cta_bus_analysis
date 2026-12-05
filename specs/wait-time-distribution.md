# Spec: Wait-time distribution at a stop, by day of the week and hour

Status: draft
Owner: Satoru  ·  Date: 2026-11-30; revised through 2026-12-05 (`git log specs/wait-time-distribution.md` has the history).  ·  TODO item: Phase 1, Next — "Wait-time distribution — `cta/waits.py`: the wait of a rider who turns up at a random time (38% to 78% above half the mean headway at the reference stops, `docs/2026-11-20-routes-8-65-66-first-results.md`) from the run-level reader ([ADR-011](DECISIONS.md)), in cells by stop key (route, direction, stop), day of the week plus holiday ([ADR-017](DECISIONS.md)) and Chicago hour, each with its day count and an interval on the mean wait instead of a size gate ([ADR-018](DECISIONS.md); route 65's July 2026 cells hold 3 or 4 days, daytime half-widths 0.9 to 3.0 min on weekdays, `docs/2026-12-01-route-65-wait-uncertainty.md`). Measured inputs: a wait is only as good as the run list, so each route starts where its rows under retired pids fall under 0.5% (`docs/2026-11-15-routes-8-65-66-run-level-qa.md`: route 65 is missing 5.08% to 7.50% of its rows every month to 2026-05 and none from 2026-07, route 66 2% to 3% to 2025-05 and none from 2025-07, route 8 under 0.5% throughout); archive days are held back until the event-day item (under Later) and the Foundation item on the 180 s cap land; arrivals at detour stops outside their window are already gone (`specs/mansueto-stop-validity.md`); a gap that spans an archive `known_gaps` window is not a headway; the Mansueto parquet fills every stop of a pattern for each trip (99.98% or more of each dominant pattern's runs have at least 90% of its stops), so short-turns are invisible there and waits near trip ends rest on extrapolated arrivals. Route 65's July 2026 waits carry recurring hour-long gaps, 12% to 14% of daytime rider time at its reference stops (item under Later). Reference points from gtfsrt-dashboard (`docs/2026-12-03-gtfsrt-dashboard-review.md`; moved here 2026-12-05 from the dropped Phase 3 excess-wait build), answered 2026-12-05: arrivals at a pattern's last stop leave (owner; a terminating bus carries no rider onward); its "same vehicle returning" is, on Mansueto days, mostly a trip carried twice around midnight (96% of the repeats; the adapter drops one copy, item under Later), and the rest, 0.08% of daytime headways, are two runs of one vehicle id that overlap in time, whether two buses sharing an id or misassigned imputations is not established, too few to act on, so no same-vehicle rule is adopted; waits are reported at every frequency, with the random-arrival assumption stated, since there is no schedule to test 15 minutes against ([ADR-016](DECISIONS.md)); no event-count gate ([ADR-018](DECISIONS.md)); its exclusion of headways over both an hour and 4 × scheduled does not carry over, and `MAX_HEADWAY_S` cuts only at end of service. Spec: specs/wait-time-distribution.md (draft)"
Tags: `kind:spec source:mansueto source:archive stage:view topic:metrics`

## Question

A rider turns up at a stop of route R heading in direction D at a random moment of hour H on a day of the week, or on a
holiday: how long until the next bus of that route and direction, as a distribution? It is the wait half of the app (README)
and the first metric on the run-level reader. The wait reported is the **rider's wait**: arrival uniformly at random, so a
long gap weighs by its length. The rider's mean wait is 38% to 78% above half the mean headway at the reference stops
(`docs/2026-11-20-routes-8-65-66-first-results.md`), so each cell also carries the even-spacing wait, which keeps the cost of
bunching visible, and its day count and an interval on the mean, so a cell built from a few days shows how little it knows
(ADR-018). Now: the reader landed 2026-11-30.

## Inputs

| Input | Where | Schema / keys | Notes |
|---|---|---|---|
| Run-level rows | `cta.views.read_run_level(root, routes=, start=, end=, columns=WAIT_INPUT_COLUMNS, index=)` | `WAIT_INPUT_COLUMNS = STOP_KEY + ["pattern_id", "stop_sequence_index", "arrival_time", "service_date", "source"]` | one source per route and date, stop windows applied (ADR-011, ADR-014, ADR-015) |
| Archive outages, holidays | `cta.calendar.known_gaps(index)`, `cta.calendar.cta_holidays(year)` | `start`, `end` tz-aware UTC; date → name | `index=None`: no gap known |
| Pattern stops | `cta.bustracker.pattern_stops_table(pids, cache_dir)` | `PATTERN_STOP_COLUMNS`; a pattern's last stop is its largest `stop_rank`, which the view's `stop_sequence_index` equals (ADR-008) | every `pattern_id` of the view must be in it |
| Retired-pid share by month | `docs/2026-11-15-routes-8-65-66-run-level-qa.md` | route, month, share | sets `cta.calendar.RETIRED_PID_FREE_FROM` |

## Outputs

| Output | Path / function | Schema | Grain |
|---|---|---|---|
| Headways | `cta.waits.headways(view, pattern_stops, *, index=None, hold_archive=ARCHIVE_HELD_BACK) -> (headways, qa)` | `HEADWAY_COLUMNS = STOP_KEY + ["source", "prev_arrival_time", "arrival_time", "headway_s"]`; ids and `source` str, times `datetime64[ns, UTC]`, `headway_s` float64. QA: `WAIT_QA_COLUMNS = ["route"] + cta.qa.QA_COLUMNS`, stages `STAGE_ARRIVALS = "wait_arrivals"`, `STAGE_HEADWAYS = "headways"` | one row per kept headway, sorted by STOP_KEY, `arrival_time`; QA one row per route, stage and reason (`cta.qa.qa_rows`) |
| Wait cells | `cta.waits.wait_cells(headways, *, start=None, end=None, hours=None) -> (cells, histogram, qa)` | `WAIT_CELL_COLUMNS = STOP_KEY + ["source", "day_type", "hour_from", "hour_to", "n_days", "n_headways", "rider_s", "mean_wait_s", "mean_wait_lo_s", "mean_wait_hi_s", "even_wait_s", "p50_wait_s", "p75_wait_s", "p90_wait_s", "p95_wait_s", "share_over_10_min", "share_over_15_min"]` (`hour_to` exclusive; hours and counts int64; seconds and shares float64; the bounds NaN when `n_days` is 1; percentiles and shares carry no interval). `WAIT_HISTOGRAM_COLUMNS = STOP_KEY + ["source", "day_type", "hour_from", "hour_to", "bin_start_s", "share"]` (`bin_start_s` int64, `share` float64). QA: `WAIT_QA_COLUMNS`, stage `STAGE_CELLS = "wait_cells"` | cells: one row per (STOP_KEY, `source`, `day_type`, `hour_from`, `hour_to`) with `rider_s` > 0, sorted by STOP_KEY, `source`, `DAY_TYPES` order, `hour_from`; histogram, sorted likewise then by `bin_start_s`: one row per cell and `WAIT_BIN_S` bin from 0 to its last bin with a positive share, zeros between kept, shares summing to 1; QA as above, rows are headways |
| Day type | `cta.calendar.day_type(dates) -> Series`, `cta.calendar.DAY_TYPES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun", "holiday")` (ADR-017; travel time reuses both) | input a Series of ISO date strings or `datetime.date` values, as `calendar_flag` takes `service_date`; str values of `DAY_TYPES`, the input's index; a `cta_holidays` date is `holiday`, else its weekday | one per date |
| Retired-pid cut | `cta.calendar.RETIRED_PID_FREE_FROM = {"65": "2026-07-01", "66": "2025-07-01"}` (route 8: none) | route → first service date from which no run is known missing under a retired pid | one per route |
| QA baseline case | `cta.qa_baseline.FIXTURE_CASES["waits_2025_12_02_routes8_65_66"]`: the fixture's view as in `test_waits_fixture_2025_12_02`, through `one_source_per_day`, `headways(view, pattern_stops)` with the pattern table of `tests/fixtures/getpatterns/` and default keywords, and `wait_cells(start=end="2025-12-02", hours=None)`; the wait QA of its three stages, key = route | `BASELINE_COLUMNS` | — |
| Docs | `cta/__init__.py`: a `waits` line, and the `calendar` line names the three additions; CLAUDE.md "Layout": `cta/waits.py` in the import-surface list | — | — |

## Method

Prior art to copy: `notebooks/route_65_wait_uncertainty.ipynb` section 2 (`headways`, `pieces`, `day_agg`, `cell`: the method
below, measured in `docs/2026-12-01-route-65-wait-uncertainty.md`); `notebooks/routes_8_65_66_first_results.ipynb` section 4
(the first method, which steps 2 and 3 change); `cta/views.py` `one_source_per_day` (a frame and a per-route QA table);
`tests/test_views_mansueto.py` `_build`. pandas inside and at the boundary: a call covers one route and a few months (route
65, 2026-04-27 to 2026-07-27, is 840,744 arrivals); the caller splits anything larger (`specs/wait-time-real-data.md`). Both
functions return the stated columns and dtypes whatever string (`str` or `object`) and timestamp (`datetime64[s|us|ns, UTC]`)
dtypes come in, and also when the result is empty: the reader's empty frame has `object` strings and `datetime64[s, UTC]`
(`specs/run-level-reader.md`, implementation notes), and `pd.concat` of an `object` frame with a `str` one turns the strings
into `object`, so one empty route would otherwise change the dtypes of the script's whole output. An input with no rows gives
empty frames and an empty QA table (`WAIT_QA_COLUMNS`, int64 counts), as the reader does; an input whose rows all leave gives
empty frames and a QA table that counts them.

1. **Arrivals.** A row leaves for the first reason that applies. `run_list_incomplete`: its `service_date` is before
   `cta.calendar.RETIRED_PID_FREE_FROM[route]`; runs under retired pids are not in the view (playbook "`rt_to_pid.csv` is
   stale and incomplete"), and a missing run merges two headways. `archive_held_back`: its `source` is `archive` while
   `ARCHIVE_HELD_BACK` is True (`hold_archive`, default). `last_stop_arrival`: its `stop_sequence_index` is its pattern's
   last (owner, 2026-12-05): a bus ending its trip there takes no rider onward, so it is not the next bus for a rider at that
   stop. On the 2025-12-02 fixture that is 636 arrivals of routes 8 and 66; it empties five stop keys that are only ever a
   pattern's end (363 keys become 358), and at stops where a short pattern ends mid-route it raises the daytime mean wait by
   0.1 to 1.7 minutes (route 8 south at `14863`: 8.7 to 10.4). The hold covers two known faults of archive days until the
   items that fix them land: 2026-10-11 ran half under temporary pids and nothing flags it (Later, "Event days"), and the 180
   s bracket cap leaves arrival holes whose headways merge (Foundation, the 180 s cap item; playbook "Archive arrivals go
   missing where fix pairs are over 180 s apart…"). If that item keeps the cap and drops headways across holes, the reason
   lands here and `run_id` returns to the inputs. The raw CSVs are not held back: they have the same kind of hole at their
   660 s cap (85 of 21,834 pairs on the 2026-10-22 raw fixture day, 0.39%, against 355 of 116,432, 0.30%, over the archive's
   180 s on its 2026-10-29 fixture day), unmeasured as arrivals, but they are the only source for 2026-08-13 to 2026-09-27,
   so their cells are labelled `mansueto_raw` and carry the caveat (`specs/wait-time-real-data.md`). An analysis that reads
   archive days before then, the Phase 3 cross-check against Transit Almanac on 2026-11-09 to 11-13 among them, passes
   `hold_archive=False` and says so. The constant lives in `cta/waits.py`, not with the date facts in `cta/calendar.py`: it
   holds back a source, for waits only. A pattern missing from `pattern_stops`, or a null key, `service_date`, time or
   source, raises `ValueError`.
2. **Headways.** Per STOP_KEY, kept arrivals in time order across service dates (the first results went per service date), so
   no wait depends on the date a run is filed under: Mansueto's next-day run ids and the raw CSVs' midnight split (playbook
   gotchas) interleave in time, and the Later item on late-evening service dates does not gate this spec. It also puts both
   copies of a trip Mansueto carries twice across midnight into one sequence, a phantom bus a few minutes behind a real one
   between about 22:00 and 01:00, until the adapter drops one (owner, 2026-12-05; TODO.md Phase 1 Later;
   `docs/2026-12-05-mansueto-midnight-duplicate-trips.md`). There is no same-vehicle rule, unlike Transit Almanac's: the
   other repeats of one vehicle at a stop are 0.08% of daytime headways, two runs of one vehicle id that overlap in time;
   whether two buses sharing an id or misassigned imputations is not established (same note), and a rule could drop a real
   bus as easily as a phantom one. A consecutive pair is a headway unless, first that applies: `spans_known_gap` (either
   arrival is `archive` and the pair overlaps any archive `known_gaps` window, an outage or reduced polling alike, since a
   missed poll can hide an arrival whatever the v2 manifest spec decides for pairs: playbook "Archive known gaps include
   reduced-polling windows, not only outages", 24.6 h on 2026-11-04 and 11-05; `cta.archive.REASON_SPANS_KNOWN_GAP`; none
   while the hold is on); `source_change` (handoff days lose after-midnight arrivals, `specs/run-level-reader.md` Method 6,
   and the imputations differ); `service_break` (`headway_s > MAX_HEADWAY_S`, end of service). Equal times give 0 s, kept
   (they carry no rider time: Method 3). QA: `wait_arrivals` counts arrivals; `headways` counts consecutive pairs (`rows_in`
   = kept arrivals − stop keys).
3. **Rider time.** A headway (a, b) is clipped to [`start` 00:00, `end` + 1 day 00:00) Chicago, each side only when given
   (`None` leaves it open) and cut at UTC hour boundaries, which are Chicago's clock-hour boundaries because its offsets are
   whole hours (playbook "`Timestamp.floor("h")` raises on Chicago's repeated fall-back hour"); each piece then takes its
   Chicago date and hour. A piece [s, e) gives waits uniform on [b − e, b − s] with weight e − s. Per cell: `rider_s` = Σ(e −
   s); `mean_wait_s` = Σ(e − s)(b − (s + e)/2) / `rider_s`; P(wait > w) = Σ max(0, min(e, b − w) − s) / `rider_s` gives the
   shares (at `WAIT_OVER_MINUTES`) and the histogram; quantiles are exact to 1 s by a sweep over piece endpoints;
   `even_wait_s` = `rider_s` / (2 Σ(e − s)/h), half the mean headway when nothing is clipped. Time before a key's first
   arrival or after its last is not rider time. QA stage `wait_cells`: rows are headways; one with no rider time leaves as
   `no_rider_time`: wholly outside the window and `hours`, or zero-length (equal arrival times, which the `headways` stage
   keeps).
4. **Cells.** `hours=None`: 24 one-hour cells (`hour_to` = `hour_from` + 1); `hours=[(6, 20)]`: one cell, 06:00 to 19:59
   (`hour_from` 6, `hour_to` 20); several tuples give one cell each, and a tuple with `hour_from` ≥ `hour_to`, outside 0 to
   24, or overlapping another raises `ValueError`. `day_type` is `cta.calendar.day_type` of the Chicago calendar date of the
   rider time (Saturday 00:30 is `Sat`, though Friday's service day; playbook "Day slices do not exclude holidays"); no days
   are pooled (ADR-017). Hours are local: the fall-back day's hour 1 holds two clock hours, the spring-forward day has no
   hour 2. Sources never pool. `n_headways` counts distinct headways with rider time in the cell (one cut into two pieces of
   the same hour, as on the fall-back day, counts once) and `n_days` the Chicago dates. No cell is dropped or flagged for its
   size (ADR-018). The interval treats the day as the unit (ADR-018 point 1; for waits, the Chicago date of the rider time,
   the dates `n_days` counts): per day d, `x_d` its rider time and `M_d` its Σ(e − s)(b − (s + e)/2); R = Σ`M_d` / Σ`x_d` =
   `mean_wait_s`; with n = `n_days`, the half-width is t · √(n/(n − 1) · Σ(`M_d` − R·`x_d`)²) / Σ`x_d`, t the two-sided
   quantile for `WAIT_INTERVAL_LEVEL` with n − 1 degrees of freedom (4.30 for n = 3); `mean_wait_lo_s` = R minus it, not
   below 0; `mean_wait_hi_s` = R plus it. The level is nominal: on route 65 the interval contained the value from 15 days in
   90% of draws at 3 or 4 days, 93% at 6 and 96% at 8 over 06:00 to 19:59, and in 84%, 88% and 90% at the service edges,
   00:00 to 05:59 and 20:00 to 23:59 (an effective day count in the t-quantile changes that by 0.2 points at most, so the
   formula stays; `docs/2026-12-05-route-65-interval-edge-hours.md`). It covers only the sampling of days, not missing runs,
   pid 29292 or whether route 65's long gaps are real. Notes and displays say so (ADR-018 point 4). Waits are reported at
   every frequency. Where buses come less often than every 15 minutes, riders who know the timetable do not turn up at
   random, so the rider's wait overstates theirs; there is no schedule here to test that against (ADR-016), and 2 ×
   `even_wait_s`, the observed mean headway, lets a display say so. Transit Almanac's 20-event floor and its exclusion of
   headways over both an hour and 4 × scheduled do not carry over (ADR-018; TODO.md wait-time item).

## Thresholds and exclusions

| Name | Value | Evidence | Sensitivity if changed |
|---|---|---|---|
| `RETIRED_PID_FREE_FROM` (`cta/calendar.py`) | `{"65": "2026-07-01", "66": "2025-07-01"}`; route 8 whole history | first month whose rows under retired pids are under 0.5% of the route's (route 8 0.16% to 0.44% while present; 66 0.97% in 2025-06, none from 2025-07; 65 1.55% in 2026-06, none from 2026-07). A missing share p raises an evenly spaced mean wait by about 2p: 0.5% is about 1%, under 0.1 minute at the reference stops of routes 8 and 66. Every date lies in the Mansueto history, so only Mansueto rows leave by it (owner, 2026-11-30). Necessary, not sufficient: pid 29292 has no Mansueto parquet, so its runs cannot show in the share, and route 65's completeness from 2026-07-01 stays unverified until the Later item "Route 65's recurring weekday gaps" | at 1% route 66 gains 2025-06 (0.97%, too close to call); route 65 has no earlier month under 1.5% |
| `MAX_HEADWAY_S` | 7200 | fixture days 2025-10-14 and 2025-12-02: daytime gaps (06:00 to 20:59) reach 67.5 min (route 8 north from 17:40, at consecutive stops a minute apart; whether the buses did not run or runs are missing from the data is not established); last-to-first-bus gaps 194 to 295 min on all three routes; route 66's owl headways at Chicago & Kilbourn (`525`) reach 35 min; every gap between 70 and 194 min touches one run whose arrivals span the overnight layover; route 65's recurring July gaps are about 64 min (cause also open, TODO.md Later). Owner, 2026-11-30: overnight waits are not of interest | under about 65 min it drops the daytime gaps the data show, whatever their cause, and flatters waits; 70 to 194 min moves only route 8's 00:00 to 04:59 cells on the fixtures |
| `WAIT_INTERVAL_LEVEL` | 0.95 | `docs/2026-12-01-route-65-wait-uncertainty.md`: route 65's 2,049 stop-hour cells with all 15 Mon to Thu days of July 2026; an interval from 3, 4, 6 or 8 random days contains the 15-day value in 90%, 90%, 93% and 96% of draws (the daytime cell at the two reference stops: 92% to 100%); at the service edges 84%, 84%, 88% and 90% (`docs/2026-12-05-route-65-interval-edge-hours.md`) | a lower level narrows every interval; report only |
| `ARCHIVE_HELD_BACK` (`cta/waits.py`) | `True` | 2026-10-11 (the Chicago Marathon): 56.6% of route 8's raw fixes, 48.0% of route 65's and 32.6% of route 66's under temporary pids from about 07:20 to 18:55; 327 runs against 521 to 570 on other Sundays; `calendar_flag` empty (`docs/2026-11-15-routes-8-65-66-run-level-qa.md`; playbook "A pid list built from a few sampled days misses event days and occasional patterns"). Also the 180 s cap's arrival holes: on 2026-10-29, random-arrival waits rise at 118 of 1,296 stops, up to +31% (`docs/2026-12-03-archive-bracket-cap-arrival-holes.md`). The raw CSVs, with a similar share of pairs over their cap, are not held back (Method 1). Moot until the archive half of the view lands | set False when both the Later item "Event days" and the Foundation item on the 180 s cap land (Rule 2: spec and QA table) |
| `WAIT_BIN_S` | 60 | arrival times resolve to about a minute (ADR-014 point 2) | display only |
| `WAIT_QUANTILES` | (0.5, 0.75, 0.9, 0.95) | the first results' 90th percentile; the 95th as for travel time | report only |
| `WAIT_OVER_MINUTES` | (10, 15) | the first results' "riders waiting over 15 min" and its 10-minute companion; the column names follow the values | report only |

New exclusions: `run_list_incomplete`, `archive_held_back`, `last_stop_arrival`, `spans_known_gap` (at this stage),
`source_change`, `service_break`; and the QA reason `no_rider_time` (Rule 2: this spec and its QA tables).

## Fixtures

None new: `tests/fixtures/mansueto_2025-12-02_routes8_65_66.parquet` with `tests/fixtures/getpatterns/` (a Tuesday cut by
Chicago calendar day, so service dates 2025-12-01 to 2025-12-03 appear), plus hand-built frames. The new baseline case is
recorded with `/qa --record` (a new case). Measured by a scratch prototype on that fixture (the method of
`notebooks/route_65_wait_uncertainty.ipynb`, plus the last-stop rule; `/implement` re-measures): 57,917 arrivals in;
`run_list_incomplete` 9,650 (all of route 65); `last_stop_arrival` 636 (route 66 399, route 8 237); 47,631 kept arrivals at
358 stop keys; 47,273 pairs; `service_break` 214 (route 8 206, route 66 8); 47,059 headways; the baseline case's `wait_cells`
stage has those 47,059 in (route 66 24,777, route 8 22,282) and 4 out as `no_rider_time`, all zero-length (route 66 2, route
8 2). The fixture still holds Mansueto's midnight duplicates (23 trips), so these counts move when the adapter item lands.

## Acceptance tests

`tests/test_waits.py`, except `test_day_types` (`tests/test_calendar.py`). Times are Chicago unless marked Z; quantiles ± 1
s. Hand-built rows sit on a pattern of the hand-built `pattern_stops` at a rank below its last, unless a test says otherwise.

- [ ] `test_headways_sequence_and_breaks` (hand-built; `hold_archive=False` wherever a row is `archive`): at one key, 23:00
      (service date D), 23:10 (D + 1), 23:20 (D) give 600 and 600 s; two keys never pair; a 45-minute `archive` pair
      overlapping a hand-built `known_gaps` window (index as in `tests/test_calendar.py`) is `spans_known_gap`, so is a
      `mansueto_raw` to `archive` pair across it (once, not also `source_change`), and a `mansueto` pair across the same
      window is a headway; `mansueto_raw` 2026-09-27 23:50 then `archive` 2026-09-28 00:05 is `source_change`; 7200 s is
      kept, 7201 s is `service_break`; equal times give 0 s; `HEADWAY_COLUMNS` and dtypes; reasons sum to
      `rows_in − rows_out` per route and stage.
- [ ] `test_arrival_exclusions` (hand-built): route 65 on 2026-06-30 and route 66 on 2025-06-30 leave as
      `run_list_incomplete`, 2026-07-01, 2025-07-01 and route 8 on 2022-06-01 stay; a dropped arrival is nobody's neighbour;
      an `archive` row on 2026-10-29 leaves as `archive_held_back` by default and stays with `hold_archive=False`; a
      `mansueto_raw` row on 2026-09-27 stays either way; at a stop that is pattern A's last and pattern B's fourth, A's
      arrivals leave as `last_stop_arrival` and the headway runs from one B arrival to the next; a row whose pattern is not
      in `pattern_stops` raises `ValueError`; reasons sum to `rows_in − rows_out` per route; `cta.views._empty_run_level()`'s
      `WAIT_INPUT_COLUMNS` give empty headways with `HEADWAY_COLUMNS` and its dtypes and an empty QA table
      (`WAIT_QA_COLUMNS`, int64 counts), and `wait_cells` of those give empty cells, histogram and QA with their dtypes; a
      frame whose rows all leave gives the same empty headways and a QA table that counts them.
- [ ] `test_rider_wait_even_spacing` (analytic): arrivals every 600 s from 06:00 to 08:00 on Tuesday 2025-12-02 give two
      `Tue` cells (hours 6 and 7), each `rider_s` 3600, `mean_wait_s` 300, `even_wait_s` 300, p50 300, p75 450, p90 540, p95
      570, `share_over_10_min` 0, `n_headways` 6, `n_days` 1, both bounds NaN, ten histogram bins of 0.1; with Tuesdays
      2025-12-09 (every 600 s) and 2025-12-16 (every 1200 s, 06:00 to 08:00) added, the hour-7 cell has `n_days` 3,
      `n_headways` 15, `mean_wait_s` 400, `even_wait_s` 360, `mean_wait_lo_s` 0 (−30.3 before the clip), `mean_wait_hi_s`
      830.3 ± 0.1.
- [ ] `test_rider_wait_bunched` (analytic): arrivals at 07:00, 07:02, 07:20, 07:22, 07:40, 07:42, 08:00 give an hour-7 cell
      with `mean_wait_s` 492, `even_wait_s` 300, p50 480, p75 780, p90 960, p95 1020, `share_over_10_min` 0.4,
      `share_over_15_min` 0.15; histogram 0.1 in bins 0 and 60, 0.05 in bins 120 to 1020.
- [ ] `test_rider_wait_clipping` (analytic): one headway 14:45 to 15:45 gives hour 14 `rider_s` 900 and mean 3150, hour 15
      `rider_s` 2700 and mean 1350, and with `hours=[(6, 20)]` one cell (`hour_from` 6, `hour_to` 20) of 3600 and 1800,
      `hours=[(14, 15), (15, 16)]` gives the two hourly cells again and `[(14, 16), (15, 17)]` raises `ValueError`; 23:50 on
      2025-12-02 to 00:10 next day with `start=end="2025-12-02"` gives `rider_s` 600 and mean 900, and a headway wholly on
      2025-12-03 and a zero-length one (equal arrival times) leave the `wait_cells` QA as `no_rider_time`; Σ `rider_s` equals
      the headways' seconds inside the window.
- [ ] `test_rider_time_calendar` (analytic): 2025-11-02 06:30Z to 07:30Z (01:30 CDT to 01:30 CST) with
      `start=end="2025-11-02"` gives one `Sun` hour-1 cell of `rider_s` 3600, mean 1800 and `n_headways` 1; 2026-03-08 07:30Z
      to 08:30Z (01:30 CST to 03:30 CDT) gives hour 1 (`rider_s` 1800, mean 2700) and hour 3 (1800, mean 900) and no hour 2;
      a headway 00:20 to 00:40 on Saturday 2025-12-06 (both arrivals dated Friday) is a `Sat` cell; one key with `mansueto`
      rows on Thursday 2026-07-23 and `mansueto_raw` rows on Thursday 2026-08-13, at the same hour, gives two `Thu` cells of
      that hour, one per source (the reader never gives one date two sources, and on one date every pair would be a
      `source_change`).
- [ ] `test_day_types` (`cta.calendar.day_type`, hand-built): 2025-12-01 to 2025-12-04 are `Mon`, `Tue`, `Wed`, `Thu`;
      2026-07-03 `Fri`; 2026-07-04 and 2025-12-25 `holiday`; 2025-12-06 `Sat`; 2025-12-07 `Sun`; the input's index is kept.
- [ ] `test_waits_fixture_2025_12_02`: on `tests/fixtures/mansueto_2025-12-02_routes8_65_66.parquet`, its view built as
      `tests/test_views_mansueto.py` `_build` builds it (the helper copied into `tests/test_waits.py`: test modules do not
      import each other), then `cta.views.one_source_per_day`, and `headways` given the same pattern table: route 65's
      `run_list_incomplete` equals its `rows_in`; `last_stop_arrival` equals, per route, the number of view rows at their
      pattern's last rank that did not already leave as `run_list_incomplete`, counted in the test from `pattern_stops`
      (route 66 399, route 8 237, route 65 0); reasons sum per route and stage; the headway stage's `rows_in` is kept
      arrivals minus stop keys; no headway exceeds `MAX_HEADWAY_S`; Σ `rider_s` of the hourly cells with
      `start=end="2025-12-02"` equals the headways' seconds inside that day; the 06:00 to 20:00 `Tue` cell at (`66`,
      `Eastbound`, `525`) has `n_days` 1, NaN bounds, `n_headways` 139, `mean_wait_s` 295.4 ± 0.5, `even_wait_s` 182.3 ± 0.5;
      `cta.qa_baseline.fixture_qa("waits_2025_12_02_routes8_65_66")` equals the wait QA tables.

## Out of scope

- The script, the real-data report and the Mon to Thu check (`specs/wait-time-real-data.md`).
- Per-pattern or destination-aware waits (pooled per ADR-011; the Next item on direction-only destinations); scheduled
  headways, excess wait, reliability (Phase 3, GTFS); waits for a rider who reads predictions.
- Marking event days; deciding whether route 65's Mansueto waits can be published; dropping Mansueto's midnight duplicates
  (all Later items, the last in the adapter). Planner metrics (excess wait, on-time performance, bunching and gap shares):
  Transit Almanac's (ADR-016).
- Pooling sources or days of the week; stitching the raw CSVs' midnight split; flagging extrapolated trip ends or
  layover-spanning runs; loop patterns whose last stop is also their first (none on routes 8, 65 and 66; a Phase 2 check).
- Intervals on percentiles or shares; intervals that cover bias (missing runs, pid 29292, the long gaps); any size gate.
- A stored stop-level table (ADR-011 point 4, the Phase 2 serving decision); figures (Phase 2 frontend); rider text
  (ADR-002).
- Any change to `cta.views` or an adapter, or to `cta.calendar` beyond `DAY_TYPES`, `day_type` and `RETIRED_PID_FREE_FROM`;
  writing to `data/` from tests (Rule 4).

## Open questions

None. Answered by the owner on 2026-11-30: ship without the event-day item, holding archive days back (Method 1); holidays
are their own day type and no days are pooled (ADR-017); gaps over `MAX_HEADWAY_S` are dropped and counted; the 0.5% rule
behind `RETIRED_PID_FREE_FROM` stands, recorded here, not as an ADR. On 2026-12-01: the day-type and run-list facts live in
`cta/calendar.py`; the run-list constant is named for what it measures; rider time is cut at UTC hours; the count gate gives
way to `n_days` and an interval (ADR-018, amending ADR-017 point 5); the script and real-data report are their own spec. On
2026-12-05, after main's PR #39: arrivals at a pattern's last stop leave; Mansueto's midnight duplicates are removed in the
adapter, not here.
