# Archive v2 files hold the v1 rows exactly, and reduced-polling days are as fine as October's (measured 2026-12-31)

Tags: `kind:measurement source:archive stage:fetch stage:clean topic:fixtures`

Measured to settle the choices the TODO.md Foundation item "Archive adapter reads the v2 manifest and parquet day files"
leaves to its spec (`specs/archive-v2-manifest.md`): whether the committed v1 fixture can be replaced, how the reader treats
the new column types, and whether a "Reduced polling" window should drop pairs as an outage does.

## Measurement

- Pointer and manifest by `curl`: manifest `21761f0e…c2eb3`, 316,965 bytes, `generated_at` 2026-12-30T08:40Z.
- Bus day files 2026-10-29, 11-04, 11-05, 11-12 and 12-29, each checked against its SHA-256, and the v1 file of 2026-10-29,
  which still resolves (39,299,129 bytes, SHA-256 `c0ec2098…` as in the fixture manifest).
- A scratch copy of the repo with a prototype v2 reader (not committed) ran the pair and imputation stages and the test suite.
  Reduced polling was measured on 69 pids: the 45 Michigan kept pids and the 24 `getpatterns_ok` pids of routes 8, 65 and 66.

**Same rows in v1 and v2**, 2026-10-29, compared both ways with `EXCEPT ALL` after casting to `cta.archive.BUS_SCHEMA`:

| | Rows | Only in v1 | Only in v2 |
|---|---|---|---|
| Whole day | 1,083,422 | 0 | 0 |
| The 45 fixture pids | 118,995 | 0 | 0 |

**Fix pairs on the reduced-polling days**, dropping pairs in every `known_gaps` window or in outages only:

| Day | Polling | Pairs in | Kept, every window | Kept, outages only | Arrivals, every window → outages only |
|---|---|---|---|---|---|
| 2026-11-04 (Wed) | 30 s, reduced from 09:00 | 240,380 | 80,185 | 237,318 | 40,962 → 149,580 |
| 2026-11-05 (Thu) | 30 s, reduced to 14:36 less 01:00 to 06:00, outage to 16:37 | 226,596 | 127,032 | 223,641 | 62,226 → 133,764 |
| 2026-10-29 (Thu) | 60 s | 181,008 | 180,302 | 180,302 | 164,157 |
| 2026-11-12 (Thu) | 30 s | 347,578 | 346,702 | 346,702 | 162,388 |

**Seconds between the fixes of a kept pair**, outages only:

| Day | Median | 90th percentile | 99th percentile | Pairs over 180 s, share of pairs in |
|---|---|---|---|---|
| 2026-11-04 | 31 | 71 | 144 | 1.14% |
| 2026-11-05 | 30 | 62 | 140 | 1.08% |
| 2026-10-29 | 60 | 75 | 90 | 0.25% |
| 2026-11-12 | 30 | 44 | 60 | 0.14% |

## Facts confirmed

- **The v1 fixture can be replaced without moving a number.** A parquet cut of the same 45 pids gives the same 103,364-row
  run-level view, value for value, and the same `/qa` rows. It is 1,479,416 bytes against 3,786,483. The bytes were the same with
  one and with four DuckDB threads (2.0.1).
- **Two column types differ.** `heading` and `sched_start_sec` are `BIGINT` in the files and `DOUBLE` and `INTEGER` in
  `BUS_SCHEMA`. The twelve names and types are the same in all 93 bus files, and no
  column of any of them holds a null (parquet footers, read by range request; no day file downloaded).
- **The manifest is consistent over all 93 bus days**, 2026-09-28 to 2026-12-29: none missing, newest first, every path built from
  its date and SHA-256, every `ts_min` and `ts_max` inside the Chicago day, `schema_version` 2. 1,634.6 MB in total, 24.7 MB at most.
- **Reduced polling loses some polls, not the period.** Those days' median and 90th percentile spacing is no worse than a normal
  60 s day's. Their long tail is: pairs over 180 s are about four times as common as on 2026-10-29, and the cap already drops those.
- **There are still 13 `known_gaps` windows**, as on 2026-11-19, three of them "Reduced polling". The latest ends on 2026-11-05.
- **A parquet placed directly in `tests/fixtures/` breaks the Mansueto tests.** `cta.mansueto.parquet_files_for_pid` reads every
  `*.parquet` in the folder it is given when it holds no `trips_<pid>_full.parquet`. In a subfolder it is not found, and the suite passes.
- **One day is cheap to load**: 0.6 to 1.0 s for 1.1 to 2.2 million rows.

## How to re-check

```
BASE=https://data.chicagotransitalerts.app
MANIFEST=$(curl -s $BASE/positions/index.json | jq -r .path)
curl -s $BASE/$MANIFEST | jq '.coverage, [.known_gaps[] | select(.note | startswith("Reduced polling"))]'
```

A new "Reduced polling" window is another day to compare as above. For the row comparison, `EXCEPT ALL` the v1
`.ndjson.gz` and v2 parquet of one day in DuckDB, while the v1 files still resolve.
