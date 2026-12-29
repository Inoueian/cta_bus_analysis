# The pinned waits redone on the raw-ping view: routes 8 and 66 move by +0.1 to +0.3 min, route 65's July references fall 2.3 and 3.8 min, the Tue to Thu pool holds on routes 8 and 66 but not clearly on route 65 (measured 2026-12-29)

Tags: `kind:measurement source:mansueto stage:view topic:metrics`

TODO.md Phase 1, "Redo the pinned waits on the raw-ping view" (No spec: exploratory). The reference values of
`docs/2026-12-08-routes-8-65-66-waits.md`, the interval's coverage (ADR-018, ADR-022) and the Tue to Thu pool (ADR-021) rested
on Mansueto's parquets. From 2024-07-08 the reader now takes the raw-ping view (ADR-023, `specs/raw-ping-rebuild.md`), so both
notebooks were rerun on it: `notebooks/routes_8_65_66_waits.ipynb`, then `notebooks/routes_8_65_66_wait_profiles.ipynb`. This
note sets old and new values side by side, names the extrapolation-dependent stops (ADR-026 point 2) and says which decisions
the new numbers strain. It changes no constant and decides nothing: those are the owner's (`/adr`). Not for riders (ADR-002).

Provenance. Old: arrivals Mansueto imputed from its ~5 min pings and extrapolated at trip ends (the parquets), and for
2026-08-13 to 09-27 our 2026-12-08 imputation of the raw CSVs, which placed arrivals only between two fixes. New: our imputation
of the same raw pings through `cta.raw_service_day` (ADR-025), stops from the dated GTFS tables (ADR-024), with end-of-trip
arrivals extrapolated by a labelled rule; a stop is flagged when over 5% of its arrivals are extrapolated. Both are derived,
neither is observed at the stop. The 30 s archive is the reference the raw-ping view was judged against
(`docs/2026-12-29-raw-ping-view-qa.md`, ADR-026 point 1).

## Measurement

Cloud container, Python 3.13.18, 2026-12-29: `python scripts/route_run_level.py --source mansueto_raw --fetch` (821 service days,
42,780,105 arrivals, 177 unreported sections, the QA note's figures exactly), the committed `tests/fixtures/getpatterns/` files
copied into `data/cta_api_cache/` first. No parquet view was built: no window here is before 2024-07-08. Then both notebooks end
to end (`jupyter nbconvert --execute`). Changes to the notebooks, each stated in its first cell: (b) and (c) no longer `assert`
a reproduction and set the new values beside the old; route 65 joins (e) and (f) (17 or 18 days a weekday now, against 3 or 4
on the parquets); the three ADR-021 tables computed on 2026-12-09 outside the notebook are now its section 5b; the profiles
read route 65 through the view (the parquet read is gone), show route 8 Saturdays, mark flagged stops, and drop the
parquet-against-raw comparisons of their old section 6 (they do not read the view).

**(a) The reader over the whole root.** Rows in 42,780,105 (8: 17,078,788; 65: 8,105,709; 66: 17,595,608), out 41,411,678;
`primary_source_absent` 1,368,427 (8: 526,097; 65: 277,713; 66: 564,617), the raw-ping arrivals of 2026-09-28 to 10-27 that the
reader gives the archive. Old: 73,304,854 rows in (parquets plus the old raw-CSV view), 1,294,336 absent. Nothing is
`not_primary_source`.

**(b) and (c) The reference values.** Mon to Thu, 06:00 to 19:59, four day cells pooled by rider time. Old is the 2026-12-08
note; "flag" is the stop's extrapolated share in that run (flagged over 5%):

| Route, direction, stop | Window | Mean old → new | Even old → new | Over 15 min, % old → new | Extrapolated |
|---|---|---|---|---|---|
| 8 N, Halsted & Monroe | 2026-05-01 to 07-27 | 5.94 → 6.07 | 4.29 → 4.39 | 5.28 → 5.81 | 0.4% |
| 8 S, Halsted & 28th Street | 2026-05-01 to 07-27 | 6.04 → 6.19 | 3.93 → 4.06 | 5.95 → 6.54 | 0.4% |
| 65 E, Fullerton & Grand | 2026-07-01 to 07-27 | 12.69 → **8.94** | 8.95 → 7.26 | 28.64 → 16.07 | **24.8%, flagged** |
| 65 W, Grand & Cicero | 2026-07-01 to 07-27 | 12.90 → **10.59** | 7.50 → 7.36 | 28.93 → 24.79 | **7.7%, flagged** |
| 66 E, Chicago & Cicero | 2026-05-01 to 07-27 | 4.49 → 4.75 | 3.12 → 3.23 | 2.50 → 3.43 | 1.9% |
| 66 W, Chicago & Lamon | 2026-05-01 to 07-27 | 5.59 → 5.74 | 3.14 → 3.24 | 5.14 → 5.69 | 4.0% |
| 8 N, Halsted & Monroe | 2025-05-01 to 07-27 | 6.22 → 6.34 | 4.32 → 4.37 | 6.14 → 6.67 | 0.9% |
| 8 S, Halsted & 28th Street | 2025-05-01 to 07-27 | 6.63 → 6.58 | 4.11 → 4.12 | 8.15 → 8.16 | 0.4% |
| 66 E, Chicago & Cicero | 2025-07-01 to 07-27 | 4.06 → 4.19 | 2.96 → 3.03 | 1.03 → 1.28 | 1.9% |
| 66 E, Chicago & Cicero | 2026-07-01 to 07-27 | 4.38 → 4.62 | 3.19 → 3.31 | 2.22 → 3.08 | 1.9% |
| 66 W, Chicago & Lamon | 2025-07-01 to 07-27 | 5.43 → 5.54 | 3.07 → 3.15 | 4.31 → 4.68 | 4.8% |
| 66 W, Chicago & Lamon | 2026-07-01 to 07-27 | 5.38 → 5.54 | 3.18 → 3.30 | 3.92 → 4.48 | 3.7% |

Year apart (later minus earlier window), new against old: 8 N −0.27 (−0.28), 8 S −0.39 (−0.59), 66 E +0.43 (+0.32), 66 W 0.00
(−0.05). Within 0.1 min of the first results' one decimal: 2 of 14 rows (was all 14). No reference stop is a pattern's last stop
in any dated period of its window.

**(d) 2026-08-13 to 09-27**, mean wait in minutes by day type at the reference stops (holiday left out, one date); new, with new minus old in brackets
(old: our 2026-12-08 raw-CSV view):

| Stop | Mon | Tue | Wed | Thu | Fri | Sat | Sun |
|---|---|---|---|---|---|---|---|
| 8 N, Halsted & Monroe | 6.01 (0.00) | 5.92 (0.00) | 6.27 (−0.03) | 6.52 (−0.09) | 7.27 (−0.06) | 7.97 (−0.21) | 10.79 (−0.02) |
| 8 S, Halsted & 28th Street | 5.56 (−0.01) | 5.83 (−0.01) | 6.43 (0.00) | 6.51 (−0.03) | 7.38 (−0.03) | 9.52 (0.00) | 10.97 (0.00) |
| 65 E, Fullerton & Grand (flagged, 22.9%) | 8.25 (−5.04) | 8.34 (−3.53) | 9.03 (−3.83) | 8.27 (−3.81) | 8.50 (−4.30) | 9.15 (−5.62) | 11.02 (−7.09) |
| 65 W, Grand & Cicero (4.1%) | 9.54 (−0.18) | 10.13 (−0.15) | 11.17 (−0.10) | 9.93 (−0.23) | 10.42 (+0.04) | 10.25 (−0.81) | 11.64 (−1.10) |
| 66 E, Chicago & Cicero (2.6%) | 4.09 (−0.05) | 4.32 (−0.10) | 4.63 (−0.13) | 4.72 (−0.06) | 5.09 (−0.11) | 5.39 (−0.95) | 6.50 (−0.09) |
| 66 W, Chicago & Lamon (4.4%) | 4.90 (−0.08) | 5.36 (−0.15) | 5.35 (−0.44) | 5.73 (−0.15) | 6.27 (+0.14) | 6.67 (−0.80) | 7.73 (−0.13) |

**(e) Are Mon to Thu alike?** `COMPARISON_WINDOW` 2026-03-23 to 07-27, daytime stop-hour cells, share with |z| > 2 (old in
brackets; route 65 new):

| Comparison | 8 N | 8 S | 66 E | 66 W | 65 E | 65 W |
|---|---|---|---|---|---|---|
| Floor, 5 weekdays pooled | 6.0 (6.7) | 3.1 (3.0) | 7.3 (7.1) | 4.8 (5.2) | 2.5 | 2.4 |
| Tue–Wed | 5.6 (6.5) | 3.5 (3.5) | 6.1 (6.9) | 5.3 (5.2) | 2.8 | 6.0 |
| Tue–Thu, Wed–Thu | 11.2, 9.1 (13.3, 8.8) | 8.8, 12.4 (9.4, 11.4) | 10.4, 9.1 (7.8, 8.4) | 7.0, 7.2 (6.4, 7.7) | 5.2, 12.2 | 8.0, 15.3 |
| Mon–Tue, Mon–Wed, Mon–Thu | 4.3, 10.9, 12.9 (7.0, 12.6, 14.7) | 6.9, 10.5, 12.5 (7.3, 10.1, 12.2) | 12.6, 20.6, 22.7 (12.8, 20.1, 21.2) | 10.5, 16.9, 19.2 (10.6, 14.3, 19.9) | 3.9, 5.7, 10.7 | 9.8, 5.9, 23.3 |
| Fri pairs (range of four) | 9.3 to 18.6 (8.4 to 18.6) | 10.4 to 20.9 (11.5 to 20.9) | 10.5 to 17.8 (7.2 to 16.1) | 14.4 to 25.2 (14.3 to 21.2) | 3.9 to 15.1 | 8.4 to 14.1 |
| Median difference, floor pooled | 7.1% (6.6%) | 7.0% (6.7%) | 8.4% (7.7%) | 7.1% (6.5%) | 7.0% | 9.1% |

The per-date sums give the script's 86,346 cells (748 with one date) within 1.36e-12 s.

**ADR-021's evidence (section 5b).** Weekday means pooled over stops, 06:00 to 19:59, minutes (old in brackets, the 2026-12-08
note's weekday table; route 65's March to July is new):

| Direction | Window | Mon | Tue | Wed | Thu | Fri | Stops: Mon below, Fri above Tue–Thu |
|---|---|---|---|---|---|---|---|
| 8 N | Mar to Jul | 6.62 (6.40) | 6.69 (6.46) | 6.88 (6.65) | 6.92 (6.68) | 7.16 (6.74) | 97%, 99% (99%, 98%) |
| 8 S | Mar to Jul | 6.46 (6.32) | 6.70 (6.53) | 6.84 (6.61) | 6.91 (6.72) | 7.52 (7.10) | 96%, 100% (92%, 100%) |
| 66 E | Mar to Jul | 4.80 (4.68) | 5.25 (5.10) | 5.46 (5.30) | 5.46 (5.27) | 5.66 (5.40) | 100%, 100% (100%, 85%) |
| 66 W | Mar to Jul | 4.88 (4.77) | 5.41 (5.21) | 5.60 (5.34) | 5.68 (5.41) | 5.62 (5.31) | 100%, 74% (100%, 70%) |
| 65 E | Mar to Jul | 9.82 | 10.42 | 10.13 | **11.12** | 10.12 | 100%, 0% |
| 65 W | Mar to Jul | 10.18 | 11.27 | 10.98 | **12.20** | 11.03 | 100%, 0% |
| 8 N | Aug to Sep | 6.46 (6.93) | 6.68 (7.22) | 7.11 (7.59) | 7.00 (7.60) | 7.82 (8.39) | 100%, 100% (99%, 100%) |
| 8 S | Aug to Sep | 6.24 (6.71) | 6.42 (6.97) | 6.99 (7.55) | 7.07 (7.64) | 7.92 (8.53) | 100%, 100% (100%, 99%) |
| 65 E | Aug to Sep | 8.70 (9.84) | 8.90 (9.79) | 9.43 (10.33) | 8.96 (10.10) | 9.15 (10.02) | 100%, 73% (91%, 35%) |
| 65 W | Aug to Sep | 9.67 (10.06) | 9.92 (10.38) | 10.59 (11.11) | 9.99 (10.48) | 10.16 (10.59) | 97%, 52% (99%, 43%) |
| 66 E | Aug to Sep | 4.54 (4.88) | 4.88 (5.36) | 5.33 (5.77) | 5.44 (5.91) | 5.73 (6.18) | 100%, 100% (100%, 96%) |
| 66 W | Aug to Sep | 4.60 (5.10) | 4.95 (5.47) | 5.10 (5.80) | 5.37 (5.90) | 5.75 (6.20) | 100%, 100% (100%, 96%) |

Per cell, Monday's median gap to Tue to Thu, March to July: 8 N −2.5% (−2.6%), 8 S −4.8% (−4.1%), 66 E −8.9% (−8.2%), 66 W −11.5%
(−9.2%), 65 E −4.7%, 65 W −10.8%. True spread against noise, percent of the wait (old in brackets):

| Direction | Window | τ Tue–Thu | τ Tue–Wed | τ Mon–Thu | τ Tue–Fri | Noise, one weekday | Error, Tue–Thu | Error, Mon–Thu | Error, Tue–Fri |
|---|---|---|---|---|---|---|---|---|---|
| 8 N | Mar to Jul, daytime | 4.1 (3.6) | 3.2 (3.7) | 4.4 (3.9) | 5.8 (4.6) | 5.4 (4.9) | 4.5 (4.1) | 4.6 (4.3) | 5.7 (4.7) |
| 8 S | Mar to Jul, daytime | 4.1 (3.9) | 0.0 (0.0) | 4.9 (4.5) | 9.5 (7.4) | 5.4 (5.0) | 4.6 (4.3) | 5.0 (4.6) | 8.6 (7.0) |
| 66 E | Mar to Jul, daytime | 0.0 (0.0) | 0.0 (0.0) | 6.1 (5.6) | 4.3 (3.5) | 6.0 (5.5) | 3.5 (3.2) | 6.0 (5.6) | 4.8 (4.4) |
| 66 W | Mar to Jul, daytime | 0.0 (0.0) | 0.0 (0.0) | 6.1 (5.6) | 6.8 (6.3) | 7.2 (6.2) | 4.2 (3.6) | 6.4 (5.7) | 6.9 (6.3) |
| 65 E | Mar to Jul, daytime | **5.7** | 0.0 | 7.2 | 6.3 | 7.4 | 6.3 | 7.3 | 6.6 |
| 65 W | Mar to Jul, daytime | **7.7** | 2.4 | 9.7 | 7.3 | 8.1 | 7.8 | 9.3 | 7.5 |
| 8 N | Aug to Sep | 1.1 (0.0) | 2.5 (1.4) | 2.9 (3.2) | 5.5 (5.1) | 3.9 (4.3) | 2.4 (2.5) | 3.2 (3.5) | 5.1 (5.1) |
| 8 S | Aug to Sep | 4.7 (4.6) | 5.5 (5.3) | 5.9 (5.8) | 8.0 (7.9) | 2.3 (2.8) | **4.1 (4.1)** | 5.2 (5.2) | 7.0 (7.4) |
| 65 E | Aug to Sep | 1.7 (2.1) | 3.0 (3.3) | 2.3 (3.2) | 0.0 (0.0) | 3.0 (3.7) | 2.2 (2.7) | 2.5 (3.3) | 1.5 (2.0) |
| 65 W | Aug to Sep | 2.3 (2.3) | 3.0 (3.4) | 2.9 (3.2) | 1.2 (1.3) | 3.7 (4.0) | 2.8 (2.9) | 3.1 (3.4) | 2.1 (2.2) |
| 66 E | Aug to Sep | 3.5 (3.0) | 3.5 (2.8) | 7.2 (7.5) | 4.5 (4.5) | 4.8 (5.3) | 4.0 (3.9) | 6.7 (6.9) | 4.6 (4.8) |
| 66 W | Aug to Sep | 2.2 (1.7) | 0.0 (0.0) | 5.5 (5.6) | 5.1 (4.4) | 4.0 (5.3) | 2.9 (3.3) | 5.2 (5.4) | 4.8 (4.7) |

At the service edges (March to July, Tue to Thu): τ 4.5% and 5.9% on route 8 north and south (old 6.0%, 9.3%), 4.4% and 2.7% on
route 66 east and west (old 8.2%, 1.8%), **12.3% and 10.6% on route 65**; the pool's error 5.6%, 6.4%, 5.0%, 4.5% against one
weekday's noise 7.3%, 7.3%, 6.1%, 6.7%, but on route 65 **11.3% and 10.4% against 9.1% and 10.0%**. The 2026-12-08 text does not
say which variance its τ used (here ddof 1), so the bracketed values may differ by that choice as well as by the view.

**(f) Coverage**, Mon to Fri pooled, 150 draws per size (seed 1); in brackets the 2026-12-08 values:

| Route, hours | k = 3 | k = 4 | k = 6 | k = 8 |
|---|---|---|---|---|
| 8, 06:00 to 19:59 | 91.5 (92.5) | 91.7 (92.6) | 93.0 (93.8) | 94.6 (95.1) |
| 66, 06:00 to 19:59 | 92.8 (93.3) | 93.2 (93.7) | 94.0 (94.5) | 95.6 (96.0) |
| 65, 06:00 to 19:59 | 90.6 | 90.3 | 92.1 | 94.1 |
| 8, edges | 85.3 (87.7) | 85.1 (86.7) | 87.5 (88.0) | 90.8 (90.9) |
| 66, edges | 88.5 (89.7) | 87.8 (88.9) | 89.6 (90.4) | 91.5 (92.2) |
| 65, edges | 86.6 | 86.5 | 89.9 | 92.1 |

Weakest weekday at 3 or 4 days: at the edges route 8 Tuesday and Thursday 83.8% to 83.9%, route 66 Thursday 82.9%, route 65
Monday 82.2%; in daytime route 65 Thursday 88.5%.

**Extrapolation-dependent stops** (ADR-026 point 2), `COMPARISON_WINDOW`, all hours (`extrapolated.csv` of the two comparison
runs), by `stop_rank` on the main pattern, share extrapolated: 114 of 524 stop keys.

- 8 N (15 of 104): 79th Street Terminal to 75th Street (ranks 0 to 5, 42.3% to 5.4%); Division & Cherry and Division & Hooker
  (76, 77; 6.7%, 7.2%); Halsted & Belmont to Waveland/Broadway Terminal (97 to 103, 6.7% to 100%).
- 8 S (16 of 107): Waveland/Broadway Terminal to Halsted & Aldine (0 to 5, 21.5% to 5.1%); 72nd Street to 79th Street Terminal
  (97 to 106, 8.4% to 100%).
- 65 E (21): Grand & Nordica Terminal to Grand & Mobile (0 to 9, 88.7% to 5.3%), **Fullerton & Grand (the reference stop, rank 6,
  27.3%)**; Grand & Kostner to Grand & Pulaski (27 to 31, 6.4% to 12.9%); Illinois & McClurg to Navy Pier Terminal (72 to 75,
  7.0% to 100%); off the main pattern Chicago & Troy and Grand & Latrobe Terminal.
- 65 W (17): Navy Pier Terminal to Grand & Fairbanks/Columbus (0 to 4, 60.8% to 5.7%); Grand & Pulaski to Grand & Keeler (45 to
  47); Fullerton & Grand to Grand & Nordica Terminal (70 to 75, 6.8% to 100%); off the main pattern Chicago & Troy, Kedzie &
  Grand, Grand & Latrobe Terminal.
- 66 E (22 of 69): Chicago & Austin Terminal to Chicago & Lockwood (0 to 7, 57.7% to 7.9%); Chicago & Kilbourn to Chicago &
  Pulaski (14 to 19, 6.0% to 9.6%); Illinois & Peshtigo to Navy Pier Terminal (66 to 68); the State & Washington branch's five
  stops (5.9% to 100%).
- 66 W (23 of 70): Navy Pier Terminal to Grand & Fairbanks/Columbus (0 to 4, 70.2% to 10.8%); Chicago & Kostner to Chicago &
  Cicero (54 to 57); Chicago & Lockwood to Chicago & Austin Terminal (62 to 69, 5.2% to 100%); the State & Washington branch's
  six stops (40.6% to 84.9%).

The interior runs (route 65 at Kostner to Pulaski, route 66 at Kilbourn to Pulaski and Kostner to Cicero) are where short-turn
patterns start or end. In the daytime stop-profile runs 10 to 15 stops per direction are flagged; the reference stops are flagged
only on route 65 (65 E always, 22.9% to 27.3%; 65 W in July only, 7.7%, and 2.2% to 4.1% elsewhere).

**Profiles** (`routes_8_65_66_wait_profiles.ipynb`), Tue to Thu, 06:00 to 19:59 unless said; 2026-12-24 values in brackets:

| What | New | Old |
|---|---|---|
| All stops, daytime, Mon / Tue–Thu / Fri / Sat / Sun, 8 N | 6.6 / 6.8 / 7.2 / 8.4 / 10.1 | 6.4 / 6.6 / 6.7 / not shown / 9.7 |
| same, 8 S | 6.5 / 6.8 / 7.5 / 9.6 / 11.1 | 6.3 / 6.6 / 7.1 / not shown / 10.7 |
| same, 66 E; 66 W | 4.8 / 5.4 / 5.7 / 6.2 / 6.9; 4.9 / 5.6 / 5.6 / 6.8 / 7.2 | 4.7 / 5.2 / 5.4 / 5.9 / 6.7; 4.8 / 5.3 / 5.3 / 6.4 / 6.9 |
| same, 65 E; 65 W (2026-03-23 to 05-31) | 9.8 / 11.3 / 10.5 / 10.5 / 13.0; 10.2 / 12.3 / 11.4 / 11.5 / 13.3 | 9.6 / 10.7 / 10.2 / 10.1 / 12.5; 10.0 / 11.8 / 11.0 / 11.2 / 13.0 |
| Bunching penalty, 07–08 → 16–18, 66 W | 49% → 112% | 48% → 110% |
| Penalty, first → last tenth of the route, 66 E; 66 W; 8 S | 46% → 78%; 42% → 84%; 25% → 69% | 47% → 78%; 41% → 84%; 29% → 68% |
| Route 65 longest / shortest daytime hour at the reference stops, July 2026 | 2.26 (E), 1.92 (W) | 5.6, 4.7 (parquets, trips missing) |
| Route 65 spring 2025 → 2026, all stops | 9.62 → 11.26 (E), 10.16 → 12.30 (W) | 9.5 → 10.7, 10.0 → 11.8 |
| Route 65 spring rise on Thursday | +2.40 (E), +3.05 (W) min | +1.9, +2.8 |
| Route 8 beyond the closure, 2025 → 2026 | 7.90 → 7.04 (N), 7.65 → 7.10 (S) | 7.7 → 6.8, 7.6 → 6.9 |
| Route 8 edge stops, during minus before | −0.4, −0.5 (N); +0.1, −0.3 (S) | −0.5 to −0.7 |
| Route 66 edge stops | −0.0 to +0.1 | 0.1 or less |
| First-stop penalty, 8 N; 8 S (archive every ping: 30%; 19%) | 48%; 27% | 57%; 61% (parquets) |

Four edge corners have another stop id before the closures in the dated tables (8 N Milwaukee & Grand/Halsted 15274 → 15341,
8 S Halsted & Division 15273 → 5782 and Halsted & Milwaukee/Grand 5790 → 18786, 66 W Chicago & Milwaukee 617 → 18794; same
intersection, 122 to 269 ft apart): the before value is read at the earlier id (ADR-014: a corner served under any stop id is
served). In 2025 the raw-ping view also holds the closed blocks' own stops (6.7% to 13.8% of the before runs' rider time on routes
8 and 66), which the stop profiles, drawn on today's main pattern, leave out; the parquet view had no arrivals there.

## Facts confirmed

- **Routes 8 and 66 read 0.1 to 0.3 min longer on the raw-ping view**, at every reference stop and window but one (8 S 2025,
  −0.05): +0.11 to +0.26 min, 2% to 6%, the even-spacing wait +0.01 to +0.13. This is check 6's gap (+0.17 to +0.34 min,
  `docs/2026-12-29-raw-ping-view-qa.md`): the parquets hold arrivals 9 to 40 min outside a trip's pings that the view leaves out.
  None of these stops is flagged (0.4% to 4.8% extrapolated). The year-apart changes move by 0.2 min or less.
- **Route 65's July references were a parquet artefact**: 12.69 → 8.94 min eastbound, 12.90 → 10.59 westbound, the even wait
  8.95 → 7.26 eastbound. The parquets lack 19 to 21 daytime route 65 trips a day from 2026-06-08
  (`docs/2026-12-25-route-65-missing-trips-and-before-during.md`); the raw pings have them. Route 65's longest daytime hour is now
  1.9 to 2.3 times its shortest in July (2.1 and 2.4 in spring), against 4.7 to 5.6 on the parquets.
- **Route 65 eastbound's reference stop rests on extrapolation**: Fullerton & Grand is rank 6 of the eastbound main pattern and
  22.9% to 27.3% of its arrivals are extrapolated. Its August and September waits fall 3.5 to 7.1 min against our 2026-12-08
  raw-CSV view, which placed no arrival before a trip's first ping. Its values are published with the flag (ADR-026 point 2);
  neither number is shown to be right there.
- **The raw-CSV window moves little elsewhere**: 8 and 66 within ±0.15 min on weekdays at the reference stops (66 W Wednesday
  −0.44), Saturdays −0.2 to −0.95 min; pooled over stops, every weekday mean falls 0.34 to 0.70 min on routes 8 and 66, likely the
  end-of-trip arrivals the old raw-CSV view lacked (the flagged stops are in that pool, not among the reference stops).
- **Monday still differs by a shift on routes 8 and 66** (per-cell median −2.5% to −11.5% in March to July, below Tue to Thu at
  96% to 100% of stops), and Tue–Wed still flags at the floor (3.5% to 6.1% against 3.1% to 7.3%). The Tue to Thu pool's error
  stays below one weekday's noise on routes 8 and 66 in March to July (3.5% to 4.6% against 5.4% to 7.2%) and at the edges; route 8
  southbound in August and September stays the exception (4.1% against 2.3%).
- **Route 65, tested formally for the first time, has a Thursday that stands apart in spring 2026**: pooled over stops 11.12 and
  12.20 min against 10.13 to 10.42 and 10.98 to 11.27 on Tuesday and Wednesday; Wed–Thu flags 12.2% and 15.3% of cells against a
  floor of 2.5% and 2.4%; τ for Tue to Thu is 5.7% and 7.7% (Tue–Wed 0% and 2.4%). The pool still beats a weekday's own cell in
  daytime, narrowly (6.3% and 7.8% against 7.4% and 8.1%), and loses at the edges (11.3% and 10.4% against 9.1% and 10.0%). In
  August and September route 65's days are alike (τ 1.7% to 2.3%). The spring Thursday rise is the profiles' too (+2.4 and +3.1
  min over 2025, against +1.3 to +1.8 on Tuesday and Wednesday); its cause is not measured here.
- **The interval's coverage is about a point lower on the raw-ping view**: routes 8 and 66 at 3 or 4 days 91.5% to 93.2% in
  daytime (was 92.5% to 93.7%) and 85.1% to 88.5% at the edges (was 86.7% to 89.7%); route 65 90.3% to 90.6% and 86.5% to 86.6%,
  as the route 65 note's 90% and 84%. At 8 days 94.1% to 95.6% and 90.8% to 92.1%.
- **Route 8 Saturdays are back**: 8.4 (N) and 9.6 (S) min over all stops in daytime, against 15.1 and 17.8 on the parquets, which
  lack 40% to 50% of their trips from 2025-12-27.
- **The profiles' shapes hold**: bunching is worst in the evening rush except on 8 northbound, waits grow along routes 66 and 8
  southbound through bunching, route 8 fell 0.55 and 0.86 min beyond the closure, route 66's edges moved 0.1 min or less, and route
  65 waits rose 1.6 to 2.1 min from spring 2025 to spring 2026. Route 8's first-stop penalty is 48% and 27% on the view, nearer the
  archive's 30% and 19% than the parquets' 57% and 61%.
- **Budgets hold**: the largest run (`comparison_8_66_all_hours`, 5.6M arrivals) 87 s and 3.4 GB, against Method 2's under 2
  minutes and 4 GB per route; (e)'s per-date calls 7 to 11 s per route.

## Decisions the new numbers strain (the owner's call, `/adr`)

- **ADR-021** (Tue to Thu pooled for waits, one rule for every route). On routes 8 and 66 its evidence holds as measured on the
  parquets. Its Consequences accept a true spread of up to about 4% in daytime and 9% at the edges; route 65 now measures 5.7% to
  7.7% and 10.6% to 12.3% in spring 2026, from a Thursday about 1 min longer, and the pool does worse than a weekday at its edges.
  Its fallback names this case (narrow the pool or return to day cells, an edit of `cta.calendar.WAIT_DAY_POOLS`). One spring window
  is one window: the August and September one shows route 65's days alike. Split at the 2026-06-07 schedule change, the
  Thursday gap is all before it: 2026-03-23 to 06-06, Thursdays average 141 daytime-day runs against 147 and 148, a 12.8 min
  mean wait against 11.3 to 11.5 and a 51% bunching penalty against 40%, worst from 15:00 to 21:00 (eastbound at 18:00, 21.2
  against 13.4 min) and on 04-09, 04-23, 04-30, 05-07 (123 runs), 05-21 and 05-28; from 06-07 to 07-27 Thursday reads 9.9 min on
  161 runs against 9.4 to 9.8 on 162. Whether the missing runs were scheduled is not checked. **Owner, 2026-12-29: ADR-021 kept;
  route 65's Thursday added to its point 5 re-test.**
- **ADR-022** (Proposed) quotes routes 8 and 66's coverage as about 93% and 87% to 90% at 3 or 4 days, 95% to 96% and 91% to 92%
  at 8. On the raw-ping view they are about 92% and 85% to 89%, and 95% to 96% and 91% to 92%; route 65 can now be quoted from the
  same measurement (about 90% and 87%). Its decision (ADR-018's fallback not triggered) still holds. The owner had its quoted
  figures revised to these on 2026-12-29.
- **ADR-026 point 2**: route 65 eastbound's reference stop for every first-results table is flagged. Whether a flagged stop stays a
  reference stop is not decided anywhere.
- No other ADR rests on these numbers as quoted.

## Corrections to earlier notes

- `docs/2026-12-08-routes-8-65-66-waits.md` (b) to (f), and its weekday tables: the values above replace them for any use on the
  raw-ping view; route 65's July means (12.69, 12.90) and the raw-CSV route 65 eastbound column of (d) (8.25 to 11.02 now) are the
  ones that change most. Its caveat "Raw-CSV views have almost no arrivals at a pattern's last stop" no longer applies: the view's
  `last_stop_arrival` drops 3,953 to 42,479 arrivals per route and run.
- `docs/2026-12-24-routes-8-65-66-wait-profiles.md`: route 8 Saturdays now have values; route 65 is read through the view.
- `docs/2026-11-20-routes-8-65-66-first-results.md`: its route 65 July wait (12.7, 12.9) came from parquets that lack trips.

## Caveats

- Waits at the 114 flagged stop keys of the comparison window rest partly on extrapolated arrivals (ADR-026); neither the view nor
  the parquets show whether a bus served a stretch with no ping. The first stop of a line has no 30 s truth either.
- The interval covers the sampling of days only (ADR-018 point 4).
- Event days before 2026-05-01 are unchecked (TODO.md Later); `COMPARISON_WINDOW` starts 2026-03-23.
- The old τ table's variance choice is not recorded, so its bracketed values compare loosely.
- Mansueto's midnight duplicates no longer touch these cells (the view builds service days itself); the edge hours of the old
  note carried them, which may explain part of the edge changes.

## How to re-check

`python scripts/route_run_level.py --source mansueto_raw --fetch` (copy `tests/fixtures/getpatterns/*.json` into
`data/cta_api_cache/` first), then run `notebooks/routes_8_65_66_waits.ipynb` and `notebooks/routes_8_65_66_wait_profiles.ipynb`
end to end. The waits notebook's (b) table, (e) tables, section 5b and (f) print every number above; the profiles notebook's
sections 1, 3 to 5 and 7 the rest. A moved count is a change in the raw day files, the dated stop tables or `cta.raw_service_day`:
check the build's QA against `docs/2026-12-29-raw-ping-view-qa.md` before the notebooks.
