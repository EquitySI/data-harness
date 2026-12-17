# Sources of `equities`

Generated from `catalog/sources.yaml`. `auth: key` sources are skipped unless the environment variable is set;
these variables (and `DH_SEC_CONTACT`) are the only configuration data-harness has.

## `vndirect` - VNDirect finfo / dchart / widata APIs

- **trust**: aggregator
- **url**: https://finfo-api.vndirect.com.vn
- **provides**: Vietnam stocks, indices, VN30F1M, financial statements with publication timestamps, ratios, foreign and order flow, shareholders, subsidiaries, capital events, ICB classification.
- **cadence**: daily; statements when published
- **terms**: Public endpoints used by the broker's website; research use, no redistribution.
- **auth**: none
- **feeds**: `capital_events`, `equity_ohlcv_1d`, `classification`, `classification_nodes`, `delisting_events`

## `sec_edgar` - SEC EDGAR submissions

- **trust**: official
- **url**: https://data.sec.gov/submissions
- **provides**: 8-K filing index (acceptance time, items).
- **cadence**: real time
- **terms**: SEC fair access - at most 10 requests/second; an optional contact string (DH_SEC_CONTACT) is added to the User-Agent.
- **auth**: none - environment: `DH_SEC_CONTACT`
- **feeds**: `insider_trades`, `delisting_events`, `institutional_holdings`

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

## `yahoo` - Yahoo Finance (via yfinance)

- **trust**: aggregator
- **url**: https://finance.yahoo.com
- **provides**: Daily OHLCV for stocks, indices, ETFs, FX, futures, crypto; dividends and splits; company info snapshot (sector, market cap, ratios).
- **cadence**: daily after the close (incomplete current-day bars are dropped)
- **terms**: Personal / research use only; unofficial API, can change or throttle without notice.
- **notes**: Quotes of some exchanges are in minor units (GBp, ZAc, ILa); see instruments.currency.
- **auth**: none
- **feeds**: `corporate_actions`, `equity_ohlcv_1d`, `classification`, `share_structure`

## `exchange_listings` - Official exchange and regulator listings

- **trust**: official
- **url**: https://www.nasdaqtrader.com/trader.aspx?id=symboldirdefs
- **provides**: Complete lists of ordinary shares of the exchange - Nasdaq Trader symbol directory (all US exchanges), Japan Exchange Group (Prime / Standard / Growth), Taiwan Stock Exchange and Taipei Exchange open data, ASX listed companies, Korea Exchange KIND (KOSPI / KOSDAQ), Shenzhen Stock Exchange.
- **cadence**: on every equity refresh (the lists change daily)
- **terms**: Published by the exchanges for public use; reference data only (prices come from the price source of the table).
- **notes**: A listed symbol that the price vendor has no bars for is not asked again for 30 days.
- **auth**: none
- **feeds**: `equity_ohlcv_1d`, `classification`

## `screener` - Yahoo Finance screener (whole-exchange company lists)

- **trust**: aggregator
- **url**: https://finance.yahoo.com/research-hub/screener/
- **provides**: Every listed company with a market cap on exchanges that have no reachable official list - Hong Kong, India (NSE, BSE), London, Xetra, Euronext Paris / Amsterdam / Brussels / Lisbon / Dublin, Milan, Madrid, Nordics, SIX, Toronto, TSX Venture and CSE, Sao Paulo, Mexico, Johannesburg, Singapore, Malaysia, Thailand, Indonesia, Tel Aviv, Istanbul, Warsaw, Athens, Budapest, Prague, Shanghai, New Zealand, Saudi Arabia, Buenos Aires, Santiago, Colombia.
- **cadence**: on every equity refresh
- **terms**: Personal / research use only; unofficial API, can change or throttle without notice.
- **notes**: Warrants, certificates and other derivatives that Yahoo labels as equities have no market cap and are excluded. Where an official list is reachable (US, JP, TW, AU, KR, CN-Shenzhen) that list is used instead.
- **auth**: none
- **feeds**: `equity_ohlcv_1d`

## `wikipedia` - Wikipedia constituent lists

- **trust**: community
- **url**: https://en.wikipedia.org
- **provides**: Current members of 35 indices (S&P 500, FTSE 100, DAX, MDAX, CAC 40, CAC Next 20, AEX, IBEX 35, FTSE MIB, SMI, OMXS30, OMXC25, OMXH25, OBX, BEL 20, ISEQ 20, EURO STOXX 50, HSI, HSCEI, Nifty 50, Nifty Next 50, Sensex, ASX 200, NZX 50, TSX 60, KOSPI 200, STI, CSI 300, SET50, LQ45, KLCI, TA-35, Bovespa).
- **cadence**: on refresh (current membership only; no history)
- **terms**: CC BY-SA.
- **auth**: none
- **feeds**: `equity_ohlcv_1d`, `classification`

## `jpx` - Japan Exchange Group (TOPIX weights, listed issues)

- **trust**: official
- **url**: https://www.jpx.co.jp/english/markets/indices/topix/
- **provides**: Weight of every TOPIX constituent and its TOPIX size tier (Core30, Large70, Mid400, Small 1, Small 2); the 33 / 17 sector classification of all domestic stocks.
- **cadence**: weights monthly; listed issues daily
- **terms**: Published by JPX for public use.
- **notes**: No free-float ratio file is published; the TOPIX weights are already float-adjusted.
- **auth**: none
- **feeds**: `classification`, `delisting_events`

## `tpex` - Taipei Exchange open data

- **trust**: official
- **url**: https://www.tpex.org.tw/openapi/
- **provides**: Constituents of the TPEx indices, issued shares, foreign + mainland holdings and industry code of every OTC company.
- **cadence**: daily
- **terms**: Government open data.
- **auth**: none
- **feeds**: `classification`

## `szse` - Shenzhen Stock Exchange (index constituents, A-share list)

- **trust**: official
- **url**: https://www.szse.cn
- **provides**: Constituents of the SZSE Component, ChiNext, SZSE 100 and ChiNext 50 indices; A-share total and tradable shares and the CSRC industry of every Shenzhen company.
- **cadence**: daily
- **terms**: Published by the exchange for public use.
- **auth**: none
- **feeds**: `classification`, `share_structure`

## `sse` - Shanghai Stock Exchange (stock list)

- **trust**: official
- **url**: https://www.sse.com.cn
- **provides**: CSRC industry of every Shanghai A-share company.
- **cadence**: daily
- **terms**: Published by the exchange for public use (needs the exchange's own page as Referer).
- **auth**: none
- **feeds**: `classification`

## `nasdaq` - Nasdaq quote API (Nasdaq-100 list, stock screener)

- **trust**: official
- **url**: https://api.nasdaq.com
- **provides**: The Nasdaq-100 member list; sector and industry of every US-listed stock.
- **cadence**: daily
- **terms**: Public website API of the exchange and index owner; research use, can change without notice.
- **auth**: none
- **feeds**: `classification`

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
- **feeds**: `classification`

## `ssga` - State Street SPDR ETF daily holdings

- **trust**: institutional
- **url**: https://www.ssga.com/us/en/intermediary/etfs
- **provides**: Holdings with weights and shares of SPY (S&P 500), MDY (S&P 400), SPSM (S&P 600) and DIA (Dow Jones Industrial Average).
- **cadence**: every trading day
- **terms**: Published by the ETF issuer; the ETF weights equal the index weights up to tracking and cash.
- **auth**: none
- **feeds**: `institutional_holdings`

## `sec_xbrl` - SEC EDGAR XBRL company facts

- **trust**: official
- **url**: https://data.sec.gov/api/xbrl/companyfacts
- **provides**: As-reported US-GAAP financial statement facts with filing dates, per company; cover-page shares outstanding and public float of every filer (dei frames).
- **cadence**: when companies file
- **terms**: SEC fair access.
- **auth**: none - environment: `DH_SEC_CONTACT`
- **feeds**: `share_structure`
