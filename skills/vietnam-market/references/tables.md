# Tables of `vietnam-market`

Generated from `catalog/` by `dh skills generate`. Types: str, f64, i64, i32, bool, date, datetime (UTC, ms, tz-naive).
Explore live: `dh describe <table>`, `dh sample <table>`, `dh sql "select ..."`.

| table | what |
|---|---|
| [`capital_events`](#capital_events) | Capital events (rights, bonus shares, issuance, charter capital) |
| [`foreign_flow_1d`](#foreign_flow_1d) | Foreign investor trading flow (daily) |
| [`order_flow_1d`](#order_flow_1d) | Order book supply/demand statistics (daily) |
| [`fundamental_facts`](#fundamental_facts) | Financial statement facts (long format) |
| [`fundamental_ratios`](#fundamental_ratios) | Vendor-computed fundamental ratios |
| [`macro_series`](#macro_series) | Macro and cross-sectional time series (long format) |
| [`equity_ohlcv_1d`](#equity_ohlcv_1d) | Equity daily OHLCV |
| [`future_ohlcv_1d`](#future_ohlcv_1d) | Futures daily OHLCV (continuous contracts) |
| [`index_ohlcv_1d`](#index_ohlcv_1d) | Index daily OHLCV (equity, volatility and rate indices) |
| [`index_valuation_1d`](#index_valuation_1d) | Index valuation multiples |
| [`classification`](#classification) | Instrument classification (multi-level) |
| [`classification_nodes`](#classification_nodes) | Classification taxonomy nodes |
| [`index_membership`](#index_membership) | Index membership snapshots |
| [`free_float`](#free_float) | Index free-float and capping factors (point-in-time) |
| [`ownership_holders`](#ownership_holders) | Major shareholders over time |
| [`ownership_network_edges`](#ownership_network_edges) | Corporate ownership network - edges (derived snapshot) |
| [`ownership_network_nodes`](#ownership_network_nodes) | Corporate ownership network - nodes (derived snapshot) |
| [`ownership_subsidiaries`](#ownership_subsidiaries) | Subsidiaries, associates, affiliates, auditors |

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

## `foreign_flow_1d` - Foreign investor trading flow (daily)

Daily foreign buy/sell value and volume plus remaining foreign ownership room per stock (Vietnam 'GD NDTNN').

- **domain / path**: `flows/foreign_flow_1d`  (partition `market`, frequency `1d`)
- **grain** (unique key): `market, symbol, date`
- **time**: column `date` (session_date); available: after the session close; point-in-time safe: True
- **refresh**: live - `dh refresh foreign_flow_1d`
- **sources**: `vndirect`
- **see also**: `order_flow_1d`, `equity_ohlcv_1d`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `date` | date |  | Observation date: the local exchange session date for prices, the reference period end for macro series. |
| `exchange` | str |  | Exchange / board (HOSE, HNX, UPCOM, NASDAQ, NYSE, TSE ...). |
| `buy_val` | f64 | vnd | Buy value. |
| `sell_val` | f64 | vnd | Sell value. |
| `net_val` | f64 | vnd | buy_val - sell_val. |
| `buy_vol` | f64 | shares | Bought volume. |
| `sell_vol` | f64 | shares | Sold volume. |
| `net_vol` | f64 | shares | Net volume (buy - sell, or bid - offer for order flow). |
| `total_room` | f64 | shares | Total foreign ownership room. |
| `current_room` | f64 | shares | Remaining foreign room. |
| `room_pct` | f64 | percent | current_room / total_room * 100. |

**Checks** (`dh validate`): `net_equals_buy_minus_sell`

## `order_flow_1d` - Order book supply/demand statistics (daily)

Daily count and volume of bid vs offer orders ('cung cau') per stock, with the order imbalance.

- **domain / path**: `flows/order_flow_1d`  (partition `market`, frequency `1d`)
- **grain** (unique key): `market, symbol, date`
- **time**: column `date` (session_date); available: after the session close; point-in-time safe: True
- **refresh**: live - `dh refresh order_flow_1d`
- **sources**: `vndirect`
- **see also**: `foreign_flow_1d`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `date` | date |  | Observation date: the local exchange session date for prices, the reference period end for macro series. |
| `exchange` | str |  | Exchange / board (HOSE, HNX, UPCOM, NASDAQ, NYSE, TSE ...). |
| `bid_order` | f64 |  | Number of buy orders. |
| `bid_vol` | f64 | shares | Total volume of buy orders. |
| `offer_order` | f64 |  | Number of sell orders. |
| `offer_vol` | f64 | shares | Total volume of sell orders. |
| `avg_bid_vol` | f64 |  | Average volume per buy order. |
| `avg_offer_vol` | f64 |  | Average volume per sell order. |
| `net_vol` | f64 | shares | Net volume (buy - sell, or bid - offer for order flow). |
| `order_imbalance` | f64 |  | (bid_vol - offer_vol) / (bid_vol + offer_vol) in [-1, 1]. |

**Checks** (`dh validate`): `imbalance_in_range`

## `fundamental_facts` - Financial statement facts (long format)

Every number from a financial statement or ratio table as one row: (market, symbol, concept, period, value).
`concept` codes are explained in `fundamental_concepts` (statement, English/local names, standard_concept mapping).
US rows come from SEC XBRL company facts WITH the real filing time; Vietnamese rows come from VNDirect and have NO
a vendor creation timestamp as available_at where plausible - see the point-in-time skill for the lag rule.

- **domain / path**: `fundamentals/fundamental_facts`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, symbol, concept, period_end, period_start, fiscal_period, basis, accession`
- **time**: column `period_end` (reference_period_end); available: available_at when present, else period_end + lag (quarter 45d, year 90d); point-in-time safe: us yes; vn only with the lag rule
- **refresh**: live - `dh refresh fundamental_facts`
- **sources**: `sec_xbrl`, `vndirect`, `vietstock_snapshot`, `eastmoney`, `yahoo`
- **see also**: `fundamental_concepts`, `fundamental_snapshot`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `concept` | str |  | Line-item / ratio code in the source taxonomy (us-gaap tag, vn item_code). Described in fundamental_concepts. |
| `period_start` | date |  | Flow facts only (SEC). duration = period_end - period_start (3 months quarter, 6/9-month YTD, 12 months FY). |
| `period_end` | date |  | Last day of the period. Balance-sheet items are instants at period_end. |
| `fiscal_year` | i32 |  | Fiscal year of the period. |
| `fiscal_period` | str |  | Q1 / Q2 / Q3 / Q4 / FY / H1 / H2 / TTM. |
| `basis` | str |  | us: 10-K / 10-Q / 20-F / 40-F (+/A amended). vn: QUARTER / QUARTER2 / ANNUAL / ANNUAL2 / results_announcement. Pick ONE basis per analysis. |
| `value` | f64 |  | The observation (units in the series meta; see macro_series_meta.unit). |
| `currency` | str |  | ISO-4217 currency the prices/values are quoted in. |
| `filed_at` | datetime |  | UTC instant the filing/report was accepted by the regulator (subset of available_at semantics). |
| `available_at` | datetime |  | us: the SEC acceptance time of the filing. vn: the vendor's createdDate (median 30 days after period end) when it is plausible (0-120 days after period_end), else null -> apply period_end + 45d quarterly / 90d annual. results_announcement rows carry the announcement date. |
| `revised_at` | datetime |  | vn: vendor modifiedDate. A value with revised_at > available_at was restated; the stored value is the LATEST vintage. |
| `form` | str |  | Regulatory form type (10-K, 10-Q, 8-K ...). |
| `accession` | str |  | Regulator filing id (SEC accession number). |

**Caveats**
- US (SEC): facts without a fiscal period, and facts filed before the period they report (an EDGAR data error), are dropped at download; about 0.01% of rows.
- Restatements: the same (concept, period_end) can appear in several filings (different accession). For PIT use the latest row with available_at <= t (helper: dh.fundamentals_asof).
- vn mixes QUARTER (single quarter) and QUARTER2/ANNUAL2 (alternative consolidation basis) and analyst ESTIMATION rows were dropped on import. Keep ONE basis.
- cn and hk rows come from Eastmoney financial disclosures (normalized to base CNY/HKD) with reported UPDATE_DATE/NOTICE_DATE as available_at where plausible; jp/gb/de rows come from Yahoo Finance statements with available_at = null (apply 45d quarterly / 90d annual PIT lag).
- Units: values are in reporting currency base units (USD, VND, CNY, HKD, JPY, GBP, EUR).

**Checks** (`dh validate`): `filing_after_period`; `end_not_before_start`

## `fundamental_ratios` - Vendor-computed fundamental ratios

Ratios (P/E, P/B, ROE, margins, ...) computed by the vendor per report. `concept` is the ratio code, described in fundamental_concepts with statement='ratio'.

- **domain / path**: `fundamentals/fundamental_ratios`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, symbol, concept, date`
- **time**: column `date` (observation_day); available: date (vendor computed it that day); point-in-time safe: yes for date >= the filing; the vendor may recompute history
- **refresh**: live - `dh refresh fundamental_ratios`
- **sources**: `vndirect`
- **see also**: `fundamental_facts`, `fundamental_concepts`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `concept` | str |  | Line-item / ratio code in the source taxonomy (us-gaap tag, vn item_code). Described in fundamental_concepts. |
| `date` | date |  | Computation date from the vendor (NOT the fiscal period end). Valuation ratios (P/E, P/B, market cap) are daily; the others are refreshed quarterly. |
| `value` | f64 |  | The observation (units in the series meta; see macro_series_meta.unit). |

**Caveats**
- Ratios that embed price (P/E, P/B, market cap) are as of `date`, not of the fiscal period.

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

## `future_ohlcv_1d` - Futures daily OHLCV (continuous contracts)

Front-month continuous futures: energy, metals, agriculture, equity-index and Treasury futures, plus VN30F1M.
`instruments.category` gives the sector (energy, precious_metals, industrial_metals, agriculture, softs, livestock, equity_index, rates).
Monthly benchmark prices since 1960 (crude, coal, natural gas, gold, ...) are in `macro_series` (`global.commodity.*`); trader positioning in `commodity_positioning_1w`.

- **domain / path**: `prices/future_ohlcv_1d`  (partition `market`, frequency `1d`)
- **grain** (unique key): `market, symbol, date`
- **time**: column `date` (session_date); available: after settlement; point-in-time safe: True
- **refresh**: live - `dh refresh future_ohlcv_1d`
- **sources**: `yahoo`, `vndirect`
- **see also**: `instruments`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `date` | date |  | Observation date: the local exchange session date for prices, the reference period end for macro series. |
| `open` | f64 | local currency | Opening price. |
| `high` | f64 | local currency | Session high. |
| `low` | f64 | local currency | Session low. |
| `close` | f64 | local currency | Closing price. Split-adjusted for Yahoo-sourced tables (not dividend-adjusted); vendor-adjusted for vn. |
| `adj_close` | f64 | local currency | Close adjusted for splits AND dividends (total-return basis). Null where the vendor has no adjustment series. |
| `volume` | f64 |  | Traded volume in shares/contracts/base units. Null if the vendor does not report it (FX, many indices). |

**Caveats**
- Continuous front-month series are NOT roll-adjusted: close-to-close returns include roll gaps.
- WTI (CL=F) is genuinely negative on 2020-04-20/21; do not drop those rows as errors.

**Checks** (`dh validate`): `ohlc_high_ge_low`

## `index_ohlcv_1d` - Index daily OHLCV (equity, volatility and rate indices)

Daily bars of benchmark indices: equity indices (^GSPC, ^N225, VNINDEX, VN30, VN sector indices), volatility indices
(^VIX, ^VVIX, ^OVX, ^GVZ) and Treasury yield indices (^IRX, ^FVX, ^TNX, ^TYX; "close" is the yield in percent).
`instruments.asset_class` is 'index' or 'volatility' or 'rate' for them.

- **domain / path**: `prices/index_ohlcv_1d`  (partition `market`, frequency `1d`)
- **grain** (unique key): `market, symbol, date`
- **time**: column `date` (session_date); available: after the local session close; point-in-time safe: True
- **refresh**: live - `dh refresh index_ohlcv_1d`
- **sources**: `yahoo`, `vndirect`
- **see also**: `instruments`, `index_membership`, `index_valuation_1d`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `date` | date |  | Observation date: the local exchange session date for prices, the reference period end for macro series. |
| `open` | f64 | local currency | Opening price. |
| `high` | f64 | local currency | Session high. |
| `low` | f64 | local currency | Session low. |
| `close` | f64 | local currency | Closing price. Split-adjusted for Yahoo-sourced tables (not dividend-adjusted); vendor-adjusted for vn. |
| `adj_close` | f64 | local currency | Close adjusted for splits AND dividends (total-return basis). Null where the vendor has no adjustment series. |
| `volume` | f64 |  | Traded volume in shares/contracts/base units. Null if the vendor does not report it (FX, many indices). |

**Caveats**
- Price indices, not total-return (except where the instrument name says TR). Volume is often 0/null for Yahoo indices.
- Index levels are not tradable; use etf_ohlcv_1d / future_ohlcv_1d for tradable proxies.

**Checks** (`dh validate`): `ohlc_high_ge_low`

## `index_valuation_1d` - Index valuation multiples

Daily valuation multiples of an index (P/E now; P/B when a source provides it). Currently the VN-Index P/E series.

- **domain / path**: `prices/index_valuation_1d`  (partition `market`, frequency `1d`)
- **grain** (unique key): `market, symbol, date`
- **time**: column `date` (session_date); available: after the session close; point-in-time safe: True
- **refresh**: snapshot - snapshot table: no live source yet; kept as published
- **sources**: `widata_snapshot`
- **see also**: `index_ohlcv_1d`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `date` | date |  | Observation date: the local exchange session date for prices, the reference period end for macro series. |
| `pe` | f64 |  | Price / earnings ratio of the index. |
| `pb` | f64 |  | Price / book ratio of the index. |

**Caveats**
- Trailing P/E uses earnings as known to the vendor on that date, but the exact vintage is not documented: treat as approximately PIT.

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

## `index_membership` - Index membership snapshots

Constituent lists of indices as dated snapshots: for each (index, effective_date) the full list of symbols.
Vietnam: exchange basket-change notices (VN30, VNX50, HNX30 ...) with the true announcement time. Other markets: the current
constituent list as a dated snapshot (history is NOT implied) from the index provider where a file exists (TOPIX tiers, Nikkei 225, CSI/SSE/SZSE,
Nasdaq-100, TPEx; ETF holdings for the S&P indices and the Dow; WiseIndex WICS) and from Wikipedia otherwise (STOXX 600, Hang Seng, KOSPI 200 ...).
`quality` says which: official_file | etf_holdings | vendor_file | wikipedia_list.

- **domain / path**: `reference/index_membership`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, index, symbol, effective_date`
- **time**: column `effective_date` (effective); available: available_at; null -> assume effective_date; point-in-time safe: True
- **refresh**: mixed - `dh update index_membership`
- **sources**: `hnx_vsd_notices`, `wikipedia`, `jpx`, `nikkei`, `csindex`, `szse`, `ssga`, `nasdaq`, `tpex`, `wiseindex`
- **see also**: `index_weights`, `share_structure`, `free_float`, `instruments`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `index` | str |  | Index code the row belongs to (VN30, VNX50, HNX30 ...). |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `effective_date` | date |  | As-of key. The list is valid from this date until the next snapshot of the same index. |
| `available_at` | datetime |  | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. |
| `available_basis` | str |  | How available_at was determined (exchange_publication, publication_date_end_of_ICT_day, verified_mirror_publication, disclosure_date, acceptance_time ...). |
| `quality` | str |  | Extraction quality label from the source pipeline. |
| `source` | str |  | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |

**Caveats**
- For us/gb/de/... only the CURRENT list exists: backtests that start earlier suffer survivorship bias.
- Some vn snapshots are 'variable_count_unverified_completeness' in the source; membership may be partial.

## `free_float` - Index free-float and capping factors (point-in-time)

Free-float factor, capping factor and index shares per (index, symbol) as published in the exchange's periodic index
review notices. KEY RULE: join on `effective_date` (the day the factor starts to apply). `available_at` is when the
notice was published (about 2 weeks earlier); it is null for rows rebuilt from archived documents, in which case assume
availability on `effective_date`. NEVER join on a retrieval/scrape time.

- **domain / path**: `structure/free_float`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, index, symbol, effective_date`
- **time**: column `effective_date` (effective); available: available_at if not null else effective_date; point-in-time safe: True
- **refresh**: snapshot - snapshot table: no live source in this repo (exchange notices are PDF/HTML announcements); kept as published
- **sources**: `hnx_vsd_notices`
- **see also**: `index_membership`, `ownership_holders`, `capital_events`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `index` | str |  | Index code the row belongs to (VN30, VNX50, HNX30 ...). |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `effective_date` | date |  | As-of key: the factor applies from this date until the next effective_date of the same (index, symbol). |
| `available_at` | datetime |  | Notice publication instant; null for 'retrieval_only' rows (22% of the migrated data). |
| `available_basis` | str |  | How available_at was determined (exchange_publication, publication_date_end_of_ICT_day, verified_mirror_publication, disclosure_date, acceptance_time ...). |
| `free_float_factor` | f64 | ratio | Free-float ratio in (0, 1]: share of outstanding shares counted by the index. |
| `capping_factor` | f64 | ratio | Index capping factor in (0, 1]. |
| `index_shares` | i64 | shares | Number of shares used by the index calculation. |
| `quality` | str |  | Extraction quality label from the source pipeline. |
| `source_url` | str |  | URL of the page/document the row was extracted from. |

**Caveats**
- About 2% of rows were published AFTER their effective_date (late notices, up to 91 days). dh.free_float_asof(mode='applied') therefore starts a factor at max(effective_date, publication date), never earlier.
- Duplicates in the legacy files (one row per source document) were collapsed: the earliest available_at wins.
- Index composition is time-varying: a symbol appears only for the indices it belonged to on that effective_date.
- Legacy `time` column was 'announced_at, else the 2026-10-12 retrieval time'. It is dropped here because joining on it puts old facts in the future.

**Checks** (`dh validate`): `factor_in_unit_interval`; `announced_not_after_effective`

## `ownership_holders` - Major shareholders over time

Major shareholder disclosures (name, role, shares, ownership %) with the date each holding became effective.

- **domain / path**: `structure/ownership_holders`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, symbol, holder_name, role, effective_date`
- **time**: column `effective_date` (effective); available: no disclosure time in the source; assume effective_date + 2 trading days; point-in-time safe: approximately
- **refresh**: live - `dh refresh ownership_holders`
- **sources**: `vndirect`
- **see also**: `ownership_subsidiaries`, `ownership_network_edges`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `holder_name` | str |  | Shareholder name. |
| `holder_type` | str |  | PERSON / ORGANIZATION. |
| `role` | str |  | Role of the holder (major shareholder, chairman ...), English. |
| `number_of_shares` | f64 | shares | Number of shares involved. |
| `ownership_pct` | f64 | percent | Ownership in percent of shares outstanding. |
| `group_pct` | f64 | percent | Aggregate ownership of the holder's related group, percent. |
| `effective_date` | date |  | Date the fact takes effect (the as-of key for slowly changing facts such as free-float factors). |

**Caveats**
- Some rows carry sentinel dates (1900-01-01) in the vendor feed; they are set to null effective_date and flagged by validate.

## `ownership_network_edges` - Corporate ownership network - edges (derived snapshot)

Directed edges built from ownership_holders + ownership_subsidiaries. Snapshot of CURRENT structure, not point-in-time.

- **domain / path**: `structure/ownership_network_edges`  (partition `market`, frequency `snap`)
- **grain** (unique key): `market, source_id, target_id, relationship_type`
- **time**: column `effective_date` (effective); available: snapshot; point-in-time safe: False
- **refresh**: derived - `dh refresh ownership_network_edges`
- **sources**: `derived`
- **see also**: `ownership_network_nodes`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `source_id` | str |  | Edge source node id. |
| `source_name` | str |  | Edge source node name. |
| `source_type` | str |  | Edge source node type. |
| `target_id` | str |  | Edge target node id. |
| `target_name` | str |  | Edge target node name. |
| `target_type` | str |  | Edge target node type. |
| `relationship_type` | str |  | Edge relationship type. |
| `ownership_pct` | f64 | percent | Ownership in percent of shares outstanding. |
| `capital_value_vnd` | f64 | vnd | Capital value of the edge, VND. |
| `effective_date` | date |  | Date the fact takes effect (the as-of key for slowly changing facts such as free-float factors). |
| `weight` | f64 |  | Edge weight (ownership fraction). |
| `is_directed` | bool |  | Whether the edge is directed. |

**Caveats**
- Not PIT: use only for cross-sectional/graph features of the present, never in a historical backtest.

## `ownership_network_nodes` - Corporate ownership network - nodes (derived snapshot)

Nodes of the ownership graph with degree and PageRank centrality. Snapshot, not PIT.

- **domain / path**: `structure/ownership_network_nodes`  (partition `market`, frequency `snap`)
- **grain** (unique key): `market, node_id`
- **time**: column `None` (snapshot); available: None; point-in-time safe: None
- **refresh**: derived - `dh refresh ownership_network_edges`
- **sources**: `derived`
- **see also**: `ownership_network_edges`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `node_id` | str |  | Network node id. |
| `node_name` | str |  | Network node name. |
| `node_type` | str |  | LISTED_EQUITY / SUBSIDIARY / ASSOCIATE / AUDIT_FIRM / PERSON ... |
| `sector` | str |  | Top-level sector in the scheme given by classification (GICS for US, ICB level-1 for vn, vendor otherwise). |
| `in_degree` | i64 |  | Number of incoming edges. |
| `out_degree` | i64 |  | Number of outgoing edges. |
| `total_degree` | i64 |  | in_degree + out_degree. |
| `pagerank` | f64 |  | PageRank centrality on the ownership graph. |

## `ownership_subsidiaries` - Subsidiaries, associates, affiliates, auditors

Corporate relations of listed companies as disclosed in annual reports (subsidiary, associate, joint venture, auditor).

- **domain / path**: `structure/ownership_subsidiaries`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, symbol, relation_type, relation_name, effective_date`
- **time**: column `effective_date` (effective); available: no disclosure time; annual report season, assume effective_date + 90d; point-in-time safe: approximately
- **refresh**: live - `dh refresh ownership_subsidiaries`
- **sources**: `vndirect`
- **see also**: `ownership_holders`, `ownership_network_edges`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `relation_type` | str |  | SUBSIDIARY / ASSOCIATE / AFFILIATE / AUDITOR ... as given by the source. |
| `relation_name` | str |  | Name of the related entity (English if available else local). |
| `relation_name_local` | str |  | Name of the related entity in the local language. |
| `relation_id` | i64 |  | Source id of the related entity. |
| `effective_date` | date |  | Date the fact takes effect (the as-of key for slowly changing facts such as free-float factors). |
| `fiscal_year` | i32 |  | Fiscal year of the period. |
| `ownership_pct` | f64 | percent | Ownership in percent of shares outstanding. |
| `investment_capital` | f64 |  | Invested capital in the related entity. |
| `unit` | str |  | Unit of value (percent, index, usd_bn, vnd_bn, ...). |
