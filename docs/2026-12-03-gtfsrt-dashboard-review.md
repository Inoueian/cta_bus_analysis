# gtfsrt-dashboard reads our archive's v2 manifest and joins CTA bus runs to GTFS; CTA is not in its validation (measured 2026-12-03)

Tags: `kind:measurement source:archive source:gtfs stage:impute topic:metrics`

The owner asked how https://github.com/MisterClean/gtfsrt-dashboard ("Transit Almanac", MIT) relates to this
project. It is the browser-only successor of the MIT-licensed cta-bus-speed-scorecard by the same author, the
pipeline `cta/archive.py` already follows and credits (ADR-004). CTA bus and rail went in on 2026-12-02 (its pull
requests 105 and 106). Everything below about it comes from reading its code and docs at commit `a38e82b`
(2026-12-02). We ran none of it, so nothing here is a CTA number from their app. It serves three TODO.md items:
the archive v2 manifest (Foundation), excess wait (Phase 3) and the stack ADR (Phase 2). It also turned up one
gotcha of our own: reduced-polling windows (below).

## Measurement

- Their repo: `git clone --depth 1`, then `git fetch --depth=400` for history (80 commits, the first on
  2026-11-06). Files read: `README.md`, `PRODUCT.md`, `docs/architecture.md`, `docs/metrics.md`,
  `docs/validation.md`, `src/engine/chicago.ts`, `src/engine/cta-positions.ts`, `src/engine/archives.ts`,
  `src/engine/worker.ts` (the gap handling), `src/lib/stats.ts`, `crates/core/src/cta.rs`, and the constants at
  the top of `crates/core/src/day.rs` and `crates/core/src/cube.rs`.
- Our archive: `positions/index.json` and the manifest it points to, by `curl` (224,054 bytes, SHA-256
  `bedb52d9…5082a`, `generated_at` 2026-12-02T08:40Z, 65 days from 2026-09-28 to 2026-12-01). No day file was
  downloaded.
- Their CTA timetable mirror `data.transitalmanac.app/compat/v1/schedules.json` was refused by the cloud
  environment's proxy (host not allowed), so what it holds for CTA is not checked (corrected 2026-12-03: the host
  was allowed later that day; the mirror is CTA's GTFS unchanged, in two versions, see
  `docs/2026-12-03-transit-almanac-cta-schedule-mirror.md`).

How it compares with us. Their side is their code and docs, which we read but did not run:

| | gtfsrt-dashboard at `a38e82b` | This repo |
|---|---|---|
| CTA positions | Transit Alerts archive v2 manifest, bus and rail (`chicago.ts` `chicagoManifest`) | The same archive; `cta.archive` reads v1 only |
| History and compute | Archive only (from 2026-09-28); at most 62 days per analysis, computed in the visitor's browser (DuckDB-WASM plus a Rust engine compiled to WASM) | Mansueto parquet from 2022, raw CSVs, archive; computed offline in Python |
| Position along the route | Map-matches lat/lon to the GTFS shape (`trace.rs`); its SQL does not select `pdist` | Ping `pdist` against `getpatterns` `pdist` |
| Stop event | Departure: progress crossing 25 m past the stop (the arrival at a drop-off-only stop or the last stop), linear between fixes; none when the fixes either side are over 300 s apart (`day.rs` `MAX_EVENT_GAP_S`) | Arrival at the stop's `pdist`, linear between fixes; fix pairs over 180 s are dropped before imputation (`cta.archive.MAX_BRACKET_GAP_S`; 660 s on the raw CSVs) |
| Speed interval rules | Scorecard [T1] to [T6]: gaps over 180 s, 80 mph, geometry `2 × GPS + 1,500 ft`, standstill 10 min under 100 ft | The same [T3] to [T6] in `cta/archive.py` |
| GTFS trip join | Built (below) | Planned (Phase 3, excess wait) |
| Waits | Mean random-arrival wait `Σh² ÷ 2Σh`, excess wait, bunching, gaps, wait assessment; frequent service only | Wait distributions (Phase 1); the first results used the same `Σh² ÷ 2Σh`; excess wait in Phase 3 |
| Travel time | First-to-last-stop run time, p10, p50 and p90 by scheduled start hour, main pattern; speeds on 200 m street cells pooled across routes | Stop-to-stop distributions; Michigan Ave segment speeds (ADR-010) |
| Users | Planners (bus lanes, stop consolidation) | Riders |

## Facts confirmed

- **The archive v2 manifest**, as their `chicagoPointer` and `chicagoManifest` enforce and today's manifest
  shows:
  - `index.json` is `{manifest_version: 2, path: "positions/manifests/<sha256>.json", sha256, bytes}`.
  - The manifest has `manifest_version` 2, `schema_version` 2, `timezone` `America/Chicago`, `format`
    `parquet`, `coverage`, `previous_manifest`, `feeds` (field schemas for `bus`, `train` and `metra`), `days`
    and `known_gaps`.
  - `days` is newest first. Each day is a Chicago calendar date with `rows` per mode and
    `files.<mode>` = `{path: "positions/<mode>/YYYY/MM/<date>.<sha256>.parquet", format, schema_version, sha256,
    data_revision, bytes, rows, ts_min, ts_max, vehicle_ts_min, vehicle_ts_max, quality, writer}`.
  - `known_gaps` entries are `{start, end, feeds, note}`, with zoned local times and `feeds` naming the modes.
  - Their reader downloads each day file whole and checks its SHA-256 before DuckDB reads it. Their tests
    are in `tests/archives.test.mjs`.
- **Known gaps of two kinds.** Notes beginning "Reduced polling" mark windows where some polls were dropped. Today
  there are three, 2026-11-04 09:00 to 2026-11-05 14:36 Chicago time with a break from 01:00 to 06:00 on 11-05.
  The others mark no data: Bus Tracker's daily request limit on 2026-10-12 to 10-17, "No polls recorded", a
  deploy, and the memory hang to 2026-11-05 16:37. Their worker treats only the second kind as outages
  (`worker.ts`, `gap.reduced`). A day touched by reduced polling keeps its data and is marked partial
  (`day.rs`, `DayStatus::Partial`). `cta.archive.fix_pairs` drops every pair overlapping any window as
  `spans_known_gap` (playbook gotcha "Archive known gaps include reduced-polling windows").
- **GTFS trip join for CTA bus** (`cta.rs` `bus_trip_matches`):
  - The key is the archive row's (`sched_start_date`, `sched_start_sec`, `pid`) against active trips on the
    same date and route with that first scheduled departure. `pattern_number` takes the pid as the last five
    digits of an eight-digit `shape_id`, which is our `shape_id % 100,000`, applied to every route.
  - An unfamiliar pid can be corroborated by a unique first or last stop headsign at the exact departure.
  - Where the shape starts at least 90 m before the first pickup (`MIN_LEAD_IN_M`), a unique trip can match on
    route, pid and destination. The tracker start may come at most 180 s before the scheduled first pickup
    (`MAX_LEAD_TIME_S`). Covering the lead-in in that time must mean 2 to 15 m/s, and must be within 35% (or
    12 s) of the timetable's pace over the first 180 to 750 m. Any of these vetoes the match: a rival departure
    with the same destination within 30 s, a second candidate, or the trip claimed by another descriptor or
    vehicle.
  - Observed times play no part in choosing a trip.
- **Wait and headway rules** (`docs/metrics.md`, `day.rs`, `cube.rs`, `stats.ts`):
  - They count only stops where the schedule runs every 15 minutes or better (`FREQUENT_HEADWAY_S` 900), and
    only pickup departures.
  - A headway is the gap between consecutive vehicles, set against the scheduled gap of the same trip pair in
    the full schedule, so a missing trip shows as a gap.
  - Excluded: the same vehicle returning; arrivals at the last stop (on loops a layover reads as a short
    headway); headways over both an hour and 4 × the scheduled headway (`MAX_HEADWAY_S` 3600,
    `MAX_HEADWAY_FACTOR` 4.0). Gap shares are therefore labelled "at least".
  - Thresholds: bunched under 25% of scheduled, gap over 150%; wait assessment is at most 3 minutes over
    scheduled.
  - Excess wait is mean wait minus scheduled wait, both `Σh² ÷ 2Σh`.
  - A share from under 20 events is withheld; 20 to 99 is marked low sample (`MIN_EVENTS`, `SOLID_EVENTS`).
- **A static app can read the archive from the browser.** Their production policy lists
  `https://data.chicagotransitalerts.app/positions/` in `connect-src` (`docs/hosting.md`). We did not test the
  archive's CORS headers.
- **CTA is not in their validation.** `docs/validation.md` compares a second implementation with the app on
  Madison and King County only (2026-11-04: speeds within 0.02 mph network-wide, stop events median 0 s apart).
  It has no CTA figures, and CTA support is a day old at this commit.

Using it here: as a cross-check on archive days it is a third, independent method (observed lat/lon, derived
through GTFS shapes), not ground truth (playbook pattern "Weigh two sources that disagree"). Line the
definitions up first: they record a departure 25 m past the stop and allow 300 s gaps; we record an arrival
at `pdist` and allow 180 s. Porting code keeps the MIT attribution, as `cta/archive.py` does for the scorecard.

## How to re-check

Clone `https://github.com/MisterClean/gtfsrt-dashboard` read-only and `git diff a38e82b -- src/engine/chicago.ts
crates/core/src/cta.rs crates/core/src/day.rs docs/metrics.md docs/validation.md`; a change there may move the
facts above. For the manifest, `curl -s https://data.chicagotransitalerts.app/positions/index.json`, follow
`path`, and list `known_gaps` notes; a new "Reduced polling" window adds days to the gotcha.
