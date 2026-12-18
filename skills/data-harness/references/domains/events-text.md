# Events and text

## Tables
| table | rows | what | time key |
|---|---|---|---|
| `filings` | SEC 8-K index of S&P 500 companies since 2016 | accession, items (2.02 earnings, 5.02 officers, 1.01 agreements, 8.01 other...), url | `available_at` = EDGAR acceptance (UTC) |
| `filing_documents` | Extracted SEC 8-K / 10-K / 10-Q HTML sections (Item 2.02/1.01/5.02, Risk Factors, MD&A, Debt Footnotes) | section, text, `doc_hash` | `available_at` = EDGAR acceptance (UTC) |
| `insider_trades` | SEC Form 4 XML insider buys/sells/awards | insider_name, transaction_code, shares, price | `available_at` = EDGAR acceptance (UTC) |
| `earnings_events` | SEC 8-K Item 2.02 + XBRL actuals (us), VN results, CN Eastmoney | eps_actual, revenue_actual, net_income_actual | `available_at` (UTC) |
| `central_bank_comms` | Fed, ECB, BoE, and BoJ statements, minutes, speeches, press releases (full text) | doc_type, speaker, venue | `available_at` (UTC) |
| `policy_rate_decisions` | Fed, ECB, BoE, BoJ, PBoC, SBV policy rate decisions/changes | rate before/after, bps, action | `available_at` |
| `news_articles` | Official SEC, CFTC, HKEX, JPX, ECB, BoE, BoJ RSS + VNDirect market news | title, summary, text, url | `available_at` (UTC) |
| `research_reports` | Public World Bank & BIS working paper PDFs (extracted via `pypdf`) | title, author, summary, text, page_count, `doc_hash` | `available_at` (UTC) |
| `text_posts` | `truth_social`, `hackernews`, `mastodon`, `stackexchange_money/_quant/_economics` | raw text, author, engagement | `available_at` (post time, UTC) |
| `capital_events` (vn) | issuance / rights / bonus shares | see [vietnam-market](vietnam-market.md) | `available_at` (date) |

Only raw text and counters are stored - **no sentiment, no labels**. Derive them yourself with a documented method.

## Event-study alignment
```python
import data_harness as dh, polars as pl
ev = dh.load("filings", market="us").filter(pl.col("items").str.contains("2.02"))           # earnings releases
px = dh.load("equity_ohlcv_1d", market="us", start="2016-01-01").select("symbol","date","close")
# first session whose close is AFTER the event: US filings accepted after 20:00 UTC (16:00 ET) belong to the next session
ev = ev.with_columns(pl.when(pl.col("available_at").dt.hour() >= 20).then(pl.col("available_at").dt.date() + pl.duration(days=1)).otherwise(pl.col("available_at").dt.date()).alias("event_day"))
# CAR window: use sessions >= event_day (join on trading calendar, not calendar days)
```
Rules: (1) decide market hours per market; (2) events on non-trading days map to the next session; (3) estimation window must end before the event; (4) use `symbol` for filings (company-level) and market-level indices for macro/Fed/Trump posts.

## Fed text
```python
fomc = dh.load("central_bank_comms", market="us", doc_type="press_release").filter(pl.col("title").str.contains("FOMC statement"))
# statement-to-statement change: difflib / token set diff of consecutive `text` (hawkish/dovish features must be your own)
```
- Minutes appear ~3 weeks after the meeting; their `available_at` is the release time, not the meeting date.
- Speeches: `available_at` is the posting time, often after the live delivery - for intraday work the market already knew.
- Decisions: 14:00 New York announcement -> `available_at` 18:00 or 19:00 UTC; same-day close already reflects it.

## Social posts
```python
tw = dh.load("text_posts", source="truth_social", start="2025-01-01").select("available_at","text","score","n_replies","n_reposts")
```
- Engagement counters (`score`, `n_replies`, `n_reposts`, `n_views`) are **as of download**, not as of posting: they leak the post's later reception. Do not use them as features at post time.
- `matched_query` records which collection query matched (selection bias: Hacker News/Mastodon are keyword-sampled, not complete).
- Posts can be deleted later; the archive is a point-in-time capture of what existed at download.
- Truth Social is a single account (Donald Trump); `author` is a constant. Timestamps are UTC.
- Text is raw: URLs, HTML-stripped, may contain emoji and ALL CAPS - keep case if you use it as a signal.

## Joining text to prices safely
Aggregate posts into the session they precede: `session_date = next trading date with close after available_at`; features for day *d* use posts with `available_at <= close(d)`; labels start at the next open/close.

## Caveats
- `filings` covers current S&P 500 members only (survivorship) and 8-K/8-K/A forms only; full-text of filings is behind `url` (not stored).
- Fed comms since 2016-01 only (press releases classified "Monetary Policy" + speeches/testimony).
- Stack Exchange items are top-voted questions, not time-complete.

<!-- dh:generated:start -->
## Tables (generated)

Generated from `catalog/` by `dh skills generate`. Types: str, f64, i64, i32, bool, date, datetime (UTC, ms, tz-naive). Full point-in-time matrix: [../point-in-time.md](../point-in-time.md#pit-matrix). Explore live: `dh describe <table>`, `dh sample <table>`.

| table | what | time column | PIT |
|---|---|---|---|
| [`central_bank_comms`](#central_bank_comms) | Central-bank communications (full text) | `available_at` | safe |
| [`earnings_events`](#earnings_events) | Corporate earnings release events (point-in-time) | `available_at` | safe |
| [`filings`](#filings) | Regulatory filings index (SEC 8-K) | `available_at` | safe |
| [`insider_trades`](#insider_trades) | Insider trading disclosures (SEC Form 4) | `available_at` | safe |
| [`filing_documents`](#filing_documents) | Extracted regulatory filing sections (full text) | `available_at` | safe |
| [`news_articles`](#news_articles) | Official exchange, regulator, and market news articles | `available_at` | safe |
| [`research_reports`](#research_reports) | Public institutional macro and market research reports (PDFs) | `available_at` | safe |
| [`text_posts`](#text_posts) | Public text posts (social, forums, Q&A) | `date` | safe |

Download / update: `dh update --domain events-text` or `python scripts/update.py --domain events-text` (`central_bank_comms`, `earnings_events`, `filings`, `insider_trades`, `filing_documents`, `news_articles`, `research_reports`, `text_posts`); `--full` rebuilds history.

<a id="central_bank_comms"></a>
### `central_bank_comms` - Central-bank communications (full text)

Central bank statements, minutes, speeches, press releases and testimony across the Federal Reserve (us), ECB (eu), Bank of England (gb), Bank of Japan (jp) and State Bank of Vietnam (vn; Vietnamese press releases whose attached PDF is read through pdf_preprocess + anymd) with full text and UTC release times.

| | |
|---|---|
| domain / path | `events/central_bank_comms` |
| partition | `market` |
| frequency | `event` |
| grain (unique key) | `market, bank, url` |
| refresh | live - `dh refresh central_bank_comms` |
| sources | `federalreserve.gov` (official), `ecb` (official), `boe` (official), `boj` (official), `sbv` (official) |
| see also | `policy_rate_decisions` |

**Look-ahead / point-in-time**

- time column: `available_at` (publication)
- available: available_at
- pit_safe: `yes`
- safe join: `dh.asof_join(panel, t, right_available='available_at')`
- **LOOK-AHEAD WARNING**: Minutes publish ~3 weeks after the meeting (`available_at` = release, not meeting date); speeches are timestamped when posted, often after delivery.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `bank` | str | - | no (key) | Central bank code (fed, ecb, boj, sbv ...). |
| `doc_type` | str | - | yes | statement / minutes / speech / testimony / press_release ... |
| `available_at` | datetime | - | yes | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. **Time column of this table** (publication). **PIT key: filter `available_at <= t` (null = unknown publication time: apply the table's fallback rule, never a scrape time).** |
| `title` | str | - | yes | Title/headline. |
| `speaker` | str | - | yes (may be all null) | Speaker (speeches/testimony). |
| `venue` | str | - | yes (may be all null) | Venue / event of a speech. |
| `url` | str | - | no (key) | Canonical URL of the document / filing / post. |
| `text` | str | - | yes | Full raw text (body). |

**Caveats**
- Minutes are published 3 weeks after the meeting; the meeting date is NOT available_at.
- Speeches are often scheduled: available_at is the posting time, not the delivery time, and can lag it.
- SBV (vn) prints only the publication date: available_at is 23:59:59 Asia/Ho_Chi_Minh of that day (conservative). The text is the anymd Markdown of the attached PDF (first 8 pages), in Vietnamese; when the PDF cannot be read the title is the text. sbv.gov.vn sits behind an F5 WAF that answers 'Request Rejected' to document downloads after a few requests, so most SBV rows carry only the title; the WAF is not bypassed (DATA_QUALITY_LOG.md).

<a id="earnings_events"></a>
### `earnings_events` - Corporate earnings release events (point-in-time)

Point-in-time corporate earnings announcements combining SEC EDGAR 8-K Item 2.02 acceptance timestamps with XBRL
reported EPS, revenue, and net income for US companies, plus Japan earnings releases (TSE TDnet 決算短信 timestamps, no values), China/Hong Kong earnings disclosures (Eastmoney
NOTICE_DATE) and Vietnam results announcements (`vietstock_snapshot` / VNDirect).

| | |
|---|---|
| domain / path | `events/earnings_events` |
| partition | `market` |
| frequency | `event` |
| grain (unique key) | `market, symbol, period_end, available_at` |
| refresh | live - `dh refresh earnings_events` |
| sources | `sec_edgar` (official), `sec_xbrl` (official), `eastmoney` (aggregator), `vndirect` (aggregator), `vietstock_snapshot` (aggregator), `tdnet` (official) |
| see also | `filings`, `fundamental_facts`, `filing_documents` |

**Look-ahead / point-in-time**

- time column: `available_at` (publication)
- available: available_at (exact SEC 8-K acceptance UTC or disclosure timestamp)
- pit_safe: `yes`
- safe join: `dh.asof_join(panel, t, right_available='available_at')`
- **LOOK-AHEAD WARNING**: After-hours releases belong to the next session; join on `available_at`, not the fiscal period.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `symbol` | str | - | no (key) | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `period_end` | date | - | no (key) | Last day of the fiscal period a fundamental fact covers. Table note: Fiscal quarter or fiscal year end covered by the earnings release. **LOOK-AHEAD: period end, NOT publication - never join on it.** |
| `available_at` | datetime | - | no (key) | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. Table note: UTC timestamp when the earnings release became public (SEC 8-K Item 2.02 acceptance time or exchange disclosure date). **Time column of this table** (publication). **PIT key: filter `available_at <= t` (null = unknown publication time: apply the table's fallback rule, never a scrape time).** |
| `fiscal_year` | i32 | - | yes (may be all null) | Fiscal year of the period. |
| `fiscal_period` | str | - | yes (may be all null) | Q1 / Q2 / Q3 / Q4 / FY / H1 / H2 / TTM. |
| `eps_actual` | f64 | currency per share | yes (may be all null) | Reported actual earnings per share (diluted where available). |
| `revenue_actual` | f64 | currency | yes (may be all null) | Reported actual revenue in canonical base currency units. |
| `net_income_actual` | f64 | currency | yes (may be all null) | Reported actual net income in canonical base currency units. |
| `currency` | str | - | yes (may be all null) | ISO-4217 currency the prices/values are quoted in. |
| `form` | str | - | yes (may be all null) | Regulatory form type (10-K, 10-Q, 8-K ...). |
| `accession` | str | - | yes (may be all null) | Regulator filing id (SEC accession number). |
| `source` | str | - | yes | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `source_url` | str | - | yes (may be all null) | URL of the page/document the row was extracted from. |
| `extraction_method` | str | - | yes | How the row was extracted: api / html_parser / xlsx_parser / agent_html / agent_browser (JS-rendered public page via agent-browser) / pdf_parser (PDF text layer, pypdf fallback) / anymd_pdf (Tesseract OSD upright 300 DPI pages + anymd Markdown) / agent_pdf_vision (anymd Markdown cross-checked against a vision reading of the page images with dh pdf-check; agent_pdf is its legacy name). Allowed values: catalog/normalization.yaml provenance.extraction_methods. |
| `extractor_version` | str | - | yes | Identifier and version of the extractor or parser (e.g. data-harness/0.1). |

**Caveats**
- US rows pair SEC 8-K Item 2.02 (Results of Operations) filing acceptance times with the matching quarter's SEC XBRL EPS/revenue/net income.
- Japan rows (TDnet) carry the release timestamp and fiscal period only (values null); TDnet keeps ~30 days online, so history accumulates with `dh update earnings_events`. `fiscal_year` is the year in which the fiscal year ends; Japanese Q4 is stored as FY.
- Actual values are in canonical base currency units (USD, CNY, HKD, VND) and per-share currency for EPS.
- No consensus analyst estimates are fabricated; only actual reported figures and official release timestamps are stored.

**Checks** (`dh validate`)
- `available_not_before_period_end`: violation `available_at::DATE < period_end`, tolerated 0.01

<a id="filings"></a>
### `filings` - Regulatory filings index (SEC 8-K)

SEC EDGAR 8-K filings (current reports) of US large caps with the exact acceptance time and item codes. Text of the filing is at `url`.

| | |
|---|---|
| domain / path | `events/filings` |
| partition | `market` |
| frequency | `event` |
| grain (unique key) | `market, accession` |
| refresh | live - `dh refresh filings` |
| sources | `sec_edgar` (official) |
| see also | `fundamental_facts` |

**Look-ahead / point-in-time**

- time column: `available_at` (publication)
- available: available_at (EDGAR acceptance time, UTC)
- pit_safe: `yes`
- safe join: `dh.asof_join(panel, t, right_available='available_at')`
- **LOOK-AHEAD WARNING**: Current S&P 500 members only (survivorship). Accepted after 20:00 UTC (16:00 New York) = next session.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `symbol` | str | - | yes | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `cik` | i64 | - | yes | SEC Central Index Key. |
| `accession` | str | - | no (key) | Regulator filing id (SEC accession number). |
| `form` | str | - | yes | Regulatory form type (10-K, 10-Q, 8-K ...). |
| `items` | str | - | yes (may be all null) | Comma-separated 8-K item codes. |
| `report_date` | date | - | yes | Calendar date stated on the filing/report. **Date printed on the report; not a publication timestamp.** |
| `available_at` | datetime | - | yes | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. **Time column of this table** (publication). **PIT key: filter `available_at <= t` (null = unknown publication time: apply the table's fallback rule, never a scrape time).** |
| `document_description` | str | - | yes (may be all null) | Filing document description. |
| `url` | str | - | yes | Canonical URL of the document / filing / post. |

**Caveats**
- Item 2.02 = earnings release; 5.02 = executive change; 1.01 = material agreement; 8.01 = other events.

<a id="insider_trades"></a>
### `insider_trades` - Insider trading disclosures (SEC Form 4)

Structured insider open-market purchases, sales, awards, and option exercises parsed directly from official SEC EDGAR
Form 4 XML filings with exact EDGAR acceptance timestamps (`available_at`), transaction codes, share counts, prices,
and post-transaction beneficial ownership.

| | |
|---|---|
| domain / path | `events/insider_trades` |
| partition | `market` |
| frequency | `event` |
| grain (unique key) | `market, symbol, filing_id, line_id` |
| refresh | live - `dh refresh insider_trades` |
| sources | `sec_edgar` (official) |
| see also | `filings`, `institutional_holdings`, `ownership_holders` |

**Look-ahead / point-in-time**

- time column: `available_at` (publication)
- available: available_at (SEC EDGAR acceptance time, UTC)
- pit_safe: `yes`
- safe join: `dh.asof_join(panel, t, right_available='available_at')`
- **LOOK-AHEAD WARNING**: Use the EDGAR acceptance time (`available_at`), not the transaction date.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `symbol` | str | - | no (key) | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `filing_id` | str | - | no (key) | Regulator or exchange filing identifier (SEC accession number, notice id ...). |
| `line_id` | str | - | no (key) | Row or transaction line identifier within a filing. |
| `date` | date | - | yes (may be all null) | Observation date: the local exchange session date for prices, the reference period end for macro series. Table note: Transaction date reported inside the Form 4 XML. **PIT: known after the session/day of `date` closes.** |
| `available_at` | datetime | - | yes | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. Table note: Exact SEC EDGAR filing acceptance timestamp (UTC, ms) — the point-in-time key. **Time column of this table** (publication). **PIT key: filter `available_at <= t` (null = unknown publication time: apply the table's fallback rule, never a scrape time).** |
| `cik` | i64 | - | yes (may be all null) | SEC Central Index Key. |
| `insider_name` | str | - | yes | Name of the reporting insider or beneficial owner. |
| `insider_title` | str | - | yes (may be all null) | Role or relationship of the reporting insider (CEO, CFO, Director, 10% Owner ...). |
| `transaction_code` | str | - | yes | Regulator transaction code (e.g. SEC Form 4 P=purchase, S=sale, A=award, M=exercise). |
| `action` | str | - | yes | HIKE / CUT / HOLD for decisions; dividend / split for corporate actions. Table note: BUY / SELL / AWARD / EXERCISE / OTHER derived from Form 4 transactionCode. |
| `number_of_shares` | f64 | shares | yes | Number of shares involved. |
| `price` | f64 | vnd | yes (may be all null) | Issue/exercise price. |
| `transaction_value` | f64 | currency | yes (may be all null) | Total monetary value of the transaction in canonical base currency units. |
| `currency` | str | - | yes | ISO-4217 currency the prices/values are quoted in. |
| `shares_after` | f64 | shares | yes (may be all null) | Shares beneficially owned after the transaction. |
| `is_direct` | bool | - | yes (may be all null) | True if ownership is direct; False if indirect. |
| `source` | str | - | yes | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `source_url` | str | - | yes (may be all null) | URL of the page/document the row was extracted from. |
| `doc_hash` | str | - | yes (may be all null) | SHA-256 hex digest of the raw HTML/PDF/XLSX artifact cached under ~/.cache/equitysi-dh/raw/<source>/<doc_hash>.<ext>. |
| `extraction_method` | str | - | yes | How the row was extracted: api / html_parser / xlsx_parser / agent_html / agent_browser (JS-rendered public page via agent-browser) / pdf_parser (PDF text layer, pypdf fallback) / anymd_pdf (Tesseract OSD upright 300 DPI pages + anymd Markdown) / agent_pdf_vision (anymd Markdown cross-checked against a vision reading of the page images with dh pdf-check; agent_pdf is its legacy name). Allowed values: catalog/normalization.yaml provenance.extraction_methods. |
| `extractor_version` | str | - | yes | Identifier and version of the extractor or parser (e.g. data-harness/0.1). |

**Caveats**
- Join strictly on `available_at` (SEC filing acceptance time), never on transaction `date` (Form 4 allows up to 2 business days to file).
- Transaction price can be null for equity grants, gifts, or conversions (codes A, G, M, F).
- HKEX SDI, UK RNS, and Vietnamese insider filings lack unauthenticated bulk XML APIs and are documented in DATA_QUALITY_LOG.md.

**Checks** (`dh validate`)
- `non_negative_shares`: violation `number_of_shares < 0`, tolerated 0.0

<a id="filing_documents"></a>
### `filing_documents` - Extracted regulatory filing sections (full text)

Structured text sections extracted from official SEC EDGAR HTML filings (8-K Item 2.02 Earnings, Item 1.01 Material
Agreements, Item 5.02 Officer/Director Changes; the latest 10-K (Item 1A Risk Factors, Item 7 MD&A, Debt Footnote) and
10-Q (Item 1A, Part I Item 2 MD&A, Debt Footnote) of 40 large US issuers) with
exact EDGAR acceptance timestamps (`available_at`), raw HTML SHA-256 `doc_hash`, and provenance metadata.

| | |
|---|---|
| domain / path | `text/filing_documents` |
| partition | `market` |
| frequency | `event` |
| grain (unique key) | `market, accession, section` |
| refresh | live - `dh refresh filing_documents` |
| sources | `sec_edgar` (official) |
| see also | `filings`, `earnings_events`, `fundamental_facts` |

**Look-ahead / point-in-time**

- time column: `available_at` (publication)
- available: available_at (SEC EDGAR acceptance time UTC)
- pit_safe: `yes`
- safe join: `dh.asof_join(panel, t, right_available='available_at')`
- **LOOK-AHEAD WARNING**: Accepted after 20:00 UTC (16:00 New York) = next session.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `symbol` | str | - | yes | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `cik` | i64 | - | yes (may be all null) | SEC Central Index Key. |
| `accession` | str | - | no (key) | Regulator filing id (SEC accession number). |
| `form` | str | - | yes | Regulatory form type (10-K, 10-Q, 8-K ...). |
| `section` | str | - | no (key) | Structured section identifier inside a regulatory filing (item_2_02, item_1_01, item_5_02, item_1a_risk_factors, item_7_mda, debt_footnote ...). Table note: item_2_02 / item_1_01 / item_5_02 / item_1a_risk_factors / item_7_mda (10-K) / item_2_mda (10-Q) / debt_footnote / body. |
| `report_date` | date | - | yes (may be all null) | Calendar date stated on the filing/report. **Date printed on the report; not a publication timestamp.** |
| `available_at` | datetime | - | yes | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. Table note: Exact SEC EDGAR acceptance timestamp (UTC ms). **Time column of this table** (publication). **PIT key: filter `available_at <= t` (null = unknown publication time: apply the table's fallback rule, never a scrape time).** |
| `title` | str | - | yes (may be all null) | Title/headline. |
| `text` | str | - | yes | Full raw text (body). |
| `source` | str | - | yes | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `source_url` | str | - | yes (may be all null) | URL of the page/document the row was extracted from. |
| `doc_hash` | str | - | yes (may be all null) | SHA-256 hex digest of the raw HTML/PDF/XLSX artifact cached under ~/.cache/equitysi-dh/raw/<source>/<doc_hash>.<ext>. |
| `extraction_method` | str | - | yes | How the row was extracted: api / html_parser / xlsx_parser / agent_html / agent_browser (JS-rendered public page via agent-browser) / pdf_parser (PDF text layer, pypdf fallback) / anymd_pdf (Tesseract OSD upright 300 DPI pages + anymd Markdown) / agent_pdf_vision (anymd Markdown cross-checked against a vision reading of the page images with dh pdf-check; agent_pdf is its legacy name). Allowed values: catalog/normalization.yaml provenance.extraction_methods. |
| `extractor_version` | str | - | yes | Identifier and version of the extractor or parser (e.g. data-harness/0.1). |

**Caveats**
- Raw HTML documents are cached locally under `~/.cache/equitysi-dh/raw/sec_edgar/<doc_hash>.html` (not committed to git) and linked via `doc_hash`.
- Long sections are trimmed cleanly at 60,000 characters to keep Parquet partitions compact while preserving full narrative substance.
- Only raw extracted text is stored; sentiment or NLP embeddings belong in consuming research projects.

<a id="news_articles"></a>
### `news_articles` - Official exchange, regulator, and market news articles

Official press releases and market news collected from regulatory and exchange RSS/API feeds: SEC Press Releases,
CFTC Press Releases, HKEX News Releases, JPX Markets News, ECB Press Releases, Bank of England News, Bank of Japan
What's New, and VNDirect Vietnam market news, with UTC publication timestamps and provenance.

| | |
|---|---|
| domain / path | `text/news_articles` |
| partition | `source` |
| frequency | `event` |
| grain (unique key) | `source, article_id` |
| refresh | live - `dh refresh news_articles` |
| sources | `sec_edgar` (official), `cftc` (official), `hkex` (official), `jpx` (official), `ecb` (official), `boe` (official), `boj` (official), `vndirect` (aggregator) |
| see also | `central_bank_comms`, `research_reports`, `text_posts` |

**Look-ahead / point-in-time**

- time column: `available_at` (publication)
- available: available_at (UTC)
- pit_safe: `yes`
- safe join: `dh.asof_join(panel, t, right_available='available_at')`

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `source` | str | - | no (key) | Where the row came from (vendor / dataset id). Also the partition key of text_posts. Partition column (in the path, not inside the file). |
| `article_id` | str | - | no (key) | Unique article identifier within a news source. |
| `market` | str | - | yes (may be all null) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `date` | date | - | yes | Observation date: the local exchange session date for prices, the reference period end for macro series. **PIT: known after the session/day of `date` closes.** |
| `available_at` | datetime | - | yes | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. Table note: Official publication timestamp from RSS pubDate / feed metadata converted to UTC ms. **Time column of this table** (publication). **PIT key: filter `available_at <= t` (null = unknown publication time: apply the table's fallback rule, never a scrape time).** |
| `title` | str | - | yes | Title/headline. |
| `summary` | str | - | yes (may be all null) | Structured summary or abstract of a news article or research report. |
| `text` | str | - | yes (may be all null) | Full raw text (body). |
| `url` | str | - | yes (may be all null) | Canonical URL of the document / filing / post. |
| `lang` | str | - | yes (may be all null) | Language code if known. |
| `tags` | str | - | yes (may be all null) | Comma-separated tags/hashtags/matched queries. |
| `doc_hash` | str | - | yes (may be all null) | SHA-256 hex digest of the raw HTML/PDF/XLSX artifact cached under ~/.cache/equitysi-dh/raw/<source>/<doc_hash>.<ext>. |
| `extraction_method` | str | - | yes | How the row was extracted: api / html_parser / xlsx_parser / agent_html / agent_browser (JS-rendered public page via agent-browser) / pdf_parser (PDF text layer, pypdf fallback) / anymd_pdf (Tesseract OSD upright 300 DPI pages + anymd Markdown) / agent_pdf_vision (anymd Markdown cross-checked against a vision reading of the page images with dh pdf-check; agent_pdf is its legacy name). Allowed values: catalog/normalization.yaml provenance.extraction_methods. |
| `extractor_version` | str | - | yes | Identifier and version of the extractor or parser (e.g. data-harness/0.1). |

**Caveats**
- RSS feeds expose rolling recent releases; periodic `dh update news_articles` builds a deeper point-in-time archive.
- Raw text and official summaries only — no sentiment scores or return labels.

<a id="research_reports"></a>
### `research_reports` - Public institutional macro and market research reports (PDFs)

Public macroeconomic and financial research papers published as PDFs by the World Bank (Policy Research Working Papers,
Documents & Reports API), the Bank for International Settlements (BIS Working Papers), the Federal Reserve Board (FEDS),
the European Central Bank (Working Paper Series), the Bank of England (Staff Working Papers) and the Bank of Japan
(Working Papers, BOJ Reviews). Every PDF is cached under `~/.cache/equitysi-dh/raw/<source>/<doc_hash>.pdf` and read
with `pdf_preprocess` (Tesseract OSD turns each page upright, pages rendered at 300 DPI) followed by `anymd` Markdown
(`references/pdf-understand.md`). Rows whose title block (series, number, title, date) was also read by a vision model from the
upright page image and agreed with the Markdown under `dh pdf-check` carry `extraction_method = agent_pdf_vision`.

| | |
|---|---|
| domain / path | `text/research_reports` |
| partition | `source` |
| frequency | `event` |
| grain (unique key) | `source, report_id` |
| refresh | live - `dh refresh research_reports` |
| sources | `worldbank_docs` (official), `bis` (official), `federalreserve.gov` (official), `ecb` (official), `boe` (official), `boj` (official) |
| see also | `news_articles`, `central_bank_comms`, `filing_documents` |

**Look-ahead / point-in-time**

- time column: `available_at` (publication)
- available: available_at (official publication date/time UTC from the publisher's feed or API)
- pit_safe: `yes`
- safe join: `dh.asof_join(panel, t, right_available='available_at')`

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `source` | str | - | no (key) | Where the row came from (vendor / dataset id). Also the partition key of text_posts. Table note: Publisher: worldbank_docs, bis, fed (Federal Reserve Board FEDS; catalog source federalreserve.gov, a partition name cannot hold a dot), ecb, boe, boj. Partition column (in the path, not inside the file). |
| `report_id` | str | - | no (key) | Unique report identifier within a research report source. |
| `market` | str | - | yes (may be all null) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `date` | date | - | yes | Observation date: the local exchange session date for prices, the reference period end for macro series. **PIT: known after the session/day of `date` closes.** |
| `available_at` | datetime | - | yes | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. **Time column of this table** (publication). **PIT key: filter `available_at <= t` (null = unknown publication time: apply the table's fallback rule, never a scrape time).** |
| `title` | str | - | yes | Title/headline. Table note: Title as printed on page 1. The FEDS feed appends `(Revised)` to revised papers; it is dropped from the title and `revised` is added to `tags`. |
| `author` | str | - | yes (may be all null) | Author handle. |
| `doc_type` | str | - | yes (may be all null) | statement / minutes / speech / testimony / press_release ... |
| `summary` | str | - | yes (may be all null) | Structured summary or abstract of a news article or research report. |
| `text` | str | - | yes (may be all null) | Full raw text (body). Table note: anymd Markdown of the first 12 upright pages (`<!-- page N -->` marks pages), trimmed at 50,000 characters. |
| `page_count` | i32 | - | yes (may be all null) | Number of pages extracted from a PDF document. Table note: Number of pages of the PDF (the text holds the first 12). |
| `url` | str | - | yes (may be all null) | Canonical URL of the document / filing / post. |
| `lang` | str | - | yes (may be all null) | Language code if known. |
| `tags` | str | - | yes (may be all null) | Comma-separated tags/hashtags/matched queries. |
| `doc_hash` | str | - | yes (may be all null) | SHA-256 hex digest of the raw HTML/PDF/XLSX artifact cached under ~/.cache/equitysi-dh/raw/<source>/<doc_hash>.<ext>. Table note: SHA-256 hex digest of the downloaded PDF cached in `~/.cache/equitysi-dh/raw/<source>/<doc_hash>.pdf`; the upright page PNGs are in `~/.cache/equitysi-dh/cache/pdf_prep/<doc_hash>/`. |
| `extraction_method` | str | - | yes | How the row was extracted: api / html_parser / xlsx_parser / agent_html / agent_browser (JS-rendered public page via agent-browser) / pdf_parser (PDF text layer, pypdf fallback) / anymd_pdf (Tesseract OSD upright 300 DPI pages + anymd Markdown) / agent_pdf_vision (anymd Markdown cross-checked against a vision reading of the page images with dh pdf-check; agent_pdf is its legacy name). Allowed values: catalog/normalization.yaml provenance.extraction_methods. Table note: anymd_pdf = pdf_preprocess + anymd only; agent_pdf_vision = title block also verified against the page image (dh pdf-check); pdf_parser = pypdf fallback when the tools were missing. |
| `extractor_version` | str | - | yes | Identifier and version of the extractor or parser (e.g. data-harness/0.1). |

**Caveats**
- Text covers the first 12 pages of each PDF, trimmed at 50,000 characters; the complete PDF is cached locally by `doc_hash`.
- The vision cross-check covers the title block of page 1 (series, number, title, printed date), not every number in the body; tables inside a report are not extracted into rows here.
- World Bank `available_at` is the document date of the WDS API and BIS `available_at` the RDF feed date (calendar dates, 00:00 UTC); FEDS, ECB, BoE and BoJ carry the feed's publication time. A revised FEDS paper carries the time the revision was posted, not the first release.
- ECB Working Paper covers print the author column beside the title; anymd (also at 400 DPI and with image-only Tesseract OCR) reads them row by row and interleaves author names into the title line. Those rows keep `extraction_method = anymd_pdf`; their `title` comes from the ECB RSS feed and matched the printed title on the page image.
- IMF and ADB publication sites answer HTTP 403 (WAF) to automated clients and are not collected; private sell-side broker research behind paywalls or logins is excluded. Logged in DATA_QUALITY_LOG.md.

<a id="text_posts"></a>
### `text_posts` - Public text posts (social, forums, Q&A)

Raw public posts from several sources in one schema: truth_social (Donald Trump), hackernews (finance-related stories),
mastodon (finance hashtags), stackexchange_money / _economics / _quant. Partitioned by `source`.

| | |
|---|---|
| domain / path | `text/text_posts` |
| partition | `source` |
| frequency | `event` |
| grain (unique key) | `source, post_id` |
| refresh | live - `dh refresh text_posts` |
| sources | `truth_social_archive` (community), `hn_algolia` (community), `mastodon` (community), `stackexchange` (community) |
| see also | `central_bank_comms`, `filings` |

**Look-ahead / point-in-time**

- time column: `date` (publication)
- available: available_at (UTC)
- pit_safe: `yes`
- safe join: `dh.asof_join(panel, t, right_available='available_at')` - never on `date`
- **LOOK-AHEAD WARNING**: Engagement counters (`score`, `n_replies`, `n_reposts`, `n_views`) are as of DOWNLOAD, not as of posting: never features at post time.
- **LOOK-AHEAD WARNING**: Keyword-sampled sources (Hacker News, Mastodon) and top-voted Stack Exchange items are not time-complete; deleted posts are missing.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `source` | str | - | no (key) | Where the row came from (vendor / dataset id). Also the partition key of text_posts. Partition column (in the path, not inside the file). |
| `post_id` | str | - | no (key) | Source-native post/document id. |
| `available_at` | datetime | - | yes | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. **PIT key: filter `available_at <= t` (null = unknown publication time: apply the table's fallback rule, never a scrape time).** |
| `date` | date | - | yes | Observation date: the local exchange session date for prices, the reference period end for macro series. **Time column of this table** (publication). **PIT: known after the session/day of `date` closes.** |
| `author` | str | - | yes (may be all null) | Author handle. |
| `title` | str | - | yes (may be all null) | Title/headline. |
| `text` | str | - | yes (may be all null) | Full raw text (body). |
| `url` | str | - | yes (may be all null) | Canonical URL of the document / filing / post. |
| `lang` | str | - | yes (may be all null) | Language code if known. |
| `tags` | str | - | yes (may be all null) | Comma-separated tags/hashtags/matched queries. |
| `matched_query` | str | - | yes (may be all null) | Search queries / hashtags used to collect the post (selection metadata, NOT author tags). |
| `score` | i64 | - | yes (may be all null) | Votes / points / likes-equivalent score. |
| `n_replies` | i64 | - | yes (may be all null) | Replies / comments. |
| `n_reposts` | i64 | - | yes (may be all null) | Reposts / boosts / shares. |
| `n_views` | i64 | - | yes (may be all null) | Views. |
| `n_answers` | i64 | - | yes (may be all null) | Answer count (Q&A). |
| `has_media` | bool | - | yes (may be all null) | Post contains media. |

**Caveats**
- Engagement counters (score, replies, reposts) are as of download time, not as of posting time: do not use them as features at post time.
- Posts can be deleted at the source later; the archive is a one-time capture.
- Selection: hackernews/mastodon were collected with finance keyword queries (`tags` records which).
<!-- dh:generated:end -->
