# FX and crypto

## Tables
| table | content |
|---|---|
| `fx_ohlcv_1d` | ~49 pairs (G10, Asia, EM, crosses), `market=global`; `symbol=EURUSD=X` -> 1 EUR = close USD; `instruments.base/quote` |
| `crypto_ohlcv_1d` | Yahoo (`BTC-USD`, 20 majors, USD) + Binance spot (`BTCUSDT`, top-100 USDT pairs; has `quote_volume`, `trades`, `taker_buy_volume`); `market=crypto` |
| `crypto_funding_8h` | Binance USD-M perpetual funding rate every 8h |
| `crypto_derivatives_1d` | Binance, OKX, and Bybit daily open interest, notional OI, and long/short ratios |
| `options_summary_1d` | Deribit BTC & ETH daily DVOL implied volatility (plus US CBOE VIX term structure/PCR and VN30F1M basis) |

## Recipes
```python
import data_harness as dh, polars as pl
# convert JPY prices to USD: USDJPY=X close is JPY per USD
fx = dh.load("fx_ohlcv_1d", symbols="USDJPY=X").select("date", pl.col("close").alias("usdjpy"))
jp = dh.load("equity_ohlcv_1d", market="jp", symbols="7203.T", start="2020-01-01").join(fx, on="date", how="left").sort("date")
jp = jp.with_columns(pl.col("usdjpy").forward_fill(), (pl.col("close")/pl.col("usdjpy")).alias("close_usd"))   # ffill a Japanese-holiday FX gap only after the join

# carry proxy: rate differential from macro_series + FX return
# crowding: funding z-score, extreme positive = longs paying
fr = dh.load("crypto_funding_8h", symbols="BTCUSDT").with_columns(pl.col("funding_rate").rolling_mean(21).alias("fr_7d"))
```

## Caveats
- **FX**: Yahoo FX has no true close time; `close` can sit outside `[low, high]`. Use close-to-close daily moves only, never intraday logic.
- **Crypto**: 24/7. `date` is the UTC day, so a "Friday close" is 00:00 UTC Saturday; align with equity sessions by calendar date with care. Do not mix Yahoo `BTC-USD` and Binance `BTCUSDT` in one series. Only today's listed coins (survivorship; dead coins are absent).
- **Funding**: `available_at` is the settlement instant; a funding rate is known at settlement, trade after it.
- Futures, commodities and COT positioning moved to [commodities](commodities.md); FX positioning (CFTC financial futures) is `positioning_1w`.
- Series history differs; check coverage with `dh describe`.

<!-- dh:generated:start -->
## Tables (generated)

Generated from `catalog/` by `dh skills generate`. Types: str, f64, i64, i32, bool, date, datetime (UTC, ms, tz-naive). Full point-in-time matrix: [../point-in-time.md](../point-in-time.md#pit-matrix). Explore live: `dh describe <table>`, `dh sample <table>`.

| table | what | time column | PIT |
|---|---|---|---|
| [`crypto_derivatives_1d`](#crypto_derivatives_1d) | Daily crypto perpetual and futures open interest, basis, and positioning | `date` | safe |
| [`crypto_funding_8h`](#crypto_funding_8h) | Perpetual-swap funding rates (Binance USD-M) | `available_at` | safe |
| [`options_summary_1d`](indices-etf-factors.md#options_summary_1d) | Daily options implied volatility term structure and put-call ratios | `date` | safe |
| [`crypto_ohlcv_1d`](#crypto_ohlcv_1d) | Crypto daily OHLCV | `date` | safe |
| [`fx_ohlcv_1d`](#fx_ohlcv_1d) | FX daily rates | `date` | safe |

Download / update: `dh update --domain fx-crypto` or `python scripts/update.py --domain fx-crypto` (`crypto_derivatives_1d`, `crypto_funding_8h`, `crypto_ohlcv_1d`, `fx_ohlcv_1d`); `--full` rebuilds history.

Also relevant here (documented in full in their own domain file):

- [`options_summary_1d`](indices-etf-factors.md#options_summary_1d) - Daily options implied volatility term structure and put-call ratios. safe: as of `date` after the close (`decision='close'`); trade the next session

<a id="crypto_derivatives_1d"></a>
### `crypto_derivatives_1d` - Daily crypto perpetual and futures open interest, basis, and positioning

Daily cryptocurrency derivatives positioning across Binance USD-M futures (open interest, notional OI value, global
long/short account ratio, top-trader position ratio), OKX perpetual swaps (open interest), and Bybit linear
perpetuals (open interest and long/short ratio).

| | |
|---|---|
| domain / path | `flows/crypto_derivatives_1d` |
| partition | `market` |
| frequency | `1d` |
| grain (unique key) | `market, symbol, date` |
| refresh | live - `dh refresh crypto_derivatives_1d` |
| sources | `binance` (institutional), `okx` (institutional), `bybit` (institutional) |
| see also | `crypto_funding_8h`, `crypto_ohlcv_1d`, `options_summary_1d` |

**Look-ahead / point-in-time**

- time column: `date` (observation_day)
- available: UTC day close (00:00 UTC next day)
- pit_safe: `yes`
- safe join: as of `date` after the close (`decision='close'`); trade the next session

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `symbol` | str | - | no (key) | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). Table note: Venue-qualified or perpetual symbol (e.g. BTCUSDT, ETHUSDT for Binance; BTC-USDT-SWAP for OKX; BTCUSDT:BYBIT for Bybit). |
| `date` | date | - | no (key) | Observation date: the local exchange session date for prices, the reference period end for macro series. **Time column of this table** (observation_day). **PIT: known after the session/day of `date` closes.** |
| `open_interest` | f64 | - | yes (may be all null) | Open interest (contracts). Table note: Open interest in base asset units (BTC, ETH, SOL ...). |
| `open_interest_value` | f64 | currency | yes (may be all null) | Notional open interest value in quote currency (USD/USDT). Table note: Notional open interest value in USD/USDT. |
| `long_short_ratio` | f64 | ratio | yes (may be all null) | Ratio of long accounts/positions to short accounts/positions. |
| `top_trader_long_short_ratio` | f64 | ratio | yes (may be all null) | Ratio of top-trader long positions to short positions. |
| `basis_pct` | f64 | percent | yes (may be all null) | Futures/perpetual basis relative to spot or index in percent. |
| `currency` | str | - | yes (may be all null) | ISO-4217 currency the prices/values are quoted in. |
| `source` | str | - | yes | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `source_url` | str | - | yes (may be all null) | URL of the page/document the row was extracted from. |
| `extraction_method` | str | - | yes | How the row was extracted: api / html_parser / xlsx_parser / agent_html / agent_browser (JS-rendered public page via agent-browser) / pdf_parser (PDF text layer, pypdf fallback) / anymd_pdf (Tesseract OSD upright 300 DPI pages + anymd Markdown) / agent_pdf_vision (anymd Markdown cross-checked against a vision reading of the page images with dh pdf-check; agent_pdf is its legacy name). Allowed values: catalog/normalization.yaml provenance.extraction_methods. |
| `extractor_version` | str | - | yes | Identifier and version of the extractor or parser (e.g. data-harness/0.1). |

**Caveats**
- Binance public futures statistics endpoints retain rolling ~30-day history; incremental `dh update crypto_derivatives_1d` accumulates longer history over time.
- Per-exchange open interest uses venue-distinct symbols so Binance, OKX, and Bybit figures never collide on grain.

**Checks** (`dh validate`)
- `non_negative_oi`: violation `open_interest < 0 OR open_interest_value < 0`, tolerated 0.0

<a id="crypto_funding_8h"></a>
### `crypto_funding_8h` - Perpetual-swap funding rates (Binance USD-M)

Funding rate paid between longs and shorts of the Binance USD-M perpetual every 8 hours (00:00, 08:00, 16:00 UTC). A positioning/crowding indicator.

| | |
|---|---|
| domain / path | `flows/crypto_funding_8h` |
| partition | `market` |
| frequency | `8h` |
| grain (unique key) | `market, symbol, available_at` |
| refresh | live - `dh refresh crypto_funding_8h` |
| sources | `binance` (institutional) |
| see also | `crypto_ohlcv_1d` |

**Look-ahead / point-in-time**

- time column: `available_at` (publication)
- available: available_at
- pit_safe: `yes`
- safe join: `dh.asof_join(panel, t, right_available='available_at')`
- **LOOK-AHEAD WARNING**: A funding rate is known at its settlement instant (`available_at`): trade after it, never before.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `symbol` | str | - | no (key) | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `available_at` | datetime | - | no (key) | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. Table note: Funding settlement instant (UTC). The rate is known at that time (it is a function of the premium index of the preceding interval). **Time column of this table** (publication). **PIT key: filter `available_at <= t` (null = unknown publication time: apply the table's fallback rule, never a scrape time).** |
| `funding_rate` | f64 | ratio | yes | Perpetual-swap funding rate for the 8-hour interval (fraction, 0.0001 = 1 bp). |
| `mark_price` | f64 | - | yes (may be all null) | Perpetual mark price at funding time. |

**Checks** (`dh validate`)
- `funding_sane`: violation `abs(funding_rate) > 0.05`, tolerated 0.0

<a id="crypto_ohlcv_1d"></a>
### `crypto_ohlcv_1d` - Crypto daily OHLCV

Daily bars of crypto assets quoted in USD(T). Two sources: Yahoo (symbol BTC-USD, USD) and Binance spot
(symbol BTCUSDT, richer volume fields). Both appear in `instruments` with their `source`; do not mix them in one series.

| | |
|---|---|
| domain / path | `prices/crypto_ohlcv_1d` |
| partition | `market` |
| frequency | `1d` |
| grain (unique key) | `market, symbol, date` |
| refresh | live - `dh refresh crypto_ohlcv_1d` |
| sources | `yahoo` (aggregator), `binance` (institutional) |
| see also | `instruments` |

**Look-ahead / point-in-time**

- time column: `date` (session_date)
- available: after 00:00 UTC of date+1 (the daily bar covers date 00:00-24:00 UTC)
- pit_safe: `yes`
- safe join: as of `date` after the close (`decision='close'`); trade the next session
- **LOOK-AHEAD WARNING**: `date` is the UTC day (a 'Friday close' is 00:00 UTC Saturday). Only coins listed today (dead coins are absent: survivorship).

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
| `adj_close` | f64 | local currency | yes (may be all null) | Close adjusted for splits AND dividends (total-return basis). Null where the vendor has no adjustment series. |
| `volume` | f64 | - | yes | Traded volume in shares/contracts/base units. Null if the vendor does not report it (FX, many indices). |
| `quote_volume` | f64 | - | yes (may be all null) | Traded volume in quote currency (crypto). |
| `trades` | f64 | - | yes (may be all null) | Number of trades in the bar (crypto). |
| `taker_buy_volume` | f64 | - | yes (may be all null) | Base-asset volume bought by takers (aggressive buyers) in the bar (crypto). |

**Caveats**
- 24/7 market: date is the UTC day. Align to equity sessions by date with care (weekends exist).
- quote_volume/trades/taker_buy_volume exist only for Binance symbols.
- Survivorship: only coins that are listed today.

**Checks** (`dh validate`)
- `ohlc_high_ge_low`: violation `high < low`, tolerated 0.002

<a id="fx_ohlcv_1d"></a>
### `fx_ohlcv_1d` - FX daily rates

Daily spot FX rates (G10, Asia, EM and crosses). symbol like EURUSD=X means 1 EUR = close USD. Pair parts are in
`instruments.base` / `instruments.quote`. Always market='global'.

| | |
|---|---|
| domain / path | `prices/fx_ohlcv_1d` |
| partition | `market` |
| frequency | `1d` |
| grain (unique key) | `market, symbol, date` |
| refresh | live - `dh refresh fx_ohlcv_1d` |
| sources | `yahoo` (aggregator) |
| see also | `instruments` |

**Look-ahead / point-in-time**

- time column: `date` (session_date)
- available: end of the London/NY day (24h market; Yahoo day boundary ~ 00:00 London)
- pit_safe: `yes`
- safe join: as of `date` after the close (`decision='close'`); trade the next session
- **LOOK-AHEAD WARNING**: Yahoo FX has no true close time (`close` can sit outside [low, high]): close-to-close daily moves only, no intraday logic.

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
- Yahoo FX bars can have close outside [low, high]; volume is 0/null. Use close only for daily signals.
- Exact timestamp of 'close' is ambiguous across vendors; do not trade intraday on it.

**Checks** (`dh validate`)
- `positive_close`: violation `close <= 0`, tolerated 0.0
<!-- dh:generated:end -->
