---
name: ingest
description: Add or refresh data in data-harness - run dh refresh, add a ticker/market/ETF/FX pair/crypto via YAML, add a new data source module and table spec, write through the validated writer, and keep the catalog true. Use when data is missing, stale, or a new source/market is needed.
---

# Ingest

## Download / update
```bash
dh update                              # everything, incremental (about 30-60 min); each job is independent, a failure is reported and skipped
dh update --skill commodities          # only one data skill's tables (same as skills/<skill>/scripts/update.py)
dh update --full                       # rebuild history (do this once after adding many symbols or a new source)
dh refresh equity_ohlcv_1d --only vn   # one table; --only: vn | yahoo | us,jp,... | worldbank,bis,pinksheet,... (macro providers)
dh validate && dh stats
```
Incremental = last stored date minus 7 days per symbol; unseen symbols get full history (equities/ETFs from 2010, everything else full).
First install: `make install` downloads everything into `~/.cache/equitysi-dh` (SKIP_DATA=1 skips it; `dh update` later). Cron-friendly.
Not refreshable (snapshots, no free live source): `free_float`, `index_valuation_1d`, the `vn.*` vendor macro series. Their tables say so; do not pretend otherwise.

## Add instruments - YAML only
`catalog/universes/{etf,index,fx,future,crypto,equity_extra}.yaml`:
```yaml
items:
  VNQI: [Vanguard Global ex-U.S. Real Estate ETF, real_estate]    # etf.yaml: symbol: [name, category]
```
then `dh refresh etf_ohlcv_1d --only us`. Equity universes also come from public constituent lists (`sources/wikipedia.py`, `universe.DEFAULT_LISTS`;
`sp400`, `sp600` are opt-in: `dh refresh equity_ohlcv_1d --only sp400`).
Any Yahoo ticker works: suffix -> market (`.T`=jp, `.HK`=hk, `.L`=gb, `.DE`=de, `.NS`=in ... see `refdata.SUFFIX_MARKET`).

## Add a new source (new data type or market)
1. **Probe first** (no key, no login, stable URL). Real data only; if no free real source exists, do not create the table.
2. `src/data_harness/sources/<name>.py`: one function per dataset returning a polars DataFrame in catalog column names. Use `sources.http.get` (retries, UA).
   Credentials are the only environment variables: `DH_FRED_API_KEY`, `DH_SEC_CONTACT` (optional); declare any new one in `catalog/sources.yaml` (`env:`).
3. If the shape is new: `catalog/tables/<table>.yaml` (grain, columns from `columns.yaml`, `time:` semantics, `caveats`, `checks`, `fks`) - add new columns to `columns.yaml` first.
4. Register a job in `refresh.JOBS` that calls `store.write_table(table, df, mode="upsert")`. The writer casts to the spec, rejects unknown columns and duplicate keys, partitions, sorts, writes zstd.
5. `dh refresh <table> && dh validate && dh stats`; add a test if the parser has edge cases.
6. Update the relevant domain skill (what it is, caveats, example).

Timestamps: convert to UTC naive ms; decide what `available_at` is and write it in the spec's `time.available`. Never store scrape time as data time (store it in no column; it is irrelevant).

## Staged multimedia ingest (`dh ingest-staged`)
For data extracted from HTML, PDF, or XLSX documents, follow `/dh:extract` (`catalog/normalization.yaml`); a PDF is first read with
`/dh:pdf-understand` (`dh pdf-prep` rotates pages upright at 300 DPI and converts them with anymd, then the Markdown and a vision reading
are cross-checked with `dh pdf-check` until they match). Source modules that download PDFs call `pdf_preprocess.pdf_bytes_to_markdown`
and fall back to `pypdf` only when the tools are missing. cache the raw artifact under `~/.cache/equitysi-dh/raw/<source>/<doc_hash>.<ext>`, write rows to JSONL/CSV/Parquet, and load through the validated staging gate:
```bash
dh ingest-staged <table> staged.jsonl --raw-unit "million" --tz America/New_York
```
`dh ingest-staged` normalizes monetary scales, shares, rates, accounting signs/nulls, dates, and UTC timestamps, upserts via `store.write_table`, and runs `dh validate <table>` with atomic rollback on error.

## Rules
- No synthetic rows, no interpolation, no zero-fill; vendor gaps stay null.
- Don't "fix" vendor values; if you must drop rows (ESTIMATION, null close) log the count in the job output and in `docs/`.
- Respect rate limits (SEC 10 req/s, Binance weight limits, polite sleeps) and keep one HTTP client (`sources/http.py`).
- Large partitions: keep each parquet file < 1 GB. If a table grows past that, split the partition key (e.g. by year) in the spec rather than writing huge files.

## Sources currently wired
Yahoo Finance (prices, actions, info) - Wikipedia (constituents) - VNDirect (VN prices, flows, ownership, statements) - US Treasury (curves) -
Ken French library (factors) - World Bank - BIS bulk (policy rates, CPI, property, EER) - ECB - Eurostat - BLS - NY Fed - Bank of Canada - Bank of England -
CFTC (TFF) - Binance (spot, funding) - SEC EDGAR (8-K index, XBRL company facts) - Federal Reserve (statements, speeches) - Hacker News, Mastodon,
Stack Exchange, Truth Social archive, World Bank Pink Sheet (commodity prices), CFTC disaggregated (commodity positioning). FRED is wired but needs a free
key (`DH_FRED_API_KEY`, series list in `catalog/universes/fred.yaml`); OECD and IMF were not reachable from the build environment. Full list with terms:
`skills/<data-skill>/references/sources.md`.
