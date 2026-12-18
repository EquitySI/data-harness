# Indices, ETFs, factors

## Tables
| table | content |
|---|---|
| `index_ohlcv_1d` | ~100 benchmarks in 37 markets: equity indices, `^VIX ^VVIX ^VIX3M ^VXN ^OVX ^GVZ ^SKEW ^MOVE` (asset_class `volatility`), `^IRX ^FVX ^TNX ^TYX` (`rate`, close = yield %), `DX-Y.NYB`, VN indices (VNINDEX, VN30, VN100, HNX, UPCOM, 12 sector indices) |
| `etf_ohlcv_1d` | ~170 ETFs (US-listed incl. commodity, miners, sector, country, factor, bond; plus Vietnamese ETFs) + Vietnamese ETFs; group with `instruments.category` (`country_jp`, `gics_sector`, `factor_momentum`, `credit_hy`, `bond_treasury_long`, `commodity_gold`, `volatility`, `crypto`, ...) |
| `index_membership` | constituent snapshots (see [point-in-time](../point-in-time.md)) |
| `index_valuation_1d` | VN-Index P/E (snapshot source) |
| `factor_returns_1d` | Fama-French 5 + momentum, markets `us developed europe japan asia_pacific_ex_japan`; value = percent/day |

## Find things
```bash
dh find volatility index      ;  dh find "country etf japan"   ;  dh sql "select category, count(*) from instruments where asset_class='etf' group by 1 order by 2 desc"
```

## Recipes
```python
import data_harness as dh, polars as pl
# risk regime: VIX level and term structure
vix = dh.load("index_ohlcv_1d", market="us", symbols=["^VIX","^VIX3M"]).pivot(on="symbol", index="date", values="close").with_columns((pl.col("^VIX3M")/pl.col("^VIX")).alias("vix_term"))

# country rotation panel: 20 country ETFs, total return
c = dh.load("instruments", asset_class="etf").filter(pl.col("category").str.starts_with("country_"))["symbol"].to_list()
rets = (dh.scan("etf_ohlcv_1d", market="us", symbols=c, start="2012-01-01").select("symbol","date","adj_close").sort("symbol","date")
          .with_columns((pl.col("adj_close")/pl.col("adj_close").shift(1).over("symbol")-1).alias("r")).collect())

# factor attribution of an ETF/strategy: regress excess returns on FF5+MOM (percent -> divide by 100 for decimals)
f = dh.load("factor_returns_1d", market="us").pivot(on="factor", index="date", values="value")
```
`factor_returns_1d.value` is percent: `ret_excess = 100*r - rf`.

## Caveats
- Indices are price indices (no dividends) unless the name says total return; ETF `adj_close` is the tradable total return.
- `^VIX`-family and rate indices have no meaningful volume; yields in `^TNX` are percent (4.25 = 4.25%, Yahoo no longer scales by 10).
- Index levels are not tradable; hedge with `etf_ohlcv_1d` or `future_ohlcv_1d` (ES=F, NQ=F...), mind roll gaps.
- Constituents for non-vn indices are **current**: survivorship. VN has dated basket history.
- Fama-French factors are revised ex-post and published with a lag (about a month): use for attribution, not live signals. `dh validate` allows a 75-day staleness for them.
- Time zones: Asian indices close before European and US ones the same `date`; align with a one-day shift for the later market.

<!-- dh:generated:start -->
## Tables (generated)

Generated from `catalog/` by `dh skills generate`. Types: str, f64, i64, i32, bool, date, datetime (UTC, ms, tz-naive). Full point-in-time matrix: [../point-in-time.md](../point-in-time.md#pit-matrix). Explore live: `dh describe <table>`, `dh sample <table>`.

| table | what | time column | PIT |
|---|---|---|---|
| [`options_summary_1d`](#options_summary_1d) | Daily options implied volatility term structure and put-call ratios | `date` | safe |
| [`etf_ohlcv_1d`](#etf_ohlcv_1d) | ETF daily OHLCV | `date` | safe |
| [`factor_returns_1d`](#factor_returns_1d) | Academic factor returns (Kenneth French library) | `date` | NOT SAFE |
| [`index_ohlcv_1d`](#index_ohlcv_1d) | Index daily OHLCV (equity, volatility and rate indices) | `date` | safe |
| [`index_valuation_1d`](#index_valuation_1d) | Index valuation multiples | `date` | safe |
| [`index_membership`](market-structure.md#index_membership) | Index membership snapshots | `effective_date` | safe |
| [`index_rebalance_events`](market-structure.md#index_rebalance_events) | Index rebalance and constituent change events | `effective_date` | safe |
| [`index_weights`](market-structure.md#index_weights) | Index constituents with weights (dated snapshots) | `effective_date` | safe |

Download / update: `dh update --domain indices-etf-factors` or `python scripts/update.py --domain indices-etf-factors` (`options_summary_1d`, `etf_ohlcv_1d`, `factor_returns_1d`, `index_ohlcv_1d`); `--full` rebuilds history.

Also relevant here (documented in full in their own domain file):

- [`index_membership`](market-structure.md#index_membership) - Index membership snapshots. safe: as-of on `effective_date`, usable from `max(effective_date, available_at)`. **LOOK-AHEAD**: `available_at` can be null or estimated: fallback rule `available_at; null -> assume effective_date`; never substitute a scrape time.
- [`index_rebalance_events`](market-structure.md#index_rebalance_events) - Index rebalance and constituent change events. safe: as-of on `effective_date`, usable from `max(effective_date, available_at)`. **LOOK-AHEAD**: `available_at` can be null or estimated: fallback rule `available_at when published before effective_date; else effective_date`; never substitute a scrape time.
- [`index_weights`](market-structure.md#index_weights) - Index constituents with weights (dated snapshots). safe: as-of on `effective_date`, usable from `max(effective_date, available_at)`. **LOOK-AHEAD**: Dated snapshots that start at your first refresh: join on `effective_date`; never backfill a past date with today's weights.

<a id="options_summary_1d"></a>
### `options_summary_1d` - Daily options implied volatility term structure and put-call ratios

Daily options and volatility market summary combining Cboe VIX term structure (VIX, VIX9D, VIX3M, VIX6M), Cboe
total/equity/index Put-Call Ratios and option volumes, Deribit BTC and ETH daily DVOL implied volatility indices,
and Vietnam VN30F1M front-month index futures volume/basis summary.

| | |
|---|---|
| domain / path | `flows/options_summary_1d` |
| partition | `market` |
| frequency | `1d` |
| grain (unique key) | `market, symbol, date` |
| refresh | live - `dh refresh options_summary_1d` |
| sources | `cboe` (institutional), `deribit` (institutional), `vndirect` (aggregator) |
| see also | `index_ohlcv_1d`, `future_ohlcv_1d`, `crypto_derivatives_1d` |

**Look-ahead / point-in-time**

- time column: `date` (observation_day)
- available: after daily close (UTC for crypto, local exchange close for us/vn)
- pit_safe: `yes`
- safe join: as of `date` after the close (`decision='close'`); trade the next session

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `symbol` | str | - | no (key) | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). Table note: us: VIX, VIX9D, VIX3M, VIX6M, CBOE_TOTAL, CBOE_EQUITY, CBOE_INDEX; crypto: BTC_DVOL, ETH_DVOL; vn: VN30F1M. |
| `date` | date | - | no (key) | Observation date: the local exchange session date for prices, the reference period end for macro series. **Time column of this table** (observation_day). **PIT: known after the session/day of `date` closes.** |
| `iv_open` | f64 | percent | yes (may be all null) | Daily opening implied volatility index level. |
| `iv_high` | f64 | percent | yes (may be all null) | Daily high implied volatility index level. |
| `iv_low` | f64 | percent | yes (may be all null) | Daily low implied volatility index level. |
| `iv_close` | f64 | percent | yes (may be all null) | Daily closing implied volatility index level. Table note: Daily closing implied volatility level in percent (e.g. 18.5 = 18.5% annualized IV). |
| `put_volume` | f64 | - | yes (may be all null) | Daily put option contract volume. |
| `call_volume` | f64 | - | yes (may be all null) | Daily call option contract volume. |
| `total_volume` | f64 | shares | yes (may be all null) | Total reported share volume paired with short_volume. |
| `put_call_ratio` | f64 | ratio | yes (may be all null) | Put contract volume divided by call contract volume. |
| `open_interest` | f64 | - | yes (may be all null) | Open interest (contracts). |
| `basis_pct` | f64 | percent | yes (may be all null) | Futures/perpetual basis relative to spot or index in percent. |
| `source` | str | - | yes | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `source_url` | str | - | yes (may be all null) | URL of the page/document the row was extracted from. |
| `extraction_method` | str | - | yes | How the row was extracted: api / html_parser / xlsx_parser / agent_html / agent_browser (JS-rendered public page via agent-browser) / pdf_parser (PDF text layer, pypdf fallback) / anymd_pdf (Tesseract OSD upright 300 DPI pages + anymd Markdown) / agent_pdf_vision (anymd Markdown cross-checked against a vision reading of the page images with dh pdf-check; agent_pdf is its legacy name). Allowed values: catalog/normalization.yaml provenance.extraction_methods. |
| `extractor_version` | str | - | yes | Identifier and version of the extractor or parser (e.g. data-harness/0.1). |

**Caveats**
- Cboe historical PCR CSVs cover exchange-reported volume and put/call ratios; VIX term structure rows carry `iv_*` with null `put_call_ratio`, while PCR rows carry `put_volume`, `call_volume`, `total_volume`, `put_call_ratio`.
- Direct HNX derivatives HTML failed TLS handshake from the build host; Vietnam VN30F1M summary uses VNDirect daily bars paired with VN30 spot close to compute exact basis_pct.

**Checks** (`dh validate`)
- `non_negative_iv_and_pcr`: violation `iv_close < 0 OR put_call_ratio < 0`, tolerated 0.0

<a id="etf_ohlcv_1d"></a>
### `etf_ohlcv_1d` - ETF daily OHLCV

Daily bars of exchange-traded funds: asset-class, regional/country, sector (GICS SPDRs), factor/smart-beta, credit/bond,
commodity and Vietnamese-listed ETFs. Use `instruments.category` to group them.

| | |
|---|---|
| domain / path | `prices/etf_ohlcv_1d` |
| partition | `market` |
| frequency | `1d` |
| grain (unique key) | `market, symbol, date` |
| refresh | live - `dh refresh etf_ohlcv_1d` |
| sources | `yahoo` (aggregator), `vndirect` (aggregator) |
| see also | `instruments`, `factor_returns_1d` |

**Look-ahead / point-in-time**

- time column: `date` (session_date)
- available: after the local session close
- pit_safe: `yes`
- safe join: as of `date` after the close (`decision='close'`); trade the next session
- **LOOK-AHEAD WARNING**: The ETF list is today's (closed ETFs are absent). `adj_close` embeds later distributions: use it for returns only.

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
- Use adj_close for returns of distributing ETFs (bond/credit ETFs pay monthly dividends).
- ETFs launched recently have short histories; check date range per symbol.

**Checks** (`dh validate`)
- `ohlc_high_ge_low`: violation `high < low`, tolerated 0.002

<a id="factor_returns_1d"></a>
### `factor_returns_1d` - Academic factor returns (Kenneth French library)

Daily Fama-French 5 factors + momentum for several regions. `factor` in mkt_rf, smb, hml, rmw, cma, mom, rf.
Values are returns in PERCENT per day. market = us | developed | europe | japan | asia_pacific_ex_japan (region key).

| | |
|---|---|
| domain / path | `prices/factor_returns_1d` |
| partition | `market` |
| frequency | `1d` |
| grain (unique key) | `market, factor, date` |
| refresh | live - `dh refresh factor_returns_1d` |
| sources | `ken_french` (institutional) |
| see also | `etf_ohlcv_1d` |

**Look-ahead / point-in-time**

- time column: `date` (session_date)
- available: published with a lag of weeks to months; use available_at-less data only for ex-post research, lag >= 1 month for live use
- pit_safe: `NO`
- safe join: as of `date` with lag: published with a lag of weeks to months; use available_at-less data only for ex-post research, lag >= 1 month for live use
- **LOOK-AHEAD WARNING**: Not point-in-time safe (published with a lag of weeks to months; use available_at-less data only for ex-post research, lag >= 1 month for live use).
- **LOOK-AHEAD WARNING**: Fama-French factors are revised ex-post and published with a lag of about a month: attribution only; lag >= 1 month for live use.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `factor` | str | - | no (key) | Factor code (mkt_rf, smb, hml, rmw, cma, mom, rf ...). |
| `date` | date | - | no (key) | Observation date: the local exchange session date for prices, the reference period end for macro series. **Time column of this table** (session_date). **PIT: known after the session/day of `date` closes.** |
| `value` | f64 | - | yes | The observation (units in the series meta; see macro_series_meta.unit). Table note: Percent return per day (1.0 = 1%). |

**Caveats**
- Factors are revised when the library is rebuilt (they are NOT point-in-time).
- Use for attribution / risk adjustment, not for live signals.

<a id="index_ohlcv_1d"></a>
### `index_ohlcv_1d` - Index daily OHLCV (equity, volatility and rate indices)

Daily bars of benchmark indices: equity indices (^GSPC, ^N225, VNINDEX, VN30, VN sector indices), volatility indices
(^VIX, ^VVIX, ^OVX, ^GVZ) and Treasury yield indices (^IRX, ^FVX, ^TNX, ^TYX; "close" is the yield in percent).
`instruments.asset_class` is 'index' or 'volatility' or 'rate' for them.

| | |
|---|---|
| domain / path | `prices/index_ohlcv_1d` |
| partition | `market` |
| frequency | `1d` |
| grain (unique key) | `market, symbol, date` |
| refresh | live - `dh refresh index_ohlcv_1d` |
| sources | `yahoo` (aggregator), `vndirect` (aggregator) |
| see also | `instruments`, `index_membership`, `index_valuation_1d` |

**Look-ahead / point-in-time**

- time column: `date` (session_date)
- available: after the local session close
- pit_safe: `yes`
- safe join: as of `date` after the close (`decision='close'`); trade the next session
- **LOOK-AHEAD WARNING**: Asian indices close before European and US ones on the same `date`: shift the later market by one day before same-day signals.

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
- Price indices, not total-return (except where the instrument name says TR). Volume is often 0/null for Yahoo indices.
- Index levels are not tradable; use etf_ohlcv_1d / future_ohlcv_1d for tradable proxies.

**Checks** (`dh validate`)
- `ohlc_high_ge_low`: violation `high < low`, tolerated 0.002

<a id="index_valuation_1d"></a>
### `index_valuation_1d` - Index valuation multiples

Daily valuation multiples of an index (P/E now; P/B when a source provides it). Currently the VN-Index P/E series.

| | |
|---|---|
| domain / path | `prices/index_valuation_1d` |
| partition | `market` |
| frequency | `1d` |
| grain (unique key) | `market, symbol, date` |
| refresh | snapshot - snapshot table: no live source yet; kept as published |
| sources | `widata_snapshot` (aggregator) |
| see also | `index_ohlcv_1d` |

**Look-ahead / point-in-time**

- time column: `date` (session_date)
- available: after the session close
- pit_safe: `yes`
- safe join: as of `date` after the close (`decision='close'`); trade the next session
- **LOOK-AHEAD WARNING**: Snapshot source, not refreshed: no new rows after the migration date.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `symbol` | str | - | no (key) | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `date` | date | - | no (key) | Observation date: the local exchange session date for prices, the reference period end for macro series. **Time column of this table** (session_date). **PIT: known after the session/day of `date` closes.** |
| `pe` | f64 | - | yes | Price / earnings ratio of the index. |
| `pb` | f64 | - | yes (may be all null) | Price / book ratio of the index. |

**Caveats**
- Trailing P/E uses earnings as known to the vendor on that date, but the exact vintage is not documented: treat as approximately PIT.
<!-- dh:generated:end -->
