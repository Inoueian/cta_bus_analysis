# Playbook: tags, note index, gotchas and patterns

Living reference for agents planning work in this repo. Dated measurement notes in `docs/` are
immutable records; this file is edited in place. `/finding` owns it: it adds entries, keeps the index
and the tag vocabulary current, and prunes tags that stop being used. Read it at planning time
(`/spec` and `/implement` grep it) and before touching a data source for the first time.

Find things by tag, not by reading top to bottom:

```
grep -n 'Tags:.*source:mansueto' docs/*.md specs/*.md       # everything about one source
grep -n 'Tags:.*kind:gotcha.*stage:clean' docs/playbook.md  # gotchas at one stage
```

## Tag vocabulary

Every `docs/` note and every spec carries one `Tags:` line near its top. Two to five tags; exactly one
`kind:`; the rest from the lists below. A tag not listed here is not a tag: `/finding` adds it to this
list first (and says so in its report) or picks an existing one. Proper nouns (module names, PIDs,
ADR numbers, column names) are already grep-able and are never tags.

| Axis | Values | Meaning |
|---|---|---|
| `kind:` | `measurement`, `gotcha`, `pattern`, `qa`, `spec`, `owner-note` | what the entry is: a dated measurement; a symptom-cause-fix; a to-do-X-copy-Y; an implementation QA record; a spec; a note for the owner rather than an agent |
| `source:` | `archive`, `mansueto`, `bustracker`, `gtfs` | the data source it concerns (CLAUDE.md source table) |
| `stage:` | `fetch`, `clean`, `impute`, `view`, `qa`, `figure` | the pipeline stage it concerns |
| `topic:` | `timezone`, `identifiers`, `dedup`, `fixtures`, `network`, `budget`, `thresholds`, `calendar`, `pattern-catalog`, `qa-table`, `process`, `metrics` | a cross-cutting concept that no module or column name captures (`metrics`: the wait and travel-time results themselves and how they are summarised, such as percentiles and random-arrival waits) |

Pruning rule: a `topic:` used by one entry after a year folds into its nearest neighbour.

## Index of dated notes

One line per note, newest first. `/finding` adds a line when it writes a note.

| Note | Tags | One line |
|---|---|---|
| `2026-12-31-archive-v2-ingest-prototype.md` | `kind:measurement source:archive stage:fetch stage:clean topic:fixtures` | The archive's v2 parquet of 2026-10-29 holds the v1 rows exactly (1,083,422; the 45 fixture pids' 118,995), so a 1.48 MB parquet cut replaces the v1 fixture without moving a number. On the reduced-polling days 2026-11-04 and 11-05 fixes are spaced like a normal 60 s day's; dropping those windows loses 180,156 of 283,344 arrivals over 69 pids. A parquet directly under `tests/fixtures/` breaks the Mansueto tests |
| `2026-12-29-routes-8-65-66-waits-raw-view.md` | `kind:measurement source:mansueto stage:view topic:metrics` | The 2026-12-08 waits and 2026-12-24 profiles rerun on the raw-ping view, old and new side by side: routes 8 and 66 +0.1 to +0.3 min, route 65's July references 12.7 → 8.9 and 12.9 → 10.6 (parquet trips missing); 114 flagged stop keys named; coverage about a point lower; Tue to Thu pool holds on 8 and 66, route 65's spring Thursday strains ADR-021 |
| `2026-12-29-raw-ping-view-qa.md` | `kind:qa source:mansueto source:archive stage:view topic:qa-table` | The raw-ping view built on 821 service days, 2024-07-08 to 2026-10-27 (42,780,105 arrivals, 177 unreported sections; fetch 5 min, build 14). Checks 1 to 5 and the thinned-archive bar hold (-0.07 to +0.01 min), so route waits can be published with the extrapolation flag; check 6 reads +0.17 to +0.34 min, the parquets holding 3.2% more arrivals, two thirds beyond a trip's pings |
| `2026-12-27-raw-ping-view-prototype.md` | `kind:measurement source:mansueto source:archive stage:impute stage:view` | Prototype of the raw-ping view on 821 days. Extrapolating trip ends up to 300 s at the run's own pace brings end-stop waits from 3 to 5 min off to 0.1 (median, against 30 s archive pings). ADR-023's check 6 stays at 0.17 to 0.34 min, because the parquets hold 3.2% more arrivals, two thirds of them before a trip's first ping or after its last (reported without a bar, ADR-026). Ping-free stretches crossed by 40 runs find the unreported sections |
| `2026-12-27-pattern-stop-tables-qa.md` | `kind:qa source:gtfs stage:clean topic:pattern-catalog topic:qa-table` | `cta.gtfs` builds the committed dated stop table of routes 8, 65 and 66 from 28 versions (16,406 rows, 284 periods, 48 pids) in 65 s and checks 8,679,723 raw fixes on 821 days in 203 s; every number equals the prototype's. New `/qa` case `gtfs_routes8_65_66` |
| `2026-12-26-gtfs-pattern-stop-tables.md` | `kind:measurement source:gtfs source:mansueto source:archive topic:pattern-catalog topic:calendar` | All 31 GTFS versions since July 2024 (28 in force) give one stop list per pid and day for 48 pids of routes 8, 65 and 66, and a list for every raw ping under a regular pid (8,679,723 fixes, 821 days), if the day starts at 04:00. The 22 versions read before miss a change in July 2024. Route 8's schedule returned to Halsted on 2026-12-20, its buses on the afternoon of 2026-12-24 |
| `2026-12-25-mansueto-raw-vs-parquet.md` | `kind:measurement source:mansueto source:bustracker stage:impute topic:metrics topic:calendar` | The parquets hold no trip the raw pings lack (0 of 13,691 runs on 20 days; day counts 0.99 to 1.03 over 750 days outside the faults). The two faults are missing and merged trips; route 65's covers Sundays from 2026-06-07. Our raw imputation matches Mansueto inside each trip's pings and lacks the 9% to 11% of arrivals outside them, so raw waits read long at the ends. Live `getpatterns` now serves route 8 back on Halsted |
| `2026-12-25-route-65-missing-trips-and-before-during.md` | `kind:measurement source:mansueto source:archive source:gtfs stage:view topic:metrics topic:calendar` | Route 65's recurring hour-long gaps are trips missing from Mansueto's parquets (19 to 21 of about 125 a day from 2026-06-08); the raw pings show them running. On complete data, spring 2026 waits are 1.3 (E) and 1.8 (W) min longer than spring 2025, after a 17% schedule cut. Thinning the archive to 5-minute pings barely moves the first-stop penalty |
| `2026-12-24-routes-8-65-66-wait-profiles.md` | `kind:measurement source:mansueto stage:view topic:metrics` | Waits by hour and by stop on routes 8, 65 and 66 (Mansueto, Tue to Thu). Route 66 westbound at 17:00: 2.2 min if evenly spaced, 5.2 actual, no better than midday. Waits grow along the route through bunching (66 W penalty 41% to 84%). Year apart, route 8 waits fell 0.3 to 0.9 min and route 66's moved 0.3 or less; the closed blocks have no comparable stops |
| `2026-12-22-pooled-wait-cells-qa.md` | `kind:qa source:mansueto stage:view topic:qa-table topic:metrics` | `cta.waits.pool_cells` on the two routes 8, 65, 66 fixture days (2025-10-14 standing in as `Wed`): 15,095 member cells → 7,769 pool cells, 443 missing a member, equal to the pool computed whole; 0.5 s on the fixture, about 3 s on 2.6M synthetic histogram rows. New `/qa` case `waits_pool_routes8_65_66`; on routes 8 and 66, 2026-03-23 to 07-27, it reproduces the 2026-12-11 note (8,006 pools, 169 incomplete) in 0.8 s |
| `2026-12-11-pooled-wait-cells.md` | `kind:measurement source:mansueto stage:view topic:metrics` | A Tue to Thu pool of the stored Tue, Wed and Thu wait cells (routes 8 and 66, 2026-03-23 to 07-27, all hours, 8,006 cells), with three centered sums per cell (Σ(M_d − R x_d)², Σx_d², Σx_d(M_d − R x_d)), equals the pool computed from headway pieces in `n_days`, means, shares and the ADR-018 interval (within 2e-12 s); quantiles from the pooled 60 s histogram land within 6.24 s in daytime, one bin at any hour. The sums do not pool across stops or hours. Evidence of ADR-021 (proposed) point 1 |
| `2026-12-09-mansueto-route-8-saturday-trips.md` | `kind:measurement source:mansueto topic:calendar topic:metrics` | Mansueto's route 8 parquets (pids 9368, 9376) hold about 110 Saturday trips from 2025-12-27 to the data edge (monthly averages 108 to 118) against about 180 before; the raw positions of 2026-03-14 hold 188 runs on the same pids, so the buses ran. The missing trips start 12:00 to 20:59 (19 in the parquet against 89 raw). Sundays, weekdays and routes 65 and 66 do not move. Route 8 Saturday waits in that range read 15 to 18 min |
| `2026-12-08-routes-8-65-66-waits.md` | `kind:measurement source:mansueto stage:view topic:metrics` | First read of the rebuilt view through `scripts/route_waits.py`: 1,294,336 of 3,631,433 raw-CSV rows `primary_source_absent` (estimate ~1.3M); the first results' wait tables reproduced within 0.06 min at all 6 reference stops and 8 year-apart rows; Monday the shortest weekday wait on routes 8 and 66 (Mon below Tue to Thu at 91% to 100% of stops), Tue–Wed as alike as the odd/even floor, the Monday pairs with Wed and Thu and the Friday pairs flagged at 7% to 21% against a floor of 3% to 7%, the even-spacing wait flat; interval coverage 92.5% to 96.0% daytime and 86.7% to 92.2% at the edges on routes 8 and 66; Tue to Thu's true spread 0% to 3.9% against one weekday's noise of 4.9% to 6.2%, the evidence of ADR-021 (proposed) |
| `2026-12-07-wait-time-fixture-qa.md` | `kind:qa source:mansueto stage:view topic:qa-table topic:metrics` | `cta.waits` on the routes 8, 65, 66 fixture day: 57,917 arrivals, 47,631 kept (route 65's 9,650 `run_list_incomplete`, 636 `last_stop_arrival`), 47,059 headways (214 `service_break`), 4 zero-length headways without rider time; `525` east daytime mean wait 295.4 s against 182.3 s even-spacing. Cells match a per-headway reference within 1e-5 s; 2.9M arrivals take about 18 s. New `/qa` case `waits_2025_12_02_routes8_65_66` |
| `2026-12-07-cta-holiday-observance.md` | `kind:measurement source:mansueto topic:calendar` | CTA runs holiday service on a weekend holiday's observed weekday: Friday 2026-07-03 at Sunday level and Saturday 2026-07-04 at Saturday level on routes 8, 65 and 66, as CTA's 2026-07-02 release planned; Mondays 2022-12-26 and 2023-01-02 at Sunday level in the morning on routes 8 and 65 (66 does not decide). Rows per day of two Mansueto patterns per route, `bus_stop_time` range-read. A Saturday Christmas or New Year's Day is unmeasured |
| `2026-12-05-route-65-interval-edge-hours.md` | `kind:measurement source:mansueto topic:metrics topic:thresholds` | The day-level wait interval covers the 15-day value in 84% of draws at 3 or 4 days and 90% at 8 over 00:00 to 05:59 and 20:00 to 23:59, against 90% and 96% in daytime; an effective day count in the t-quantile changes that by 0.2 points at most, so the formula stays and coverage is stated by hour range |
| `2026-12-05-mansueto-midnight-duplicate-trips.md` | `kind:measurement source:mansueto stage:clean topic:dedup topic:calendar` | Some trips that cross midnight are in the Mansueto parquets twice, under run ids that differ only in the trailing date: 26 and 23 trips on the routes 8, 65, 66 fixture days (2.0% and 1.8% of rows), 0.54% of route 65's runs over 92 days, same vehicle and pattern, minutes apart at the same stops; the adapter keeps both. 810 of 847 and 876 of 913 consecutive same-vehicle arrivals at a stop are these |
| `2026-12-03-transit-almanac-lead-in-join-scan.md` | `kind:measurement source:archive source:gtfs stage:view topic:identifiers topic:metrics` | Network scan of 2026-11-13: 1,114 runs on 23 routes miss the (route, pid, first departure) key because the timetable's first stop is past the pattern start, so Bus Tracker's `sched_start_sec` is 9 to 176 s earlier. Transit Almanac's fallback rejects lead-ins under 90 m and some longer ones; its exports confirm 497 dropped trips on 12 routes, about 530 network-wide, and routes 82, 3, 56 and 24 read about half observed though 93% to 99% ran. 6.6% of current trips have a lead-in |
| `2026-12-03-transit-almanac-routes-8-65-run.md` | `kind:measurement source:archive source:gtfs stage:view topic:metrics topic:identifiers` | Transit Almanac on routes 8 and 65, weekdays 2026-11-09 to 11-13 (their derived figures): route 8 9.2 mph, 55% on time, excess wait 1.8 min, 227 of 257 trips a day; route 65 9.4 mph, peak −15% on midday, 60% on time, 1.8 min, 190 of 204. Scheduled counts equal the timetable on both. Route 65 joins cleanly; route 8's short northbound pids 10949 and 10954 start 97 to 99 s before the timetable's first departure and are not matched (15 trips a day), so route 8 northbound reads 82% observed and its peak gap shares (up to 48%) are inflated |
| `2026-12-03-transit-almanac-route-66-run.md` | `kind:measurement source:archive source:gtfs stage:view topic:metrics` | Transit Almanac run headless on route 66, weekdays 2026-11-09 to 11-13 (their derived figures): 8.4 mph against 8.8 scheduled, peak −7% on midday, 48% on time (39% early), excess wait 1.9 min, median run 69 min, 394 of 449 scheduled trips a day observed; main patterns 6665 and 6662. Its scheduled counts equal CTA's timetable; on 2026-11-13 its primary join rule matches 401 of 402 archive runs, so the unobserved 12% is missing from the archive. CSV exports are in metres and seconds whatever the header says |
| `2026-12-03-transit-almanac-cta-schedule-mirror.md` | `kind:measurement source:gtfs stage:fetch topic:identifiers topic:network` | The deployed Transit Almanac app reads CTA positions from the Transit Alerts archive and the timetable from its mirror `data.transitalmanac.app/compat/v1/schedules/base64url=<feed>/_feed_digest=<digest>/<table>.parquet`: eight GTFS tables per version, two CTA versions (2026-09-11 and 2026-10-29), the Transit.land versions `5e71fa8f…` and `64cb6b84…`. The newer one equals CTA's zip value for value (blank stored as `''`). pid = `shape_id % 100,000` holds for every fixture pid on 15 routes. Its own realtime archive (22 agencies) has no CTA. Its Cloudflare 403s Python's default agent and paths the app does not request |
| `2026-12-03-archive-bracket-cap-arrival-holes.md` | `kind:measurement source:archive stage:impute topic:thresholds topic:metrics` | On the 2026-10-29 fixture, the 180 s `MAX_BRACKET_GAP_S` (a speed rule) leaves 1,144 arrival holes in 149 runs, against 797 in 66 at 300 s. Random-arrival waits rise at 118 of 1,296 stops: median 0, mean +0.5%, up to +31% at route 4 Northbound on Cottage Grove, 111th to 108th, where buses moved about 4,750 ft in about 192 s. A third of the 180 to 300 s pairs are stand-stills. Not acted on (Rule 2) |
| `2026-12-03-gtfsrt-dashboard-review.md` | `kind:measurement source:archive source:gtfs stage:impute topic:metrics` | MisterClean/gtfsrt-dashboard (Transit Almanac, MIT, the scorecard's browser-only successor) reads this archive's v2 manifest and joins CTA bus runs to GTFS trips on (`sched_start_date`, `sched_start_sec`, pid = last five digits of `shape_id`), read at commit `a38e82b`. It map-matches to GTFS shapes instead of using `pdist`, counts departures 25 m past the stop with a 300 s bracket, and computes excess wait with headway exclusions and a 20/100-event sample rule. CTA is a day old there and not in its validation. The manifest's `known_gaps` hold 24.6 h of "Reduced polling" on 2026-11-04/05, which `cta.archive.fix_pairs` would drop whole |
| `2026-12-01-route-65-wait-uncertainty.md` | `kind:measurement source:mansueto topic:metrics topic:thresholds` | Route 65 day-of-week wait cells from July 2026 hold 3 or 4 days: daytime half-widths 0.9 to 3.0 min on weekdays; the day-level t interval covers the 15-day value in 90% (3 or 4 days) to 96% (8) of subsets, but only 70% to 79% among cells a 25% width rule keeps; Mon to Thu means move by month (east 10.9, 12.0, 12.7); 12% to 14% of rider time is in gaps over 45 min; `floor("h")` raises on the fall-back hour |
| `2026-11-29-duckdb-timestamp-units.md` | `kind:measurement stage:view topic:timezone` | On DuckDB 2.0.1, `.df()` returns a `timestamp[ns, tz=UTC]` parquet column (the view's unit) naive, UTC clock time, in any session zone; `timestamp[us, tz=UTC]` comes back tz-aware in the session zone; a scan over both takes the first file's type unless `union_by_name=true`. `pd.to_datetime(col, utc=True)` fixes the zone in every case. Sharpens the gotcha "DuckDB returns tz-aware view timestamps as naive" |
| `2026-11-28-routes-8-65-66-stop-validity-qa.md` | `kind:qa source:mansueto stage:view topic:qa-table topic:pattern-catalog` | Windows applied to the full Mansueto history of routes 8, 65, 66: 1,850,766 of 71,524,187 rows leave (`stop_before_valid_from` 1,840,371, `stop_not_served` 10,289, `run_unobserved` 108 rows), none on route 65; the unwindowed build reproduces the 2026-11-15 QA; the review's date moves change 2,760 arrivals, its added windows and interval 134,918 |
| `2026-11-28-intersection-centre-and-drop.md` | `kind:measurement source:mansueto source:gtfs topic:pattern-catalog topic:calendar` | From the centre of Halsted, Grand & Milwaukee, route 8 northbound's first detour shows no stop at the intersection (no 50 ft stretch within 100 ft over 3 s, against 14 to 27 s at a stop). Dropping unobserved arrivals (ADR-015) adds one run, since every stop the pings skipped is already windowed. Mansueto's arrivals past a detour follow the bus (within 11 s of GPS on 2025-10-14) |
| `2026-11-27-corner-map-and-unreported-days.md` | `kind:measurement source:mansueto source:gtfs topic:pattern-catalog topic:calendar` | Map of Halsted, Grand & Milwaukee: route 8 northbound's first detour shows no dwell at the corner (largest 50 ft stretch 5 s, against 14 s at the old far-side stop `15274` and 27 s at today's `15341`); the old route's 40 s pile-up south of Grand is the signal queue. The unreported periods (route 8 2025-08-04 to 08-16 and 11-07 to 11-22, route 66 west 10-31 to 11-22) hold on every day |
| `2026-11-23-longest-pdist-dating.md` | `kind:measurement source:bustracker source:mansueto topic:calendar topic:pattern-catalog` | On the 2025 changeover days Bus Tracker measured 99 to 100% of pings along the path driven; one trip set each committed date that differs from driving (a final ping at a shared terminal on the new pattern, owl trips of the previous service day, one evening trip on the old pattern). Corrects the review note and ADR-014's context |
| `2026-11-23-stop-validity-review-driving-and-corners.md` | `kind:measurement source:mansueto source:gtfs topic:pattern-catalog topic:calendar` | By ping positions the buses changed route on the schedule's date in all seven 2025 changes; the committed dates (each calendar day's longest `pdist`) were a day early on 6662 and one to two days late on 6665 and 9368 (mechanism corrected in `2026-11-23-longest-pdist-dating.md`). Bus Tracker did not report buses on the closed section for 13 to 23 days before three changes. Orleans & Chicago (24 s at the corner = the signal control's 23 to 28 s) and Wells & Chicago (5 to 8 s, against 42 s with the stop) were not served before their detours; `15341` on 9376 likely not served in the first detour (weaker) |
| `2026-11-22-gtfs-history-routes-8-66.md` | `kind:measurement source:gtfs source:bustracker topic:pattern-catalog topic:identifiers` | 22 archived CTA GTFS versions (every day 2024-07-08 to 2026-12-31) are a dated `getpatterns`: stop distances equal `pdist` (0 ft today; mid-2024 within 94 ft of 2024-07-16 pings), pid is `shape_id % 100,000`. Schedule geometry changes fall on Sunday generation starts, 0 to 2 days from the ping dates. Of the 38 stop windows, 12 agree, 18 differ by 1 to 2 days, 5 are id changes at a served corner, 3 have a period with no stop at the corner (Orleans & Chicago, Wells & Chicago, `15341` on 9376) |
| `2026-11-21-mansueto-next-day-run-ids.md` | `kind:measurement source:mansueto stage:clean topic:identifiers topic:calendar` | 2.02% of Mansueto runs (20,185 of 997,563 on routes 8, 65, 66) carry the next day's date in `unique_trip_vehicle_day`, 97.9% of them starting at or after 22:00, so `clean_trips` puts them in the next service day; the route 3 fixture day (the last before the freeze) has none. The fixture builder now excuses them by name |
| `2026-11-21-gtfs-history-access.md` | `kind:measurement source:gtfs source:bustracker topic:identifiers topic:network` | CTA GTFS joins Bus Tracker one to one on routes 8, 65, 66: `stop_id` is `stpid`, `shape_id` minus 68,200,000 is `pid` (24 listed pids plus 29292); the current feed carries the 2025 detours. Transit.land lists 184 past versions but an Explorer key cannot download them (Hobbyist/Academic requested); the Wayback Machine resets connections from the cloud environment |
| `2026-11-21-stop-validity-windows.md` | `kind:qa source:mansueto stage:clean topic:pattern-catalog topic:thresholds` | Stop validity windows for routes 8 and 66: 29 of 38 detour stops get a window (6662 8 from 2025-09-27; 6665 6 from 2025-09-28 and 4 from 2025-11-24; 9368 6 from 2025-11-25; 9376 5 from 2025-11-23). Served and unserved distances split between 214 and 486 ft; threshold 100 m. Wells & Chicago, at a corner of the old route, reads as served |
| `2026-11-20-routes-8-65-66-view-rebuild.md` | `kind:qa source:mansueto stage:view topic:qa-table topic:metrics` | Run-level view for routes 8, 65 and 66 rebuilt from public inputs: QA equal to 2026-11-15 in every figure (71,524,187 and 3,631,433 rows); the first-results table equal run for run from the view (845,785 runs). Bus Tracker API back the same day |
| `2026-11-20-routes-8-65-66-first-results.md` | `kind:measurement source:mansueto stage:figure topic:metrics topic:pattern-catalog` | First results, Mon to Thu daytime, before → during the closures: route 8 south 12.8 → 20.7 min (p95 18.4 → 39.3), 66 east 15.1 → 21.1, 66 west 14.3 → 19.2, 65 up 1.0 to 1.5; peak hours carry it (8 south at 16:00 14.2 → 30.8). Random-arrival waits at the reference stops unchanged a year apart; bunching adds 38% to 78%; route 65 has recurring hour-long weekday gaps in July 2026. Bus Tracker API down that day |
| `2026-11-20-archive-retention.md` | `kind:measurement source:archive stage:fetch topic:calendar topic:fixtures` | The archive keeps every published day (52 of 52 bus days, 2026-09-28 to 2026-11-18, 766.1 MB). Days and manifests are immutable ("published days never change"; corrections get new paths, old ones stay). The v1 `.ndjson.gz` files "will be removed later", so the committed v1 fixture cannot be rebuilt from its source. The risk is the unofficial project stopping, not pruning |
| `2026-11-15-routes-8-65-66-run-level-qa.md` | `kind:qa source:mansueto stage:view topic:qa-table topic:pattern-catalog` | Routes 8, 65, 66 run-level view: 71,524,187 Mansueto rows (997,561 runs) and 3,631,433 raw-CSV rows (55,154 runs, 71 days), QA equal to the EDA; retired pids are 5% to 7.5% of route 65's rows every month to 2026-05; on 2026-10-11 a third to a half of each route ran under temporary pids; route 65 also runs under 6653, 29292 and 28316 |
| `2026-11-13-routes-8-65-66-eda.md` | `kind:measurement source:mansueto source:archive source:bustracker topic:pattern-catalog` | Routes 8, 65, 66: 24 of 49 listed pids usable (25 retired, 8 return 404), 95.6% of rows survive cleaning; the 2025 Chicago/Halsted detours kept their pids (geometry changed 2025-08-17, 2025-09-27 and late November 2025), Mansueto's stop lists switch on 2024-09-03; the archive is now a v2 manifest with parquet day files |
| `2026-10-02-michigan-ave-corridor-stops.md` | `kind:measurement source:bustracker stage:clean topic:pattern-catalog` | Migrated from the vault: how the 40-stop corridor snapshot was built (name and latitude filter, 51 stops, 11 excluded by id), the exclusion list the JSON does not hold, the stale `roosevelt_stpids` |
| `2026-10-02-michigan-ave-corridor-scope.md` | `kind:measurement source:bustracker source:mansueto topic:thresholds topic:pattern-catalog` | Migrated from the vault: Michigan Ave baseline scope (Roosevelt to Delaware, anchor stops, 19 candidate routes, 45 patterns kept at a 5-minute median) and what ADR-010 changed |
| `2026-10-02-michigan-ave-6402-pattern-trim.md` | `kind:measurement source:bustracker source:mansueto topic:pattern-catalog topic:fixtures` | Migrated from the vault: four stops after Hubbard hand-removed from the cached pattern of PID 6402 (148 SB), median 7.37 min on 479 trips; the trim is local only and the committed fixture is untrimmed |
| `2026-09-24-dlsd-rush-hour-min-sample.md` | `kind:measurement source:mansueto stage:figure topic:thresholds` | Migrated from the vault: evidence for the 30-run Mon to Thu gate on DLSD rush plots (weekday median 62 runs per cell, Friday 12) and how each day slice uses the one gate |
| `2026-09-24-dlsd-rush-express-routes.md` | `kind:measurement source:bustracker stage:figure topic:pattern-catalog` | Migrated from the vault: DLSD entry and exit stops for routes 134, 135, 136, 143, 148 (11 PIDs), the expected geography, and the 13x against 14x comparison panes |
| `2026-09-23-dlsd-segment-boundaries-146-147.md` | `kind:measurement source:bustracker stage:clean topic:thresholds topic:pattern-catalog` | Migrated from the vault: the DLSD segment is the one pattern hop over 10,000 ft; entry and exit stops for routes 146 and 147 (18 PIDs); PID 839 has no DLSD hop |
| `2026-08-10-mansueto-freshness-probe.md` | `kind:measurement source:mansueto stage:fetch topic:calendar` | Migrated from the vault: HEAD walk of the raw day files on 2026-08-10 (2026-07-27 present, 2026-07-28 missing), the earliest sighting of the stall; other freshness signals |
| `2026-10-02-michigan-ave-legacy-segment-view-check.md` | `kind:qa source:mansueto stage:view topic:qa-table` | Migrated from the vault: what the deprecated `build_michigan_segment_view` does and its 2026-10-03 check (461,215 rows, 37,651 trips, 43 of 45 PIDs, 137 backwards trips); corrects 14130/14132 to route 157 |
| `2026-09-23-mansueto-imputation-method.md` | `kind:measurement source:mansueto stage:impute topic:thresholds` | Migrated from the vault: Mansueto interpolates stop times linearly in distance between ~5-minute pings, extrapolates trip ends, clamps `speed_mph` to [1, 115] and fills; the DLSD `analysis_ok` filter |
| `2026-09-23-bustracker-api-endpoints.md` | `kind:measurement source:bustracker stage:fetch topic:budget topic:pattern-catalog` | Migrated from the vault: `getpatterns` and `getstops` response shapes, the 10,000-a-day cap and how `cta.bustracker` rations it, the batch that fails on one unknown pid |
| `2026-08-10-mansueto-parquet-column-mapping.md` | `kind:measurement source:mansueto stage:view topic:identifiers` | Migrated from the vault: Mansueto column to ADR-003 column mapping verified on PID 6662 (11 columns, 0 null or duplicate trip keys), query-to-view mapping, the stop-level row shape |
| `2026-11-10-mansueto-raw-day-profile.md` | `kind:measurement source:mansueto source:archive stage:impute topic:thresholds` | Raw CSV day 2026-10-22 through the archive pair and imputation stages: 420 s keeps 98.3% of pairs (180 s keeps 190 of 21,834), `tmstmp` truncated about 46 s early, route 47 has no `origtatripno`, calendar-day files split midnight runs, day files exist back to 2022-05-19 |
| `2026-11-06-mansueto-raw-positions.md` | `kind:measurement source:mansueto source:archive stage:fetch topic:calendar` | Raw 5-minute position CSVs on the Mansueto bucket cover 2026-08-13 to 2026-10-27 (71 days, 25 overlapping the archive), nothing since; parquets still frozen; schema and one-day profile |
| `2026-11-05-model-routing.md` | `kind:owner-note topic:process` | Which model and effort runs `/spec`, `/implement` and the clerical skills, and where that is enforced; why specs have no line cap (13 done specs, 10 over 120 lines) |
| `2026-11-04-mansueto-data-edge.md` | `kind:measurement source:mansueto topic:calendar topic:timezone` | Every Mansueto parquet ends 2026-07-28; `bus_stop_time` is naive Chicago wall time; row groups are not time-ordered; corrects the kept-pids window to 2026-06-28..07-28 |
| `2026-11-04-mansueto-adapter-qa.md` | `kind:qa source:mansueto stage:clean stage:view topic:qa-table` | Self-consistency on PID 6410 (ratio 1.0000), QA tables on both fixtures, data facts that corrected the spec, dense stop index |
| `2026-11-03-archive-imputation-prototype.md` | `kind:measurement source:archive stage:impute topic:thresholds` | One-day stop-imputation prototype on the Michigan corridor: the evidence behind ADR-004 and the archive spec's thresholds |
| `2026-11-03-archive-adapter-qa.md` | `kind:qa source:archive stage:impute topic:qa-table topic:calendar` | Fixture, QA table for 2026-10-29, conventions the code fixes (one reason per row, known gaps flag days), validation against Mansueto |

## Gotchas

Each entry: symptom, cause, fix, and where the fix lives. An entry is a fact an agent would otherwise
rediscover the hard way. When a gotcha becomes a code guarantee, keep the entry and point at the guard.

### Archive returns HTTP 403 to Python's default User-Agent
Tags: `kind:gotcha source:archive stage:fetch topic:network`
- Symptom: `urllib` gets 403 from `data.chicagotransitalerts.app`; `curl` works.
- Cause: Cloudflare rejects the default `Python-urllib` User-Agent.
- Fix: fetch with `curl` as `cta.archive.run_curl` does, or set `cta.archive.CURL_USER_AGENT`. Verify every file's SHA-256 against `index.json` before ingesting (`cta.archive.verify_day_file`). CloudFront (Mansueto) accepts the default agent but `cta.mansueto.USER_AGENT` names the client anyway.

### Mansueto `bus_stop_time` is naive Chicago wall time, not UTC
Tags: `kind:gotcha source:mansueto stage:clean topic:timezone`
- Symptom: trips appear six hours off, or a few rows refuse to localize in early November.
- Cause: the column is `timestamp[ns]` without a zone and holds America/Chicago wall time (clock-hour profile in `docs/2026-11-04-mansueto-data-edge.md`). The fall-back hour is ambiguous.
- Fix: `cta.mansueto.to_utc` localizes with `MANSUETO_TZ`; ambiguous rows are dropped and counted as `dst_ambiguous_time` in the `read` stage. Never compare it with archive `vehicle_ts` before conversion.

### Mansueto row groups are not time-ordered
Tags: `kind:gotcha source:mansueto stage:fetch`
- Symptom: a date-range read of `trips_<pid>_full.parquet` is as slow as a full read.
- Cause: the last row group spans 2022 to 2026, so row-group statistics cannot skip I/O.
- Fix: read the whole file once into DuckDB (`cta.mansueto.read_trips`) and filter there; cache locally with `fetch_parquet`, which writes `trips_<pid>_full.meta.json` with the footer `data_edge`.

### Identifiers arrive as `6410.0`
Tags: `kind:gotcha topic:identifiers source:mansueto source:bustracker`
- Symptom: a join on `pid` or `stpid` silently matches nothing.
- Cause: legacy code cast `pid` through float; some catalog and notebook paths still produce `"6410.0"`.
- Fix: identifiers are strings everywhere (CLAUDE.md conventions); coerce through `cta.mansueto._id_str` at the boundary. `pids_for_route("3", …)` is an exact string match, so `"3"` does not match `"30"`.

### `rt_to_pid.csv` is stale and incomplete
Tags: `kind:gotcha source:mansueto topic:pattern-catalog`
- Symptom: a route has no Mansueto PIDs, or a listed PID returns 404.
- Cause: the catalog was last modified 2025-01-16 and is not a list of published files. Two different failures: a route with no rows at all, so there is no pid and no URL to probe (route 10, seen 2026-10-02, no `10.0` variant either); and a listed pid whose parquet returns 404 (route 65 PIDs 7906 and 7907, seen 2026-09-21, while 7905, 3213 and 6652 of the same route return 200; route 66 has six such pids and route 70 two, `docs/2026-11-13-routes-8-65-66-eda.md`). Also patterns added after January 2025 (route 6 PID 7107, route 4 PIDs 28326–28329, route 147 PID 839) are missing, and so are temporary pids (route 70 ran under 502149 to 502151 on 2026-09-28 and under its listed pids a month later). A listed pid can also be retired: getpatterns serves 24 of the 49 pids listed for routes 8, 65 and 66.
- Fix: check `cta.mansueto.parquet_http_status(pid)` before planning on a PID, union only over pids that answer 200 or are cached locally, and log each skipped pid with its route and status instead of failing the run; discover current PIDs from the archive or Bus Tracker `getpatterns`; record archive-only routes in the TODO item (Michigan Ave "Route 10" item).

### Mansueto imputed history stops at 2026-07-28 and never overlaps the archive
Tags: `kind:gotcha source:mansueto source:archive topic:calendar`
- Symptom: a cross-source comparison finds no common service day.
- Cause: the per-pattern parquets have been frozen since 2026-07-28 (`MANSUETO_DATA_EDGE`, ADR-007) and the archive starts 2026-09-28. The same bucket's raw 5-minute position CSVs (`full_day_data/`) do continue, 2026-08-13 to 2026-10-27 with gaps (`docs/2026-11-06-mansueto-raw-positions.md`), but they are positions, not imputed arrivals, read through our own imputation by `cta.mansueto_raw` (`source='mansueto_raw'`, ADR-009); 2026-07-28 to 2026-08-12 is covered by nothing.
- Fix: same-source self-consistency is the adapter gate (`MAX_SELF_CONSISTENCY_DEVIATION`); the cross-source test stays skipped until `cta.mansueto.data_edge` moves. Each source's declared window is `cta.calendar.source_coverage()` (`coverage_days` gives the per-day spine; `calendar_flag(..., source=)` marks rows `coverage_gap`), and `cta.calendar.source_freshness` reads the download metadata and says `moved` when a frozen source passed its edge. Re-measure before assuming the edge changed; the constants change only through Rule 2.

### The kept-PIDs "30-day" medians are a midsummer window
Tags: `kind:gotcha source:mansueto stage:view topic:calendar`
- Symptom: a validation against `notebooks/michigan_ave_kept_pids.json` compares October to July.
- Cause: `scripts/cache_dlsd_parquets.py` keeps the 30 days before `max(bus_stop_time)`, so the window is 2026-06-28 to 2026-07-28, not the cache date.
- Fix: say which window a median comes from; ADR-006's 20% tolerance accounts for the season gap.

### `bracket_gap_s` NaN means unknown, not zero
Tags: `kind:gotcha stage:view source:mansueto topic:thresholds`
- Symptom: a gap filter keeps or drops every Mansueto row.
- Cause: Mansueto publishes no ping times, so `cta.views.run_level_from_mansueto` fills `bracket_gap_s` with NaN; the archive fills it from real fix pairs.
- Fix: filters on `bracket_gap_s` must treat NaN as "not assessable" (pass through, count separately), never as 0. In source `mansueto_raw` from `run_level_from_raw_service_days`, NaN means something else: an arrival extrapolated past the run's first or last ping (ADR-025 point 3); read it with `cta.views.is_extrapolated`, which is False on every parquet row.

### Mansueto raw `tmstmp` is truncated to the minute
Tags: `kind:gotcha source:mansueto stage:impute topic:timezone`
- Symptom: raw-CSV arrivals run about 46 s ahead of archive arrivals for the same bus.
- Cause: `full_day_data/*.csv` `tmstmp` is `YYYYMMDD HH:MM` Chicago wall time with the seconds cut off, not rounded: 10,145 of 10,933 fixes matched to the archive on 2026-10-22 were 0 to 60 s early, mean 46 s (`docs/2026-11-10-mansueto-raw-day-profile.md`).
- Fix: not corrected, by owner decision (`specs/mansueto-raw-adapter.md`, Method 8). Travel times and headways within the source are unaffected; compare absolute times with the archive knowing the bias.

### Mansueto raw `origtatripno` can be null
Tags: `kind:gotcha source:mansueto stage:clean topic:identifiers`
- Symptom: a route almost vanishes from one raw-CSV day, counted as `null_run_key_or_pdist`.
- Cause: on 2026-10-22, route 47's six patterns 502450 to 502455 had no `origtatripno` (3,265 of the route's 3,295 rows); none were null on 2026-09-15. The ADR-009 run key needs it. `tatripid` is never null but coarser (16,380 against 18,286 run keys), so it cannot replace it.
- Fix: rows are dropped and counted (`specs/mansueto-raw-adapter.md`); check the QA table per day before relying on a route.

### Mansueto raw day files are calendar days, not service days
Tags: `kind:gotcha source:mansueto stage:view topic:calendar`
- Symptom: late-night runs are cut in two, or a post-midnight trip carries the next day's date.
- Cause: each `full_day_data/YYYY-MM-DD.csv` holds local 00:00 to 23:55 and has no scheduled start, so the run key's `data_date` is the calendar date. On 2026-10-22, 23 of 1,559 Michigan runs started by 00:05 and 31 ended after 23:50; route 66 had 4.6% of its fixes before 04:00.
- Fix: for routes 8, 65 and 66, `cta.views.run_level_from_raw_service_days` stitches each day's file with the next one's into whole service days (04:00 to 04:00, run key vehicle, pid, trip and service day; ADR-025, `specs/raw-ping-view.md`). A file can also hold a few rows dated the evening before (4 on 2026-10-22): each bus's 23:59 poll, in no other file, not stale rows (`docs/2026-12-27-raw-ping-view-prototype.md`); that view keeps them. The Michigan adapter (`run_level_from_mansueto_raw`, `specs/mansueto-raw-adapter.md` Method 8) still cuts at midnight and drops them as `other_data_date`.

### Mansueto run ids date some late-evening runs to the next day
Tags: `kind:gotcha source:mansueto stage:clean topic:calendar`
- Symptom: in the Mansueto view a run that starts at 23:10 on a Thursday has `service_date` Friday; or a day cut's check that the run id's date is the Chicago date of the earliest row finds about 2% of runs failing.
- Cause: the date at the end of `unique_trip_vehicle_day` is the next day for 2.02% of runs, 97.9% of them starting at or after 22:00 (a quarter of all runs starting that late), and `cta.mansueto.clean_trips` takes `service_date` from it. The last day before the freeze has none, because no run is dated 2026-07-28 (`docs/2026-11-21-mansueto-next-day-run-ids.md`).
- Fix: the fixture builder excuses them by name (`LATE_EVENING_HOUR`, `late_evening_next_day` in the manifest). Day-type slices, holidays and windows still take the run id's date for them; whether `service_date` should follow the earliest row instead is the Phase 1 Later item "Service date of late-evening Mansueto runs".

### Mansueto imputed times can run backwards along a pattern
Tags: `kind:gotcha source:mansueto stage:clean topic:qa-table`
- Symptom: a trip's `bus_stop_time` decreases between consecutive stops.
- Cause: stop times are imputed from ~5-minute pings, so sequence order and time order disagree on short gaps.
- Fix: `cta.mansueto.clean_trips` drops and counts them as `nonmonotone_time` in the `order` stage (0 on the route 3 fixture day). Against pattern order the archive cannot produce them, because arrivals interpolate along monotone `pdist`. Against the Michigan latitude sequence it can, when a pattern's stop order differs from latitude order: route 4 NB PID 25899 loops off Michigan (north to Randolph, east on Randolph, north on Columbus, west on Wacker, back south on Michigan), so it serves Lake/Randolph after South Water, 2 trips on the 2026-10-29 fixture day; the hop into that loop is dropped as `detour_hop` (`specs/michigan-segment-from-view.md`).

### Mansueto `speed_mph` is a ping-interval speed
Tags: `kind:gotcha source:mansueto stage:view topic:thresholds`
- Symptom: Mansueto speeds look faster and smoother than imputed stop-to-stop speeds.
- Cause: it is the speed over the ~5-minute ping interval that encloses the stop, not between stops. Values outside [1, 115] mph are blanked and forward- and back-filled upstream, so a speed can belong to a neighbouring interval (`docs/2026-09-23-mansueto-imputation-method.md`).
- Fix: CLAUDE.md rule 6: never compare it with imputed speeds. Corridor speed is defined on segments between consecutive corridor stops, from run-level arrivals and getpatterns `pdist` (ADR-010, `specs/michigan-segment-from-view.md`); until that lands, the legacy segment view and `notebooks/michigan_ave_speed_plots.ipynb` still plot this ping-interval speed.

### GTFS `arrival_time` runs past 24:00
Tags: `kind:gotcha source:gtfs stage:clean topic:calendar`
- Symptom: schedule rows after midnight fail to parse as clock times, or land on the wrong service day.
- Cause: GTFS stop times are offsets from the service day, so post-midnight trips carry `24:xx` and `25:xx`. Mansueto's pipeline handled only `24:xx` and then filtered to 6am to 8pm (their issue 21).
- Fix: `cta.gtfs` reads GTFS but no times (`read_version` takes stops and distances only); any reader of `stop_times` times must build the stop time as service date plus a seconds offset, never a clock-time parse.

### Holidays and archive outages are flags, not drops
Tags: `kind:gotcha source:archive stage:clean topic:calendar`
- Symptom: a holiday or an outage day is filtered inline in a notebook.
- Cause: the six Sunday-schedule holidays and the archive `known_gaps` windows are easy to hard-code.
- Source of the list: CTA's schedules page, `https://www.transitchicago.com/schedules/`, quoted by the owner on 2026-11-13: "Sunday schedules apply on New Year’s Day, Memorial Day, Independence Day, Labor Day, Thanksgiving and Christmas (and/or on their dates of observance)." The six names match `cta.calendar.cta_holidays` exactly. The vault note the code used to cite (`cta-holiday-schedule-filtering`, migrated 2026-11-13) held no list.
- Dates of observance (answered 2026-12-07, `docs/2026-12-07-cta-holiday-observance.md`; ADR-019): CTA runs a weekend holiday's Sunday schedule on its observed weekday, not on the weekend date. A Saturday holiday moves to the Friday before and the Saturday keeps Saturday service (2026-07-03 ran at Sunday level, 2026-07-04 at Saturday level, as CTA's 2026-07-02 release planned); a Sunday holiday moves to the Monday after (2022-12-26 and 2023-01-02 at Sunday level). `cta_holidays` returns those observed dates since `specs/wait-time-distribution.md` Method 1 landed (2026-12-07), named `"<holiday> (observed)"`, so `calendar_flag` and `cta.calendar.day_type` mark 2026-07-03 and not 2026-07-04. A Saturday Christmas or New Year's Day is unmeasured (next: 2027-12-24 and 25, 2027-12-31 and 2028-01-01).
- Fix: `cta.calendar.calendar_flag` labels each service date (`holiday:<name>`, `known_gap_day`, and with `source=` also `coverage_gap` for a date outside that source's declared coverage; the views pass their source); pairs that span a `known_gaps` window are dropped as `spans_known_gap`, the day itself stays; that includes reduced-polling windows (gotcha "Archive known gaps include reduced-polling windows, not only outages"). Exclusions and coverage windows live only in `cta/calendar.py`.

### `getpatterns` has a daily budget
Tags: `kind:gotcha source:bustracker stage:fetch topic:budget`
- Symptom: Bus Tracker returns an error after many pattern fetches, or a test tries to go online.
- Cause: 10,000 calls per day per key (`CTA_API_DAILY_MAX`), one call per pid.
- Fix: `cta.bustracker.batch_pattern_stops` caches each pid's response forever under `data/cta_api_cache/` and counts live calls in `request_log.json` by Chicago date (cache hits are free; warning at `CTA_API_DAILY_WARN`, 9,500; `daily_api_request_count()` reads the count). Calls are spaced by `CTA_API_MIN_INTERVAL_SEC` and retried three times on 429 / 503. Tests read the committed `tests/fixtures/getpatterns/` only. Never print `CTA_API_KEY`. Endpoint shapes: `docs/2026-09-23-bustracker-api-endpoints.md`.

### `getpatterns` fails the whole batch when one pid is unknown
Tags: `kind:gotcha source:bustracker stage:fetch topic:pattern-catalog`
- Symptom: a comma-delimited `getpatterns` call (up to 10 pids) returns `No data found for parameter` and no patterns at all. Or `batch_pattern_stops` prints "Skipped N PIDs not in live API" for every pid, and `pattern_stops_table` then raises `FileNotFoundError`.
- Cause: the live API rejects the whole call if any one pid is unknown to it, and Mansueto has parquets for historical pids the live API no longer serves (`docs/2026-09-23-bustracker-api-endpoints.md`). The same catch also hides an API that is failing for everyone: on 2026-11-20 every request, to any endpoint, with any key (a made-up one too), returned `Invalid locale parameter` (HTTP 500 with an explicit `locale`), and all 24 pids of routes 8, 65 and 66 were reported as not in the live API (`docs/2026-11-20-routes-8-65-66-first-results.md`).
- Fix: `cta.bustracker.batch_pattern_stops` calls one pid at a time, catches the `RuntimeError`, skips the pid and prints the skipped list. A skipped pid has no `pdist`, `rtdir` or `stop_rank`, so its rows cannot enter the run-level view. A skipped pid is not cached, so every later call asks the API for it again (failed requests are not counted in `request_log.json` either); keep the skipped list yourself, as `notebooks/eda_routes_8_65_66.ipynb` does under `data/`. Before trusting a skip list, call `cta.bustracker.cta_api_get("gettime")` once: if that errors too, the API is down and the pids are not retired. Nothing in `cta/` tells the two apart yet.

### The Mansueto parquet has no direction column
Tags: `kind:gotcha source:mansueto source:bustracker stage:clean`
- Symptom: a stop-level key (`stop_id`, `route`, `direction`) cannot be built from the parquet alone.
- Cause: the eleven published columns hold no direction (`docs/2026-08-10-mansueto-parquet-column-mapping.md`).
- Fix: `cta.mansueto.clean_trips` joins the getpatterns `rtdir` from `cta.bustracker.pattern_stops_table`; the view exposes it as `direction`. Route 157's patterns are labelled Westbound / Eastbound although they run on Michigan, so a corridor direction is not always the `rtdir` (`corridor_stops_from_view` places them by stop membership).

### Mansueto arrivals at the ends of a trip can be extrapolated
Tags: `kind:gotcha source:mansueto stage:impute`
- Symptom: the first or last stop of a Mansueto trip has an odd arrival time.
- Cause: stops before the first ping or after the last one are extrapolated from the implied segment speed, not interpolated between two pings (`docs/2026-09-23-mansueto-imputation-method.md`). No ping time is published, so `bracket_gap_s` cannot show it.
- Fix: nothing in `cta/` flags these rows. Prefer interior stops for timing endpoints on Mansueto data, and say so when a segment starts or ends at a terminal.

### Day slices do not exclude holidays
Tags: `kind:gotcha stage:figure topic:calendar`
- Symptom: a Mon to Thu or Friday bucket includes a day on which CTA ran holiday service.
- Cause: `cta.dlsd_run_quality.day_slice_mask` and `cta.michigan_ave_segment.michigan_day_slice_mask` look at the day of week only. The DLSD comparison plots were made that way and have not been redone.
- Fix: filter on the view's `calendar_flag` (`holiday:` prefix) before slicing; `dlsd_runs_from_view` and `corridor_stops_from_view` carry the column. Whether a holiday joins the weekend slice or gets its own bucket is undecided: say which in the figure. The DLSD figures are redone when the notebooks are re-pointed (TODO.md Foundation, first item; "Completed workstreams").

### PID 6402's hand trim exists only in a local cache file
Tags: `kind:gotcha source:bustracker topic:pattern-catalog topic:fixtures`
- Symptom: 148 Southbound PID 6402 shows stops after Michigan & Hubbard (`1104`, `1105`, `1106`, `18396`) that published trips never serve, and its corridor exit moves to Monroe.
- Cause: the four stops were deleted by hand from `data/cta_api_cache/getpatterns_6402.json`, which is gitignored. A fresh clone, a deleted cache or a refetch has the untrimmed pattern, and so does the committed `tests/fixtures/getpatterns/getpatterns_6402.json` (`docs/2026-10-02-michigan-ave-6402-pattern-trim.md`).
- Fix: nothing in `cta/` re-applies the trim. `TRIM_6402_STPIDS` names the stops and `segment_view_report` lists an issue when the legacy view has rows there. The kept record in `notebooks/michigan_ave_kept_pids.json` still says Delaware to Hubbard, so read entry and exit from it, not from the pattern's last corridor stop. Making the trim reproducible is a behaviour change and needs a spec.

### Corridor stops next to the Lake Shore Drive ramp carry express speeds
Tags: `kind:gotcha source:mansueto source:archive stage:figure topic:thresholds`
- Symptom: the north end of a Michigan Ave speed chart looks much faster than the rest.
- Cause: the 14x express routes join the Drive at Delaware, and Mansueto `speed_mph` is a ping-interval speed, so a ping pair around Delaware, Chestnut or Pearson can span part of the Drive. The vault note records the exclusion as a "DLSD speed leak"; the size of the effect was not measured.
- Why it is worst on Mansueto data: the pings are about 5 minutes apart (`docs/2026-09-23-mansueto-imputation-method.md`), and a bus covers a mile or more of the Drive in that time, so the interval that encloses a stop several blocks from the ramp can be mostly Drive. The leak reaches as far down Michigan as one ping interval does. The raw day CSVs (`source='mansueto_raw'`, about 300 s) share this.
- Expected, not measured, on the archive: fixes are about 60 s apart (30 s from 2026-11-01) and pairs over `cta.archive.MAX_BRACKET_GAP_S` (180 s) are dropped, and ADR-010 speeds come from arrivals at consecutive corridor stops, not from a ping interval. The Drive can then only enter through the one fix pair that brackets the arrival at the ramp-side stop, so the leak should shrink roughly with the fix interval and may not reach Chestnut or Pearson at all. `bracket_gap_s` on each row says how wide that pair was.
- Fix: `cta.michigan_ave_segment.filter_dlsd_leak_stops` drops `1128` and `1127` northbound and `1097` and `1098` southbound (`NORTHBOUND_DLSD_LEAK_STPIDS`, `SOUTHBOUND_DLSD_LEAK_STPIDS`) from charts only; the stops stay in the corridor definition, and Chicago (`1126`) stays in the charts. It is a published exclusion (Rule 2). The same four stops are excluded on every source today: on segment frames the filter drops any segment touching one (`specs/michigan-segment-from-view.md`, Method 7), so archive charts lose the north end although they may not need to. Whether the list can be shortened for the archive is open (TODO.md, Michigan Ave, "DLSD leak stops by source").

### The corridor snapshot's metadata does not match its stop list
Tags: `kind:gotcha source:bustracker stage:clean topic:pattern-catalog`
- Symptom: `corridor.roosevelt_stpids` in `notebooks/michigan_ave_stops_snapshot.json` names four stops, two of which are not among the 40 `stops`.
- Cause: `15362` and `17084` are Roosevelt-named side-street stops that the discovery notebook excluded afterwards; the metadata was not updated, and the eleven-id exclusion list is not in the JSON at all (`docs/2026-10-02-michigan-ave-corridor-stops.md`).
- Fix: use `1591` (southbound) and `1580` (northbound) as the Roosevelt anchors and take stops only from `stops`. The exclusion list is in the dated note and in section 4.5 of `notebooks/michigan_ave_stop_discovery.ipynb`.

### Rush-route plot cells are gated on Mon to Thu counts, whatever slice is drawn
Tags: `kind:gotcha stage:figure topic:thresholds`
- Symptom: a Friday pane for routes 134, 135, 136, 143 or 148 comes out almost empty, or shows cells resting on a handful of runs.
- Cause: Friday cells have a median of 12 runs, weekday cells 62 (`docs/2026-09-24-dlsd-rush-hour-min-sample.md`). A per-slice `min_runs=30` empties Friday; no gate at all draws noise.
- Fix: pass `valid_cells=cta.dlsd_run_quality.valid_rush_plot_cells(dlsd_runs)` to `hour_dlsd_stats` for every slice. The set is built from Mon to Thu runs at `MIN_RUNS_RUSH_WEEKDAY_ELIGIBILITY` (30); Friday reuses it and may rest on few runs, so say so on the figure. Routes 146 and 147 are not gated; the weekend slice holds only them.

### Not every pattern of a Lake Shore Drive route uses the Drive
Tags: `kind:gotcha source:bustracker stage:clean topic:pattern-catalog`
- Symptom: a pid of route 147 has no entry in `notebooks/dlsd_boundaries_snapshot.json`, or a route-wide DLSD statistic is short of runs.
- Cause: PID 839 (147 Northbound, about 9,300 trips) starts north of the Drive at Sheridan & Foster; its largest hop is about 1,000 ft (`docs/2026-09-23-dlsd-segment-boundaries-146-147.md`).
- Fix: DLSD timing joins on `pid` through `load_dlsd_boundaries`, so such patterns drop out by construction. Count runs per pid, not per route, when checking coverage. Stop names say "Lake Shore Drive", never "DLSD".

### The legacy segment view builds empty when parquet reads fail
Tags: `kind:gotcha source:mansueto stage:view`
- Symptom: `build_michigan_segment_view` returns zero rows although `kept_pid_cache_status` shows every cache file present.
- Cause: the builder wraps `pd.read_parquet` in `except Exception: continue`, so a missing pyarrow or a corrupt file skips the pid silently (seen 2026-10-03, `docs/2026-10-02-michigan-ave-legacy-segment-view-check.md`).
- Fix: `segment_view_report` warns about it; install `requirements.txt` first. The builder is deprecated: use `corridor_stops_from_view`, which reads the run-level view and emits a QA table.

### Archive `index.json` has no `days` key
Tags: `kind:gotcha source:archive stage:fetch topic:fixtures`
- Symptom: `cta.archive.fetch_index` returns a dict with only `manifest_version`, `path`, `sha256` and `bytes`; `day_file_meta` raises `KeyError: 'days'`; a day file is a `.parquet`, which `ingest_day` cannot read.
- Cause: since 2026-11-03 (publisher's data changelog, `https://chicagotransitalerts.app/data/CHANGELOG.md`; every earlier day was converted) the archive publishes a small pointer at `positions/index.json` to a content-addressed manifest (`positions/manifests/<sha256>.json`, `manifest_version` 2) and zstd parquet day files (`positions/bus/YYYY/MM/<day>.<sha256>.parquet`). The manifest still has `days`, `known_gaps` and `timezone`; the twelve bus field names equal `cta.archive.BUS_SCHEMA`; 2026-10-29 has the same 1,083,422 rows as under the v1 index (`docs/2026-11-13-routes-8-65-66-eda.md`).
- Fix: nothing in `cta/` reads the new format yet (TODO.md Foundation, "Archive adapter reads the v2 manifest"); the committed v1 fixture still passes, so tests do not show it. The v1 `.ndjson.gz` day files still resolve on 2026-11-20 but "will be removed later", so `scripts/build_archive_fixtures.py` cannot rebuild that fixture; cut new archive fixtures from the parquet (`docs/2026-11-20-archive-retention.md`). Until then read a day as `notebooks/eda_routes_8_65_66.ipynb` section 1.3 does: `cta.archive.run_curl` for the pointer, the manifest and the day file, `file_sha256` against the published hashes, DuckDB `read_parquet`. A complete v2 reader to model the adapter on: pattern "Read the archive v2 manifest".

### A detour keeps the pid and changes its geometry
Tags: `kind:gotcha source:bustracker source:archive stage:impute topic:pattern-catalog`
- Symptom: a pattern's `pdist` values run past the cached pattern length, or imputed arrivals land at stops the bus was not serving; no new pid appears when a street closes.
- Cause: CTA edits the pattern under the same pid. Route 8's 9368 was 14.15 miles until 2025-08-16, 15.54 from 2025-08-17 and 14.91 from 2025-11-25; route 66's 6662 went from 9.01 to 9.50 miles on 2025-09-27. Those are the first calendar days whose longest `pdist` fits the new pattern, not the days the buses moved: by ping positions 6662 moved on 2025-09-28 and 9368 on 2025-11-23, on the schedule's dates, and route 8's buses left Halsted on 2025-08-04, thirteen days before either (`docs/2026-11-23-stop-validity-review-driving-and-corners.md`). ADR-014 dates stop service by driving. `getpatterns` returns only today's version and the cache stores it forever with no date (`docs/2026-11-13-routes-8-65-66-eda.md`).
- Provenance: a ping's lat/lon is the bus's GPS fix (observed); its `pdist` is Bus Tracker's projection of that fix onto the pattern it holds for the trip (derived); a day's longest `pdist` is our statistic on top. On the 2025 changeover days Bus Tracker measured 99% to 100% of pings along the path driven, but a maximum is set by single pings. One trip set each committed date that differs from driving: 6662's last old-route trip on 2025-09-27 reported a detour-pattern `pdist` at the shared terminal; owl trips of service day 11-22 after midnight in the 11-23 file were, rightly, still on the old pattern (6665, 9368); and one 9368 trip on 2025-11-24 (vehicle 1286) was measured along the old pattern for its whole run and unreported across the section. Only that trip's imputed arrivals are suspect (`docs/2026-11-23-longest-pdist-dating.md`).
- Fix: date a change from ping positions or the schedule, never from a day's longest `pdist`. Nothing in `cta/` guards it yet. Before imputing a day against a cached pattern, compare the day's longest `pdist` per pid with the pattern length (`ptr["ln"]`); more than about 0.05 miles apart means another geometry (notebook section 6.2b bisects for the change day; the dated changes for routes 8 and 66 are in `notebooks/routes_8_65_66_pids.json`). Today's cached patterns fit every archive day checked (2026-09-28 to 2026-11-12) and the raw CSV day 2026-09-15. For a past date, read the pattern from the archived GTFS version in force (pattern "Read the stop list a pattern had on a past date"): CTA's schedule changed these geometries on Sunday generation starts, 0 to 2 days from the ping-dated changes (`docs/2026-11-22-gtfs-history-routes-8-66.md`).

### Bus Tracker stops reporting buses that are off their pattern
Tags: `kind:gotcha source:mansueto source:bustracker stage:impute topic:pattern-catalog`
- Symptom: on some days, consecutive pings of a trip jump a stretch of route 10 to 20 minutes apart, and almost no ping lies on any known path there; imputed arrivals at stops in that stretch look normal.
- Cause: while buses drove a route their Bus Tracker pattern did not hold, they were not reported on it. This happened on route 8 from 2025-08-04 to 08-16 and from 2025-11-07 to 11-22, and on route 66 west from 2025-10-31 to 11-22, every day of each period (checked 2026-11-27, `docs/2026-11-27-corner-map-and-unreported-days.md`), before the pattern caught up (`docs/2026-11-23-stop-validity-review-driving-and-corners.md`). Imputation, Mansueto's or ours, interpolates across the gap, so arrivals there are not observations. The archive reads the same Bus Tracker feed, so it likely has the same gaps; not measured.
- Fix: for routes 8, 65 and 66 from the raw pings, `cta.raw_service_day.drop_unreported` finds these sections each day (1,500 ft or more with no ping that at least 40 consecutive-ping pairs of one run span) and drops the day's arrivals at the stops inside, on every pattern of the direction (ADR-025 point 4); `run_level_from_raw_service_days` returns the sections. Elsewhere nothing in `cta/` flags it: count each day's ping pairs that jump the stretch (`section_jumps` in `notebooks/corner_stops_routes_8_66.ipynb` section 1: 0 to 22 on normal days, 32 to 102 on these). ADR-015 drops the arrivals at the stops the pings skipped, and a run measured along the wrong pattern; for routes 8 and 66 every skipped stop was already windowed, so it came down to one run (`docs/2026-11-28-intersection-centre-and-drop.md`).

### A pid list built from a few sampled days misses event days and occasional patterns
Tags: `kind:gotcha source:mansueto source:archive stage:view topic:pattern-catalog`
- Symptom: one day has half the usual runs of a route in the run-level view although the day file is complete; or a route is short a percent or two of its fixes on weekends.
- Cause: CTA runs detoured service under temporary pids (502xxx) that getpatterns may not serve and no catalog lists, and some patterns run only on some days. On Sunday 2026-10-11, 56.6% of route 8's raw fixes, 48.0% of route 65's and 32.6% of route 66's were under six temporary pids from about 07:20 to 18:55 (the Chicago Marathon), and the view has 327 runs against 521 to 570 on other Sundays; `calendar_flag` is empty that day. Route 65 also ran under 6653 on 28 of 71 raw days and under the unlisted 29292 and 28316, none of them on the four days `notebooks/routes_8_65_66_pids.json` was sampled from (`docs/2026-11-15-routes-8-65-66-run-level-qa.md`).
- Fix: nothing in `cta/` flags it. Before trusting a day, count fixes by route and pid in the day file and compare with the pid list (the note's "How to re-check"); a route-day with more than a few percent outside the list is an event day, and its headways are not usable. `scripts/route_run_level.py` reads every pid with `getpatterns_ok`, not only `usable_archive`, for the second cause. Marking event days is a calendar decision (Rule 2) that nobody has made.

### Mansueto stop lists do not follow the route the bus took
Tags: `kind:gotcha source:mansueto stage:clean topic:pattern-catalog`
- Symptom: `stop_not_in_pattern` is a flat 6.7% to 13.6% of a pattern's rows up to a date and near zero after it; or a stop has arrivals on days the bus was on another street.
- Cause: the parquet's stop list for a pid changes on one day for every affected pattern at once (2024-09-03 for routes 8 and 66), not when the route changed (2025-08-04 and 2025-09-29), and not when CTA's schedule did: the archived GTFS has no change for these patterns on 2024-09-03, and the detour stops only in 2025 (`docs/2026-11-22-gtfs-history-routes-8-66.md`). From 2024-09-03 the list is today's detour, so until late 2025 it holds arrivals at detour stops the buses did not pass (2,127,091 on the four dominant route 8 and 66 patterns) and none at the stops they did; before it, the stops really served are missing from today's getpatterns and the pattern join drops them (`docs/2026-11-13-routes-8-65-66-eda.md`).
- Fix: nothing in `cta/` flags it. Travel time between two stops that exist through the whole history, outside the changed block, is unaffected (notebook section 6.6). For stop-level work, find the changed stops per pid from each stop's first and last arrival day (section 6.1) and treat arrivals inside the block as invalid for the dates the geometry did not match. For routes 8 and 66 the windows are measured per stop against raw pings (`specs/stop-validity-measurement.md`; `notebooks/routes_8_65_66_stop_validity.json`, `docs/2026-11-21-stop-validity-windows.md`); `specs/mansueto-stop-validity.md` has the Mansueto adapter's `pattern_join` drop earlier arrivals as `stop_before_valid_from` (ADR-011).

### Archive days do not expire; the archive itself might
Tags: `kind:gotcha source:archive stage:fetch topic:calendar`
- Symptom: a plan processes archive days early, or orders work around a deadline, on the belief that old days will disappear. Or an analysis re-reads `positions/index.json` and silently picks up a later manifest.
- Cause: the publisher keeps every day and never changes one ("published days never change"; "A correction gets a new path; old ones stay available"; manifests are immutable). The 2026-11-19 manifest lists all 52 bus days from 2026-09-28. What nothing promises is that the unofficial, single-maintainer project keeps running, the way the Mansueto bucket stopped (ADR-007). `index.json` is a 300 s pointer to whatever manifest is newest (`docs/2026-11-20-archive-retention.md`).
- Fix: process archive days when the work needs them. Hedge continuity with a local copy (TODO.md Foundation, "Local mirror of the archive's bus day files"). For a repeatable analysis, record the manifest path that `index.json` pointed at and read days from that manifest. `cta.archive.pin_index` does this for the v1 index; it reads the v2 pointer only after the Foundation item "Archive adapter reads the v2 manifest". Watch the publisher's data changelog (`https://chicagotransitalerts.app/data/CHANGELOG.md`) before touching `cta.archive`.

### DuckDB returns tz-aware view timestamps as naive
Tags: `kind:gotcha stage:view topic:timezone`
- Symptom: `arrival_time` read from `data/route_run_level/` with DuckDB `.df()` has dtype `datetime64[ns]`, and `.dt.tz_convert(...)` raises "Cannot convert tz-naive timestamps". Or, from a file stored in microseconds, it is tz-aware in the session zone (`datetime64[us, Etc/UTC]`, or `America/Chicago` after `SET TimeZone`), and a frame comparison with `pd.read_parquet`'s `datetime64[us, UTC]` fails on dtype.
- Cause: the stored unit decides, not the DuckDB version. The view stores `timestamp[ns, tz=UTC]`, which DuckDB reads as `TIMESTAMPTZ_NS` and `.df()` returns as the UTC clock time without its zone, whatever the session `TimeZone` (DuckDB 2.0.0, `docs/2026-11-20-routes-8-65-66-view-rebuild.md`; 2.0.1, `docs/2026-11-29-duckdb-timestamp-units.md`). `timestamp[us, tz=UTC]`, which pandas 3 writes from parsed strings, comes back tz-aware in the session zone. One scan over both units takes the first file's type by default, so a us file listed first rounds the ns values to microseconds. Naive times are not shifted; `.dt.hour` on them is a UTC hour, not a Chicago one.
- Fix: `pd.to_datetime(col, utc=True)` right after `.df()` normalises every case to `datetime64[<unit>, UTC]` (naive values are already UTC); over files that may mix units, also pass `union_by_name=true`, which widens to `TIMESTAMPTZ_NS` whatever the order. Or read with `pyarrow.dataset.dataset(files).to_table(filter=...)`, which keeps the zone. `cta.views.read_run_level` (the reader of `data/route_run_level/`, `specs/run-level-reader.md`) applies both; `tests/test_run_level_reader.py` `test_read_run_level_layout` writes both units and fails without either.

### Transit.land feed downloads need archive access, a second host, and count against a monthly quota
Tags: `kind:gotcha source:gtfs stage:fetch topic:network topic:budget`
- Symptom: `feed_versions/<sha1>/download` answers 401 `{"error":"Unauthorized"}` while `feeds/f-dp3-cta/feed_versions` works; or, with archive access, it fails with a proxy 403 on `transitland.blob.core.windows.net`, or a transfer resets part way (once at exactly 64 MiB). `routes?feed_version_sha1=<older sha1>` returns no routes either way.
- Cause: an Explorer key covers the APIs, not the Feed Archive. The owner's Hobbyist/Academic access (granted 2026-11-22; 500 historical downloads a month, Transitland credited in published work, ADR-013) makes `/download` answer 302 to a signed blob URL on another host, valid an hour. Every `/download` request may count against the 500, including a HEAD and a retry. Transit.land imports only the latest version into its queryable API (`docs/2026-11-21-gtfs-history-access.md`, `docs/2026-11-22-gtfs-history-routes-8-66.md`).
- Fix: `cta.gtfs.fetch_version` (from `fetch_version` in `notebooks/gtfs_history_routes_8_66.ipynb` section 1) takes the signed URL without following it (one quota hit), resumes the blob with Range requests, checks the SHA-1 against the version id and caches `data/gtfs/feed_versions/<sha1>.zip`; never re-download a cached version. The key is a network secret on the cloud environment, injected by the proxy for `transit.land`; never put it in `.env` or print it. `transitland.blob.core.windows.net` is on the environment's allowed hosts since 2026-11-22. The current feed also comes from `www.transitchicago.com` (byte-identical to Transitland's latest, no quota); the two latest versions also come from Transit Almanac's mirror as one parquet per table, no key or quota (gotcha "`data.transitalmanac.app` answers 403 for paths the app does not request"). The website pages (`www.transit.land/terms`, `/plans-pricing/`) answer curl with a Cloudflare challenge ("Just a moment..."): do not try to get past it; the attribution terms are quoted in ADR-013.

### A GTFS shape id's prefix changes with every schedule generation
Tags: `kind:gotcha source:gtfs stage:clean topic:identifiers`
- Symptom: `shape_id - 68200000` gives nonsense pids on an archived CTA feed, or one pid shows two shapes in one version.
- Cause: a CTA `shape_id` is a three-digit schedule prefix plus the five-digit pid (`66409368` in mid-2024, `67409368` from 2025-08-17, `68209368` today), and most versions carry two schedule generations, each with its own shape and calendar per pid (`docs/2026-11-22-gtfs-history-routes-8-66.md`).
- Fix: take the pid as `shape_id % 100,000` (`cta.gtfs.PID_SHAPE_MODULUS`), checked by us on routes 8, 65 and 66 across the archived versions, and in the 2026-09-11 and 2026-10-29 versions on every pid of the committed fixtures (15 routes; no bus pid on two routes; `docs/2026-12-03-transit-almanac-cta-schedule-mirror.md`). Date a shape by its trips' calendar span, not by the version. gtfsrt-dashboard applies the same rule to every route (`crates/core/src/cta.rs` `pattern_number`: the last five digits of an eight-digit `shape_id`; `docs/2026-12-03-gtfsrt-dashboard-review.md`), which is their code, not our measurement.

### GTFS `shapes.txt` distances can run far past the last stop
Tags: `kind:gotcha source:gtfs stage:clean topic:pattern-catalog`
- Symptom: a CTA pattern's length from `shapes.txt` is miles longer than its last stop's distance (9376: 17.10 mi against 14.09 in one version, 14.09 in the next with the same points).
- Cause: in 9 of 22 versions, 9376's `shape_dist_traveled` jumps by a constant 15,864 to 15,896 ft near the start. Some short patterns always overhang: 9343 to 9345 by about 3,700 ft, and 10949, 10951, 10954 and 8417 by 13,585 to 41,293 ft (`docs/2026-11-22-gtfs-history-routes-8-66.md`). `stop_times.shape_dist_traveled` is consistent across versions and equals `getpatterns` `pdist` today.
- Fix: read stop distances and pattern length from `stop_times.txt`; use `shapes.txt` distances only on a shape whose largest distance matches its last stop's (the notebook's section 6 asserts it).

### The Wayback Machine resets connections from the cloud environment
Tags: `kind:gotcha source:gtfs stage:fetch topic:network`
- Symptom: any request to `web.archive.org`, the CDX index or the front page, fails with curl error 35 ("Recv failure: Connection reset by peer") during the TLS handshake, with the host on the environment's allowed list.
- Cause: not established; the proxy reports no refusal, so the far end resets the connection, most likely refusing traffic from this cloud egress (seen twice on 2026-11-21, `docs/2026-11-21-gtfs-history-access.md`).
- Fix: do not retry in a loop. Fetch Wayback snapshots from the owner's own computer and upload them, or use another archive.

### A detour stop at a corner of the old route reads as served
Tags: `kind:gotcha source:mansueto stage:clean topic:thresholds`
- Symptom: a stop added by a detour gets no validity window, though the buses only reached it with the detour; or a window threshold lands inside the group of stops the buses never passed.
- Cause: a window rests on the distance from the stop to the nearest ping of its pattern on a sample day. That measures the distance to the street the buses used, so a stop within about 200 ft of the old route (Wells & Chicago, 155 and 172 ft) looks served. And a threshold taken from the largest distance over all served stops is set by one outlier (Halsted & 54th, 448 ft, made it 500 ft) (`docs/2026-11-21-stop-validity-windows.md`).
- Fix: take the threshold from the gap between the candidates' served and unserved distances (`cta.stop_validity.MAX_STOP_PING_DISTANCE_FT`, 100 m) and let `write_validity` stop on any distance within `MARGIN_FACTOR` of it. The pings cannot catch a corner stop; the archived GTFS can. It shows Wells & Chicago (6665, before 2025-11-23) and Orleans & Chicago (6662 `6714`, before 2025-09-28) at corners where the pattern had no stop. It also shows five stops whose id entered the pattern later while the same corner was served under another id 86 to 269 ft away (`docs/2026-11-22-gtfs-history-routes-8-66.md` section "Check 4"). Under ADR-014 those five count as served. Where buses spend time confirms the first two as not served (pattern "Tell from coarse pings whether buses stopped somewhere"; `docs/2026-11-23-stop-validity-review-driving-and-corners.md`). The review is applied on top of the measured rows (`review` in `notebooks/routes_8_65_66_stop_validity.json`; ADR-014).

### pandas 3 turns None into NaN in a string column
Tags: `kind:gotcha stage:clean topic:identifiers`
- Symptom: a test asserting `value is None` fails on a nullable string column (an ISO day such as `valid_from`), or a column built from records with `None` comes back as dtype `str` holding NaN.
- Cause: `requirements.txt` asked only for `pandas>=2.2` until ADR-020, so a fresh container installed pandas 3 (3.0.5 on 2026-11-21), which infers its `str` dtype for string columns and stores `None` as NaN. Code written against pandas 2's object columns keeps working until it checks for `None` (seen while implementing `specs/stop-validity-measurement.md`).
- Fix: build such columns as object explicitly (`cta.stop_validity._object_frame`: `pd.Series(values, dtype="object")`), and test with `pd.isna(v)` rather than `v is None`. Since 2026-12-07 the requirements pin pandas 3 (`pandas>=3.0,<4`, ADR-020), so this is the only behaviour to expect.

### DuckDB 2 relations have no fetchone()
Tags: `kind:gotcha stage:view`
- Symptom: `duckdb.sql("SELECT ...").fetchone()` raises `AttributeError: Relations no longer have fetchone()`.
- Cause: in DuckDB 2.0 (2.0.1 on 2026-11-21) a relation keeps no result between calls, so the cursor-style methods are gone from it.
- Fix: run queries on a connection, `duckdb.connect().execute(sql, params).fetchone()`, as everything in `cta/` and `scripts/` already does, or call `.fetchall()` on the relation.

### A cloud session has no .env; the Bus Tracker key is an environment variable
Tags: `kind:gotcha source:bustracker stage:fetch topic:process`
- Symptom: a fresh cloud container has no `.env` in the repository root, so Rule 5 ("secrets come from `.env`") reads as if `CTA_API_KEY` were missing.
- Cause: the cloud environment sets `CTA_API_KEY` as an environment variable. `cta.bustracker.load_dotenv` returns early when there is no `.env` and otherwise only sets variables that are not already set, so the variable is what `getpatterns` calls use (24 live calls on 2026-11-21 with no `.env`).
- Fix: check `os.environ` before concluding the key is missing; never print it. Keys for other hosts (Transit.land) are network secrets the session proxy injects, not variables.

### Mansueto carries some midnight-crossing trips twice, under run ids dated D and D + 1
Tags: `kind:gotcha source:mansueto stage:clean topic:dedup`
- Symptom: at a stop, the same vehicle arrives twice a few minutes apart, mostly between 22:00 and 01:00; or a run id appears
  with two dates (`run_id[:-10]` equal) whose arrivals overlap in time.
- Cause: the parquets hold one trip under two run ids, dated D and D + 1, both reaching every stop of the pattern (same vehicle,
  same pattern; 26 and 23 trips on the routes 8, 65, 66 fixture days, 0.54% of route 65's runs over 92 days). `clean_trips`
  dedups stop visits within one run id only, so the view keeps both (`docs/2026-12-05-mansueto-midnight-duplicate-trips.md`).
  Which copy is right is not established.
- Fix: nothing in `cta/` removes them yet (TODO.md Phase 1 Later, "Mansueto trips carried twice across midnight"). Until then,
  anything that orders a stop's arrivals across service dates (the wait spec) gets a phantom bus late in the evening, and
  run-level counts and travel times count those trips twice. Find them by grouping run ids on `run_id[:-10]`.

### A rule that keeps only narrow intervals keeps the luckiest cells
Tags: `kind:gotcha stage:figure topic:metrics topic:thresholds`
- Symptom: cells built from 3 or 4 service days pass a "half-width at most X% of the mean" rule, then disagree with the value
  from more days far more often than their 95% interval promised.
- Cause: with few days a cell's spread is itself a noisy estimate, and the rule keeps the cells whose days happened to agree.
  On route 65, among draws a 25% rule keeps, the interval covers the 15-day value in 70% (3 days) and 79% (4), against 90%
  over all draws; from 8 days, 95% (`docs/2026-12-01-route-65-wait-uncertainty.md`).
- Fix: do not gate or flag cells on interval width. Carry the day count and the interval (ADR-018); where a comparison needs a
  minimum, use a named count of days (`MIN_DAYS_FOR_COMPARISON`, `specs/wait-time-real-data.md`). `cta.waits.wait_cells` computes
  the interval (`mean_wait_lo_s`, `mean_wait_hi_s`; `specs/wait-time-distribution.md` Method 7) and keeps every cell.

### `Timestamp.floor("h")` raises on Chicago's repeated fall-back hour
Tags: `kind:gotcha stage:view topic:timezone`
- Symptom: code that cuts tz-aware Chicago times at clock hours fails with `ValueError` on a run whose window holds a first
  Sunday of November (2022-11-06, 2023-11-05, 2024-11-03, 2025-11-02 in the Mansueto history).
- Cause: 01:00 to 02:00 happens twice that night; pandas cannot floor an ambiguous local time (checked on 2025-11-02 01:30 CDT
  and CST, `notebooks/route_65_wait_uncertainty.ipynb` section 9).
- Fix: cut at UTC hour boundaries, which are Chicago's clock-hour boundaries because its offsets are whole hours, then take each
  piece's Chicago date and hour; the repeated hour becomes one cell of two clock hours. `specs/wait-time-distribution.md`
  Method 5; `cta.waits.wait_cells` does it (`_pieces`), and `tests/test_waits.py` `test_rider_time_pieces` covers both DST days.

### Archive known gaps include reduced-polling windows, not only outages
Tags: `kind:gotcha source:archive stage:clean topic:calendar`
- Symptom: once v2 days are ingested, most of 2026-11-04 and 2026-11-05 leaves the pairs stage as `spans_known_gap`, though the day files hold positions for those hours.
- Cause: the manifest's `known_gaps` mixes two kinds. Notes beginning "Reduced polling" mark windows where some polls were dropped: 24.6 h on 2026-11-04 09:00 to 2026-11-05 14:36 Chicago time, with a break from 01:00 to 06:00. The rest mark no data (request limit, no polls recorded, a deploy, a server hang). `cta.calendar.known_gaps` keeps every window and `cta.archive.fix_pairs` drops any pair overlapping one. gtfsrt-dashboard counts only the second kind as outages and keeps reduced-polling data, marking the day partial (`docs/2026-12-03-gtfsrt-dashboard-review.md`).
- Fix: nothing in `cta/` tells them apart yet; the v2 manifest spec decides (TODO.md Foundation, "Archive adapter reads the v2 manifest"). Pairs inside a reduced-polling window that pass [T3] are real observations for travel time. A headway across one may hide a missed arrival, so the wait-time spec treats every window as a gap, reduced polling included (`specs/wait-time-distribution.md` Method 4). Telling them apart changes what is dropped (Rule 2).

### Archive arrivals go missing where fix pairs are over 180 s apart, and the headways across them double
Tags: `kind:gotcha source:archive stage:impute topic:metrics`
- Symptom: a run has arrivals before and after a stretch of stops but none inside it. A stop's random-arrival wait reads high on archive days, though its buses ran.
- Cause: `cta.archive.fix_pairs` drops pairs over `MAX_BRACKET_GAP_S` (180 s, the scorecard's speed rule) before `impute_arrivals`, so stops a dropped pair crossed get no arrival. On 2026-10-29 that is 347 holes more than a 300 s cap would leave. The waits at those stops read up to 31% high, and they cluster where reports regularly go quiet (route 4 Northbound leaving 111th Street; `docs/2026-12-03-archive-bracket-cap-arrival-holes.md`).
- Fix: nothing in `cta/` handles it yet (TODO.md Foundation, "Settle how archive arrivals treat fix pairs over 180 s"). Before reading waits from archive days, count holes per run as the note's "How to re-check" does; the wait-time spec holds archive days back until that item lands (`ARCHIVE_HELD_BACK`, `specs/wait-time-distribution.md` Method 3). Changing the cap or the arrivals is Rule 2.

### `data.transitalmanac.app` answers 403 for paths the app does not request
Tags: `kind:gotcha source:gtfs stage:fetch topic:network`
- Symptom: a 403 HTML page ("Sorry, you have been blocked", `server: cloudflare`) from Transit Almanac's data host, on its root, an `index.json`, a GTFS table such as `frequencies.parquet`, or any request from Python's `urllib`, while `schedules.json` and `trips.parquet` work in curl.
- Cause: a Cloudflare rule on that host, not our proxy (whose refusals print `[agent-proxy]` lines). It blocks Python's default User-Agent on every path, as the archive does (gotcha "Archive returns HTTP 403 to Python's default User-Agent"). For curl it passes only paths of the kinds the app requests, which answer 200 or 404, and blocks the rest: other tables, unknown feed keys, misspelt names (`docs/2026-12-03-transit-almanac-cta-schedule-mirror.md`).
- Fix: fetch with curl, as `cta.archive.run_curl` does, and build paths from `compat/v1/schedules.json` only. A 403 there means "outside the app's paths", not "no such timetable"; only the eight tables `agency`, `calendar`, `calendar_dates`, `routes`, `shapes`, `stop_times`, `stops` and `trips` exist. Nothing in `cta/` reads this host.

### Transit Almanac drops CTA trips whose first stop is past the pattern start, so some routes read half observed
Tags: `kind:gotcha source:archive source:gtfs stage:view topic:metrics`
- Symptom: Transit Almanac shows about half the scheduled trips observed on routes 82, 3, 56 and 24 (47.6% to 50.1% over 2026-11-09 to 11-13), and 82% on route 8 northbound. Their gap shares and excess waits are high: route 24 shows 7.3 min, 47% after a gap.
- Cause: on 6.6% of CTA trips the timetable's first stop is past the shape's start. The timetable's first departure is the time at that stop, and Bus Tracker's `sched_start_sec` is earlier by the lead-in's running time (9 to 176 s). The (route, pid, first departure) key misses them all. The app's lead-in fallback does not apply under 90 m and rejects some longer lead-ins on pace. On 2026-11-13 about 530 trips that ran are missing from the app; 93% to 99% of those routes' trips have a run (`docs/2026-12-03-transit-almanac-lead-in-join-scan.md`; route 8: `docs/2026-12-03-transit-almanac-routes-8-65-run.md`).
- Fix: do not use the app's observed shares, gaps or excess waits as a reference for routes with lead-in patterns; the note lists them. No join of our own is planned (ADR-016); one built later must match these trips (pattern "Join an archive bus run to its GTFS trip"). The Phase 3 cross-check against the app (TODO.md) reads these routes, route 8 northbound among them, with this miss in mind.

### Route 8 Saturdays in the Mansueto source after 2025-12-26 are missing about 40% of their trips
Tags: `kind:gotcha source:mansueto topic:calendar topic:metrics`
- Symptom: route 8 Saturday waits from the Mansueto source read 15 to 18 min in the daytime, worse than Sundays (about 10), and Saturday run counts are about 110 against about 150 on Sundays and about 185 in 2025 and in the raw CSVs.
- Cause: Mansueto's parquets for pids 9368 and 9376 hold about 110 Saturday trips from 2025-12-27 to the data edge (monthly averages 108 to 118) against about 180 before, the trips starting 12:00 to 20:59 nearly all missing; the raw positions show the buses ran (188 runs on 2026-03-14 against 111 in the parquet). Sundays, weekdays and routes 65 and 66 were found complete, but route 65's weekdays are not from 2026-06-08 (next entry) (`docs/2026-12-09-mansueto-route-8-saturday-trips.md`). The cause inside Mansueto's pipeline is unknown.
- Fix: read the raw view (`scripts/route_run_level.py --source mansueto_raw`, `specs/raw-ping-rebuild.md`): from 2024-07-08 `cta.views.read_run_level` picks it over the parquets, and its trips are complete. Nothing in `cta/` marks or drops these parquet days for what still reads them; whether `cta/calendar.py` excludes them is an owner decision (Rule 2, TODO.md Later), not yet made. Other routes are unchecked: the note's query on a route's main pids answers it.
- Remeasured 2026-12-25 (`docs/2026-12-25-mansueto-raw-vs-parquet.md`): every Saturday from 2025-12-27 to 2026-07-25 (31 of 31); of 132 to 145 daytime trips, 29 to 36 are missing and 52 to 66 merged into multi-trip runs (gotcha "Mansueto puts two or three trips of one bus under one run id").

### Route 65 weekdays in the Mansueto source from 2026-06-08 are missing about 1 daytime trip in 6
Tags: `kind:gotcha source:mansueto topic:calendar topic:metrics`
- Symptom: route 65 waits in June and July 2026 show about an hour without a bus at fixed times (eastbound near 15:00, westbound near 10:00), and hourly profiles swing by a factor of 5.
- Cause: the parquets for 6656 and 6657 lack 19 to 21 of about 125 trips a day, mostly the same scheduled trips each day; the raw day CSVs show them running (4 days checked, 2026-06-10 to 07-22). It starts with the schedule of 2026-06-08, when route 65's retired patterns end. The cause inside Mansueto's pipeline is unknown.
- Fix: read the raw view (`scripts/route_run_level.py --source mansueto_raw`, `specs/raw-ping-rebuild.md`): from 2024-07-08 `cta.views.read_run_level` picks it, its stops come from the dated tables with every retired pattern, and `cta.waits.headways` applies `RETIRED_PID_FREE_FROM` to parquet rows only. Nothing in `cta/` drops these parquet days for what still reads them, and `cta.calendar.RETIRED_PID_FREE_FROM["65"]` (2026-07-01) admits only them. Before trusting a Mansueto window, compare its trips with a raw day (section 6; `docs/2026-12-25-route-65-missing-trips-and-before-during.md`).
- Remeasured 2026-12-25 (`docs/2026-12-25-mansueto-raw-vs-parquet.md`): it starts Sunday 2026-06-07 and covers Sundays (18% to 30% of trips) as well as weekdays; Saturdays are complete. Part of the loss is trips merged into one run, part trips dropped.
### Mansueto puts two or three trips of one bus under one run id
Tags: `kind:gotcha source:mansueto stage:clean topic:metrics`
- Symptom: a parquet run lasts 4 to 13 hours, or a raw trip has a parquet run of the same vehicle and pattern that also covers the bus's next trip on that pattern.
- Cause: on route 8 Saturdays from 2025-12-27 and route 65 Sundays and weekdays from 2026-06-07, Mansueto's run id covers several trips (52 to 66 trips merged on each route 8 Saturday measured, 8 to 18 a day on route 65), and keeps one arrival per stop; others are dropped outright. On sound days 24 of 9,255 trips are merged or missing (`docs/2026-12-25-mansueto-raw-vs-parquet.md`).
- Fix: nothing in `cta/` detects it. Match parquet runs to raw trips by time overlap, not by start time (`notebooks/mansueto_raw_vs_parquet.ipynb` section 1.1); a start-time rule counts trips whose first ping is far along the route as missing.

### Live `getpatterns` no longer fits the 2025 to 2026 history of routes 8 and 66
Tags: `kind:gotcha source:bustracker stage:impute topic:pattern-catalog`
- Symptom: a fresh container's view loses tens of thousands of route 8 rows as `stop_not_in_pattern`, or route 8 stops such as `5782` and `18786` have no cell.
- Cause: on 2026-12-25 `getpatterns` serves 9368 and 9376 at 14.15 and 14.06 miles with the pre-detour Halsted stops (the viaduct has reopened and route 8 runs its original route again, owner 2026-12-26), and route 66's 6665, 6658 and 4601 with `661` and `14524` in place of `659` and `14525` (`docs/2026-12-25-mansueto-raw-vs-parquet.md`). The cache stores whatever was fetched, with no date.
- Fix: for history, copy the committed `tests/fixtures/getpatterns/` files (2026-11-13) into `data/cta_api_cache/` before building a view, as the wait notes and `notebooks/mansueto_raw_vs_parquet.ipynb` section 0 do; for a past date, use the dated pattern stop table instead: `cta.gtfs.pattern_stops_on(cta.gtfs.load_pattern_stops(), day)` replaces this (`specs/pattern-stop-tables.md`). `cta.views.run_level_from_raw_service_days` reads it (`specs/raw-ping-view.md`), and `scripts/route_waits.py` passes it to `cta.waits.headways(dated_stops=)`, so raw-view waits need the cache only for pids the table lacks (`specs/raw-ping-rebuild.md`). The parquet view and the Michigan raw adapter still read `getpatterns`. Today's patterns fit archive days from 2026-12-20, when the schedule and Bus Tracker switched; route 8's buses are on Halsted only from the early afternoon of 2026-12-24, after two days unreported in that section and two under temporary pids 502549 and 502550 (`docs/2026-12-26-gtfs-pattern-stop-tables.md`).

### Raw pings give no arrival before a trip's first ping or after its last
Tags: `kind:gotcha source:mansueto stage:impute topic:metrics`
- Symptom: raw-CSV waits at the first and last few stops of a pattern read 1 to 18 min longer than the parquets', and a little longer inside.
- Cause: `cta.archive.impute_arrivals` interpolates between pings only; at 5-minute pings that leaves out 9% to 11% of a trip's arrivals, which Mansueto extrapolates. Inside the ping span the two agree (98.7% to 100.6% of arrivals, median within 5 s; `docs/2026-12-25-mansueto-raw-vs-parquet.md`).
- Fix: for routes 8, 65 and 66, `cta.views.run_level_from_raw_service_days` adds them (`cta.raw_service_day.extrapolate_ends`, ADR-025, `specs/raw-ping-view.md`): at the run's own pace over its nearest mile, for up to 300 s, labelled by `bracket_gap_s` NaN (`cta.views.is_extrapolated`); `cta.views.extrapolated_share` flags a stop with over 5% of its arrivals extrapolated. The older `run_level_from_mansueto_raw` (Michigan) still adds none: read its waits at interior stops only and say so. Mansueto's end arrivals are unverified, not wrong (owner, 2026-12-26): at the extrapolation-dependent stops (`EXTRAPOLATION_DEPENDENT` in `notebooks/mansueto_raw_vs_parquet.ipynb`, 15 to 25 per direction at the ends) flag a result from either source rather than read it as a measurement.

## Patterns

Each entry: to do X, copy Y. Point at a file and function; the spec template's "Prior art to copy"
line should be able to quote one of these.

### Add a source adapter that produces the run-level view
Tags: `kind:pattern stage:clean stage:view`
- Copy `specs/mansueto-adapter.md` (shape) and `cta/mansueto.py` (`read_trips`, `clean_trips` with named stages in `STAGES`, reason constants `REASON_*`), then `cta.views.run_level_from_mansueto`. Columns are ADR-003; `stop_sequence_index` is the dense getpatterns `stop_rank` (ADR-008, `cta.bustracker.with_stop_rank`); `source` is a constant per adapter.

### Read the run-level view for an analysis
Tags: `kind:pattern stage:view topic:dedup topic:calendar`
- Call `cta.views.read_run_level(root, routes=, start=, end=, columns=, index=)`; never glob `data/route_run_level/source=*` yourself. On the 25 days the archive and the raw CSVs share, two sources put every bus in twice (ADR-011). The reader keeps the first source of `cta.calendar.SOURCE_PRIORITY` that covers each date and returns a QA table beside the frame: `not_primary_source` rows were seen and set aside, `primary_source_absent` is an ingestion hole the reader does not fill (until the archive half lands, all of 2026-09-28 to 2026-10-27), `no_declared_source` is a date nothing covers. Group the result by `cta.views.STOP_KEY` for the stop-level view. From 2024-07-08 to 2026-07-27 the raw view is primary and the parquets are not (`specs/raw-ping-rebuild.md`); pass the parquet view alone, without the reader, only for a cross-check. Pass `columns=` on a whole-history read (the windowed Mansueto view is 69,673,421 rows). To test code over several source files, copy `tests/test_run_level_reader.py` `test_read_run_level_layout`: hand-built parquet under `tmp_path`, one file per timestamp unit, compared with `pd.read_parquet` of the same files through `cta.views.one_source_per_day`.

### Compute rider waits at a stop
Tags: `kind:pattern stage:view topic:metrics`
- Call `cta.waits.headways(view, pattern_stops, dated_stops=, index=)` on `cta.views.read_run_level` rows (`columns=cta.waits.WAIT_INPUT_COLUMNS`) with `dated_stops=cta.gtfs.load_pattern_stops()` and `cta.bustracker.pattern_stops_table` of the pids it lacks (`scripts/route_waits.py` `cache_pids`; raw-view waits at stops with `extrapolation_dependent` in its `extrapolated.csv` are shown with that flag, ADR-026), then `cta.waits.wait_cells(headways, start=, end=, hours=)`; one route and a few months per call (`specs/wait-time-distribution.md`). Archive rows leave as `archive_held_back` until `ARCHIVE_HELD_BACK` is lifted; an analysis that reads them anyway passes `hold_archive=False` and says so. `wait_cells` never pools; for a pool of day types call `cta.waits.pool_cells(cells, histogram, "Tue-Thu")` (another pool, such as Mon to Thu, passes `members=` and its own name): interval included, quantiles within one `WAIT_BIN_S` bin, never across stops or hours (ADR-021; `specs/pooled-wait-cells.md`). The day of a cell is `cta.calendar.day_type` of the rider's Chicago date, not `service_date`.

### Emit a QA table from a pipeline stage
Tags: `kind:pattern stage:qa topic:qa-table`
- Call `cta.qa.qa_rows(stage, rows_in, rows_out, reasons)`: one row per non-zero reason, one `None` row when nothing dropped, additivity asserted; columns are `cta.qa.QA_COLUMNS`. A DuckDB stage records through `cta.archive._record_qa`, which calls the same helper and checks before it replaces the stage's rows in `archive_qa`. To sum a per-call table (per pid and year, or per day), call `cta.qa.stage_totals(qa, by, call_keys)`. The test copies `tests/test_qa.py` `test_stage_totals_on_route3_fixture` (reason columns sum to `rows_in - rows_out` per stage). `cta.qa` imports nothing from `cta` (`specs/qa-helper.md`); the names `cta.mansueto.qa_rows`, `cta.mansueto.QA_COLUMNS` and `cta.archive.QA_COLUMNS` are aliases until the importers are re-pointed (TODO.md Foundation).

### Name a threshold
Tags: `kind:pattern topic:thresholds`
- Copy the shape of `cta/archive.py` `MAX_BRACKET_GAP_S`: a module constant, one trailing comment naming the evidence (profiling result, ADR, docs note). It also goes in the spec's thresholds table. Changing a published value is Rule 2: spec, QA table and DECISIONS.md move with it.

### Build a committed fixture from a public file
Tags: `kind:pattern topic:fixtures stage:fetch`
- Run `/fixture` (`.claude/skills/fixture/SKILL.md`): it picks the builder to copy by source (`scripts/build_archive_fixtures.py` for one archive day filtered to kept PIDs with an `index.json`-shaped manifest; `scripts/build_mansueto_fixtures.py` for parquet cuts, footer sample and `mansueto.manifest.json`), names the source-moved guard for each source (index SHA-256; `Last-Modified` on `MANSUETO_DATA_EDGE`; a recorded HEAD for the raw CSVs, which have no manifest), and prints the deviations from the spec's `~N` estimates. One archive day per fixture file and a 20 MB fixture budget (Rule 3); tests never write to `data/` (Rule 4); bytes deterministic (gzip mtime 0, sorted zstd parquet). A new set of cuts gets its own manifest when tests pin counts of the shared one (`tests/test_calendar.py` counts `mansueto.manifest.json`'s sources; `--stop-validity` writes `mansueto_routes8_65_66.manifest.json`). A guard condition that protects only some cuts is scoped to them with the owner's agreement and the skipped values recorded, never dropped (the last-row check, 2026-11-21). Pid lists with flags are filtered at load (`build_archive_fixtures.py --pid-flag getpatterns_ok`), so retired pids spend no getpatterns calls.

### Probe a remote parquet without downloading it
Tags: `kind:pattern source:mansueto stage:fetch topic:network`
- Copy `cta.mansueto.data_edge`: `http_head` for size and `Last-Modified`, `parquet_footer` by range request, `footer_summary` for per-row-group statistics. `docs/2026-11-04-mansueto-data-edge.md` shows what it answers.
- For the raw day files, which have no footer to read, walk the dates with HEAD requests, newest first; the first 200 is the newest day (`docs/2026-08-10-mansueto-freshness-probe.md` has the loop). `cta.calendar.source_freshness` answers the same question offline from the download metadata.

### Verify a parquet's schema before naming its columns in code
Tags: `kind:pattern source:mansueto stage:qa topic:identifiers`
- Copy `scripts/verify_parquet.py` (`verify`, tested in `tests/test_verify_parquet.py`): on one real file, list the columns, find the trip key and count its nulls, count duplicate (trip, stop) pairs, read the min and max arrival time, describe stops per trip, and check dtypes (the arrival column must be a datetime, ids consistently typed). Record the result in a dated note (`docs/2026-08-10-mansueto-parquet-column-mapping.md` is the one for Mansueto). A missing stop is never given a fabricated time.

### Find the express segment of a pattern
Tags: `kind:pattern source:bustracker stage:clean topic:thresholds`
- Copy section 2 of `notebooks/dlsd_stop_discovery_rush_routes.ipynb`: order the `getpatterns` stops, take the largest gap between consecutive stops, call it the express segment when it exceeds 10,000 ft, and keep the stop before and after as entry and exit. Review the result against the expected geography (`docs/2026-09-24-dlsd-rush-express-routes.md`) before writing `notebooks/dlsd_boundaries_snapshot.json`. The 10,000 ft is inline in the notebooks, not yet a named constant in `cta/`.

### Draw a corridor speed chart
Tags: `kind:pattern stage:figure topic:thresholds`
- Copy `notebooks/michigan_ave_speed_plots.ipynb`: one figure per day slice, a Northbound and a Southbound panel with a shared y axis; x is latitude, south to north, with street ticks from `corridor_street_tick_positions`; y is minutes per mile, so slow is high, with `ax.secondary_yaxis` giving mph through `60 / x` both ways. Per stop: median line, interquartile band, and a dashed p95 minutes per mile computed as `60 / q05(speed)`. A stop with fewer than `MIN_OBS` (10) observations is a gap. Hours are the three slowest by pooled median (`slowest_hours`, within `DEFAULT_PLOT_HOURS`, the same hours for both directions; `SLOW_HOURS_OVERRIDE` in the notebook), over `shared_observation_window` (the 720 hours before the newest observation).
- The notebook still feeds this layout with Mansueto ping-interval `speed_mph`. New charts keep the layout and take segment speeds from `corridor_segment_min_per_mile_stats` (ADR-010).

### Add a CLI entry point
Tags: `kind:pattern topic:process`
- Copy `scripts/archive_run_level.py`: argparse, a module docstring with examples that `-h` prints, every computation in `cta/`, output paths under `data/`. The script is thin enough that its test is the `cta` test.

### Flag a service date instead of filtering it
Tags: `kind:pattern topic:calendar stage:clean`
- Copy `cta.calendar.calendar_flag`: return a label column, let downstream decide. A day slice reads the label before its day-of-week mask (gotcha "Day slices do not exclude holidays"). New calendar facts (Mansueto freshness, source-coverage holes) go in `cta/calendar.py`, not in the adapter.

### Check that a refactor changed nothing
Tags: `kind:pattern stage:qa topic:process topic:fixtures`
- In the suite: copy `tests/test_bustracker.py` `test_parser_equivalence` (`pd.testing.assert_frame_equal` of the new path against the old one on a fixture) while both paths exist; `specs/split-cta-api.md` is the shape of a spec whose whole job is a refactor. Existing tests pass with import changes only (CLAUDE.md rule 7).
- Beyond the suite, for cleaning or imputation code: each fixture is one archive day cut to a few PIDs, so it cannot see every branch. Before the refactor, run `scripts/archive_run_level.py --days <a cached day> --out <path outside the repo>/before.parquet`; after it, the same with `after.parquet`; then `assert_frame_equal` the two parquets and the two `.qa.csv` files. Use a day already under `data/archive/raw/` (no download) and write both outputs outside the repo.

### Check a QA table against the baseline
Tags: `kind:pattern stage:qa topic:qa-table topic:fixtures`
- Run `/qa` (`python scripts/qa.py`, `.claude/skills/qa/SKILL.md`): it runs each case of `cta.qa_baseline.FIXTURE_CASES` on its committed fixture and diffs the QA table against `tests/fixtures/qa_baseline.csv` with `diff_qa`; `tests/test_qa_baseline.py` `test_baseline_matches_fixtures` fails on any difference. The counts are pinned in the CSV alone, so a new test asserts identities, not counts. `--record` moves the baseline in three cases only: a spec that names a threshold or exclusion change (Rule 2), a fixture rebuilt by `/fixture`, a new case; never a refactor (Rule 7). A new adapter adds a case by copying `_mansueto_raw_case` (own connection, patterns from `tests/fixtures/getpatterns/` by explicit directory, key = pid or day). The `docs/*-qa.md` note stays the human record (`specs/qa-skill.md`).

### Filter runs by structure, not by a minute cap
Tags: `kind:pattern stage:clean topic:thresholds`
- Copy `cta.dlsd_run_quality.add_quality_flags`: `analysis_ok` is both times present, exit after entry, and exit index equal to entry index plus one. The old `[1, 120]` minute cap is kept only as the informational `legacy_drop` flag; posted speed limits are not filters. The reason is the ~5-minute resolution of Mansueto arrivals (`docs/2026-09-23-mansueto-imputation-method.md`).

### Read the stop list a pattern had on a past date
Tags: `kind:pattern source:gtfs stage:clean topic:pattern-catalog`
- Copy `notebooks/gtfs_history_routes_8_66.ipynb` `read_version` and section 7. Per version: a trip's pattern is its ordered `(stop_id, shape_dist_traveled)` from `stop_times.txt` (that is `stpid` and `pdist`); the pid is `shape_id % 100,000`; a shape's dates are its trips' calendar span. Across versions: each one from its first calendar day to the day before the next one's (ADR-009), giving one pattern per pid and day (`DAILY`). Read every published version, not a covering subset (22 of them miss a change in July 2024), and look a ping up by service day, not calendar date: owl trips after midnight run on the evening before's patterns (`notebooks/pattern_stop_tables_prototype.ipynb`). Section 8's `presence` turns that into the days a stop id was in a pattern. In `cta/` since 2026-12-27: `cta.gtfs.load_pattern_stops` and `pattern_stops_on` give a past day's stops for routes 8, 65 and 66 from the committed table, and `scripts/pattern_stops.py` rebuilds it (`specs/pattern-stop-tables.md`).
- Projecting raw pings onto a GTFS shape (`along_shape`) puts the along-shape position about 50 ft past the ping's `pdist`, on old and current feeds alike; read `pdist` as the position, not the projection.

### Tell from coarse pings whether buses stopped somewhere
Tags: `kind:pattern source:mansueto stage:impute topic:thresholds`
- Copy `notebooks/corner_stops_routes_8_66.ipynb` section 2 (`ping_weights`, `traversals`, `seconds_in`). A ping is a sample in time, so give each one the time to the midpoints of its neighbours on the same trip, each half capped at one poll (330 s). Sum those weights over a stretch of `pdist` and divide by the trips that crossed it: that is the mean seconds a trip spends there, with no per-trip interpolation. Dwell shows as a pile-up from about 160 ft before to 70 ft after a stop's `pdist`. A signal piles up pings too, so compare with a signal-only control: the same intersection in the other direction, where no stop exists. Ten weekdays give a standard error of 1 to 3 s at 150 ft.
- Read the largest single 50 ft stretch near the stop as well as the total. A dwell concentrates in one or two stretches at the stop, while a slow turn or a moving queue spreads out, so a band total can match a stop's without one (route 8 northbound's first detour: 15 s total but no stretch over 5 s, against 14 and 27 s with a stop). Where a signal stands at the stop it piles up as much as a dwell does (Orleans & Chicago), and only the total against a signal-only control decides. Put the pile-ups on a map before reading them: on the old route, the 40 s just before the corner was the signal queue, not the far-side stop (`notebooks/corner_stops_routes_8_66.ipynb` section 2b, `docs/2026-11-27-corner-map-and-unreported-days.md`).
- To ask whether a corner was served (ADR-014 rule 2), centre the band on the intersection, not on one stop. A detour that turns at the intersection may never come near a stop on another leg, so a band around that stop measures the wrong thing (`notebooks/corner_stops_routes_8_66.ipynb` section 2b, `docs/2026-11-28-intersection-centre-and-drop.md`).

### Weigh two sources that disagree
Tags: `kind:pattern source:gtfs source:bustracker source:mansueto topic:process`
- Before preferring one value, name the provenance of each: who produced it, how it reached us, and whether it is **observed** (a measurement of the bus), **derived** (computed from an observation plus something else, whose faults it inherits) or **planned** (published ahead, and overtaken by events it did not plan). Say it in the note, the notebook and the report, so a reader can tell which source not to use for what.
- The fields we use:

  | Value | Produced by | Reaches us via | Kind | Good for | Not for |
  |---|---|---|---|---|---|
  | Schedule: GTFS stops, stop distances, calendars | CTA | Transitland Feed Archive snapshots (`data/gtfs/feed_versions/`); the current feed also from `www.transitchicago.com`; the two latest also from Transit Almanac's parquet mirror, value for value (`docs/2026-12-03-transit-almanac-cta-schedule-mirror.md`) | planned, published at least three days ahead | the day a planned new path starts; stop ids and distances (equal to `getpatterns` `pdist` to the foot) | unplanned changes (route 8 left Halsted on 2025-08-04, 13 days before the schedule changed); whether buses stopped; versions Transitland never fetched |
  | `getpatterns` patterns | CTA's Bus Tracker | Bus Tracker API, cached with no date in `data/cta_api_cache/` | reference, today's version only | stop `pdist` for days today's geometry fits | any day before the pattern's last change |
  | Ping lat/lon | the bus's GPS | Bus Tracker's vehicle feed, polled by Mansueto (~300 s, raw day CSVs) and by the Transit Alerts archive (~60 s; 30 s from 2026-11-01) | observed | where buses drove; where they spent time (pattern "Tell from coarse pings whether buses stopped somewhere") | stretches Bus Tracker did not report (gotcha "Bus Tracker stops reporting buses that are off their pattern") |
  | Ping `pdist` | Bus Tracker, projecting the GPS fix onto the pattern it holds for the pid | the same rows as lat/lon | derived | progress along the route while Bus Tracker's pattern is the street being driven; input to our imputation | dating a change from a day's maximum, which single pings set; the odd trip around a change that carries the other pattern (gotcha "A detour keeps the pid and changes its geometry") |
  | Ping time `tmstmp` | the bus's report time | the same rows; Mansueto's raw files truncate it to the minute | observed, coarsened | minute-level timing | anything finer in the raw CSVs (0 to 60 s early) |
  | Mansueto parquet arrivals and `speed_mph` | Mansueto's imputation from ~5-minute pings onto their stop lists | CloudFront parquets | derived | long history at stops the bus passed; arrival times past a detour follow the bus, not Bus Tracker's pattern (within 11 s of GPS on 2025-10-14) | stops on their list that the bus did not pass (lists switched 2024-09-03); `speed_mph` is a ping-interval speed (Rule 6) |
  | Our imputed arrivals | `cta.archive.impute_arrivals` from ping `pdist` and `getpatterns` `pdist` | the run-level views | derived | arrivals inside one geometry period | inherits the `pdist` faults on changeover days and the gaps on unreported days |

- Worked case (`docs/2026-11-23-stop-validity-review-driving-and-corners.md`). For the 2025 detours, the schedule (planned) and ping positions (observed) agreed on every day a new path started. Our longest-`pdist`-per-calendar-day statistic, on a derived field, dated the same changes a day early or one to two days late. Bus Tracker measured 99% to 100% of pings along the path driven, and one trip set each differing date (`docs/2026-11-23-longest-pdist-dating.md`). So: date planned changes from the schedule, check them and catch unplanned ones with positions, and never date anything from `pdist` (ADR-014).

### Record a durable fact
Tags: `kind:pattern topic:process`
- A measurement: `/finding` writes a dated `docs/` note (`docs/2026-11-04-mansueto-data-edge.md` is the shape). A gotcha or a pattern: `/finding` appends here. A choice future work must respect: `/adr`. A step every task follows: the skill file. CLAUDE.md holds only rules an agent acts on.

### Read the archive v2 manifest
Tags: `kind:pattern source:archive stage:fetch`
- Copy MisterClean/gtfsrt-dashboard `src/engine/chicago.ts` `chicagoPointer` and `chicagoManifest` (MIT; keep the attribution as `cta/archive.py` does for the scorecard). It checks each level before using it:
  - the pointer: `manifest_version` 2, `path` equal to `positions/manifests/<sha256>.json`, a byte count;
  - the manifest: `manifest_version` and `schema_version` 2, `timezone` `America/Chicago`, `format` `parquet`, no repeated date;
  - each `files.<mode>`: `path` built from the date and SHA-256, `schema_version` 2;
  - `known_gaps` per mode, sorted, with a reduced-polling flag from the note's prefix.
- It downloads each day file whole and verifies the SHA-256 before reading, and keeps one manifest for a whole run. Days are Chicago calendar dates, listed newest first. Their tests: `tests/archives.test.mjs`. Field list and today's gaps: `docs/2026-12-03-gtfsrt-dashboard-review.md`.

### Join an archive bus run to its GTFS trip
Tags: `kind:pattern source:archive source:gtfs stage:view topic:identifiers`
- Copy MisterClean/gtfsrt-dashboard `crates/core/src/cta.rs` `bus_trip_matches` (MIT; Rust, so port the rules, not the code). Match the archive's (`sched_start_date`, `sched_start_sec`, `pid`) to the one active trip on that date and route with that first scheduled departure and pid (`pattern_number`, the last five digits of `shape_id`). Accept only a unique match.
- Two fallbacks:
  - An unknown pid is corroborated by a unique first or last stop headsign at that departure.
  - A shape that starts 90 m or more before the first pickup may match a tracker start up to 180 s earlier, if the implied pace fits the timetable's.
- Measured case: 6.6% of current CTA trips start past the shape's start. Their `sched_start_sec` is 9 to 176 s before the timetable's first departure, near-constant per pid. The exact key misses them all, and the fallback's 90 m floor and pace test leave about 530 a day unmatched (`docs/2026-12-03-transit-almanac-lead-in-join-scan.md`). A port should key on the time at the pattern's start, or accept a start up to 180 s early with one candidate, and be tested on routes 82, 56, 20 (short lead-ins), 24 and 8 (pace) and 3 (pid 18415).
- Never use observed times to pick the trip, or early and late service stops being measurable. Rules and constants: `docs/2026-12-03-gtfsrt-dashboard-review.md`. Read the dated GTFS version in force for the service date (pattern "Read the stop list a pattern had on a past date").

### Run Transit Almanac on CTA days
Tags: `kind:pattern source:archive stage:view topic:metrics`
- Use Playwright's Chromium (preinstalled; `require('playwright')`) with `proxy: { server: process.env.HTTPS_PROXY }`, and `chromium.launchPersistentContext(<scratchpad>/profile, …)`. The persistent profile keeps the analysed days (the app stores results in the browser), so later scripts can open pages without re-analysing. Write the script with the file tool, not a shell heredoc.
- Open `https://transitalmanac.app/?source=chicago-transit-alerts&feed=cta-bus&from=YYYY-MM-DD&to=YYYY-MM-DD&days=wk` (`days=wk` keeps weekdays) and click the button named `Analyze N days`. It is finished when no `Cancel`/`Stop` button and no "Analyzing" text remain; the first progress text is not the end. Five CTA bus weekdays (132 MB) took under ten minutes.
- A route is `&view=route&route=<rt>`. Switch direction by clicking its "To <terminal>" text. Each `Download CSV` button gives an export: speed profile, one day's trips, and stops and hours per direction. Their numbers are in metres and seconds, whatever the header says (`docs/2026-12-03-transit-almanac-route-66-run.md`).
- Hosts: `transitalmanac.app`, `data.transitalmanac.app`, `data.chicagotransitalerts.app`; the basemap (`tiles.openfreemap.org`) sometimes fails to draw in headless Chromium, which costs only the streets under the map. Keep outputs in the scratchpad, not `data/`, and label every figure as the app's (derived), not ours.
