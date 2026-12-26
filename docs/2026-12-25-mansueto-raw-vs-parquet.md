# Mansueto raw pings against the parquets: the parquets hold no trip the pings lack; their two faults are missing and merged trips; our imputation agrees inside each trip's pings and lacks its ends (measured 2026-12-25)

Tags: `kind:measurement source:mansueto source:bustracker stage:impute topic:metrics topic:calendar`

TODO.md Phase 1, Next, "Compare raw pings with the Mansueto parquets, to settle which one Phase 1 reads" (No spec: exploratory). It feeds the next item,
"Decide the Mansueto source for Phase 1" (an ADR amending ADR-009 and ADR-011), and proposes the agreement needed to switch, for the owner to adopt. It
sharpens the two faults found by accident (`docs/2026-12-09-mansueto-route-8-saturday-trips.md`, `docs/2026-12-25-route-65-missing-trips-and-before-during.md`).
Not for riders (ADR-002).

Provenance. Both sources start from the same Bus Tracker `getvehicles` polls that Mansueto's scraper saved about every 5 minutes (observed: GPS fix, Bus
Tracker's `pdist`, minute timestamp). The parquets are trips and stop arrivals Mansueto's pipeline built from them, ends extrapolated (derived by Mansueto). The
raw view is the same polls through `cta.views.run_level_from_mansueto_raw` (derived by us; no extrapolation).

## Measurement

`notebooks/mansueto_raw_vs_parquet.ipynb`. Inputs: the 24 parquets of the pids `getpatterns` served on 2026-11-13 (`routes_8_65_66_pids.json`,
`getpatterns_ok`); stop lists from the committed `tests/fixtures/getpatterns/` (see the last fact); 20 raw days of 2026 (8 Tue to Thu, 2 Mon, 2 Fri, 4 Sat,
4 Sun, 2026-01-14 to 2026-07-26); every raw file from 2024-07-01 to 2026-07-27 read once for its polls and its routes 8, 65, 66 rows.

A raw trip is (vehicle, pattern, `origtatripno`) with at least 5 pings and 10,000 ft. It is *alone* when a parquet run of the same vehicle, pattern and date
overlaps it in time and overlaps no other long raw trip; *merged* when that run overlaps two or more; *missing* when none overlaps.

**Trip by trip, 20 days, trips starting 05:00 to 19:59, 24 pids:**

| | Route 8 | Route 65 | Route 66 |
|---|---|---|---|
| Parquet runs with no raw trip | 0 | 0 | 0 |
| Sound days: raw trips not alone | 0 to 3 a day | 0 to 2 | 0 to 3 |
| 4 Saturdays (route 8) | 29 to 36 missing, 52 to 66 merged, of 132 to 145 | | |
| 6 days from 2026-06-14 (route 65, Sun, Mon, Tue, Wed, Fri) | | 7 to 14 missing, 8 to 18 merged, of 86 to 129 | |

Sound route-days (50 of 60): 24 of 9,255 long raw trips not alone (0.26%). Merged runs last a median 5.6 h from first to last arrival, against 1.3 h for all runs.
Example: route 8 run `89368.09113142026-03-14` (vehicle 1314) has 108 arrivals from 14:22 to 21:10 over raw trips of 14:34 to 16:34 and 19:35 to 21:10.

**Day by day, 2024-07-08 to 2026-07-27, main patterns** (9368, 9376, 6656, 6657, 6662, 6665), parquet runs over raw trips: 0.99 to 1.03 by month and day
type, except route 8 Saturdays from 2025-12-27 to 2026-07-25 (31 of 31 Saturdays, 0.49 to 0.66) and route 65 from 2026-06-07 on Sundays and weekdays (0.74 to
0.91; Saturdays 1.02). Route 66 never departs.

**Waits, 06:00 to 19:59, sound route-days, paired by stop and date, through `cta.waits`** (raw minus parquet, minutes):

| Direction | Interior stops (mean) | Interior stop medians | Interior stops within 0.5 min | First 3 stops | Last 3 before the terminal |
|---|---|---|---|---|---|
| 8 N | +0.49 | +0.41 | 81% | +3.8 | +15.2 |
| 8 S | +0.54 | +0.26 | 79% | +0.7 | +15.4 |
| 65 E | +1.13 | +0.55 | 45% | +18.0 | +3.2 |
| 65 W | +0.59 | +0.46 | 68% | +11.5 | +4.6 |
| 66 E | +0.39 | +0.23 | 92% | +6.8 | +0.6 |
| 66 W | +0.49 | +0.40 | 84% | +10.2 | +3.0 |

Route 65 rows went through `cta.waits` under a relabelled route: `RETIRED_PID_FREE_FROM["65"]` would refuse them, and the retired patterns are absent from both
sides alike.

**Arrivals of trips alone in their run:** inside the raw trip's ping span (first to last ping) the parquet has 88.9% to 90.6% of its arrivals; the raw view has
98.7% to 100.6% of those. Where both have the stop, raw minus parquet is a median -1 to +5 s, interquartile range at most 29 s. At the first and last boardable
stops the raw view has 12% to 94% of the parquet's runs.

**Raw files, 2024-07-01 to 2026-07-27:** 757 files, 28.6 GB, median 288 polls a day; 32 days with 15 min or more without a poll, 17 with 30, 12 with 60 (two are
the March DST change); longest 245 min (2025-08-20), 190 (2026-04-23, nothing before 03:10), 185 (2024-10-24); 575 daytime minutes in all. Partial polls all day:
2024-11-03 (43% of usual fixes, the 10 MB file) and 2026-03-22 (68%); the parquets lose the same trips (route 66 on 2024-11-03: 58 raw, 70 parquet, against
about 157). Consecutive pings of a trip: 98.5% to 99.1% at 4 to 6 min, 0.15% to 0.27% over 660 s. Null `origtatripno`: 0.023% of fixes.

## Facts confirmed

- **The parquets hold nothing the raw pings lack** (0 of 13,691 runs; day counts 0.99 to 1.03 outside the faults over 750 days). Every hole in the raw files is a
  hole in the parquets too.
- **Mansueto's faults are trips merged under one run id as well as trips dropped.** A merged run keeps one arrival per stop, so the later trips' arrivals are lost
  and the times it does keep span several hours.
- **Route 65's fault covers Sundays too, not Saturdays.** From 2026-06-07 (Sunday) on Sundays and weekdays; Saturdays are complete.
- **Inside each trip's pings our imputation reproduces Mansueto's arrivals** (98.7% to 100.6% of them, within seconds). The whole gap is the 9% to 11% of
  arrivals before a trip's first ping or after its last, which Mansueto extrapolates and we leave out. That is what makes raw waits long at the ends, and a little
  long inside (trips whose pings start late: 0% to 9% of trips a day have a first ping 10 min or more after Mansueto's first arrival, 13% on 2026-03-14).
- **Files to 2024-09-14 come from an older scraper**: `bus_data/` scrape paths, ids written `9368.0`, `dly` lower case; `cta.mansueto_raw.read_day` normalises the ids.
  51 files dated 2025-03-08 to 2026-06-16 were rewritten on 2026-06-17 and 11 others on 2026-04-14 (Last-Modified), so `fetch_day`'s HEAD guard will refuse a
  re-download of a file cached before then.
- **Today's `getpatterns` serves other geometries.** On 2026-12-25 route 8's 9368 and 9376 are 14.15 and 14.06 miles with the pre-detour Halsted stops (9368:
  `15273`, `16125`, `15347`, `5788`, `5790`; 9376: `15274`, `15363`, `15405`, `5941`), against 14.93 and 14.82 on 2026-11-13; route 66's 6665, 6658 and 4601
  serve `661` and `14524` in place of `659` and `14525`. The owner confirmed on 2026-12-26 that the Halsted viaduct has reopened and route 8 runs its original route again; the reopening date is not measured here (archive pings can date it, as `docs/2026-11-23-stop-validity-review-driving-and-corners.md` dated the detour).

## Proposed agreement for switching (owner's reading of 2026-12-26)

Checks on sound route-days, 06:00 to 19:59 (notebook section 4): (1) no parquet run without a raw trip, holds; (2) at most 1% of raw trips not alone, holds
(0.26%); (3) day-count ratio 0.95 to 1.05 outside the faults, holds; (4) raw arrivals inside the ping span at least 98% of the parquet's, holds; (5) arrival time
median within 15 s and IQR within 60 s, holds; (6) at stops that are neither extrapolation-dependent nor among the first or last 3, the median stop gap in mean wait
within 0.1 min (owner, 2026-12-26), fails today at +0.21 to +0.46 min (62% to 100% of stops within 0.5 min; the flagged interior stops are +0.45 to +1.49), rerun once the raw view has end arrivals; (7) a flag, not a bar: a stop where the raw view has under 95% of the parquet's runs is **extrapolation-dependent**.

The owner's reading (2026-12-26): Mansueto's extrapolation is unverified, not unwarranted. For waits a missing arrival does more harm than an extrapolated time,
so neither source is taken at face value at the ends, and any result at an extrapolation-dependent stop says so and is not read as a measurement. On the main
patterns those are 3 to 21 stops at an end, 15 to 25 per direction: route 65 eastbound's first 21 (to Grand & Laramie, 2.4 miles), route 66 eastbound's first 15
(to Chicago & Kostner, 1.9 miles), route 8's first 6 to 8 and last 6 to 10, and 3 to 9 at the other ends (list in the notebook, `EXTRAPOLATION_DEPENDENT`). The
raw-ping view adds arrivals outside each trip's ping span by a stated rule (bracketed by the vehicle's adjacent trips or extrapolated with a cap), labelled, so the
flag comes from our own view; the rule can be checked on archive days thinned to 5-minute pings.

Check 6's gap is a small systematic shift, never negative: at the unflagged stops the raw view has 2% to 4.4% fewer runs than the parquet, while inside each
trip's pings the two match, so the missing arrivals lie where a trip went quiet mid-route and Mansueto extrapolated across. A few percent of buses missing
lengthens a 6 to 12 min wait by about the gap measured; a stop's daily mean varies 1 to 2.6 min day to day. It is the ends question again, trip by trip, so the
parquet is not a clean reference there either: if the gap closes once the raw view fills those stretches (labelled), the methods agree, and what remains is
our own `MAX_RAW_BRACKET_GAP_S` drops.

Earlier results that rest on extrapolation-dependent stops: the first-stop bunching table of `docs/2026-12-25-route-65-missing-trips-and-before-during.md`
(its Mansueto column), and the terminal ends of the stop profiles in `docs/2026-12-24-routes-8-65-66-wait-profiles.md`.

## Corrections to earlier notes

- `docs/2026-12-25-route-65-missing-trips-and-before-during.md` and `docs/2026-12-09-mansueto-route-8-saturday-trips.md` count merged trips as missing, and their
  match rule (run start between 15 min before the first ping and the last) also counts trips whose first ping is far along the route (150, 129, 325 on routes 65,
  66, 8 against 60, 2, 124 by overlap). Their sizes mix missing and merged trips; their conclusions stand. Route 65's fault starts 2026-06-07 and covers Sundays.
- TODO.md said today's `getpatterns` stop lists fit the main patterns in 2026: the committed ones of 2026-11-13 do; the live ones no longer do.

## How to re-check

Run `notebooks/mansueto_raw_vs_parquet.ipynb`. It fetches about 1.8 GB of parquets and reads every raw day once (28.6 GB streamed, about 5 minutes; it keeps
the routes' rows, about 110 MB, and the polls under `data/`), caches views and cells under `data/raw_vs_parquet/` (delete them to rebuild), and makes 24
`getpatterns` calls into `data/cta_api_cache_live_2026-12-25/` once. About 3 minutes with the caches in place.
