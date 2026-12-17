# Sources of `fundamentals`

Generated from `catalog/sources.yaml`. `auth: key` sources are skipped unless the environment variable is set;
these variables (and `DH_SEC_CONTACT`) are the only configuration data-harness has.

## `sec_edgar` - SEC EDGAR submissions

- **trust**: official
- **url**: https://data.sec.gov/submissions
- **provides**: 8-K filing index (acceptance time, items).
- **cadence**: real time
- **terms**: SEC fair access - at most 10 requests/second; an optional contact string (DH_SEC_CONTACT) is added to the User-Agent.
- **auth**: none - environment: `DH_SEC_CONTACT`
- **feeds**: `earnings_events`, `filing_documents`

## `sec_xbrl` - SEC EDGAR XBRL company facts

- **trust**: official
- **url**: https://data.sec.gov/api/xbrl/companyfacts
- **provides**: As-reported US-GAAP financial statement facts with filing dates, per company; cover-page shares outstanding and public float of every filer (dei frames).
- **cadence**: when companies file
- **terms**: SEC fair access.
- **auth**: none - environment: `DH_SEC_CONTACT`
- **feeds**: `earnings_events`, `fundamental_concepts`, `fundamental_facts`, `share_structure`

## `eastmoney` - Eastmoney quote lists (push2)

- **trust**: aggregator
- **url**: https://push2.eastmoney.com
- **provides**: Total shares, tradable shares, market cap and industry of every stock listed in China A, Hong Kong and the US.
- **cadence**: real time
- **terms**: Public website API; research use only, can change without notice.
- **notes**: Chinese labels; tradable shares for US and some HK names equal total shares (no float concept).
- **auth**: none
- **feeds**: `earnings_events`, `fundamental_facts`, `share_structure`

## `vndirect` - VNDirect finfo / dchart / widata APIs

- **trust**: aggregator
- **url**: https://finfo-api.vndirect.com.vn
- **provides**: Vietnam stocks, indices, VN30F1M, financial statements with publication timestamps, ratios, foreign and order flow, shareholders, subsidiaries, capital events, ICB classification.
- **cadence**: daily; statements when published
- **terms**: Public endpoints used by the broker's website; research use, no redistribution.
- **auth**: none
- **feeds**: `earnings_events`, `fundamental_concepts`, `fundamental_facts`, `fundamental_ratios`

## `vietstock_snapshot` - Vendor results-announcement snapshot

- **trust**: aggregator
- **url**: https://vietstock.vn
- **provides**: Dates when Vietnamese companies announced results (basis=results_announcement).
- **cadence**: snapshot - not refreshed by this repo
- **terms**: Vendor data.
- **auth**: none
- **feeds**: `earnings_events`, `fundamental_facts`

## `tdnet` - TSE TDnet timely disclosure lists (Japan Exchange Group)

- **trust**: official
- **url**: https://www.release.tdnet.info/inbs/I_list_001_YYYYMMDD.html
- **provides**: Daily list of timely disclosures of Tokyo-listed companies with the release time (JST) and title; earnings releases (決算短信) give the exact publication timestamp.
- **cadence**: daily; roughly one month of history
- **terms**: Published by JPX for public viewing; only the last ~30 days stay online.
- **auth**: none
- **feeds**: `earnings_events`

## `yahoo` - Yahoo Finance (via yfinance)

- **trust**: aggregator
- **url**: https://finance.yahoo.com
- **provides**: Daily OHLCV for stocks, indices, ETFs, FX, futures, crypto; dividends and splits; company info snapshot (sector, market cap, ratios).
- **cadence**: daily after the close (incomplete current-day bars are dropped)
- **terms**: Personal / research use only; unofficial API, can change or throttle without notice.
- **notes**: Quotes of some exchanges are in minor units (GBp, ZAc, ILa); see instruments.currency.
- **auth**: none
- **feeds**: `fundamental_facts`, `fundamental_snapshot`, `share_structure`

## `szse` - Shenzhen Stock Exchange (index constituents, A-share list)

- **trust**: official
- **url**: https://www.szse.cn
- **provides**: Constituents of the SZSE Component, ChiNext, SZSE 100 and ChiNext 50 indices; A-share total and tradable shares and the CSRC industry of every Shenzhen company.
- **cadence**: daily
- **terms**: Published by the exchange for public use.
- **auth**: none
- **feeds**: `share_structure`

## `twse` - Taiwan Stock Exchange open data

- **trust**: official
- **url**: https://openapi.twse.com.tw
- **provides**: Issued shares and industry code of every listed company; foreign + mainland investors' holdings, headroom and legal limit per stock.
- **cadence**: daily
- **terms**: Government open data.
- **notes**: Dates in the ROC calendar (1151109 = 2026-11-09).
- **auth**: none
- **feeds**: `share_structure`
