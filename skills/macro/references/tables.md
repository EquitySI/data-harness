# Tables of `macro`

Generated from `catalog/` by `dh skills generate`. Types: str, f64, i64, i32, bool, date, datetime (UTC, ms, tz-naive).
Explore live: `dh describe <table>`, `dh sample <table>`, `dh sql "select ..."`.

| table | what |
|---|---|
| [`central_bank_comms`](#central_bank_comms) | Central-bank communications (full text) |
| [`policy_rate_decisions`](#policy_rate_decisions) | Central-bank policy rate decisions |
| [`commodity_positioning_1w`](#commodity_positioning_1w) | Commodity futures positioning by trader class (CFTC Disaggregated Futures-Only) |
| [`positioning_1w`](#positioning_1w) | Futures positioning by trader class (CFTC Traders in Financial Futures) |
| [`commodity_fundamentals`](#commodity_fundamentals) | Physical commodity supply, demand, and inventory fundamentals |
| [`macro_release_calendar`](#macro_release_calendar) | Official macroeconomic release calendar and vintages |
| [`macro_series`](#macro_series) | Macro and cross-sectional time series (long format) |
| [`macro_series_meta`](#macro_series_meta) | Macro series dictionary |
| [`yield_curve_1d`](#yield_curve_1d) | Government yield curves (long) |
| [`research_reports`](#research_reports) | Public institutional macro and market research reports (PDFs) |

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

## `policy_rate_decisions` - Central-bank policy rate decisions

One row per policy rate decision or official policy rate change across Fed (us), ECB (eu), Bank of England (gb), Bank of Japan (jp), PBoC (cn), and SBV (vn) with UTC release time, effective date, and rate before/after.

- **domain / path**: `events/policy_rate_decisions`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, bank, meeting_date`
- **time**: column `meeting_date` (event); available: available_at (official release instant, UTC); point-in-time safe: True
- **refresh**: derived - `dh refresh policy_rate_decisions`
- **sources**: `federalreserve.gov`, `fred`, `bis`, `boe`
- **see also**: `central_bank_comms`, `macro_series`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `bank` | str |  | Central bank code (fed, ecb, boj, sbv ...). |
| `meeting_date` | date |  | Date of the policy meeting (decision day). |
| `available_at` | datetime |  | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. |
| `effective_date` | date |  | Date the fact takes effect (the as-of key for slowly changing facts such as free-float factors). |
| `action` | str |  | HIKE / CUT / HOLD for decisions; dividend / split for corporate actions. |
| `change_bps` | f64 | bps | Change of the policy rate in basis points. |
| `rate_before` | f64 | percent | Policy rate (upper bound of the target range) before the decision. |
| `rate_after` | f64 | percent | Policy rate (upper bound) after the decision. |
| `rate_low_after` | f64 | percent | Lower bound of the target range after the decision (null if the bank targets a point). |
| `title` | str |  | Title/headline. |
| `url` | str |  | Canonical URL of the document / filing / post. |

**Checks** (`dh validate`): `available_before_effective`

## `commodity_positioning_1w` - Commodity futures positioning by trader class (CFTC Disaggregated Futures-Only)

Weekly long/short positions of producers/merchants (commercial hedgers), swap dealers, managed money (CTAs and hedge funds),
other reportables and small traders in US-listed physical commodity futures: crude oil (WTI, Brent), natural gas (Henry Hub),
gasoline, heating oil, gold, silver, copper, platinum, grains, softs, livestock, dairy and power/gas basis contracts.
`date` is the Tuesday the positions are measured at; the public release is the following Friday (available_at).
The financial-futures twin (equity indices, rates, FX) is `positioning_1w`.

- **domain / path**: `flows/commodity_positioning_1w`  (partition `market`, frequency `1w`)
- **grain** (unique key): `market, contract_code, date`
- **time**: column `date` (reference_period_end); available: available_at = date + 3 days 20:30 UTC (Friday 15:30 New York); point-in-time safe: True
- **refresh**: live - `dh refresh commodity_positioning_1w`
- **sources**: `cftc`
- **see also**: `future_ohlcv_1d`, `positioning_1w`, `macro_series`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `contract_code` | str |  | Exchange/regulator contract code (CFTC market code). |
| `date` | date |  | Observation date: the local exchange session date for prices, the reference period end for macro series. |
| `available_at` | datetime |  | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. |
| `contract` | str |  | Futures contract / market name as published (CFTC: 'E-MINI S&P 500 - CHICAGO MERCANTILE EXCHANGE'). |
| `commodity` | str |  | Contract name without the exchange suffix, e.g. 'WTI-PHYSICAL', 'GOLD', 'NATURAL GAS'. |
| `commodity_group` | str |  | Derived keyword grouping: energy / metals / grains / softs / livestock / other. Check `contract` when it matters. |
| `open_interest` | f64 |  | Open interest (contracts). |
| `prod_merc_long` | f64 |  | Producer / merchant / processor / user long positions (commercial hedgers), contracts. |
| `prod_merc_short` | f64 |  | Producer / merchant / processor / user short positions. |
| `swap_long` | f64 |  | Swap dealer long positions. |
| `swap_short` | f64 |  | Swap dealer short positions. |
| `m_money_long` | f64 |  | Managed money = the speculative class; net = m_money_long - m_money_short. |
| `m_money_short` | f64 |  | Managed money short positions. |
| `other_rept_long` | f64 |  | Other reportable traders long positions. |
| `other_rept_short` | f64 |  | Other reportable traders short positions. |
| `nonrept_long` | f64 |  | Non-reportable (small) traders long positions. |
| `nonrept_short` | f64 |  | Non-reportable (small) traders short positions. |

**Caveats**
- Holidays delay the release by a day or more; available_at is the regular schedule, add 1 day margin for safety.
- Contract names/codes change when exchanges re-list products; join to prices through the commodity name, not through the code.
- Futures-only report (no options). Reportable positions only, so the classes do not add up to open interest.

**Checks** (`dh validate`): `available_after_date`

## `positioning_1w` - Futures positioning by trader class (CFTC Traders in Financial Futures)

Weekly long/short positions of dealers, asset managers, leveraged funds, other reportables and small traders in US financial
futures (equity indices, Treasuries, FX, VIX, ...). `date` is the Tuesday the positions are measured at; the public
release is the following Friday (available_at). Always lag by available_at, never use `date`.

- **domain / path**: `flows/positioning_1w`  (partition `market`, frequency `1w`)
- **grain** (unique key): `market, contract_code, date`
- **time**: column `date` (reference_period_end); available: available_at = date + 3 days 20:30 UTC (Friday 15:30 New York); point-in-time safe: True
- **refresh**: live - `dh refresh positioning_1w`
- **sources**: `cftc`
- **see also**: `future_ohlcv_1d`, `index_ohlcv_1d`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `contract_code` | str |  | Exchange/regulator contract code (CFTC market code). |
| `date` | date |  | Observation date: the local exchange session date for prices, the reference period end for macro series. |
| `available_at` | datetime |  | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. |
| `contract` | str |  | Futures contract / market name as published (CFTC: 'E-MINI S&P 500 - CHICAGO MERCANTILE EXCHANGE'). |
| `open_interest` | f64 |  | Open interest (contracts). |
| `dealer_long` | f64 |  | Dealer / intermediary long positions (contracts). |
| `dealer_short` | f64 |  | Dealer / intermediary short positions. |
| `asset_mgr_long` | f64 |  | Asset manager / institutional long positions. |
| `asset_mgr_short` | f64 |  | Asset manager / institutional short positions. |
| `lev_money_long` | f64 |  | Leveraged funds (hedge funds / CTAs) long positions. |
| `lev_money_short` | f64 |  | Leveraged funds short positions. |
| `other_rept_long` | f64 |  | Other reportable traders long positions. |
| `other_rept_short` | f64 |  | Other reportable traders short positions. |
| `nonrept_long` | f64 |  | Non-reportable (small) traders long positions. |
| `nonrept_short` | f64 |  | Non-reportable (small) traders short positions. |

**Caveats**
- Holidays delay the release by a day or more; available_at is the regular schedule, add 1 day margin for safety.
- Net position = long - short per class; asset_mgr is the 'real money' view, lev_money the speculative one.

**Checks** (`dh validate`): `available_after_date`

## `commodity_fundamentals` - Physical commodity supply, demand, and inventory fundamentals

Official physical commodity inventory, production, and utilization time series parsed from US Energy Information
Administration (EIA) Weekly Petroleum Status XLS reports (US crude oil stocks, Cushing OK crude stocks, gasoline
stocks, distillate stocks, US crude oil field production, refinery utilization) and EIA Weekly Natural Gas Storage
reports (`ngsstats.xls`), normalized to canonical physical units with full provenance. US wheat, corn and soybean
supply and use (beginning stocks, production, total supply, domestic use, exports, ending stocks; million bushels) from
the monthly USDA WASDE PDF, one vintage per release: pdf_preprocess (Tesseract OSD, 300 DPI) + anymd Markdown, checked
cell by cell against a vision reading of the upright page images (`extraction_method = agent_pdf_vision`).

- **domain / path**: `macro/commodity_fundamentals`  (partition `market`, frequency `1w`)
- **grain** (unique key): `market, commodity, metric, period_end, available_at`
- **time**: column `period_end` (reference_period_end); available: available_at (EIA Wednesday/Thursday 10:30 America/New_York in UTC); point-in-time safe: True
- **refresh**: live - `dh refresh commodity_fundamentals`
- **sources**: `eia`, `usda_wasde`
- **see also**: `future_ohlcv_1d`, `commodity_positioning_1w`, `macro_series`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `commodity` | str |  | Commodity name as published by the regulator (CFTC: 'CRUDE OIL, LIGHT SWEET', 'GOLD'). |
| `metric` | str |  | Physical or fundamental metric name (crude_oil_stocks, cushing_crude_stocks, gasoline_stocks, natural_gas_storage ...). |
| `period_end` | date |  | EIA: week-ending Friday date covered by the petroleum or natural gas storage report. USDA WASDE: last day of the marketing year (wheat May 31, corn and soybeans Aug 31 of the second year of '2026/27'). |
| `available_at` | datetime |  | Official publication instant in UTC ms: EIA Wednesday 10:30 ET (petroleum) / Thursday 10:30 ET (natural gas); USDA WASDE 12:00 ET on the release date listed by USDA ESMIS. |
| `value` | f64 |  | The observation (units in the series meta; see macro_series_meta.unit). |
| `unit` | str |  | Canonical physical unit: thousand_barrels / thousand_barrels_per_day / bcf / percent / million_bushels. |
| `raw_unit` | str |  | Original unit or scale reported in the source document before normalization (e.g. usd_million, ty_vnd, percent). |
| `unit_multiplier` | f64 |  | Multiplicative factor applied to convert the raw reported number into the column's canonical unit (normalized = raw * unit_multiplier). |
| `agency` | str |  | Issuing statistical agency or authority (BLS, BEA, Eurostat, EIA ...). |
| `source` | str |  | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `source_url` | str |  | URL of the page/document the row was extracted from. |
| `doc_hash` | str |  | SHA-256 hex digest of the raw HTML/PDF/XLSX artifact cached under ~/.cache/equitysi-dh/raw/<source>/<doc_hash>.<ext>. |
| `extraction_method` | str |  | How the row was extracted: api / html_parser / xlsx_parser / agent_html / agent_browser (JS-rendered public page via agent-browser) / pdf_parser (PDF text layer, pypdf fallback) / anymd_pdf (Tesseract OSD upright 300 DPI pages + anymd Markdown) / agent_pdf_vision (anymd Markdown cross-checked against a vision reading of the page images with dh pdf-check; agent_pdf is its legacy name). Allowed values: catalog/normalization.yaml provenance.extraction_methods. |
| `extractor_version` | str |  | Identifier and version of the extractor or parser (e.g. data-harness/0.1). |

**Caveats**
- Join strictly on `available_at` (Wednesday/Thursday 10:30 ET release instant), NOT on `period_end` (the preceding Friday).
- WASDE rows are vintages: each release restates the previous marketing years ('2024/25', '2025/26 Est.') and projects the current one; keep `available_at` in the join. Only the current-month projection column is stored (the previous month's column is that month's own release).
- WASDE is read from esmis.nal.usda.gov (USDA's official archive); usda.gov answers HTTP 403 to automated clients. OPEC MOMR downloads return HTTP 403 (WAF) and are not collected. Logged in DATA_QUALITY_LOG.md.

## `macro_release_calendar` - Official macroeconomic release calendar and vintages

Official statistical agency release dates and exact publication times (converted from local agency timezones to UTC
ms) from the US Bureau of Economic Analysis (BEA: GDP, PCE, International Trade) and Eurostat's Euro-indicators release
calendar (HICP flash and final, GDP flash and main aggregates, unemployment, industrial production, retail trade,
producer prices, sentiment, government debt and deficit ... since 2016), read from the JSON feed behind Eurostat's
client-rendered release-calendar page. The source module also tries BLS (CPI, Employment Situation, PPI), which answers
HTTP 403 to automated clients (see caveats).

- **domain / path**: `macro/macro_release_calendar`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, series_id, period_end, available_at`
- **time**: column `available_at` (publication); available: available_at (official agency schedule/release UTC); point-in-time safe: True
- **refresh**: live - `dh refresh macro_release_calendar`
- **sources**: `bea`, `bls`, `eurostat`
- **see also**: `macro_series`, `macro_series_meta`, `policy_rate_decisions`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `series_id` | str |  | Hierarchical macro series id: <market>.<topic>.<name>, e.g. us.rate.fed_funds, vn.cpi.index. See macro_series_meta. |
| `period_end` | date |  | Reference period end covered by the scheduled or published statistical release. |
| `available_at` | datetime |  | Official agency release timestamp in UTC ms (e.g. 08:30 America/New_York converted to UTC). |
| `release_name` | str |  | Official title of a macroeconomic statistical release. |
| `agency` | str |  | Issuing statistical agency or authority (BLS, BEA, Eurostat, EIA ...). |
| `vintage` | str |  | Vintage label of a statistical release (initial / second / third / revised / scheduled). |
| `value` | f64 |  | The observation (units in the series meta; see macro_series_meta.unit). |
| `unit` | str |  | Unit of value (percent, index, usd_bn, vnd_bn, ...). |
| `source` | str |  | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `source_url` | str |  | URL of the page/document the row was extracted from. |
| `doc_hash` | str |  | SHA-256 hex digest of the raw HTML/PDF/XLSX artifact cached under ~/.cache/equitysi-dh/raw/<source>/<doc_hash>.<ext>. |
| `extraction_method` | str |  | How the row was extracted: api / html_parser / xlsx_parser / agent_html / agent_browser (JS-rendered public page via agent-browser) / pdf_parser (PDF text layer, pypdf fallback) / anymd_pdf (Tesseract OSD upright 300 DPI pages + anymd Markdown) / agent_pdf_vision (anymd Markdown cross-checked against a vision reading of the page images with dh pdf-check; agent_pdf is its legacy name). Allowed values: catalog/normalization.yaml provenance.extraction_methods. |
| `extractor_version` | str |  | Identifier and version of the extractor or parser (e.g. data-harness/0.1). |

**Caveats**
- Only releases already published (available_at <= download time) are stored, with the official release timestamp; filter `available_at <= t` for PIT backtests.
- BLS schedule pages (CPI, Employment Situation, PPI) often answer HTTP 403 (Access Denied) to automated clients; rows exist only for the releases already published on a page that answered (a handful), so BLS coverage is thin. Logged in DATA_QUALITY_LOG.md.
- Eurostat rows (market=eu, series_id eu.eurostat.<release>) come from https://ec.europa.eu/eurostat/o/calendars/eventsJson (Euro-indicators only); `period_end` is the end of the reference month / quarter / year the calendar names; entries whose period cannot be read (typos such as 'Febuary', empty periods) are skipped, not guessed. vintage = flash for flash estimates. The feed keeps the calendar from 2025 on (earlier years answer an empty list), so Eurostat history starts 2025-01.
- Values are null for schedule-only calendar entries; join with `macro_series` by `series_id` and `period_end`.
- GSO Vietnam (gso.gov.vn / nso.gov.vn) was unreachable from the build host (connection error) and is logged in DATA_QUALITY_LOG.md.

## `macro_series` - Macro and cross-sectional time series (long format)

Every macroeconomic / rates / monetary / trade series of every country in ONE long table: (market, series_id, date, value).
What a series is (name, unit, frequency, source code, publication lag) lives in `macro_series_meta`. Find series with
`dh find "<words>"`. Frequencies mix (daily rates, monthly CPI, annual World Bank); never join two series on `date`
without thinking about frequency and `available_at`.

- **domain / path**: `macro/macro_series`  (partition `market`, frequency `mixed`)
- **grain** (unique key): `market, series_id, date`
- **time**: column `date` (reference_period_end); available: available_at; see macro_series_meta.lag_days; point-in-time safe: approximately: values are the latest revised vintage, not first release
- **refresh**: live - `dh refresh macro_series`
- **sources**: `fred`, `oecd`, `worldbank`, `worldbank_pinksheet`, `bis`, `ecb`, `eurostat`, `bls`, `nyfed`, `boc`, `boe`, `vndirect_widata_snapshot`, `treasury`
- **see also**: `macro_series_meta`, `yield_curve_1d`, `policy_rate_decisions`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `series_id` | str |  | Hierarchical macro series id: <market>.<topic>.<name>, e.g. us.rate.fed_funds, vn.cpi.index. See macro_series_meta. |
| `date` | date |  | Reference-period END for flow/index series (CPI for March -> 2026-03-31); the observation day for market rates. |
| `value` | f64 |  | The observation (units in the series meta; see macro_series_meta.unit). |
| `available_at` | datetime |  | Real publication instant when the source gives one; otherwise date + macro_series_meta.lag_days at 00:00 (an approximation, marked in meta). |

**Caveats**
- FRED/World Bank/BIS/ECB serve REVISED data, not real-time vintages. GDP, payrolls and CPI can change after first release.
- available_at is an estimate (date + lag). For backtests that must be conservative, add margin.
- vn.* series migrated from a vendor snapshot are not refreshed automatically.

**Checks** (`dh validate`): `has_meta`

## `macro_series_meta` - Macro series dictionary

One row per series_id: what it measures, unit, frequency, source and the typical publication lag. Search it with `dh find`.

- **domain / path**: `macro/macro_series_meta`  (partition `none`, frequency `static`)
- **grain** (unique key): `series_id`
- **time**: column `None` (static); available: None; point-in-time safe: None
- **refresh**: derived - written together with macro_series
- **sources**: `fred`, `worldbank`, `worldbank_pinksheet`, `bis`, `ecb`, `eurostat`, `bls`, `nyfed`, `boc`, `boe`, `vndirect_widata_snapshot`
- **see also**: `macro_series`

| column | type | unit | meaning |
|---|---|---|---|
| `series_id` | str |  | Hierarchical macro series id: <market>.<topic>.<name>, e.g. us.rate.fed_funds, vn.cpi.index. See macro_series_meta. |
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `name` | str |  | Display name (English where available). |
| `topic` | str |  | Macro topic bucket: rate, yield, inflation, growth, labor, money, credit, trade, fx, housing, fiscal, sentiment, commodity, other. |
| `frequency` | str |  | 1d / 1w / 1m / 1q / 1y / event. |
| `unit` | str |  | Unit of value (percent, index, usd_bn, vnd_bn, ...). |
| `seasonal_adj` | str |  | sa / nsa / na. |
| `lag_days` | i32 |  | Typical publication lag in days after the reference period end (used to build available_at when the vendor gives none). |
| `source` | str |  | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `source_code` | str |  | Id of the series at the source (FRED id, World Bank indicator, BIS key ...). |
| `description` | str |  | Long description. |

**Checks** (`dh validate`): `has_observations`

## `yield_curve_1d` - Government yield curves (long)

Daily sovereign yield curves by tenor across US Treasury (nominal/real), Japan MoF JGB (1Y-40Y), Euro-area ECB AAA sovereign, UK Bank of England gilt, and Canada Bank of Canada benchmarks.

- **domain / path**: `macro/yield_curve_1d`  (partition `market`, frequency `1d`)
- **grain** (unique key): `market, curve, tenor, date`
- **time**: column `date` (observation_day); available: published after local sovereign market close (use next session); point-in-time safe: True
- **refresh**: live - `dh refresh yield_curve_1d`
- **sources**: `treasury`, `mof_jgb`, `ecb`, `boe`, `boc`
- **see also**: `macro_series`, `index_ohlcv_1d`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `curve` | str |  | Yield curve id (treasury_par, treasury_real ...). |
| `tenor` | str |  | Curve tenor (1M, 3M, 2Y, 10Y ...). |
| `date` | date |  | Observation date: the local exchange session date for prices, the reference period end for macro series. |
| `yield_pct` | f64 | percent | Yield in percent. |

**Caveats**
- Tenors started at different dates (US 2M in 2018, 20Y gap 1987-1993; JGB 40Y in 2007). Check per market and tenor.
- Curve conventions vary by issuer: US Treasury and JGB are par yields; ECB AAA is Svensson spot/zero-coupon; BoE and BoC are benchmark par yields.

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
