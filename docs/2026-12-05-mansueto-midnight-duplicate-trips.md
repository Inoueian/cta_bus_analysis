# Mansueto carries some trips that cross midnight twice, under run ids dated D and D + 1: 0.54% of route 65's runs, 23 to 26 trips a day on routes 8 and 66 (measured 2026-12-05)

Tags: `kind:measurement source:mansueto stage:clean topic:dedup topic:calendar`

Transit Almanac excludes "the same vehicle returning" from its headways, one of the reference points PR #39 moved into the
wait-time item (TODO.md; `docs/2026-12-03-gtfsrt-dashboard-review.md`). Checking how often that happens in our Mansueto view
found something else: most consecutive arrivals of one vehicle at a stop are one trip carried twice, under two run ids that
differ only in their trailing date, minutes apart at the same stops. The run-level view keeps both, and the wait spec orders
arrivals across service dates, so both copies enter one stop's sequence. The owner chose on 2026-12-05 to remove them in the
Mansueto adapter (TODO.md Phase 1, Later). Nothing was changed by this note.

## Measurement

- **Fixture days.** `tests/fixtures/mansueto_2025-10-14_routes8_65_66.parquet` and `..._2025-12-02_...` (Chicago calendar-day
  cuts of the 24 pids), through `cta.views.run_level_from_mansueto_with_qa` as `tests/test_views_mansueto.py` `_build` does.
  A trip is carried twice when two run ids share `run_id[:-10]`, the id without its date.
- **Full trips.** Route 65's seven parquets, service dates 2026-04-27 to 2026-07-27 (840,744 arrivals, 12,048 runs), the view
  `notebooks/route_65_wait_uncertainty.ipynb` builds. Two run ids of one prefix are a duplicate when their dates are
  consecutive and their arrival times overlap; the other 1,606 repeated prefixes are a trip number reused on another day.

| | 2025-10-14 fixture | 2025-12-02 fixture | Route 65, 92 days |
|---|---|---|---|
| Trips carried twice | 26 (routes 8 and 66, 13 each) | 23 (8: 11, 66: 12) | 65 (0.54% of runs, 0.7 a day) |
| Same vehicle and pattern in both copies | all | all | all |
| Arrivals both copies make at one stop | 1,080 (2.0% of rows) | 1,028 (1.8%) | 4,808 (0.57%) |
| Consecutive same-vehicle arrivals at a stop (headway ≤ 2 h) | 847, of which 810 are the two copies | 913, of which 876 | — |
| Those between 23:00 and 00:59 Chicago | 810 | 858 | — |
| Earlier-dated copy starts | — | — | 22:00 to 23:59 (one at 20:00) |

One case: on 2025-12-02, run `89368.010784327970` dated 2025-12-01 and the same id dated 2025-12-02 both arrive at the same 93
stops between 00:00 and 01:07, the copy dated 2025-12-01 1.5 to 8.8 minutes after the other. On route 65, 57 of the 65
pairs are within 30 minutes of each other at the median stop (median 2.1 minutes), and their first and last stops can be hours
apart; the other 8, four of them on the night of 2026-07-04, are 42 to 209 minutes apart at the median.

## Facts confirmed

- **The view keeps both copies.** `cta.mansueto.clean_trips` drops a `duplicate_stop_visit` within one run id; the copies have
  different run ids, and both reach every stop of the pattern.
- **The first results did not see them.** Their headways were built within one service date, and the two copies carry
  different service dates; their windows were 06:00 to 19:59.
- **The wait spec would.** It orders a stop's arrivals across service dates (`specs/wait-time-distribution.md` Method 2), so
  a duplicate puts a phantom bus a few minutes behind a real one, mostly between 22:00 and 01:00. Daytime cells are not
  touched by the copies. The other same-vehicle repeats, 30 and 37 a day between 06:00 and 19:59 on the fixture days (0.08% of
  daytime headways, in 2 to 7 run pairs), are two runs of one vehicle id that overlap in time, which one bus cannot drive: on 2025-12-02, vehicle 8674
  has run `89368.088356193867` (pattern 9368, 08:52 to 10:37) and run `89345.088356194867` (pattern 9345, 09:19 to 10:25),
  4.5 to 27.5 minutes apart at their 64 shared stops; on 2025-10-14, route 66 west, the offsets within one pair run from −113
  to +109 minutes. Whether these are two buses sharing an id or misassigned imputations is not established, so a
  same-vehicle exclusion such as Transit Almanac's could drop a real bus as easily as a phantom one.
- **Travel time and the time series count those trips twice**, with different times at the trip's ends; the size of that
  effect is not measured.
- **Not established**: which copy is right, and why there are two. A likely mechanism is that each copy comes from one day's
  pings, with the stops past them filled by extrapolation (playbook "Mansueto arrivals at the ends of a trip can be
  extrapolated"), which would explain offsets that grow toward a trip's end. It is related to, but not the same as, the next-day
  dating of late-evening runs (`docs/2026-11-21-mansueto-next-day-run-ids.md`), where a run carries one id.

## How to re-check

```python
v = <the fixture view built as tests/test_views_mansueto.py _build builds it, or the route 65 view of the notebook>
v["prefix"] = v["run_id"].str[:-10]
runs = v.groupby("run_id").agg(prefix=("prefix", "first"), vid=("vehicle_id", "first"), t0=("arrival_time", "min"), t1=("arrival_time", "max"))
twice = runs[runs.duplicated("prefix", keep=False)]   # then keep pairs with consecutive dates whose [t0, t1] overlap
```

The counts above come from that grouping. If the Mansueto parquets change (`cta.calendar.source_freshness`), re-run it before
relying on these numbers.
