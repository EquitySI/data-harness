# Sources of `vietnam-market`

Generated from `catalog/sources.yaml`. `auth: key` sources are skipped unless the environment variable is set;
these variables (and `DH_SEC_CONTACT`) are the only configuration data-harness has.

## `vndirect` - VNDirect finfo / dchart / widata APIs

- **url**: https://finfo-api.vndirect.com.vn
- **provides**: Vietnam stocks, indices, VN30F1M, financial statements with publication timestamps, ratios, foreign and order flow, shareholders, subsidiaries, capital events, ICB classification.
- **cadence**: daily; statements when published
- **terms**: Public endpoints used by the broker's website; research use, no redistribution.
- **auth**: none
- **feeds**: `capital_events`, `foreign_flow_1d`, `order_flow_1d`, `fundamental_facts`, `fundamental_ratios`, `equity_ohlcv_1d`, `future_ohlcv_1d`, `index_ohlcv_1d`, `classification`, `classification_nodes`, `ownership_holders`, `ownership_subsidiaries`

## `sec_xbrl` - SEC EDGAR XBRL company facts

- **url**: https://data.sec.gov/api/xbrl/companyfacts
- **provides**: As-reported US-GAAP financial statement facts with filing dates, per company.
- **cadence**: when companies file
- **terms**: SEC fair access.
- **auth**: none - environment: `DH_SEC_CONTACT`
- **feeds**: `fundamental_facts`

## `vietstock_snapshot` - Vendor results-announcement snapshot

- **url**: https://vietstock.vn
- **provides**: Dates when Vietnamese companies announced results (basis=results_announcement).
- **cadence**: snapshot - not refreshed by this repo
- **terms**: Vendor data.
- **auth**: none
- **feeds**: `fundamental_facts`

## `fred` - St. Louis Fed FRED API

- **url**: https://fred.stlouisfed.org/docs/api/fred/
- **provides**: Optional series listed in catalog/universes/fred.yaml (WTI, Brent, Henry Hub, gasoline, payrolls, CPI, credit spreads...).
- **cadence**: daily-monthly
- **terms**: Free key, FRED terms of use; some series carry third-party copyright.
- **notes**: Skipped silently when the key is absent; the legacy FRED-derived series stay in the lake but cannot be refreshed without it.
- **auth**: key - environment: `DH_FRED_API_KEY`
- **feeds**: `macro_series`

## `worldbank` - World Bank Open Data API

- **url**: https://api.worldbank.org/v2
- **provides**: ~30 annual development indicators for ~190 countries (GDP, inflation, unemployment, trade, debt).
- **cadence**: annual, ~9 months lag
- **terms**: CC BY 4.0.
- **auth**: none
- **feeds**: `macro_series`

## `worldbank_pinksheet` - World Bank Commodity Price Data (The Pink Sheet)

- **url**: https://www.worldbank.org/en/research/commodity-markets
- **provides**: ~70 monthly commodity prices since 1960 - crude oil (Brent, WTI, Dubai), coal, natural gas (US, Europe), LNG, gold, silver, platinum, copper, aluminium, grains, oils, softs, fertilisers.
- **cadence**: monthly, published on the 2nd-3rd business day of the next month
- **terms**: CC BY 4.0.
- **auth**: none
- **feeds**: `macro_series`

## `bis` - Bank for International Settlements bulk data

- **url**: https://data.bis.org
- **provides**: Policy rates, effective exchange rates, credit to the private sector, property prices, debt service ratios, cross-border banking.
- **cadence**: monthly / quarterly
- **terms**: BIS terms of use (attribution).
- **auth**: none
- **feeds**: `macro_series`

## `ecb` - ECB Data Portal

- **url**: https://data-api.ecb.europa.eu
- **provides**: Euro-area rates, money supply, HICP, exchange rates.
- **cadence**: daily-monthly
- **terms**: ECB reuse policy (attribution).
- **auth**: none
- **feeds**: `macro_series`

## `eurostat` - Eurostat dissemination API

- **url**: https://ec.europa.eu/eurostat
- **provides**: Euro-area and EU country GDP, HICP, unemployment, industrial production.
- **cadence**: monthly / quarterly
- **terms**: CC BY 4.0.
- **auth**: none
- **feeds**: `macro_series`

## `bls` - US Bureau of Labor Statistics (API v1)

- **url**: https://api.bls.gov/publicAPI/v1
- **provides**: CPI, payrolls, unemployment, wages, PPI.
- **cadence**: monthly
- **terms**: US public domain; v1 limits 25 queries/day, 10 years per query.
- **auth**: none
- **feeds**: `macro_series`

## `nyfed` - New York Fed markets data

- **url**: https://markets.newyorkfed.org
- **provides**: SOFR, EFFR and other reference rates.
- **cadence**: daily
- **terms**: Public.
- **auth**: none
- **feeds**: `macro_series`

## `boc` - Bank of Canada Valet

- **url**: https://www.bankofcanada.ca/valet
- **provides**: Canadian policy rate, yields, FX.
- **cadence**: daily
- **terms**: Bank of Canada terms.
- **auth**: none
- **feeds**: `macro_series`

## `boe` - Bank of England IADB

- **url**: https://www.bankofengland.co.uk/boeapps/database
- **provides**: Bank Rate, gilt yields, SONIA.
- **cadence**: daily
- **terms**: BoE terms.
- **auth**: none
- **feeds**: `macro_series`

## `vndirect_widata_snapshot` - Vendor macro series snapshot (vn.*)

- **url**: https://wichart.vn
- **provides**: Vietnam macro series (CPI, IIP, trade, FDI, credit, retail, interbank rates) up to the snapshot date.
- **cadence**: snapshot - not refreshed by this repo
- **terms**: Vendor data.
- **auth**: none
- **feeds**: `macro_series`

## `treasury` - US Treasury Daily Yield Curve

- **url**: https://home.treasury.gov/resource-center/data-chart-center/interest-rates
- **provides**: Nominal and real par yield curve, 1 month to 30 years.
- **cadence**: daily
- **terms**: US public domain.
- **auth**: none
- **feeds**: `macro_series`

## `yahoo` - Yahoo Finance (via yfinance)

- **url**: https://finance.yahoo.com
- **provides**: Daily OHLCV for stocks, indices, ETFs, FX, futures, crypto; dividends and splits; company info snapshot (sector, market cap, ratios).
- **cadence**: daily after the close (incomplete current-day bars are dropped)
- **terms**: Personal / research use only; unofficial API, can change or throttle without notice.
- **notes**: Quotes of some exchanges are in minor units (GBp, ZAc, ILa); see instruments.currency.
- **auth**: none
- **feeds**: `equity_ohlcv_1d`, `future_ohlcv_1d`, `index_ohlcv_1d`, `classification`

## `widata_snapshot` - Index valuation snapshot

- **url**: https://wichart.vn
- **provides**: Index PE / PB / dividend yield history.
- **cadence**: snapshot - not refreshed by this repo
- **terms**: Vendor data.
- **auth**: none
- **feeds**: `index_valuation_1d`

## `wikipedia` - Wikipedia constituent lists

- **url**: https://en.wikipedia.org
- **provides**: Current members of 19 indices (S&P 500/400/600, FTSE 100, DAX, CAC 40, AEX, IBEX 35, FTSE MIB, SMI, OMXS30, HSI, Nifty 50, ASX 200, TSX 60, KOSPI 200, STI, CSI 300, Bovespa).
- **cadence**: on refresh (current membership only; no history)
- **terms**: CC BY-SA.
- **auth**: none
- **feeds**: `classification`, `index_membership`

## `hnx_vsd_notices` - HNX / VSDC / HOSE index review notices (snapshot)

- **url**: https://www.hnx.vn
- **provides**: Free-float and capping factors of VN30 / VNINDEX family, index membership history.
- **cadence**: snapshot - not refreshed by this repo
- **terms**: Public notices.
- **auth**: none
- **feeds**: `index_membership`, `free_float`

## `derived` - Derived inside data-harness

- **provides**: Tables computed from other tables (ownership network from holders and subsidiaries).
- **cadence**: rebuilt on refresh
- **terms**: Inherits the terms of its inputs.
- **auth**: none
- **feeds**: `ownership_network_edges`, `ownership_network_nodes`
