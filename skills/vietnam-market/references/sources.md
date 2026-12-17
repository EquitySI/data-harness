# Sources of `vietnam-market`

Generated from `catalog/sources.yaml`. `auth: key` sources are skipped unless the environment variable is set;
these variables (and `DH_SEC_CONTACT`) are the only configuration data-harness has.

## `vndirect` - VNDirect finfo / dchart / widata APIs

- **trust**: aggregator
- **url**: https://finfo-api.vndirect.com.vn
- **provides**: Vietnam stocks, indices, VN30F1M, financial statements with publication timestamps, ratios, foreign and order flow, shareholders, subsidiaries, capital events, ICB classification.
- **cadence**: daily; statements when published
- **terms**: Public endpoints used by the broker's website; research use, no redistribution.
- **auth**: none
- **feeds**: `capital_events`, `foreign_flow_1d`, `order_flow_1d`, `fundamental_facts`, `fundamental_ratios`, `equity_ohlcv_1d`, `future_ohlcv_1d`, `index_ohlcv_1d`, `classification`, `classification_nodes`, `ownership_holders`, `ownership_subsidiaries`

## `sec_xbrl` - SEC EDGAR XBRL company facts

- **trust**: official
- **url**: https://data.sec.gov/api/xbrl/companyfacts
- **provides**: As-reported US-GAAP financial statement facts with filing dates, per company; cover-page shares outstanding and public float of every filer (dei frames).
- **cadence**: when companies file
- **terms**: SEC fair access.
- **auth**: none - environment: `DH_SEC_CONTACT`
- **feeds**: `fundamental_facts`

## `vietstock_snapshot` - Vendor results-announcement snapshot

- **trust**: aggregator
- **url**: https://vietstock.vn
- **provides**: Dates when Vietnamese companies announced results (basis=results_announcement).
- **cadence**: snapshot - not refreshed by this repo
- **terms**: Vendor data.
- **auth**: none
- **feeds**: `fundamental_facts`

## `eastmoney` - Eastmoney quote lists (push2)

- **trust**: aggregator
- **url**: https://push2.eastmoney.com
- **provides**: Total shares, tradable shares, market cap and industry of every stock listed in China A, Hong Kong and the US.
- **cadence**: real time
- **terms**: Public website API; research use only, can change without notice.
- **notes**: Chinese labels; tradable shares for US and some HK names equal total shares (no float concept).
- **auth**: none
- **feeds**: `fundamental_facts`, `classification`

## `yahoo` - Yahoo Finance (via yfinance)

- **trust**: aggregator
- **url**: https://finance.yahoo.com
- **provides**: Daily OHLCV for stocks, indices, ETFs, FX, futures, crypto; dividends and splits; company info snapshot (sector, market cap, ratios).
- **cadence**: daily after the close (incomplete current-day bars are dropped)
- **terms**: Personal / research use only; unofficial API, can change or throttle without notice.
- **notes**: Quotes of some exchanges are in minor units (GBp, ZAc, ILa); see instruments.currency.
- **auth**: none
- **feeds**: `fundamental_facts`, `equity_ohlcv_1d`, `future_ohlcv_1d`, `index_ohlcv_1d`, `classification`

## `fred` - St. Louis Fed FRED API

- **trust**: official
- **url**: https://fred.stlouisfed.org/docs/api/fred/
- **provides**: Optional series listed in catalog/universes/fred.yaml (WTI, Brent, Henry Hub, gasoline, payrolls, CPI, credit spreads...).
- **cadence**: daily-monthly
- **terms**: Free key, FRED terms of use; some series carry third-party copyright.
- **notes**: Skipped silently when the key is absent; the legacy FRED-derived series stay in the lake but cannot be refreshed without it.
- **auth**: key - environment: `DH_FRED_API_KEY`
- **feeds**: `macro_series`

## `oecd` - OECD Data Explorer (SDMX API)

- **trust**: official
- **url**: https://sdmx.oecd.org/public/rest
- **provides**: Monthly harmonised unemployment rate, CPI inflation (year on year) and the composite leading indicator for OECD members and key partners, from 1990.
- **cadence**: monthly, 3-6 weeks after the reference month
- **terms**: OECD terms and conditions (attribution).
- **notes**: One bulk request per dataflow (the API is rate limited).
- **auth**: none
- **feeds**: `macro_series`

## `worldbank` - World Bank Open Data API

- **trust**: official
- **url**: https://api.worldbank.org/v2
- **provides**: ~30 annual development indicators for ~190 countries (GDP, inflation, unemployment, trade, debt).
- **cadence**: annual, ~9 months lag
- **terms**: CC BY 4.0.
- **auth**: none
- **feeds**: `macro_series`

## `worldbank_pinksheet` - World Bank Commodity Price Data (The Pink Sheet)

- **trust**: official
- **url**: https://www.worldbank.org/en/research/commodity-markets
- **provides**: ~70 monthly commodity prices since 1960 - crude oil (Brent, WTI, Dubai), coal, natural gas (US, Europe), LNG, gold, silver, platinum, copper, aluminium, grains, oils, softs, fertilisers.
- **cadence**: monthly, published on the 2nd-3rd business day of the next month
- **terms**: CC BY 4.0.
- **auth**: none
- **feeds**: `macro_series`

## `bis` - Bank for International Settlements bulk data

- **trust**: official
- **url**: https://data.bis.org
- **provides**: Policy rates, effective exchange rates, credit to the private sector, property prices, debt service ratios, cross-border banking; BIS Working Papers (PDF, RSS) for research_reports.
- **cadence**: monthly / quarterly
- **terms**: BIS terms of use (attribution).
- **auth**: none
- **feeds**: `macro_series`

## `ecb` - ECB Data Portal

- **trust**: official
- **url**: https://data-api.ecb.europa.eu
- **provides**: Euro-area rates, money supply, HICP, exchange rates; ECB Working Paper Series (PDF, RSS) for research_reports.
- **cadence**: daily-monthly
- **terms**: ECB reuse policy (attribution).
- **auth**: none
- **feeds**: `macro_series`

## `eurostat` - Eurostat dissemination API

- **trust**: official
- **url**: https://ec.europa.eu/eurostat
- **provides**: Euro-area and EU country GDP, HICP, unemployment, industrial production; the Euro-indicators release calendar (JSON feed /eurostat/o/calendars/eventsJson).
- **cadence**: monthly / quarterly
- **terms**: CC BY 4.0.
- **auth**: none
- **feeds**: `macro_series`

## `bls` - US Bureau of Labor Statistics (API v1)

- **trust**: official
- **url**: https://api.bls.gov/publicAPI/v1
- **provides**: CPI, payrolls, unemployment, wages, PPI.
- **cadence**: monthly
- **terms**: US public domain; v1 limits 25 queries/day, 10 years per query.
- **auth**: none
- **feeds**: `macro_series`

## `nyfed` - New York Fed markets data

- **trust**: official
- **url**: https://markets.newyorkfed.org
- **provides**: SOFR, EFFR and other reference rates.
- **cadence**: daily
- **terms**: Public.
- **auth**: none
- **feeds**: `macro_series`

## `boc` - Bank of Canada Valet

- **trust**: official
- **url**: https://www.bankofcanada.ca/valet
- **provides**: Canadian policy rate, yields, FX.
- **cadence**: daily
- **terms**: Bank of Canada terms.
- **auth**: none
- **feeds**: `macro_series`

## `boe` - Bank of England IADB

- **trust**: official
- **url**: https://www.bankofengland.co.uk/boeapps/database
- **provides**: Bank Rate, gilt yields, SONIA; Staff Working Papers (PDF, publications RSS) for research_reports.
- **cadence**: daily
- **terms**: BoE terms.
- **auth**: none
- **feeds**: `macro_series`

## `vndirect_widata_snapshot` - Vendor macro series snapshot (vn.*)

- **trust**: aggregator
- **url**: https://wichart.vn
- **provides**: Vietnam macro series (CPI, IIP, trade, FDI, credit, retail, interbank rates) up to the snapshot date.
- **cadence**: snapshot - not refreshed by this repo
- **terms**: Vendor data.
- **auth**: none
- **feeds**: `macro_series`

## `treasury` - US Treasury Daily Yield Curve

- **trust**: official
- **url**: https://home.treasury.gov/resource-center/data-chart-center/interest-rates
- **provides**: Nominal and real par yield curve, 1 month to 30 years.
- **cadence**: daily
- **terms**: US public domain.
- **auth**: none
- **feeds**: `macro_series`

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
- **feeds**: `equity_ohlcv_1d`, `classification`, `index_membership`

## `widata_snapshot` - Index valuation snapshot

- **trust**: aggregator
- **url**: https://wichart.vn
- **provides**: Index PE / PB / dividend yield history.
- **cadence**: snapshot - not refreshed by this repo
- **terms**: Vendor data.
- **auth**: none
- **feeds**: `index_valuation_1d`

## `jpx` - Japan Exchange Group (TOPIX weights, listed issues)

- **trust**: official
- **url**: https://www.jpx.co.jp/english/markets/indices/topix/
- **provides**: Weight of every TOPIX constituent and its TOPIX size tier (Core30, Large70, Mid400, Small 1, Small 2); the 33 / 17 sector classification of all domestic stocks.
- **cadence**: weights monthly; listed issues daily
- **terms**: Published by JPX for public use.
- **notes**: No free-float ratio file is published; the TOPIX weights are already float-adjusted.
- **auth**: none
- **feeds**: `classification`, `index_membership`

## `twse` - Taiwan Stock Exchange open data

- **trust**: official
- **url**: https://openapi.twse.com.tw
- **provides**: Issued shares and industry code of every listed company; foreign + mainland investors' holdings, headroom and legal limit per stock.
- **cadence**: daily
- **terms**: Government open data.
- **notes**: Dates in the ROC calendar (1151109 = 2026-11-09).
- **auth**: none
- **feeds**: `classification`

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
- **feeds**: `classification`, `index_membership`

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
- **feeds**: `classification`, `index_membership`

## `wiseindex` - WiseIndex / FnGuide (WICS sector indices)

- **trust**: aggregator
- **url**: https://www.wiseindex.com
- **provides**: Members of the 10 Korean WICS sector indices (KOSPI and KOSDAQ) with weight, market value and applied (float-adjusted) share count.
- **cadence**: daily
- **terms**: Public website data; research use.
- **notes**: KRX itself (KOSPI 200, KOSDAQ 150 weights, free-float ratio) requires a login, so these sector indices are the free route to Korean float-adjusted shares.
- **auth**: none
- **feeds**: `classification`, `index_membership`

## `hnx_vsd_notices` - HNX / VSDC / HOSE index review notices (snapshot)

- **trust**: official
- **url**: https://www.hnx.vn
- **provides**: Free-float and capping factors of VN30 / VNINDEX family, index membership history.
- **cadence**: snapshot - not refreshed by this repo
- **terms**: Public notices.
- **auth**: none
- **feeds**: `index_membership`, `free_float`

## `nikkei` - Nikkei Inc. (Nikkei Stock Average weights)

- **trust**: official
- **url**: https://indexes.nikkei.co.jp/en/nkave
- **provides**: The 225 constituents of the Nikkei Stock Average with their price-weighted share of the average.
- **cadence**: monthly
- **terms**: Published by the index owner for public use; the English CSV is blocked for scripts, the Japanese CSV is used.
- **auth**: none
- **feeds**: `index_membership`

## `csindex` - China Securities Index Co. (CSI) constituent and weight files

- **trust**: official
- **url**: https://www.csindex.com.cn
- **provides**: Constituents and weights of the CSI 300 / 500 / 1000 / 2000 / 800 / A500 / 100, SSE 50 / 180, STAR 50 and the SSE and CSI dividend indices.
- **cadence**: constituents on each review; weights at the last month-end
- **terms**: Published by the index provider for public use.
- **notes**: No free-float factor column is published (the weight is already float-adjusted).
- **auth**: none
- **feeds**: `index_membership`

## `ssga` - State Street SPDR ETF daily holdings

- **trust**: institutional
- **url**: https://www.ssga.com/us/en/intermediary/etfs
- **provides**: Holdings with weights and shares of SPY (S&P 500), MDY (S&P 400), SPSM (S&P 600) and DIA (Dow Jones Industrial Average).
- **cadence**: every trading day
- **terms**: Published by the ETF issuer; the ETF weights equal the index weights up to tracking and cash.
- **auth**: none
- **feeds**: `index_membership`

## `derived` - Derived inside data-harness

- **trust**: derived
- **provides**: Tables computed from other tables (ownership network from holders and subsidiaries).
- **cadence**: rebuilt on refresh
- **terms**: Inherits the terms of its inputs.
- **auth**: none
- **feeds**: `ownership_network_edges`, `ownership_network_nodes`
