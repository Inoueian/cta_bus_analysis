# Wait-time QA on the routes 8, 65, 66 fixture day: 57,917 arrivals → 47,059 headways → 47,055 with rider time (measured 2026-12-07)

Tags: `kind:qa source:mansueto stage:view topic:qa-table topic:metrics`

The QA record of `specs/wait-time-distribution.md`, implemented in `cta/waits.py` (`headways`, `wait_cells`) with the day
types and observed holiday dates in `cta/calendar.py` (ADR-017, ADR-018, ADR-019). It records the new `/qa` case
`waits_2025_12_02_routes8_65_66` (a new case, so no existing row moved), the fixture cell the spec pins, and a check of the
vectorised statistics against a brute-force reference. Every count the spec's fixture test requires was met as written;
none was an estimate, and none was changed.

## Measurement

`tests/fixtures/mansueto_2025-12-02_routes8_65_66.parquet` with `tests/fixtures/getpatterns/` (24 `getpatterns_ok` pids of
`notebooks/routes_8_65_66_pids.json`): the Mansueto view of Chicago day 2025-12-02 with the committed stop windows, through
`cta.views.one_source_per_day`, `cta.waits.headways` with default keywords (`hold_archive=True`, no index) and
`cta.waits.wait_cells(start=end="2025-12-02", hours=None)`. `python scripts/qa.py waits_2025_12_02_routes8_65_66` prints it.

| route | stage | rows in | rows out | reason | count |
|---|---|---:|---:|---|---:|
| 65 | `wait_arrivals` | 9,650 | 0 | `run_list_incomplete` | 9,650 |
| 66 | `wait_arrivals` | 25,336 | 24,937 | `last_stop_arrival` | 399 |
| 8 | `wait_arrivals` | 22,931 | 22,694 | `last_stop_arrival` | 237 |
| 65 | `headways` | 0 | 0 | — | 0 |
| 66 | `headways` | 24,785 | 24,777 | `service_break` | 8 |
| 8 | `headways` | 22,488 | 22,282 | `service_break` | 206 |
| 66 | `wait_cells` | 24,777 | 24,775 | `no_rider_time` | 2 |
| 8 | `wait_cells` | 22,282 | 22,280 | `no_rider_time` | 2 |

Totals: 57,917 arrivals in, 47,631 kept; 47,273 headway candidates (47,631 less 358 stop keys), 47,059 headways; 4 headways
with no rider time, all four 0 s headways, two buses at one stop at the same second (route 66 east at `544` 07:24 and `580`
16:09, route 8 north at `5969` 18:34 and south at `14818` 21:09); the view is cut to Chicago day 2025-12-02, so no headway
lies outside the window. Route
65 leaves whole because every row predates `RETIRED_PID_FREE_FROM["65"]` (2026-07-01). No `archive_held_back`,
`spans_known_gap` or `source_change` on a Mansueto-only day. The fixture still holds Mansueto's midnight duplicates (23
trips), so these counts move when the adapter item on them lands.

The daytime cell the spec pins, `wait_cells(start=end="2025-12-02", hours=[(6, 20)])`, route 66 Eastbound at Chicago &
Kilbourn (`525`), `Tue`: 1 day, 139 headways, 50,400 rider seconds, mean wait 295.4 s against 182.3 s even-spacing (62%
more from bunching), p50 234 s, p75 417 s, p90 638 s, p95 805 s, 11.8% of riders waiting over 10 minutes and 3.1% over 15;
no interval (one day).

## Facts confirmed

- The day's 7,725 one-hour cells (`hours=None`, no window) match a per-headway Python loop over the notebook method
  (`notebooks/route_65_wait_uncertainty.ipynb` section 2, `pieces`): same cells, rider time and mean wait within 1e-6 s,
  even-spacing wait within 2e-5 s.
- On 300 random cells, the four percentiles match a 0.1 s grid evaluation of P(wait ≤ w) to within the grid step, the two
  shares exactly, and the histogram shares to 3e-9; every cell's last histogram bin has a positive share.
- Scale: 2.9M arrivals (the fixture's routes 8 and 66 repeated over 60 weeks) run in about 10 s through `headways` and 8 s
  through `wait_cells` on the cloud container, so a route-quarter (route 65, 840,744 arrivals) needs no DuckDB.

## How to re-check

`python scripts/qa.py waits_2025_12_02_routes8_65_66` (no difference expected) and
`python -m pytest -q tests/test_waits.py -k fixture`. A diff is a behaviour change: a threshold or exclusion of the spec
moved, or the Mansueto adapter changed its rows (Rule 2).
