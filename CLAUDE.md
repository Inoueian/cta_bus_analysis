# CTA Bus Wait & Travel Time Explorer — agent guide

Read this first. It is the contract for any agent (or human) working in this repo.
Project goals are in README.md and do not change here. Backlog is TODO.md. Decisions are DECISIONS.md.

## What this project is

Empirical wait-time and travel-time distributions for CTA bus routes, from historical bus positions,
served to riders as a static web app (Phase 2) with scheduled refresh (Phase 3). Two side quests
(DLSD express, Michigan Ave bus lane) reuse the same pipeline.

## Data sources (see ADR-001, ADR-004)

| Source | What it is | Use it for |
|---|---|---|
| Mansueto StopWatch parquet (`trips_<PID>_full.parquet`) | Imputed stop arrivals from ~5 min pings, history from ~2022 to **2026-07-28**, frozen since (ADR-007; re-measure before assuming otherwise) | History before 2024-07-08, the cross-check of the raw pings, the side quests, labelled as Mansueto's imputation; no overlap with the archive (the raw CSVs below do). Not Phase 1's source where raw files exist (ADR-023; the reader picks the raw view from 2024-07-08): two known faults, route 8 Saturdays from 2025-12-27, route 65 Sundays and weekdays from 2026-06-07 |
| Transit Alerts position archive (`data.chicagotransitalerts.app/positions/`) | Raw Bus Tracker positions, ~60 s fixes (30 s from 2026-11-01), history from 2026-09-28, nightly | Everything from Oct 2026 on, stop-level imputation, incidents. The primary live source |
| Mansueto raw day CSVs (`full_day_data/YYYY-MM-DD.csv`, same bucket) | Raw Bus Tracker positions, ~300 s pings, minute timestamps, no manifest; declared coverage 2024-07-08 to 2026-10-27 less 21 missing days (2026-07-28 to 08-12 and five in Sep/Oct 2026), stalled since (ADR-009, ADR-023, `cta/calendar.py`, `docs/2026-11-06-mansueto-raw-positions.md`); older files back to 2022-05-19 exist outside it (`docs/2026-11-10-mansueto-raw-day-profile.md`) | Phase 1's Mansueto history from 2024-07-08 (ADR-023, ADR-025: `scripts/route_run_level.py --source mansueto_raw` builds whole service days of routes 8, 65 and 66 from route cuts; `specs/raw-ping-rebuild.md`), the 2026-08-13 to 2026-09-27 hole, the 25-day overlap cross-check; read through our imputation with stops from the dated tables, never for freshness |
| CTA Bus Tracker API `getpatterns` | Stop list per pattern with `pdist` (feet along pattern) | Stop pdist for imputation, direction labels. Cached on disk; 10k calls/day cap |
| GTFS | Schedules; past versions via Transit.land (ADR-013) | Dated pattern stop tables (ADR-024; `cta.gtfs`, committed as `notebooks/routes_8_65_66_pattern_stops.csv.gz`): stop distances, pid as `shape_id % 100,000`. Not excess wait or on-time: those are left to Transit Almanac (ADR-016) |

Every position source must produce the same **run-level view** (ADR-003), with `source` and `bracket_gap_s` telling 60 s arrivals from 300 s ones (ADR-009). Downstream code never reads a
source-specific schema. The **stop-level view** is not a stored table: it is run-level rows grouped by (`route`, `direction`,
`stop_id`), every pattern of the direction pooled. Analyses take one source per route and service date (archive, then raw
CSVs, then Mansueto parquet, by declared coverage), and a stop belongs to a pattern from a measured date (ADR-011;
`specs/run-level-reader.md`, `specs/mansueto-stop-validity.md`).

Source gotchas (the Cloudflare 403 on the archive, Mansueto wall-clock times, the stale `rt_to_pid.csv`,
the getpatterns budget) and patterns to copy live in `docs/playbook.md`, found by tag:
`grep -n 'Tags:.*source:<x>' docs/playbook.md`. Read the matching entries before touching a source (Rule 6).

## Layout

```
cta/            importable package: ingestion adapters, cleaning, imputation, views, QA (tested)
scripts/        CLI entry points (thin; argparse + call into cta/)
notebooks/      exploration and figures only; no logic that anything else imports
specs/          one markdown spec per unit of work (see "Working from specs")
tests/          pytest; synthetic or tiny real fixtures; no network
data/           local caches, gitignored
docs/           dated measurement notes plus docs/playbook.md (tag vocabulary, note index, gotchas, patterns);
                docs/vault-inbox/ stages the owner's vault notes until `/finding` migrates them (never cite it)
```

`cta/` is the only import surface (ADR-005): one module per data source plus the shared layers (views,
calendar, QA, helpers). The docstring of `cta/__init__.py` lists every module, and each module's docstring
says what it holds. It imports from the repo root without installing (`tests/conftest.py`, scripts and
notebook import cells put the root on `sys.path`) or via `pip install -e .`. The JSON snapshots `cta/`
reads stay under `notebooks/`. Do not add importable code under `notebooks/`.

## Conventions

- Python 3.11+ and pandas 3 (ADR-020; `str` in a spec schema is pandas 3's `str` dtype). `pip install -r
  requirements.txt`. DuckDB for anything over ~1M rows; return pandas DataFrames at function boundaries so
  notebooks stay pandas-native.
- Identifiers (`route`, `pid`, `stpid`, `vehicle_id`) are strings everywhere. Timestamps are tz-aware
  UTC in storage, converted to `America/Chicago` only for bucketing and display.
- Every threshold is a named module constant with a one-line comment giving the evidence
  (e.g. `MAX_BRACKET_GAP_S = 180  # scorecard profiling: longer gaps hide stand-stills`).
- Every new pipeline stage emits a QA table (rows in, rows out, reason counts). Tests assert on it.
- Figures: `notebooks/cta_analysis.mplstyle` (palette: ADR-012; series colors from the cycle, never ad hoc hexes); minutes-per-mile on the y axis for corridor speed.
- Holiday / outage exclusions live in one calendar file (`cta/calendar.py`), never inline.
- When sources disagree, state each value's provenance (who produced it, how it reached us; observed, derived or
  planned) before preferring one, in notes, notebooks and reports: playbook pattern "Weigh two sources that disagree".

## Commands

```
python -m pytest -q         # all tests; must pass before any commit
pytest tests/test_x.py -k y # one test
python scripts/<name>.py -h # every script documents itself
python scripts/qa.py        # fixture QA tables against tests/fixtures/qa_baseline.csv (`/qa`); a diff is a behaviour change
```

A `git commit` that is blocked hit `.claude/hooks/precommit.sh` (pytest, rules 4 and 5); fix what it reports.

## Rules

1. **No unreviewed LLM prose reaches app users** (ADR-002). Numbers computed by our code are fine.
2. Never change a published threshold or exclusion without updating the spec, the QA table and
   DECISIONS.md if it is a decision.
3. Tests and CI never download archive days; they read committed fixtures in `tests/fixtures/`, built with
   `/fixture`. One archive day per fixture file; a spec needing more lists each day and why. Fixture budget:
   under 1 MB per file (5 MB with a reason in the spec), 20 MB for `tests/fixtures/` in total.
4. Do not write to `data/` from tests. Do not commit anything under `data/`.
5. Secrets come from `.env` (gitignored). Never print `CTA_API_KEY`.
6. Before using a source, read its playbook gotchas (Data sources, above). Mansueto `speed_mph`, for one, is a
   ping-interval speed, not stop-to-stop: never compare it with imputed speeds (playbook "Mansueto `speed_mph`
   is a ping-interval speed").
7. A refactor leaves every QA table and the run-level view identical on the committed fixtures and edits no
   test assertion. If a number moves, it is a behaviour change and needs a spec.

## Working from specs

Non-trivial work starts as `specs/<slug>.md` (template: `specs/TEMPLATE.md`): the question, inputs,
outputs with schemas, thresholds, acceptance tests and what is out of scope. `/spec` writes and reviews
specs, and only the owner marks one `ready`. `/implement` builds only a `ready` spec; its skill file
(`.claude/skills/implement/SKILL.md`) is the process: gate, tests first, QA table, TODO.md and
DECISIONS.md updates, report.

Every active TODO.md item ends with a spec marker: `Spec: specs/<slug>.md (draft|ready|done)`,
`Spec: to write`, or `No spec: <reason>` (exploratory, applies existing code, documentation, ADR).
`/todo` owns that file's shape.

Exploratory analysis (figuring out what the data looks like) does not need a spec. It needs a
notebook with a markdown "Findings" cell at the end, and any durable finding recorded with `/finding`
(a dated `docs/` note for a measurement; a `docs/playbook.md` entry for a gotcha or a pattern).
