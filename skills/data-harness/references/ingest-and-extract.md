# Ingest and extract

Getting data into the lake: downloads, new sources, and documents (HTML / PDF / XLSX) through the staged gate.

## Ingest

### Download / update
```bash
dh update                              # everything, incremental (about 30-60 min); each job is independent, a failure is reported and skipped
dh update --domain commodities         # only one domain group's tables (alias --skill; same as scripts/update.py --domain commodities)
dh update --full                       # rebuild history (do this once after adding many symbols or a new source)
dh refresh equity_ohlcv_1d --only vn   # one table; --only: vn | yahoo | us,jp,... | worldbank,bis,pinksheet,... (macro providers)
dh validate && dh stats
```
Incremental = last stored date minus 7 days per symbol; unseen symbols get full history (equities/ETFs from 2010, everything else full).
First install: `make install` downloads everything into `~/.cache/equitysi-dh` (SKIP_DATA=1 skips it; `dh update` later). Cron-friendly.
Not refreshable (snapshots, no free live source): `free_float`, `index_valuation_1d`, the `vn.*` vendor macro series. Their tables say so; do not pretend otherwise.

### Add instruments - YAML only
`catalog/universes/{etf,index,fx,future,crypto,equity_extra}.yaml`:
```yaml
items:
  VNQI: [Vanguard Global ex-U.S. Real Estate ETF, real_estate]    # etf.yaml: symbol: [name, category]
```
then `dh refresh etf_ohlcv_1d --only us`. Equity universes also come from public constituent lists (`sources/wikipedia.py`, `universe.DEFAULT_LISTS`;
`sp400`, `sp600` are opt-in: `dh refresh equity_ohlcv_1d --only sp400`).
Any Yahoo ticker works: suffix -> market (`.T`=jp, `.HK`=hk, `.L`=gb, `.DE`=de, `.NS`=in ... see `refdata.SUFFIX_MARKET`).

### Add a new source (new data type or market)
1. **Probe first** (no key, no login, stable URL). Real data only; if no free real source exists, do not create the table.
2. `src/data_harness/sources/<name>.py`: one function per dataset returning a polars DataFrame in catalog column names. Use `sources.http.get` (retries, UA).
   Credentials are the only environment variables: `DH_FRED_API_KEY`, `DH_SEC_CONTACT` (optional); declare any new one in `catalog/sources.yaml` (`env:`).
3. If the shape is new: `catalog/tables/<table>.yaml` (grain, columns from `columns.yaml`, `time:` semantics, `caveats`, `checks`, `fks`) - add new columns to `columns.yaml` first.
4. Register a job in `refresh.JOBS` that calls `store.write_table(table, df, mode="upsert")`. The writer casts to the spec, rejects unknown columns and duplicate keys, partitions, sorts, writes zstd.
5. `dh refresh <table> && dh validate && dh stats`; add a test if the parser has edge cases.
6. Update the relevant domain reference (`skills/data-harness/references/domains/<group>.md`, hand-written part above the generated block: what it is, caveats, example), then `dh skills generate`.

Timestamps: convert to UTC naive ms; decide what `available_at` is and write it in the spec's `time.available`. Never store scrape time as data time (store it in no column; it is irrelevant).

### Staged multimedia ingest (`dh ingest-staged`)
For data extracted from HTML, PDF, or XLSX documents, follow [extract](ingest-and-extract.md) (`catalog/normalization.yaml`); a PDF is first read with
[pdf-understand](pdf-understand.md) (`dh pdf-prep` rotates pages upright at 300 DPI and converts them with anymd, then the Markdown and a vision reading
are cross-checked with `dh pdf-check` until they match). Source modules that download PDFs call `pdf_preprocess.pdf_bytes_to_markdown`
and fall back to `pypdf` only when the tools are missing. cache the raw artifact under `~/.cache/equitysi-dh/raw/<source>/<doc_hash>.<ext>`, write rows to JSONL/CSV/Parquet, and load through the validated staging gate:
```bash
dh ingest-staged <table> staged.jsonl --raw-unit "million" --tz America/New_York
```
`dh ingest-staged` normalizes monetary scales, shares, rates, accounting signs/nulls, dates, and UTC timestamps, upserts via `store.write_table`, and runs `dh validate <table>` with atomic rollback on error.

### Rules
- No synthetic rows, no interpolation, no zero-fill; vendor gaps stay null.
- Don't "fix" vendor values; if you must drop rows (ESTIMATION, null close) log the count in the job output and in `docs/`.
- Respect rate limits (SEC 10 req/s, Binance weight limits, polite sleeps) and keep one HTTP client (`sources/http.py`).
- Large partitions: keep each parquet file < 1 GB. If a table grows past that, split the partition key (e.g. by year) in the spec rather than writing huge files.

### Sources currently wired
Yahoo Finance (prices, actions, info) - Wikipedia (constituents) - VNDirect (VN prices, flows, ownership, statements) - US Treasury (curves) -
Ken French library (factors) - World Bank - BIS bulk (policy rates, CPI, property, EER) - ECB - Eurostat - BLS - NY Fed - Bank of Canada - Bank of England -
CFTC (TFF) - Binance (spot, funding) - SEC EDGAR (8-K index, XBRL company facts) - Federal Reserve (statements, speeches) - Hacker News, Mastodon,
Stack Exchange, Truth Social archive, World Bank Pink Sheet (commodity prices), CFTC disaggregated (commodity positioning). FRED is wired but needs a free
key (`DH_FRED_API_KEY`, series list in `catalog/universes/fred.yaml`); OECD and IMF were not reachable from the build environment. Full list with terms:
[sources.md](sources.md).

## Extract: multimedia (PDF / HTML / XLSX) normalization and staged ingest ([extract](ingest-and-extract.md))

Use this guide whenever an agent collects market, filing, corporate-action, commodity, macro, or research data from HTML pages, PDF reports, or Excel workbooks instead of a clean JSON API.

### 1. Choose the right collection tool (global skills)
- **PDF documents** (annual reports, central bank reports, World Bank/BIS working papers, exchange notices): follow [pdf-understand](pdf-understand.md), in this order:
  **Step 1** Tesseract rotation + DPI preprocessing (`dh pdf-prep`) -> **Step 2** `anymd` PDF-to-Markdown -> **Step 3** strong-model
  Vision reading of the upright 300 DPI pages (Claude Opus / Gemini Carbon) -> **Step 4** correction loop until Markdown and Vision
  match exactly (`dh pdf-check`; unresolved cells are `null` with a page citation) -> **Step 5** normalize per `catalog/normalization.yaml`
  -> **Step 6** `dh ingest-staged` + `dh validate`. The global `pdf` skill (`pypdf`, `pdfplumber`) is only a fallback when the tools are missing.
- **Spreadsheets** (EIA XLS, JPX/CSI/SSGA Excel files, statistical releases): use the installed `xlsx` skill (`openpyxl` for `.xlsx`, `xlrd` for `.xls`).
- **Dynamic or JS-rendered web pages** (interactive tables, exchange disclosure portals): use the installed `agent-browser` skill.
- **Static HTML / RSS / ethical scraping with fallback handling**: use the installed `web-scraping` skill and `data_harness.sources.http.get`. Never bypass CAPTCHAs, paywalls, or login walls; log blocked sources in `docs/DATA_QUALITY_LOG.md`.

### 2. Save the raw artifact first (provenance & auditability)
Never commit raw HTML/PDF/XLSX files to git. Cache every fetched raw document under `~/.cache/equitysi-dh/raw/<source>/<doc_hash>.<ext>` using `save_raw_artifact`:

```python
import data_harness as dh

doc_hash, raw_path = dh.save_raw_artifact("sec_edgar", raw_bytes, "html")
# -> stores ~/.cache/equitysi-dh/raw/sec_edgar/<sha256>.html
```

Record the six provenance columns (from `catalog/columns.yaml`) wherever the target table spec includes them:
| column | type | meaning |
|---|---|---|
| `source_url` | `str` | Canonical URL fetched |
| `doc_hash` | `str` | 64-char lowercase SHA-256 hex digest of raw HTML/PDF/XLSX bytes |
| `extraction_method` | `str` | `api` \| `html_parser` \| `pdf_parser` \| `xlsx_parser` \| `agent_html` \| `agent_pdf` (`agent_pdf` = rows that passed the [pdf-understand](pdf-understand.md) loop) |
| `extractor_version` | `str` | Extractor/parser identifier (e.g. `data-harness/0.1`) |
| `raw_unit` | `str` | Original reported unit/scale before conversion (e.g. `tỷ VND`, `百万円`, `usd_thousand`) |
| `unit_multiplier` | `f64` | Factor applied so `canonical_value = raw_value * unit_multiplier` |

### 3. Normalization contract (`catalog/normalization.yaml`)
Every rule is machine-enforced by `src/data_harness/normalize.py` and `dh ingest-staged`:

- **Monetary scales -> single canonical unit** (default `currency_base`: 1 USD = 1.0, 1 VND = 1.0; never mix millions and billions in one column):
  - `1` (`unit`, `currency_base`)
  - `1e3` (`thousand`, `K`, `nghìn`, `nghìn VND`, `千円`, `千元`, `천원`)
  - `1e4` (`万元`, `万円`, `만원`) | `1e5` (`lakh`) | `1e7` (`crore`)
  - `1e6` (`million`, `M`, `mn`, `triệu`, `triệu VND`, `百万円`, `백만원`)
  - `1e8` (`亿元`, `億円`, `억원`)
  - `1e9` (`billion`, `B`, `bn`, `tỷ`, `tỷ VND`, `十億円`)
  - `1e12` (`trillion`, `T`, `nghìn tỷ`, `兆円`, `조원`)
  - Always preserve `currency` (ISO-4217) alongside normalized monetary columns.
- **Share counts -> `unit: shares`**: scale `thousand_shares` / `million_shares` / `万股` / `千株` / Taiwan 1,000-share lots (`張`) to exact share counts.
- **Rates, percentages, ratios, bps**: strictly respect each column's declared unit:
  - `unit: percent`: `4.25` means `4.25%` (`"4.25%"` -> `4.25`, `"25 bps"` -> `0.25`)
  - `unit: ratio`: `0.0425` means `4.25%` (`"4.25%"` -> `0.0425`, `"25 bps"` -> `0.0025`)
  - `unit: bps`: `25` means `0.25%` (`"4.25%"` -> `425.0`)
- **Physical commodity units**: convert only within the same physical family declared in `catalog/normalization.yaml` (`thousand_barrels`, `thousand_barrels_per_day`, `bcf`, `million_metric_tons`, `million_bushels`, `mmbtu`). Never convert barrels to metric tons without a product-specific density.
- **Accounting signs & nulls**:
  - Parenthesized negatives `(1,234.5)` and Unicode minus `−1,234.5` -> `-1234.5`.
  - Blank cells, `—`, `–`, `-`, `N/A`, `n.a.`, `null`, `không có`, `暂无`, `該当なし` -> `null` (**never `0.0`**).
- **Dates & timezones**:
  - Normalize `dd/mm/yyyy`, ROC calendar (`115/11/09`, `1151109`, `民國115年11月9日`), Japanese eras (`令和6年5月1日`, `R6.5.1`, `平成31年4月30日`), Vietnamese (`ngày 15 tháng 11 năm 2026`), CJK (`2026年11月15日`), and English textual dates to ISO `date` (`YYYY-MM-DD`).
  - Convert every `available_at` publication timestamp from the local exchange/agency IANA timezone (`America/New_York`, `Asia/Ho_Chi_Minh`, `Asia/Tokyo`, `Asia/Hong_Kong`, `Europe/Berlin`, `Europe/London`) to **UTC tz-naive ms**.
  - **NEVER write a scrape timestamp into `available_at` or `date`.** If the source gives no publication timestamp, store `null` and document the PIT lag in the table spec.

### 4. Validated staging ingest gate (`dh ingest-staged`)
Stage extracted rows as `.jsonl`, `.csv`, or `.parquet`, then ingest through the schema gate (normalizes values, checks provenance, upserts via `store.write_table`, runs `dh validate <table>`, and rolls back atomically on any ERROR):

```bash
# Dry-run first to verify normalization and schema
dh ingest-staged fundamental_facts staged.jsonl --raw-unit "tỷ VND" --tz Asia/Ho_Chi_Minh --dry-run

# Normalize, upsert, and validate
dh ingest-staged fundamental_facts staged.jsonl --raw-unit "tỷ VND" --tz Asia/Ho_Chi_Minh
dh ingest-staged yield_curve_1d curves.csv --dayfirst
```

From Python:
```python
import data_harness as dh

res = dh.ingest_staged(
    "commodity_fundamentals",
    "eia_staged.jsonl",
    tz="America/New_York",
    mode="upsert",
)
```

### 5. Hard rules
- Real downloaded/extracted data only; `dh ingest-staged` refuses 0-row inputs and never fabricates or zero-fills gaps.
- Check `dh describe <table>` before staging to verify exact grain, column names, units, and time semantics ([conventions](conventions.md), [point-in-time](point-in-time.md)).
- After adding a new table or source, run `dh validate && dh stats && dh coverage --write && dh skills generate` ([validate](catalog-and-validation.md), [ingest](ingest-and-extract.md)).
