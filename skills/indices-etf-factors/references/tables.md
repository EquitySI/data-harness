# Tables of `indices-etf-factors`

Generated from `catalog/` by `dh skills generate`. Types: str, f64, i64, i32, bool, date, datetime (UTC, ms, tz-naive).
Explore live: `dh describe <table>`, `dh sample <table>`, `dh sql "select ..."`.

| table | what |
|---|---|
| [`options_summary_1d`](#options_summary_1d) | Daily options implied volatility term structure and put-call ratios |
| [`etf_ohlcv_1d`](#etf_ohlcv_1d) | ETF daily OHLCV |
| [`factor_returns_1d`](#factor_returns_1d) | Academic factor returns (Kenneth French library) |
| [`index_ohlcv_1d`](#index_ohlcv_1d) | Index daily OHLCV (equity, volatility and rate indices) |
| [`index_valuation_1d`](#index_valuation_1d) | Index valuation multiples |
| [`index_membership`](#index_membership) | Index membership snapshots |
| [`index_rebalance_events`](#index_rebalance_events) | Index rebalance and constituent change events |
| [`index_weights`](#index_weights) | Index constituents with weights (dated snapshots) |

## `options_summary_1d` - Daily options implied volatility term structure and put-call ratios

Daily options and volatility market summary combining Cboe VIX term structure (VIX, VIX9D, VIX3M, VIX6M), Cboe
total/equity/index Put-Call Ratios and option volumes, Deribit BTC and ETH daily DVOL implied volatility indices,
and Vietnam VN30F1M front-month index futures volume/basis summary.

- **domain / path**: `flows/options_summary_1d`  (partition `market`, frequency `1d`)
- **grain** (unique key): `market, symbol, date`
- **time**: column `date` (observation_day); available: after daily close (UTC for crypto, local exchange close for us/vn); point-in-time safe: True
- **refresh**: live - `dh refresh options_summary_1d`
- **sources**: `cboe`, `deribit`, `vndirect`
- **see also**: `index_ohlcv_1d`, `future_ohlcv_1d`, `crypto_derivatives_1d`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | us: VIX, VIX9D, VIX3M, VIX6M, CBOE_TOTAL, CBOE_EQUITY, CBOE_INDEX; crypto: BTC_DVOL, ETH_DVOL; vn: VN30F1M. |
| `date` | date |  | Observation date: the local exchange session date for prices, the reference period end for macro series. |
| `iv_open` | f64 | percent | Daily opening implied volatility index level. |
| `iv_high` | f64 | percent | Daily high implied volatility index level. |
| `iv_low` | f64 | percent | Daily low implied volatility index level. |
| `iv_close` | f64 | percent | Daily closing implied volatility level in percent (e.g. 18.5 = 18.5% annualized IV). |
| `put_volume` | f64 |  | Daily put option contract volume. |
| `call_volume` | f64 |  | Daily call option contract volume. |
| `total_volume` | f64 | shares | Total reported share volume paired with short_volume. |
| `put_call_ratio` | f64 | ratio | Put contract volume divided by call contract volume. |
| `open_interest` | f64 |  | Open interest (contracts). |
| `basis_pct` | f64 | percent | Futures/perpetual basis relative to spot or index in percent. |
| `source` | str |  | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `source_url` | str |  | URL of the page/document the row was extracted from. |
| `extraction_method` | str |  | How the row was extracted: api / html_parser / xlsx_parser / agent_html / agent_browser (JS-rendered public page via agent-browser) / pdf_parser (PDF text layer, pypdf fallback) / anymd_pdf (Tesseract OSD upright 300 DPI pages + anymd Markdown) / agent_pdf_vision (anymd Markdown cross-checked against a vision reading of the page images with dh pdf-check; agent_pdf is its legacy name). Allowed values: catalog/normalization.yaml provenance.extraction_methods. |
| `extractor_version` | str |  | Identifier and version of the extractor or parser (e.g. data-harness/0.1). |

**Caveats**
- Cboe historical PCR CSVs cover exchange-reported volume and put/call ratios; VIX term structure rows carry `iv_*` with null `put_call_ratio`, while PCR rows carry `put_volume`, `call_volume`, `total_volume`, `put_call_ratio`.
- Direct HNX derivatives HTML failed TLS handshake from the build host; Vietnam VN30F1M summary uses VNDirect daily bars paired with VN30 spot close to compute exact basis_pct.

**Checks** (`dh validate`): `non_negative_iv_and_pcr`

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

## `index_rebalance_events` - Index rebalance and constituent change events

Point-in-time index additions, deletions, and free-float/capping rebalance events across equity indices:
Vietnam VN30/VN100/VNX50/HNX30 transitions derived from HOSE/HNX/VSDC official notices (`free_float` and
`index_membership`), plus S&P 500 historical component additions and removals with effective dates and reasons.

- **domain / path**: `reference/index_rebalance_events`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, index, symbol, effective_date, action`
- **time**: column `effective_date` (effective); available: available_at when published before effective_date; else effective_date; point-in-time safe: True
- **refresh**: live - `dh refresh index_rebalance_events`
- **sources**: `hnx_vsd_notices`, `wikipedia`
- **see also**: `index_membership`, `index_weights`, `free_float`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `index` | str |  | Index code the row belongs to (VN30, VNX50, HNX30 ...). |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `effective_date` | date |  | Trading date on which the index change takes effect. |
| `action` | str |  | ADD / REMOVE / REBALANCE (free-float / capping / index-share adjustment). |
| `available_at` | datetime |  | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. |
| `free_float_factor` | f64 | ratio | Free-float ratio in (0, 1]: share of outstanding shares counted by the index. |
| `capping_factor` | f64 | ratio | Index capping factor in (0, 1]. |
| `index_shares` | i64 | shares | Number of shares used by the index calculation. |
| `reason` | str |  | Official or documented reason for a rebalance, delisting, or corporate event. |
| `source` | str |  | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `source_url` | str |  | URL of the page/document the row was extracted from. |
| `extraction_method` | str |  | How the row was extracted: api / html_parser / xlsx_parser / agent_html / agent_browser (JS-rendered public page via agent-browser) / pdf_parser (PDF text layer, pypdf fallback) / anymd_pdf (Tesseract OSD upright 300 DPI pages + anymd Markdown) / agent_pdf_vision (anymd Markdown cross-checked against a vision reading of the page images with dh pdf-check; agent_pdf is its legacy name). Allowed values: catalog/normalization.yaml provenance.extraction_methods. |
| `extractor_version` | str |  | Identifier and version of the extractor or parser (e.g. data-harness/0.1). |

**Caveats**
- Vietnam events are derived from consecutive HOSE/HNX/VSDC basket and free-float notices; the first observed snapshot is excluded from ADD events to avoid false additions.
- US S&P 500 component change events come from the curated Wikipedia S&P 500 changes log (community tier); verify against S&P Dow Jones Indices press releases before live trading.
- Direct index-provider rebalance notice PDFs for Nikkei 225, FTSE, HSI, STOXX, and CSI are behind WAF/login gates and are not scraped.

## `index_weights` - Index constituents with weights (dated snapshots)

Weight of every constituent in an index, as published by the index provider or by the ETF that replicates it, as a dated snapshot:
TOPIX (+ size tiers) and Nikkei 225 (jp), CSI 300 / 500 / 1000 / 2000 / 800 / A500 / 100, SSE 50 / 180, STAR 50, dividend indices (cn),
S&P 500 / 400 / 600 and Dow Jones via the State Street SPDR holdings (us), WICS sector indices with float-adjusted applied shares (kr).
Every constituent of an index with weights is also written to `index_membership`; indices without published weights (Nasdaq-100, SZSE, TPEx, STOXX 600)
appear only there. KEY RULE: join on `effective_date` (the date inside the file). `available_at` is the retrieval time of the file, which is never
earlier than its publication, so `available_at <= t` is safe but late. History starts at the first refresh: earlier compositions are not implied.

- **domain / path**: `reference/index_weights`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, index, symbol, effective_date`
- **time**: column `effective_date` (effective); available: available_at (retrieval time, conservative); point-in-time safe: True
- **refresh**: live - `dh update index_weights`
- **sources**: `jpx`, `nikkei`, `csindex`, `ssga`, `wiseindex`
- **see also**: `index_membership`, `share_structure`, `free_float`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `index` | str |  | Index code the row belongs to (VN30, VNX50, HNX30 ...). |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `effective_date` | date |  | Date the file is valid for (TOPIX: quarter/month end; CSI: last month-end; SPDR: holdings date; WICS: trading day). |
| `available_at` | datetime |  | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. |
| `available_basis` | str |  | How available_at was determined (exchange_publication, publication_date_end_of_ICT_day, verified_mirror_publication, disclosure_date, acceptance_time ...). |
| `index_weight` | f64 | ratio | Weight of the constituent in the index as a fraction (0.0785 = 7.85 %); a full index sums to about 1. |
| `shares_held` | f64 | shares | Shares of the constituent held by the ETF that replicates the index (ETF holdings files only). |
| `index_shares` | i64 | shares | Applied (float-adjusted) share count of the provider; only WICS (kr) publishes it for free. |
| `source` | str |  | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `source_url` | str |  | URL of the page/document the row was extracted from. |

**Caveats**
- Weights are provider- or ETF-specific: SPDR weights (SPY, MDY, SPSM, DIA) equal the index weights up to ETF tracking and cash (<0.5 %); the Nikkei 225 weight is a price weight; CSI weights are float-adjusted; TOPIX weights are float-adjusted market-cap weights.
- No official free-float factor is published free for these indices. Use share_structure (free_float_ratio) as an estimate.
- Current compositions only, at the date of each file: building past weights from this table needs snapshots you collected earlier. Survivorship bias for backtests that start before the first snapshot.
- Hang Seng (HSI, HSCEI, HS Tech), KOSPI 200 / KOSDAQ 150 (KRX needs a login), Euro Stoxx 50, STOXX 600, DAX, CAC 40 and the TWSE Taiwan 50 publish weights only behind a licence or login: they are in index_membership (Wikipedia) without weights.

**Checks** (`dh validate`): `weight_in_unit_interval`
