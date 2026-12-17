# Sources of `fx-crypto`

Generated from `catalog/sources.yaml`. `auth: key` sources are skipped unless the environment variable is set;
these variables (and `DH_SEC_CONTACT`) are the only configuration data-harness has.

## `binance` - Binance public market data

- **trust**: institutional
- **url**: https://api.binance.com
- **provides**: Spot daily klines (top-100 USDT pairs) and USD-M perpetual funding rates.
- **cadence**: daily / every 8 hours
- **terms**: Public endpoints; rate limited.
- **auth**: none
- **feeds**: `crypto_derivatives_1d`, `crypto_funding_8h`, `crypto_ohlcv_1d`

## `okx` - OKX Public Market Data API

- **trust**: institutional
- **url**: https://www.okx.com
- **provides**: Perpetual swap daily open interest and derivatives positioning statistics for major crypto assets.
- **cadence**: daily
- **terms**: Public endpoints; rate limited.
- **auth**: none
- **feeds**: `crypto_derivatives_1d`

## `bybit` - Bybit Public Market Data API

- **trust**: institutional
- **url**: https://api.bybit.com
- **provides**: Linear perpetual daily open interest and long/short account ratios for major crypto assets.
- **cadence**: daily
- **terms**: Public endpoints; rate limited.
- **auth**: none
- **feeds**: `crypto_derivatives_1d`

## `cboe` - Cboe Global Markets (Volatility Indices & Put/Call Ratios)

- **trust**: institutional
- **url**: https://www.cboe.com/us/indices/
- **provides**: Daily VIX, VIX9D, VIX3M, VIX6M historical volatility term structure and total/equity/index Put-Call Ratio CSVs.
- **cadence**: daily
- **terms**: Public historical index/volume CSVs for research use.
- **auth**: none
- **feeds**: `options_summary_1d`

## `deribit` - Deribit Public API (Crypto Implied Volatility DVOL)

- **trust**: institutional
- **url**: https://www.deribit.com
- **provides**: Daily BTC and ETH Deribit Volatility Index (DVOL) OHLC implied volatility series.
- **cadence**: daily
- **terms**: Public market data API; rate limited.
- **auth**: none
- **feeds**: `options_summary_1d`

## `vndirect` - VNDirect finfo / dchart / widata APIs

- **trust**: aggregator
- **url**: https://finfo-api.vndirect.com.vn
- **provides**: Vietnam stocks, indices, VN30F1M, financial statements with publication timestamps, ratios, foreign and order flow, shareholders, subsidiaries, capital events, ICB classification.
- **cadence**: daily; statements when published
- **terms**: Public endpoints used by the broker's website; research use, no redistribution.
- **auth**: none
- **feeds**: `options_summary_1d`

## `yahoo` - Yahoo Finance (via yfinance)

- **trust**: aggregator
- **url**: https://finance.yahoo.com
- **provides**: Daily OHLCV for stocks, indices, ETFs, FX, futures, crypto; dividends and splits; company info snapshot (sector, market cap, ratios).
- **cadence**: daily after the close (incomplete current-day bars are dropped)
- **terms**: Personal / research use only; unofficial API, can change or throttle without notice.
- **notes**: Quotes of some exchanges are in minor units (GBp, ZAc, ILa); see instruments.currency.
- **auth**: none
- **feeds**: `crypto_ohlcv_1d`, `fx_ohlcv_1d`
