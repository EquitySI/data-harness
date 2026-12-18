# Sources

Generated from `catalog/sources.yaml` by `dh skills generate`. Trust tiers: **official** (statistical office, central bank, exchange, regulator),
**institutional**, **aggregator** (vendor prices: research, cross-check before money decisions), **community** (reference only).
`auth: key` sources are skipped unless the environment variable is set; these variables (and `DH_SEC_CONTACT`) are the only configuration data-harness has.

| source | trust | auth | tables |
|---|---|---|---|
| [`bea`](#bea) | official | none | `macro_release_calendar` |
| [`binance`](#binance) | institutional | none | `crypto_derivatives_1d`, `crypto_funding_8h`, `crypto_ohlcv_1d`, `instruments` |
| [`bis`](#bis) | official | none | `macro_series`, `macro_series_meta`, `policy_rate_decisions`, `research_reports` |
| [`bls`](#bls) | official | none | `macro_release_calendar`, `macro_series`, `macro_series_meta` |
| [`boc`](#boc) | official | none | `macro_series`, `macro_series_meta`, `yield_curve_1d` |
| [`boe`](#boe) | official | none | `central_bank_comms`, `macro_series`, `macro_series_meta`, `news_articles`, `policy_rate_decisions`, `research_reports`, `yield_curve_1d` |
| [`boj`](#boj) | official | none | `central_bank_comms`, `news_articles`, `research_reports` |
| [`bybit`](#bybit) | institutional | none | `crypto_derivatives_1d` |
| [`cboe`](#cboe) | institutional | none | `options_summary_1d` |
| [`cftc`](#cftc) | official | none | `commodity_positioning_1w`, `news_articles`, `positioning_1w` |
| [`csindex`](#csindex) | official | none | `index_membership`, `index_weights` |
| [`deribit`](#deribit) | institutional | none | `options_summary_1d` |
| [`derived`](#derived) | derived | none | `ownership_network_edges`, `ownership_network_nodes` |
| [`eastmoney`](#eastmoney) | aggregator | none | `classification`, `earnings_events`, `fundamental_facts`, `share_structure` |
| [`ecb`](#ecb) | official | none | `central_bank_comms`, `macro_series`, `macro_series_meta`, `news_articles`, `research_reports`, `yield_curve_1d` |
| [`eia`](#eia) | official | none | `commodity_fundamentals` |
| [`eurostat`](#eurostat) | official | none | `macro_release_calendar`, `macro_series`, `macro_series_meta` |
| [`exchange_listings`](#exchange_listings) | official | none | `classification`, `equity_ohlcv_1d`, `instruments` |
| [`federalreserve.gov`](#federalreserve.gov) | official | none | `central_bank_comms`, `policy_rate_decisions`, `research_reports` |
| [`finra`](#finra) | official | none | `short_interest` |
| [`fred`](#fred) | official | key | `macro_series`, `macro_series_meta`, `policy_rate_decisions` |
| [`hkex`](#hkex) | official | none | `investor_flow_1d`, `news_articles` |
| [`hn_algolia`](#hn_algolia) | community | none | `text_posts` |
| [`hnx_vsd_notices`](#hnx_vsd_notices) | official | none | `free_float`, `index_membership`, `index_rebalance_events` |
| [`jpx`](#jpx) | official | none | `classification`, `delisting_events`, `index_membership`, `index_weights`, `news_articles` |
| [`ken_french`](#ken_french) | institutional | none | `factor_returns_1d` |
| [`mastodon`](#mastodon) | community | none | `text_posts` |
| [`mof_jgb`](#mof_jgb) | official | none | `yield_curve_1d` |
| [`nasdaq`](#nasdaq) | official | none | `classification`, `index_membership` |
| [`nikkei`](#nikkei) | official | none | `index_membership`, `index_weights` |
| [`nyfed`](#nyfed) | official | none | `macro_series`, `macro_series_meta` |
| [`oecd`](#oecd) | official | none | `macro_series` |
| [`okx`](#okx) | institutional | none | `crypto_derivatives_1d` |
| [`sbv`](#sbv) | official | none | `central_bank_comms` |
| [`screener`](#screener) | aggregator | none | `equity_ohlcv_1d`, `instruments` |
| [`sec_edgar`](#sec_edgar) | official | none | `delisting_events`, `earnings_events`, `filing_documents`, `filings`, `insider_trades`, `institutional_holdings`, `news_articles` |
| [`sec_xbrl`](#sec_xbrl) | official | none | `earnings_events`, `fundamental_concepts`, `fundamental_facts`, `share_structure` |
| [`sfc_hk`](#sfc_hk) | official | none | `short_interest` |
| [`sse`](#sse) | official | none | `classification` |
| [`ssga`](#ssga) | institutional | none | `index_membership`, `index_weights`, `institutional_holdings` |
| [`stackexchange`](#stackexchange) | community | none | `text_posts` |
| [`szse`](#szse) | official | none | `classification`, `index_membership`, `share_structure` |
| [`tdnet`](#tdnet) | official | none | `earnings_events` |
| [`tpex`](#tpex) | official | none | `classification`, `index_membership` |
| [`treasury`](#treasury) | official | none | `macro_series`, `yield_curve_1d` |
| [`truth_social_archive`](#truth_social_archive) | community | none | `text_posts` |
| [`twse`](#twse) | official | none | `classification`, `investor_flow_1d`, `share_structure`, `short_interest` |
| [`usda_wasde`](#usda_wasde) | official | none | `commodity_fundamentals` |
| [`vietstock_snapshot`](#vietstock_snapshot) | aggregator | none | `earnings_events`, `fundamental_facts` |
| [`vndirect`](#vndirect) | aggregator | none | `capital_events`, `classification`, `classification_nodes`, `delisting_events`, `earnings_events`, `equity_ohlcv_1d`, `etf_ohlcv_1d`, `foreign_flow_1d`, `fundamental_concepts`, `fundamental_facts`, `fundamental_ratios`, `future_ohlcv_1d`, `index_ohlcv_1d`, `instruments`, `news_articles`, `options_summary_1d`, `order_flow_1d`, `ownership_holders`, `ownership_subsidiaries` |
| [`vndirect_widata_snapshot`](#vndirect_widata_snapshot) | aggregator | none | `macro_series`, `macro_series_meta` |
| [`widata_snapshot`](#widata_snapshot) | aggregator | none | `index_valuation_1d` |
| [`wikipedia`](#wikipedia) | community | none | `classification`, `equity_ohlcv_1d`, `index_membership`, `index_rebalance_events`, `instruments` |
| [`wiseindex`](#wiseindex) | aggregator | none | `classification`, `index_membership`, `index_weights` |
| [`worldbank`](#worldbank) | official | none | `macro_series`, `macro_series_meta` |
| [`worldbank_docs`](#worldbank_docs) | official | none | `research_reports` |
| [`worldbank_pinksheet`](#worldbank_pinksheet) | official | none | `macro_series`, `macro_series_meta` |
| [`yahoo`](#yahoo) | aggregator | none | `classification`, `corporate_actions`, `crypto_ohlcv_1d`, `equity_ohlcv_1d`, `etf_ohlcv_1d`, `fundamental_facts`, `fundamental_snapshot`, `future_ohlcv_1d`, `fx_ohlcv_1d`, `index_ohlcv_1d`, `instruments`, `share_structure` |

<a id="bea"></a>
## `bea` - US Bureau of Economic Analysis (release schedule)

- **trust**: official
- **url**: https://www.bea.gov/news/schedule/full
- **provides**: Official release dates and times (US/Eastern) for GDP, Personal Income/PCE, and International Trade releases.
- **cadence**: annual schedule updated as releases occur
- **terms**: US public domain.
- **auth**: none
- **tables**: `macro_release_calendar`

<a id="binance"></a>
## `binance` - Binance public market data

- **trust**: institutional
- **url**: https://api.binance.com
- **provides**: Spot daily klines (top-100 USDT pairs) and USD-M perpetual funding rates.
- **cadence**: daily / every 8 hours
- **terms**: Public endpoints; rate limited.
- **auth**: none
- **tables**: `crypto_derivatives_1d`, `crypto_funding_8h`, `crypto_ohlcv_1d`, `instruments`

<a id="bis"></a>
## `bis` - Bank for International Settlements bulk data

- **trust**: official
- **url**: https://data.bis.org
- **provides**: Policy rates, effective exchange rates, credit to the private sector, property prices, debt service ratios, cross-border banking; BIS Working Papers (PDF, RSS) for research_reports.
- **cadence**: monthly / quarterly
- **terms**: BIS terms of use (attribution).
- **auth**: none
- **tables**: `macro_series`, `macro_series_meta`, `policy_rate_decisions`, `research_reports`

<a id="bls"></a>
## `bls` - US Bureau of Labor Statistics (API v1)

- **trust**: official
- **url**: https://api.bls.gov/publicAPI/v1
- **provides**: CPI, payrolls, unemployment, wages, PPI.
- **cadence**: monthly
- **terms**: US public domain; v1 limits 25 queries/day, 10 years per query.
- **auth**: none
- **tables**: `macro_release_calendar`, `macro_series`, `macro_series_meta`

<a id="boc"></a>
## `boc` - Bank of Canada Valet

- **trust**: official
- **url**: https://www.bankofcanada.ca/valet
- **provides**: Canadian policy rate, yields, FX.
- **cadence**: daily
- **terms**: Bank of Canada terms.
- **auth**: none
- **tables**: `macro_series`, `macro_series_meta`, `yield_curve_1d`

<a id="boe"></a>
## `boe` - Bank of England IADB

- **trust**: official
- **url**: https://www.bankofengland.co.uk/boeapps/database
- **provides**: Bank Rate, gilt yields, SONIA; Staff Working Papers (PDF, publications RSS) for research_reports.
- **cadence**: daily
- **terms**: BoE terms.
- **auth**: none
- **tables**: `central_bank_comms`, `macro_series`, `macro_series_meta`, `news_articles`, `policy_rate_decisions`, `research_reports`, `yield_curve_1d`

<a id="boj"></a>
## `boj` - Bank of Japan (What's New & Monetary Policy)

- **trust**: official
- **url**: https://www.boj.or.jp/en/
- **provides**: Official Bank of Japan announcements, monetary policy releases, and speeches RSS; Working Papers and BOJ Reviews (PDF) for research_reports.
- **cadence**: per release / meeting
- **terms**: Public central bank releases.
- **auth**: none
- **tables**: `central_bank_comms`, `news_articles`, `research_reports`

<a id="bybit"></a>
## `bybit` - Bybit Public Market Data API

- **trust**: institutional
- **url**: https://api.bybit.com
- **provides**: Linear perpetual daily open interest and long/short account ratios for major crypto assets.
- **cadence**: daily
- **terms**: Public endpoints; rate limited.
- **auth**: none
- **tables**: `crypto_derivatives_1d`

<a id="cboe"></a>
## `cboe` - Cboe Global Markets (Volatility Indices & Put/Call Ratios)

- **trust**: institutional
- **url**: https://www.cboe.com/us/indices/
- **provides**: Daily VIX, VIX9D, VIX3M, VIX6M historical volatility term structure and total/equity/index Put-Call Ratio CSVs.
- **cadence**: daily
- **terms**: Public historical index/volume CSVs for research use.
- **auth**: none
- **tables**: `options_summary_1d`

<a id="cftc"></a>
## `cftc` - CFTC Commitments of Traders

- **trust**: official
- **url**: https://www.cftc.gov/MarketReports/CommitmentsofTraders
- **provides**: Traders in Financial Futures (financial) and Disaggregated Futures-Only (energy, metals, agriculture) positions by trader class.
- **cadence**: weekly (Friday 15:30 New York for Tuesday positions)
- **terms**: US public domain.
- **auth**: none
- **tables**: `commodity_positioning_1w`, `news_articles`, `positioning_1w`

<a id="csindex"></a>
## `csindex` - China Securities Index Co. (CSI) constituent and weight files

- **trust**: official
- **url**: https://www.csindex.com.cn
- **provides**: Constituents and weights of the CSI 300 / 500 / 1000 / 2000 / 800 / A500 / 100, SSE 50 / 180, STAR 50 and the SSE and CSI dividend indices.
- **cadence**: constituents on each review; weights at the last month-end
- **terms**: Published by the index provider for public use.
- **notes**: No free-float factor column is published (the weight is already float-adjusted).
- **auth**: none
- **tables**: `index_membership`, `index_weights`

<a id="deribit"></a>
## `deribit` - Deribit Public API (Crypto Implied Volatility DVOL)

- **trust**: institutional
- **url**: https://www.deribit.com
- **provides**: Daily BTC and ETH Deribit Volatility Index (DVOL) OHLC implied volatility series.
- **cadence**: daily
- **terms**: Public market data API; rate limited.
- **auth**: none
- **tables**: `options_summary_1d`

<a id="derived"></a>
## `derived` - Derived inside data-harness

- **trust**: derived
- **provides**: Tables computed from other tables (ownership network from holders and subsidiaries).
- **cadence**: rebuilt on refresh
- **terms**: Inherits the terms of its inputs.
- **auth**: none
- **tables**: `ownership_network_edges`, `ownership_network_nodes`

<a id="eastmoney"></a>
## `eastmoney` - Eastmoney quote lists (push2)

- **trust**: aggregator
- **url**: https://push2.eastmoney.com
- **provides**: Total shares, tradable shares, market cap and industry of every stock listed in China A, Hong Kong and the US.
- **cadence**: real time
- **terms**: Public website API; research use only, can change without notice.
- **notes**: Chinese labels; tradable shares for US and some HK names equal total shares (no float concept).
- **auth**: none
- **tables**: `classification`, `earnings_events`, `fundamental_facts`, `share_structure`

<a id="ecb"></a>
## `ecb` - ECB Data Portal

- **trust**: official
- **url**: https://data-api.ecb.europa.eu
- **provides**: Euro-area rates, money supply, HICP, exchange rates; ECB Working Paper Series (PDF, RSS) for research_reports.
- **cadence**: daily-monthly
- **terms**: ECB reuse policy (attribution).
- **auth**: none
- **tables**: `central_bank_comms`, `macro_series`, `macro_series_meta`, `news_articles`, `research_reports`, `yield_curve_1d`

<a id="eia"></a>
## `eia` - US Energy Information Administration (Weekly Petroleum & Natural Gas Storage)

- **trust**: official
- **url**: https://www.eia.gov
- **provides**: Official weekly US crude oil stocks, Cushing OK stocks, gasoline/distillate inventories, US crude production, refinery utilization, and weekly natural gas storage XLS reports.
- **cadence**: weekly (Wednesdays 10:30 ET petroleum, Thursdays 10:30 ET natural gas)
- **terms**: US public domain.
- **auth**: none
- **tables**: `commodity_fundamentals`

<a id="eurostat"></a>
## `eurostat` - Eurostat dissemination API

- **trust**: official
- **url**: https://ec.europa.eu/eurostat
- **provides**: Euro-area and EU country GDP, HICP, unemployment, industrial production; the Euro-indicators release calendar (JSON feed /eurostat/o/calendars/eventsJson).
- **cadence**: monthly / quarterly
- **terms**: CC BY 4.0.
- **auth**: none
- **tables**: `macro_release_calendar`, `macro_series`, `macro_series_meta`

<a id="exchange_listings"></a>
## `exchange_listings` - Official exchange and regulator listings

- **trust**: official
- **url**: https://www.nasdaqtrader.com/trader.aspx?id=symboldirdefs
- **provides**: Complete lists of ordinary shares of the exchange - Nasdaq Trader symbol directory (all US exchanges), Japan Exchange Group (Prime / Standard / Growth), Taiwan Stock Exchange and Taipei Exchange open data, ASX listed companies, Korea Exchange KIND (KOSPI / KOSDAQ), Shenzhen Stock Exchange.
- **cadence**: on every equity refresh (the lists change daily)
- **terms**: Published by the exchanges for public use; reference data only (prices come from the price source of the table).
- **notes**: A listed symbol that the price vendor has no bars for is not asked again for 30 days.
- **auth**: none
- **tables**: `classification`, `equity_ohlcv_1d`, `instruments`

<a id="federalreserve.gov"></a>
## `federalreserve.gov` - Federal Reserve Board

- **trust**: official
- **url**: https://www.federalreserve.gov
- **provides**: FOMC statements and other communications (JSON feeds), policy-rate decisions parsed from statement text; FEDS working papers (PDF, RSS) for research_reports.
- **cadence**: per meeting
- **terms**: US public domain.
- **auth**: none
- **tables**: `central_bank_comms`, `policy_rate_decisions`, `research_reports`

<a id="finra"></a>
## `finra` - FINRA Reg SHO Daily Short Sale Volume

- **trust**: official
- **url**: https://www.finra.org/finra-data/browse-catalog/short-sale-volume-data
- **provides**: Daily consolidated NMS short sale volume, short-exempt volume, and total reported volume per US ticker.
- **cadence**: daily after market close
- **terms**: Public regulatory market data published by FINRA.
- **auth**: none
- **tables**: `short_interest`

<a id="fred"></a>
## `fred` - St. Louis Fed FRED API

- **trust**: official
- **url**: https://fred.stlouisfed.org/docs/api/fred/
- **provides**: Optional series listed in catalog/universes/fred.yaml (WTI, Brent, Henry Hub, gasoline, payrolls, CPI, credit spreads...).
- **cadence**: daily-monthly
- **terms**: Free key, FRED terms of use; some series carry third-party copyright.
- **notes**: Skipped silently when the key is absent; the legacy FRED-derived series stay in the lake but cannot be refreshed without it.
- **auth**: key - environment: `DH_FRED_API_KEY`
- **tables**: `macro_series`, `macro_series_meta`, `policy_rate_decisions`

<a id="hkex"></a>
## `hkex` - Hong Kong Exchanges and Clearing (Stock Connect & News)

- **trust**: official
- **url**: https://www.hkex.com.hk
- **provides**: Daily Stock Connect (SSE/SZSE Northbound and HKEX Southbound) top active stocks buy/sell flows and official HKEX news releases RSS.
- **cadence**: daily
- **terms**: Public exchange market statistics and news releases.
- **auth**: none
- **tables**: `investor_flow_1d`, `news_articles`

<a id="hn_algolia"></a>
## `hn_algolia` - Hacker News (Algolia API)

- **trust**: community
- **url**: https://hn.algolia.com/api
- **provides**: Stories and comments matching market topics.
- **cadence**: continuous
- **terms**: Public API, rate limited.
- **auth**: none
- **tables**: `text_posts`

<a id="hnx_vsd_notices"></a>
## `hnx_vsd_notices` - HNX / VSDC / HOSE index review notices (snapshot)

- **trust**: official
- **url**: https://www.hnx.vn
- **provides**: Free-float and capping factors of VN30 / VNINDEX family, index membership history.
- **cadence**: snapshot - not refreshed by this repo
- **terms**: Public notices.
- **auth**: none
- **tables**: `free_float`, `index_membership`, `index_rebalance_events`

<a id="jpx"></a>
## `jpx` - Japan Exchange Group (TOPIX weights, listed issues)

- **trust**: official
- **url**: https://www.jpx.co.jp/english/markets/indices/topix/
- **provides**: Weight of every TOPIX constituent and its TOPIX size tier (Core30, Large70, Mid400, Small 1, Small 2); the 33 / 17 sector classification of all domestic stocks.
- **cadence**: weights monthly; listed issues daily
- **terms**: Published by JPX for public use.
- **notes**: No free-float ratio file is published; the TOPIX weights are already float-adjusted.
- **auth**: none
- **tables**: `classification`, `delisting_events`, `index_membership`, `index_weights`, `news_articles`

<a id="ken_french"></a>
## `ken_french` - Kenneth French Data Library

- **trust**: institutional
- **url**: https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html
- **provides**: Fama-French 3/5 factors and momentum for US, Europe, Japan, Asia-Pacific ex Japan, North America.
- **cadence**: monthly (daily factors, published with ~1-2 month lag)
- **terms**: Free for research with attribution.
- **auth**: none
- **tables**: `factor_returns_1d`

<a id="mastodon"></a>
## `mastodon` - Mastodon public timelines

- **trust**: community
- **url**: https://mastodon.social
- **provides**: Public posts with finance hashtags.
- **cadence**: continuous
- **terms**: Public timelines; respect instance rules.
- **auth**: none
- **tables**: `text_posts`

<a id="mof_jgb"></a>
## `mof_jgb` - Japan Ministry of Finance (JGB Interest Rate Historical CSV)

- **trust**: official
- **url**: https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/
- **provides**: Official daily Japanese Government Bond (JGB) par yield curve across 1Y to 40Y tenors since 1974.
- **cadence**: daily
- **terms**: Government open data (Japan MoF).
- **auth**: none
- **tables**: `yield_curve_1d`

<a id="nasdaq"></a>
## `nasdaq` - Nasdaq quote API (Nasdaq-100 list, stock screener)

- **trust**: official
- **url**: https://api.nasdaq.com
- **provides**: The Nasdaq-100 member list; sector and industry of every US-listed stock.
- **cadence**: daily
- **terms**: Public website API of the exchange and index owner; research use, can change without notice.
- **auth**: none
- **tables**: `classification`, `index_membership`

<a id="nikkei"></a>
## `nikkei` - Nikkei Inc. (Nikkei Stock Average weights)

- **trust**: official
- **url**: https://indexes.nikkei.co.jp/en/nkave
- **provides**: The 225 constituents of the Nikkei Stock Average with their price-weighted share of the average.
- **cadence**: monthly
- **terms**: Published by the index owner for public use; the English CSV is blocked for scripts, the Japanese CSV is used.
- **auth**: none
- **tables**: `index_membership`, `index_weights`

<a id="nyfed"></a>
## `nyfed` - New York Fed markets data

- **trust**: official
- **url**: https://markets.newyorkfed.org
- **provides**: SOFR, EFFR and other reference rates.
- **cadence**: daily
- **terms**: Public.
- **auth**: none
- **tables**: `macro_series`, `macro_series_meta`

<a id="oecd"></a>
## `oecd` - OECD Data Explorer (SDMX API)

- **trust**: official
- **url**: https://sdmx.oecd.org/public/rest
- **provides**: Monthly harmonised unemployment rate, CPI inflation (year on year) and the composite leading indicator for OECD members and key partners, from 1990.
- **cadence**: monthly, 3-6 weeks after the reference month
- **terms**: OECD terms and conditions (attribution).
- **notes**: One bulk request per dataflow (the API is rate limited).
- **auth**: none
- **tables**: `macro_series`

<a id="okx"></a>
## `okx` - OKX Public Market Data API

- **trust**: institutional
- **url**: https://www.okx.com
- **provides**: Perpetual swap daily open interest and derivatives positioning statistics for major crypto assets.
- **cadence**: daily
- **terms**: Public endpoints; rate limited.
- **auth**: none
- **tables**: `crypto_derivatives_1d`

<a id="sbv"></a>
## `sbv` - State Bank of Vietnam (Ngân hàng Nhà nước Việt Nam) portal

- **trust**: official
- **url**: https://sbv.gov.vn/vi/thong-cao-bao-chi
- **provides**: Press releases (Thông cáo báo chí) with attached PDFs, including the weekly foreign-exchange and interbank market review.
- **cadence**: weekly / per release
- **terms**: Public central bank releases.
- **auth**: none
- **tables**: `central_bank_comms`

<a id="screener"></a>
## `screener` - Yahoo Finance screener (whole-exchange company lists)

- **trust**: aggregator
- **url**: https://finance.yahoo.com/research-hub/screener/
- **provides**: Every listed company with a market cap on exchanges that have no reachable official list - Hong Kong, India (NSE, BSE), London, Xetra, Euronext Paris / Amsterdam / Brussels / Lisbon / Dublin, Milan, Madrid, Nordics, SIX, Toronto, TSX Venture and CSE, Sao Paulo, Mexico, Johannesburg, Singapore, Malaysia, Thailand, Indonesia, Tel Aviv, Istanbul, Warsaw, Athens, Budapest, Prague, Shanghai, New Zealand, Saudi Arabia, Buenos Aires, Santiago, Colombia.
- **cadence**: on every equity refresh
- **terms**: Personal / research use only; unofficial API, can change or throttle without notice.
- **notes**: Warrants, certificates and other derivatives that Yahoo labels as equities have no market cap and are excluded. Where an official list is reachable (US, JP, TW, AU, KR, CN-Shenzhen) that list is used instead.
- **auth**: none
- **tables**: `equity_ohlcv_1d`, `instruments`

<a id="sec_edgar"></a>
## `sec_edgar` - SEC EDGAR submissions

- **trust**: official
- **url**: https://data.sec.gov/submissions
- **provides**: 8-K filing index (acceptance time, items).
- **cadence**: real time
- **terms**: SEC fair access - at most 10 requests/second; an optional contact string (DH_SEC_CONTACT) is added to the User-Agent.
- **auth**: none - environment: `DH_SEC_CONTACT`
- **tables**: `delisting_events`, `earnings_events`, `filing_documents`, `filings`, `insider_trades`, `institutional_holdings`, `news_articles`

<a id="sec_xbrl"></a>
## `sec_xbrl` - SEC EDGAR XBRL company facts

- **trust**: official
- **url**: https://data.sec.gov/api/xbrl/companyfacts
- **provides**: As-reported US-GAAP financial statement facts with filing dates, per company; cover-page shares outstanding and public float of every filer (dei frames).
- **cadence**: when companies file
- **terms**: SEC fair access.
- **auth**: none - environment: `DH_SEC_CONTACT`
- **tables**: `earnings_events`, `fundamental_concepts`, `fundamental_facts`, `share_structure`

<a id="sfc_hk"></a>
## `sfc_hk` - Hong Kong Securities and Futures Commission (Short Position Reporting)

- **trust**: official
- **url**: https://www.sfc.hk/en/Regulatory-functions/Market/Short-position-reporting/Aggregated-reportable-short-positions-of-specified-shares
- **provides**: Weekly aggregated reportable short positions (shares and HKD value) for specified Hong Kong listed stocks.
- **cadence**: weekly (published with ~1 week lag)
- **terms**: Public regulatory disclosures.
- **auth**: none
- **tables**: `short_interest`

<a id="sse"></a>
## `sse` - Shanghai Stock Exchange (stock list)

- **trust**: official
- **url**: https://www.sse.com.cn
- **provides**: CSRC industry of every Shanghai A-share company.
- **cadence**: daily
- **terms**: Published by the exchange for public use (needs the exchange's own page as Referer).
- **auth**: none
- **tables**: `classification`

<a id="ssga"></a>
## `ssga` - State Street SPDR ETF daily holdings

- **trust**: institutional
- **url**: https://www.ssga.com/us/en/intermediary/etfs
- **provides**: Holdings with weights and shares of SPY (S&P 500), MDY (S&P 400), SPSM (S&P 600) and DIA (Dow Jones Industrial Average).
- **cadence**: every trading day
- **terms**: Published by the ETF issuer; the ETF weights equal the index weights up to tracking and cash.
- **auth**: none
- **tables**: `index_membership`, `index_weights`, `institutional_holdings`

<a id="stackexchange"></a>
## `stackexchange` - Stack Exchange API

- **trust**: community
- **url**: https://api.stackexchange.com
- **provides**: Questions from quantitative finance and personal finance sites.
- **cadence**: continuous
- **terms**: CC BY-SA; 300 requests/day anonymous.
- **auth**: none
- **tables**: `text_posts`

<a id="szse"></a>
## `szse` - Shenzhen Stock Exchange (index constituents, A-share list)

- **trust**: official
- **url**: https://www.szse.cn
- **provides**: Constituents of the SZSE Component, ChiNext, SZSE 100 and ChiNext 50 indices; A-share total and tradable shares and the CSRC industry of every Shenzhen company.
- **cadence**: daily
- **terms**: Published by the exchange for public use.
- **auth**: none
- **tables**: `classification`, `index_membership`, `share_structure`

<a id="tdnet"></a>
## `tdnet` - TSE TDnet timely disclosure lists (Japan Exchange Group)

- **trust**: official
- **url**: https://www.release.tdnet.info/inbs/I_list_001_YYYYMMDD.html
- **provides**: Daily list of timely disclosures of Tokyo-listed companies with the release time (JST) and title; earnings releases (決算短信) give the exact publication timestamp.
- **cadence**: daily; roughly one month of history
- **terms**: Published by JPX for public viewing; only the last ~30 days stay online.
- **auth**: none
- **tables**: `earnings_events`

<a id="tpex"></a>
## `tpex` - Taipei Exchange open data

- **trust**: official
- **url**: https://www.tpex.org.tw/openapi/
- **provides**: Constituents of the TPEx indices, issued shares, foreign + mainland holdings and industry code of every OTC company.
- **cadence**: daily
- **terms**: Government open data.
- **auth**: none
- **tables**: `classification`, `index_membership`

<a id="treasury"></a>
## `treasury` - US Treasury Daily Yield Curve

- **trust**: official
- **url**: https://home.treasury.gov/resource-center/data-chart-center/interest-rates
- **provides**: Nominal and real par yield curve, 1 month to 30 years.
- **cadence**: daily
- **terms**: US public domain.
- **auth**: none
- **tables**: `macro_series`, `yield_curve_1d`

<a id="truth_social_archive"></a>
## `truth_social_archive` - CNN Truth Social archive

- **trust**: community
- **url**: https://ix.cnn.io/data/truth-social
- **provides**: Public posts of a public political account as mirrored by a news archive.
- **cadence**: hourly
- **terms**: Public archive; check redistribution terms before sharing.
- **auth**: none
- **tables**: `text_posts`

<a id="twse"></a>
## `twse` - Taiwan Stock Exchange open data

- **trust**: official
- **url**: https://openapi.twse.com.tw
- **provides**: Issued shares and industry code of every listed company; foreign + mainland investors' holdings, headroom and legal limit per stock.
- **cadence**: daily
- **terms**: Government open data.
- **notes**: Dates in the ROC calendar (1151109 = 2026-11-09).
- **auth**: none
- **tables**: `classification`, `investor_flow_1d`, `share_structure`, `short_interest`

<a id="usda_wasde"></a>
## `usda_wasde` - USDA World Agricultural Supply and Demand Estimates (WASDE) via ESMIS

- **trust**: official
- **url**: https://esmis.nal.usda.gov/publication/world-agricultural-supply-and-demand-estimates
- **provides**: Monthly WASDE PDF reports; US wheat, corn and soybean supply and use tables (million bushels) read through pdf_preprocess + anymd and checked against a vision reading of the page images.
- **cadence**: monthly (around the 10th, 12:00 America/New_York)
- **terms**: US government work, public domain.
- **auth**: none
- **tables**: `commodity_fundamentals`

<a id="vietstock_snapshot"></a>
## `vietstock_snapshot` - Vendor results-announcement snapshot

- **trust**: aggregator
- **url**: https://vietstock.vn
- **provides**: Dates when Vietnamese companies announced results (basis=results_announcement).
- **cadence**: snapshot - not refreshed by this repo
- **terms**: Vendor data.
- **auth**: none
- **tables**: `earnings_events`, `fundamental_facts`

<a id="vndirect"></a>
## `vndirect` - VNDirect finfo / dchart / widata APIs

- **trust**: aggregator
- **url**: https://finfo-api.vndirect.com.vn
- **provides**: Vietnam stocks, indices, VN30F1M, financial statements with publication timestamps, ratios, foreign and order flow, shareholders, subsidiaries, capital events, ICB classification.
- **cadence**: daily; statements when published
- **terms**: Public endpoints used by the broker's website; research use, no redistribution.
- **auth**: none
- **tables**: `capital_events`, `classification`, `classification_nodes`, `delisting_events`, `earnings_events`, `equity_ohlcv_1d`, `etf_ohlcv_1d`, `foreign_flow_1d`, `fundamental_concepts`, `fundamental_facts`, `fundamental_ratios`, `future_ohlcv_1d`, `index_ohlcv_1d`, `instruments`, `news_articles`, `options_summary_1d`, `order_flow_1d`, `ownership_holders`, `ownership_subsidiaries`

<a id="vndirect_widata_snapshot"></a>
## `vndirect_widata_snapshot` - Vendor macro series snapshot (vn.*)

- **trust**: aggregator
- **url**: https://wichart.vn
- **provides**: Vietnam macro series (CPI, IIP, trade, FDI, credit, retail, interbank rates) up to the snapshot date.
- **cadence**: snapshot - not refreshed by this repo
- **terms**: Vendor data.
- **auth**: none
- **tables**: `macro_series`, `macro_series_meta`

<a id="widata_snapshot"></a>
## `widata_snapshot` - Index valuation snapshot

- **trust**: aggregator
- **url**: https://wichart.vn
- **provides**: Index PE / PB / dividend yield history.
- **cadence**: snapshot - not refreshed by this repo
- **terms**: Vendor data.
- **auth**: none
- **tables**: `index_valuation_1d`

<a id="wikipedia"></a>
## `wikipedia` - Wikipedia constituent lists

- **trust**: community
- **url**: https://en.wikipedia.org
- **provides**: Current members of 35 indices (S&P 500, FTSE 100, DAX, MDAX, CAC 40, CAC Next 20, AEX, IBEX 35, FTSE MIB, SMI, OMXS30, OMXC25, OMXH25, OBX, BEL 20, ISEQ 20, EURO STOXX 50, HSI, HSCEI, Nifty 50, Nifty Next 50, Sensex, ASX 200, NZX 50, TSX 60, KOSPI 200, STI, CSI 300, SET50, LQ45, KLCI, TA-35, Bovespa).
- **cadence**: on refresh (current membership only; no history)
- **terms**: CC BY-SA.
- **auth**: none
- **tables**: `classification`, `equity_ohlcv_1d`, `index_membership`, `index_rebalance_events`, `instruments`

<a id="wiseindex"></a>
## `wiseindex` - WiseIndex / FnGuide (WICS sector indices)

- **trust**: aggregator
- **url**: https://www.wiseindex.com
- **provides**: Members of the 10 Korean WICS sector indices (KOSPI and KOSDAQ) with weight, market value and applied (float-adjusted) share count.
- **cadence**: daily
- **terms**: Public website data; research use.
- **notes**: KRX itself (KOSPI 200, KOSDAQ 150 weights, free-float ratio) requires a login, so these sector indices are the free route to Korean float-adjusted shares.
- **auth**: none
- **tables**: `classification`, `index_membership`, `index_weights`

<a id="worldbank"></a>
## `worldbank` - World Bank Open Data API

- **trust**: official
- **url**: https://api.worldbank.org/v2
- **provides**: ~30 annual development indicators for ~190 countries (GDP, inflation, unemployment, trade, debt).
- **cadence**: annual, ~9 months lag
- **terms**: CC BY 4.0.
- **auth**: none
- **tables**: `macro_series`, `macro_series_meta`

<a id="worldbank_docs"></a>
## `worldbank_docs` - World Bank Documents & Reports API

- **trust**: official
- **url**: https://search.worldbank.org/api/v2/wds
- **provides**: Public World Bank Policy Research Working Papers, Commodity Markets Outlooks, and macro reports with full PDF links.
- **cadence**: continuous
- **terms**: CC BY 4.0 / World Bank Open Knowledge.
- **auth**: none
- **tables**: `research_reports`

<a id="worldbank_pinksheet"></a>
## `worldbank_pinksheet` - World Bank Commodity Price Data (The Pink Sheet)

- **trust**: official
- **url**: https://www.worldbank.org/en/research/commodity-markets
- **provides**: ~70 monthly commodity prices since 1960 - crude oil (Brent, WTI, Dubai), coal, natural gas (US, Europe), LNG, gold, silver, platinum, copper, aluminium, grains, oils, softs, fertilisers.
- **cadence**: monthly, published on the 2nd-3rd business day of the next month
- **terms**: CC BY 4.0.
- **auth**: none
- **tables**: `macro_series`, `macro_series_meta`

<a id="yahoo"></a>
## `yahoo` - Yahoo Finance (via yfinance)

- **trust**: aggregator
- **url**: https://finance.yahoo.com
- **provides**: Daily OHLCV for stocks, indices, ETFs, FX, futures, crypto; dividends and splits; company info snapshot (sector, market cap, ratios).
- **cadence**: daily after the close (incomplete current-day bars are dropped)
- **terms**: Personal / research use only; unofficial API, can change or throttle without notice.
- **notes**: Quotes of some exchanges are in minor units (GBp, ZAc, ILa); see instruments.currency.
- **auth**: none
- **tables**: `classification`, `corporate_actions`, `crypto_ohlcv_1d`, `equity_ohlcv_1d`, `etf_ohlcv_1d`, `fundamental_facts`, `fundamental_snapshot`, `future_ohlcv_1d`, `fx_ohlcv_1d`, `index_ohlcv_1d`, `instruments`, `share_structure`
