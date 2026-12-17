---
name: extract
description: Extract, normalize, and ingest real market data from HTML pages, PDF documents, and XLSX spreadsheets into data-harness using catalog/normalization.yaml, raw artifact caching, provenance columns, and the dh ingest-staged validation gate. Coordinates with global pdf, xlsx, agent-browser, and web-scraping skills.
---

# Extract: multimedia (PDF / HTML / XLSX) normalization and staged ingest (`/dh:extract`)

Use this skill whenever an agent collects market, filing, corporate-action, commodity, macro, or research data from HTML pages, PDF reports, or Excel workbooks instead of a clean JSON API.

## 1. Choose the right collection tool (global skills)
- **PDF documents** (annual reports, central bank reports, World Bank/BIS working papers, exchange notices): follow `/dh:pdf-understand`, in this order:
  **Step 1** Tesseract rotation + DPI preprocessing (`dh pdf-prep`) -> **Step 2** `anymd` PDF-to-Markdown -> **Step 3** strong-model
  Vision reading of the upright 300 DPI pages (Claude Opus / Gemini Carbon) -> **Step 4** correction loop until Markdown and Vision
  match exactly (`dh pdf-check`; unresolved cells are `null` with a page citation) -> **Step 5** normalize per `catalog/normalization.yaml`
  -> **Step 6** `dh ingest-staged` + `dh validate`. The global `pdf` skill (`pypdf`, `pdfplumber`) is only a fallback when the tools are missing.
- **Spreadsheets** (EIA XLS, JPX/CSI/SSGA Excel files, statistical releases): use the installed `xlsx` skill (`openpyxl` for `.xlsx`, `xlrd` for `.xls`).
- **Dynamic or JS-rendered web pages** (interactive tables, exchange disclosure portals): use the installed `agent-browser` skill.
- **Static HTML / RSS / ethical scraping with fallback handling**: use the installed `web-scraping` skill and `data_harness.sources.http.get`. Never bypass CAPTCHAs, paywalls, or login walls; log blocked sources in `docs/DATA_QUALITY_LOG.md`.

## 2. Save the raw artifact first (provenance & auditability)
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
| `extraction_method` | `str` | `api` \| `html_parser` \| `pdf_parser` \| `xlsx_parser` \| `agent_html` \| `agent_pdf` (`agent_pdf` = rows that passed the `/dh:pdf-understand` loop) |
| `extractor_version` | `str` | Extractor/parser identifier (e.g. `data-harness/0.1`) |
| `raw_unit` | `str` | Original reported unit/scale before conversion (e.g. `tỷ VND`, `百万円`, `usd_thousand`) |
| `unit_multiplier` | `f64` | Factor applied so `canonical_value = raw_value * unit_multiplier` |

## 3. Normalization contract (`catalog/normalization.yaml`)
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

## 4. Validated staging ingest gate (`dh ingest-staged`)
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

## 5. Hard rules
- Real downloaded/extracted data only; `dh ingest-staged` refuses 0-row inputs and never fabricates or zero-fills gaps.
- Check `dh describe <table>` before staging to verify exact grain, column names, units, and time semantics (`/dh:conventions`, `/dh:point-in-time`).
- After adding a new table or source, run `dh validate && dh stats && dh coverage --write && dh skills generate` (`/dh:validate`, `/dh:ingest`).
