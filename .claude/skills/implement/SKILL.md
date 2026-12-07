---
name: implement
description: Implement a spec from specs/ that is marked ready. Use when the user says "implement specs/<name>.md", "build this spec", or "do the archive adapter spec". Writes a plan, then acceptance tests, then code under cta/ (or the legacy location CLAUDE.md names), runs pytest, emits the QA table, and updates TODO.md. Refuses specs not marked ready.
---

# /implement — build from a ready spec

Argument: a path under `specs/`.

## Gate

1. Read, in this order and nothing else yet: `CLAUDE.md`, the spec, the ADRs the spec cites in
   DECISIONS.md, the prior-art module the spec's Method names and that module's test file, and the
   playbook entries for the spec's tags:

   ```
   grep -n 'Tags:.*kind:gotcha.*source:<x>' docs/playbook.md   # one per source: and stage: tag on the spec
   ```

   Read each matching gotcha (heading to the next `###`). Do not open notebooks unless the spec points at
   one. Do not read other modules until a test fails for want of one.
2. If the spec's status is not `ready`, stop and say so; offer `/spec` to review it. Do not implement a draft because it looks fine.
3. If the spec contradicts itself or an Accepted ADR, stop and ask. Otherwise do not ask; write assumptions down and continue.
   A hand-built case that leaves open a value deciding whether its rows survive an earlier step (a route,
   source, date or rank the spec neither names nor defaults) is not a contradiction: pick a value that lets
   the case test what its *Pins* names, and list it under assumptions.
4. Confirm every fixture the acceptance tests name exists under `tests/fixtures/`. If one is missing and the spec's Fixtures section says how to build it, build it first with `/fixture` (it owns the source-moved guard, the manifest and the deviation table) and carry its deviation table into this skill's report. Never download more than one archive day, and never pass `--refresh` to the getpatterns builder from here: a missing pattern file is added, a committed one is not rewritten.

## Plan before code

Write the plan into the conversation before creating or editing any file:

| Acceptance item | Test function | Fixture | Needs (function or module) |
|---|---|---|---|

Use the spec's test names; if an item has none, `test_<item>`. Below the table, list the files you expect to
create or change: everything the spec's Outputs table names, the files its Preparatory refactor line names
(listed separately), and nothing else. Keep the table; the report
includes it, each row marked done, xfail or open. Then list any Method step, threshold or exclusion that
no case pins: implement it all the same, and name it in the report as untested.

## Order of work

0. **Preparatory refactor, only if the spec's Method names one.** Do exactly the reshaping that line names and
   nothing of the feature. Run `python -m pytest -q`: the whole suite passes, and `git diff tests/` shows
   import and path changes only, no assertion touched (CLAUDE.md rule 7). If the refactor touches cleaning or
   imputation code, also run the playbook pattern "Check that a refactor changed nothing" where a local
   archive day is cached; say in the report if none was. Commit it alone, with a message that names the spec
   and says "refactor, no behaviour change". If a test fails or a QA number moves, the refactor is wrong:
   fix it or revert it, never the test.
1. **Tests first.** One pytest per acceptance item, named as in the plan, in `tests/test_<module>.py`. Each
   case of the item is a block of assertions (or a `pytest.mark.parametrize` row with a readable `id`) headed
   by a comment that carries its *Pins* and *Catches* from the spec, so the test reads alone in review.
   Write *Pins* with the spec's path (`Pins: specs/<slug>.md Method 2`): one test file can hold tests from
   several specs. Run them; they must fail for the right reason (missing function, not import error).
2. **Code.** In `cta/` if it exists, otherwise where CLAUDE.md's layout note says. Copy the shape of the prior-art module the spec names before designing a new one. Thresholds are named module constants with an evidence comment. Identifiers are strings; timestamps tz-aware UTC. DuckDB for anything over ~1M rows; return pandas at function boundaries.
3. **QA table.** Every stage emits rows in, rows out and reason counts. A test asserts the reasons sum to the difference.
4. **Run `python -m pytest -q`** for the whole suite, not just the new file. Fix what you broke in the code,
   not in an existing test. An existing assertion changes only when the spec's "Changed assertions" list names
   it, and then exactly as listed; `git diff tests/` shows no other edit to an existing assertion. Any other
   existing test that fails is a behaviour change the spec did not declare: stop and report it under "spec got
   wrong".
   Then run `/qa` (`python scripts/qa.py`): a diff against the baseline is a behaviour change, recorded only
   when the spec's Thresholds table names it (`.claude/skills/qa/SKILL.md`), never for a refactor.
5. **Script entry point** if the spec names one: thin argparse in `scripts/`, documents itself with `-h`.

## When a test disagrees with the data

- A number the spec marks as an estimate (`~N`, "estimate", "unknown; measure, then pin") may be corrected:
  measure it on the fixture, pin it, and record old value, new value and evidence in the report.
- Every other assertion is a requirement. Never edit it to make a test pass. Keep the spec's value, mark the
  test `xfail` with the reason, and report it under "spec got wrong".
- Three failed fixes on the same assertion means stop: leave it failing or xfail, and report. Do not try a fourth.
- Before finishing, run `git diff --stat tests/` and name in the report every assertion changed after it was
  first written, with why.

## Do not

- Change a threshold or exclusion the spec states. If the data says it is wrong, keep the spec's value, make the test pass or mark it xfail with the reason, and report it.
- Touch notebooks except to update an import path.
- Write to `data/` from tests, commit anything under `data/`, print `CTA_API_KEY`, or add network calls to tests.
- Add rider-facing prose (ADR-002).
- Widen scope into the spec's Out of scope list, even when it is one line away.
- Restructure existing code beyond the spec's Preparatory refactor line. If the work turns out to need a
  reshaping the spec did not name, stop and report that the spec needs the line added; do not fold it into
  the feature commit.
- Fix or tidy something you notice outside the spec. Add it to the backlog with `/todo` and name it in the report.
- Edit a file the spec's Outputs table does not name without listing it in the report with the reason.

## Finish

Run these; paste the first line of pytest's summary into the report:

```
python -m pytest -q
git status --porcelain | grep -E '^.. (data/|\.env)'   # must print nothing
git diff --stat                                        # only the plan's files plus tests/, docs/, TODO.md and the spec
grep -n '^Status:' specs/<slug>.md                     # must read done after step 1 below
```

Then:

1. TODO.md: close the item as `/todo` describes (Done, today's date, spec path, QA numbers). Flip the spec's status to `done` and add the commit or PR reference.
2. Update the lines that describe this work as still to come ("nothing in `cta/` does it yet", "until Method N
   lands"): the spec's Docs row lists them; also run `grep -rn 'specs/<slug>.md' docs/ TODO.md README.md cta/ scripts/`
   and fix any it missed, naming those in the report. Done entries and dated notes are history: leave them.
3. If an implementation choice is one future work must respect, record it with `/adr`.
4. If a durable data finding came up, record it with `/finding` (a dated `docs/` note for a measurement,
   a `docs/playbook.md` entry for a gotcha or pattern).
5. Commit on the working branch with a message that names the spec. Do not open a PR unless asked. The
   commit hook in `.claude/settings.json` re-runs pytest and refuses staged `data/` or `.env` paths; a
   blocked commit is a failed check to fix, not something to work around.

## Report

If the report would list more than two "spec got wrong" items, or the suite cannot get green after
every plan row was attempted, stop there: say the spec needs an owner pass or a stronger model before
more work, and do not keep iterating.

In this order, briefly: assumptions made; the preparatory refactor commit, if any, with its pytest summary line and the local-day comparison or why there was none; files changed, naming any file outside the spec's Outputs table and why; the plan table with each row's state; the Method steps, thresholds and exclusions no case pins, named as untested; the QA table; the time measured at the scale the spec's Method states, if it states one; test results (counts, any xfail and why, any assertion changed after it was first written, each existing assertion changed, checked against the spec's Changed assertions list); anything the spec got wrong or left open. Lead with failures if there are any.
