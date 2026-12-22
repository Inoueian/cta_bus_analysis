# Spec: Wait-time distribution at a stop, by day of the week and hour

Status: done (implemented 2026-12-07 on branch `claude/modest-brown-jjp1u8`; QA in `docs/2026-12-07-wait-time-fixture-qa.md`; notes at the end)
Owner: Satoru  ·  Date: 2026-11-30; revised through 2026-12-07 (`git log specs/wait-time-distribution.md` has the history).  ·  TODO item: Phase 1, Next — "Wait-time distribution — `cta/waits.py`: the wait of a rider who turns up at a random time (38% to 78% above half the mean headway at the reference stops, `docs/2026-11-20-routes-8-65-66-first-results.md`) from the run-level reader ([ADR-011](DECISIONS.md)), in cells by stop key (route, direction, stop), day of the week plus holiday ([ADR-017](DECISIONS.md), [ADR-019](DECISIONS.md)) and Chicago hour, each with its day count and an interval on the mean wait instead of a size gate ([ADR-018](DECISIONS.md); route 65's July 2026 cells hold 3 or 4 days, daytime half-widths 0.9 to 3.0 min on weekdays, `docs/2026-12-01-route-65-wait-uncertainty.md`). Measured inputs: a wait is only as good as the run list, so each route starts where its rows under retired pids fall under 0.5% (`docs/2026-11-15-routes-8-65-66-run-level-qa.md`: route 65 is missing 5.08% to 7.50% of its rows every month to 2026-05 and none from 2026-07, route 66 2% to 3% to 2025-05 and none from 2025-07, route 8 under 0.5% throughout); archive days are held back until the event-day item (under Later) and the Foundation item on the 180 s cap land; arrivals at detour stops outside their window are already gone (`specs/mansueto-stop-validity.md`); a gap that spans an archive `known_gaps` window is not a headway; the Mansueto parquet fills every stop of a pattern for each trip (99.98% or more of each dominant pattern's runs have at least 90% of its stops), so short-turns are invisible there and waits near trip ends rest on extrapolated arrivals. Route 65's July 2026 waits carry recurring hour-long gaps, 12% to 14% of daytime rider time at its reference stops (item under Later). Reference points from gtfsrt-dashboard (`docs/2026-12-03-gtfsrt-dashboard-review.md`; moved here 2026-12-05 from the dropped Phase 3 excess-wait build), answered 2026-12-05: arrivals at a pattern's last stop leave (owner; a terminating bus carries no rider onward); its "same vehicle returning" is, on Mansueto days, mostly a trip carried twice around midnight (96% of the repeats; the adapter drops one copy, item under Later), and the rest, 0.08% of daytime headways, are two runs of one vehicle id that overlap in time, whether two buses sharing an id or misassigned imputations is not established, too few to act on, so no same-vehicle rule is adopted; waits are reported at every frequency, with the random-arrival assumption stated, since there is no schedule to test 15 minutes against ([ADR-016](DECISIONS.md)); no event-count gate ([ADR-018](DECISIONS.md)); its exclusion of headways over both an hour and 4 × scheduled does not carry over, and `MAX_HEADWAY_S` cuts only at end of service. Spec: specs/wait-time-distribution.md (draft)"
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
| Wait cells | `cta.waits.wait_cells(headways, *, start: str | None = None, end: str | None = None, hours: list[tuple[int, int]] | None = None) -> (cells, histogram, qa)` | `WAIT_CELL_COLUMNS = STOP_KEY + ["source", "day_type", "hour_from", "hour_to", "n_days", "n_headways", "rider_s", "mean_wait_s", "mean_wait_lo_s", "mean_wait_hi_s", "even_wait_s", "p50_wait_s", "p75_wait_s", "p90_wait_s", "p95_wait_s", "share_over_10_min", "share_over_15_min"] + POOL_SUM_COLUMNS`, where `POOL_SUM_COLUMNS = ["sum_resid_sq", "sum_rider_sq", "sum_rider_resid"]` (float64, sums over the cell's dates for pooling, `specs/pooled-wait-cells.md` Method 1; ADR-021) (`hour_to` exclusive; hours and counts int64; seconds and shares float64; the bounds NaN when `n_days` is 1; percentiles and shares carry no interval). `WAIT_HISTOGRAM_COLUMNS = STOP_KEY + ["source", "day_type", "hour_from", "hour_to", "bin_start_s", "share"]` (`bin_start_s` int64, `share` float64). QA: `WAIT_QA_COLUMNS`, stage `STAGE_CELLS = "wait_cells"` | cells: one row per (STOP_KEY, `source`, `day_type`, `hour_from`, `hour_to`) with `rider_s` > 0, sorted by STOP_KEY, `source`, `DAY_TYPES` order, `hour_from`; histogram, sorted likewise then by `bin_start_s`: one row per cell and `WAIT_BIN_S` bin from 0 to its last bin with a positive share, zeros between kept, shares summing to 1; QA as above, rows are headways |
| Day type | `cta.calendar.day_type(dates) -> Series`, `cta.calendar.DAY_TYPES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun", "holiday")` (ADR-017, ADR-019; travel time reuses both) | input a Series of ISO date strings or `datetime.date` values, as `calendar_flag` takes `service_date`; str values of `DAY_TYPES`, the input's index | one per date |
| Holiday dates | `cta.calendar.cta_holidays(year) -> dict[datetime.date, str]`, changed (ADR-019; Method 1) | date → holiday name, `"<holiday> (observed)"` for a moved date | one per date in `year` on which CTA runs a holiday's Sunday schedule |
| Retired-pid cut | `cta.calendar.RETIRED_PID_FREE_FROM = {"65": "2026-07-01", "66": "2025-07-01"}` (route 8: none) | route → first service date from which no run is known missing under a retired pid | one per route |
| QA baseline case | `cta.qa_baseline.FIXTURE_CASES["waits_2025_12_02_routes8_65_66"]`: the fixture's view as in `test_waits_fixture_2025_12_02`, through `one_source_per_day`, `headways(view, pattern_stops)` with the pattern table of `tests/fixtures/getpatterns/` and default keywords, and `wait_cells(start=end="2025-12-02", hours=None)`; the wait QA of its three stages, key = route | `BASELINE_COLUMNS` | — |
| Docs | `cta/__init__.py`: a `waits` line, and the `calendar` line names the three additions and the observed holiday dates, as the `cta_holidays` docstring does; CLAUDE.md "Layout": `cta/waits.py` in the import-surface list | — | — |

## Method

Prior art to copy: `notebooks/route_65_wait_uncertainty.ipynb` section 2 (`headways`, `pieces`, `day_agg`, `cell`: Methods 4
to 7, measured in `docs/2026-12-01-route-65-wait-uncertainty.md`); `notebooks/routes_8_65_66_first_results.ipynb` section 4
(the first method, which Methods 4 and 5 change); `cta/views.py` `one_source_per_day` (a frame and a per-route QA table);
`tests/test_views_mansueto.py` `_build`.

Use pandas inside and at the boundary: a call covers one route and a few months (route 65, 2026-04-27 to 2026-07-27, is
840,744 arrivals), and the caller raises over `MAX_WINDOW_DAYS` instead of splitting (`scripts/route_waits.py`, `specs/wait-time-real-data.md`).

1. **Day type.** Add `DAY_TYPES`, `day_type(dates)` and `RETIRED_PID_FREE_FROM` (Thresholds) to `cta/calendar.py`, and
   change `cta_holidays(year)` to return the dates CTA runs a holiday's Sunday schedule (ADR-019; Thresholds): each of the six
   holidays on its own date when it falls Monday to Friday, on the Friday before when it falls on a Saturday and on the
   Monday after when it falls on a Sunday, a moved date named `"<holiday> (observed)"`; the dates falling in `year`, so
   `cta_holidays(2027)` holds 2027-12-31 for New Year's Day 2028. `day_type` maps a date to `holiday` when `cta_holidays` of
   its year holds it, else to its weekday, `Mon` to `Sun`, and keeps the input's index; a weekend holiday's own date keeps
   its weekday (ADR-017 point 1; ADR-019 point 2). `calendar_flag` reads the same list, so it flags the observed dates in
   place of the weekend ones (playbook "Holidays and archive outages are flags, not drops").
2. **Inputs.** `headways` raises `ValueError` when a `pattern_id` of the view is not in `pattern_stops`, or when a STOP_KEY
   column, `service_date`, `arrival_time` or `source` holds a null; `wait_cells` raises it when a STOP_KEY column, `source`,
   `prev_arrival_time`, `arrival_time` or `headway_s` of its input holds a null. Both return the stated columns and dtypes
   whatever string (`str` or `object`) and timestamp (`datetime64[s|us|ns, UTC]`) dtypes come in. An input with no rows
   gives empty frames and an empty QA table (`WAIT_QA_COLUMNS`, int64 counts), as the reader does; an input whose rows all
   leave gives empty frames and a QA table that counts them (the reader's empty frame has `object` strings and
   `datetime64[s, UTC]`: `specs/run-level-reader.md` implementation notes).
3. **Arrivals.** Drop each row for the first of these reasons that applies, counting it in QA stage `wait_arrivals`:
   - `run_list_incomplete`: its `service_date` is before `RETIRED_PID_FREE_FROM[route]`; a route not in it has no cut;
   - `archive_held_back`: its `source` is `archive` and `hold_archive` is True (default `ARCHIVE_HELD_BACK`, a constant of
     `cta/waits.py`, not `cta/calendar.py`: it holds back a source, for waits only);
   - `last_stop_arrival`: its `stop_sequence_index` equals the largest `stop_rank` of its `pattern_id` in `pattern_stops`.

   Dropped rows take no part in Method 4. Evidence for each: Thresholds. An analysis that reads archive days before the hold
   is lifted, the Phase 3 cross-check against Transit Almanac on 2026-11-09 to 11-13 among them, passes `hold_archive=False`
   and says so.
4. **Headways.** For each STOP_KEY, sort the kept arrivals by `arrival_time` across service dates and pair each with the
   next (not per service date: Mansueto's next-day run ids and the raw CSVs' midnight split interleave in time, playbook
   "Mansueto run ids date some late-evening runs to the next day" and "Mansueto raw day files are calendar days, not service
   days"; the Later item on late-evening service dates does not gate this spec). Drop a pair for the first of these that
   applies, counting it in QA stage `headways`:
   - `spans_known_gap`: either arrival's `source` is `archive` and the pair (a, b) overlaps a window of
     `cta.calendar.known_gaps(index)`, that is a < its end and b > its start, so a pair that only touches a window is kept
     (as `cta.archive.fix_pairs` tests fix pairs; `cta.archive.REASON_SPANS_KNOWN_GAP`);
   - `source_change`: the two arrivals' sources differ;
   - `service_break`: `headway_s` > `MAX_HEADWAY_S`.

   Keep every other pair as a headway, a pair at equal times included (0 s; it carries no rider time, Method 5). The stage's
   `rows_in` is kept arrivals minus stop keys.
5. **Rider time.** Clip each headway (a, b) to [`start` 00:00, `end` + 1 day 00:00) Chicago, each side only when given
   (`None` leaves it open; `start` and `end` are inclusive ISO date strings, Chicago dates, as `read_run_level` takes them).
   Cut what remains at UTC hour boundaries, which are Chicago's clock-hour boundaries because its
   offsets are whole hours (playbook "`Timestamp.floor("h")` raises on Chicago's repeated fall-back hour"), and give each
   piece [s, e) the Chicago date and hour of s. Keep only pieces of positive length inside `hours` (Method 6). A headway left
   with no piece leaves QA stage `wait_cells` as `no_rider_time` (rows of that stage are headways): wholly outside the window
   or `hours`, or zero-length. Time before a key's first arrival or after its last is not rider time.
6. **Cells.** Group the pieces by STOP_KEY, `source`, `day_type` of the piece's Chicago date (Method 1; Saturday 00:30 is
   `Sat` though Friday's service day, ADR-017 point 3; playbook "Day slices do not exclude holidays") and hour range. A
   piece [s, e) of headway (a, b) gives waits uniform on [b − e, b − s] with weight e − s. Per cell:
   - `rider_s` = Σ(e − s); `mean_wait_s` = Σ(e − s)(b − (s + e)/2) / `rider_s`;
   - `even_wait_s` = `rider_s` / (2 Σ(e − s)/(b − a)), half the mean headway when nothing is clipped;
   - P(wait > w) = Σ max(0, min(e, b − w) − s) / `rider_s` gives `share_over_<m>_min` at each of `WAIT_OVER_MINUTES` and
     the histogram: `WAIT_BIN_S` bins from 0 to the last bin with a positive share, zero bins between kept, shares summing
     to 1;
   - `p<q>_wait_s` at each q of `WAIT_QUANTILES`: the smallest w with P(wait ≤ w) ≥ q, exact to 1 s by a sweep over piece
     endpoints (on a flat stretch, where pieces' wait ranges do not meet, its lower end);
   - `n_headways`, the distinct headways with a piece in the cell (one cut into two pieces of one cell counts once), and
     `n_days`, the distinct Chicago dates of its pieces.

   Hour ranges: `hours=None` gives 24 one-hour cells (`hour_to` = `hour_from` + 1); `hours=[(6, 20)]` gives one cell, 06:00
   to 19:59; several tuples give one cell each; a tuple with `hour_from` ≥ `hour_to`, outside 0 to 24, or overlapping
   another raises `ValueError`. Hours are local: the fall-back day's hour 1 holds two clock hours, and the spring-forward day
   has no hour 2. Write a row only for a cell with `rider_s` > 0, sorted as Outputs says. Never pool sources or day types
   (ADR-017), and never drop or flag a cell for its size (ADR-018 point 2).
7. **Interval.** For each cell, with the Chicago date of its pieces as the unit (ADR-018 point 1): for each of its n =
   `n_days` dates d, x_d = Σ(e − s) and M_d = Σ(e − s)(b − (s + e)/2) over d's pieces; R = ΣM_d / Σx_d, which is
   `mean_wait_s`; the half-width is t · √(n/(n − 1) · Σ(M_d − R·x_d)²) / Σx_d, with t the two-sided Student t quantile at
   `WAIT_INTERVAL_LEVEL` on n − 1 degrees of freedom (4.30 for n = 3). Set `mean_wait_lo_s` = max(0, R − half-width) and
   `mean_wait_hi_s` = R + half-width, both NaN when `n_days` is 1. Percentiles and shares get no interval. The interval
   covers only the sampling of days (ADR-018 point 4; its measured coverage: Thresholds, `WAIT_INTERVAL_LEVEL`).

## Thresholds and exclusions

| Name | Value | Evidence | Sensitivity if changed |
|---|---|---|---|
| `RETIRED_PID_FREE_FROM` (`cta/calendar.py`) | `{"65": "2026-07-01", "66": "2025-07-01"}`; route 8 whole history | first month whose rows under retired pids are under 0.5% of the route's (route 8 0.16% to 0.44% while present; 66 0.97% in 2025-06, none from 2025-07; 65 1.55% in 2026-06, none from 2026-07). Runs under retired pids are missing from the view, and a missing run merges two headways (playbook "`rt_to_pid.csv` is stale and incomplete"): a missing share p raises an evenly spaced mean wait by about 2p, so 0.5% is about 1%, under 0.1 minute at the reference stops of routes 8 and 66. Every date lies in the Mansueto history, so only Mansueto rows leave by it (owner, 2026-11-30). Necessary, not sufficient: pid 29292 has no Mansueto parquet, so its runs cannot show in the share, and route 65's completeness from 2026-07-01 stays unverified until the Later item "Route 65's recurring weekday gaps" | at 1% route 66 gains 2025-06 (0.97%, too close to call); route 65 has no earlier month under 1.5% |
| Holiday dates (`cta_holidays`) | a weekend holiday on its observed weekday: Saturday to the Friday before, Sunday to the Monday after; the weekend date keeps its weekday | CTA's schedules page: Sunday schedules on the six holidays "(and/or on their dates of observance)"; its release of 2026-07-02: a Sunday/Holiday schedule on Friday 7/3 and regular service on Saturday 7/4. Measured on Mansueto rows per day (`docs/2026-12-07-cta-holiday-observance.md`): 2026-07-03 at Sunday level and 2026-07-04 at Saturday level on routes 8, 65 and 66; the Mondays 2022-12-26 and 2023-01-02 at Sunday level in the morning on routes 8 and 65 (route 66 does not decide). Owner, 2026-12-07 (ADR-019). The Saturday rule rests on one holiday: a Saturday Christmas or New Year's Day is unmeasured (next 2027-12-24 and 25, 2027-12-31 and 2028-01-01) | flagging the weekend date as well puts a Saturday-service day in `holiday` (2026-07-04); flagging only the weekend date, as before ADR-019, puts a Sunday-service day in `Fri` (2026-07-03) and two in `Mon` |
| `ARCHIVE_HELD_BACK` (`cta/waits.py`) | `True` | Two known faults of archive days, until the items that fix them land. 2026-10-11 (the Chicago Marathon): 56.6% of route 8's raw fixes, 48.0% of route 65's and 32.6% of route 66's under temporary pids from about 07:20 to 18:55; 327 runs against 521 to 570 on other Sundays; `calendar_flag` empty (`docs/2026-11-15-routes-8-65-66-run-level-qa.md`; playbook "A pid list built from a few sampled days misses event days and occasional patterns"; TODO.md Later, "Event days"). The 180 s cap's arrival holes merge headways: on 2026-10-29, random-arrival waits rise at 118 of 1,296 stops, up to +31% (`docs/2026-12-03-archive-bracket-cap-arrival-holes.md`; playbook "Archive arrivals go missing where fix pairs are over 180 s apart…"; TODO.md Foundation). The raw CSVs are not held back: they have the same kind of hole at their 660 s cap (85 of 21,834 pairs on the 2026-10-22 raw fixture day, 0.39%, against 355 of 116,432, 0.30%, over the archive's 180 s on its 2026-10-29 fixture day), unmeasured as arrivals, but they are the only source for 2026-08-13 to 2026-09-27, so their cells are labelled `mansueto_raw` and carry the caveat (`specs/wait-time-real-data.md`). Moot until the archive half of the view lands | set False when both the Later item "Event days" and the Foundation item on the 180 s cap land (Rule 2: spec and QA table). If that item keeps the cap and drops headways across holes, its reason lands in this spec and `run_id` returns to `WAIT_INPUT_COLUMNS` |
| `last_stop_arrival` | an arrival at its pattern's largest `stop_rank` | owner, 2026-12-05: a bus ending its trip there takes no rider onward, so it is not the next bus for a rider at that stop. On the 2025-12-02 fixture: 636 arrivals of routes 8 and 66; it empties five stop keys that are only ever a pattern's end (363 keys become 358), and at the four stops where a short pattern ends mid-route and other patterns still call it raises the daytime (06:00 to 19:59) mean wait by 0.1 to 1.6 minutes (route 8 south at `14863`: 8.75 to 10.36) | keeping them understates the wait where a short pattern ends mid-route |
| `spans_known_gap` | any overlap with an archive `known_gaps` window, outage or reduced polling alike | a missed poll can hide an arrival whatever the v2 manifest spec decides for pairs (playbook "Archive known gaps include reduced-polling windows, not only outages": 24.6 h on 2026-11-04 and 11-05). None while the hold is on | keeping reduced-polling pairs keeps headways that may hide an arrival |
| `source_change` | the two arrivals' sources differ | handoff days lose after-midnight arrivals (`specs/run-level-reader.md` Method 6), and the imputations differ | a cross-source headway mixes two imputations |
| `MAX_HEADWAY_S` | 7200 | fixture days 2025-10-14 and 2025-12-02: daytime gaps (06:00 to 20:59) reach 67.5 min (route 8 north from 17:40, at consecutive stops a minute apart; whether the buses did not run or runs are missing from the data is not established); last-to-first-bus gaps 194 to 295 min on all three routes; route 66's owl headways at Chicago & Kilbourn (`525`) reach 35 min; every gap between 70 and 194 min touches one run whose arrivals span the overnight layover; route 65's recurring July gaps are about 64 min (cause also open, TODO.md Later). Owner, 2026-11-30: overnight waits are not of interest | under about 65 min it drops the daytime gaps the data show, whatever their cause, and flatters waits; 70 to 194 min moves only route 8's 00:00 to 04:59 cells on the fixtures |
| `WAIT_INTERVAL_LEVEL` | 0.95 | nominal. `docs/2026-12-01-route-65-wait-uncertainty.md`: route 65's 2,049 stop-hour cells with all 15 Mon to Thu days of July 2026; an interval from 3, 4, 6 or 8 random days contains the 15-day value in 90%, 90%, 93% and 96% of draws over 06:00 to 19:59 (the daytime cell at the two reference stops: 92% to 100%); at the service edges, 00:00 to 05:59 and 20:00 to 23:59, 84%, 84%, 88% and 90% (`docs/2026-12-05-route-65-interval-edge-hours.md`, which also finds that an effective day count in the t-quantile moves coverage by 0.2 points at most, so the formula stays). It covers only the sampling of days, not missing runs, pid 29292 or whether route 65's long gaps are real; notes and displays say so (ADR-018 point 4) | a lower level narrows every interval; report only |
| `WAIT_BIN_S` | 60 | arrival times resolve to about a minute (ADR-014 point 2) | display only |
| `WAIT_QUANTILES` | (0.5, 0.75, 0.9, 0.95) | the first results' 90th percentile; the 95th as for travel time | report only |
| `WAIT_OVER_MINUTES` | (10, 15) | the first results' "riders waiting over 15 min" and its 10-minute companion; the column names follow the values | report only |

New exclusions: `run_list_incomplete`, `archive_held_back`, `last_stop_arrival`, `spans_known_gap` (at this stage),
`source_change`, `service_break`; and the QA reason `no_rider_time` (Rule 2: this spec and its QA tables). Changed:
the holiday list (`cta_holidays`, ADR-019); no fixture day is a holiday or an observed date, so no QA table moves.

## Fixtures

None new: `tests/fixtures/mansueto_2025-12-02_routes8_65_66.parquet` with `tests/fixtures/getpatterns/` (a Tuesday cut by
Chicago calendar day, so service dates 2025-12-01 to 2025-12-03 appear), plus hand-built frames. The new baseline case is
recorded with `/qa --record` (a new case). The counts `test_waits_fixture_2025_12_02` requires were measured on that fixture
by a scratch prototype (the method of `notebooks/route_65_wait_uncertainty.ipynb`, plus the last-stop rule), which passed the
eight acceptance tests this spec had before 2026-12-06. Hand-built cases added since have not run against any code; their
numbers are analytic, recomputed from the formulas of Methods 5 to 7 by a script. On 2026-12-06 every count the fixture test
requires, and its `525` cell, were re-derived by a direct pandas pass over the rules of Methods 3 to 6, independent of the
prototype, and matched; the view holds the same 57,917 rows with or without the committed stop windows. The per-route split
of the `wait_cells` stage's 47,059 headways is route 66 24,777 and route 8 22,282.
The fixture still holds Mansueto's midnight duplicates (23 trips), so these counts move when the adapter item lands, and
that item's spec re-pins them.

## Acceptance tests

`tests/test_waits.py`, except `test_day_types` (`tests/test_calendar.py`). Times are Chicago wall-clock unless marked Z,
stored tz-aware UTC; quantiles ± 1 s, other seconds ± 0.01 s unless a case says otherwise.

Changed assertions (ADR-019, a behaviour change, Rule 7): in `tests/test_calendar.py`, `test_cta_holidays_2026` asserts
2026-07-03 `"Independence Day (observed)"` in place of 2026-07-04 `"Independence Day"`, and
`test_calendar_flag_coverage_gap` passes 2026-07-03 in place of 2026-07-04 and expects
`holiday:Independence Day (observed)`. No other test moves.

Hand-built defaults (a case names only what differs):

- View rows, `WAIT_INPUT_COLUMNS`: route `8` (no `RETIRED_PID_FREE_FROM` cut), direction `Northbound`, stop `S1`, source
  `mansueto`, pattern `P1` at `stop_sequence_index` 1, on Tuesday 2025-12-02, `service_date` the Chicago date of
  `arrival_time`; ids `str`, times `datetime64[ns, UTC]`. "Arrivals at T1, T2, …" is one such row per time, and "a
  headway T1 to T2" is the arrivals at T1 and T2. Rows are passed in the order a case lists them. Sources are labels here:
  neither function reads declared coverage, so a case may date a row of any source anywhere.
- `pattern_stops`, `PATTERN_STOP_COLUMNS`: pattern `P1` with `stop_rank` 0 to 4 at stops `S0` to `S4` (last rank 4), and
  pattern `P2`, its short turn, with `stop_rank` 0 to 3 at stops `S0` to `S3` (last rank 3).
- `headways(view, pattern_stops)` with `index=None` and `hold_archive` at its default (True); `wait_cells(headways)` with
  `start=None`, `end=None`, `hours=None`. A case that names only a `wait_cells` keyword passes its arrivals through
  `headways` at its defaults, then `wait_cells`.
- `KG`, a hand-built index in the shape of `tests/test_calendar.py`'s: `{"known_gaps": [{"start": "2026-10-29T07:15-05:00",
  "end": "2026-10-29T07:30-05:00", "feeds": ["bus"], "note": "test"}]}`.

- [ ] `test_day_types` (hand-built; `cta.calendar.day_type` and `cta.calendar.cta_holidays`):
  - ISO strings 2025-12-01, 12-02, 12-03, 12-04, 12-06 and 12-07 → `Mon`, `Tue`, `Wed`, `Thu`, `Sat`, `Sun`.
    *Pins:* Method 1.
  - 2025-12-25 (a Thursday) → `holiday`. *Pins:* Method 1; ADR-017 point 2. *Catches:* taking the weekday before looking in
    `cta_holidays`.
  - 2026-07-03, the Friday before Independence Day on a Saturday, and 2022-12-26 and 2023-01-02, the Mondays after
    Christmas and New Year's Day on a Sunday → `holiday`; the holidays' own dates 2026-07-04, 2022-12-25 and 2023-01-01 →
    `Sat`, `Sun`, `Sun`. *Pins:* Method 1; ADR-019 points 1 and 2. *Catches:* flagging a weekend holiday's own date (the
    list before ADR-019), or flagging both dates.
  - `cta_holidays(2026)` → six dates, 2026-07-03 `"Independence Day (observed)"` among them and no 2026-07-04;
    `cta_holidays(2027)` → seven, among them 2027-07-05 `"Independence Day (observed)"`, 2027-12-24 `"Christmas Day
    (observed)"` and 2027-12-31 `"New Year's Day (observed)"`; `cta_holidays(2028)` → five, without 2028-01-01. *Pins:*
    Method 1; ADR-019 point 3. *Catches:* filing 2027-12-31 under 2028, where `day_type` of a 2027 date never looks.
  - the dates above as `datetime.date` values in a Series indexed 10, 11, … → the same values, and the input's index.
    *Pins:* Method 1.
  - `DAY_TYPES` → `("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun", "holiday")`. *Pins:* Method 1; Outputs.
- [ ] `test_wait_inputs` (hand-built):
  - `headways` given one row on pattern `P9`, absent from `pattern_stops` → `ValueError`. *Pins:* Method 2. *Catches:*
    treating an unknown pattern as never at its last stop.
  - `headways` given one row with a null, in turn, in `route`, `direction`, `stop_id`, `service_date`, `arrival_time` and
    `source` (a parametrize row each) → `ValueError`. *Pins:* Method 2. *Catches:* a null key forming its own group, or NaT
    sorting first.
  - `wait_cells` given the headways of arrivals at 07:00 and 07:10 with one value set to null, in turn, in `route`,
    `direction`, `stop_id`, `source`, `prev_arrival_time`, `arrival_time` and `headway_s` (a parametrize row each) →
    `ValueError`. *Pins:* Method 2. *Catches:* a null key forming its own group, or a NaN `headway_s` turning into a NaN mean.
  - arrivals at 07:00, 07:10 and 07:20 with `object` ids and `datetime64[us, UTC]` times → headways equal, dtypes checked,
    to those of the same rows with `str` ids and `datetime64[ns, UTC]`; and `wait_cells` of the headways cast to `object`
    and `datetime64[us, UTC]` → cells, histogram and QA equal, dtypes checked, to those of the uncast ones. *Pins:* Method 2.
    *Catches:* passing input dtypes through, which changes the script's dtypes when routes are concatenated.
  - `cta.views._empty_run_level()[WAIT_INPUT_COLUMNS]` → empty headways with `HEADWAY_COLUMNS` and their dtypes and an empty
    QA table (`WAIT_QA_COLUMNS`, int64 counts); `wait_cells` of those → empty cells, histogram and QA with their columns and
    dtypes. *Pins:* Method 2. *Catches:* a crash, or `object` columns, on an empty route.
  - arrivals of route `65` at 07:00, 07:10 and 07:20 on 2026-06-30 → empty headways with their dtypes, and
    a QA table whose `wait_arrivals` row for route `65` has 3 in, 0 out and `run_list_incomplete` 3. *Pins:* Method 2.
    *Catches:* returning the bare empty QA table when rows were dropped.
- [ ] `test_arrival_exclusions` (hand-built):
  - a route `65` row with `service_date` 2026-06-30 and arrival 2026-07-01 00:30 (a late run filed under the earlier date)
    → leaves as `run_list_incomplete`; a route `65` row with `service_date` 2026-07-01 → stays. *Pins:* Method 3;
    `RETIRED_PID_FREE_FROM["65"]`. *Catches:* cutting on the arrival's Chicago date, or `<=` for `<`.
  - route `66` rows with `service_date` 2025-06-30 → `run_list_incomplete`; with 2025-07-01 → stay. *Pins:*
    `RETIRED_PID_FREE_FROM["66"]`.
  - route `8` rows on 2022-06-01 → stay. *Pins:* Method 3, a route with no cut. *Catches:* a `KeyError`, or dropping a route
    missing from the dict.
  - route `65` at one key: 2026-06-30 23:50 (`service_date` 2026-06-30), then 2026-07-01 00:10 and 00:20 (`service_date`
    2026-07-01) → one headway, 00:10 to 00:20, 600 s. *Pins:* Method 3, dropped rows take no part in Method 4. *Catches:*
    pairing before dropping, which leaves a 23:50 to 00:10 headway.
  - an `archive` row on 2026-10-29 → leaves as `archive_held_back`; with `hold_archive=False` → stays. *Pins:*
    `ARCHIVE_HELD_BACK`.
  - a `mansueto_raw` row on 2026-09-27 → stays. *Pins:* Method 3. *Catches:* holding back every source but `mansueto`.
  - at stop `S3`: `P1` rows (rank 3) at 07:00 and 07:20 and a `P2` row (rank 3, its last) at 07:10 → the `P2` row leaves as
    `last_stop_arrival`; one headway, 07:00 to 07:20, 1200 s. *Pins:* Method 3, `last_stop_arrival`. *Catches:* judging
    "last" per direction (rank 4 of `P1`), which keeps the `P2` row, or per stop (`S3` ends `P2`), which drops the `P1`
    rows too and leaves no headway.
  - an `archive` row at stop `S3` on `P2` at rank 3 → `archive_held_back` only, counted once. *Pins:* Method 3, first reason
    that applies.
  - each case above → per route, the `wait_arrivals` reasons sum to `rows_in − rows_out`.
- [ ] `test_headways_sequence_and_breaks` (hand-built):
  - at one key, in the reader's order (by service date, then run): 23:00 and 23:20 with `service_date` 2025-12-02, then
    23:10 with `service_date` 2025-12-03 → headways 23:00 to 23:10 and 23:10 to 23:20, 600 s each. *Pins:* Method 4, sort
    by time across service dates. *Catches:* pairing within a service date (one 1200 s headway), or in input order (1200 s,
    then −600 s).
  - arrivals at 07:00 and 07:10 at (`8`, `Northbound`, `S1`) and at 07:05 at (`8`, `Southbound`, `S1`) → one headway,
    600 s, at the northbound key. *Pins:* Method 4. *Catches:* grouping by stop alone.
  - `archive` arrivals at 07:00 and 07:45 on 2026-10-29, `index=KG`, `hold_archive=False` → no headway, one
    `spans_known_gap`. *Pins:* Method 4, `spans_known_gap`. *Catches:* testing only whether an arrival falls inside the
    window (neither does).
  - the same pair with the first arrival `mansueto_raw` → one `spans_known_gap`, not also `source_change`. *Pins:*
    Method 4, first reason that applies.
  - the same pair as `mansueto` → one headway of 2700 s. *Pins:* Method 4. *Catches:* applying archive windows to other
    sources.
  - `archive` arrivals at 07:00 and 07:15 on 2026-10-29, and in a second call at 07:30 and 07:45, `index=KG`,
    `hold_archive=False` → one headway of 900 s each. *Pins:* Method 4, a window's edge. *Catches:* `<=` for `<`, which
    drops pairs that only touch the window.
  - `mansueto_raw` at 2026-09-27 23:50 then `archive` at 2026-09-28 00:05, `hold_archive=False` → `source_change`. *Pins:*
    Method 4, `source_change`.
  - `mansueto` at 2026-07-27 22:00 then `mansueto_raw` at 2026-08-13 05:00, the handover between the two → `source_change`,
    not `service_break`. *Pins:* Method 4, first reason that applies. *Catches:* checking `MAX_HEADWAY_S` first, which
    moves every stop's pair at the handover into `service_break`.
  - arrivals at 07:00 and 09:00 → one headway of 7200 s; in a second call, arrivals at 07:00 and 09:00:01 → none, one
    `service_break`. *Pins:* `MAX_HEADWAY_S`. *Catches:* `>=` for `>`.
  - two arrivals at 07:00 → one headway of 0 s. *Pins:* Method 4. *Catches:* dropping equal times as duplicates.
  - each case above → `HEADWAY_COLUMNS` with their dtypes, sorted by STOP_KEY, `arrival_time`; per route, the `headways`
    stage's `rows_in` is kept arrivals minus stop keys and its reasons sum to `rows_in − rows_out`.
- [ ] `test_rider_time_pieces` (hand-built; read through `wait_cells`):
  - one headway, 14:45 to 15:45 → hour 14: `rider_s` 900, `mean_wait_s` 3150; hour 15: `rider_s` 2700, `mean_wait_s`
    1350. *Pins:* Method 5. *Catches:* putting the whole headway in the hour it starts or ends in.
  - 23:50 on 2025-12-02 to 00:10 on 2025-12-03, `start=end="2025-12-02"` → one cell, `Tue` hour 23, `rider_s` 600,
    `mean_wait_s` 900. *Pins:* Method 5, the window. *Catches:* clipping at the UTC date, or dropping a headway that crosses
    the window's edge.
  - the same headway with `start="2025-12-02"` and `end=None` → also a `Wed` hour-0 cell, `rider_s` 600, `mean_wait_s` 300.
    *Pins:* Method 5, an open side. *Catches:* closing an open end at `start`.
  - a headway 07:00 to 07:10 on 2025-12-03 with `start=end="2025-12-02"` → no cell; the `wait_cells` QA counts it as
    `no_rider_time`. *Pins:* Method 5, `no_rider_time`. *Catches:* a headway outside the window leaving a zero-width cell.
  - two arrivals at 07:00 (a zero-length headway) → no cell; `no_rider_time`. *Pins:* Method 5, `no_rider_time`. *Catches:* a
    cell with `rider_s` 0 and a NaN mean.
  - a headway 02:00 to 03:00 with `hours=[(6, 20)]` → no cell; `no_rider_time`. *Pins:* Method 5, `hours`. *Catches:* keeping
    the headway in a cell outside `hours`.
  - 2025-11-02 06:30Z to 07:30Z (01:30 CDT to 01:30 CST), `start=end="2025-11-02"` → one hour-1 cell, `rider_s`
    3600, `mean_wait_s` 1800. *Pins:* Method 5, UTC-hour cuts. *Catches:* `Timestamp.floor("h")` on local time (raises), or
    two hour-1 rows.
  - 2026-03-08 07:30Z to 08:30Z (01:30 CST to 03:30 CDT) → hour 1 (`rider_s` 1800, `mean_wait_s` 2700) and hour 3 (1800,
    900), no hour 2. *Pins:* Method 5. *Catches:* cutting at local hours.
  - each case above → Σ `rider_s` over its cells equals the seconds of its headways inside the window and `hours`, and the
    `wait_cells` reasons sum to `rows_in − rows_out`. *Pins:* Method 5. *Catches:* counting a cut twice, or rider time
    before a key's first arrival.
- [ ] `test_wait_cell_stats` (hand-built):
  - arrivals every 600 s from 06:00 to 08:00 → two `Tue` cells, hours 6 and 7, each `rider_s` 3600, `mean_wait_s` 300,
    `even_wait_s` 300, p50 300, p75 450, p90 540, p95 570, both shares 0, `n_headways` 6, `n_days` 1; histogram ten bins,
    `bin_start_s` 0 to 540, 0.1 each. *Pins:* Method 6. *Catches:* quantiles of headways (p50 600) instead of waits.
  - arrivals at 07:00, 07:02, 07:20, 07:22, 07:40, 07:42 and 08:00 → hour 7: `mean_wait_s` 492, `even_wait_s` 300, p50
    480, p75 780, p90 960, p95 1020, `share_over_10_min` 0.4, `share_over_15_min` 0.15; histogram 0.1 in bins 0 and 60,
    0.05 in bins 120 to 1020. *Pins:* Method 6, `WAIT_QUANTILES`, `WAIT_OVER_MINUTES`, `WAIT_BIN_S`. *Catches:* an
    unweighted mean of half-headways (300) for the rider's mean wait.
  - arrivals at 14:00, 14:15, 14:45 and 15:45 → hour 14 holds waits on [0, 900], [0, 1800] and [2700, 3600], none between
    1800 and 2700, so P(wait ≤ 1800) is exactly 0.75: p75 1800. *Pins:* Method 6, the percentile rule. *Catches:*
    interpolating across the flat stretch (2250) or taking its upper end (2700). The tie is exact only if durations are
    summed exactly (integer seconds or nanoseconds; every fraction here is 0.25 or 0.5): a rounding error would move p75
    by 900 s.
  - one headway, 14:45 to 15:45 → hour 14's histogram: 60 rows, `bin_start_s` 0 to 3540, 0 from 0 to 2640 and 1/15 from
    2700 to 3540. *Pins:* Method 6, histogram. *Catches:* dropping leading zero bins.
  - the same headway → hours 14 and 15 each `even_wait_s` 1800. *Pins:* Method 6, `even_wait_s`. *Catches:* dividing by the
    piece's length instead of the headway's (450 and 1350).
  - the same headway with `hours=[(6, 20)]` → one cell, `hour_from` 6, `hour_to` 20, `rider_s` 3600, `mean_wait_s` 1800;
    with `hours=[(14, 15), (15, 16)]` → the two cells of `hours=None`. *Pins:* Method 6, hour ranges. *Catches:* an
    inclusive `hour_to`.
  - that headway with `hours=[(14, 16), (15, 17)]`, `[(20, 6)]`, `[(6, 6)]`, `[(-1, 3)]` and `[(6, 25)]` → `ValueError`.
    *Pins:* Method 6.
  - 2025-11-02 06:30Z to 07:30Z, cut in two pieces of hour 1 → `n_headways` 1. *Pins:* Method 6, `n_headways`. *Catches:*
    counting pieces.
  - arrivals at 07:00, 07:10 and 07:20 on Thursday 2026-07-23 (`mansueto`) and on Thursday 2026-08-13 (`mansueto_raw`) →
    two `Thu` hour-7 cells, one per source, each `rider_s` 1200 and `n_days` 1. *Pins:* Method 6. *Catches:* pooling
    sources.
  - 00:20 to 00:40 on Saturday 2025-12-06, both arrivals with `service_date` 2025-12-05 → a `Sat` hour-0 cell. *Pins:*
    Method 6, `day_type` of the piece's Chicago date (Method 1). *Catches:* taking the day from `service_date` (`Fri`).
  - arrivals at 07:00 and 07:10 on Friday 2025-12-05, Sunday 2025-12-07, Monday 2025-12-08 and Thursday 2025-12-25 → four
    cells, in the order `Mon`, `Fri`, `Sun`, `holiday`. *Pins:* Method 6, sort order. *Catches:* sorting `day_type`
    alphabetically (`Fri`, `Mon`, `Sun`, `holiday`) or by date (`Fri`, `Sun`, `Mon`, `holiday`).
  - each case above that returns cells → `WAIT_CELL_COLUMNS` and `WAIT_HISTOGRAM_COLUMNS` with their dtypes; histogram
    shares sum to 1 per cell. *Pins:* Method 6; Outputs.
- [ ] `test_wait_interval` (hand-built):
  - arrivals every 600 s from 06:00 to 08:00 on one day → both bounds NaN. *Pins:* Method 7. *Catches:* an infinite or
    zero-width interval from one day.
  - arrivals every 600 s from 06:00 to 08:00 on Tuesdays 2025-12-02 and 2025-12-09, and every 1200 s from 06:00 to 08:00 on
    Tuesday 2025-12-16 → hour-7 cell: `n_days` 3, `n_headways` 15, `mean_wait_s` 400, `even_wait_s` 360, `mean_wait_lo_s`
    0 (−30.3 before the floor), `mean_wait_hi_s` 830.3 ± 0.1. *Pins:* Method 7; `WAIT_INTERVAL_LEVEL`. *Catches:* the
    headway as the unit (n = 15), a normal quantile (`mean_wait_hi_s` 596.0), or no floor at 0.
- [ ] `test_waits_fixture_2025_12_02` (`tests/fixtures/mansueto_2025-12-02_routes8_65_66.parquet`,
  `tests/fixtures/getpatterns/`; the QA-table test, spanning Methods 3 to 7). The view is
  `tests/test_views_mansueto.py` `_build("2025-12-02", None)`, the committed stop windows applied as on the reader's rows
  (the helper copied into `tests/test_waits.py`: test modules do not import each other), then
  `cta.views.one_source_per_day`, then `headways` given the pattern table of its pids from `tests/fixtures/getpatterns/`,
  default keywords:
  - → `wait_arrivals`: 57,917 rows in, 47,631 out; route 65's `run_list_incomplete` (9,650) equals its `rows_in`. *Pins:*
    Method 3; `RETIRED_PID_FREE_FROM`.
  - → `last_stop_arrival` per route equals the view rows at their pattern's last rank that did not already leave, counted
    in the test from `pattern_stops`: route 66 399, route 8 237, route 65 0. *Pins:* Method 3, `last_stop_arrival`.
  - → `headways`: `rows_in` 47,273 (47,631 kept arrivals less 358 stop keys), `service_break` 214 (route 8 206, route 66
    8), 47,059 out; no headway is negative or exceeds `MAX_HEADWAY_S`. *Pins:* Method 4.
  - `wait_cells(start=end="2025-12-02")` → 47,059 headways in, 4 out as `no_rider_time` (route 66 2, route 8 2); Σ
    `rider_s` of the cells equals the headways' seconds inside that day. *Pins:* Method 5.
  - `wait_cells(start=end="2025-12-02", hours=[(6, 20)])` → the `Tue` cell at (`66`, `Eastbound`, `525`): `n_days` 1, NaN
    bounds, `n_headways` 139, `mean_wait_s` 295.4 ± 0.5, `even_wait_s` 182.3 ± 0.5. *Pins:* Methods 5 to 7 on real rows.
  - each stage → per route, reasons sum to `rows_in − rows_out`; `cta.qa_baseline.fixture_qa("waits_2025_12_02_routes8_65_66")`
    equals the wait QA tables of the three stages. *Pins:* Outputs, QA baseline case.

## Out of scope

- The script, the real-data report and the Mon to Thu check (`specs/wait-time-real-data.md`).
- Per-pattern or destination-aware waits (pooled per ADR-011; the Next item on direction-only destinations); scheduled
  headways, excess wait, reliability (Phase 3, GTFS); waits for a rider who reads predictions.
- A frequency cut. Waits are reported at every frequency: where buses come less often than every 15 minutes, riders who know
  the timetable do not turn up at random, so the rider's wait overstates theirs, and there is no schedule here to test that
  against (ADR-016); 2 × `even_wait_s`, the observed mean headway, lets a display say so. Transit Almanac's 20-event floor
  and its exclusion of headways over both an hour and 4 × scheduled do not carry over (ADR-018; TODO.md wait-time item).
- A same-vehicle rule, unlike Transit Almanac's. The repeats of one vehicle at a stop that are not midnight duplicates are
  0.08% of daytime headways, two runs of one vehicle id that overlap in time; whether two buses share an id or imputations
  are misassigned is not established, and a rule could drop a real bus as easily as a phantom one
  (`docs/2026-12-05-mansueto-midnight-duplicate-trips.md`).
- Dropping Mansueto's midnight duplicates (the adapter's Later item). Until it lands, Method 4 puts both copies of such a
  trip into one sequence, a phantom bus a few minutes behind a real one between about 22:00 and 01:00 (owner, 2026-12-05;
  same note).
- Marking event days; deciding whether route 65's Mansueto waits can be published (both Later items). Planner metrics
  (excess wait, on-time performance, bunching and gap shares): Transit Almanac's (ADR-016).
- Pooling sources or days of the week; stitching the raw CSVs' midnight split; flagging extrapolated trip ends or
  layover-spanning runs; loop patterns whose last stop is also their first (none on routes 8, 65 and 66; a Phase 2 check).
- Intervals on percentiles or shares; intervals that cover bias (missing runs, pid 29292, the long gaps); any size gate.
- A stored stop-level table (ADR-011 point 4, the Phase 2 serving decision); figures (Phase 2 frontend); rider text
  (ADR-002).
- Any change to `cta.views` or an adapter, or to `cta.calendar` beyond `DAY_TYPES`, `day_type`, `RETIRED_PID_FREE_FROM`
  and the observed dates in `cta_holidays` (ADR-019); writing to `data/` from tests (Rule 4).

## Open questions

None. Answered by the owner on 2026-11-30: ship without the event-day item, holding archive days back (Method 3); holidays
are their own day type and no days are pooled (ADR-017); gaps over `MAX_HEADWAY_S` are dropped and counted; the 0.5% rule
behind `RETIRED_PID_FREE_FROM` stands, recorded here, not as an ADR. On 2026-12-01: the day-type and run-list facts live in
`cta/calendar.py`; the run-list constant is named for what it measures; rider time is cut at UTC hours; the count gate gives
way to `n_days` and an interval (ADR-018, amending ADR-017 point 5); the script and real-data report are their own spec. On
2026-12-05, after main's PR #39: arrivals at a pattern's last stop leave; Mansueto's midnight duplicates are removed in the
adapter, not here. On 2026-12-06: the additions to `cta/calendar.py` and `cta/qa_baseline.py` stay in this spec, not in a spec
of their own. On 2026-12-07: dates of observance are `holiday` and a weekend holiday's own date keeps its weekday (ADR-019,
amending ADR-017 point 2), and `cta_holidays` changes in this spec.

## Implementation notes (2026-12-07)

- Every count and the `525` cell of `test_waits_fixture_2025_12_02` were met as written; no number was corrected and no test
  is xfail. The two `tests/test_calendar.py` assertions changed exactly as "Changed assertions" states.
- QA rows: each function reports each of its stages for every route in its input, so a route whose arrivals all leave
  (route 65 on the fixture) has a `headways` row with 0 in, 0 out; `wait_cells` reports only the routes of its input. Rows
  are ordered by stage, then route.
- `day_type` raises `ValueError` on a null date (unspecified; `wait_cells` never passes one).
- Percentiles sweep each cell's piecewise-linear CDF in float seconds; a cumulative mass within 1e-9 of rider time of the
  target counts as reaching it (`_CDF_TOLERANCE`), so a float rounding error cannot move a quantile across a flat stretch.
- `headways` ignores columns beyond `WAIT_INPUT_COLUMNS`, so a whole run-level frame can be passed.
- The 4 `no_rider_time` headways on the fixture are 0 s headways (two buses logged at the same second), not headways
  outside the day.
