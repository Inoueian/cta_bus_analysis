"""CTA Bus Wait & Travel Time Explorer: ingestion adapters, cleaning, imputation, views and QA (ADR-005).

Modules, one per data source plus the shared layers:

- ``bustracker``: Bus Tracker API client, daily budget, throttle, ``getpatterns`` fetch and the disk
  cache it alone owns, reader included (specs/split-cta-api.md).
- ``mansueto``: StopWatch CloudFront URL helpers, parquet reader, cleaning stages with QA, footer
  ``data_edge`` probe, ``fetch_parquet`` (specs/mansueto-adapter.md).
- ``mansueto_raw``: Mansueto raw day CSVs: verified fetch, read, clean fixes, fix pairs and QA, run through
  the archive's pair and imputation stages (specs/mansueto-raw-adapter.md, ADR-009).
- ``archive``: Transit Alerts position archive ingest, cleaning, fix pairs, stop-arrival imputation
  (specs/archive-adapter.md).
- ``calendar``: holidays, archive outages, declared source coverage and Mansueto freshness in one
  place; rows are flagged, never dropped, except that ``primary_source`` names the one source the reader
  keeps on each service date (specs/calendar-module.md, specs/run-level-reader.md). ``cta_holidays`` returns
  the dates CTA runs the holiday schedule, a weekend holiday on its observed Friday or Monday (ADR-019);
  ``DAY_TYPES`` and ``day_type`` give the eight day types of the distributions (ADR-017), and
  ``RETIRED_PID_FREE_FROM`` the first service date per route with a complete run list
  (specs/wait-time-distribution.md); ``WAIT_DAY_POOLS`` names the adopted pools of day types (ADR-021).
- ``raw_service_day``: whole service days of routes 8, 65 and 66 from the raw day CSVs: read the day's file and the
  next day's, clean with a service-day run key, extrapolate trip ends, drop unreported sections, each with QA
  (specs/raw-ping-view.md, ADR-025).
- ``views``: the ADR-003 run-level view from any of the three sources (``run_level_from_archive``,
  ``run_level_from_mansueto``, ``run_level_from_mansueto_raw``, and ``run_level_from_raw_service_days`` for whole
  service days with ``is_extrapolated`` and ``extrapolated_share``), and ``read_run_level``, the reader
  analyses call: one source per route and service date, with a QA table, and ``STOP_KEY``, the
  grouping that makes the run-level rows the stop-level view (ADR-011, specs/run-level-reader.md).
- ``waits``: the rider's wait at a stop: ``headways`` (exclusions, pairing per stop key across service
  dates) and ``wait_cells`` (rider-time pieces at UTC hours, cells by stop key, source, day type and hour,
  with day count, interval, percentiles, shares, histogram and the three sums a pool's interval needs) and
  ``pool_cells`` (a pool of day types such as ``Tue-Thu`` built from stored day cells, ADR-021), each with a QA
  table (specs/wait-time-distribution.md, specs/pooled-wait-cells.md).
- ``gtfs``: dated pattern stop tables from every archived CTA GTFS version (Transitland): version list, verified
  cached download, ``read_version``, ``dated_pattern_stops``, ``pattern_stops_on`` (a past day's stops in the shape of
  ``bustracker.pattern_stops_table``), the driving guard on geometry changes, the ping check and the committed
  ``notebooks/routes_8_65_66_pattern_stops.csv.gz`` loader (specs/pattern-stop-tables.md, ADR-024).
- ``qa``: the QA columns, the per-stage row builder ``qa_rows`` and ``stage_totals``; imports nothing
  from ``cta`` (specs/qa-helper.md).
- ``qa_baseline``: the fixture QA cases, ``diff_qa`` and the baseline file behind ``scripts/qa.py`` and
  ``/qa``; a development tool tied to the checkout (specs/qa-skill.md).
- ``stop_validity``: dated stop windows for patterns whose geometry changed under one pid: the dated
  changes, the per-stop measurement against raw pings and the loader of the committed
  ``notebooks/routes_8_65_66_stop_validity.json`` (specs/stop-validity-measurement.md).
- ``geo``: great-circle distances in feet; imports nothing from ``cta`` (specs/stop-validity-measurement.md).
- ``dlsd_run_quality``, ``michigan_ave_segment``: helpers migrated from ``notebooks/``
  (specs/package-migration.md); their JSON snapshots stay under ``notebooks/``.
"""
