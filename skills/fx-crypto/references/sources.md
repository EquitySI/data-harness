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
- **feeds**: `crypto_funding_8h`, `crypto_ohlcv_1d`

## `yahoo` - Yahoo Finance (via yfinance)

- **trust**: aggregator
- **url**: https://finance.yahoo.com
- **provides**: Daily OHLCV for stocks, indices, ETFs, FX, futures, crypto; dividends and splits; company info snapshot (sector, market cap, ratios).
- **cadence**: daily after the close (incomplete current-day bars are dropped)
- **terms**: Personal / research use only; unofficial API, can change or throttle without notice.
- **notes**: Quotes of some exchanges are in minor units (GBp, ZAc, ILa); see instruments.currency.
- **auth**: none
- **feeds**: `crypto_ohlcv_1d`, `fx_ohlcv_1d`
