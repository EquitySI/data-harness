# Tables of `commodities`

Generated from `catalog/` by `dh skills generate`. Types: str, f64, i64, i32, bool, date, datetime (UTC, ms, tz-naive).
Explore live: `dh describe <table>`, `dh sample <table>`, `dh sql "select ..."`.

| table | what |
|---|---|
| [`commodity_positioning_1w`](#commodity_positioning_1w) | Commodity futures positioning by trader class (CFTC Disaggregated Futures-Only) |
| [`positioning_1w`](#positioning_1w) | Futures positioning by trader class (CFTC Traders in Financial Futures) |
| [`commodity_fundamentals`](#commodity_fundamentals) | Physical commodity supply, demand, and inventory fundamentals |
| [`future_ohlcv_1d`](#future_ohlcv_1d) | Futures daily OHLCV (continuous contracts) |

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
