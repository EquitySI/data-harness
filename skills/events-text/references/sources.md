# Sources of `events-text`

Generated from `catalog/sources.yaml`. `auth: key` sources are skipped unless the environment variable is set;
these variables (and `DH_SEC_CONTACT`) are the only configuration data-harness has.

## `federalreserve.gov` - Federal Reserve Board

- **trust**: official
- **url**: https://www.federalreserve.gov
- **provides**: FOMC statements and other communications (JSON feeds), policy-rate decisions parsed from statement text; FEDS working papers (PDF, RSS) for research_reports.
- **cadence**: per meeting
- **terms**: US public domain.
- **auth**: none
- **feeds**: `central_bank_comms`, `research_reports`

## `ecb` - ECB Data Portal

- **trust**: official
- **url**: https://data-api.ecb.europa.eu
- **provides**: Euro-area rates, money supply, HICP, exchange rates; ECB Working Paper Series (PDF, RSS) for research_reports.
- **cadence**: daily-monthly
- **terms**: ECB reuse policy (attribution).
- **auth**: none
- **feeds**: `central_bank_comms`, `news_articles`, `research_reports`

## `boe` - Bank of England IADB

- **trust**: official
- **url**: https://www.bankofengland.co.uk/boeapps/database
- **provides**: Bank Rate, gilt yields, SONIA; Staff Working Papers (PDF, publications RSS) for research_reports.
- **cadence**: daily
- **terms**: BoE terms.
- **auth**: none
- **feeds**: `central_bank_comms`, `news_articles`, `research_reports`

## `boj` - Bank of Japan (What's New & Monetary Policy)

- **trust**: official
- **url**: https://www.boj.or.jp/en/
- **provides**: Official Bank of Japan announcements, monetary policy releases, and speeches RSS; Working Papers and BOJ Reviews (PDF) for research_reports.
- **cadence**: per release / meeting
- **terms**: Public central bank releases.
- **auth**: none
- **feeds**: `central_bank_comms`, `news_articles`, `research_reports`

## `sbv` - State Bank of Vietnam (Ngân hàng Nhà nước Việt Nam) portal

- **trust**: official
- **url**: https://sbv.gov.vn/vi/thong-cao-bao-chi
- **provides**: Press releases (Thông cáo báo chí) with attached PDFs, including the weekly foreign-exchange and interbank market review.
- **cadence**: weekly / per release
- **terms**: Public central bank releases.
- **auth**: none
- **feeds**: `central_bank_comms`

## `sec_edgar` - SEC EDGAR submissions

- **trust**: official
- **url**: https://data.sec.gov/submissions
- **provides**: 8-K filing index (acceptance time, items).
- **cadence**: real time
- **terms**: SEC fair access - at most 10 requests/second; an optional contact string (DH_SEC_CONTACT) is added to the User-Agent.
- **auth**: none - environment: `DH_SEC_CONTACT`
- **feeds**: `earnings_events`, `filings`, `insider_trades`, `filing_documents`, `news_articles`

## `sec_xbrl` - SEC EDGAR XBRL company facts

- **trust**: official
- **url**: https://data.sec.gov/api/xbrl/companyfacts
- **provides**: As-reported US-GAAP financial statement facts with filing dates, per company; cover-page shares outstanding and public float of every filer (dei frames).
- **cadence**: when companies file
- **terms**: SEC fair access.
- **auth**: none - environment: `DH_SEC_CONTACT`
- **feeds**: `earnings_events`

## `eastmoney` - Eastmoney quote lists (push2)

- **trust**: aggregator
- **url**: https://push2.eastmoney.com
- **provides**: Total shares, tradable shares, market cap and industry of every stock listed in China A, Hong Kong and the US.
- **cadence**: real time
- **terms**: Public website API; research use only, can change without notice.
- **notes**: Chinese labels; tradable shares for US and some HK names equal total shares (no float concept).
- **auth**: none
- **feeds**: `earnings_events`

## `vndirect` - VNDirect finfo / dchart / widata APIs

- **trust**: aggregator
- **url**: https://finfo-api.vndirect.com.vn
- **provides**: Vietnam stocks, indices, VN30F1M, financial statements with publication timestamps, ratios, foreign and order flow, shareholders, subsidiaries, capital events, ICB classification.
- **cadence**: daily; statements when published
- **terms**: Public endpoints used by the broker's website; research use, no redistribution.
- **auth**: none
- **feeds**: `earnings_events`, `news_articles`

## `vietstock_snapshot` - Vendor results-announcement snapshot

- **trust**: aggregator
- **url**: https://vietstock.vn
- **provides**: Dates when Vietnamese companies announced results (basis=results_announcement).
- **cadence**: snapshot - not refreshed by this repo
- **terms**: Vendor data.
- **auth**: none
- **feeds**: `earnings_events`

## `tdnet` - TSE TDnet timely disclosure lists (Japan Exchange Group)

- **trust**: official
- **url**: https://www.release.tdnet.info/inbs/I_list_001_YYYYMMDD.html
- **provides**: Daily list of timely disclosures of Tokyo-listed companies with the release time (JST) and title; earnings releases (決算短信) give the exact publication timestamp.
- **cadence**: daily; roughly one month of history
- **terms**: Published by JPX for public viewing; only the last ~30 days stay online.
- **auth**: none
- **feeds**: `earnings_events`

## `cftc` - CFTC Commitments of Traders

- **trust**: official
- **url**: https://www.cftc.gov/MarketReports/CommitmentsofTraders
- **provides**: Traders in Financial Futures (financial) and Disaggregated Futures-Only (energy, metals, agriculture) positions by trader class.
- **cadence**: weekly (Friday 15:30 New York for Tuesday positions)
- **terms**: US public domain.
- **auth**: none
- **feeds**: `news_articles`

## `hkex` - Hong Kong Exchanges and Clearing (Stock Connect & News)

- **trust**: official
- **url**: https://www.hkex.com.hk
- **provides**: Daily Stock Connect (SSE/SZSE Northbound and HKEX Southbound) top active stocks buy/sell flows and official HKEX news releases RSS.
- **cadence**: daily
- **terms**: Public exchange market statistics and news releases.
- **auth**: none
- **feeds**: `news_articles`

## `jpx` - Japan Exchange Group (TOPIX weights, listed issues)

- **trust**: official
- **url**: https://www.jpx.co.jp/english/markets/indices/topix/
- **provides**: Weight of every TOPIX constituent and its TOPIX size tier (Core30, Large70, Mid400, Small 1, Small 2); the 33 / 17 sector classification of all domestic stocks.
- **cadence**: weights monthly; listed issues daily
- **terms**: Published by JPX for public use.
- **notes**: No free-float ratio file is published; the TOPIX weights are already float-adjusted.
- **auth**: none
- **feeds**: `news_articles`

## `worldbank_docs` - World Bank Documents & Reports API

- **trust**: official
- **url**: https://search.worldbank.org/api/v2/wds
- **provides**: Public World Bank Policy Research Working Papers, Commodity Markets Outlooks, and macro reports with full PDF links.
- **cadence**: continuous
- **terms**: CC BY 4.0 / World Bank Open Knowledge.
- **auth**: none
- **feeds**: `research_reports`

## `bis` - Bank for International Settlements bulk data

- **trust**: official
- **url**: https://data.bis.org
- **provides**: Policy rates, effective exchange rates, credit to the private sector, property prices, debt service ratios, cross-border banking; BIS Working Papers (PDF, RSS) for research_reports.
- **cadence**: monthly / quarterly
- **terms**: BIS terms of use (attribution).
- **auth**: none
- **feeds**: `research_reports`

## `truth_social_archive` - CNN Truth Social archive

- **trust**: community
- **url**: https://ix.cnn.io/data/truth-social
- **provides**: Public posts of a public political account as mirrored by a news archive.
- **cadence**: hourly
- **terms**: Public archive; check redistribution terms before sharing.
- **auth**: none
- **feeds**: `text_posts`

## `hn_algolia` - Hacker News (Algolia API)

- **trust**: community
- **url**: https://hn.algolia.com/api
- **provides**: Stories and comments matching market topics.
- **cadence**: continuous
- **terms**: Public API, rate limited.
- **auth**: none
- **feeds**: `text_posts`

## `mastodon` - Mastodon public timelines

- **trust**: community
- **url**: https://mastodon.social
- **provides**: Public posts with finance hashtags.
- **cadence**: continuous
- **terms**: Public timelines; respect instance rules.
- **auth**: none
- **feeds**: `text_posts`

## `stackexchange` - Stack Exchange API

- **trust**: community
- **url**: https://api.stackexchange.com
- **provides**: Questions from quantitative finance and personal finance sites.
- **cadence**: continuous
- **terms**: CC BY-SA; 300 requests/day anonymous.
- **auth**: none
- **feeds**: `text_posts`
