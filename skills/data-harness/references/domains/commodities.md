# Commodities: oil, gas, gold, metals, agriculture

Four complementary sources, all in the standard tables (see the generated tables below for columns and point-in-time rules, [../sources.md](../sources.md) for origins):

| layer | table | what | history |
|---|---|---|---|
| tradable daily price | `future_ohlcv_1d` (+ index `^SPGSCI` = S&P GSCI commodity index in `index_ohlcv_1d`, since 1984) | continuous front-month futures: `CL=F` WTI, `BZ=F` Brent, `NG=F` Henry Hub gas, `TTF=F` Dutch gas, `HO=F` heating oil, `RB=F` gasoline, `GC=F` gold, `SI=F` silver, `PL=F`, `PA=F`, `HG=F` copper, `ALI=F`, `TIO=F` iron ore, grains (`ZC ZW ZS ZL ZM ZO ZR`), softs (`KC SB CT CC OJ LBR`), livestock (`LE HE GF DC`) | 2000+ (Yahoo) |
| investable proxy | `etf_ohlcv_1d` | `category` starts with `commodity_` / `theme_`: `USO BNO UNG UNL UGA GLD IAU SGOL SLV PPLT PALL CPER DBC GSG PDBC DBA WEAT CORN SOYB CANE DBB DBO GDX GDXJ SIL COPX URA LIT REMX XLE XOP OIH` | inception+ |
| long benchmark (monthly) | `macro_series` | `global.commodity.*`: ~70 World Bank Pink Sheet prices since **1960** - crude oil average/Brent/WTI/Dubai, coal, natural gas US/Europe, LNG Japan, gold, silver, platinum, copper, aluminium, nickel, zinc, tin, iron ore, wheat, maize, rice, soybeans, palm oil, coffee, cocoa, sugar, beef, fertilisers (urea, DAP) | 1960+ |
| positioning (weekly) | `commodity_positioning_1w` | CFTC disaggregated COT: producers, swap dealers, managed money, others for ~300 commodity contracts (crude, gas, gold, copper, grains...) | 2010+ |
| physical fundamentals (weekly) | `commodity_fundamentals` | EIA Weekly Petroleum Status (US crude stocks, Cushing stocks, gasoline, distillate, US crude production, refinery utilization) & EIA Weekly Natural Gas Storage in canonical physical units (`thousand_barrels`, `thousand_barrels_per_day`, `bcf`, `percent`) | 1982+ (EIA) |

(`positioning_1w` is the financial-futures COT: equity indices, Treasuries, FX.)

## Recipes
```python
import data_harness as dh, polars as pl
# 1. oil, gas, gold on one grid (close, daily)
px = dh.load("future_ohlcv_1d", symbols=["CL=F", "BZ=F", "NG=F", "GC=F"], start="2015-01-01")
wide = px.pivot(on="symbol", index="date", values="close").sort("date")

# 2. returns WITHOUT roll gaps: continuous front-month closes jump at each roll -> use log returns only on days where |ret| is plausible,
#    or work with monthly benchmarks (macro_series) / ETFs for clean long-horizon returns.
# 3. the 60-year view: Brent vs gold, monthly
m = dh.load("macro_series", series_id=["global.commodity.crude_oil_brent", "global.commodity.gold"])  # market='global'
m.pivot(on="series_id", index="date", values="value")

# 4. managed-money net position in crude, known only after the Friday release
pos = dh.load("commodity_positioning_1w", market="us").filter(pl.col("contract_code") == "067651")   # NYMEX WTI-PHYSICAL; gold 088691, Brent last day 06765T, Henry Hub 023651
pos = pos.with_columns((pl.col("m_money_long") - pl.col("m_money_short")).alias("mm_net"))
joined = dh.asof_join(px.filter(pl.col("symbol") == "CL=F"), pos.select("available_at", "mm_net"), on="date")  # only positions already public; see [point-in-time](../point-in-time.md)
```

## Gotchas (read before trading on this)
- **Front-month continuous series are not roll-adjusted** (`caveats` of `future_ohlcv_1d`); a close-to-close return on a roll day is a calendar artefact. Contango/backwardation changes the carry.
- **WTI is genuinely negative on 2020-04-20/21** - these rows are correct, do not drop them; log returns fail there.
- **Units differ**: futures quote USD per barrel / MMBtu / troy ounce / bushel (cents on grains); Pink Sheet prices are *monthly averages* in nominal USD (`macro_series_meta.unit`); gas in `macro_series` is $/mmbtu for US and Europe separately.
- **Pink Sheet is a monthly average, dated at month end**; `available_at` is month end + 3 days. Do not use the month's average as a signal on its first day.
- **COT**: positions are as of Tuesday, public on Friday evening (`available_at`); holiday weeks slip. `contract_code` is the stable key (`commodity` = the code's newest name, because exchanges rename products); `commodity_group` is keyword-derived - check `contract` for the exact product (several gas hubs and basis contracts exist).
- **Spot gold/oil in FRED** needs `DH_FRED_API_KEY` (optional, see [../sources.md](../sources.md)); without it use the futures and Pink Sheet.

<!-- dh:generated:start -->
## Tables (generated)

Generated from `catalog/` by `dh skills generate`. Types: str, f64, i64, i32, bool, date, datetime (UTC, ms, tz-naive). Full point-in-time matrix: [../point-in-time.md](../point-in-time.md#pit-matrix). Explore live: `dh describe <table>`, `dh sample <table>`.

| table | what | time column | PIT |
|---|---|---|---|
| [`commodity_positioning_1w`](#commodity_positioning_1w) | Commodity futures positioning by trader class (CFTC Disaggregated Futures-Only) | `date` | safe |
| [`positioning_1w`](#positioning_1w) | Futures positioning by trader class (CFTC Traders in Financial Futures) | `date` | safe |
| [`commodity_fundamentals`](#commodity_fundamentals) | Physical commodity supply, demand, and inventory fundamentals | `period_end` | safe |
| [`future_ohlcv_1d`](#future_ohlcv_1d) | Futures daily OHLCV (continuous contracts) | `date` | safe |

Download / update: `dh update --domain commodities` or `python scripts/update.py --domain commodities` (`commodity_positioning_1w`, `positioning_1w`, `commodity_fundamentals`, `future_ohlcv_1d`); `--full` rebuilds history.

<a id="commodity_positioning_1w"></a>
### `commodity_positioning_1w` - Commodity futures positioning by trader class (CFTC Disaggregated Futures-Only)

Weekly long/short positions of producers/merchants (commercial hedgers), swap dealers, managed money (CTAs and hedge funds),
other reportables and small traders in US-listed physical commodity futures: crude oil (WTI, Brent), natural gas (Henry Hub),
gasoline, heating oil, gold, silver, copper, platinum, grains, softs, livestock, dairy and power/gas basis contracts.
`date` is the Tuesday the positions are measured at; the public release is the following Friday (available_at).
The financial-futures twin (equity indices, rates, FX) is `positioning_1w`.

| | |
|---|---|
| domain / path | `flows/commodity_positioning_1w` |
| partition | `market` |
| frequency | `1w` |
| grain (unique key) | `market, contract_code, date` |
| refresh | live - `dh refresh commodity_positioning_1w` |
| sources | `cftc` (official) |
| see also | `future_ohlcv_1d`, `positioning_1w`, `macro_series` |

**Look-ahead / point-in-time**

- time column: `date` (reference_period_end)
- available: available_at = date + 3 days 20:30 UTC (Friday 15:30 New York)
- pit_safe: `yes`
- safe join: `dh.asof_join(panel, t, right_available='available_at')` - never on `date`
- **LOOK-AHEAD WARNING**: `date` is the reference period end, not the publication time: join on `available_at`.
- **LOOK-AHEAD WARNING**: `date` is the TUESDAY the positions are measured; the public release is the following FRIDAY 15:30 New York (`available_at` = date + 3 days 20:30 UTC). Never use `date`.
- **LOOK-AHEAD WARNING**: Holiday weeks slip the release by a day or more: add one day of margin (`extra_lag_days=1`).

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `contract_code` | str | - | no (key) | Exchange/regulator contract code (CFTC market code). |
| `date` | date | - | no (key) | Observation date: the local exchange session date for prices, the reference period end for macro series. **Time column of this table** (reference_period_end). **LOOK-AHEAD: reference period end, NOT publication - join on `available_at`.** |
| `available_at` | datetime | - | yes | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. **PIT key: filter `available_at <= t` (null = unknown publication time: apply the table's fallback rule, never a scrape time).** |
| `contract` | str | - | yes | Futures contract / market name as published (CFTC: 'E-MINI S&P 500 - CHICAGO MERCANTILE EXCHANGE'). |
| `commodity` | str | - | yes (may be all null) | Commodity name as published by the regulator (CFTC: 'CRUDE OIL, LIGHT SWEET', 'GOLD'). Table note: Contract name without the exchange suffix, e.g. 'WTI-PHYSICAL', 'GOLD', 'NATURAL GAS'. |
| `commodity_group` | str | - | yes (may be all null) | Broad commodity group: energy, metals, grains, softs, livestock, other (derived from the CFTC commodity name). Table note: Derived keyword grouping: energy / metals / grains / softs / livestock / other. Check `contract` when it matters. |
| `open_interest` | f64 | - | yes | Open interest (contracts). |
| `prod_merc_long` | f64 | - | yes (may be all null) | Producer / merchant / processor / user long positions (commercial hedgers), contracts. |
| `prod_merc_short` | f64 | - | yes (may be all null) | Producer / merchant / processor / user short positions. |
| `swap_long` | f64 | - | yes (may be all null) | Swap dealer long positions. |
| `swap_short` | f64 | - | yes (may be all null) | Swap dealer short positions. |
| `m_money_long` | f64 | - | yes (may be all null) | Managed money (CTAs, hedge funds) long positions. Table note: Managed money = the speculative class; net = m_money_long - m_money_short. |
| `m_money_short` | f64 | - | yes (may be all null) | Managed money short positions. |
| `other_rept_long` | f64 | - | yes (may be all null) | Other reportable traders long positions. |
| `other_rept_short` | f64 | - | yes (may be all null) | Other reportable traders short positions. |
| `nonrept_long` | f64 | - | yes (may be all null) | Non-reportable (small) traders long positions. |
| `nonrept_short` | f64 | - | yes (may be all null) | Non-reportable (small) traders short positions. |

**Caveats**
- Holidays delay the release by a day or more; available_at is the regular schedule, add 1 day margin for safety.
- Contract names/codes change when exchanges re-list products; join to prices through the commodity name, not through the code.
- Futures-only report (no options). Reportable positions only, so the classes do not add up to open interest.

**Checks** (`dh validate`)
- `available_after_date`: violation `available_at::DATE < date`, tolerated 0.0

<a id="positioning_1w"></a>
### `positioning_1w` - Futures positioning by trader class (CFTC Traders in Financial Futures)

Weekly long/short positions of dealers, asset managers, leveraged funds, other reportables and small traders in US financial
futures (equity indices, Treasuries, FX, VIX, ...). `date` is the Tuesday the positions are measured at; the public
release is the following Friday (available_at). Always lag by available_at, never use `date`.

| | |
|---|---|
| domain / path | `flows/positioning_1w` |
| partition | `market` |
| frequency | `1w` |
| grain (unique key) | `market, contract_code, date` |
| refresh | live - `dh refresh positioning_1w` |
| sources | `cftc` (official) |
| see also | `future_ohlcv_1d`, `index_ohlcv_1d` |

**Look-ahead / point-in-time**

- time column: `date` (reference_period_end)
- available: available_at = date + 3 days 20:30 UTC (Friday 15:30 New York)
- pit_safe: `yes`
- safe join: `dh.asof_join(panel, t, right_available='available_at')` - never on `date`
- **LOOK-AHEAD WARNING**: `date` is the reference period end, not the publication time: join on `available_at`.
- **LOOK-AHEAD WARNING**: `date` is the TUESDAY the positions are measured; the public release is the following FRIDAY 15:30 New York (`available_at` = date + 3 days 20:30 UTC). Never use `date`.
- **LOOK-AHEAD WARNING**: Holiday weeks slip the release by a day or more: add one day of margin (`extra_lag_days=1`).

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `contract_code` | str | - | no (key) | Exchange/regulator contract code (CFTC market code). |
| `date` | date | - | no (key) | Observation date: the local exchange session date for prices, the reference period end for macro series. **Time column of this table** (reference_period_end). **LOOK-AHEAD: reference period end, NOT publication - join on `available_at`.** |
| `available_at` | datetime | - | yes | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. **PIT key: filter `available_at <= t` (null = unknown publication time: apply the table's fallback rule, never a scrape time).** |
| `contract` | str | - | yes | Futures contract / market name as published (CFTC: 'E-MINI S&P 500 - CHICAGO MERCANTILE EXCHANGE'). |
| `open_interest` | f64 | - | yes | Open interest (contracts). |
| `dealer_long` | f64 | - | yes | Dealer / intermediary long positions (contracts). |
| `dealer_short` | f64 | - | yes | Dealer / intermediary short positions. |
| `asset_mgr_long` | f64 | - | yes | Asset manager / institutional long positions. |
| `asset_mgr_short` | f64 | - | yes | Asset manager / institutional short positions. |
| `lev_money_long` | f64 | - | yes | Leveraged funds (hedge funds / CTAs) long positions. |
| `lev_money_short` | f64 | - | yes | Leveraged funds short positions. |
| `other_rept_long` | f64 | - | yes | Other reportable traders long positions. |
| `other_rept_short` | f64 | - | yes | Other reportable traders short positions. |
| `nonrept_long` | f64 | - | yes | Non-reportable (small) traders long positions. |
| `nonrept_short` | f64 | - | yes | Non-reportable (small) traders short positions. |

**Caveats**
- Holidays delay the release by a day or more; available_at is the regular schedule, add 1 day margin for safety.
- Net position = long - short per class; asset_mgr is the 'real money' view, lev_money the speculative one.

**Checks** (`dh validate`)
- `available_after_date`: violation `available_at::DATE < date`, tolerated 0.0

<a id="commodity_fundamentals"></a>
### `commodity_fundamentals` - Physical commodity supply, demand, and inventory fundamentals

Official physical commodity inventory, production, and utilization time series parsed from US Energy Information
Administration (EIA) Weekly Petroleum Status XLS reports (US crude oil stocks, Cushing OK crude stocks, gasoline
stocks, distillate stocks, US crude oil field production, refinery utilization) and EIA Weekly Natural Gas Storage
reports (`ngsstats.xls`), normalized to canonical physical units with full provenance. US wheat, corn and soybean
supply and use (beginning stocks, production, total supply, domestic use, exports, ending stocks; million bushels) from
the monthly USDA WASDE PDF, one vintage per release: pdf_preprocess (Tesseract OSD, 300 DPI) + anymd Markdown, checked
cell by cell against a vision reading of the upright page images (`extraction_method = agent_pdf_vision`).

| | |
|---|---|
| domain / path | `macro/commodity_fundamentals` |
| partition | `market` |
| frequency | `1w` |
| grain (unique key) | `market, commodity, metric, period_end, available_at` |
| refresh | live - `dh refresh commodity_fundamentals` |
| sources | `eia` (official), `usda_wasde` (official) |
| see also | `future_ohlcv_1d`, `commodity_positioning_1w`, `macro_series` |

**Look-ahead / point-in-time**

- time column: `period_end` (reference_period_end)
- available: available_at (EIA Wednesday/Thursday 10:30 America/New_York in UTC)
- pit_safe: `yes`
- safe join: `dh.asof_join(panel, t, right_available='available_at')` - never on `period_end`
- **LOOK-AHEAD WARNING**: `period_end` is the reference period end, not the publication time: join on `available_at`.
- **LOOK-AHEAD WARNING**: EIA weekly data is published Wednesday (petroleum) / Thursday (gas) 10:30 New York for a week that ended earlier: join on `available_at`, not `period_end`.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `commodity` | str | - | no (key) | Commodity name as published by the regulator (CFTC: 'CRUDE OIL, LIGHT SWEET', 'GOLD'). |
| `metric` | str | - | no (key) | Physical or fundamental metric name (crude_oil_stocks, cushing_crude_stocks, gasoline_stocks, natural_gas_storage ...). |
| `period_end` | date | - | no (key) | Last day of the fiscal period a fundamental fact covers. Table note: EIA: week-ending Friday date covered by the petroleum or natural gas storage report. USDA WASDE: last day of the marketing year (wheat May 31, corn and soybeans Aug 31 of the second year of '2026/27'). **Time column of this table** (reference_period_end). **LOOK-AHEAD: period end, NOT publication - never join on it.** |
| `available_at` | datetime | - | no (key) | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. Table note: Official publication instant in UTC ms: EIA Wednesday 10:30 ET (petroleum) / Thursday 10:30 ET (natural gas); USDA WASDE 12:00 ET on the release date listed by USDA ESMIS. **PIT key: filter `available_at <= t` (null = unknown publication time: apply the table's fallback rule, never a scrape time).** |
| `value` | f64 | - | yes | The observation (units in the series meta; see macro_series_meta.unit). |
| `unit` | str | - | yes | Unit of value (percent, index, usd_bn, vnd_bn, ...). Table note: Canonical physical unit: thousand_barrels / thousand_barrels_per_day / bcf / percent / million_bushels. |
| `raw_unit` | str | - | yes (may be all null) | Original unit or scale reported in the source document before normalization (e.g. usd_million, ty_vnd, percent). |
| `unit_multiplier` | f64 | - | yes (may be all null) | Multiplicative factor applied to convert the raw reported number into the column's canonical unit (normalized = raw * unit_multiplier). |
| `agency` | str | - | yes | Issuing statistical agency or authority (BLS, BEA, Eurostat, EIA ...). |
| `source` | str | - | yes | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `source_url` | str | - | yes (may be all null) | URL of the page/document the row was extracted from. |
| `doc_hash` | str | - | yes (may be all null) | SHA-256 hex digest of the raw HTML/PDF/XLSX artifact cached under ~/.cache/equitysi-dh/raw/<source>/<doc_hash>.<ext>. |
| `extraction_method` | str | - | yes | How the row was extracted: api / html_parser / xlsx_parser / agent_html / agent_browser (JS-rendered public page via agent-browser) / pdf_parser (PDF text layer, pypdf fallback) / anymd_pdf (Tesseract OSD upright 300 DPI pages + anymd Markdown) / agent_pdf_vision (anymd Markdown cross-checked against a vision reading of the page images with dh pdf-check; agent_pdf is its legacy name). Allowed values: catalog/normalization.yaml provenance.extraction_methods. |
| `extractor_version` | str | - | yes | Identifier and version of the extractor or parser (e.g. data-harness/0.1). |

**Caveats**
- Join strictly on `available_at` (Wednesday/Thursday 10:30 ET release instant), NOT on `period_end` (the preceding Friday).
- WASDE rows are vintages: each release restates the previous marketing years ('2024/25', '2025/26 Est.') and projects the current one; keep `available_at` in the join. Only the current-month projection column is stored (the previous month's column is that month's own release).
- WASDE is read from esmis.nal.usda.gov (USDA's official archive); usda.gov answers HTTP 403 to automated clients. OPEC MOMR downloads return HTTP 403 (WAF) and are not collected. Logged in DATA_QUALITY_LOG.md.

<a id="future_ohlcv_1d"></a>
### `future_ohlcv_1d` - Futures daily OHLCV (continuous contracts)

Front-month continuous futures: energy, metals, agriculture, equity-index and Treasury futures, plus VN30F1M.
`instruments.category` gives the sector (energy, precious_metals, industrial_metals, agriculture, softs, livestock, equity_index, rates).
Monthly benchmark prices since 1960 (crude, coal, natural gas, gold, ...) are in `macro_series` (`global.commodity.*`); trader positioning in `commodity_positioning_1w`.

| | |
|---|---|
| domain / path | `prices/future_ohlcv_1d` |
| partition | `market` |
| frequency | `1d` |
| grain (unique key) | `market, symbol, date` |
| refresh | live - `dh refresh future_ohlcv_1d` |
| sources | `yahoo` (aggregator), `vndirect` (aggregator) |
| see also | `instruments` |

**Look-ahead / point-in-time**

- time column: `date` (session_date)
- available: after settlement
- pit_safe: `yes`
- safe join: as of `date` after the close (`decision='close'`); trade the next session

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `symbol` | str | - | no (key) | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `date` | date | - | no (key) | Observation date: the local exchange session date for prices, the reference period end for macro series. **Time column of this table** (session_date). **PIT: known after the session/day of `date` closes.** |
| `open` | f64 | local currency | yes | Opening price. |
| `high` | f64 | local currency | yes | Session high. |
| `low` | f64 | local currency | yes | Session low. |
| `close` | f64 | local currency | yes | Closing price. Split-adjusted for Yahoo-sourced tables (not dividend-adjusted); vendor-adjusted for vn. |
| `adj_close` | f64 | local currency | yes | Close adjusted for splits AND dividends (total-return basis). Null where the vendor has no adjustment series. |
| `volume` | f64 | - | yes | Traded volume in shares/contracts/base units. Null if the vendor does not report it (FX, many indices). |

**Caveats**
- Continuous front-month series are NOT roll-adjusted: close-to-close returns include roll gaps.
- WTI (CL=F) is genuinely negative on 2020-04-20/21; do not drop those rows as errors.

**Checks** (`dh validate`)
- `ohlc_high_ge_low`: violation `high < low`, tolerated 0.002
<!-- dh:generated:end -->
