# DuckDB `.df()` and tz-aware parquet timestamps: the stored unit decides the zone (measured 2026-11-29)

Tags: `kind:measurement stage:view topic:timezone`

Measured while reviewing `specs/run-level-reader.md`, whose `cta.views.read_run_level` reads the run-level view
with DuckDB and promises pandas dtypes unchanged. A first probe on a hand-built file returned a tz-aware
`arrival_time`, which looked like the playbook gotcha "DuckDB returns tz-aware view timestamps as naive" no longer
holding. It does hold, for the unit the view is stored in. What `.df()` returns depends on the stored time unit, not
on the DuckDB version. This note sharpens that gotcha's cause and is the evidence for the reader spec's Method 3.

## Measurement

Environment: a cloud session with DuckDB 2.0.1, pandas 3.0.5 and pyarrow 26.0.1 (`pip install -r requirements.txt`).
One-row parquet files, written with `pd.DataFrame.to_parquet` from `pd.to_datetime(["2026-10-01T12:00:00Z"],
utc=True).as_unit(<unit>)`, read with `duckdb.connect().execute("SELECT arrival_time FROM read_parquet(?)", [path]).df()`,
once with the default session `TimeZone` and once after `SET TimeZone='America/Chicago'`. Nothing was downloaded.

| Stored type (pyarrow) | DuckDB type | `.df()`, default session | `.df()`, Chicago session | `pd.read_parquet` |
|---|---|---|---|---|
| `timestamp[ns, tz=UTC]` | `TIMESTAMPTZ_NS` | `datetime64[ns]`, 12:00 (naive UTC clock) | `datetime64[ns]`, 12:00 | `datetime64[ns, UTC]` |
| `timestamp[us, tz=UTC]` | `TIMESTAMPTZ` | `datetime64[us, Etc/UTC]`, 12:00+00:00 | `datetime64[us, America/Chicago]`, 07:00-05:00 | `datetime64[us, UTC]` |
| both files in one `read_parquet` | `TIMESTAMPTZ_NS` | `datetime64[ns]`, both 12:00 (naive) | not run | `pd.concat`: `datetime64[ns, UTC]` |

`pd.to_datetime(col, utc=True)` on every `.df()` result above gives `datetime64[<unit>, UTC]` at 12:00+00:00.

## Facts confirmed

- A `timestamp[ns, tz=UTC]` column, the unit of the view as rebuilt on 2026-11-20
  (`docs/2026-11-20-routes-8-65-66-view-rebuild.md`), comes back from `.df()` naive, UTC clock time, whatever the
  session `TimeZone`. That is the gotcha as recorded on DuckDB 2.0.0, unchanged on 2.0.1.
- A `timestamp[us, tz=UTC]` column comes back tz-aware in the session `TimeZone`. pandas 3.0.5 writes this unit from
  `pd.to_datetime` on strings (the first probe's file), so hand-built test files and views rebuilt under pandas 3 can
  carry it.
- One scan over files of both units unifies to `TIMESTAMPTZ_NS` and comes back naive.
- `pd.testing.assert_frame_equal` treats `datetime64[us, Etc/UTC]` and `datetime64[us, UTC]` as different dtypes, so
  a frame-equality test against `pd.read_parquet` catches a reader that skips the normalisation in every case.
- `pd.to_datetime(col, utc=True)` normalises all three cases without shifting the instant.

## Corrections to earlier notes

- Playbook gotcha "DuckDB returns tz-aware view timestamps as naive": its cause read as unconditional ("DuckDB 2.0.0's
  `.df()` returns the UTC clock time without its zone"). It holds for nanosecond storage only; the entry now says so.
  The 2026-11-20 note's statement is right for the view it measured and stays as written.
- The 2026-11-29 review of `specs/run-level-reader.md` first put the difference down to the DuckDB version (2.0.0
  against 2.0.1). It is the stored unit: on 2.0.1, ns storage still comes back naive.

## How to re-check

Write a one-row frame with `arrival_time` in each unit to parquet, then compare `.df()` dtypes with and without
`SET TimeZone='America/Chicago'`, and `DESCRIBE SELECT * FROM read_parquet(?)` over both files. If a DuckDB release
maps `TIMESTAMPTZ_NS` to a tz-aware pandas dtype, update the playbook entry. The normalisation stays correct either way.
