# Decisions

Architecture Decision Records (ADRs) for this project. **Newest at the top.** Past entries are historical record — never edit them. To reverse a decision, add a new ADR and mark the older one `Superseded by ADR-NNN`.

Statuses:
- **Proposed** — under discussion, not yet in effect
- **Accepted** — in effect
- **Superseded by ADR-NNN** — replaced by a later decision
- **Deprecated** — no longer in effect, not replaced

---
## ADR-026: Raw-ping waits are judged against 30-second pings, not the parquets, and stops resting on extrapolation are published with a flag
Date: 2026-12-28
Status: Accepted (amends ADR-023 points 3 and 6; does not supersede it)

### Context

ADR-023 point 6 aims for a median gap of 0.1 min between our stop waits and the parquets' (check 6) once trip ends are filled, and asks that a larger residual be
traced before route waits are published. The prototype fills the ends and reads 0.17 to 0.34 min (`docs/2026-12-27-raw-ping-view-prototype.md`). The residual is traced:
for 3.24% of the parquets' daytime arrivals we have none, two thirds of them before a trip's first ping or after its last, typically 15 to 20 min from it, and most of the
rest inside gaps over 660 s, which ADR-025 leaves empty. They are Mansueto's extrapolations, so they cannot show which waits are right. Archive days thinned from one ping per
30 s to one per 5 minutes can: there the median error is within 0.1 min in each of the five groups of stops, 0.02 mid-route. ADR-025 left the choice open. The
owner made both choices below on 2026-12-28.

### Decision

1. **The bar for publishing route waits is the thinned-archive check**: the median error against 30 s pings is within 0.1 min for each of the five groups of stops of the main
   patterns, run on the shipped functions. Check 6 is still computed and reported, with the split of the arrivals we lack, and blocks nothing. Checks 1 to 5 stay as they are.
2. **Waits at extrapolation-dependent stops** (over 5% of arrivals extrapolated, ADR-025 point 3) **are published with a flag**, not left out: any table or figure that shows one says so.

### Consequences

Route waits can be published once the rebuild passes checks 1 to 5 and the thinned-archive check. Neither check can say whether a bus served a stretch where it sent no
ping: if it did, our waits there are too long; if not, the parquets' are too short. The reported gap keeps that visible. The first stop of a line has no 30 s truth either.
Readers get numbers at the ends of the lines (70 of 498 stops flagged in the prototype) and must be shown the flag. Fallback: if evidence on the silent stretches appears
(for example an operator's record of trips run), the bar is reopened in a new ADR.

---

## ADR-025: The raw-ping view keeps trips whole by service day, extrapolates trip ends for up to 300 s, and drops unreported sections
Date: 2026-12-28
Status: Accepted (amends ADR-009 point 2, ADR-015 point 1 and ADR-023 points 3 and 4; does not supersede any)

### Context

ADR-023 made the raw pings Phase 1's history source and left three rules to the rebuild: arrivals outside a trip's pings, trips cut at midnight, and stops the
pings skipped. A prototype measured them on 821 raw days and on eight archive days thinned from one ping per 30 s to one per 5 minutes
(`docs/2026-12-27-raw-ping-view-prototype.md`, `notebooks/raw_ping_view_prototype.ipynb`). Pings alone leave the median wait 4.6 min too long at the first three
stops and 2.9 at the last three; extrapolating brings both within 0.1. Of arrivals extrapolated by 240 to 300 s about half exist in the 30 s data, past that a third or
fewer. 13,762 of 624,450 trips cross midnight and 3,294 cross 04:00. The owner accepted the rules on 2026-12-28.

### Decision

For the view of routes 8, 65 and 66 built from the Mansueto raw day CSVs (`specs/raw-ping-view.md`):

1. **A run belongs to the service day of its first ping, 04:00 to 04:00 Chicago time, and is kept whole.** Its key is vehicle, pid, trip and service day, not `data_date`.
   Pings of one trip id more than `MAX_RAW_BRACKET_GAP_S` (660 s) apart are given their service day separately. `data_date` drops nothing: the rows a file holds from the evening before are that evening's 23:59 poll,
   kept nowhere else (9,941 rows, 4 of them repeated), so they are kept. The Michigan adapter still drops them (`other_data_date`).
2. **Trip ends are extrapolated at the run's own pace over its nearest mile, for up to 300 s** past its first or last ping. Stops farther away get no arrival.
3. **An extrapolated arrival has `bracket_gap_s` NaN**, and in this source nothing else does. The run-level view gains no column. A stop with over 5% of its
   arrivals extrapolated is extrapolation-dependent (ADR-023 point 3).
4. **An unreported section is a stretch of a pattern of 1,500 ft or more with no ping in a day although at least 40 pairs of consecutive pings of one run span it.** That day's arrivals at stops
   more than 328 ft inside it are dropped for the direction, on every pattern. On raw data this replaces ADR-015's test of each stop alone.
5. **Gaps over 660 s inside a trip stay empty.** Filling them put the worst tenth of arrivals 5 to 18 min off or more and moved mid-route waits away from the 30 s ones.

### Consequences

The ends of the lines can be read, with a flag, and late-evening trips are whole; each service day needs two day files, so five days before a missing file end at midnight.
Point 4 drops 21,467 of 42.8 million arrivals, on dates ADR-015 does not list too (route 66 west from 2025-01-17 to 01-28, summer weekends), which look like closures and are not
checked against notices. Its length limit is the sensitive one: 1,350 ft gives 83 pattern-days outside the known periods, 1,500 ft 55, 2,000 ft 30; 30 or 50 runs instead of 40 changes little. A closure on
a pattern with fewer than 40 trips a day is missed. Real arrivals inside long gaps are missing (0.7% of the parquets' daytime arrivals). The older
`run_level_from_mansueto_raw` (Michigan) keeps ADR-009's key. Whether ADR-023's check 6 stays a bar is not decided here. Fallback: if a check on the shipped view
contradicts a limit, it changes through the spec, the QA table and a new ADR.

---

## ADR-024: Past stop lists follow the schedule's pattern dates; driving decides only which arrivals count
Date: 2026-12-27
Status: Accepted (amends ADR-008, ADR-009 point 6 and ADR-011 point 3; does not supersede any)

### Context

ADR-023 point 2 takes stop lists from archived GTFS. Three rules were open (`specs/pattern-stop-tables.md`, measured in
`docs/2026-12-26-gtfs-pattern-stop-tables.md`). ADR-008 numbers stops by today's `getpatterns`, and a pattern's stops change under one pid: `18871`
on 9368 is index 81 on 2026-12-19 and 78 on 2026-12-20. ADR-009 point 6 does not say what happens when two feed versions start on the same day (three
pairs since July 2024), and the 22 versions first read miss a stop change in July 2024. ADR-014 dates service by driving, but from 2026-12-20 to
12-22 route 8's buses drove the detour while Bus Tracker held the restored pattern. There `pdist` read 28,121 ft at Halsted & Harrison, the restored
pattern's distance (28,068), not the detour's (32,154): it is a position on the pattern in force, not an odometer.

### Decision

1. For a past date, stops, their distances and `stop_sequence_index` come from the pattern in force on the run's service day. The index is comparable
   only within one period of unchanged stops and distances; `stop_id` addresses a stop across time.
2. Every published version of the feed is read. Each applies from its first calendar day to the day before the next one's; of two that start on the same
   day, the one fetched later applies.
3. A period starts on the schedule's date, because `pdist` is measured along that pattern. Each geometry change also records when the buses moved, read
   from ping positions (ADR-014 point 1). That decides whether arrivals in the changed section count, not which stop list applies: arrivals the pings did
   not observe there are dropped (ADR-015). A stop table with a geometry change that has no recorded check is not published.
4. Stops the schedule lacks but Bus Tracker serves are left out, so the table has one source (on routes 8, 65 and 66: route 8 near Halsted & 56th and 57th
   from 2026-09-20 to 2026-12-10, and the first stop of 4355). They are counted against `getpatterns` before a route is added.

### Consequences

One table answers which stop a distance is, for any date and retired pattern, and the raw-ping rebuild can use it unchanged. Code that assumes one stop
order or one last stop per pid (`cta.waits._last_ranks`) must take the date. Someone has to check driving at each new geometry change, which blocks a
rebuild of the table until done. Waits at the stops of point 4 are missing for those dates. The parquet adapter keeps its stop windows (ADR-023 point 4).
Fallback: if a change is found where Bus Tracker's pattern switched on another day than the schedule, the period takes the day `pdist` switched, in a
new ADR.

---

## ADR-023: Phase 1 reads Mansueto's history from the raw pings through our imputation; the parquets become a cross-check
Date: 2026-12-26
Status: Accepted (amends ADR-009 and ADR-011; does not supersede either)

### Context

ADR-009 made the Mansueto raw day CSVs a bounded third source (declared from 2026-08-13) and kept the parquets as the history
source. Two faults in the parquets were then found by accident: route 8 Saturdays from 2025-12-27 and route 65 weekdays from
2026-06-08 (`docs/2026-12-09-mansueto-route-8-saturday-trips.md`, `docs/2026-12-25-route-65-missing-trips-and-before-during.md`).
The comparison of the two (`docs/2026-12-25-mansueto-raw-vs-parquet.md`, `notebooks/mansueto_raw_vs_parquet.ipynb`) found that the
parquets hold no trip the raw pings lack (0 of 13,691 runs on 20 days of 2026; main-pattern day counts within 0.99 to 1.03 over
750 days outside the faults). The faults are trips dropped and trips merged under one run id, and route 65's also covers Sundays
from 2026-06-07. Inside each trip's pings our imputation has 98.7% to 100.6% of Mansueto's arrivals, within a median 5 s. It has
none before a trip's first ping or after its last, where Mansueto extrapolates (9% to 11% of its arrivals), so raw waits read long
at the ends of a pattern and 0.21 to 0.46 min long at the other stops. A raw file exists for every day from 2024-07-08 to
2026-07-27, and every hole in the raw files is a hole in the parquets too. The owner read the ends on 2026-12-26: Mansueto's
extrapolation is unverified, not unwarranted, so results resting on it are flagged rather than taken at face value from either
source. The owner chose the raw pings as the default on 2026-12-26.

### Decision

1. **Phase 1 reads the Mansueto history from the raw pings** (`source='mansueto_raw'`, `cta.views.run_level_from_mansueto_raw`),
   not the parquets, on every date the raw files cover from 2024-07-08, the first day of the dated pattern stop tables. The
   raw source's declared coverage in `cta/calendar.py` grows from 2026-08-13 to 2024-07-08 through 2026-10-27, with its
   missing days declared. `SOURCE_PRIORITY` is unchanged (archive, raw CSVs, parquet), so on these dates the reader
   (ADR-011 point 2) picks the raw pings. ADR-009 point 3 holds: the raw files are history, never freshness.
2. **Stops come from the dated pattern stop tables** (archived GTFS, ADR-013, ADR-014), not from live `getpatterns`, which no
   longer fits the history: on 2026-12-25 it serves route 8 back on Halsted (the viaduct has reopened, owner 2026-12-26) and new
   route 66 westbound stops. Every pid in the raw pings of the Phase 1 windows gets a stop list, route 65's retired patterns
   included.
3. **Arrivals outside a trip's ping span** are added by a stated rule (bracketed by the vehicle's adjacent trips, or extrapolated
   at the trip's speed with a cap) and labelled as extrapolated. A stop where most arrivals rest on that rule (under 95% of runs
   observed between pings; 15 to 25 stops per direction at the ends of routes 8, 65 and 66) is extrapolation-dependent: any
   result there, from either source, says so and is not read as a measurement.
4. **ADR-015 applies to the raw view**: arrivals at stops the pings skipped on a day are dropped. The reviewed stop windows
   (ADR-014, `notebooks/routes_8_65_66_stop_validity.json`) stay with the parquet adapter; on the raw view the dated tables
   carry the same dates (schedule, checked against driving).
5. **The parquets stay, as Mansueto's imputation**: a cross-check, the history before 2024-07-08, and the side quests. Their two
   faults are declared in `cta/calendar.py` for whatever still reads them (TODO.md Later, "Block route 65's faulty Mansueto
   dates", extended to route 8 Saturdays and route 65 Sundays).
6. **Acceptance**: the rebuild spec reruns the comparison notebook. Checks 1 to 5 of its section 4 stay true (completeness,
   arrivals inside the ping span, arrival times). Check 6, the median raw-minus-parquet stop wait at stops that are not
   extrapolation-dependent, aims at 0.1 min once the raw view has its end arrivals; a residual over that is traced (the
   `MAX_RAW_BRACKET_GAP_S` drops are the candidate) before route waits are published, and does not by itself reverse this ADR.

### Consequences

Phase 1 stops depending on a pipeline whose faults can only be found by comparison, and route 65 regains every date after
2026-06-07 and its retired patterns. The Later items about the parquets' late-evening run ids and midnight duplicates matter only
to what still reads them. In exchange we own the imputation: trip ends need a rule and a label, runs cut at local midnight (each
file is a calendar day) need a decision in the rebuild spec, minute-truncated timestamps stay (playbook), and about 28.6 GB of
raw files must be read once, keeping only the three routes' rows (about 110 MB). Pinned waits read from the parquets
(`docs/2026-12-08-routes-8-65-66-waits.md`, ADR-018, ADR-021, ADR-022) are redone on the raw view by that spec. Fallback: if the
rebuild cannot meet checks 1 to 5, Phase 1 returns to the parquets with route 65's retired patterns added from the dated tables
to 2026-06-07, route 8 Saturdays from 2025-12-27 left out, and the end stops flagged the same way.

---

## ADR-022: The wait interval's measured coverage on routes 8 and 66 holds the interval as it is
Date: 2026-12-12, figures revised 2026-12-29 (owner) on the raw-ping view
Status: Proposed (amends ADR-018 point 4; does not supersede it)

### Context

ADR-018 point 4 has notes and displays state the interval's measured coverage at few days, and quotes route 65's (about 90% at
3 or 4 days over 06:00 to 19:59, 84% at the service edges, `docs/2026-12-05-route-65-interval-edge-hours.md`). Its
Consequences left a check to `specs/wait-time-real-data.md`: repeat the coverage measurement on routes 8 and 66, where days
are plenty, and change the interval if coverage is well below the level at the day counts the app will show. That check ran on
2026-12-08 (Method 6 (f), `docs/2026-12-08-routes-8-65-66-waits.md`; Mon to Fri pooled, 150 draws of k days per cell, seed 1,
against cells with rider time on all 17 or 18 of the weekday's dates in 2026-03-23 to 2026-07-27): over 06:00 to 19:59,
92.5% to 93.7% at 3 or 4 days and 95.1% to 96.0% at 8; at the service edges, 86.7% to 89.7% at 3 or 4 days and 90.9% to
92.2% at 8. A 4-day subset holds 22.5% of its reference days against route 65's 27%, so overlap flatters these figures less.
The weakest weekday is Thursday at the edges, 81.6% to 88.8%.

### Decision

1. Notes and displays that state the interval's coverage (ADR-018 point 4) quote the raw-ping view's measurement
   (`docs/2026-12-29-routes-8-65-66-waits-raw-view.md` (f), the same method on 2026-03-23 to 07-27): routes 8 and 66 about 92%
   over 06:00 to 19:59 and 85% to 89% at the service edges at 3 or 4 days, 95% to 96% and 91% to 92% at 8; route 65 about 90%
   and 87% at 3 or 4 days, 94% and 92% at 8. (Revised 2026-12-29 by the owner. The figures first quoted here were on Mansueto's
   parquets: routes 8 and 66 about 93% and 87% to 90% at 3 or 4 days, `docs/2026-12-08-routes-8-65-66-waits.md`; route 65 about
   90% and 84%, `docs/2026-12-05-route-65-interval-edge-hours.md`.)
2. ADR-018's fallback is not triggered: coverage at 3 or 4 days is a few points under the 95% level in daytime and about
   6 to 10 points under at the edges, not "well below" (raw-ping view; 5 to 8 points on the parquets). The interval stays the t-interval of `specs/wait-time-distribution.md`
   Method 7; no variance borrowed across cells and no bootstrap.

### Consequences

The check ADR-018 left open is closed, and a display has two measured routes to cite instead of one. The edge-hour shortfall
is accepted, and it carries Mansueto's midnight duplicates (TODO.md Later) and is weakest on Thursdays; a display that shows
few-day edge cells says the interval there covers less than its level. Fallback: if the archive or a Phase 2 route measures
coverage well below these at the day counts the app shows, a new ADR changes the interval as ADR-018 describes.

---

## ADR-021: Rider waits pool Tuesday, Wednesday and Thursday from stored day cells; Monday and Friday stay their own
Date: 2026-12-09, revised 2026-12-11
Status: Accepted (amends ADR-017 point 4; does not supersede it)

### Context

ADR-017 point 4 keeps every day type unpooled until a measurement shows the pooled days alike, and names
`specs/wait-time-real-data.md` Method 6 (e) as the first. It ran on 2026-12-08 (`docs/2026-12-08-routes-8-65-66-waits.md`).
On routes 8 and 66, 2026-03-23 to 2026-07-27, 06:00 to 19:59: Tue–Wed flags as often as the odd-against-even-week floor
(3.5% to 6.9% of stop-hour cells against 3.0% to 7.1%), Tue–Thu and Wed–Thu 1.3 to 3.8 times it on route 8, and
the Monday pairs with Wed and Thu (10.1% to 21.2%) and the Friday pairs (7.2% to 21.2%) more. The note adds two readings
of the same runs. First, Monday differs by a shift: pooled over stops its mean wait is 2% to 12% below Tue and Wed in
both windows measured (2026-03-23 to 07-27 Mansueto, 2026-08-13 to 09-27 raw CSVs), lower at 91% to 100% of stops,
while the even-spacing wait barely moves; Friday differs by route and season (about equal to Tue to Thu on route 65,
+11% to +16% per cell on route 8 in late summer). Second, the true spread among the days of a pool, estimated per cell as
var(R_d) − mean(se_d²), against one weekday's noise: for Tue to Thu it is 0% on route 66 and 3.6% to 3.9% on route 8
against noise of 4.9% to 6.2% (daytime stop-hours, 17 or 18 days a weekday), so a pooled value estimates a weekday's
mean better than the weekday's own cell in 9 of 10 direction-windows (error 3.2% to 4.3% against 4.9% to 6.2% in the
Mansueto window), and at the service edges too (5.8% to 10.3% against 7.8% to 12.0%). Adding Monday raises route 66's
spread to 5.6% to 7.5%; adding Friday raises routes 8 and 66's to 3.5% to 7.9%. The exception is route 8 southbound in
the raw-CSV window, where Tuesday sits below Wednesday and Thursday (6.97 min against 7.55 and 7.64, 6 Tuesdays) and the
pool is worse than the day. A pool's bias is outside its interval, which covers the sampling of days only (ADR-018
point 4), so a day that differs by a shift is not pooled even where the arithmetic is close. Pooling stored day cells
gives a pool's mean, even-spacing wait and histogram shares exactly (ADR-017 consequences); with three centered sums per
cell over its dates it gives the ADR-018 interval exactly too, and quantiles from the pooled 60 s histogram land within
6.24 s in daytime (`docs/2026-12-11-pooled-wait-cells.md`: 8,006 Tue to Thu cells of routes 8 and 66, pooled from
stored cells against computed from headway pieces, within 2e-12 s). Other pools wait on the same arithmetic: the wait
and travel-time profile items (TODO.md) keep a weekday pool to their reports until ADR-017 point 4 is settled, and the
Phase 2 view compares day types with any pool adopted.

### Decision

1. For rider waits, `Tue-Thu` is a pool of the stored `Tue`, `Wed` and `Thu` cells, not a day type: a date keeps its
   one `cta.calendar.day_type` (ADR-017 points 1 and 2), no headway piece enters two cells, and
   `cta.waits.wait_cells` keeps computing the eight day types. Each wait cell also stores three sums over its dates d,
   with x_d the date's rider time, M_d its rider-time-weighted wait and R the cell's `mean_wait_s`:
   Σ(M_d − R·x_d)², Σx_d² and Σx_d·(M_d − R·x_d). One pooling function in `cta.waits` builds a pool's cells from
   stored cells: `n_days`, `n_headways` and rider time summed; mean, even-spacing wait and shares weighted by rider
   time; the ADR-018 interval from the sums; quantiles and histogram from the members' histograms summed in rider time.
   It pools only cells with the same stop key, source and hour range over disjoint dates and refuses any other: across
   stops or hours the sums miss same-date cross-products, and such a pool needs per-date rows. The pool's day list
   lives in `cta/calendar.py` beside `DAY_TYPES`, never inline.
2. The app shows waits by `Mon`, `Tue-Thu`, `Fri`, `Sat`, `Sun` and `holiday`, at every hour. The `Tue`, `Wed` and `Thu`
   cells stay stored, as the data the pool is built from, for QA and re-tests, and are not shown. Whether pool cells are
   stored beside them or built when served is the Phase 2 serving item's choice; the numbers are the same.
3. Monday and Friday are pooled with nothing, each other included. One rule holds for every route; no route gets its own
   pool (route 65's Friday, alike in one window, is not acted on).
4. Scope: rider waits only. Travel times keep ADR-017 point 4 until the travel-time method item (TODO.md, its question 7)
   measures them with Method 6 (e) and the spread measurement of `docs/2026-12-08-routes-8-65-66-waits.md`, Monday and
   Tue to Thu tested apart, since the waits result splits there. How travel-time cells pool is that item's question 2:
   the sums here serve the ratio mean of a wait, not a median. The DLSD and Michigan Ave slices stay as ADR-017 leaves
   them.
5. Re-test on the archive: once the archive half of the run-level view holds at least 8 dates in each ISO-week parity half
   of every weekday (`MIN_DAYS_FOR_COMPARISON`): 16 weeks plus those that Thanksgiving, Christmas and New Year's Day take
   from Thursdays and Fridays, so late January 2027 at the earliest from 2026-09-28, gaps aside), rerun Method 6 (e) and the
   note's spread table on archive arrivals for routes 8, 65 and 66, daytime and edges, and record them with `/finding`.
   Route 8 southbound's Tuesday is the case to watch, and route 65's Thursday (added 2026-12-29, owner): on the raw-ping view,
   2026-03-23 to 06-06, its Thursdays ran about 7 fewer daytime trips than Tuesday and Wednesday (141 against 147 and 148) with
   more bunching (51% against 40%), so Tue to Thu's spread there is 5.7% and 7.7% in daytime and 10.6% to 12.3% at the edges;
   from the 2026-06-07 schedule change to 07-27, and in 2026-08-13 to 09-27, its weekdays are alike
   (`docs/2026-12-29-routes-8-65-66-waits-raw-view.md`). The pool is kept meanwhile; one rule holds for every route.

### Consequences

A `Tue-Thu` cell holds three times a weekday's days. Route 65, which has 3 or 4 days a weekday from 2026-07-01
(`RETIRED_PID_FREE_FROM`), gets 9 to 12, past the 6 and 8 days at which its interval covered 93% and 96%
(`docs/2026-12-01-route-65-wait-uncertainty.md`) instead of 90% at 3 or 4; on routes 8 and 66 the typical error of a
Tue-to-Thu value falls by 0.7 to 2.6 points in a three-month window. Monday's shorter waits and Friday's longer ones on
routes 8 and 66 show instead of being averaged in. The risk accepted is a true spread of up to about 4% in daytime
(route 8) and 9% at the edges, folded into one value that its interval does not cover; displays say the cell pools three
weekdays. Route 8 southbound's late-summer Tuesday, where the pool did worse than the day, is accepted pending the
re-test. The evidence is two routes tested formally and one described, March to September 2026, on imputed arrivals
(Mansueto's, and ours from 300 s positions), with event days unflagged and Mansueto's midnight duplicates in the edge
hours. Building the pool from stored cells costs three float columns per wait cell and one pooling step, and gives the
numbers a pool computed from headway pieces gives, so the error and coverage figures above stand; the exception is a
pool's quantiles, read from the pooled 60 s histogram, within one bin of the whole pool's (6.24 s in daytime). The same
function serves the weekday pool the wait-profile item keeps to its report and the Phase 2 comparison view, for any
union of day types or of windows over disjoint dates; it gives no interval to a mean over stops or hours. To maintain: a
spec for the three columns and the pooling function, whose acceptance test is the note's comparison;
`specs/wait-time-distribution.md`'s cell schema; `cta.waits`, `cta.calendar` and their tests and `/qa` case (cells in,
pool cells out, pool cells missing a member day type: 169 of 8,006 in the note's window, all 01:00 to 04:59); the Phase 2
serving item counts six shown day types for waits, from eight computed and one pool. Fallback: if the re-test shows a
pooled weekday apart from the others beyond its noise, a new ADR narrows the pool to the days that are not, or returns
waits to day cells; either is an edit of the pool's day list in `cta/calendar.py`, with no recompute, interval included.

---

## ADR-020: pandas 3 only, pinned by major version
Date: 2026-12-07
Status: Accepted

### Context

`requirements.txt` and `pyproject.toml` asked for `pandas>=2.2`, so every fresh container and the CI job (`pip install -r
requirements.txt`, Python 3.12) installs pandas 3 (3.0.5 since 2026-11-21), and no environment runs the suite under pandas 2.
The code already depends on pandas 3 behaviour: string columns infer the `str` dtype and store `None` as NaN, so
`cta.calendar`, `cta.stop_validity` and `specs/run-level-reader.md` build object columns on purpose, and `cta.archive`
handles datetime units that are not always ns. The playbook gotcha "pandas 3 turns None into NaN in a string column" left
pinning undecided. Without a pin, `/spec` had to define `str` in an Outputs schema as whatever `Series.astype(str)` gives under
the installed pandas (`object` under 2, `StringDtype` under 3), and a test comparing against `pd.StringDtype()` fails under 3
(that is `string`, missing as `pd.NA`). The owner proposed pinning in the review of PR #42.

### Decision

Require pandas 3: `pandas>=3.0,<4` in `requirements.txt` and in `pyproject.toml` `dependencies`, a major-version range as
`duckdb>=2.0,<3` already is. `str` in a spec's Outputs schema means pandas 3's `str` dtype, what `Series.astype(str)` gives: a
`StringDtype` that stores missing values as NaN, not `pd.StringDtype()`. Tests compare a string column's dtype with `"str"`. A
column that must hold `None` is `object`, built explicitly.

### Consequences

Specs, skills and tests describe one dtype behaviour, not two. Bug-fix releases within 3.x still arrive; a 3.x release that
moves a number shows in `/qa` against the committed baseline. A local environment on pandas 2 must upgrade
(`pip install -r requirements.txt`); pandas 3 needs Python 3.11 or later, which `pyproject.toml` already requires. Moving to
pandas 4 is a new ADR, with the suite and `/qa` run under it first. Fallback if a 3.x release breaks the suite: cap the range
below that release until the code is fixed, and say so in the playbook gotcha.

---

## ADR-019: A holiday is the date CTA runs the holiday schedule, so a weekend holiday counts on its observed weekday
Date: 2026-12-07
Status: Accepted (amends ADR-017; does not supersede it)

### Context

ADR-017 point 2 made `holiday` the dates `cta.calendar.cta_holidays` returns, each holiday's own date, and kept the observed
weekday of a weekend holiday as its weekday (2026-07-03 as `Fri`). The playbook gotcha "Holidays and archive outages are flags,
not drops" left open whether CTA runs its Sunday schedule on that weekday. CTA's schedules page says Sunday schedules apply on
the six holidays "(and/or on their dates of observance)", and its release of 2026-07-02 planned a "Sunday/Holiday schedule" on
Friday 7/3 and "regularly scheduled service on Sat. 7/4 and Sun. 7/5". Measured on Mansueto rows per day
(`docs/2026-12-07-cta-holiday-observance.md`): 2026-07-03 ran at Sunday level on routes 8, 65 and 66, and 2026-07-04 at
Saturday level; the Mondays after the Sunday holidays 2022-12-25 and 2023-01-01 ran Sunday-level mornings on routes 8 and 65.
ADR-017 separates holidays from weekdays because CTA runs a Sunday schedule on them, so by its own premise 2026-07-03 is a
holiday and 2026-07-04 a Saturday. The owner decided on 2026-12-07 that dates of observance count as `holiday`.

### Decision

1. `holiday` is a date on which CTA runs one of the six holidays' Sunday schedule: the holiday's own date when it falls Monday
   to Friday, the Friday before when it falls on a Saturday, the Monday after when it falls on a Sunday. This replaces
   ADR-017 point 2's second sentence; its first stands (`holiday` takes precedence over the weekday).
2. A weekend holiday's own date keeps its weekday: a Saturday holiday is `Sat` (one measured case, Independence Day 2026), a
   Sunday holiday `Sun`.
3. `cta.calendar.cta_holidays(year)` returns these dates, the ones falling in `year`, so `cta_holidays(2027)` holds
   2027-12-31, the observed date of New Year's Day 2028. A moved date is named for its holiday with " (observed)"
   ("Independence Day (observed)"). `calendar_flag` and `day_type` both read it, and the list stays in `cta/calendar.py`
   only. It lands with `specs/wait-time-distribution.md` Method 1 (Rule 2), which states the test assertions that change.

### Consequences

The Mansueto history keeps 25 holiday service dates: 2022-12-26, 2023-01-02 and 2026-07-03 replace 2022-12-25, 2023-01-01 and
2026-07-04. Anything that filters on `calendar_flag`, the day slices included, picks up the observed dates when the change
lands; until then the flag marks the weekend date. `docs/2026-12-01-route-65-wait-uncertainty.md`'s `Fri`, `Sat` and
`holiday` rows each hold one day the new rule moves; they are not recomputed. The Saturday rule rests on one holiday: CTA's
"and/or" leaves room for a Saturday Christmas or New Year's Day to run Sunday service on both days. The next cases are
2027-12-24 and 25 and 2027-12-31 and 2028-01-01, on the archive; a run count per service date in the run-level view checks
them. Fallback: if both days ran Sunday service, a new ADR flags both for that holiday, and `cta_holidays` and its tests
follow.

---

## ADR-018: A distribution cell carries its day count and an interval, not a size gate
Date: 2026-12-01
Status: Accepted (amends ADR-017; does not supersede it)

### Context

ADR-017 point 5 kept the wait spec's per-cell gate (`MIN_HEADWAYS_PER_CELL`, 30 headways) as a flag. With cells by day of the
week, and route 65 starting at 2026-07-01 (`RETIRED_PID_FREE_FROM`), a route 65 cell from the Mansueto history holds 3 or 4
service days, and almost none reaches 30 headways. The owner asked to quantify the uncertainty instead of hiding it. The
measurement (`docs/2026-12-01-route-65-wait-uncertainty.md`, `notebooks/route_65_wait_uncertainty.ipynb`) found three
things. First, the service day is the unit: one day's headways share its
traffic and bunching, so a count of headways overstates what a cell knows. Second, a t-interval on the cell's mean, built
from the spread of its per-day values, contains the value from 15 days in 90% of draws at 3 or 4 days, 93% at 6 and 96% at 8.
Third, a rule that keeps only narrow intervals selects lucky cells: among draws a 25% width rule keeps, coverage is 70% at 3
days and 79% at 4. A count of days has no such selection. The owner chose on 2026-12-01 to drop the gate and carry the interval.

### Decision

1. Every wait and travel-time cell carries `n_days`, the service days with data in it, and an interval on its central
   statistic computed with the service day as the unit. For waits: a t-interval at `WAIT_INTERVAL_LEVEL` (0.95) on the
   rider-weighted mean wait, its lower bound not below 0, none when `n_days` is 1 (`specs/wait-time-distribution.md` Method 7).
   The travel-time spec defines its interval on the same unit.
2. No cell is dropped or flagged for its size, whether by a count of headways or runs or by the width of its interval. This
   replaces ADR-017 point 5.
3. Where a comparison needs a minimum sample, it is a named count of days with its evidence, used by that comparison only:
   `MIN_DAYS_FOR_COMPARISON` (8) for the Mon to Thu likeness check (`specs/wait-time-real-data.md`).
4. The interval covers the sampling of days only, not runs missing from the view or gaps that may be artefacts. Notes and
   displays say so, and state its measured coverage at few days (about 90% at 3 or 4 days over 06:00 to 19:59, 84% at the
   service edges, `docs/2026-12-05-route-65-interval-edge-hours.md`).

### Consequences

Route 65's waits can be shown from July 2026 alone, each cell with an honest width, instead of being hidden. Every display of a
cell needs room for its interval and day count, which the Phase 2 frontend item inherits; the rule for greying out or hiding
cells is a Phase 2 display choice, made with these numbers in hand. Percentiles and shares carry `n_days` but no interval. The
wait real-data spec repeats the coverage check on routes 8 and 66, where days are plenty. Fallback: if that check finds coverage
well below the level at the day counts the app will show, a new ADR changes the interval (a variance borrowed across cells, or
a bootstrap over days), not the gate.

---

## ADR-017: Wait and travel-time distributions are grouped by day of the week plus holiday
Date: 2026-11-30
Status: Accepted

### Context

Every distribution the app serves is a cell of a day grouping and an hour, and the wait-time spec
(`specs/wait-time-distribution.md`) and the travel-time item (TODO.md, Phase 1 Next) both need one. The repo has
pooled Monday to Thursday until now. The DLSD and Michigan Ave slices (`cta.dlsd_run_quality.day_slice_mask`,
`cta.michigan_ave_segment.michigan_day_slice_mask`: weekday = Mon to Thu, Friday, weekend) and the first results
(`docs/2026-11-20-routes-8-65-66-first-results.md`) did, and the wait spec's first draft did too. That pooling was a
convention, never measured: nothing shows that Monday to Thursday are alike, or that Friday is not. The owner suspects Mon to
Thu are closer to each other than to Friday and the weekend, but chose on 2026-11-30 to measure it rather than assume it.
The cost of not pooling is sample size. A single weekday holds about a quarter of a Mon to Thu pool. In a three-month
window the EDA's single-day Friday cells clear 30 runs at the busiest stop of each direction for 17 to 23 hours of the
day, against 21 to 24 for Mon to Thu, and the smallest daytime cell is 22 runs (route 65 west;
`docs/2026-11-13-routes-8-65-66-eda.md`). CTA runs Sunday schedules on six holidays (`cta.calendar.cta_holidays`;
playbook gotcha "Holidays and archive outages are flags, not drops"), so a holiday is not the weekday it falls on.

### Decision

1. Wait-time and travel-time distributions are computed in cells by **day type**, one of `Mon`, `Tue`, `Wed`, `Thu`,
   `Fri`, `Sat`, `Sun`, `holiday` (`cta.calendar.DAY_TYPES`, `specs/wait-time-distribution.md`; the travel-time spec reuses it).
2. `holiday` is a date `cta.calendar.cta_holidays` returns, and it takes precedence over the weekday. Observed weekdays of a
   weekend holiday are not flagged and keep their weekday (playbook, same gotcha: 2026-07-03 counts as `Fri`).
3. A cell's day is the America/Chicago calendar date of the moment the distribution describes, not the run's
   `service_date`. For a wait that is the rider's arrival at the stop, so Saturday 00:30 is `Sat`
   (`specs/wait-time-distribution.md` Method 6). The travel-time spec applies the same rule to the bus's arrival at the start
   stop, or says why not.
4. No days are pooled in stored or published cells until a measurement shows the pooled days alike. The first such
   measurement is `specs/wait-time-real-data.md` Method 6 (e): per stop key and hour, the difference in mean wait between two weekdays
   against the noise floor of one weekday's odd against even weeks. A pool, if adopted, is a new ADR that amends this one.
5. The per-cell gate (`MIN_HEADWAYS_PER_CELL`, 30 in the wait spec) stays a flag, not a filter. A quiet stop's day cells
   get a longer window, not a pooled day.

Out of scope: the DLSD and Michigan Ave side quests keep their slices, and the time-series item keeps the Mon to Thu
medians its acceptance check reproduces from the EDA.

### Consequences

Eight day types instead of the five the wait spec first drafted (`Mon-Thu`, `Fri`, `Sat`, `Sun`, `holiday`), so the Phase 2
decision on serving waits (precomputed stop × hour × day type, or on demand; TODO.md Phase 2) counts eight. Each weekday
cell has about a quarter of the old Mon to Thu sample, so more cells fall below the gate in a three-month window and quiet
stops need longer ones. Holiday cells, six days a year, rarely clear it outside long windows (the Mansueto history holds 25
holiday service dates, `docs/2026-11-15-routes-8-65-66-run-level-qa.md`). Comparisons with the Mon to Thu first results
pool day cells in the report. For waits, mean and even-spacing waits and histogram shares are additive in rider time, so the
pool is exact; quantiles are not, and are recomputed from the pooled histogram or headways. A day-of-week difference, such as
Monday mornings, becomes visible instead of averaged away. Because the day comes from the calendar date, not the service
date, late-evening Mansueto run dating (TODO.md Later) does not move a wait cell. Fallback: if the measurement shows Mon to
Thu alike, a new ADR pools them and the specs follow; the day cells stay computable, since the pool is built from them.

---

## ADR-016: Stay rider-facing on our own pipeline; leave planner metrics to Transit Almanac and port its code piece by piece
Date: 2026-12-05
Status: Accepted

### Context

On 2026-12-02 MisterClean/gtfsrt-dashboard ("Transit Almanac", MIT) added CTA bus and rail. It is the browser-only
successor of the cta-bus-speed-scorecard whose cleaning rules ADR-004 adopts. It reads the same Transit Alerts archive
(v2 manifest) and CTA's GTFS, mirrored unchanged (`docs/2026-12-03-transit-almanac-cta-schedule-mirror.md`). It joins
each bus run to its scheduled trip and computes, per route, the planner metrics: operating speed, on-time performance
at timepoints, trips observed against scheduled, excess wait, bunching and gap shares, first-to-last-stop run time,
and speeds on 200 m street cells (`docs/2026-12-03-gtfsrt-dashboard-review.md`). We ran it on routes 8, 65 and 66
for weekdays 2026-11-09 to 11-13. Route 66 came out at 8.4 mph, 48% on time and 1.9 min excess wait; routes 8 and 65
had 1.8 min excess wait each (`docs/2026-12-03-transit-almanac-route-66-run.md`, `docs/2026-12-03-transit-almanac-routes-8-65-run.md`).
It does not give what README.md promises riders:
- wait distributions: it reports means only, at stops scheduled every 15 minutes or better, and drops headways over
  both an hour and 4 × scheduled;
- travel time between any two stops: it gives first-to-last-stop run time on the main pattern only;
- history before 2026-09-28: it reads the archive only, at most 62 days per analysis.

Its engine is Rust compiled to WASM with a TypeScript front end, where this project is Python. Its CTA support was a
day old when reviewed, and CTA is not in its validation. Its trip join misses trips whose timetable starts past the
pattern's start: about 530 that ran on 2026-11-13, across 23 routes. Routes 82, 3, 56 and 24 read about half observed,
with gap shares and excess waits inflated to match (`docs/2026-12-03-transit-almanac-lead-in-join-scan.md`). The owner asked whether to fork it, and on 2026-12-05 chose to keep
this project and re-scope TODO.md.

### Decision

1. This project stays rider-facing and keeps its own Python pipeline (`cta/`); it is not forked from
   gtfsrt-dashboard. Its scope is wait-time distributions by stop, hour and day type; stop-to-stop travel-time
   distributions; and travel-time drift from 2022 through the Mansueto history (ADR-007, ADR-009).
2. Planner metrics are not built here: excess wait against schedule, on-time performance, bunching and gap shares,
   trips observed against scheduled. Each route page of the app links to Transit Almanac's route view for them
   (TODO.md Phase 2, frontend flow). The GTFS trip join that excess wait needed is no longer planned. Community-area
   rollups are deferred until the Phase 2 app is live.
3. Its code is borrowed piece by piece: ported to Python with MIT attribution, as `cta/archive.py` does for the
   scorecard (ADR-004), recording the upstream commit read. The first is the v2 manifest reader (`chicagoManifest`
   in `src/engine/chicago.ts`) for the Foundation item.
4. Its figures are a third, independent method on archive days (observed positions, derived through GTFS shapes and
   a departure 25 m past the stop), not ground truth. They are compared with ours once, with definitions lined up and
   each value's provenance stated (TODO.md Phase 3 cross-check; playbook pattern "Weigh two sources that disagree").
   Before the Michigan Ave before-picture dataset is built, its street-cell speeds are tested as a possible answer
   (TODO.md Michigan Ave, Now).

### Consequences

Phase 3 loses its two schedule-dependent items, so there is no trip join, no choice of timetable version per date and
no on-time definition to maintain. The work stays in Python, and the Mansueto history (adapters, stop validity, the
run-level reader) stays the core of the project. ADR-009 point 6 still governs any schedule handling, now the dated
pattern stop tables.

The app comes to depend on a one-maintainer outside project for planner metrics. Its numbers can be wrong for CTA in
ways that look plausible (routes 82, 3, 56 and 24 read half observed), and a link puts them in front of riders. ADR-002 is not engaged, since
they are computed numbers, but the link says it leads to a separate project. Ports must follow upstream changes: the
repository had 80 commits in its first month, so each port pins its commit, and the review note's "How to re-check"
diff is the check.

Fallback: if Transit Almanac stops or its URLs change, the link goes. Excess wait is then rebuilt from the playbook
pattern "Join an archive bus run to its GTFS trip" under a new spec. If it later adds rider views (wait distributions,
stop pairs, long history), this ADR is revisited, since contributing upstream may then beat a parallel build.

---

## ADR-015: Arrivals the pings did not observe are dropped
Date: 2026-11-28
Status: Accepted (amends ADR-014; does not supersede it)

### Context

ADR-014 dates a stop's service by where the buses drove, read from ping positions. It left open the days when the pings
cannot show that. Before three of the 2025 changes, Bus Tracker did not report the buses while they crossed the closed
section: route 8 from 2025-08-04 to 08-16 and from 2025-11-07 to 11-22, and route 66 west from 2025-10-31 to 11-22.
Every day of those periods has 32 to 102 consecutive ping pairs of one trip jumping the section, 10 to 20 minutes
apart, against 0 to 22 on other days (`docs/2026-11-27-corner-map-and-unreported-days.md`). One route 8 south trip on
2025-11-24 (vehicle 1286, 18:19 to 19:49) was measured along the old pattern while every other trip that day was on
today's, and it was unreported across the section (`docs/2026-11-23-longest-pdist-dating.md`). Arrivals at stops
inside such a gap are interpolations, not observations. The owner chose to drop them on 2026-11-28, over flagging or
keeping them.

### Decision

1. On a day when the pings skip part of a pattern, arrivals at the stops they skipped are dropped. A stop is skipped
   when no trip of the day has a ping within `cta.stop_validity.MAX_STOP_PING_DISTANCE_FT` (100 m) of it, while
   normal days have some (`notebooks/corner_stops_routes_8_66.ipynb` section 1c). For routes 8 and 66 every such stop
   is a stop of today's detour whose reviewed window (ADR-014) already drops those days, so no stop-day is added.
2. A run measured along a pattern other than the one it drove, and unreported where they differ, is dropped whole. The
   one case is route 8 south (9368), vehicle 1286, 2025-11-24, first arrival between 18:15 and 19:55 Chicago time.
3. It is applied through `specs/mansueto-stop-validity.md`: a `dropped_runs` list in the windows file's review, and the
   pattern-join reason `run_unobserved`.

### Consequences

The Mansueto view keeps only arrivals some ping observed, and one rule covers both the windows and the unreported days.
Mansueto's arrival times past a detour follow the bus, not Bus Tracker's pattern (2025-10-14: within 11 s of the GPS
passes at the median), so nothing more is dropped on days whose pings are complete. Finding these days needs a
section-jump count per pattern and day; nothing in `cta/` computes it yet, and the Phase 2 extension to all routes
will need it. Fallback: if a later check finds partly observed stops (some trips seen, others not), flagging rather than
dropping is a new decision.

---

## ADR-014: A stop's dated service follows where the buses drove; a corner served under any stop id is served
Date: 2026-11-23
Status: Accepted (amends ADR-011 point 3; does not supersede it)

### Context

ADR-011 point 3 dates a stop's membership in a pattern "against raw pings", and the committed windows
(`notebooks/routes_8_65_66_stop_validity.json`) open on the day the pid's longest reported `pdist` changed, which is the
day Bus Tracker switched the pattern. The archived CTA schedule (`docs/2026-11-22-gtfs-history-routes-8-66.md`)
disagreed with 26 of the 38 windows. 18 were the same change one or two days apart, 5 were a corner the old pattern
served under another stop id 86 to 269 ft away, and 3 were corners the schedule left without a stop for a while. The
owner set two rules for the review on 2026-11-23. Applying the first showed that the committed dates do not measure
driving. Read from ping positions, the buses changed route on the schedule's date in all seven changes, while Bus
Tracker's pattern switched a day early (6662) or one to two days late (6665, 9368). Before three of the changes, Bus
Tracker stopped reporting buses on the closed section for 13 to 23 days. Pings jump it 10 to 20 minutes apart (route 8,
2025-08-04 to 08-16 and 2025-11-07 to 11-22; route 66 west, 2025-10-31 to 11-22;
`docs/2026-11-23-stop-validity-review-driving-and-corners.md`, `notebooks/corner_stops_routes_8_66.ipynb`).

### Decision

1. **Driving decides the date.** Where the schedule (an archived GTFS version) and the pings put a change on different
   service days, the pings are ground truth: the route the buses drove is the schedule in effect that day. Driving is
   read from ping positions: the share of a day's pings that lie on one path's streets and on no other's (within
   100 ft; `notebooks/corner_stops_routes_8_66.ipynb` section 1). It is not read from the day Bus Tracker's pattern
   switched (the longest `pdist`), which can differ by days. Where the pings cannot show the route because Bus Tracker
   did not report the buses there, this rule does not decide; such days need their own decision (Consequences).
2. **A corner is one stop place.** A corner served at different spots under different stop ids, by pattern or by date,
   is served, and a stop id at that corner keeps its arrivals for those dates. A corner is identified by its street
   names (`notebooks/gtfs_history_routes_8_66.ipynb` section 8, `streets`); the measured cases are 86 to 269 ft apart.
   The difference in walking and riding time between the spots is not treated as consequential, since arrival times
   resolve to about a minute.
3. Whether buses stopped at a corner the schedule left without a stop is measured from where buses spend time
   (pings weighted by time, mean seconds per trip within 150 ft of the corner), against a signal-only control where the
   corner is a signalled intersection.

### Consequences

The review's changes to the committed windows are known. They are not applied by this ADR: changing a window is Rule 2
(spec, QA table) and re-pins `specs/mansueto-stop-validity.md`'s fixture tests.
- 18 windows move by one or two days to the driving date, which is also the schedule's date: 6662's eight stops to
  2025-09-28, 6665's `6613`, `6614`, `5020`, `769` to 2025-11-23, and 9368's six Division and Milwaukee stops to
  2025-11-23.
- The 5 same-corner rows keep their windows.
- Orleans & Chicago (6662 `6714`) gets a window from 2025-09-28, and Wells & Chicago (6665 `18803`) one from
  2025-11-23.
- `15341` on 9376 is not served from 2025-08-17 to 2025-11-22. Before that it was served as `15274`; the time measure
  is weaker there, and the owner confirms the verdict. The windows file holds only `valid_from`, so a period not served
  inside a served stop needs a schema change.
- The days Bus Tracker did not report the buses on the closed section have no rule yet. Mansueto's arrivals at stops
  there are interpolated across the gap.

The dated pattern stop tables (TODO.md) follow both rules: schedule dates from GTFS, checked against driving where pings
exist. Fallback: a change with no pings on either side keeps the schedule's date.

---

## ADR-013: Every published output credits its data sources; Transitland's attribution terms bind wherever its data contributed
Date: 2026-11-21
Status: Proposed

### Context

The GTFS history check (`docs/2026-11-21-gtfs-history-access.md`) uses Transitland's APIs, and will use its Feed
Archive once the owner's Hobbyist/Academic access is granted. Transitland's terms (`https://www.transit.land/terms`;
wording supplied by the owner on 2026-11-21, because the page sits behind a Cloudflare challenge from the cloud
environment) read: "Users of Transitland APIs, Transitland Feed Archive, and Transitland Datasets are required to
provide attribution to Transitland. Attribution must include the name "Transitland" and/or the Transitland logo.
Attribution must also include a link to this webpage or (if in print) the URL of this webpage:
`https://www.transit.land/terms` This attribution must be clearly visible to end-users of a website, a webmap, an
analysis, a report, etc. that was created using Transitland data and APIs. It doesn't have to be a giant banner
crediting Transitland — just enough information so that end-users know they are encountering data provided by
Transitland and can, if necessary, find their way to this webpage!" Results travel far from where data was read: a
stop window overridden on GTFS evidence changes every wait and travel time at that stop, and a figure is shared without
its page. CTA's Developer License Agreement (shipped in every GTFS feed as `developers_license_agreement.htm`) makes
credit optional ("you have the option, but not the obligation, to credit CTA"; suggested lines "Data provided by Chicago
Transit Authority", "Data provided by CTA", "Powered by CTA data") and says an application "must not express or imply any
affiliation or relationship with or sponsorship or endorsement by CTA". The repo records no terms for the Mansueto
StopWatch data or the Transit Alerts archive, and README.md credited only Mansueto.

### Decision

1. Every published output (an app page, a figure, a blog post, a report) credits the data sources it was built from,
   in text its reader can see: the app in a footer or a data-sources page reachable from every page, a figure in its
   caption or footer, a post or report in its text.
2. Wherever Transitland data or APIs contributed, directly or through a derived value (a stop window or an override set
   from an archived feed, a schedule-based metric), the credit names "Transitland" (and/or shows its logo) and links to
   `https://www.transit.land/terms`, or prints that URL. The Phase 2 app shows it as long as anything it serves depends
   on Transitland data.
3. A value set from Transitland data records the sha1 of the feed version it came from where the value is stored (for a
   stop window, in that row's review entry), so the outputs that depend on it can be found.
4. CTA credit is optional; when given it reads "Data provided by Chicago Transit Authority". No output expresses or
   implies affiliation with, sponsorship by or endorsement by CTA.
5. Mansueto StopWatch and the Transit Alerts archive are credited by name with a link to their projects; their terms
   are checked before the Phase 2 app publishes (TODO.md, Phase 2).
6. README.md "Data sources and attribution" holds each source's credit and is the reference for writing one.

### Consequences

One table in README.md tells anyone writing a page, figure or post what to credit. Credits are fixed text a person
wrote, so they sit alongside ADR-002 rather than under it. Every app page template and every published figure needs a
credit slot, and values set from Transitland data must carry their feed version, which the stop-validity review field
(TODO.md, "Historical pattern geometry from GTFS") has to include. Dated `docs/` notes are records, not outputs for end
users; the README credit covers the repository, and a note holding Transitland data says so in a line. If Transitland's
terms change, a new ADR quotes the new text and README.md follows. If a source's terms turn out to forbid a use, that
source leaves the outputs it would appear in, and the ADR that adopted it gets a superseding entry.

---

## ADR-012: One validated categorical palette for every figure, series 1 derived from the owner's blog purple
Date: 2026-11-20
Status: Accepted

### Context

The shared style `notebooks/cta_analysis.mplstyle` set the cycle `9D8AB8, 4E79A7, E15759, 76B7B2, F28E2B, 59A14F,
EDC948` on an `F5F5F5` panel. The dataviz skill's validator (`validate_palette.js --mode light --surface "#F5F5F5"`,
run 2026-11-20) fails it on four checks:
- Normal-vision floor: series 1 and 2 are 12.4 apart (floor 15).
- CVD separation: green next to orange is 3.8 under protan (target 8).
- Chroma: three colors read as gray.
- Lightness band: `EDC948` is too light.

Five colors are also under 3:1 against the panel. Notebooks worked around it one figure at a time: hard-coded old hexes
in four notebooks, and a blue/orange pair in another. The owner's blog purple `#b29af4` (OKLCH L 0.742, C 0.129, H
295°) is inside the band and above the chroma floor, but it is 2.18:1 on the panel, too faint for the color used most.
Purple and blue are nearly the same color under protan or deutan simulation (CVD ΔE 0.9 for the purple chosen below
against the reference blue), which is the old cycle's series 1/2 failure in another form.

### Decision

1. **Series 1 is `#8f6edb`**: the blog purple's hue (295°) at OKLCH L 0.62 and C 0.16. It is 3.55:1 on `F5F5F5`,
   4.50:1 on the dark surface `#1a1a19`, and ΔE 12.6 from `#b29af4`. The same hex serves both modes.
2. **Slots 2–8 are the dataviz reference steps** (`references/palette.md`), in the reference order, with the reference
   violet dropped (series 1 replaces it) and blue moved to slot 7 so that it is never next to purple:

   | Slot | Hue | Light (`F5F5F5` panel) | Dark (`#1a1a19`, app only) |
   |---|---|---|---|
   | 1 | purple | `#8f6edb` | `#8f6edb` |
   | 2 | orange | `#eb6834` | `#d95926` |
   | 3 | aqua | `#1baf7a` | `#199e70` |
   | 4 | yellow | `#eda100` | `#c98500` |
   | 5 | magenta | `#e87ba4` | `#d55181` |
   | 6 | green | `#008300` | `#0ca30c` |
   | 7 | blue | `#2a78d6` | `#3987e5` |
   | 8 | red | `#e34948` | `#e66767` |

3. The light column is `axes.prop_cycle` in `notebooks/cta_analysis.mplstyle`. Notebooks take series colors from the
   cycle (`C0`, `C1`, …) or from these hexes, never from ad hoc values; a two-series comparison uses slots 1 and 2.
   The dark column is for the Phase 2 app; no dark matplotlib style is made until something renders on a dark surface.
4. Validator results (2026-11-20), all exit 0:
   - Light, adjacent: worst CVD ΔE 9.1, normal-vision 19.6.
   - Light, first three with `--pairs all`: CVD 9.2, normal-vision 27.2.
   - Dark, adjacent: CVD 8.4, normal-vision 19.3, all eight at 3:1 or more.
   - Dark, first three with `--pairs all`: CVD 9.4, normal-vision 26.4.

   A change to any hex, the order or a surface re-runs the validator, both modes, before it lands.

### Consequences

Every figure re-colors when its notebook is re-run; committed outputs keep the old colors until then. The four
notebooks with hard-coded old hexes, and the first-results notebook's blue/orange pair, now use slots 1 and 2:
- `dlsd_travel_time_146_147` and `mansueto_imputation_investigation`: route 146 purple, 147 orange.
- `dlsd_express_comparison_plots`: 14x purple, 13x orange.
- `michigan_ave_speed_plots`: the speed color is purple.
- `routes_8_65_66_first_results`: before purple, during orange (before was the reference blue).

Orange, aqua, yellow and magenta are under 3:1 on the light panel (1.99–2.94:1), so a figure that uses slot 2 or later
carries direct labels or a table, not color alone. Scatter plots, maps and small multiples take at most three series
(only the first three pass `--pairs all`); more fold into "Other" or facets. Series 1 is not a step of the skill's
documented palette, so this ADR is the record for it. The dark column was validated on the skill's reference dark
surface: the app re-validates it when its stack ADR fixes the real dark surface, and re-steps only the slots that fail.
If the blog color changes, series 1 is re-derived at the new hue with L lowered to 3:1 or more on both surfaces, then
validated. Blue must still not sit next to it unless the validator passes that pair.

---

## ADR-011: The stop-level view is a grouping of the run-level views; one source per date; stop membership is dated
Date: 2026-11-19 (first drafted 2026-11-18)
Status: Accepted (amends ADR-003; does not supersede it)

### Context

ADR-003 planned two materialized views, the stop-level one holding a list of arrival times per (`stop_id`, `route`,
`direction`), so that a wait would be a single-row lookup. Specifying it for routes 8, 65 and 66 (2026-11-17 to
2026-11-19, commits `e4008c6` to `488b2bc`) showed that it needs no table of its own. A wait filtered by day type or
holiday needs `service_date`, `calendar_flag`, `source` and `bracket_gap_s` per arrival, so the stop-level form is a
long table, and that table held the run-level columns re-sorted. What it added were two removals, and neither is
about stops. The same bus appears twice on the 25 days both the archive and the raw CSVs cover (ADR-009). And the
Mansueto parquet has arrivals at detour stops dated before the buses served them (2,127,091 on four patterns,
`docs/2026-11-15-routes-8-65-66-run-level-qa.md`), which corrupt a travel time as much as a wait. A stored "analysis
view" applying both (the 2026-11-18 draft of this ADR) was dropped on 2026-11-19: with the archive always preferred,
the first removal is a fixed rule by date, and the second is a fact about the pattern, so each has a natural home in
code that exists. Scale does not call for a second layout yet: 71.5M Mansueto rows for the three routes is one DuckDB
query to group by stop, and the Phase 2 app is expected to serve precomputed distributions.

### Decision

1. The **stop-level view** of ADR-003 is defined, not stored: run-level rows grouped by `cta.views.STOP_KEY`
   (`route`, `direction`, `stop_id`), every pattern of the direction pooled, arrivals ordered by `arrival_time`, each
   keeping its `pattern_id`. ADR-003's per-timestamp pattern label is that column.
2. **One source per route and service date.** Analyses read the run-level views through one reader
   (`cta.views.read_run_level`) that keeps, on each date, only the first source in `cta.calendar.SOURCE_PRIORITY`
   (archive, raw CSVs, Mansueto parquet) whose declared coverage holds that date (`cta.calendar.primary_source`).
   Rows of other sources are counted, not used; a route and date whose primary source has no rows is counted
   separately, not filled from another source (`specs/run-level-reader.md`). The per-source views on disk keep the
   overlap days, because the cross-source and method checks compare them.
3. **A stop belongs to a pattern from a date.** For a stop added to a pattern that kept its pid through a detour, the
   date is measured per stop against raw pings and committed as pattern metadata
   (`notebooks/routes_8_65_66_stop_validity.json`). The Mansueto adapter's `pattern_join` drops earlier arrivals as
   `stop_before_valid_from`, beside `stop_not_in_pattern` (`specs/mansueto-stop-validity.md`). Our own imputation
   (archive, raw CSVs) uses today's geometry and needs no window while that geometry fits its days, which the per-day
   longest-`pdist` check verifies.
4. A stop-sorted or list-per-stop copy may be added later as a cache, when a consumer measures that the grouping is
   too slow; it is derived from the reader's output and holds no rule of its own.

### Consequences

No second table to refresh, and both rules live where the data they depend on lives: the calendar for coverage, the
pattern metadata for stops. Wait, travel time and time series read the same arrivals because they call the same
reader; code that globs the source folders itself gets duplicates on overlap days, which the reader's test and its QA
make visible. ADR-003's "single-row lookup" becomes a filtered query on a large table, acceptable for Phase 1, with
Phase 2 expected to precompute. The validity file must be re-measured when a pattern's geometry changes again (playbook
gotcha "A detour keeps the pid and changes its geometry"); dated stop tables for every pattern, from historical GTFS,
would generalize point 3 and amend ADR-008 (TODO item "Historical pattern geometry from GTFS"). README's Data Model,
which described the list form, and CLAUDE.md's data-source paragraph were updated on acceptance (2026-11-19). Fallback: if a
consumer is too slow, the cache of point 4.

---

## ADR-010: Michigan Ave corridor speed is defined on segments between consecutive corridor stops
Date: 2026-11-07
Status: Accepted

### Context

The Michigan Ave corridor charts (`notebooks/michigan_ave_speed_plots.ipynb`) plot Mansueto's `speed_mph`, a
speed over each ~5-minute GPS ping, attached to stops. Moving `cta.michigan_ave_segment` onto the run-level view
(`specs/michigan-segment-from-view.md`) removes that column: the view carries arrival times, not ping speeds, and
CLAUDE.md rule 6 forbids mixing ping-interval and imputed speeds. A speed from arrivals belongs to the stretch
between two stops, not to a stop. Attaching it to stops leaves the first observed stop of every run without a value
(1,500 of 15,216 corridor rows on the 2026-10-29 archive fixture day; that stop is Roosevelt, where the new
northbound lane starts, for 283 of the 1,500 runs and Delaware for 335) or forces one stop's value to describe the
road after it while the others describe the road before. The two
measures also differ: on PID 6410 (151 NB, 2026-06-28 to 07-28) the median ping-interval speed at observed corridor
stops is 5.23 mph and the median stop-to-stop speed is 4.28 mph. ADR-009 adds a third source whose ~300 s arrivals
are unfit for stop-to-stop speed. The owner chose segments on 2026-11-07 while resolving the spec's open questions.

### Decision

Corridor speed is a property of a segment: a consecutive pair of stops in a direction sequence of
`cta.michigan_ave_segment.direction_stop_sequences()` (22 northbound, 18 southbound). For each run, a hop between
consecutive observed corridor stops has speed = getpatterns `pdist` difference ÷ arrival-time difference; the hop's
speed is assigned to every segment it covers, with `hop_n_segments` recording how many, and bucketed by the hop's
start arrival in America/Chicago. Every such row is used: stop times are imputed from GPS positions on every source,
so a hop covering several segments measures the same road over a longer stretch, and it mostly reflects a pattern
having no stop in between (1,510 of 1,513 such hops on the fixture day). Hops with a missing or non-positive distance, a non-positive time, or a
route distance more than 1.5 times the straight-line distance between their stops (the bus left Michigan between
them, as route 4 PID 25899 does on its Randolph, Columbus and Wacker loop) are dropped and counted, never given a NaN
speed. Segments are plotted at the midpoint latitude of their two stops, in
minutes per mile. Ping-interval `speed_mph` is never plotted alongside segment speeds, and arrivals from a source
with ~300 s pings (`source == "mansueto_raw"`, ADR-009) are excluded from segment speeds by the figure code via
`source` and `bracket_gap_s`. The DLSD-leak stop exclusion carries over to segments that touch a leak stop.

### Consequences

Every segment speed means the same thing, the corridor's first and last stops are covered by the segments next to
them, and speeds from the archive and from Mansueto arrivals use one definition. New charts are not comparable with
the existing ping-interval charts (about 18% slower on 151 NB), so the before-picture is built entirely on segment
speeds and labelled as such. Neighbouring segments covered by one hop share a value, which smooths the profile, and
pooled statistics weight a hop by the segments it covers; filtering on `hop_n_segments == 1` gives the comparison. Mansueto parquet arrivals are themselves imputed from ~5-minute pings, so their segment
speeds inherit that imputation error; the archive is the preferred source for the before-picture, with Mansueto
history for drift only. The speed-plot helpers gain a segment-aware leak filter and a per-segment stats helper, and
the speed-plot notebook must be re-pointed to segments (a follow-up item). Whether the leak exclusion is still needed
for stop-to-stop speeds is a measurement for the before-picture note. If segment speeds prove too noisy on short
segments, pooling adjacent segments is the fallback, as a new ADR.

---

## ADR-009: Mansueto raw daily positions are a bounded third source, read through our own imputation
Date: 2026-11-06
Status: Accepted (amends ADR-007 and ADR-004; does not supersede either)

### Context

On 2026-11-06, while reviewing the Mansueto `cta-stop-watch` repository for prior art, a HEAD sweep of
the bucket's `full_day_data/YYYY-MM-DD.csv` files showed that the raw 5-minute vehicle positions kept
being published after the per-pattern parquets froze: 71 day files from 2026-08-13 to 2026-10-27
(missing 09-30, 10-02, 10-03, 10-16, 10-17), nothing for 2026-07-28 to 2026-08-12, and nothing since
2026-10-28 (`docs/2026-11-06-mansueto-raw-positions.md`). A one-day profile (2026-09-15) found the same
core fields as the archive (`pdist` in feet, pattern id, vehicle id), a 300 s poll cadence,
minute-resolution vehicle timestamps, no scheduled-start key, and no checksum manifest. The parquets
remain frozen at 2026-07-28 and the upstream metrics job still runs but has no actual-service months
after July 2026. ADR-007 recorded 2026-07-28 to 2026-09-27 as covered by no source and deferred every
cross-source check until the parquet data edge moved; 46 of those days now have raw positions, and
25 days (2026-09-28 to 2026-10-27) exist in both the archive and the CSVs.

### Decision

1. The archive stays the primary live source (ADR-004 unchanged).
2. The Mansueto raw CSVs become a third source, `source='mansueto_raw'`, read through the same pair and
   imputation stages as the archive (`cta.archive.fix_pairs` / `impute_arrivals` shape, getpatterns
   `pdist` for stops), never through Mansueto's imputation. The adapter gets its own spec and its own
   named gap threshold: `MAX_BRACKET_GAP_S = 180` is an archive constant and would drop every 5-minute
   pair. Its run key is built from `vid`, `pid`, `origtatripno` and `data_date` because the CSV has no
   `sched_start_date` / `sched_start_sec`. `bracket_gap_s` is populated, so downstream filters can treat
   5-minute arrivals differently from 60 s ones.
3. The CSVs are history, not freshness. The refresh job probes their edge alongside the parquet edge and
   never depends on them; a day missing from the CSVs is a declared coverage gap in `cta/calendar.py`.
4. The deferred cross-source checks (ADR-004, ADR-007) no longer wait for the parquet edge. Two
   comparisons replace the single ADR-006 check: archive arrivals against CSV arrivals on the 25 overlap
   days, which isolates poll rate with the method held fixed; and our CSV or archive arrivals against
   the Mansueto parquet on the 2022 to July 2026 history, which isolates method. ADR-006's 20% bound is
   the tolerance for both until measured otherwise.
5. The parquet stays a frozen history source for drift and the side quests, labelled as Mansueto's
   imputation; time series show the 2026-07-28 to 2026-08-12 hole rather than bridge it.
6. Phase 3 schedule handling copies Mansueto's approach, not their code: historical feeds from the
   Transit.land archive, GTFS `shape_id` suffix as the pattern id, feed versions deduplicated by keeping
   each feed's days only up to the next feed's first day.

### Consequences

The coverage hole shrinks from two months to sixteen days, and cross-source bias becomes measurable
now instead of after an upstream resumption that may never come. We maintain a third adapter whose
source has no manifest and has already been down for nine days, so ingestion must verify by probing
and record what it found. Arrivals from this source carry about plus or minus 2.5 minutes of
interpolation uncertainty plus minute rounding: fine for headways and corridor travel times, unfit for
stop-to-stop speed, which the stop-level and figure code must respect through `bracket_gap_s` and
`source`. If the CSVs are retired upstream, the adapter and its coverage window become history in
`cta/calendar.py` and the parquet-only language of ADR-007 applies again.

---

## ADR-008: `stop_sequence_index` is the dense getpatterns stop rank on both adapters
Date: 2026-11-04
Status: Accepted (amends ADR-003; does not supersede it)

### Context

ADR-003 names `stop_sequence_index` without defining it. The archive adapter (specs/archive-adapter.md)
used the Bus Tracker `getpatterns` `seq`, which counts waypoints as well as stops: PID 18414 has 105
stops and a last `seq` of 319, and the fixture day reached 367. Mansueto's own `stop_sequence` is a
third numbering. The `± 1` neighbour idiom in `cta.dlsd_run_quality` and any "next stop" logic need
an index that is contiguous and means the same thing whichever source produced the row. The owner
resolved this on 2026-11-04 while closing the open questions of specs/mansueto-adapter.md.

### Decision

`cta.bustracker.pattern_stops_table` carries `stop_rank`: the dense 0-based rank of each stop within
its pattern by `seq` over `typ == 'S'` points only (`cta.bustracker.with_stop_rank` computes it for a
hand-built table). Both `cta.views.run_level_from_archive` and `cta.views.run_level_from_mansueto`
set `stop_sequence_index = stop_rank`. Neither `seq` nor Mansueto `stop_sequence` appears in the
run-level view.

### Consequences

Stops are indexed identically across sources, so travel-time and neighbour logic is source-agnostic
and the index of a stop is stable across archive days as long as the pattern is unchanged. The index
is tied to the getpatterns snapshot in the cache: when a pattern gains or loses a stop the ranks
after it shift, so a rebuilt cache can renumber history. Rows whose stop is absent from the current
pattern are dropped and counted (`stop_not_in_pattern`, about 1% of route 3 rows from July 2026
against a November 2026 pattern). Joining to a stop by `stop_id` is unaffected and remains the way
to address a stop across time.

---

## ADR-007: Mansueto StopWatch is a frozen history source until it resumes
Date: 2026-11-04
Status: Accepted (amends ADR-004; does not supersede it)

### Context

On 2026-11-04 the parquet footers of PIDs 18414, 18415 and 6414 all report `max(bus_stop_time)` on
2026-07-28, and every probed file carries `Last-Modified` 2026-07-28 (`docs/2026-11-04-mansueto-data-edge.md`).
The bucket has not been regenerated for over three months. The Transit Alerts archive starts
2026-09-28, so no service day exists in both sources and the two months in between are covered by
neither. ADR-004 assumed a ~2-week Mansueto lag, a standing cross-check on overlapping days, and
Mansueto as the maintained fallback for freshness. The first and second are not available today and
the third is weaker than stated.

### Decision

Treat Mansueto as a frozen history source with data edge `MANSUETO_DATA_EDGE = "2026-07-28"`
(named constant in `cta.mansueto`, re-measured by `cta.mansueto.data_edge(pid)` and recorded in
each download's `trips_<pid>_full.meta.json`). The archive is the only live source. The Mansueto
adapter is still built (ADR-003 run-level view, `source='mansueto'`), but it is validated by
same-source self-consistency against the legacy pipeline's recorded medians, not by a same-day
archive comparison. The ADR-004 cross-check on overlapping days, the Phase 1 overlap cross-check and
the Phase 3 Mansueto backfill are deferred until a re-measured data edge is later than 2026-09-28.

### Consequences

History back to 2022 remains usable for drift and for the DLSD and Michigan side quests, with
2026-07-28 to 2026-09-27 as a known hole that every time series must show, not bridge. Systematic
bias between sources cannot be measured yet; ADR-006's 20% bound stands as the only cross-source
check. Phase 3 refresh rests entirely on the archive, which ADR-004 already flagged as a single
volunteer's service. If Mansueto resumes, reopen this ADR: run the deferred cross-checks and revise
`specs/mansueto-adapter.md`'s acceptance list. If it never resumes, a later ADR should retire the
fallback language in ADR-004.

---

## ADR-006: Cross-source validation tolerance is 20% on per-pattern corridor medians
Date: 2026-11-03
Status: Accepted

### Context

`specs/archive-adapter.md` accepted the archive adapter if every kept Michigan Ave pattern with at
least 30 runs on the fixture day (2026-10-29) had a corridor median within 10% of the Mansueto
30-day median recorded in `notebooks/michigan_ave_kept_pids.json` (window ending ~2026-10-03). On
the committed fixture, 14 of 17 such patterns pass and three do not: 4524 (147 NB) at 1.12, 8119
(26 SB) at 0.86 and 19378 (4 NB) at 0.88. The median ratio over all 43 patterns with a result is
0.985. Two of the three were already outside 10% in the prototype table the spec cites. A single
day's median against a 30-day median from a month earlier carries day-to-day and seasonal variation
that 10% does not allow for; nothing in the per-stage QA points at the pipeline.

### Decision

The per-pattern tolerance for cross-source validation (archive vs Mansueto corridor medians, and
any later same-shape check such as the Mansueto adapter's) is 20%, applied to patterns with at
least 30 runs in the archive sample. `tests/test_views_archive.py` carries it as
`MAX_MEDIAN_RATIO_DEVIATION = 0.20`. The 10% figure in the spec's acceptance list is superseded.

### Consequences

The archive adapter's acceptance list is fully met and the test is a real gate again rather than an
xfail. A 20% bound will not catch a subtle systematic bias between sources; the standing cross-check
on overlapping days (ADR-004) and a future same-day comparison, once the Mansueto adapter exists,
are where that is measured. If a pattern drifts past 20% it is a finding to investigate, not a
reason to widen further without a new ADR.

---

## ADR-005: Importable package + DuckDB for position-scale data
Date: 2026-11-03
Status: Accepted

### Context

Logic currently lives in `notebooks/*.py` and is imported through `sys.path` hacks from notebooks
and tests. The new position archive is ~1M rows per day, ~30M per month; pandas-only processing
of consecutive-fix pairs at that scale is slow and memory-bound. The scorecard project showed that
DuckDB handles a full month in about a minute on a laptop and that SQL stages are easy to review.

### Decision

Create an importable package `cta/` (adapters, cleaning, imputation, views, calendar, QA). Scripts
and notebooks call into it; tests import it directly. Use DuckDB for ingestion and for any stage
over ~1M rows; functions return pandas DataFrames so notebooks stay pandas-native. Add
`requirements.txt` and a CI workflow running `pytest` with no network.

### Consequences

One-time migration of the three notebook helper modules. Agents get a stable import surface and a
test harness, which is what spec-driven work needs. DuckDB becomes a hard dependency.

---

## ADR-004: Add the Transit Alerts position archive as a second source; keep Mansueto for history
Date: 2026-11-03
Status: Accepted (amends ADR-001; does not supersede it)

### Context

The Chicago Transit Alerts archive (collected by chicago-transit-insights) publishes every CTA bus
position at ~60 s (30 s from 2026-11-01) as daily, checksummed files, from 2026-09-28 onward,
nightly. Mansueto provides imputed stop arrivals from ~5 min pings with history to ~2022 and a
~2 week lag. A one-day prototype reproduced the Mansueto corridor medians on Michigan Ave within
1% from the archive, and resolved a 20-minute southbound incident that 5-minute pings would smear.
The archive has no stop events, so using it means owning the stop-imputation step ADR-001 avoided.

### Decision

Consume both. The archive is the primary source for all dates it covers; Mansueto is the source for
earlier dates and for long-run drift. Each source has an adapter that emits the ADR-003 run-level
view with a `source` column. Stop pdist comes from Bus Tracker `getpatterns`. Cleaning rules are
adopted from the MIT-licensed cta-bus-speed-scorecard pipeline (dedup, trip key, gap/snap filters)
with attribution; the terminal trim and pattern-length filters are not adopted for stop-level views.

### Consequences

We own an imputation step and its QA, but at 5–10× the resolution of Mansueto's. Freshness improves
from ~2 weeks to ~1 day, which makes Phase 3 scheduled refresh realistic. Risk: the archive is run by
one volunteer and has had quota outages; the ingest must verify checksums and record gaps, and the
Mansueto adapter stays maintained as the fallback. Overlapping days (Sep 28 onward) are used as a
standing cross-check between sources.

---

## ADR-003: Two canonical data views — run-level and stop-level
Date: 2026-08-10
Status: Accepted

### Context

The app answers two structurally different distributional questions. Wait time asks "at this stop, how long between buses on this route in this direction?" — a computation over the arrival-time sequence at a single stop, ignoring runs. Travel time asks "given a bus arrived at stop A, how long until the same bus reached stop B?" — a computation within a single run, joining two of its stop visits. A view that indexes cleanly for one is inefficient for the other, so serving both queries off a single derived table means every request pays a large scan or join cost.

The Mansueto per-Pattern parquet naturally represents the run-level shape: each row is one (trip, stop, arrival_time) tuple. But it is partitioned by Pattern ID, and a rider does not think in patterns — they think in "the 6 Northbound." So a query about the 6 Northbound at 55th Street currently requires opening every Pattern parquet whose Pattern belongs to route 6, direction Northbound.

### Decision

Materialize two canonical derived views from the Mansueto data:

1. **Run-level view.** One row per stop-visit within a run. Columns include `run_id`, `route`, `direction`, `pattern_id`, `stop_id`, `stop_sequence_index`, `arrival_time`. This is essentially the union of all Mansueto Pattern parquets with normalized column names; we preserve Mansueto's project-constructed trip identifier as `run_id`.
2. **Stop-level view.** One row per (`stop_id`, `route`, `direction`). Value column is an ordered list of arrival timestamps aggregated across all Patterns that hit that stop for that route and direction. `pattern_id` is retained as a per-timestamp label so pattern-level regrouping is possible without rebuilding.

Preserve upstream identifiers (`trip_id`, `pattern_id`, `stop_id`) as passthrough columns. Do not invent replacement identifiers.

### Consequences

We maintain two derived artifacts, refreshed together whenever we pull new Mansueto data. Wait-time queries become a single-row lookup on the stop-level view; travel-time queries filter the run-level view to one run and join two stops within it; the average-travel-time-over-time chart is a groupby over the run-level view on date. Collapsing multiple Patterns into one `(route, direction)` row in the stop-level view means a rider who only cares about "will a 6 Northbound show up" gets the pooled empirical distribution, which is what they actually experience. If we later need pattern-level disaggregation (e.g., separating "6 Jackson Park Express" from "6 to 95th"), the retained `pattern_id` label makes it a query change, not a schema change. Exact column names in the Mansueto parquet are not yet verified; the ingestion task will confirm and adapt.

---

## ADR-002: No unreviewed LLM output reaches app users
Date: 2026-08-10
Status: Accepted

### Context

This project is likely to use LLMs at several points: to help write code, to draft explanatory text about what a distribution means for a rider, or to summarize route-level reliability. LLM output is fluent, plausible, and often wrong in ways a casual reader cannot detect. If unreviewed LLM prose ships to the app user, we are making public factual claims about CTA service that we have not actually verified — which undermines the whole reason to build this tool.

### Decision

No LLM output visible to the app user ships without a human review step. This applies especially to written explanations, natural-language summaries, insights, and any UI copy that presents itself as a statement of fact. Numerical or statistical output computed by our own code (distributions, aggregates, plots) is not covered by this rule; only content generated or paraphrased by an LLM.

### Consequences

Any feature that would otherwise auto-generate user-facing text needs a review gate before publication — a human-in-the-loop workflow, pre-generated and reviewed content shipped as static, or a clear "auto-generated, not reviewed" disclosure. This rules out features where the user requests explanatory text that must be produced in real time without disclosure. It preserves the project's credibility as a source of information about actual CTA performance and forces us to be explicit whenever we cross the line from computed output into interpreted text.

---

## ADR-001: Use Mansueto CTA Stop Watch processed parquet as the primary data source
Date: 2026-08-10
Status: Accepted

### Context

The project needs a historical record of when each CTA bus actually passed each stop, so it can compute empirical distributions of wait time and travel time. The CTA itself does not publish this: its public feed only exposes 5-minute snapshots of live bus positions, and its trip IDs are not unique enough to reconstruct trips reliably. The first iteration of this repo (preserved on the `legacy` branch) read raw daily-CSV location pings from the older Chi Hack Night Ghost Bus CloudFront bucket and would have required us to build our own trip-stitching and stop-imputation pipeline. In the meantime, the Mansueto Institute has taken over that pipeline, publishes a per-Pattern parquet file of imputed stop-level arrival times, and maintains it on an automated schedule.

### Decision

Consume the Mansueto processed parquet files at `https://d2v7z51jmtm0iq.cloudfront.net/cta-stop-watch/processed_by_pid/trips_<PID>_full.parquet` as the primary data source. Do not maintain a parallel imputation pipeline.

### Consequences

We inherit Mansueto's methodology and are bound by its update cadence (roughly two-week lag observed as of 2026-08-10). We do not have to build or maintain a spatial-imputation pipeline, which saves substantial engineering effort. If the Mansueto bucket ever goes offline or diverges from our needs, we would need to fall back to raw pings; the legacy branch documents what that path looks like. Freshness must be probed manually (see `docs/2026-08-10-mansueto-freshness-probe.md`, migrated from the knowledge vault 2026-11-13) because the bucket exposes no manifest.

---
