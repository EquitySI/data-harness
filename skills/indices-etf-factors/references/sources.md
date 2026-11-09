# Sources of `indices-etf-factors`

Generated from `catalog/sources.yaml`. `auth: key` sources are skipped unless the environment variable is set;
these variables (and `DH_SEC_CONTACT`) are the only configuration data-harness has.

## `yahoo` - Yahoo Finance (via yfinance)

- **url**: https://finance.yahoo.com
- **provides**: Daily OHLCV for stocks, indices, ETFs, FX, futures, crypto; dividends and splits; company info snapshot (sector, market cap, ratios).
- **cadence**: daily after the close (incomplete current-day bars are dropped)
- **terms**: Personal / research use only; unofficial API, can change or throttle without notice.
- **notes**: Quotes of some exchanges are in minor units (GBp, ZAc, ILa); see instruments.currency.
- **auth**: none
- **feeds**: `etf_ohlcv_1d`, `index_ohlcv_1d`

## `vndirect` - VNDirect finfo / dchart / widata APIs

- **url**: https://finfo-api.vndirect.com.vn
- **provides**: Vietnam stocks, indices, VN30F1M, financial statements with publication timestamps, ratios, foreign and order flow, shareholders, subsidiaries, capital events, ICB classification.
- **cadence**: daily; statements when published
- **terms**: Public endpoints used by the broker's website; research use, no redistribution.
- **auth**: none
- **feeds**: `etf_ohlcv_1d`, `index_ohlcv_1d`

## `ken_french` - Kenneth French Data Library

- **url**: https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html
- **provides**: Fama-French 3/5 factors and momentum for US, Europe, Japan, Asia-Pacific ex Japan, North America.
- **cadence**: monthly (daily factors, published with ~1-2 month lag)
- **terms**: Free for research with attribution.
- **auth**: none
- **feeds**: `factor_returns_1d`

## `widata_snapshot` - Index valuation snapshot

- **url**: https://wichart.vn
- **provides**: Index PE / PB / dividend yield history.
- **cadence**: snapshot - not refreshed by this repo
- **terms**: Vendor data.
- **auth**: none
- **feeds**: `index_valuation_1d`

## `hnx_vsd_notices` - HNX / VSDC / HOSE index review notices (snapshot)

- **url**: https://www.hnx.vn
- **provides**: Free-float and capping factors of VN30 / VNINDEX family, index membership history.
- **cadence**: snapshot - not refreshed by this repo
- **terms**: Public notices.
- **auth**: none
- **feeds**: `index_membership`

## `wikipedia` - Wikipedia constituent lists

- **url**: https://en.wikipedia.org
- **provides**: Current members of 19 indices (S&P 500/400/600, FTSE 100, DAX, CAC 40, AEX, IBEX 35, FTSE MIB, SMI, OMXS30, HSI, Nifty 50, ASX 200, TSX 60, KOSPI 200, STI, CSI 300, Bovespa).
- **cadence**: on refresh (current membership only; no history)
- **terms**: CC BY-SA.
- **auth**: none
- **feeds**: `index_membership`
