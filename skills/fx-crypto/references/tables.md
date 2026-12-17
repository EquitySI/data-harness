# Tables of `fx-crypto`

Generated from `catalog/` by `dh skills generate`. Types: str, f64, i64, i32, bool, date, datetime (UTC, ms, tz-naive).
Explore live: `dh describe <table>`, `dh sample <table>`, `dh sql "select ..."`.

| table | what |
|---|---|
| [`crypto_derivatives_1d`](#crypto_derivatives_1d) | Daily crypto perpetual and futures open interest, basis, and positioning |
| [`crypto_funding_8h`](#crypto_funding_8h) | Perpetual-swap funding rates (Binance USD-M) |
| [`options_summary_1d`](#options_summary_1d) | Daily options implied volatility term structure and put-call ratios |
| [`crypto_ohlcv_1d`](#crypto_ohlcv_1d) | Crypto daily OHLCV |
| [`fx_ohlcv_1d`](#fx_ohlcv_1d) | FX daily rates |

## `crypto_derivatives_1d` - Daily crypto perpetual and futures open interest, basis, and positioning

Daily cryptocurrency derivatives positioning across Binance USD-M futures (open interest, notional OI value, global
long/short account ratio, top-trader position ratio), OKX perpetual swaps (open interest), and Bybit linear
perpetuals (open interest and long/short ratio).

- **domain / path**: `flows/crypto_derivatives_1d`  (partition `market`, frequency `1d`)
- **grain** (unique key): `market, symbol, date`
- **time**: column `date` (observation_day); available: UTC day close (00:00 UTC next day); point-in-time safe: True
- **refresh**: live - `dh refresh crypto_derivatives_1d`
- **sources**: `binance`, `okx`, `bybit`
- **see also**: `crypto_funding_8h`, `crypto_ohlcv_1d`, `options_summary_1d`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Venue-qualified or perpetual symbol (e.g. BTCUSDT, ETHUSDT for Binance; BTC-USDT-SWAP for OKX; BTCUSDT:BYBIT for Bybit). |
| `date` | date |  | Observation date: the local exchange session date for prices, the reference period end for macro series. |
| `open_interest` | f64 |  | Open interest in base asset units (BTC, ETH, SOL ...). |
| `open_interest_value` | f64 | currency | Notional open interest value in USD/USDT. |
| `long_short_ratio` | f64 | ratio | Ratio of long accounts/positions to short accounts/positions. |
| `top_trader_long_short_ratio` | f64 | ratio | Ratio of top-trader long positions to short positions. |
| `basis_pct` | f64 | percent | Futures/perpetual basis relative to spot or index in percent. |
| `currency` | str |  | ISO-4217 currency the prices/values are quoted in. |
| `source` | str |  | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `source_url` | str |  | URL of the page/document the row was extracted from. |
| `extraction_method` | str |  | How the row was extracted: api / html_parser / xlsx_parser / agent_html / agent_browser (JS-rendered public page via agent-browser) / pdf_parser (PDF text layer, pypdf fallback) / anymd_pdf (Tesseract OSD upright 300 DPI pages + anymd Markdown) / agent_pdf_vision (anymd Markdown cross-checked against a vision reading of the page images with dh pdf-check; agent_pdf is its legacy name). Allowed values: catalog/normalization.yaml provenance.extraction_methods. |
| `extractor_version` | str |  | Identifier and version of the extractor or parser (e.g. data-harness/0.1). |

**Caveats**
- Binance public futures statistics endpoints retain rolling ~30-day history; incremental `dh update crypto_derivatives_1d` accumulates longer history over time.
- Per-exchange open interest uses venue-distinct symbols so Binance, OKX, and Bybit figures never collide on grain.

**Checks** (`dh validate`): `non_negative_oi`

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
