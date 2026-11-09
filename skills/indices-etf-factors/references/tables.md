# Tables of `indices-etf-factors`

Generated from `catalog/` by `dh skills generate`. Types: str, f64, i64, i32, bool, date, datetime (UTC, ms, tz-naive).
Explore live: `dh describe <table>`, `dh sample <table>`, `dh sql "select ..."`.

| table | what |
|---|---|
| [`etf_ohlcv_1d`](#etf_ohlcv_1d) | ETF daily OHLCV |
| [`factor_returns_1d`](#factor_returns_1d) | Academic factor returns (Kenneth French library) |
| [`index_ohlcv_1d`](#index_ohlcv_1d) | Index daily OHLCV (equity, volatility and rate indices) |
| [`index_valuation_1d`](#index_valuation_1d) | Index valuation multiples |
| [`index_membership`](#index_membership) | Index membership snapshots |

## `etf_ohlcv_1d` - ETF daily OHLCV

Daily bars of exchange-traded funds: asset-class, regional/country, sector (GICS SPDRs), factor/smart-beta, credit/bond,
commodity and Vietnamese-listed ETFs. Use `instruments.category` to group them.

- **domain / path**: `prices/etf_ohlcv_1d`  (partition `market`, frequency `1d`)
- **grain** (unique key): `market, symbol, date`
- **time**: column `date` (session_date); available: after the local session close; point-in-time safe: True
- **refresh**: live - `dh refresh etf_ohlcv_1d`
- **sources**: `yahoo`, `vndirect`
- **see also**: `instruments`, `factor_returns_1d`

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
- Use adj_close for returns of distributing ETFs (bond/credit ETFs pay monthly dividends).
- ETFs launched recently have short histories; check date range per symbol.

**Checks** (`dh validate`): `ohlc_high_ge_low`

## `factor_returns_1d` - Academic factor returns (Kenneth French library)

Daily Fama-French 5 factors + momentum for several regions. `factor` in mkt_rf, smb, hml, rmw, cma, mom, rf.
Values are returns in PERCENT per day. market = us | developed | europe | japan | asia_pacific_ex_japan (region key).

- **domain / path**: `prices/factor_returns_1d`  (partition `market`, frequency `1d`)
- **grain** (unique key): `market, factor, date`
- **time**: column `date` (session_date); available: published with a lag of weeks to months; use available_at-less data only for ex-post research, lag >= 1 month for live use; point-in-time safe: False
- **refresh**: live - `dh refresh factor_returns_1d`
- **sources**: `ken_french`
- **see also**: `etf_ohlcv_1d`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `factor` | str |  | Factor code (mkt_rf, smb, hml, rmw, cma, mom, rf ...). |
| `date` | date |  | Observation date: the local exchange session date for prices, the reference period end for macro series. |
| `value` | f64 |  | Percent return per day (1.0 = 1%). |

**Caveats**
- Factors are revised when the library is rebuilt (they are NOT point-in-time).
- Use for attribution / risk adjustment, not for live signals.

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

## `index_membership` - Index membership snapshots

Constituent lists of indices as dated snapshots: for each (index, effective_date) the full list of symbols.
Vietnam: exchange basket-change notices (VN30, VNX50, HNX30 ...) with the true announcement time. Other markets: today's
constituent list from public sources with effective_date = snapshot day (history is NOT implied).

- **domain / path**: `reference/index_membership`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, index, symbol, effective_date`
- **time**: column `effective_date` (effective); available: available_at; null -> assume effective_date; point-in-time safe: True
- **refresh**: mixed - `dh refresh index_membership`
- **sources**: `hnx_vsd_notices`, `wikipedia`
- **see also**: `free_float`, `instruments`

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
