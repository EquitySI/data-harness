# Tables of `equities`

Generated from `catalog/` by `dh skills generate`. Types: str, f64, i64, i32, bool, date, datetime (UTC, ms, tz-naive).
Explore live: `dh describe <table>`, `dh sample <table>`, `dh sql "select ..."`.

| table | what |
|---|---|
| [`capital_events`](#capital_events) | Capital events (rights, bonus shares, issuance, charter capital) |
| [`insider_trades`](#insider_trades) | Insider trading disclosures (SEC Form 4) |
| [`investor_flow_1d`](#investor_flow_1d) | Daily institutional and cross-border investor flows |
| [`short_interest`](#short_interest) | Short sale volume and reportable short positions |
| [`corporate_actions`](#corporate_actions) | Dividends and stock splits |
| [`equity_ohlcv_1d`](#equity_ohlcv_1d) | Equity daily OHLCV |
| [`classification`](#classification) | Instrument classification (multi-level) |
| [`classification_nodes`](#classification_nodes) | Classification taxonomy nodes |
| [`delisting_events`](#delisting_events) | Equity delisting notices and events |
| [`institutional_holdings`](#institutional_holdings) | Institutional equity holdings (SEC 13F-HR & ETF daily holdings) |
| [`share_structure`](#share_structure) | Share structure (shares outstanding, free float, foreign holdings; snapshots) |

## `capital_events` - Capital events (rights, bonus shares, issuance, charter capital)

Share issuance and charter-capital events of Vietnamese listed companies, with disclosure, effective, trading-start and actual execution dates.

- **domain / path**: `events/capital_events`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, symbol, event_id`
- **time**: column `effective_date` (effective); available: available_at; point-in-time safe: True
- **refresh**: live - `dh refresh capital_events`
- **sources**: `vndirect`
- **see also**: `corporate_actions`, `free_float`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `event_id` | str |  | Source event id. |
| `event_type` | str |  | Source event type code. |
| `type_desc` | str |  | Human description of the event type (local language). |
| `note` | str |  | Free-text note from the source. |
| `price` | f64 | vnd | Issue/exercise price. |
| `ratio` | f64 |  | Split ratio (new shares per old share) or issuance ratio. |
| `number_of_shares` | f64 | shares | Number of shares involved. |
| `available_at` | datetime |  | Disclosure date at 00:00 UTC (date precision only; the intraday time is not in the source). |
| `effective_date` | date |  | Date the fact takes effect (the as-of key for slowly changing facts such as free-float factors). |
| `trading_start_date` | date |  | First trading date after a corporate action. |
| `actual_date` | date |  | Actual execution date of a corporate action. |

**Caveats**
- effective_date can be in the future (planned events) up to 2036; filter on actual_date IS NOT NULL for executed events.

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

## `investor_flow_1d` - Daily institutional and cross-border investor flows

Daily buy, sell, and net share/value flows by investor class across Taiwan (TWSE T86 foreign investors, investment
trusts, and dealers) and Hong Kong / China Stock Connect (HKEX daily Northbound SSE/SZSE and Southbound HKEX top
active stocks). Vietnam foreign flow remains in `foreign_flow_1d` untouched.

- **domain / path**: `flows/investor_flow_1d`  (partition `market`, frequency `1d`)
- **grain** (unique key): `market, symbol, date, investor_type`
- **time**: column `date` (observation_day); available: published after local exchange close (use next session); point-in-time safe: True
- **refresh**: live - `dh refresh investor_flow_1d`
- **sources**: `twse`, `hkex`
- **see also**: `foreign_flow_1d`, `short_interest`, `share_structure`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `date` | date |  | Observation date: the local exchange session date for prices, the reference period end for macro series. |
| `investor_type` | str |  | tw: foreign / investment_trust / dealer; hk/cn: northbound_sse / northbound_szse / southbound_hk. |
| `buy_vol` | f64 | shares | Bought volume. |
| `sell_vol` | f64 | shares | Sold volume. |
| `net_vol` | f64 | shares | Net volume (buy - sell, or bid - offer for order flow). |
| `buy_val` | f64 | vnd | Buy turnover in canonical base currency units (CNY for Northbound, HKD for Southbound). |
| `sell_val` | f64 | vnd | Sell value. |
| `net_val` | f64 | vnd | buy_val - sell_val. |
| `currency` | str |  | ISO-4217 currency the prices/values are quoted in. |
| `source` | str |  | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `source_url` | str |  | URL of the page/document the row was extracted from. |
| `extraction_method` | str |  | How the row was extracted: api / html_parser / xlsx_parser / agent_html / agent_browser (JS-rendered public page via agent-browser) / pdf_parser (PDF text layer, pypdf fallback) / anymd_pdf (Tesseract OSD upright 300 DPI pages + anymd Markdown) / agent_pdf_vision (anymd Markdown cross-checked against a vision reading of the page images with dh pdf-check; agent_pdf is its legacy name). Allowed values: catalog/normalization.yaml provenance.extraction_methods. |
| `extractor_version` | str |  | Identifier and version of the extractor or parser (e.g. data-harness/0.1). |

**Caveats**
- TWSE T86 reports share volumes (buy_vol, sell_vol, net_vol); HKEX Stock Connect daily top-10 active tables report turnover values (buy_val, sell_val, net_val).
- India NSE FII-DII (HTTP 403 WAF), KRX (login required), and JPX investor-category weekly files are logged in DATA_QUALITY_LOG.md.
- Vietnam foreign flow stays in `foreign_flow_1d` and is not duplicated here.

## `short_interest` - Short sale volume and reportable short positions

Cross-market short-selling activity combining FINRA Reg SHO daily consolidated NMS short sale volume (US), Hong Kong
SFC weekly aggregated reportable short positions (HK), and Taiwan TWSE daily margin & short-selling balances (TW).

- **domain / path**: `flows/short_interest`  (partition `market`, frequency `1d`)
- **grain** (unique key): `market, symbol, date`
- **time**: column `date` (observation_day); available: available_at (next-day for FINRA/TWSE; ~1-week reporting lag for HK SFC); point-in-time safe: True
- **refresh**: live - `dh refresh short_interest`
- **sources**: `finra`, `sfc_hk`, `twse`
- **see also**: `investor_flow_1d`, `share_structure`, `equity_ohlcv_1d`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `date` | date |  | Observation date: the local exchange session date for prices, the reference period end for macro series. |
| `available_at` | datetime |  | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. |
| `short_volume` | f64 | shares | US (FINRA) / TW (TWSE) daily short sale share volume. |
| `short_exempt_volume` | f64 | shares | Daily short-exempt sale volume. |
| `total_volume` | f64 | shares | Total reported share volume paired with short_volume. |
| `short_ratio` | f64 | ratio | short_volume / total_volume in [0, 1] for FINRA daily short sale volume. |
| `short_shares` | f64 | shares | HK (SFC) weekly aggregate open short position or TW (TWSE) daily short sale open balance in shares. |
| `short_value` | f64 | currency | Aggregate market value of reportable short positions in canonical base currency units. |
| `currency` | str |  | ISO-4217 currency the prices/values are quoted in. |
| `source` | str |  | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `source_url` | str |  | URL of the page/document the row was extracted from. |
| `extraction_method` | str |  | How the row was extracted: api / html_parser / xlsx_parser / agent_html / agent_browser (JS-rendered public page via agent-browser) / pdf_parser (PDF text layer, pypdf fallback) / anymd_pdf (Tesseract OSD upright 300 DPI pages + anymd Markdown) / agent_pdf_vision (anymd Markdown cross-checked against a vision reading of the page images with dh pdf-check; agent_pdf is its legacy name). Allowed values: catalog/normalization.yaml provenance.extraction_methods. |
| `extractor_version` | str |  | Identifier and version of the extractor or parser (e.g. data-harness/0.1). |

**Caveats**
- FINRA Reg SHO reports daily short sale FLOW (volume), not open short interest stock; SFC HK and TWSE MI_MARGN report open short interest STOCK (shares).
- SFC HK short positions are published weekly (~5 business days after the Friday reporting date); use `available_at` for PIT alignment.
- KRX and JPX short-interest downloads require login or WAF clearance and are documented in DATA_QUALITY_LOG.md.

**Checks** (`dh validate`): `short_ratio_bounds`; `non_negative_short_counts`

## `corporate_actions` - Dividends and stock splits

Cash dividends and splits by ex-date, taken from the same vendor feed as the prices (Yahoo `actions`). Use it to audit
close vs adj_close or to build total-return series yourself. Vietnamese capital events (rights, bonus shares, issuance)
are in `capital_events`.

- **domain / path**: `prices/corporate_actions`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, symbol, date, action`
- **time**: column `date` (effective); available: announced days before the ex-date; announcement time not recorded, so only use date itself as the effective date; point-in-time safe: True
- **refresh**: live - `dh refresh corporate_actions`
- **sources**: `yahoo`
- **see also**: `equity_ohlcv_1d`, `etf_ohlcv_1d`, `capital_events`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `date` | date |  | Ex-date (the first session the price trades without the entitlement). |
| `action` | str |  | HIKE / CUT / HOLD for decisions; dividend / split for corporate actions. |
| `amount` | f64 | currency per share | Cash amount per share (dividends) in the instrument currency. |
| `ratio` | f64 |  | Split ratio (new shares per old share) or issuance ratio. |

**Caveats**
- amount is per share in the instrument currency; ratio is new/old shares for splits (2.0 = 2-for-1). One of them is null per row.
- Announcement dates are not in the vendor feed: do not assume investors knew the dividend before its ex-date unless you check the filing.

**Checks** (`dh validate`): `split_ratio_positive`; `dividend_amount_positive`

## `equity_ohlcv_1d` - Equity daily OHLCV

Daily bars for listed single stocks in many markets. One partition per listing market (market=us, vn, jp, gb ...).
Metadata (name, sector, currency) is NOT repeated here: join `instruments` / `classification`.

- **domain / path**: `prices/equity_ohlcv_1d`  (partition `market`, frequency `1d`)
- **grain** (unique key): `market, symbol, date`
- **time**: column `date` (session_date); available: after the local session close; use date+1 session for signals executed at the open; point-in-time safe: True
- **refresh**: live - `dh refresh equity_ohlcv_1d`
- **sources**: `exchange_listings`, `screener`, `yahoo`, `vndirect`, `wikipedia`
- **see also**: `instruments`, `corporate_actions`, `fundamental_facts`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `date` | date |  | Observation date: the local exchange session date for prices, the reference period end for macro series. |
| `open` | f64 | local currency | Opening price. |
| `high` | f64 | local currency | Session high. |
| `low` | f64 | local currency | Session low. |
| `close` | f64 | local currency | Yahoo markets: split-adjusted, not dividend-adjusted. vn: vendor series adjusted for corporate actions (check vs corporate_actions). |
| `adj_close` | f64 | local currency | Close adjusted for splits AND dividends (total-return basis). Null where the vendor has no adjustment series. |
| `volume` | f64 |  | Traded volume in shares/contracts/base units. Null if the vendor does not report it (FX, many indices). |

**Caveats**
- Universes are today's constituents/listings: survivorship-biased (delisted names are absent). Never use them to estimate historical hit rates of 'what survived'.
- Sessions without a bar are ABSENT, not zero; vendor gaps stay null.
- Volume is in shares; Japan/HK lot-size effects are not normalised.
- adj_close is null for vn (the vendor series is already adjusted, no separate total-return series).

**Checks** (`dh validate`): `ohlc_high_ge_low`; `positive_close`

## `classification` - Instrument classification (multi-level)

Long table mapping each instrument to every level of a classification scheme: ICB (vn), GICS sector (index members), and the exchanges' own schemes - jpx33/jpx17/topix_size (jp), twse_industry (tw), csrc (cn), krx_industry and wics (kr) - plus nasdaq (us) and eastmoney (cn, hk) vendor labels. One stock can have rows in several schemes.

- **domain / path**: `reference/classification`  (partition `market`, frequency `snap`)
- **grain** (unique key): `market, symbol, scheme, level`
- **time**: column `None` (snapshot); available: None; point-in-time safe: None
- **refresh**: live - `dh refresh classification`
- **sources**: `vndirect`, `wikipedia`, `yahoo`, `jpx`, `twse`, `tpex`, `szse`, `sse`, `exchange_listings`, `nasdaq`, `eastmoney`, `wiseindex`
- **see also**: `classification_nodes`, `instruments`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `scheme` | str |  | Classification scheme: icb / gics / vendor. |
| `level` | i32 |  | Depth in the classification hierarchy (1 = broadest). |
| `code` | str |  | Classification code within the scheme. |
| `name_en` | str |  | English name. |
| `name_local` | str |  | Name in the local language (Vietnamese for vn). |

**Caveats**
- Schemes are not comparable: filter on `scheme` (jpx33, csrc, nasdaq ... have their own codes and depth). Names of csrc, krx_industry, twse_industry and eastmoney are in the local language; name_en is empty where the source gives none.
- Current classification only - companies change industry; no history. Do not use it to rebuild past sector weights without a caveat.

## `classification_nodes` - Classification taxonomy nodes

The nodes of each classification scheme (code, level, parent, English and local names). 185 ICB nodes for Vietnam.

- **domain / path**: `reference/classification_nodes`  (partition `none`, frequency `static`)
- **grain** (unique key): `scheme, code`
- **time**: column `None` (static); available: None; point-in-time safe: None
- **refresh**: live - `dh refresh classification`
- **sources**: `vndirect`
- **see also**: `classification`

| column | type | unit | meaning |
|---|---|---|---|
| `scheme` | str |  | Classification scheme: icb / gics / vendor. |
| `code` | str |  | Classification code within the scheme. |
| `level` | i32 |  | Depth in the classification hierarchy (1 = broadest). |
| `parent_code` | str |  | Code of the parent node (null at the top). |
| `name_en` | str |  | English name. |
| `name_local` | str |  | Name in the local language (Vietnamese for vn). |

## `delisting_events` - Equity delisting notices and events

Point-in-time delisting events across US (SEC EDGAR Form 25 / 25-NSE voluntary and exchange-initiated delisting
filings), Japan (JPX official delisted issues table with effective delisting dates and reasons), and Vietnam
(VNDirect delisted stock registry). Essential for survivorship-bias-free equity universes.

- **domain / path**: `reference/delisting_events`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, symbol, effective_date`
- **time**: column `effective_date` (effective); available: available_at (filing/notice date UTC); point-in-time safe: True
- **refresh**: live - `dh refresh delisting_events`
- **sources**: `sec_edgar`, `jpx`, `vndirect`
- **see also**: `instruments`, `corporate_actions`, `filings`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `effective_date` | date |  | Official delisting date (JPX) or Form 25 filing/effective date (US). |
| `available_at` | datetime |  | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. |
| `name` | str |  | Display name (English where available). |
| `exchange` | str |  | Exchange / board (HOSE, HNX, UPCOM, NASDAQ, NYSE, TSE ...). |
| `form` | str |  | Regulatory form type (10-K, 10-Q, 8-K ...). |
| `filing_id` | str |  | Regulator or exchange filing identifier (SEC accession number, notice id ...). |
| `reason` | str |  | Official or documented reason for a rebalance, delisting, or corporate event. |
| `source` | str |  | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `source_url` | str |  | URL of the page/document the row was extracted from. |
| `doc_hash` | str |  | SHA-256 hex digest of the raw HTML/PDF/XLSX artifact cached under ~/.cache/equitysi-dh/raw/<source>/<doc_hash>.<ext>. |
| `extraction_method` | str |  | How the row was extracted: api / html_parser / xlsx_parser / agent_html / agent_browser (JS-rendered public page via agent-browser) / pdf_parser (PDF text layer, pypdf fallback) / anymd_pdf (Tesseract OSD upright 300 DPI pages + anymd Markdown) / agent_pdf_vision (anymd Markdown cross-checked against a vision reading of the page images with dh pdf-check; agent_pdf is its legacy name). Allowed values: catalog/normalization.yaml provenance.extraction_methods. |
| `extractor_version` | str |  | Identifier and version of the extractor or parser (e.g. data-harness/0.1). |

**Caveats**
- SEC Form 25 delistings generally become effective 10 days after filing with the SEC; filing date is stored in available_at and effective_date reflects the Form 25 filing/effective date.
- JPX lists upcoming scheduled delistings as well as recently completed ones; filter effective_date <= t when building historical universes.
- HKEX, KRX, and SGX do not provide unauthenticated bulk delisting feeds without login/WAF blocks.

## `institutional_holdings` - Institutional equity holdings (SEC 13F-HR & ETF daily holdings)

Point-in-time institutional portfolio holdings parsed directly from official SEC EDGAR Form 13F-HR XML information
tables for major institutional investment managers (45-day PIT filing delay captured in `available_at`), plus daily
SPDR ETF holdings (`ssga`). Monetary `market_value` is normalized to canonical base USD (`raw_unit` and
`unit_multiplier` record SEC's pre-2023 thousands-of-USD vs post-2023 exact-USD reporting convention).

- **domain / path**: `structure/institutional_holdings`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, manager_id, symbol, period_end, available_at`
- **time**: column `available_at` (publication); available: available_at (SEC 13F acceptance time UTC, ~45 days after period_end); point-in-time safe: True
- **refresh**: live - `dh refresh institutional_holdings`
- **sources**: `sec_edgar`, `ssga`
- **see also**: `index_weights`, `share_structure`, `insider_trades`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `manager_id` | str |  | Institutional manager or fund identifier (e.g. SEC 13F CIK or ETF ticker). |
| `manager_name` | str |  | Display name of the institutional manager or fund. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `name` | str |  | Display name (English where available). |
| `period_end` | date |  | Quarter-end holdings date (13F-HR) or ETF holdings valuation date. |
| `available_at` | datetime |  | Exact SEC EDGAR 13F-HR acceptance timestamp (UTC ms) or ETF holdings retrieval timestamp. |
| `shares_held` | f64 | shares | Shares of the constituent held by the ETF that replicates the index (ETF holdings files only). |
| `market_value` | f64 | currency | Normalized to canonical base USD (1 USD = 1.0); SEC 13F values prior to Jan 2023 were reported in thousands and scaled by 1000. |
| `currency` | str |  | ISO-4217 currency the prices/values are quoted in. |
| `put_call` | str |  | Option contract side (call / put) or null for underlying equity. |
| `accession` | str |  | Regulator filing id (SEC accession number). |
| `source` | str |  | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `source_url` | str |  | URL of the page/document the row was extracted from. |
| `doc_hash` | str |  | SHA-256 hex digest of the raw HTML/PDF/XLSX artifact cached under ~/.cache/equitysi-dh/raw/<source>/<doc_hash>.<ext>. |
| `extraction_method` | str |  | How the row was extracted: api / html_parser / xlsx_parser / agent_html / agent_browser (JS-rendered public page via agent-browser) / pdf_parser (PDF text layer, pypdf fallback) / anymd_pdf (Tesseract OSD upright 300 DPI pages + anymd Markdown) / agent_pdf_vision (anymd Markdown cross-checked against a vision reading of the page images with dh pdf-check; agent_pdf is its legacy name). Allowed values: catalog/normalization.yaml provenance.extraction_methods. |
| `extractor_version` | str |  | Identifier and version of the extractor or parser (e.g. data-harness/0.1). |
| `raw_unit` | str |  | Original unit or scale reported in the source document before normalization (e.g. usd_million, ty_vnd, percent). |
| `unit_multiplier` | f64 |  | Multiplicative factor applied to convert the raw reported number into the column's canonical unit (normalized = raw * unit_multiplier). |

**Caveats**
- ALWAYS join 13F holdings on `available_at` (filing date, up to 45 days after quarter-end), NEVER on `period_end`.
- SEC 13F XML reports CUSIPs; tickers are mapped where matched to SEC company tickers, otherwise the 9-character CUSIP is retained as `symbol` so no real holding is dropped.
- Multiple sub-manager or share-class rows for the same (manager_id, symbol, period_end, available_at) are aggregated by summing shares_held and market_value.

**Checks** (`dh validate`): `non_negative_holdings`

## `share_structure` - Share structure (shares outstanding, free float, foreign holdings; snapshots)

One row per (stock, snapshot day): shares outstanding, the vendor's free-float shares and ratio, exchange-listed tradable shares, market cap and, where an
exchange publishes them, foreign investors' holding and legal limit. Covers Vietnam, China, US, Europe, Korea, Japan, Singapore, Hong Kong and Taiwan
(every stock of the lake in those markets). Each refresh adds a new snapshot_date; history before the first snapshot does NOT exist.
Sources by priority: SEC (us), SZSE and TWSE/TPEx (official), Eastmoney (cn, hk, us), Yahoo (everyone; the only free-float source).

- **domain / path**: `structure/share_structure`  (partition `market`, frequency `snap`)
- **grain** (unique key): `market, symbol, snapshot_date`
- **time**: column `snapshot_date` (snapshot); available: snapshot_date; point-in-time safe: only from snapshot_date onwards
- **refresh**: live - `dh update share_structure`
- **sources**: `sec_xbrl`, `szse`, `twse`, `eastmoney`, `yahoo`
- **see also**: `free_float`, `index_weights`, `fundamental_snapshot`, `foreign_flow_1d`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `snapshot_date` | date |  | Date the snapshot was taken. Snapshot tables say nothing about earlier dates. |
| `shares_outstanding` | f64 | shares | Shares issued (ordinary / common). Source in shares_source: official filing or exchange list first, then an aggregator. |
| `float_shares` | f64 | shares | Free-float shares as estimated by the vendor (excludes insiders and strategic holders). Not the index provider's own float. |
| `free_float_ratio` | f64 | ratio | float_shares / shares outstanding as reported by the same vendor (so share classes agree); null when not in (0, 1.05]. |
| `tradable_shares` | f64 | shares | Shares the exchange lists as freely tradable (e.g. SZSE tradable A shares). Larger than the investable free float when strategic holders exist. |
| `market_cap` | f64 | currency | Market capitalisation. |
| `public_float_value` | f64 | currency | Market value of shares held by non-affiliates at the end of the issuer's second fiscal quarter (SEC cover page, annual). |
| `currency` | str |  | ISO-4217 currency the prices/values are quoted in. |
| `foreign_shares` | f64 | shares | Shares held by foreign (and mainland) investors. |
| `foreign_ownership_ratio` | f64 | ratio | Share of the company held by foreign investors, as a fraction. |
| `foreign_limit_ratio` | f64 | ratio | Legal ceiling of foreign ownership as a fraction (1.0 = no limit). |
| `insider_ratio` | f64 | ratio | Fraction of shares held by insiders (vendor estimate). |
| `institution_ratio` | f64 | ratio | Fraction of shares held by institutions (vendor estimate). |
| `shares_source` | str |  | Where shares_outstanding came from (sec, szse, twse_tpex, eastmoney, yahoo). |
| `float_source` | str |  | Where float_shares came from (yahoo). |

**Caveats**
- NOT usable for historical backtests: values are as of snapshot_date. Use a stored series of snapshots to see changes.
- float_shares is a VENDOR estimate (Yahoo/Morningstar: excludes insiders and strategic holders), not the index provider's free-float factor, and covers whatever Yahoo covers. Where it is null, tradable_shares (cn, hk) is an upper bound of the free float.
- Share classes: shares_outstanding is the ordinary-share count of the cited source; dual-listed and multi-class issuers (A+H shares, GOOG/GOOGL) can differ between sources. free_float_ratio uses one vendor's pair so the classes agree.
- US: SEC cover-page values are the latest filing (up to a quarter old); issuers with several share classes are skipped there and fall back to Yahoo.
- foreign_* exist only for Taiwan (TWSE and TPEx foreign + mainland investors). Vietnam's foreign room is in foreign_flow_1d; Korea's and Japan's foreign ownership is not available free.
- market_cap is in the listing currency of `currency` (Yahoo, Eastmoney); quotes of China A shares are CNY.

**Checks** (`dh validate`): `float_not_above_outstanding`; `ratios_in_unit_interval`
