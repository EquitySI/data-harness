# Tables of `macro`

Generated from `catalog/` by `dh skills generate`. Types: str, f64, i64, i32, bool, date, datetime (UTC, ms, tz-naive).
Explore live: `dh describe <table>`, `dh sample <table>`, `dh sql "select ..."`.

| table | what |
|---|---|
| [`central_bank_comms`](#central_bank_comms) | Central-bank communications (full text) |
| [`policy_rate_decisions`](#policy_rate_decisions) | Central-bank policy rate decisions |
| [`commodity_positioning_1w`](#commodity_positioning_1w) | Commodity futures positioning by trader class (CFTC Disaggregated Futures-Only) |
| [`positioning_1w`](#positioning_1w) | Futures positioning by trader class (CFTC Traders in Financial Futures) |
| [`macro_series`](#macro_series) | Macro and cross-sectional time series (long format) |
| [`macro_series_meta`](#macro_series_meta) | Macro series dictionary |
| [`yield_curve_1d`](#yield_curve_1d) | Government yield curves (long) |

## `central_bank_comms` - Central-bank communications (full text)

FOMC statements, minutes, speeches and testimony of the Federal Reserve with the full text and the UTC release time.

- **domain / path**: `events/central_bank_comms`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, bank, url`
- **time**: column `available_at` (publication); available: available_at; point-in-time safe: True
- **refresh**: live - `dh refresh central_bank_comms`
- **sources**: `federalreserve.gov`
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

## `policy_rate_decisions` - Central-bank policy rate decisions

One row per policy decision with the exact announcement instant (UTC), effective date, and the rate before/after. Currently Fed FOMC.

- **domain / path**: `events/policy_rate_decisions`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, bank, meeting_date`
- **time**: column `meeting_date` (event); available: available_at (official release instant, UTC); point-in-time safe: True
- **refresh**: derived - `dh refresh policy_rate_decisions (needs central_bank_comms and macro_series)`
- **sources**: `federalreserve.gov`, `fred`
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

Daily par yield curves by tenor. Currently the official US Treasury nominal (treasury_par) and real (treasury_real) curves.

- **domain / path**: `macro/yield_curve_1d`  (partition `market`, frequency `1d`)
- **grain** (unique key): `market, curve, tenor, date`
- **time**: column `date` (observation_day); available: published after 15:30 America/New_York of the same day (use next session); point-in-time safe: True
- **refresh**: live - `dh refresh yield_curve_1d`
- **sources**: `treasury`
- **see also**: `macro_series`, `index_ohlcv_1d`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `curve` | str |  | Yield curve id (treasury_par, treasury_real ...). |
| `tenor` | str |  | Curve tenor (1M, 3M, 2Y, 10Y ...). |
| `date` | date |  | Observation date: the local exchange session date for prices, the reference period end for macro series. |
| `yield_pct` | f64 | percent | Yield in percent. |

**Caveats**
- Tenors started at different dates (2M in 2018, 20Y gap 1987-1993). Check per tenor.
- Par yields, not zero-coupon.
