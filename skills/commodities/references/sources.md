# Sources of `commodities`

Generated from `catalog/sources.yaml`. `auth: key` sources are skipped unless the environment variable is set;
these variables (and `DH_SEC_CONTACT`) are the only configuration data-harness has.

## `cftc` - CFTC Commitments of Traders

- **trust**: official
- **url**: https://www.cftc.gov/MarketReports/CommitmentsofTraders
- **provides**: Traders in Financial Futures (financial) and Disaggregated Futures-Only (energy, metals, agriculture) positions by trader class.
- **cadence**: weekly (Friday 15:30 New York for Tuesday positions)
- **terms**: US public domain.
- **auth**: none
- **feeds**: `commodity_positioning_1w`, `positioning_1w`

## `eia` - US Energy Information Administration (Weekly Petroleum & Natural Gas Storage)

- **trust**: official
- **url**: https://www.eia.gov
- **provides**: Official weekly US crude oil stocks, Cushing OK stocks, gasoline/distillate inventories, US crude production, refinery utilization, and weekly natural gas storage XLS reports.
- **cadence**: weekly (Wednesdays 10:30 ET petroleum, Thursdays 10:30 ET natural gas)
- **terms**: US public domain.
- **auth**: none
- **feeds**: `commodity_fundamentals`

## `usda_wasde` - USDA World Agricultural Supply and Demand Estimates (WASDE) via ESMIS

- **trust**: official
- **url**: https://esmis.nal.usda.gov/publication/world-agricultural-supply-and-demand-estimates
- **provides**: Monthly WASDE PDF reports; US wheat, corn and soybean supply and use tables (million bushels) read through pdf_preprocess + anymd and checked against a vision reading of the page images.
- **cadence**: monthly (around the 10th, 12:00 America/New_York)
- **terms**: US government work, public domain.
- **auth**: none
- **feeds**: `commodity_fundamentals`

## `yahoo` - Yahoo Finance (via yfinance)

- **trust**: aggregator
- **url**: https://finance.yahoo.com
- **provides**: Daily OHLCV for stocks, indices, ETFs, FX, futures, crypto; dividends and splits; company info snapshot (sector, market cap, ratios).
- **cadence**: daily after the close (incomplete current-day bars are dropped)
- **terms**: Personal / research use only; unofficial API, can change or throttle without notice.
- **notes**: Quotes of some exchanges are in minor units (GBp, ZAc, ILa); see instruments.currency.
- **auth**: none
- **feeds**: `future_ohlcv_1d`

## `vndirect` - VNDirect finfo / dchart / widata APIs

- **trust**: aggregator
- **url**: https://finfo-api.vndirect.com.vn
- **provides**: Vietnam stocks, indices, VN30F1M, financial statements with publication timestamps, ratios, foreign and order flow, shareholders, subsidiaries, capital events, ICB classification.
- **cadence**: daily; statements when published
- **terms**: Public endpoints used by the broker's website; research use, no redistribution.
- **auth**: none
- **feeds**: `future_ohlcv_1d`
