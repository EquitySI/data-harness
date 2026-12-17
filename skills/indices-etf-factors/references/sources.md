# Sources of `indices-etf-factors`

Generated from `catalog/sources.yaml`. `auth: key` sources are skipped unless the environment variable is set;
these variables (and `DH_SEC_CONTACT`) are the only configuration data-harness has.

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
- **feeds**: `options_summary_1d`, `etf_ohlcv_1d`, `index_ohlcv_1d`

## `yahoo` - Yahoo Finance (via yfinance)

- **trust**: aggregator
- **url**: https://finance.yahoo.com
- **provides**: Daily OHLCV for stocks, indices, ETFs, FX, futures, crypto; dividends and splits; company info snapshot (sector, market cap, ratios).
- **cadence**: daily after the close (incomplete current-day bars are dropped)
- **terms**: Personal / research use only; unofficial API, can change or throttle without notice.
- **notes**: Quotes of some exchanges are in minor units (GBp, ZAc, ILa); see instruments.currency.
- **auth**: none
- **feeds**: `etf_ohlcv_1d`, `index_ohlcv_1d`

## `ken_french` - Kenneth French Data Library

- **trust**: institutional
- **url**: https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html
- **provides**: Fama-French 3/5 factors and momentum for US, Europe, Japan, Asia-Pacific ex Japan, North America.
- **cadence**: monthly (daily factors, published with ~1-2 month lag)
- **terms**: Free for research with attribution.
- **auth**: none
- **feeds**: `factor_returns_1d`

## `widata_snapshot` - Index valuation snapshot

- **trust**: aggregator
- **url**: https://wichart.vn
- **provides**: Index PE / PB / dividend yield history.
- **cadence**: snapshot - not refreshed by this repo
- **terms**: Vendor data.
- **auth**: none
- **feeds**: `index_valuation_1d`

## `hnx_vsd_notices` - HNX / VSDC / HOSE index review notices (snapshot)

- **trust**: official
- **url**: https://www.hnx.vn
- **provides**: Free-float and capping factors of VN30 / VNINDEX family, index membership history.
- **cadence**: snapshot - not refreshed by this repo
- **terms**: Public notices.
- **auth**: none
- **feeds**: `index_membership`, `index_rebalance_events`

## `wikipedia` - Wikipedia constituent lists

- **trust**: community
- **url**: https://en.wikipedia.org
- **provides**: Current members of 35 indices (S&P 500, FTSE 100, DAX, MDAX, CAC 40, CAC Next 20, AEX, IBEX 35, FTSE MIB, SMI, OMXS30, OMXC25, OMXH25, OBX, BEL 20, ISEQ 20, EURO STOXX 50, HSI, HSCEI, Nifty 50, Nifty Next 50, Sensex, ASX 200, NZX 50, TSX 60, KOSPI 200, STI, CSI 300, SET50, LQ45, KLCI, TA-35, Bovespa).
- **cadence**: on refresh (current membership only; no history)
- **terms**: CC BY-SA.
- **auth**: none
- **feeds**: `index_membership`, `index_rebalance_events`

## `jpx` - Japan Exchange Group (TOPIX weights, listed issues)

- **trust**: official
- **url**: https://www.jpx.co.jp/english/markets/indices/topix/
- **provides**: Weight of every TOPIX constituent and its TOPIX size tier (Core30, Large70, Mid400, Small 1, Small 2); the 33 / 17 sector classification of all domestic stocks.
- **cadence**: weights monthly; listed issues daily
- **terms**: Published by JPX for public use.
- **notes**: No free-float ratio file is published; the TOPIX weights are already float-adjusted.
- **auth**: none
- **feeds**: `index_membership`, `index_weights`

## `nikkei` - Nikkei Inc. (Nikkei Stock Average weights)

- **trust**: official
- **url**: https://indexes.nikkei.co.jp/en/nkave
- **provides**: The 225 constituents of the Nikkei Stock Average with their price-weighted share of the average.
- **cadence**: monthly
- **terms**: Published by the index owner for public use; the English CSV is blocked for scripts, the Japanese CSV is used.
- **auth**: none
- **feeds**: `index_membership`, `index_weights`

## `csindex` - China Securities Index Co. (CSI) constituent and weight files

- **trust**: official
- **url**: https://www.csindex.com.cn
- **provides**: Constituents and weights of the CSI 300 / 500 / 1000 / 2000 / 800 / A500 / 100, SSE 50 / 180, STAR 50 and the SSE and CSI dividend indices.
- **cadence**: constituents on each review; weights at the last month-end
- **terms**: Published by the index provider for public use.
- **notes**: No free-float factor column is published (the weight is already float-adjusted).
- **auth**: none
- **feeds**: `index_membership`, `index_weights`

## `szse` - Shenzhen Stock Exchange (index constituents, A-share list)

- **trust**: official
- **url**: https://www.szse.cn
- **provides**: Constituents of the SZSE Component, ChiNext, SZSE 100 and ChiNext 50 indices; A-share total and tradable shares and the CSRC industry of every Shenzhen company.
- **cadence**: daily
- **terms**: Published by the exchange for public use.
- **auth**: none
- **feeds**: `index_membership`

## `ssga` - State Street SPDR ETF daily holdings

- **trust**: institutional
- **url**: https://www.ssga.com/us/en/intermediary/etfs
- **provides**: Holdings with weights and shares of SPY (S&P 500), MDY (S&P 400), SPSM (S&P 600) and DIA (Dow Jones Industrial Average).
- **cadence**: every trading day
- **terms**: Published by the ETF issuer; the ETF weights equal the index weights up to tracking and cash.
- **auth**: none
- **feeds**: `index_membership`, `index_weights`

## `nasdaq` - Nasdaq quote API (Nasdaq-100 list, stock screener)

- **trust**: official
- **url**: https://api.nasdaq.com
- **provides**: The Nasdaq-100 member list; sector and industry of every US-listed stock.
- **cadence**: daily
- **terms**: Public website API of the exchange and index owner; research use, can change without notice.
- **auth**: none
- **feeds**: `index_membership`

## `tpex` - Taipei Exchange open data

- **trust**: official
- **url**: https://www.tpex.org.tw/openapi/
- **provides**: Constituents of the TPEx indices, issued shares, foreign + mainland holdings and industry code of every OTC company.
- **cadence**: daily
- **terms**: Government open data.
- **auth**: none
- **feeds**: `index_membership`

## `wiseindex` - WiseIndex / FnGuide (WICS sector indices)

- **trust**: aggregator
- **url**: https://www.wiseindex.com
- **provides**: Members of the 10 Korean WICS sector indices (KOSPI and KOSDAQ) with weight, market value and applied (float-adjusted) share count.
- **cadence**: daily
- **terms**: Public website data; research use.
- **notes**: KRX itself (KOSPI 200, KOSDAQ 150 weights, free-float ratio) requires a login, so these sector indices are the free route to Korean float-adjusted shares.
- **auth**: none
- **feeds**: `index_membership`, `index_weights`
