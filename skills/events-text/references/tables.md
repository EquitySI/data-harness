# Tables of `events-text`

Generated from `catalog/` by `dh skills generate`. Types: str, f64, i64, i32, bool, date, datetime (UTC, ms, tz-naive).
Explore live: `dh describe <table>`, `dh sample <table>`, `dh sql "select ..."`.

| table | what |
|---|---|
| [`central_bank_comms`](#central_bank_comms) | Central-bank communications (full text) |
| [`earnings_events`](#earnings_events) | Corporate earnings release events (point-in-time) |
| [`filings`](#filings) | Regulatory filings index (SEC 8-K) |
| [`insider_trades`](#insider_trades) | Insider trading disclosures (SEC Form 4) |
| [`filing_documents`](#filing_documents) | Extracted regulatory filing sections (full text) |
| [`news_articles`](#news_articles) | Official exchange, regulator, and market news articles |
| [`research_reports`](#research_reports) | Public institutional macro and market research reports (PDFs) |
| [`text_posts`](#text_posts) | Public text posts (social, forums, Q&A) |

## `central_bank_comms` - Central-bank communications (full text)

Central bank statements, minutes, speeches, press releases and testimony across the Federal Reserve (us), ECB (eu), Bank of England (gb), Bank of Japan (jp) and State Bank of Vietnam (vn; Vietnamese press releases whose attached PDF is read through pdf_preprocess + anymd) with full text and UTC release times.

- **domain / path**: `events/central_bank_comms`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, bank, url`
- **time**: column `available_at` (publication); available: available_at; point-in-time safe: True
- **refresh**: live - `dh refresh central_bank_comms`
- **sources**: `federalreserve.gov`, `ecb`, `boe`, `boj`, `sbv`
- **see also**: `policy_rate_decisions`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `bank` | str |  | Central bank code (fed, ecb, boj, sbv ...). |
| `doc_type` | str |  | statement / minutes / speech / testimony / press_release ... |
| `available_at` | datetime |  | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. |
| `title` | str |  | Title/headline. |
| `speaker` | str |  | Speaker (speeches/testimony). |
| `venue` | str |  | Venue / event of a speech. |
| `url` | str |  | Canonical URL of the document / filing / post. |
| `text` | str |  | Full raw text (body). |

**Caveats**
- Minutes are published 3 weeks after the meeting; the meeting date is NOT available_at.
- Speeches are often scheduled: available_at is the posting time, not the delivery time, and can lag it.
- SBV (vn) prints only the publication date: available_at is 23:59:59 Asia/Ho_Chi_Minh of that day (conservative). The text is the anymd Markdown of the attached PDF (first 8 pages), in Vietnamese; when the PDF cannot be read the title is the text. sbv.gov.vn sits behind an F5 WAF that answers 'Request Rejected' to document downloads after a few requests, so most SBV rows carry only the title; the WAF is not bypassed (DATA_QUALITY_LOG.md).

## `earnings_events` - Corporate earnings release events (point-in-time)

Point-in-time corporate earnings announcements combining SEC EDGAR 8-K Item 2.02 acceptance timestamps with XBRL
reported EPS, revenue, and net income for US companies, plus Japan earnings releases (TSE TDnet 決算短信 timestamps, no values), China/Hong Kong earnings disclosures (Eastmoney
NOTICE_DATE) and Vietnam results announcements (`vietstock_snapshot` / VNDirect).

- **domain / path**: `events/earnings_events`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, symbol, period_end, available_at`
- **time**: column `available_at` (publication); available: available_at (exact SEC 8-K acceptance UTC or disclosure timestamp); point-in-time safe: True
- **refresh**: live - `dh refresh earnings_events`
- **sources**: `sec_edgar`, `sec_xbrl`, `eastmoney`, `vndirect`, `vietstock_snapshot`, `tdnet`
- **see also**: `filings`, `fundamental_facts`, `filing_documents`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `period_end` | date |  | Fiscal quarter or fiscal year end covered by the earnings release. |
| `available_at` | datetime |  | UTC timestamp when the earnings release became public (SEC 8-K Item 2.02 acceptance time or exchange disclosure date). |
| `fiscal_year` | i32 |  | Fiscal year of the period. |
| `fiscal_period` | str |  | Q1 / Q2 / Q3 / Q4 / FY / H1 / H2 / TTM. |
| `eps_actual` | f64 | currency per share | Reported actual earnings per share (diluted where available). |
| `revenue_actual` | f64 | currency | Reported actual revenue in canonical base currency units. |
| `net_income_actual` | f64 | currency | Reported actual net income in canonical base currency units. |
| `currency` | str |  | ISO-4217 currency the prices/values are quoted in. |
| `form` | str |  | Regulatory form type (10-K, 10-Q, 8-K ...). |
| `accession` | str |  | Regulator filing id (SEC accession number). |
| `source` | str |  | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `source_url` | str |  | URL of the page/document the row was extracted from. |
| `extraction_method` | str |  | How the row was extracted: api / html_parser / xlsx_parser / agent_html / agent_browser (JS-rendered public page via agent-browser) / pdf_parser (PDF text layer, pypdf fallback) / anymd_pdf (Tesseract OSD upright 300 DPI pages + anymd Markdown) / agent_pdf_vision (anymd Markdown cross-checked against a vision reading of the page images with dh pdf-check; agent_pdf is its legacy name). Allowed values: catalog/normalization.yaml provenance.extraction_methods. |
| `extractor_version` | str |  | Identifier and version of the extractor or parser (e.g. data-harness/0.1). |

**Caveats**
- US rows pair SEC 8-K Item 2.02 (Results of Operations) filing acceptance times with the matching quarter's SEC XBRL EPS/revenue/net income.
- Japan rows (TDnet) carry the release timestamp and fiscal period only (values null); TDnet keeps ~30 days online, so history accumulates with `dh update earnings_events`. `fiscal_year` is the year in which the fiscal year ends; Japanese Q4 is stored as FY.
- Actual values are in canonical base currency units (USD, CNY, HKD, VND) and per-share currency for EPS.
- No consensus analyst estimates are fabricated; only actual reported figures and official release timestamps are stored.

**Checks** (`dh validate`): `available_not_before_period_end`

## `filings` - Regulatory filings index (SEC 8-K)

SEC EDGAR 8-K filings (current reports) of US large caps with the exact acceptance time and item codes. Text of the filing is at `url`.

- **domain / path**: `events/filings`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, accession`
- **time**: column `available_at` (publication); available: available_at (EDGAR acceptance time, UTC); point-in-time safe: True
- **refresh**: live - `dh refresh filings`
- **sources**: `sec_edgar`
- **see also**: `fundamental_facts`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `cik` | i64 |  | SEC Central Index Key. |
| `accession` | str |  | Regulator filing id (SEC accession number). |
| `form` | str |  | Regulatory form type (10-K, 10-Q, 8-K ...). |
| `items` | str |  | Comma-separated 8-K item codes. |
| `report_date` | date |  | Calendar date stated on the filing/report. |
| `available_at` | datetime |  | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. |
| `document_description` | str |  | Filing document description. |
| `url` | str |  | Canonical URL of the document / filing / post. |

**Caveats**
- Item 2.02 = earnings release; 5.02 = executive change; 1.01 = material agreement; 8.01 = other events.

## `insider_trades` - Insider trading disclosures (SEC Form 4)

Structured insider open-market purchases, sales, awards, and option exercises parsed directly from official SEC EDGAR
Form 4 XML filings with exact EDGAR acceptance timestamps (`available_at`), transaction codes, share counts, prices,
and post-transaction beneficial ownership.

- **domain / path**: `events/insider_trades`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, symbol, filing_id, line_id`
- **time**: column `available_at` (publication); available: available_at (SEC EDGAR acceptance time, UTC); point-in-time safe: True
- **refresh**: live - `dh refresh insider_trades`
- **sources**: `sec_edgar`
- **see also**: `filings`, `institutional_holdings`, `ownership_holders`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `filing_id` | str |  | Regulator or exchange filing identifier (SEC accession number, notice id ...). |
| `line_id` | str |  | Row or transaction line identifier within a filing. |
| `date` | date |  | Transaction date reported inside the Form 4 XML. |
| `available_at` | datetime |  | Exact SEC EDGAR filing acceptance timestamp (UTC, ms) — the point-in-time key. |
| `cik` | i64 |  | SEC Central Index Key. |
| `insider_name` | str |  | Name of the reporting insider or beneficial owner. |
| `insider_title` | str |  | Role or relationship of the reporting insider (CEO, CFO, Director, 10% Owner ...). |
| `transaction_code` | str |  | Regulator transaction code (e.g. SEC Form 4 P=purchase, S=sale, A=award, M=exercise). |
| `action` | str |  | BUY / SELL / AWARD / EXERCISE / OTHER derived from Form 4 transactionCode. |
| `number_of_shares` | f64 | shares | Number of shares involved. |
| `price` | f64 | vnd | Issue/exercise price. |
| `transaction_value` | f64 | currency | Total monetary value of the transaction in canonical base currency units. |
| `currency` | str |  | ISO-4217 currency the prices/values are quoted in. |
| `shares_after` | f64 | shares | Shares beneficially owned after the transaction. |
| `is_direct` | bool |  | True if ownership is direct; False if indirect. |
| `source` | str |  | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `source_url` | str |  | URL of the page/document the row was extracted from. |
| `doc_hash` | str |  | SHA-256 hex digest of the raw HTML/PDF/XLSX artifact cached under ~/.cache/equitysi-dh/raw/<source>/<doc_hash>.<ext>. |
| `extraction_method` | str |  | How the row was extracted: api / html_parser / xlsx_parser / agent_html / agent_browser (JS-rendered public page via agent-browser) / pdf_parser (PDF text layer, pypdf fallback) / anymd_pdf (Tesseract OSD upright 300 DPI pages + anymd Markdown) / agent_pdf_vision (anymd Markdown cross-checked against a vision reading of the page images with dh pdf-check; agent_pdf is its legacy name). Allowed values: catalog/normalization.yaml provenance.extraction_methods. |
| `extractor_version` | str |  | Identifier and version of the extractor or parser (e.g. data-harness/0.1). |

**Caveats**
- Join strictly on `available_at` (SEC filing acceptance time), never on transaction `date` (Form 4 allows up to 2 business days to file).
- Transaction price can be null for equity grants, gifts, or conversions (codes A, G, M, F).
- HKEX SDI, UK RNS, and Vietnamese insider filings lack unauthenticated bulk XML APIs and are documented in DATA_QUALITY_LOG.md.

**Checks** (`dh validate`): `non_negative_shares`

## `filing_documents` - Extracted regulatory filing sections (full text)

Structured text sections extracted from official SEC EDGAR HTML filings (8-K Item 2.02 Earnings, Item 1.01 Material
Agreements, Item 5.02 Officer/Director Changes; the latest 10-K (Item 1A Risk Factors, Item 7 MD&A, Debt Footnote) and
10-Q (Item 1A, Part I Item 2 MD&A, Debt Footnote) of 40 large US issuers) with
exact EDGAR acceptance timestamps (`available_at`), raw HTML SHA-256 `doc_hash`, and provenance metadata.

- **domain / path**: `text/filing_documents`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, accession, section`
- **time**: column `available_at` (publication); available: available_at (SEC EDGAR acceptance time UTC); point-in-time safe: True
- **refresh**: live - `dh refresh filing_documents`
- **sources**: `sec_edgar`
- **see also**: `filings`, `earnings_events`, `fundamental_facts`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `cik` | i64 |  | SEC Central Index Key. |
| `accession` | str |  | Regulator filing id (SEC accession number). |
| `form` | str |  | Regulatory form type (10-K, 10-Q, 8-K ...). |
| `section` | str |  | item_2_02 / item_1_01 / item_5_02 / item_1a_risk_factors / item_7_mda (10-K) / item_2_mda (10-Q) / debt_footnote / body. |
| `report_date` | date |  | Calendar date stated on the filing/report. |
| `available_at` | datetime |  | Exact SEC EDGAR acceptance timestamp (UTC ms). |
| `title` | str |  | Title/headline. |
| `text` | str |  | Full raw text (body). |
| `source` | str |  | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `source_url` | str |  | URL of the page/document the row was extracted from. |
| `doc_hash` | str |  | SHA-256 hex digest of the raw HTML/PDF/XLSX artifact cached under ~/.cache/equitysi-dh/raw/<source>/<doc_hash>.<ext>. |
| `extraction_method` | str |  | How the row was extracted: api / html_parser / xlsx_parser / agent_html / agent_browser (JS-rendered public page via agent-browser) / pdf_parser (PDF text layer, pypdf fallback) / anymd_pdf (Tesseract OSD upright 300 DPI pages + anymd Markdown) / agent_pdf_vision (anymd Markdown cross-checked against a vision reading of the page images with dh pdf-check; agent_pdf is its legacy name). Allowed values: catalog/normalization.yaml provenance.extraction_methods. |
| `extractor_version` | str |  | Identifier and version of the extractor or parser (e.g. data-harness/0.1). |

**Caveats**
- Raw HTML documents are cached locally under `~/.cache/equitysi-dh/raw/sec_edgar/<doc_hash>.html` (not committed to git) and linked via `doc_hash`.
- Long sections are trimmed cleanly at 60,000 characters to keep Parquet partitions compact while preserving full narrative substance.
- Only raw extracted text is stored; sentiment or NLP embeddings belong in consuming research projects.

## `news_articles` - Official exchange, regulator, and market news articles

Official press releases and market news collected from regulatory and exchange RSS/API feeds: SEC Press Releases,
CFTC Press Releases, HKEX News Releases, JPX Markets News, ECB Press Releases, Bank of England News, Bank of Japan
What's New, and VNDirect Vietnam market news, with UTC publication timestamps and provenance.

- **domain / path**: `text/news_articles`  (partition `source`, frequency `event`)
- **grain** (unique key): `source, article_id`
- **time**: column `available_at` (publication); available: available_at (UTC); point-in-time safe: True
- **refresh**: live - `dh refresh news_articles`
- **sources**: `sec_edgar`, `cftc`, `hkex`, `jpx`, `ecb`, `boe`, `boj`, `vndirect`
- **see also**: `central_bank_comms`, `research_reports`, `text_posts`

| column | type | unit | meaning |
|---|---|---|---|
| `source` | str |  | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `article_id` | str |  | Unique article identifier within a news source. |
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `date` | date |  | Observation date: the local exchange session date for prices, the reference period end for macro series. |
| `available_at` | datetime |  | Official publication timestamp from RSS pubDate / feed metadata converted to UTC ms. |
| `title` | str |  | Title/headline. |
| `summary` | str |  | Structured summary or abstract of a news article or research report. |
| `text` | str |  | Full raw text (body). |
| `url` | str |  | Canonical URL of the document / filing / post. |
| `lang` | str |  | Language code if known. |
| `tags` | str |  | Comma-separated tags/hashtags/matched queries. |
| `doc_hash` | str |  | SHA-256 hex digest of the raw HTML/PDF/XLSX artifact cached under ~/.cache/equitysi-dh/raw/<source>/<doc_hash>.<ext>. |
| `extraction_method` | str |  | How the row was extracted: api / html_parser / xlsx_parser / agent_html / agent_browser (JS-rendered public page via agent-browser) / pdf_parser (PDF text layer, pypdf fallback) / anymd_pdf (Tesseract OSD upright 300 DPI pages + anymd Markdown) / agent_pdf_vision (anymd Markdown cross-checked against a vision reading of the page images with dh pdf-check; agent_pdf is its legacy name). Allowed values: catalog/normalization.yaml provenance.extraction_methods. |
| `extractor_version` | str |  | Identifier and version of the extractor or parser (e.g. data-harness/0.1). |

**Caveats**
- RSS feeds expose rolling recent releases; periodic `dh update news_articles` builds a deeper point-in-time archive.
- Raw text and official summaries only — no sentiment scores or return labels.

## `research_reports` - Public institutional macro and market research reports (PDFs)

Public macroeconomic and financial research papers published as PDFs by the World Bank (Policy Research Working Papers,
Documents & Reports API), the Bank for International Settlements (BIS Working Papers), the Federal Reserve Board (FEDS),
the European Central Bank (Working Paper Series), the Bank of England (Staff Working Papers) and the Bank of Japan
(Working Papers, BOJ Reviews). Every PDF is cached under `~/.cache/equitysi-dh/raw/<source>/<doc_hash>.pdf` and read
with `pdf_preprocess` (Tesseract OSD turns each page upright, pages rendered at 300 DPI) followed by `anymd` Markdown
(`/dh:pdf-understand`). Rows whose title block (series, number, title, date) was also read by a vision model from the
upright page image and agreed with the Markdown under `dh pdf-check` carry `extraction_method = agent_pdf_vision`.

- **domain / path**: `text/research_reports`  (partition `source`, frequency `event`)
- **grain** (unique key): `source, report_id`
- **time**: column `available_at` (publication); available: available_at (official publication date/time UTC from the publisher's feed or API); point-in-time safe: True
- **refresh**: live - `dh refresh research_reports`
- **sources**: `worldbank_docs`, `bis`, `federalreserve.gov`, `ecb`, `boe`, `boj`
- **see also**: `news_articles`, `central_bank_comms`, `filing_documents`

| column | type | unit | meaning |
|---|---|---|---|
| `source` | str |  | Publisher: worldbank_docs, bis, fed (Federal Reserve Board FEDS; catalog source federalreserve.gov, a partition name cannot hold a dot), ecb, boe, boj. |
| `report_id` | str |  | Unique report identifier within a research report source. |
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `date` | date |  | Observation date: the local exchange session date for prices, the reference period end for macro series. |
| `available_at` | datetime |  | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. |
| `title` | str |  | Title as printed on page 1. The FEDS feed appends `(Revised)` to revised papers; it is dropped from the title and `revised` is added to `tags`. |
| `author` | str |  | Author handle. |
| `doc_type` | str |  | statement / minutes / speech / testimony / press_release ... |
| `summary` | str |  | Structured summary or abstract of a news article or research report. |
| `text` | str |  | anymd Markdown of the first 12 upright pages (`<!-- page N -->` marks pages), trimmed at 50,000 characters. |
| `page_count` | i32 |  | Number of pages of the PDF (the text holds the first 12). |
| `url` | str |  | Canonical URL of the document / filing / post. |
| `lang` | str |  | Language code if known. |
| `tags` | str |  | Comma-separated tags/hashtags/matched queries. |
| `doc_hash` | str |  | SHA-256 hex digest of the downloaded PDF cached in `~/.cache/equitysi-dh/raw/<source>/<doc_hash>.pdf`; the upright page PNGs are in `~/.cache/equitysi-dh/cache/pdf_prep/<doc_hash>/`. |
| `extraction_method` | str |  | anymd_pdf = pdf_preprocess + anymd only; agent_pdf_vision = title block also verified against the page image (dh pdf-check); pdf_parser = pypdf fallback when the tools were missing. |
| `extractor_version` | str |  | Identifier and version of the extractor or parser (e.g. data-harness/0.1). |

**Caveats**
- Text covers the first 12 pages of each PDF, trimmed at 50,000 characters; the complete PDF is cached locally by `doc_hash`.
- The vision cross-check covers the title block of page 1 (series, number, title, printed date), not every number in the body; tables inside a report are not extracted into rows here.
- World Bank `available_at` is the document date of the WDS API and BIS `available_at` the RDF feed date (calendar dates, 00:00 UTC); FEDS, ECB, BoE and BoJ carry the feed's publication time. A revised FEDS paper carries the time the revision was posted, not the first release.
- ECB Working Paper covers print the author column beside the title; anymd (also at 400 DPI and with image-only Tesseract OCR) reads them row by row and interleaves author names into the title line. Those rows keep `extraction_method = anymd_pdf`; their `title` comes from the ECB RSS feed and matched the printed title on the page image.
- IMF and ADB publication sites answer HTTP 403 (WAF) to automated clients and are not collected; private sell-side broker research behind paywalls or logins is excluded. Logged in DATA_QUALITY_LOG.md.

## `text_posts` - Public text posts (social, forums, Q&A)

Raw public posts from several sources in one schema: truth_social (Donald Trump), hackernews (finance-related stories),
mastodon (finance hashtags), stackexchange_money / _economics / _quant. Partitioned by `source`.

- **domain / path**: `text/text_posts`  (partition `source`, frequency `event`)
- **grain** (unique key): `source, post_id`
- **time**: column `date` (publication); available: available_at (UTC); point-in-time safe: True
- **refresh**: live - `dh refresh text_posts`
- **sources**: `truth_social_archive`, `hn_algolia`, `mastodon`, `stackexchange`
- **see also**: `central_bank_comms`, `filings`

| column | type | unit | meaning |
|---|---|---|---|
| `source` | str |  | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `post_id` | str |  | Source-native post/document id. |
| `available_at` | datetime |  | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. |
| `date` | date |  | Observation date: the local exchange session date for prices, the reference period end for macro series. |
| `author` | str |  | Author handle. |
| `title` | str |  | Title/headline. |
| `text` | str |  | Full raw text (body). |
| `url` | str |  | Canonical URL of the document / filing / post. |
| `lang` | str |  | Language code if known. |
| `tags` | str |  | Comma-separated tags/hashtags/matched queries. |
| `matched_query` | str |  | Search queries / hashtags used to collect the post (selection metadata, NOT author tags). |
| `score` | i64 |  | Votes / points / likes-equivalent score. |
| `n_replies` | i64 |  | Replies / comments. |
| `n_reposts` | i64 |  | Reposts / boosts / shares. |
| `n_views` | i64 |  | Views. |
| `n_answers` | i64 |  | Answer count (Q&A). |
| `has_media` | bool |  | Post contains media. |

**Caveats**
- Engagement counters (score, replies, reposts) are as of download time, not as of posting time: do not use them as features at post time.
- Posts can be deleted at the source later; the archive is a one-time capture.
- Selection: hackernews/mastodon were collected with finance keyword queries (`tags` records which).
