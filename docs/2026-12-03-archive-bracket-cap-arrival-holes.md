# Archive arrivals dropped by the 180 s bracket cap: 347 extra holes on the fixture day, random-arrival waits up to 31% high at the stops they hit (measured 2026-12-03)

Tags: `kind:measurement source:archive stage:impute topic:thresholds topic:metrics`

`cta.archive.fix_pairs` drops a fix pair more than `MAX_BRACKET_GAP_S` (180 s) apart before `impute_arrivals`
runs. The 180 s comes from the scorecard's [T3] speed rule, where a long gap can hide a stand-still. Applied
to arrivals, a dropped pair takes every stop it crossed out of that run. The next headway at each of those
stops then spans two buses' gaps. MisterClean/gtfsrt-dashboard splits the two: 180 s for speeds, 300 s for
stop events (`docs/2026-12-03-gtfsrt-dashboard-review.md`). This note measures what our single cap costs on
the committed archive fixture.

It serves the Phase 1 wait-time item, whose archive half reads these arrivals. The finding is not acted on:
changing the cap, or the view's arrivals, is a threshold change (Rule 2) and needs a spec. On 2026-12-03 the
owner asked for the finding to be recorded without a TODO item for now.

## Measurement

Committed fixture `tests/fixtures/archive_2026-10-29_michigan.ndjson.gz` (45 kept Michigan pids, 60 s polling)
with `tests/fixtures/getpatterns/`. The pipeline is the one `cta.views.run_level_from_archive` runs:
`clean_fixes`, `fix_pairs` with the fixture's `known_gaps` and `max_gap_s` set as below, then `impute_arrivals`.
It ran in memory, wrote nothing under `data/`, and downloaded nothing.

- **Hole**: a pattern stop whose `stop_rank` lies strictly between a run's first and last imputed stop, with no
  arrival for that run.
- **Wait**: per (`route`, `rtdir`, `stpid`), arrivals 06:00 to 19:59 Chicago time pooled over the day's kept
  pids. Headways are the positive differences of the sorted times. A stop needs at least 20 headways. The wait
  is `Σh² ÷ 2Σh`, the random-arrival wait of `docs/2026-11-20-routes-8-65-66-first-results.md`.

| `max_gap_s` | (run, stop) rows | Holes | Runs with a hole |
|---|---|---|---|
| 180 (today's `MAX_BRACKET_GAP_S`) | 103,364 | 1,144 | 149 of 1,562 |
| 300 (gtfsrt-dashboard's stop-event cap) | 103,726 | 797 | 66 |
| no cap | 104,351 | 470 | 30 |

The 180 s row equals the archive QA note's 103,364. The holes left with no cap come from the other pair rules
([T4] to [T6]), not from gaps.

Random-arrival wait at 180 s compared with 300 s, over 1,296 stops with 20 or more headways under both caps:

- 118 stops change.
- Median change 0.0%, mean +0.49%, 90th percentile 0.0%.
- Maximum +31.2%.

The largest changes (minutes; n is headways):

| Route, direction | Stop | Wait 180 s | Wait 300 s | n 180 s | n 300 s | Change |
|---|---|---|---|---|---|---|
| 4 Northbound | `2964` Cottage Grove & 108th Street | 7.52 | 5.73 | 64 | 81 | +31.2% |
| 4 Northbound | `15157` Cottage Grove & 109th Street | 7.52 | 5.73 | 64 | 81 | +31.1% |
| 4 Northbound | `2962` 11000 S Cottage Grove | 7.53 | 5.74 | 64 | 81 | +31.1% |
| 4 Northbound | `17676` Cottage Grove & 111th Street | 7.51 | 5.74 | 64 | 81 | +30.8% |
| 4 Northbound | `2893` 111th Street & Vernon | 7.40 | 5.84 | 65 | 80 | +26.7% |
| 6 Northbound | `5314` 67th Street & East End | 12.10 | 9.67 | 56 | 58 | +25.1% |
| 4 Northbound | `14553` Cottage Grove & 107th Street | 7.08 | 5.74 | 67 | 81 | +23.4% |
| 3 Northbound | `2121` King Drive & 79th Street | 7.44 | 6.25 | 73 | 80 | +18.9% |

The pairs between 180 and 300 s, with no cap applied (116,237 pairs kept):

- 180 pairs in that range.
- `p0` along the pattern at the 10th, 25th, 50th, 75th and 90th percentiles: 2,766, 8,252, 20,335, 44,136 and
  55,097 ft.
- 16.7% start within 3,000 ft of the pattern's start.
- 35.6% moved under 500 ft, which looks like a stand-still.
- On route 4 Northbound (pid 19378) there are 27 such pairs. Their medians are `p0` 2,890 ft, `p1` 7,642 ft and
  192 s, about 4,750 ft at 17 mph. The buses were moving through stops ranks 4 to 9, so these gaps are lost
  reports, not layovers.

## Facts confirmed

- **The cap drops arrivals the archive observed.** At 60 s polling, 0.15% of pairs fall between 180 and 300 s
  (180 of 116,237). They are not spread evenly: they recur at a few stretches, such as route 4 Northbound
  leaving 111th Street. A stop there loses 17 arrivals of 82 in a day.
- **The bias in waits only goes up.** A missing arrival merges two headways, which raises `Σh²` and leaves `Σh`
  unchanged. The day-wide mean moves 0.5%, but a stop-level app shows the stops one at a time, and the worst
  read 19% to 31% high.
- **Raising the cap has its own cost.** About a third of the 180 to 300 s pairs moved under 500 ft. Linear
  interpolation across a stand-still puts a crossing too early, though such a pair crosses one stop at most.
  We have not measured how accurate an arrival interpolated across a 190 s moving pair is.
- **Only archive days are affected.** The raw CSV adapter already uses 660 s (`cta/mansueto_raw.py`, ADR-009),
  and the Mansueto parquet fills every stop. The archive has polled every 30 s since 2026-11-01. No later day
  was measured, so whether 30 s polling shrinks the effect is unknown.
- **Two shapes a fix could take** (not decided; Rule 2):
  - Impute arrivals with a looser cap and keep `bracket_gap_s`, so speed and travel-time analyses still filter
    at 180 s.
  - Keep the cap, and have the wait computation drop a headway that spans a hole inside an observed run, as it
    already plans to for `known_gaps` windows.

## Corrections to earlier notes

`specs/archive-adapter.md` thresholds table, `MAX_BRACKET_GAP_S` row, consequence column: "±1% speed; for
arrival times, a longer gap only widens uncertainty". That gives the cost of a longer cap, but not the cost of
the drop the 180 s cap makes. Dropping a pair removes arrivals and lengthens headways, which raises waits by up
to 31% at the stops above on 2026-10-29. The spec is `done` and was not edited.

## How to re-check

From the repo root with `requirements.txt` installed, run Python with the root on `sys.path`. It reads only
committed fixtures:

```python
import json; from pathlib import Path; import pandas as pd
from cta import archive, bustracker, calendar
FX, DAY = Path("tests/fixtures"), "2026-10-29"
index = json.loads((FX / f"archive_{DAY}_michigan.index.json").read_text())
kept = [str(r["pid"]) for r in json.loads(Path("notebooks/michigan_ave_kept_pids.json").read_text())["pids"]]
stops = bustracker.with_stop_rank(bustracker.pattern_stops_table(kept, FX / "getpatterns"))
con = archive.open_archive_db()
archive.ingest_day(con, archive.day_file_meta(index, DAY), FX / f"archive_{DAY}_michigan.ndjson.gz")
fixes = archive.clean_fixes(con, DAY, kept)
def arrivals(cap):
    pairs = archive.fix_pairs(con, DAY, fixes, known_gaps=calendar.known_gaps(index), max_gap_s=cap)
    return archive.impute_arrivals(con, DAY, pairs, stops)
def holes(arr):
    ranks = stops.groupby("pid")["stop_rank"].apply(set).to_dict()
    return sum(len({r for r in ranks[p] if g.stop_rank.min() < r < g.stop_rank.max()} - set(g.stop_rank))
               for (p, _), g in arr.groupby(["pid", "run_id"]))
def waits(arr):
    t = pd.to_datetime(arr["arrival_time"], utc=True).dt.tz_convert("America/Chicago")
    a = arr.assign(t=t)[(t.dt.hour >= 6) & (t.dt.hour < 20)]
    out = {}
    for k, g in a.groupby(["route", "rtdir", "stpid"]):
        s = g["t"].sort_values(); h = (s - s.iloc[0]).dt.total_seconds().diff().dropna(); h = h[h > 0]
        if len(h) >= 20: out[k] = (h**2).sum() / (2 * h.sum()) / 60
    return pd.Series(out)
a180, a300 = arrivals(180.0), arrivals(300.0)
print(holes(a180), holes(a300))                            # 1144 797
print((waits(a180) / waits(a300) - 1).describe())          # 1296 stops, mean 0.0049, max 0.3119
```

Under pandas 3 these times are stored in microseconds, so take headways with `.dt.total_seconds()`, never
`astype("int64") / 1e9`. If the numbers moved, the fixture, the getpatterns fixture or a pair rule changed:
`/qa` shows which.
