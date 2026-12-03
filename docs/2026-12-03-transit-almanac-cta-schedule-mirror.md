# Transit Almanac's CTA timetable mirror is CTA's GTFS unchanged, in two versions we already had (measured 2026-12-03)

Tags: `kind:measurement source:gtfs stage:fetch topic:identifiers topic:network`

The morning's review of gtfsrt-dashboard (`docs/2026-12-03-gtfsrt-dashboard-review.md`) could not reach
`data.transitalmanac.app`. So it left unchecked which CTA timetable the app ("Transit Almanac") joins archive bus
runs to. The owner added `transitalmanac.app` and `data.transitalmanac.app` to the cloud environment's allowed hosts
the same day. This note reads the deployed app (not the GitHub source) and its timetable mirror. It confirms three
things: which inputs the app uses for CTA, that the mirror is CTA's GTFS unchanged, and, on more routes than before,
the pid rule the trip join rests on. It serves the excess-wait item (Phase 3) and any cross-check against the app's
CTA numbers. No archive day was downloaded.

## Measurement

- Deployed app: `curl` of `https://transitalmanac.app/` and the assets it loads. All were `Last-Modified`
  2026-12-03 02:23:54 UTC, later than the reviewed commit `a38e82b`. Assets:
  - `assets/almanac-BLzprnGZ.js`
  - `assets/archives-AeNiVawF.js` (61,046 bytes, SHA-256 `d4040b9a…ad741`)
  - `assets/worker-YZLtQXEZ.js`
  - `assets/transit_wasm_bg-fkKkHgCk.wasm` (909,030 bytes, `96da4fe3…745a`)

  Read with `grep` and `strings`, not run.
- Catalogs on the data host:
  - `compat/v1/schedules.json`: 11,730 bytes, SHA-256 `518f09dd…f25f7e`, `Last-Modified` 2026-12-02 22:53 UTC.
  - `compat/v1/inventory.json`: 34,471 bytes, `1f4debdc…4eb4`, 2026-12-02 19:56 UTC.
- Mirror tables: a HEAD request for each CTA table in both versions. The small tables of both versions, and
  `stop_times` and `shapes` of the newer one, were downloaded to the session scratchpad (not `data/`).
- CTA's zip: `https://www.transitchicago.com/downloads/sch_data/google_transit.zip`. It was 51,360,701 bytes,
  `Last-Modified` 2026-11-10 18:22 UTC, SHA-1 `64cb6b84288a34196e3b7edf5ac5e79b5dfe1b7d`. It was compared with the
  newer mirror version in DuckDB 2.0.1: CSVs read `all_varchar`, then `EXCEPT ALL` both ways on every column.
- Fixtures: the pids of the 69 `tests/fixtures/getpatterns/getpatterns_<pid>.json` files and the 44 pids in
  `tests/fixtures/archive_2026-10-29_michigan.ndjson.gz`, against `shape_id % 100,000` of bus trips
  (`route_type` 3).

The CTA entry of `schedules.json` (its `schedule_url` is CTA's zip above):

| `_feed_digest` | Retrieved (UTC) | Service dates | Transit.land version |
|---|---|---|---|
| `v1:1ea4c069…bfd46` | 2026-09-16 01:57 | 2026-09-11 to 2026-11-30 | `5e71fa8f…`: same fetch day and dates (`docs/2026-11-22-gtfs-history-routes-8-66.md`); not compared |
| `v1:9286560d…de4eb` | 2026-11-11 01:14 | 2026-10-29 to 2026-12-31 | `64cb6b84…`: compared with CTA's zip of that SHA-1, below |

Tables per version, rows and parquet bytes:

| Table | Older: rows | Older: bytes | Newer: rows | Newer: bytes | CTA zip rows (newer) |
|---|---|---|---|---|---|
| `agency` | 1 | 2,635 | 1 | 2,635 | 1 |
| `routes` | 132 | 5,452 | 132 | 5,445 | 132 |
| `trips` | 96,025 | 897,398 | 55,492 | 634,029 | 55,492 |
| `calendar` | 127 | 3,306 | 128 | 3,318 | 128 |
| `calendar_dates` | 85 | 1,273 | 170 | 1,371 | 170 |
| `stops` | 11,138 | 361,362 | 11,107 | 361,264 | 11,107 |
| `shapes` | not read | 15,128,709 | 700,054 | 7,624,794 | 700,054 |
| `stop_times` | not read | 59,551,685 | 3,161,340 | 49,242,916 | 3,161,340 |

## Facts confirmed

- **What the deployed app reads for CTA** (`archives-AeNiVawF.js`):
  - Positions come from the Transit Alerts archive, `https://data.chicagotransitalerts.app/positions/`, through
    `index.json` and the v2 manifest.
  - The timetable comes from `https://data.transitalmanac.app/compat/v1/`: first `schedules.json`, then one object
    per table. The app's `schedule_url` constant for CTA is CTA's zip, the mirror's key.
  - Bus is `cta-bus`, with trip matching `cta-bus`. Rail is `cta-rail`, with trip matching `unavailable`.
  - It refuses any object over 600 MiB (`629145600` bytes). CTA's largest table is `stop_times`, at 59.6 MB.
- **Where the tables are.** Each is at
  `compat/v1/schedules/base64url=<base64url of schedule_url>/_feed_digest=<_feed_digest>/<table>.parquet`. The
  engine's template is `schedules/base64url=`…`/_feed_digest=` in the WASM strings. Each version has eight tables:
  `agency`, `calendar`, `calendar_dates`, `routes`, `shapes`, `stop_times`, `stops` and `trips`. `transfers.txt`
  (153 rows) and `frequencies.txt` (header only) are not mirrored. Every column is a string, and CTA's extra
  columns are kept (`trips.direction`, `trips.schd_trip_id`).
- **The newer version is CTA's zip, value for value.** Every table has the same rows, and `EXCEPT ALL` is empty
  both ways once a blank field compares equal to null. Without that, only blank fields differ: the mirror stores
  `''` where DuckDB reads the CSV's empty field as null:
  - `routes.route_short_name`: the 8 rail lines
  - `stops.stop_code`: 468 rows
  - `stops.stop_desc`: 499 rows
  - `stops.parent_station`: 10,762 rows
  - `stop_times.stop_headsign`: 708 rows

  The mirror is planned data from CTA, passed on unchanged (playbook pattern "Weigh two sources that disagree").
- **pid = `shape_id % 100,000` holds beyond routes 8, 65 and 66.** In both versions, every fixture pid is the last
  five digits of a bus `shape_id`:
  - the 69 `getpatterns` pids, on routes 1, 3, 4, 6, 8, 26, 65, 66, X4, 143, 146, 147, 148, 151 and 157;
  - the 44 pids of 2026-10-29, each on the route its archive rows name.

  No bus pid belongs to two routes (738 pids in each version). Bus `shape_id`s have eight digits (`68100095` to
  `68230405` in the older version, `68200095` to `68230405` in the newer one), and rail's have nine.
- **The data host's Cloudflare blocks in two ways**, and neither is our proxy: a proxy refusal adds `[agent-proxy]`
  lines, and these responses do not.
  - Python's default `urllib` User-Agent gets 403 on every path, as on the archive.
  - With curl, a path of the kind the app requests answers 200, or 404 when it is absent (an unknown 64-hex
    digest; `commits/agency=mbta/date=2099-12-01/manifest.json`).
  - Any other path answers 403 "Sorry, you have been blocked". That covers the root, `index.json`,
    `schedules.jsonx`, tables the app does not read (`frequencies.parquet`, `transfers.parquet`) and a feed key
    not in the catalog.
- **Transit Almanac's own realtime archive has no CTA.** `inventory.json` lists 64 feeds of 22 agencies, among them
  the MBTA, RIPTA, Denver RTD, IndyGo, Sacramento RT and Pittsburgh Regional Transit. Its `date_min` values run
  2026-11-14 to 2026-12-01. CTA publishes no bus GTFS-RT, so the app takes CTA positions only from the Transit
  Alerts archive. It also reads a third archive, gtfsrt.io (`https://storage.googleapis.com/parquet.gtfsrt.io/`),
  for other agencies.

What it means here:

- **No new history.** The mirror has two CTA versions, against Transit.land's 184. What it adds is a no-key,
  no-quota way to read the latest timetable as parquet, one table at a time.
- **It is the app's exact timetable input** for CTA bus, so a cross-check against the app's numbers knows its
  schedule.
- **Not read here:** which version the app takes for a date both cover (2026-10-29 to 2026-11-30). The engine
  decides that in `chooseSchedule`.

## Corrections to earlier notes

- `docs/2026-12-03-gtfsrt-dashboard-review.md` said the mirror was refused by the proxy and not checked. The
  hosts were allowed later that day, and this note checks it.
- The playbook gotcha "A GTFS shape id's prefix changes with every schedule generation" said the pid rule had been
  checked on routes 8, 65 and 66 only. It now holds on the 15 routes above.

## How to re-check

List the CTA versions in the mirror:

```
curl -s https://data.transitalmanac.app/compat/v1/schedules.json | python3 -c "import json,sys; [print(v) for e in json.load(sys.stdin) if 'transitchicago' in e['schedule_url'] for v in e['versions']]"
```

A third version appears once the mirror fetches CTA's next feed. To compare a version with CTA's zip, read
`<table>.parquet` and the zip's `<table>.txt` in DuckDB with `all_varchar=true`. Then run `EXCEPT ALL` both ways
over `coalesce(<column>, '')`. Expect empty results. If the asset names under `transitalmanac.app/assets/` change,
the app was redeployed: grep the new `archives-*.js` for its hosts.
