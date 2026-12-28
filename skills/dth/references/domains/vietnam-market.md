# Vietnam market

## What is in the lake
| table (market=vn) | content |
|---|---|
| `equity_ohlcv_1d` | every ticker ever served by VNDirect on HOSE / HNX / UPCOM (~1,900 incl. delisted), up to 2000 |
| `index_ohlcv_1d` | VNINDEX, VN30, VN100, VNMIDCAP, HNX, HNX30, UPCOM, 12 ICB sector indices (VNCOND, VNCONS, VNENE, VNFIN, VNHEAL, VNIND, VNIT, VNMAT, VNREAL, VNUTI, ...) |
| `etf_ohlcv_1d` | 14 VN ETFs (E1VFVN30, FUEVFVND, ...) + `VNM` (NYSE Arca, market=us) and `00885` (TWSE, market=tw) |
| `future_ohlcv_1d` | VN30F1M (front-month VN30 futures) |
| `instruments`, `classification` (ICB L1-L4), `classification_nodes` | master data; `status` listed/delisted; `exchange` HOSE/HNX/UPCOM |
| `index_membership`, `free_float` | basket history and free-float / capping / index shares per index review |
| `foreign_flow_1d`, `order_flow_1d` | foreign buy/sell value+volume+room; bid/offer order statistics |
| `ownership_holders`, `ownership_subsidiaries`, `ownership_network_*`, `capital_events` | shareholders, subsidiaries/associates/auditors, graph (snapshot), issuance/rights/bonus events |
| `fundamental_facts`, `fundamental_ratios`, `fundamental_concepts` | statements (since 2016), daily valuation ratios, line-item dictionary |
| `macro_series` (`vn.*`) | SBV policy rates, interbank, FX (central/commercial/free market), gold, 1y/10y gov-bond, CPI, PMI, IIP, retail, exports, FDI; World Bank annual |
| `index_valuation_1d` | VN-Index P/E |

## Units and conventions (the easy way to be 1000x wrong)
- **Prices are in thousand VND**: VCB 56.8 = 56,800 VND. Traded value = `close * volume * 1000` VND. Turnover filters must use that.
- Prices are vendor-adjusted for corporate actions (no separate `adj_close`); there is no dividend-only view. Ex-date gaps of dividends/bonus shares are already smoothed.
- Foreign flows (`buy_val`, ...) and fundamentals are in VND (not thousands). `room_pct = current_room / total_room * 100`.
- Daily price limits (approx.): +/-7% HOSE, +/-10% HNX, +/-15% UPCOM; limit-up/down hits censor returns - check `abs(ret)` near the limit before treating a return as free-moving.
- Sessions are absent on weekends/holidays (Tet = 7-9 missing weekdays). Do not forward-fill returns across them.

## Free float, capping, index shares - mine with `effective_date`
`free_float` = the exchange's periodic index-review notices: for each `(index, effective_date)` the full list of members with
`free_float_factor`, `capping_factor`, `index_shares`.
```python
import dth, polars as pl
ff = dth.load("free_float", market="vn")
panel = dth.load("equity_ohlcv_1d", market="vn", symbols=ff.filter(pl.col("index")=="VN30")["symbol"].unique().to_list(), start="2021-01-01") \
          .select("symbol","date","close").sort("symbol","date") \
          .with_columns(pl.col("close").shift(1).over("symbol").alias("p_prev"), (pl.col("close")/pl.col("close").shift(1).over("symbol")-1).alias("r"))
w = dth.free_float_asof(panel, ff, index="VN30", mode="applied").drop_nulls("free_float_factor")
w = w.with_columns((pl.col("p_prev")*pl.col("index_shares")*pl.col("free_float_factor")*pl.col("capping_factor")).alias("cap")) \
     .with_columns((pl.col("cap")/pl.col("cap").sum().over("date")).alias("weight"))          # replicates the index weights day by day
```
Test in this repo (`tests/test_vn_free_float.py`): VN30 returns replicated this way match the published VN30 index (correlation 0.994, ~10 bp mean absolute daily gap; the remainder is price adjustment and index-share changes between reviews).

Rules (each one was a bug in the legacy lake):
1. **Join on `effective_date`.** The legacy `time` column was the announcement time, or - for 22% of rows - the scrape time (2026-10-12): joining on it put 2018 facts in 2026. It no longer exists.
2. `available_at` = notice publication (about 14 days before effective). Null = archived document, publication unknown -> assume `effective_date`.
3. 2% of notices were published **after** the effective date (up to 91 days): the factor cannot be used before publication. `free_float_asof(mode="applied")` handles it; do not hand-roll.
4. The factor depends on the **index**: VN30, VN100, VNX50, VNALLSHARE, VNMIDCAP, VNSMALLCAP, VNSI, HNX30, HNXLARGECAP, HNXMIDSMALLCAP, UPXLARGE/MEDIUM/SMALL ... choose one.
5. A snapshot is the complete member list on that date. A stock absent from the snapshot in force is not a member (the helper returns nulls).
6. `capping_factor`/`index_shares` are null for some non-VN30 indices (older documents): weights for those indices are free-float only.
7. Reviews are semi-annual for VN30 (effective first Monday of Feb/Aug) with extra quarterly changes; see `dth sql "select distinct effective_date from free_float where index='VN30' order by 1"`.

Index changes ahead of effective date (front-running the review): `mode="known"` gives the snapshot announced but not yet in force; build the event as `effective_date` of the new snapshot and measure returns from `available_at`.

## Index baskets
`index_membership` (market=vn): constituent snapshots from exchange notices with `available_at` (true announcement) and `quality`
(`count_checked` = member count verified; `variable_count_unverified_completeness`, `derived_membership_requires_complete_prior_state` = lower confidence).

## Foreign flow and room
```python
f = dth.load("foreign_flow_1d", market="vn", symbols="VHM", start="2023-01-01")      # net_val > 0 = foreigners net buy (VND)
f = f.with_columns((pl.col("net_val")/ (pl.col("buy_val")+pl.col("sell_val"))).alias("fnet_ratio"))
```
Room near 0 = foreigners cannot buy more (premium on foreign-limit stocks); `room_pct` is the remaining share of the foreign ownership limit.
Known after the close of the session (use shifted by one day if you trade the same close).

## Order flow
`order_flow_1d.order_imbalance = (bid_vol - offer_vol)/(bid_vol+offer_vol)` in [-1, 1]. Counts and volumes are for the whole session (daily statistic), not the open book.

## Ownership, subsidiaries, network
`ownership_holders` (major shareholders with `effective_date`), `ownership_subsidiaries` (subsidiaries/associates/auditors/parent), `ownership_network_edges/nodes`
(derived **snapshot**, PageRank and degree). Unknown ownership is null (the legacy builder invented 50%/1%). The graph is not point-in-time: use it for the present cross-section only.
`capital_events`: rights, bonus shares, issuance with `available_at` (disclosure date), `effective_date`, `actual_date`; future-dated planned events exist (filter `actual_date IS NOT NULL` for executed).

## Fundamentals
`fundamental_facts` (basis `QUARTER`/`ANNUAL`; `available_at` from vendor createdDate, median 30 days after period end; null -> rule 45/90 days). Bank/securities/insurance use different item codes than non-financials.
Valuation ratios (`PRICE_TO_EARNINGS`, `PRICE_TO_BOOK`, `MARKETCAP`, ...) are daily in `fundamental_ratios`. Details: [fundamentals](fundamentals.md).

## Survivorship
Delisted tickers are in `instruments` (`status='delisted'`, ~450) and their prices are included where the vendor serves them. Membership snapshots are real history. Still check
`dth describe equity_ohlcv_1d` for symbols per year before concluding anything about the size of the universe.

<!-- dth:generated:start -->
## Tables (generated)

Generated from `catalog/` by `dth skills generate`. Types: str, f64, i64, i32, bool, date, datetime (UTC, ms, tz-naive). Full point-in-time matrix: [../point-in-time.md](../point-in-time.md#pit-matrix). Explore live: `dth describe <table>`, `dth sample <table>`.

| table | what | time column | PIT |
|---|---|---|---|
| [`capital_events`](#capital_events) | Capital events (rights, bonus shares, issuance, charter capital) | `effective_date` | safe |
| [`foreign_flow_1d`](#foreign_flow_1d) | Foreign investor trading flow (daily) | `date` | safe |
| [`order_flow_1d`](#order_flow_1d) | Order book supply/demand statistics (daily) | `date` | safe |
| [`fundamental_facts`](fundamentals.md#fundamental_facts) | Financial statement facts (long format) | `period_end` | partial |
| [`fundamental_ratios`](fundamentals.md#fundamental_ratios) | Vendor-computed fundamental ratios | `date` | partial |
| [`macro_series`](macro.md#macro_series) | Macro and cross-sectional time series (long format) | `date` | partial |
| [`equity_ohlcv_1d`](equities.md#equity_ohlcv_1d) | Equity daily OHLCV | `date` | safe |
| [`future_ohlcv_1d`](commodities.md#future_ohlcv_1d) | Futures daily OHLCV (continuous contracts) | `date` | safe |
| [`index_ohlcv_1d`](indices-etf-factors.md#index_ohlcv_1d) | Index daily OHLCV (equity, volatility and rate indices) | `date` | safe |
| [`index_valuation_1d`](indices-etf-factors.md#index_valuation_1d) | Index valuation multiples | `date` | safe |
| [`classification`](market-structure.md#classification) | Instrument classification (multi-level) | `-` | NOT SAFE |
| [`classification_nodes`](equities.md#classification_nodes) | Classification taxonomy nodes | `-` | static |
| [`index_membership`](market-structure.md#index_membership) | Index membership snapshots | `effective_date` | safe |
| [`free_float`](#free_float) | Index free-float and capping factors (point-in-time) | `effective_date` | safe |
| [`ownership_holders`](#ownership_holders) | Major shareholders over time | `effective_date` | partial |
| [`ownership_network_edges`](#ownership_network_edges) | Corporate ownership network - edges (derived snapshot) | `effective_date` | NOT SAFE |
| [`ownership_network_nodes`](#ownership_network_nodes) | Corporate ownership network - nodes (derived snapshot) | `-` | NOT SAFE |
| [`ownership_subsidiaries`](#ownership_subsidiaries) | Subsidiaries, associates, affiliates, auditors | `effective_date` | partial |

Download / update: `dth update --domain vietnam-market` or `python scripts/update.py --domain vietnam-market` (`capital_events`, `foreign_flow_1d`, `order_flow_1d`, `ownership_holders`, `ownership_network_edges`, `ownership_subsidiaries`); `--full` rebuilds history.

Also relevant here (documented in full in their own domain file):

- [`fundamental_facts`](fundamentals.md#fundamental_facts) - Financial statement facts (long format). partial: `dth.fundamentals_asof(panel, facts, concepts=[...], basis=...)`. **LOOK-AHEAD**: Only partly point-in-time safe: us yes; vn only with the lag rule. Availability rule: available_at when present, else period_end + lag (quarter 45d, year 90d).
- [`fundamental_ratios`](fundamentals.md#fundamental_ratios) - Vendor-computed fundamental ratios. partial: as of `date` with lag: date (vendor computed it that day). **LOOK-AHEAD**: Only partly point-in-time safe: yes for date >= the filing; the vendor may recompute history. Availability rule: date (vendor computed it that day).
- [`macro_series`](macro.md#macro_series) - Macro and cross-sectional time series (long format). partial: `dth.asof_join(panel, t, right_available='available_at')` - never on `date`. **LOOK-AHEAD**: Only partly point-in-time safe: approximately: values are the latest revised vintage, not first release. Availability rule: available_at; see macro_series_meta.lag_days.
- [`equity_ohlcv_1d`](equities.md#equity_ohlcv_1d) - Equity daily OHLCV. safe: as of `date` after the close (`decision='close'`); trade the next session. **LOOK-AHEAD**: `adj_close` is adjusted with FUTURE dividends/splits: fine for returns, never for absolute price filters (use `close` for 'price > 5', limit hits).
- [`future_ohlcv_1d`](commodities.md#future_ohlcv_1d) - Futures daily OHLCV (continuous contracts). safe: as of `date` after the close (`decision='close'`); trade the next session
- [`index_ohlcv_1d`](indices-etf-factors.md#index_ohlcv_1d) - Index daily OHLCV (equity, volatility and rate indices). safe: as of `date` after the close (`decision='close'`); trade the next session. **LOOK-AHEAD**: Asian indices close before European and US ones on the same `date`: shift the later market by one day before same-day signals.
- [`index_valuation_1d`](indices-etf-factors.md#index_valuation_1d) - Index valuation multiples. safe: as of `date` after the close (`decision='close'`); trade the next session. **LOOK-AHEAD**: Snapshot source, not refreshed: no new rows after the migration date.
- [`classification`](market-structure.md#classification) - Instrument classification (multi-level). NOT SAFE: snapshot: use only from `the refresh day` on; never backfill earlier dates. **LOOK-AHEAD**: Snapshot table: not backtestable before its snapshot / first refresh; never backfill the past with it.
- [`classification_nodes`](equities.md#classification_nodes) - Classification taxonomy nodes. static: dimension: join on its keys; it describes the present. **LOOK-AHEAD**: Static code dictionary; describes today's scheme.
- [`index_membership`](market-structure.md#index_membership) - Index membership snapshots. safe: as-of on `effective_date`, usable from `max(effective_date, available_at)`. **LOOK-AHEAD**: `available_at` can be null or estimated: fallback rule `available_at; null -> assume effective_date`; never substitute a scrape time.

<a id="capital_events"></a>
### `capital_events` - Capital events (rights, bonus shares, issuance, charter capital)

Share issuance and charter-capital events of Vietnamese listed companies, with disclosure, effective, trading-start and actual execution dates.

| | |
|---|---|
| domain / path | `events/capital_events` |
| partition | `market` |
| frequency | `event` |
| grain (unique key) | `market, symbol, event_id` |
| refresh | live - `dth refresh capital_events` |
| sources | `vndirect` (aggregator) |
| see also | `corporate_actions`, `free_float` |

**Look-ahead / point-in-time**

- time column: `effective_date` (effective)
- available: available_at
- pit_safe: `yes`
- safe join: as-of on `effective_date`, usable from `max(effective_date, available_at)`
- **LOOK-AHEAD WARNING**: Future-dated PLANNED events exist: filter `actual_date IS NOT NULL` for executed events; `available_at` is the disclosure date.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `symbol` | str | - | no (key) | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `event_id` | str | - | no (key) | Source event id. |
| `event_type` | str | - | yes | Source event type code. |
| `type_desc` | str | - | yes | Human description of the event type (local language). |
| `note` | str | - | yes (may be all null) | Free-text note from the source. |
| `price` | f64 | vnd | yes (may be all null) | Issue/exercise price. |
| `ratio` | f64 | - | yes (may be all null) | Split ratio (new shares per old share) or issuance ratio. |
| `number_of_shares` | f64 | shares | yes (may be all null) | Number of shares involved. |
| `available_at` | datetime | - | yes | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. Table note: Disclosure date at 00:00 UTC (date precision only; the intraday time is not in the source). **PIT key: filter `available_at <= t` (null = unknown publication time: apply the table's fallback rule, never a scrape time).** |
| `effective_date` | date | - | yes (may be all null) | Date the fact takes effect (the as-of key for slowly changing facts such as free-float factors). **Time column of this table** (effective). **PIT: the fact applies from this day; usable only from `max(effective_date, available_at)`.** |
| `trading_start_date` | date | - | yes (may be all null) | First trading date after a corporate action. **First trading date after the action.** |
| `actual_date` | date | - | yes (may be all null) | Actual execution date of a corporate action. **Execution date of the action (null = not executed yet).** |

**Caveats**
- effective_date can be in the future (planned events) up to 2036; filter on actual_date IS NOT NULL for executed events.

<a id="foreign_flow_1d"></a>
### `foreign_flow_1d` - Foreign investor trading flow (daily)

Daily foreign buy/sell value and volume plus remaining foreign ownership room per stock (Vietnam 'GD NDTNN').

| | |
|---|---|
| domain / path | `flows/foreign_flow_1d` |
| partition | `market` |
| frequency | `1d` |
| grain (unique key) | `market, symbol, date` |
| refresh | live - `dth refresh foreign_flow_1d` |
| sources | `vndirect` (aggregator) |
| see also | `order_flow_1d`, `equity_ohlcv_1d` |

**Look-ahead / point-in-time**

- time column: `date` (session_date)
- available: after the session close
- pit_safe: `yes`
- safe join: as of `date` after the close (`decision='close'`); trade the next session
- **LOOK-AHEAD WARNING**: Known after the close of the session: shift by one day if you trade the same close.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `symbol` | str | - | no (key) | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `date` | date | - | no (key) | Observation date: the local exchange session date for prices, the reference period end for macro series. **Time column of this table** (session_date). **PIT: known after the session/day of `date` closes.** |
| `exchange` | str | - | yes | Exchange / board (HOSE, HNX, UPCOM, NASDAQ, NYSE, TSE ...). |
| `buy_val` | f64 | vnd | yes | Buy value. |
| `sell_val` | f64 | vnd | yes | Sell value. |
| `net_val` | f64 | vnd | yes | buy_val - sell_val. |
| `buy_vol` | f64 | shares | yes | Bought volume. |
| `sell_vol` | f64 | shares | yes | Sold volume. |
| `net_vol` | f64 | shares | yes | Net volume (buy - sell, or bid - offer for order flow). |
| `total_room` | f64 | shares | yes (may be all null) | Total foreign ownership room. |
| `current_room` | f64 | shares | yes (may be all null) | Remaining foreign room. |
| `room_pct` | f64 | percent | yes (may be all null) | current_room / total_room * 100. |

**Checks** (`dth validate`)
- `net_equals_buy_minus_sell`: violation `abs(net_val - (buy_val - sell_val)) > 1e-6 * greatest(abs(net_val), 1)`, tolerated 0.02

<a id="order_flow_1d"></a>
### `order_flow_1d` - Order book supply/demand statistics (daily)

Daily count and volume of bid vs offer orders ('cung cau') per stock, with the order imbalance.

| | |
|---|---|
| domain / path | `flows/order_flow_1d` |
| partition | `market` |
| frequency | `1d` |
| grain (unique key) | `market, symbol, date` |
| refresh | live - `dth refresh order_flow_1d` |
| sources | `vndirect` (aggregator) |
| see also | `foreign_flow_1d` |

**Look-ahead / point-in-time**

- time column: `date` (session_date)
- available: after the session close
- pit_safe: `yes`
- safe join: as of `date` after the close (`decision='close'`); trade the next session
- **LOOK-AHEAD WARNING**: Whole-session statistics, known after the close (not the open book): shift by one day for same-close trading.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `symbol` | str | - | no (key) | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `date` | date | - | no (key) | Observation date: the local exchange session date for prices, the reference period end for macro series. **Time column of this table** (session_date). **PIT: known after the session/day of `date` closes.** |
| `exchange` | str | - | yes | Exchange / board (HOSE, HNX, UPCOM, NASDAQ, NYSE, TSE ...). |
| `bid_order` | f64 | - | yes | Number of buy orders. |
| `bid_vol` | f64 | shares | yes | Total volume of buy orders. |
| `offer_order` | f64 | - | yes | Number of sell orders. |
| `offer_vol` | f64 | shares | yes | Total volume of sell orders. |
| `avg_bid_vol` | f64 | - | yes | Average volume per buy order. |
| `avg_offer_vol` | f64 | - | yes | Average volume per sell order. |
| `net_vol` | f64 | shares | yes | Net volume (buy - sell, or bid - offer for order flow). |
| `order_imbalance` | f64 | - | yes | (bid_vol - offer_vol) / (bid_vol + offer_vol) in [-1, 1]. |

**Checks** (`dth validate`)
- `imbalance_in_range`: violation `order_imbalance < -1 OR order_imbalance > 1`, tolerated 0.0

<a id="free_float"></a>
### `free_float` - Index free-float and capping factors (point-in-time)

Free-float factor, capping factor and index shares per (index, symbol) as published in the exchange's periodic index
review notices. KEY RULE: join on `effective_date` (the day the factor starts to apply). `available_at` is when the
notice was published (about 2 weeks earlier); it is null for rows rebuilt from archived documents, in which case assume
availability on `effective_date`. NEVER join on a retrieval/scrape time.

| | |
|---|---|
| domain / path | `structure/free_float` |
| partition | `market` |
| frequency | `event` |
| grain (unique key) | `market, index, symbol, effective_date` |
| refresh | snapshot - snapshot table: no live source in this repo (exchange notices are PDF/HTML announcements); kept as published |
| sources | `hnx_vsd_notices` (official) |
| see also | `index_membership`, `ownership_holders`, `capital_events` |

**Look-ahead / point-in-time**

- time column: `effective_date` (effective)
- available: available_at if not null else effective_date
- pit_safe: `yes`
- safe join: `dth.free_float_asof(panel, ff, index=..., mode='applied')`
- **LOOK-AHEAD WARNING**: `available_at` can be null or estimated: fallback rule `available_at if not null else effective_date`; never substitute a scrape time.
- **LOOK-AHEAD WARNING**: Join on `effective_date`, NEVER on a scrape/retrieval time (the legacy `time` column was the 2026-10-12 scrape time for 22% of rows; it is gone).
- **LOOK-AHEAD WARNING**: Usable only from `max(effective_date, available_at date)`: ~2% of notices (795) were published AFTER their effective date (up to 91 days). `dth.free_float_asof(mode='applied')` does this; do not hand-roll.
- **LOOK-AHEAD WARNING**: `available_at` is the notice publication (~14 days before effective); null = archived document -> assume `effective_date`. `mode='known'` = the factor announced but not yet in force (trade the announcement).
- **LOOK-AHEAD WARNING**: Key is `(index, symbol, effective_date)`: the factor depends on the index you replicate; a symbol missing from the snapshot in force is not a member.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `index` | str | - | no (key) | Index code the row belongs to (VN30, VNX50, HNX30 ...). |
| `symbol` | str | - | no (key) | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `effective_date` | date | - | no (key) | Date the fact takes effect (the as-of key for slowly changing facts such as free-float factors). Table note: As-of key: the factor applies from this date until the next effective_date of the same (index, symbol). **Time column of this table** (effective). **PIT: the fact applies from this day; usable only from `max(effective_date, available_at)`.** |
| `available_at` | datetime | - | yes (may be all null) | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. Table note: Notice publication instant; null for 'retrieval_only' rows (22% of the migrated data). **PIT key: filter `available_at <= t` (null = unknown publication time: apply the table's fallback rule, never a scrape time).** |
| `available_basis` | str | - | yes | How available_at was determined (exchange_publication, publication_date_end_of_ICT_day, verified_mirror_publication, disclosure_date, acceptance_time ...). |
| `free_float_factor` | f64 | ratio | yes | Free-float ratio in (0, 1]: share of outstanding shares counted by the index. |
| `capping_factor` | f64 | ratio | yes (may be all null) | Index capping factor in (0, 1]. |
| `index_shares` | i64 | shares | yes (may be all null) | Number of shares used by the index calculation. |
| `quality` | str | - | yes | Extraction quality label from the source pipeline. |
| `source_url` | str | - | yes (may be all null) | URL of the page/document the row was extracted from. |

**Caveats**
- About 2% of rows were published AFTER their effective_date (late notices, up to 91 days). dth.free_float_asof(mode='applied') therefore starts a factor at max(effective_date, publication date), never earlier.
- Duplicates in the legacy files (one row per source document) were collapsed: the earliest available_at wins.
- Index composition is time-varying: a symbol appears only for the indices it belonged to on that effective_date.
- Legacy `time` column was 'announced_at, else the 2026-10-12 retrieval time'. It is dropped here because joining on it puts old facts in the future.

**Checks** (`dth validate`)
- `factor_in_unit_interval`: violation `free_float_factor <= 0 OR free_float_factor > 1`, tolerated 0.0
- `announced_not_after_effective`: violation `available_at IS NOT NULL AND available_at::DATE > effective_date`, tolerated 0.03

<a id="ownership_holders"></a>
### `ownership_holders` - Major shareholders over time

Major shareholder disclosures (name, role, shares, ownership %) with the date each holding became effective.

| | |
|---|---|
| domain / path | `structure/ownership_holders` |
| partition | `market` |
| frequency | `event` |
| grain (unique key) | `market, symbol, holder_name, role, effective_date` |
| refresh | live - `dth refresh ownership_holders` |
| sources | `vndirect` (aggregator) |
| see also | `ownership_subsidiaries`, `ownership_network_edges` |

**Look-ahead / point-in-time**

- time column: `effective_date` (effective)
- available: no disclosure time in the source; assume effective_date + 2 trading days
- pit_safe: `approximately`
- safe join: as-of on `effective_date` + the stated lag (no disclosure time in the source; assume effective_date + 2 trading days)
- **LOOK-AHEAD WARNING**: Only partly point-in-time safe: approximately. Availability rule: no disclosure time in the source; assume effective_date + 2 trading days.
- **LOOK-AHEAD WARNING**: No disclosure time in the source: usable from `effective_date + 2 trading days` (approximate).

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `symbol` | str | - | no (key) | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `holder_name` | str | - | no (key) | Shareholder name. |
| `holder_type` | str | - | yes | PERSON / ORGANIZATION. |
| `role` | str | - | no (key) | Role of the holder (major shareholder, chairman ...), English. |
| `number_of_shares` | f64 | shares | yes | Number of shares involved. |
| `ownership_pct` | f64 | percent | yes | Ownership in percent of shares outstanding. |
| `group_pct` | f64 | percent | yes (may be all null) | Aggregate ownership of the holder's related group, percent. |
| `effective_date` | date | - | yes (may be all null) | Date the fact takes effect (the as-of key for slowly changing facts such as free-float factors). **Time column of this table** (effective). **PIT: the fact applies from this day; usable only from `max(effective_date, available_at)`.** |

**Caveats**
- Some rows carry sentinel dates (1900-01-01) in the vendor feed; they are set to null effective_date and flagged by validate.

<a id="ownership_network_edges"></a>
### `ownership_network_edges` - Corporate ownership network - edges (derived snapshot)

Directed edges built from ownership_holders + ownership_subsidiaries. Snapshot of CURRENT structure, not point-in-time.

| | |
|---|---|
| domain / path | `structure/ownership_network_edges` |
| partition | `market` |
| frequency | `snap` |
| grain (unique key) | `market, source_id, target_id, relationship_type` |
| refresh | derived - `dth refresh ownership_network_edges` |
| sources | `derived` (derived) |
| see also | `ownership_network_nodes` |

**Look-ahead / point-in-time**

- time column: `effective_date` (effective)
- available: snapshot
- pit_safe: `NO`
- safe join: as-of on `effective_date` + the stated lag (snapshot)
- **LOOK-AHEAD WARNING**: Not point-in-time safe (snapshot).
- **LOOK-AHEAD WARNING**: Derived SNAPSHOT graph, not point-in-time: present cross-section only.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `source_id` | str | - | no (key) | Edge source node id. |
| `source_name` | str | - | yes | Edge source node name. |
| `source_type` | str | - | yes | Edge source node type. |
| `target_id` | str | - | no (key) | Edge target node id. |
| `target_name` | str | - | yes | Edge target node name. |
| `target_type` | str | - | yes | Edge target node type. |
| `relationship_type` | str | - | no (key) | Edge relationship type. |
| `ownership_pct` | f64 | percent | yes | Ownership in percent of shares outstanding. |
| `capital_value_vnd` | f64 | vnd | yes (may be all null) | Capital value of the edge, VND. |
| `effective_date` | date | - | yes (may be all null) | Date the fact takes effect (the as-of key for slowly changing facts such as free-float factors). **Time column of this table** (effective). **PIT: the fact applies from this day; usable only from `max(effective_date, available_at)`.** |
| `weight` | f64 | - | yes | Edge weight (ownership fraction). |
| `is_directed` | bool | - | yes | Whether the edge is directed. |

**Caveats**
- Not PIT: use only for cross-sectional/graph features of the present, never in a historical backtest.

<a id="ownership_network_nodes"></a>
### `ownership_network_nodes` - Corporate ownership network - nodes (derived snapshot)

Nodes of the ownership graph with degree and PageRank centrality. Snapshot, not PIT.

| | |
|---|---|
| domain / path | `structure/ownership_network_nodes` |
| partition | `market` |
| frequency | `snap` |
| grain (unique key) | `market, node_id` |
| refresh | derived - `dth refresh ownership_network_edges` |
| sources | `derived` (derived) |
| see also | `ownership_network_edges` |

**Look-ahead / point-in-time**

- time column: `-` (snapshot)
- available: n/a (no time column)
- pit_safe: `n/a (no time column)`
- safe join: snapshot: use only from `the refresh day` on; never backfill earlier dates
- **LOOK-AHEAD WARNING**: Snapshot table: not backtestable before its snapshot / first refresh; never backfill the past with it.
- **LOOK-AHEAD WARNING**: Derived SNAPSHOT (PageRank, degree), not point-in-time: present cross-section only.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `node_id` | str | - | no (key) | Network node id. |
| `node_name` | str | - | yes | Network node name. |
| `node_type` | str | - | yes | LISTED_EQUITY / SUBSIDIARY / ASSOCIATE / AUDIT_FIRM / PERSON ... |
| `sector` | str | - | yes (may be all null) | Top-level sector in the scheme given by classification (GICS for US, ICB level-1 for vn, vendor otherwise). |
| `in_degree` | i64 | - | yes | Number of incoming edges. |
| `out_degree` | i64 | - | yes | Number of outgoing edges. |
| `total_degree` | i64 | - | yes | in_degree + out_degree. |
| `pagerank` | f64 | - | yes | PageRank centrality on the ownership graph. |

<a id="ownership_subsidiaries"></a>
### `ownership_subsidiaries` - Subsidiaries, associates, affiliates, auditors

Corporate relations of listed companies as disclosed in annual reports (subsidiary, associate, joint venture, auditor).

| | |
|---|---|
| domain / path | `structure/ownership_subsidiaries` |
| partition | `market` |
| frequency | `event` |
| grain (unique key) | `market, symbol, relation_type, relation_name, effective_date` |
| refresh | live - `dth refresh ownership_subsidiaries` |
| sources | `vndirect` (aggregator) |
| see also | `ownership_holders`, `ownership_network_edges` |

**Look-ahead / point-in-time**

- time column: `effective_date` (effective)
- available: no disclosure time; annual report season, assume effective_date + 90d
- pit_safe: `approximately`
- safe join: as-of on `effective_date` + the stated lag (no disclosure time; annual report season, assume effective_date + 90d)
- **LOOK-AHEAD WARNING**: Only partly point-in-time safe: approximately. Availability rule: no disclosure time; annual report season, assume effective_date + 90d.
- **LOOK-AHEAD WARNING**: No disclosure time: annual-report season, assume `effective_date + 90d` (approximate).

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `symbol` | str | - | no (key) | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `relation_type` | str | - | no (key) | SUBSIDIARY / ASSOCIATE / AFFILIATE / AUDITOR ... as given by the source. |
| `relation_name` | str | - | no (key) | Name of the related entity (English if available else local). |
| `relation_name_local` | str | - | yes (may be all null) | Name of the related entity in the local language. |
| `relation_id` | i64 | - | yes (may be all null) | Source id of the related entity. |
| `effective_date` | date | - | yes (may be all null) | Date the fact takes effect (the as-of key for slowly changing facts such as free-float factors). **Time column of this table** (effective). **PIT: the fact applies from this day; usable only from `max(effective_date, available_at)`.** |
| `fiscal_year` | i32 | - | yes (may be all null) | Fiscal year of the period. |
| `ownership_pct` | f64 | percent | yes (may be all null) | Ownership in percent of shares outstanding. |
| `investment_capital` | f64 | - | yes (may be all null) | Invested capital in the related entity. |
| `unit` | str | - | yes (may be all null) | Unit of value (percent, index, usd_bn, vnd_bn, ...). |
<!-- dth:generated:end -->
