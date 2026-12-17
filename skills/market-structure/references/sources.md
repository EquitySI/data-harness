# Sources of `market-structure`

Generated from `catalog/sources.yaml`. `auth: key` sources are skipped unless the environment variable is set;
these variables (and `DH_SEC_CONTACT`) are the only configuration data-harness has.

## `vndirect` - VNDirect finfo / dchart / widata APIs

- **trust**: aggregator
- **url**: https://finfo-api.vndirect.com.vn
- **provides**: Vietnam stocks, indices, VN30F1M, financial statements with publication timestamps, ratios, foreign and order flow, shareholders, subsidiaries, capital events, ICB classification.
- **cadence**: daily; statements when published
- **terms**: Public endpoints used by the broker's website; research use, no redistribution.
- **auth**: none
- **feeds**: `foreign_flow_1d`, `classification`, `delisting_events`

## `twse` - Taiwan Stock Exchange open data

- **trust**: official
- **url**: https://openapi.twse.com.tw
- **provides**: Issued shares and industry code of every listed company; foreign + mainland investors' holdings, headroom and legal limit per stock.
- **cadence**: daily
- **terms**: Government open data.
- **notes**: Dates in the ROC calendar (1151109 = 2026-11-09).
- **auth**: none
- **feeds**: `investor_flow_1d`, `short_interest`, `classification`, `share_structure`

## `hkex` - Hong Kong Exchanges and Clearing (Stock Connect & News)

- **trust**: official
- **url**: https://www.hkex.com.hk
- **provides**: Daily Stock Connect (SSE/SZSE Northbound and HKEX Southbound) top active stocks buy/sell flows and official HKEX news releases RSS.
- **cadence**: daily
- **terms**: Public exchange market statistics and news releases.
- **auth**: none
- **feeds**: `investor_flow_1d`

## `finra` - FINRA Reg SHO Daily Short Sale Volume

- **trust**: official
- **url**: https://www.finra.org/finra-data/browse-catalog/short-sale-volume-data
- **provides**: Daily consolidated NMS short sale volume, short-exempt volume, and total reported volume per US ticker.
- **cadence**: daily after market close
- **terms**: Public regulatory market data published by FINRA.
- **auth**: none
- **feeds**: `short_interest`

## `sfc_hk` - Hong Kong Securities and Futures Commission (Short Position Reporting)

- **trust**: official
- **url**: https://www.sfc.hk/en/Regulatory-functions/Market/Short-position-reporting/Aggregated-reportable-short-positions-of-specified-shares
- **provides**: Weekly aggregated reportable short positions (shares and HKD value) for specified Hong Kong listed stocks.
- **cadence**: weekly (published with ~1 week lag)
- **terms**: Public regulatory disclosures.
- **auth**: none
- **feeds**: `short_interest`

## `wikipedia` - Wikipedia constituent lists

- **trust**: community
- **url**: https://en.wikipedia.org
- **provides**: Current members of 35 indices (S&P 500, FTSE 100, DAX, MDAX, CAC 40, CAC Next 20, AEX, IBEX 35, FTSE MIB, SMI, OMXS30, OMXC25, OMXH25, OBX, BEL 20, ISEQ 20, EURO STOXX 50, HSI, HSCEI, Nifty 50, Nifty Next 50, Sensex, ASX 200, NZX 50, TSX 60, KOSPI 200, STI, CSI 300, SET50, LQ45, KLCI, TA-35, Bovespa).
- **cadence**: on refresh (current membership only; no history)
- **terms**: CC BY-SA.
- **auth**: none
- **feeds**: `classification`, `index_membership`, `index_rebalance_events`

## `yahoo` - Yahoo Finance (via yfinance)

- **trust**: aggregator
- **url**: https://finance.yahoo.com
- **provides**: Daily OHLCV for stocks, indices, ETFs, FX, futures, crypto; dividends and splits; company info snapshot (sector, market cap, ratios).
- **cadence**: daily after the close (incomplete current-day bars are dropped)
- **terms**: Personal / research use only; unofficial API, can change or throttle without notice.
- **notes**: Quotes of some exchanges are in minor units (GBp, ZAc, ILa); see instruments.currency.
- **auth**: none
- **feeds**: `classification`, `share_structure`

## `jpx` - Japan Exchange Group (TOPIX weights, listed issues)

- **trust**: official
- **url**: https://www.jpx.co.jp/english/markets/indices/topix/
- **provides**: Weight of every TOPIX constituent and its TOPIX size tier (Core30, Large70, Mid400, Small 1, Small 2); the 33 / 17 sector classification of all domestic stocks.
- **cadence**: weights monthly; listed issues daily
- **terms**: Published by JPX for public use.
- **notes**: No free-float ratio file is published; the TOPIX weights are already float-adjusted.
- **auth**: none
- **feeds**: `classification`, `delisting_events`, `index_membership`, `index_weights`

## `tpex` - Taipei Exchange open data

- **trust**: official
- **url**: https://www.tpex.org.tw/openapi/
- **provides**: Constituents of the TPEx indices, issued shares, foreign + mainland holdings and industry code of every OTC company.
- **cadence**: daily
- **terms**: Government open data.
- **auth**: none
- **feeds**: `classification`, `index_membership`

## `szse` - Shenzhen Stock Exchange (index constituents, A-share list)

- **trust**: official
- **url**: https://www.szse.cn
- **provides**: Constituents of the SZSE Component, ChiNext, SZSE 100 and ChiNext 50 indices; A-share total and tradable shares and the CSRC industry of every Shenzhen company.
- **cadence**: daily
- **terms**: Published by the exchange for public use.
- **auth**: none
- **feeds**: `classification`, `index_membership`, `share_structure`

## `sse` - Shanghai Stock Exchange (stock list)

- **trust**: official
- **url**: https://www.sse.com.cn
- **provides**: CSRC industry of every Shanghai A-share company.
- **cadence**: daily
- **terms**: Published by the exchange for public use (needs the exchange's own page as Referer).
- **auth**: none
- **feeds**: `classification`

## `exchange_listings` - Official exchange and regulator listings

- **trust**: official
- **url**: https://www.nasdaqtrader.com/trader.aspx?id=symboldirdefs
- **provides**: Complete lists of ordinary shares of the exchange - Nasdaq Trader symbol directory (all US exchanges), Japan Exchange Group (Prime / Standard / Growth), Taiwan Stock Exchange and Taipei Exchange open data, ASX listed companies, Korea Exchange KIND (KOSPI / KOSDAQ), Shenzhen Stock Exchange.
- **cadence**: on every equity refresh (the lists change daily)
- **terms**: Published by the exchanges for public use; reference data only (prices come from the price source of the table).
- **notes**: A listed symbol that the price vendor has no bars for is not asked again for 30 days.
- **auth**: none
- **feeds**: `classification`

## `nasdaq` - Nasdaq quote API (Nasdaq-100 list, stock screener)

- **trust**: official
- **url**: https://api.nasdaq.com
- **provides**: The Nasdaq-100 member list; sector and industry of every US-listed stock.
- **cadence**: daily
- **terms**: Public website API of the exchange and index owner; research use, can change without notice.
- **auth**: none
- **feeds**: `classification`, `index_membership`

## `eastmoney` - Eastmoney quote lists (push2)

- **trust**: aggregator
- **url**: https://push2.eastmoney.com
- **provides**: Total shares, tradable shares, market cap and industry of every stock listed in China A, Hong Kong and the US.
- **cadence**: real time
- **terms**: Public website API; research use only, can change without notice.
- **notes**: Chinese labels; tradable shares for US and some HK names equal total shares (no float concept).
- **auth**: none
- **feeds**: `classification`, `share_structure`

## `wiseindex` - WiseIndex / FnGuide (WICS sector indices)

- **trust**: aggregator
- **url**: https://www.wiseindex.com
- **provides**: Members of the 10 Korean WICS sector indices (KOSPI and KOSDAQ) with weight, market value and applied (float-adjusted) share count.
- **cadence**: daily
- **terms**: Public website data; research use.
- **notes**: KRX itself (KOSPI 200, KOSDAQ 150 weights, free-float ratio) requires a login, so these sector indices are the free route to Korean float-adjusted shares.
- **auth**: none
- **feeds**: `classification`, `index_membership`, `index_weights`

## `sec_edgar` - SEC EDGAR submissions

- **trust**: official
- **url**: https://data.sec.gov/submissions
- **provides**: 8-K filing index (acceptance time, items).
- **cadence**: real time
- **terms**: SEC fair access - at most 10 requests/second; an optional contact string (DH_SEC_CONTACT) is added to the User-Agent.
- **auth**: none - environment: `DH_SEC_CONTACT`
- **feeds**: `delisting_events`, `institutional_holdings`

## `hnx_vsd_notices` - HNX / VSDC / HOSE index review notices (snapshot)

- **trust**: official
- **url**: https://www.hnx.vn
- **provides**: Free-float and capping factors of VN30 / VNINDEX family, index membership history.
- **cadence**: snapshot - not refreshed by this repo
- **terms**: Public notices.
- **auth**: none
- **feeds**: `index_membership`, `index_rebalance_events`, `free_float`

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

## `ssga` - State Street SPDR ETF daily holdings

- **trust**: institutional
- **url**: https://www.ssga.com/us/en/intermediary/etfs
- **provides**: Holdings with weights and shares of SPY (S&P 500), MDY (S&P 400), SPSM (S&P 600) and DIA (Dow Jones Industrial Average).
- **cadence**: every trading day
- **terms**: Published by the ETF issuer; the ETF weights equal the index weights up to tracking and cash.
- **auth**: none
- **feeds**: `index_membership`, `index_weights`, `institutional_holdings`

## `sec_xbrl` - SEC EDGAR XBRL company facts

- **trust**: official
- **url**: https://data.sec.gov/api/xbrl/companyfacts
- **provides**: As-reported US-GAAP financial statement facts with filing dates, per company; cover-page shares outstanding and public float of every filer (dei frames).
- **cadence**: when companies file
- **terms**: SEC fair access.
- **auth**: none - environment: `DH_SEC_CONTACT`
- **feeds**: `share_structure`
