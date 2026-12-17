---
name: conventions
description: The data-harness format specification - table layout, partitions, key columns, column naming, dtypes, units, time semantics, symbol and market codes, null policy. Read when you write loaders, add a table, or are unsure what a column means.
---

# Conventions: the one format

## Physical layout
```
~/.cache/equitysi-dh/data/<domain>/<table>/<partition>=<value>/part.parquet partitioned (market=..., or source=... for text_posts)
~/.cache/equitysi-dh/data/<domain>/<table>/part.parquet unpartitioned (instruments, macro_series_meta, ...)
```
zstd Parquet, sorted by the table's key, hive-partitioned **without** the partition column inside the file. Use the loaders
(`dh.load/scan/sql`) or `read_parquet('.../**/*.parquet', hive_partitioning=true)` so the partition column appears.

## Keys
Every table has a unique **grain** (`dh describe` shows it): e.g. `(market, symbol, date)`. `dh validate` rejects duplicates.

## Column dictionary (excerpt - full list in catalog/columns.yaml)
| column | type | meaning |
|---|---|---|
| `market` | str | listing/jurisdiction code, lowercase ISO-3166-1 alpha-2; `global`, `crypto`, `eu` are the only non-country values |
| `symbol` | str | vendor ticker verbatim: `AAPL`, `7203.T`, `0005.HK`, `^GSPC`, `EURUSD=X`, `BTC-USD`, `BTCUSDT`, `VCB` |
| `date` | date | day the observation is **about** (local session date; macro: reference-period end) |
| `effective_date` | date | day a fact **starts to apply** (free-float factor, rate change, index review) |
| `available_at` | datetime(ms, UTC, naive) | first instant the public could know it. Null = unknown (the table spec says what to assume) |
| `period_end` / `period_start` | date | fiscal period of a fundamental fact |
| `snapshot_date` | date | when a snapshot table was taken |
| `open high low close adj_close volume` | f64 | `close` split-adjusted; `adj_close` also dividend-adjusted (total return); volume in shares/contracts |
| `value` | f64 | the observation of a long table (macro_series, factor_returns, fundamental_*) |
| `concept` | str | line-item / ratio code (see `fundamental_concepts`) |

## Codes
- **market**: where it **trades**, not where the company is domiciled. TSMC ADR `TSM` is `us`; its Taiwan listing `2330.TW` is `tw`. Country of domicile is `instruments.country`.
- **asset_class** (instruments): equity index etf fx future crypto rate volatility.
- **currency**: ISO-4217; minor-unit quotes are marked: `GBp` (pence, London), `ZAc` (cents, Johannesburg), `ILa` (agorot, Tel Aviv).
- **frequency**: `1d 1w 1m 1q 1y 8h event static snap mixed`.

## Time rules
- All datetimes are UTC, tz-naive, millisecond precision. Convert local exchange times before writing.
- `date` of a daily bar is the **exchange-local** session date; crypto is the **UTC** day.
- A table whose facts are not known on `date` carries `available_at` (and says how it was filled in its `time:` spec).
- Date columns never hold sentinels (`1900-01-01`, `1753-01-01`): those are null.

## Null policy
Missing is `null`. No zero-filling, no forward-filling inside stored tables, no interpolation. Forward-fill in *your* analysis, after the PIT join.

## Units
Prices are in the instrument currency (`instruments.currency`). Vietnam stock prices are in **thousand VND** (56.8 = 56,800 VND). Rates are percent
(4.25 = 4.25%). Ratios stored as ratios (0.25 = 25%) only where the column says `unit: ratio`. Factor returns are percent per day.
Each macro series carries its unit in `macro_series_meta.unit`.

## Multimedia normalization & provenance (`catalog/normalization.yaml`)
Documents extracted from HTML, PDF, or XLSX must be normalized through `src/data_harness/normalize.py` and ingested via `dh ingest-staged` (`/dh:extract`):
- Monetary values are scaled to each table's single canonical unit (default `currency_base`); `raw_unit` and `unit_multiplier` record the conversion.
- Parenthesized negatives `(1,234.5)` become `-1234.5`; null markers (`—`, `-`, `N/A`, blank) become `null`, never `0.0`.
- Raw fetched HTML/PDF/XLSX files are cached under `~/.cache/equitysi-dh/raw/<source>/<doc_hash>.<ext>` (never committed to git) and referenced via `doc_hash`, `source_url`, `extraction_method`, and `extractor_version`.

## Adding to the format
A new table = one `catalog/tables/<id>.yaml` + columns from the dictionary (add new names to `columns.yaml` with type and meaning). Reuse
names; never invent a second word for an existing concept (`date`, not `trading_date`/`timestamp`/`report_dt`).
