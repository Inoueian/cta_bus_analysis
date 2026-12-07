---
name: spec
description: Write or review a spec in specs/ from a TODO item or a one-line ask. Use when the user says "spec this", "write a spec for", "review the spec", or names a TODO item that has no spec yet. Produces specs/<slug>.md from specs/TEMPLATE.md with status draft; a review returns a checklist of gaps.
---

# /spec — write or review a spec

Arguments: a TODO.md line, a sentence, or a path to an existing `specs/*.md` to review.

## Before writing

1. Read `CLAUDE.md`, `specs/TEMPLATE.md`, the TODO.md item this spec serves, and the most recent `done`
   spec of the same kind (an adapter spec for an adapter, a view spec for a view). In the header, quote only the
   item's name and its TODO.md section. The name is the item's text up to the first `: `, ` — ` or `. ` outside
   brackets ("Travel-time distribution", "Event days"), the phrase the repo already cites items by
   (`TODO.md Foundation, "Local mirror of the archive's bus day files"`). Never quote the whole item or its spec
   marker, which go stale as the item is reworded and the status changes.
   Find the spec of the same kind by tag, not by guessing: `grep -ln 'Tags:.*stage:view' specs/*.md`
   (vocabulary in `docs/playbook.md`).
2. Read the ADRs the item touches (DECISIONS.md). A spec never contradicts an Accepted ADR; if it must, it says so under Open questions and proposes a new ADR.
3. Look for prior art before inventing. Run these and read what they find, rather than designing from memory:

   ```
   grep -n '^def \|^class ' cta/*.py          # every helper that exists today
   grep -rn '<keyword>' cta/ docs/ specs/     # one grep per noun in the TODO item
   grep -n 'Tags:.*source:<x>' docs/playbook.md docs/*.md specs/*.md   # one grep per source and stage the item touches
   ```

   Read every playbook gotcha and pattern the tag grep returns before writing Method; a `kind:pattern`
   entry is usually the "Prior art to copy" line. A gotcha the spec must handle goes in Method or
   Thresholds with the playbook heading cited.

   Reference by file and function rather than re-deriving. The scorecard pipeline cited in ADR-004 and the
   helpers in `notebooks/*.py` count as prior art.
4. If a fixture is needed and none exists under `tests/fixtures/`, the spec's Fixtures section must say how to build it, from what public file, with what cut, and its expected row count (marked as an estimate until measured). `/fixture` builds it from that row.
5. Find the lines that will go stale when the spec lands:

   ```
   grep -rnF -e 'specs/<slug>.md' -e '<TODO item name>' docs/ TODO.md README.md cta/ scripts/
   ```

   The item name is the one step 1 quotes; `-F` because names hold `(`, `[` and `.`. Every line that describes this work as still to come ("nothing in `cta/` does it yet", "until Method N
   lands") goes in the Outputs table's Docs row, by file and heading, so `/implement` updates it.

## Writing

Fill every section of the template, including the `Tags:` line (one `kind:spec`, then the `source:`,
`stage:` and `topic:` tags from `docs/playbook.md`; no new tags from a spec). The parts people skip are
the ones that matter:

- **Method** opens with `Prior art to copy: cta/<module>.py <function or stage>; tests/test_<module>.py <test>`
  so the implementer mirrors a shape instead of designing one. If nothing fits, write "none" and say why.
- **Method steps are instructions.** Number them. Each step opens with what the code does, in a sentence an
  implementer can act on; its evidence and history follow as a short citation (the `docs/` note, the playbook
  heading, "owner, date"), not as inline paragraphs. Measurements belong in the Thresholds table's Evidence
  column or the cited note. Reading only the instruction sentences should be enough to build the right thing.
- **A stated scale comes with a budget.** If Method says how much a call handles (rows, days, a route over
  months), give the time it may take at that size; `/implement` measures and reports it. Otherwise leave the
  scale out.
- **Preparatory refactor** (the line after prior art) stays only when existing code must be reshaped before
  the new work fits: name each file and function that moves, and what it moves into. It preserves behaviour
  (CLAUDE.md rule 7) and `/implement` commits it on its own, before the feature. If it would touch more
  files than the feature itself, or change the ADR-003 columns or the `cta/` import surface, it is its own
  spec (shape: `specs/split-cta-api.md`), and this one waits for it.
- **Outputs** need a schema (column names and types) and a grain (one row per what). "A DataFrame" is not a schema.
  `str` in a schema means the dtype `Series.astype(str)` gives under the installed pandas: `object` under pandas 2;
  under pandas 3 its `str` dtype, a `StringDtype` that stores missing values as NaN, which is not `pd.StringDtype()`
  (`string`, missing as `pd.NA`; playbook "pandas 3 turns None into NaN in a string column"). Tests compare with
  `pd.Series(["x"]).astype(str).dtype`, as `tests/test_waits.py` does, never with a dtype written out. Write
  `object` only for a column that must hold `None`.
- **A QA table's grain names its keys at every stage**: either every key of the function's input gets a row at
  each stage (one with 0 in and 0 out when none of its rows reach it), or only the keys that reach that stage.
  Also give the row order. The `/qa` baseline pins whatever the code does, so leaving it open leaves it to the implementer.
- **Thresholds** need a value and evidence, or the word "unknown" and a plan to measure it. Name each as a module constant.
  The Evidence cell opens with one sentence the implementer can paste as the constant's comment (CLAUDE.md: a
  one-line comment giving the evidence); measurements and citations follow it.
- **Acceptance tests** must be runnable offline against a committed fixture. One item per test function,
  starting with its name (`test_...`) and its fixture path or "hand-built". Under it, one sub-bullet per case:
  *input → expected. Pins:* the Method step, threshold or rule it checks. *Catches:* the wrong implementation
  it rules out, in one clause. Write *Catches* wherever the check is not self-evident; schema, dtype and
  reason-sum cases may leave it out. A reviewer should be able to tell, from the case alone, what it checks
  and what would make it fail. Include at least one analytic case (a hand-built input with a known answer)
  and one QA-table case (reason counts sum to rows_in − rows_out).
- **Parametrize only a whole function.** Pytest parametrizes a test function, not one of its cases. Ask for "a
  parametrize row each" only when every case of the function is such a row; where a function mixes kinds of
  case, write "in turn" (the implementer loops), or give the rows an acceptance item of their own.
- **Hand-built inputs are complete.** State the defaults once, above the first item (route, source, service
  date, pattern and rank, keyword arguments); a case names only what differs. Every field that decides
  whether a row survives an earlier step (a date cut, a source hold, a last-stop rule) is a default or named
  in the case, so no case passes or fails on a value the spec left to the implementer.
- **Every Method step is pinned.** Each numbered Method step, threshold and new exclusion is named by at
  least one case's *Pins*. A requirement no case pins can be missed with the suite green: add a case or cut
  the requirement.
- **One step per test function.** The hand-built cases of a test function pin one Method step or stage; a
  function whose cases pin several is two functions. The fixture test and the QA-table test may span stages.
- **Numbers in acceptance tests are requirements unless marked.** Mark a number you have not measured on the
  committed fixture as `~N` or "(estimate; measure, then pin)". `/implement` may correct only marked numbers;
  an unmarked number it cannot meet becomes an xfail and a report line, so mark every count, size and ratio
  you are guessing. The Fixtures section says how each unmarked number was obtained: measured on the committed
  fixture by code other than the implementation (name it: a prototype, a direct pandas pass), or derived from the
  Method's formulas (by hand or by a script). A number with neither is an estimate.
- **Changed assertions.** A spec that changes what existing code does lists, at the top of Acceptance tests,
  each existing assertion that changes: file, test, old value → new value, and "No other test moves"
  (CLAUDE.md rule 7). `/implement` edits exactly those. A spec that changes no existing behaviour omits the list.
- **Out of scope** lists the helpful things an implementer must not do.
- Status is `draft` when written by an agent. Only the owner flips it to `ready`.

Size a spec by its work, not its lines: one module (one adapter, one view, one script) and about eight
test functions; the cases under a test function are not capped, since they all pin one step. A spec that
needs more is two specs, split by module, not by feature. There is no line cap (why:
`docs/2026-11-05-model-routing.md`, "Spec size"). What an implementer misses is a requirement no case
pins or an instruction buried in background, which the rules above address.

## Reviewing

Return a checklist, each line pass or gap with the fix:

- [ ] Question states a rider- or analysis-facing outcome, not a mechanism.
- [ ] Method names prior art to copy, by file and function, or says why none fits.
- [ ] Each Method step opens with the instruction; evidence sits in Thresholds or a cited note, not inline.
- [ ] A preparatory refactor, if any, names its files and functions and is smaller than the feature; otherwise the line is gone.
- [ ] The header quotes the TODO item's name (Before writing, step 1) and section only, with no spec marker.
- [ ] Every output has schema and grain (`str` as Writing defines it); identifiers are strings; timestamps tz-aware UTC.
- [ ] Each QA table says which keys get a row at every stage, and in what order.
- [ ] The Docs row lists every line that describes this work as still to come (Before writing, step 5).
- [ ] A scale stated in Method has a time budget.
- [ ] Every threshold has evidence or is marked unknown, and its Evidence opens with a one-line comment for its constant.
- [ ] Every acceptance item starts with its test function name, names its fixture, and is offline.
- [ ] Every case reads alone: input → expected, *Pins*, and *Catches* where the check is not self-evident.
- [ ] Hand-built defaults are stated once; no case depends on a route, source, date or rank the spec leaves open.
- [ ] Every Method step, threshold and new exclusion is pinned by at least one case.
- [ ] Each test function's hand-built cases pin one Method step or stage (fixture and QA-table tests may span them).
- [ ] "A parametrize row each" appears only in test functions whose every case is such a row.
- [ ] Every number in an acceptance test is measured on the fixture or marked as an estimate, and Fixtures says how each unmarked one was obtained.
- [ ] A spec that changes existing behaviour lists its changed assertions; no other assertion moves.
- [ ] A QA-table test exists.
- [ ] Out of scope is non-empty.
- [ ] No conflict with Accepted ADRs; CLAUDE.md rules 1–6 respected.
- [ ] One module and about eight test functions, or split by module.
- [ ] TODO.md item exists and will link to this spec.
- [ ] `Tags:` line present, every tag in the `docs/playbook.md` vocabulary, exactly one `kind:`.
- [ ] Every playbook gotcha matching the spec's `source:` and `stage:` tags is handled or cited.

## After

- Add the spec path to the TODO.md item as `/todo` describes (`Spec: specs/<slug>.md (draft)`).
- Do not implement. That is `/implement`, and only from a `ready` spec.
- Report: the path, the open questions the owner must answer, every number marked as an estimate, and any TODO or ADR edits made.
