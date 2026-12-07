# Spec: <short title>

Status: draft | ready | in progress | done
Owner: <you>  ·  Date: YYYY-MM-DD  ·  TODO item: <section> — "<the item's name: its text up to the first ': ', ' — ' or '. ' outside brackets; never its spec marker>"
Tags: `kind:spec source:<archive|mansueto|bustracker|gtfs> stage:<…> topic:<…>   (vocabulary: docs/playbook.md)`

## Question

One paragraph. What rider- or analysis-facing question does this answer? Why now?

## Inputs

| Input | Where | Schema / keys | Notes |
|---|---|---|---|
| e.g. archive day file | `data/archive/bus-YYYY-MM-DD.ndjson.gz` | fields per `index.json` | SHA-256 verified |

## Outputs

| Output | Path / function | Schema | Grain |
|---|---|---|---|
| e.g. run-level view | `cta.views.run_level(...)` → DataFrame | ADR-003 columns | one row per (run, stop) |
| e.g. QA table | second value `cta.<module>.<function>` returns | `["route"] + cta.qa.QA_COLUMNS` | per stage, one row per route of the input and reason; a route none of whose rows reach a stage gets one row, 0 in, 0 out (or: only routes that reach it); ordered by stage, then route |
| Docs | `cta/__init__.py` (its module list, for a new module), and each line that calls this work still to come (`grep -rn 'specs/<slug>.md'`), by file and heading | — | — |

## Method

Prior art to copy: `cta/<module>.py` `<function or stage>`; `tests/test_<module>.py` `<test>`
(or "none" and why).

Preparatory refactor: `cta/<module>.py` `<function>` is extracted into / moved to `<where>`; no behaviour
change (CLAUDE.md rule 7). Delete this line if existing code needs no reshaping. It is the only thing that
lets `/implement` restructure files the Outputs table does not name.

Numbered steps. Each opens with what the code does; evidence goes in the Thresholds table or a cited
`docs/` note, history in a short citation ("owner, date"). Name every threshold. Reference prior art
(e.g. scorecard.sql step numbers) rather than re-deriving. Every step is pinned by an acceptance case.
If a step states how much a call handles, give the time it may take at that size, or leave the size out.

## Thresholds and exclusions

| Name | Value | Evidence (first sentence: the constant's one-line comment) | Sensitivity if changed |
|---|---|---|---|

## Fixtures

Every committed file the acceptance tests read, built with `/fixture`. Existing ones: path only.

| Fixture | Built from (public file) | Cut | Rows / bytes | Builder |
|---|---|---|---|---|
| e.g. `tests/fixtures/archive_2026-10-29_<label>.ndjson.gz` | archive day `positions/bus/2026/10/2026-10-29.ndjson.gz` | pids in `<file>` | ~N rows (estimate; measure, then pin) | `scripts/build_archive_fixtures.py --day-file` |

How the unmarked numbers in Acceptance tests were obtained: measured on the committed fixture by <code other
than the implementation: a prototype, a direct pandas pass>, or derived from Method's formulas <by hand, by a
script>. A number with neither is marked as an estimate.

## Acceptance tests

Concrete, runnable. One item per pytest function, starting with its name and fixture; under it one
sub-bullet per case: input → expected. *Pins:* the Method step, threshold or rule it checks. *Catches:* the
wrong implementation it rules out (schema, dtype and reason-sum cases may leave it out). Every Method step
is pinned by at least one case, and a test function's hand-built cases pin one step (the fixture and
QA-table tests may span them). Every number is a requirement unless marked `~N` or "(estimate; measure,
then pin)"; `/implement` may correct only marked numbers. About eight test functions at most; split the
spec by module otherwise. Ask for "a parametrize row each" only when every case of the function is such a
row (pytest parametrizes whole functions); otherwise write "in turn".

Changed assertions (only when the spec changes what existing code does; delete otherwise):
`tests/test_<x>.py` `test_<y>` asserts <old value> → <new value>. No other test moves (CLAUDE.md rule 7).

Hand-built defaults: route `<r>`, source `<s>`, service date `<D>`, pattern `<p>` at a rank below its last
(every field that decides whether a row survives an earlier step; a case names only what differs).

- [ ] `test_<name>_known_case` (hand-built):
  - a trip with fixes at pdist 0 and 1,000 ft, 60 s apart → reaches stop S (pdist 250 ft) at 15 s ± 1 s.
    *Pins:* Method 3. *Catches:* taking the nearer fix's time (0 s) instead of interpolating.
- [ ] `test_<name>_rows` (`tests/fixtures/<x>`):
  - the fixture → N rows, columns [...] with their dtypes. *Pins:* Outputs.
- [ ] `test_<name>_qa` (`tests/fixtures/<x>`):
  - the fixture → reasons [...], summing to rows_in − rows_out per stage. *Pins:* Method 2's exclusions.
- [ ] `test_<name>_fixture_size` (`tests/fixtures/<x>`):
  - the fixture → ~N rows (estimate; measure, then pin). *Pins:* Fixtures.

## Out of scope

Bullets. What an implementer must not do, even if it seems helpful.

## Open questions

Things the owner must answer before status becomes `ready`.
