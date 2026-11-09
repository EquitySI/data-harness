# Sources of `equities`

Generated from `catalog/sources.yaml`. `auth: key` sources are skipped unless the environment variable is set;
these variables (and `DH_SEC_CONTACT`) are the only configuration data-harness has.

## `vndirect` - VNDirect finfo / dchart / widata APIs

- **url**: https://finfo-api.vndirect.com.vn
- **provides**: Vietnam stocks, indices, VN30F1M, financial statements with publication timestamps, ratios, foreign and order flow, shareholders, subsidiaries, capital events, ICB classification.
- **cadence**: daily; statements when published
- **terms**: Public endpoints used by the broker's website; research use, no redistribution.
- **auth**: none
- **feeds**: `capital_events`, `equity_ohlcv_1d`, `classification`, `classification_nodes`

## `yahoo` - Yahoo Finance (via yfinance)

- **url**: https://finance.yahoo.com
- **provides**: Daily OHLCV for stocks, indices, ETFs, FX, futures, crypto; dividends and splits; company info snapshot (sector, market cap, ratios).
- **cadence**: daily after the close (incomplete current-day bars are dropped)
- **terms**: Personal / research use only; unofficial API, can change or throttle without notice.
- **notes**: Quotes of some exchanges are in minor units (GBp, ZAc, ILa); see instruments.currency.
- **auth**: none
- **feeds**: `corporate_actions`, `equity_ohlcv_1d`, `classification`

## `wikipedia` - Wikipedia constituent lists

- **url**: https://en.wikipedia.org
- **provides**: Current members of 19 indices (S&P 500/400/600, FTSE 100, DAX, CAC 40, AEX, IBEX 35, FTSE MIB, SMI, OMXS30, HSI, Nifty 50, ASX 200, TSX 60, KOSPI 200, STI, CSI 300, Bovespa).
- **cadence**: on refresh (current membership only; no history)
- **terms**: CC BY-SA.
- **auth**: none
- **feeds**: `classification`
