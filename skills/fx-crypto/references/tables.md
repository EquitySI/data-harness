# Tables of `fx-crypto`

Generated from `catalog/` by `dh skills generate`. Types: str, f64, i64, i32, bool, date, datetime (UTC, ms, tz-naive).
Explore live: `dh describe <table>`, `dh sample <table>`, `dh sql "select ..."`.

| table | what |
|---|---|
| [`crypto_funding_8h`](#crypto_funding_8h) | Perpetual-swap funding rates (Binance USD-M) |
| [`crypto_ohlcv_1d`](#crypto_ohlcv_1d) | Crypto daily OHLCV |
| [`fx_ohlcv_1d`](#fx_ohlcv_1d) | FX daily rates |

## `crypto_funding_8h` - Perpetual-swap funding rates (Binance USD-M)

Funding rate paid between longs and shorts of the Binance USD-M perpetual every 8 hours (00:00, 08:00, 16:00 UTC). A positioning/crowding indicator.

- **domain / path**: `flows/crypto_funding_8h`  (partition `market`, frequency `8h`)
- **grain** (unique key): `market, symbol, available_at`
- **time**: column `available_at` (publication); available: available_at; point-in-time safe: True
- **refresh**: live - `dh refresh crypto_funding_8h`
- **sources**: `binance`
- **see also**: `crypto_ohlcv_1d`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `available_at` | datetime |  | Funding settlement instant (UTC). The rate is known at that time (it is a function of the premium index of the preceding interval). |
| `funding_rate` | f64 | ratio | Perpetual-swap funding rate for the 8-hour interval (fraction, 0.0001 = 1 bp). |
| `mark_price` | f64 |  | Perpetual mark price at funding time. |

**Checks** (`dh validate`): `funding_sane`

## `crypto_ohlcv_1d` - Crypto daily OHLCV

Daily bars of crypto assets quoted in USD(T). Two sources: Yahoo (symbol BTC-USD, USD) and Binance spot
(symbol BTCUSDT, richer volume fields). Both appear in `instruments` with their `source`; do not mix them in one series.

- **domain / path**: `prices/crypto_ohlcv_1d`  (partition `market`, frequency `1d`)
- **grain** (unique key): `market, symbol, date`
- **time**: column `date` (session_date); available: after 00:00 UTC of date+1 (the daily bar covers date 00:00-24:00 UTC); point-in-time safe: True
- **refresh**: live - `dh refresh crypto_ohlcv_1d`
- **sources**: `yahoo`, `binance`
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
| `quote_volume` | f64 |  | Traded volume in quote currency (crypto). |
| `trades` | f64 |  | Number of trades in the bar (crypto). |
| `taker_buy_volume` | f64 |  | Base-asset volume bought by takers (aggressive buyers) in the bar (crypto). |

**Caveats**
- 24/7 market: date is the UTC day. Align to equity sessions by date with care (weekends exist).
- quote_volume/trades/taker_buy_volume exist only for Binance symbols.
- Survivorship: only coins that are listed today.

**Checks** (`dh validate`): `ohlc_high_ge_low`

## `fx_ohlcv_1d` - FX daily rates

Daily spot FX rates (G10, Asia, EM and crosses). symbol like EURUSD=X means 1 EUR = close USD. Pair parts are in
`instruments.base` / `instruments.quote`. Always market='global'.

- **domain / path**: `prices/fx_ohlcv_1d`  (partition `market`, frequency `1d`)
- **grain** (unique key): `market, symbol, date`
- **time**: column `date` (session_date); available: end of the London/NY day (24h market; Yahoo day boundary ~ 00:00 London); point-in-time safe: True
- **refresh**: live - `dh refresh fx_ohlcv_1d`
- **sources**: `yahoo`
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
- Yahoo FX bars can have close outside [low, high]; volume is 0/null. Use close only for daily signals.
- Exact timestamp of 'close' is ambiguous across vendors; do not trade intraday on it.

**Checks** (`dh validate`): `positive_close`
