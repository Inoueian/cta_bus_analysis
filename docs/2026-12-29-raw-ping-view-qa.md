# Raw-ping view built for 2024-07-08 to 2026-10-27: 821 service days, 42,780,105 arrivals, the thinned-archive bar and checks 1 to 5 hold, check 6 reads +0.17 to +0.34 min (measured 2026-12-29)

Tags: `kind:qa source:mansueto source:archive stage:view topic:qa-table`

The build and checks of `specs/raw-ping-rebuild.md` Method 9 (TODO.md Phase 1, "Rebuild the Phase 1 view from raw pings"; ADR-023, ADR-025, ADR-026).
It follows the prototype `docs/2026-12-27-raw-ping-view-prototype.md` and reruns the checks of `docs/2026-12-25-mansueto-raw-vs-parquet.md` on the shipped
code. Not for riders (ADR-002). Contains data from [Transitland](https://www.transit.land/terms) (ADR-013).

Provenance. Raw pings: Bus Tracker positions polled every 5 minutes by Mansueto's scraper (observed; `pdist` derived by Bus Tracker). Archive positions:
the same feed every 30 s, from Transit Alerts (observed). Stops: CTA's schedule, dated (planned). Our arrivals are derived by `cta.raw_service_day` and
`cta.archive.impute_arrivals`; the parquets' arrivals are Mansueto's own derivation. Where the two disagree, neither is truth at the ends (owner, 2026-12-26):
the 30 s archive pings are the reference for the bar (ADR-026 point 1).

## Measurement

Fetch: `cta.mansueto_raw.fetch_day_routes` for 2024-07-08 to 2026-10-28, 8 threads: 821 files, 31.19 GB, 151,774,386 rows read and 8,679,723 kept
(routes 8, 65 and 66), 254 MB of cuts in `data/mansueto_raw_routes_8_65_66/`, **5.3 minutes**. 404 on exactly the 21 declared missing days and on 2026-10-28.
Build: `python scripts/route_run_level.py --source mansueto_raw` (no fetch), **829 s (13.8 min)**, 1.0 s per service day.

**QA totals over the 821 service days** (`data/route_run_level/qa_mansueto_raw.csv`)

| Stage | Rows in | Rows out | Reasons |
|---|---|---|---|
| read | 17,309,283 | 17,309,283 | (each day reads its file and the next one's) |
| clean | 17,309,283 | 8,665,060 | `other_service_day` 8,628,370, `duplicate_fix` 9,459, `null_run_key_or_pdist` 5,826, `dst_ambiguous_time` 380, `no_pattern_on_day` 170, `run_unobserved` 18 |
| pairs | 8,040,610 | 8,005,826 | `gap_over_max` 24,507, `backward_pdist` 8,700, `geometry_unsupported` 1,576, `speed_over_max` 1 |
| impute | 40,106,903 | 40,105,179 | `later_crossing` 1,724 |
| extrapolate | 3,930,475 | 2,696,392 | `over_max_extrapolation` 1,227,791, `already_arrived` 6,292 |
| unreported | 42,801,571 | 42,780,105 | `unreported_section` 21,466 |

177 unreported sections (pattern-days): route 8 131, route 66 41, route 65 5 (`unreported_sections.csv`). The prototype had 42,780,139 arrivals kept,
2,696,427 extrapolated and 21,467 dropped: the shipped code is within 35 arrivals of it.

**Checks, `notebooks/mansueto_raw_vs_parquet.ipynb` section 5** (checks 1 to 5 on the 20 days or 750 days of section 4, sound route-days, 06:00 to 19:59)

| # | Check | Bar | Built view |
|---|---|---|---|
| 1 | Parquet runs (05:00 to 19:59 starts) with no run of the view | 0 | **holds**: 0 of 10,712 on all 60 route-days |
| 2 | Long daytime runs not alone in a parquet run, sound days | at most 1% | **holds**: 23 of 9,255 (0.25%) |
| 3 | Main-pattern count ratio, parquet over view, by month, route and day type, outside the faults | 0.95 to 1.05 | **holds**: 0.99 to 1.03 (holiday cells, one or two days each: 0.98 to 1.07, route 65 January 2025 at 1.07) |
| 4 | Arrivals inside each run's ping span, view against parquet | at least 98% | **holds**: 98.9% to 99.4% |
| 5 | Arrival time where both have the stop, view minus parquet | median within 15 s, IQR within 60 s | **holds**: median -1 to +5 s, IQR at most 29 s |
| 6 | Stop mean wait, view minus parquet, interior stops not flagged | reported, no bar (ADR-026) | +0.22, +0.34 (65 E, W), +0.17, +0.32 (66 E, W), +0.29, +0.22 (8 N, S) min; 87% to 100% of stops within 0.5 min |
| — | Thinned-archive check, median per group of stops | within 0.1 min each (ADR-026 point 1) | **holds**: first 3 -0.07, 4 to 10 -0.05, middle -0.02, the 7 before the last 3 +0.01, last 3 +0.01 |

The thinned-archive check runs the shipped `cta.views.run_level_from_raw_service_days` on eight archive days (2026-11-17, 18, 20, 21, 22, 12-07, 10, 12)
thinned to one poll in ten at three offsets, times cut to the minute and written as raw day files, against every 30 s ping through the pair and imputation
stages. It gives the prototype's medians to the hundredth. 5.3% of the thinned arrivals are extrapolated.

**Check 6's gap by place in the trip**: the parquets' daytime arrivals on the 20 days with none of ours for the same bus and stop within 15 minutes,
22,750 of 706,554 (3.22%):

| Where in the trip (matched by `tatripid`) | % of the parquet's arrivals | Minutes from that ping, quartiles |
|---|---|---|
| After its last ping | 1.09 | 9.3, 19.2, 39.4 |
| Before its first ping | 1.07 | 8.6, 15.3, 27.2 |
| Between two pings over 660 s apart | 0.66 | |
| Between pings, other | 0.27 | |
| No ping of the trip found | 0.12 | |

The other way round, 562 of our 682,712 daytime arrivals have none in the parquets. Our own flag (over 5% of daytime arrivals extrapolated) marks 70 of the
498 main-pattern stops, 9 to 14 per direction, the prototype's count.

## Facts confirmed

- **The shipped view reproduces the prototype**: arrivals kept within 35 of 42.78 million, the thinned-archive medians and check 6 to the hundredth.
- **Route waits from the raw-ping view meet the publication bar** (ADR-026 point 1, checks 1 to 5 and the thinned-archive check). Waits at the 70
  extrapolation-dependent stops are published with the flag `scripts/route_waits.py` writes in `extrapolated.csv` (ADR-026 point 2). Any note that publishes
  route waits cites check 6 above: the parquets hold 3.2% more daytime arrivals, two thirds of them 9 to 40 min before a trip's first ping or after its last,
  where the bus sent no ping; whether it served those stops is not known.
- **The parquets' faults are visible on the view**: on the 20 days, route 8's Saturdays lack 62% to 70% of daytime trips in the parquets and route 65 18% to 30%
  from 2026-06-14; their median count ratios are 0.53 and 0.86 over the whole history.
- **Fetching and cutting all 821 files takes about 5 minutes, building 14**, against the spec's 30 and 20.

## How to re-check

`python scripts/route_run_level.py --source mansueto_raw --fetch` (fetches the cuts, then builds), then run section 5 of
`notebooks/mansueto_raw_vs_parquet.ipynb` after its setup cells; it needs the parquets (section 0) and the eight archive days in `data/archive_v2/`, fetched
as `notebooks/raw_ping_view_prototype.ipynb` section 1 does. Section 5 takes a few minutes. A rewritten day file makes `fetch_day_routes` refuse its cut.
