# Sources of `macro`

Generated from `catalog/sources.yaml`. `auth: key` sources are skipped unless the environment variable is set;
these variables (and `DH_SEC_CONTACT`) are the only configuration data-harness has.

## `federalreserve.gov` - Federal Reserve Board

- **trust**: official
- **url**: https://www.federalreserve.gov
- **provides**: FOMC statements and other communications (JSON feeds), policy-rate decisions parsed from statement text; FEDS working papers (PDF, RSS) for research_reports.
- **cadence**: per meeting
- **terms**: US public domain.
- **auth**: none
- **feeds**: `central_bank_comms`, `policy_rate_decisions`, `research_reports`

## `ecb` - ECB Data Portal

- **trust**: official
- **url**: https://data-api.ecb.europa.eu
- **provides**: Euro-area rates, money supply, HICP, exchange rates; ECB Working Paper Series (PDF, RSS) for research_reports.
- **cadence**: daily-monthly
- **terms**: ECB reuse policy (attribution).
- **auth**: none
- **feeds**: `central_bank_comms`, `macro_series`, `macro_series_meta`, `yield_curve_1d`, `research_reports`

## `boe` - Bank of England IADB

- **trust**: official
- **url**: https://www.bankofengland.co.uk/boeapps/database
- **provides**: Bank Rate, gilt yields, SONIA; Staff Working Papers (PDF, publications RSS) for research_reports.
- **cadence**: daily
- **terms**: BoE terms.
- **auth**: none
- **feeds**: `central_bank_comms`, `policy_rate_decisions`, `macro_series`, `macro_series_meta`, `yield_curve_1d`, `research_reports`

## `boj` - Bank of Japan (What's New & Monetary Policy)

- **trust**: official
- **url**: https://www.boj.or.jp/en/
- **provides**: Official Bank of Japan announcements, monetary policy releases, and speeches RSS; Working Papers and BOJ Reviews (PDF) for research_reports.
- **cadence**: per release / meeting
- **terms**: Public central bank releases.
- **auth**: none
- **feeds**: `central_bank_comms`, `research_reports`

## `sbv` - State Bank of Vietnam (Ngân hàng Nhà nước Việt Nam) portal

- **trust**: official
- **url**: https://sbv.gov.vn/vi/thong-cao-bao-chi
- **provides**: Press releases (Thông cáo báo chí) with attached PDFs, including the weekly foreign-exchange and interbank market review.
- **cadence**: weekly / per release
- **terms**: Public central bank releases.
- **auth**: none
- **feeds**: `central_bank_comms`

## `fred` - St. Louis Fed FRED API

- **trust**: official
- **url**: https://fred.stlouisfed.org/docs/api/fred/
- **provides**: Optional series listed in catalog/universes/fred.yaml (WTI, Brent, Henry Hub, gasoline, payrolls, CPI, credit spreads...).
- **cadence**: daily-monthly
- **terms**: Free key, FRED terms of use; some series carry third-party copyright.
- **notes**: Skipped silently when the key is absent; the legacy FRED-derived series stay in the lake but cannot be refreshed without it.
- **auth**: key - environment: `DH_FRED_API_KEY`
- **feeds**: `policy_rate_decisions`, `macro_series`, `macro_series_meta`

## `bis` - Bank for International Settlements bulk data

- **trust**: official
- **url**: https://data.bis.org
- **provides**: Policy rates, effective exchange rates, credit to the private sector, property prices, debt service ratios, cross-border banking; BIS Working Papers (PDF, RSS) for research_reports.
- **cadence**: monthly / quarterly
- **terms**: BIS terms of use (attribution).
- **auth**: none
- **feeds**: `policy_rate_decisions`, `macro_series`, `macro_series_meta`, `research_reports`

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

## `bea` - US Bureau of Economic Analysis (release schedule)

- **trust**: official
- **url**: https://www.bea.gov/news/schedule/full
- **provides**: Official release dates and times (US/Eastern) for GDP, Personal Income/PCE, and International Trade releases.
- **cadence**: annual schedule updated as releases occur
- **terms**: US public domain.
- **auth**: none
- **feeds**: `macro_release_calendar`

## `bls` - US Bureau of Labor Statistics (API v1)

- **trust**: official
- **url**: https://api.bls.gov/publicAPI/v1
- **provides**: CPI, payrolls, unemployment, wages, PPI.
- **cadence**: monthly
- **terms**: US public domain; v1 limits 25 queries/day, 10 years per query.
- **auth**: none
- **feeds**: `macro_release_calendar`, `macro_series`, `macro_series_meta`

## `eurostat` - Eurostat dissemination API

- **trust**: official
- **url**: https://ec.europa.eu/eurostat
- **provides**: Euro-area and EU country GDP, HICP, unemployment, industrial production; the Euro-indicators release calendar (JSON feed /eurostat/o/calendars/eventsJson).
- **cadence**: monthly / quarterly
- **terms**: CC BY 4.0.
- **auth**: none
- **feeds**: `macro_release_calendar`, `macro_series`, `macro_series_meta`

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
- **feeds**: `macro_series`, `macro_series_meta`

## `worldbank_pinksheet` - World Bank Commodity Price Data (The Pink Sheet)

- **trust**: official
- **url**: https://www.worldbank.org/en/research/commodity-markets
- **provides**: ~70 monthly commodity prices since 1960 - crude oil (Brent, WTI, Dubai), coal, natural gas (US, Europe), LNG, gold, silver, platinum, copper, aluminium, grains, oils, softs, fertilisers.
- **cadence**: monthly, published on the 2nd-3rd business day of the next month
- **terms**: CC BY 4.0.
- **auth**: none
- **feeds**: `macro_series`, `macro_series_meta`

## `nyfed` - New York Fed markets data

- **trust**: official
- **url**: https://markets.newyorkfed.org
- **provides**: SOFR, EFFR and other reference rates.
- **cadence**: daily
- **terms**: Public.
- **auth**: none
- **feeds**: `macro_series`, `macro_series_meta`

## `boc` - Bank of Canada Valet

- **trust**: official
- **url**: https://www.bankofcanada.ca/valet
- **provides**: Canadian policy rate, yields, FX.
- **cadence**: daily
- **terms**: Bank of Canada terms.
- **auth**: none
- **feeds**: `macro_series`, `macro_series_meta`, `yield_curve_1d`

## `vndirect_widata_snapshot` - Vendor macro series snapshot (vn.*)

- **trust**: aggregator
- **url**: https://wichart.vn
- **provides**: Vietnam macro series (CPI, IIP, trade, FDI, credit, retail, interbank rates) up to the snapshot date.
- **cadence**: snapshot - not refreshed by this repo
- **terms**: Vendor data.
- **auth**: none
- **feeds**: `macro_series`, `macro_series_meta`

## `treasury` - US Treasury Daily Yield Curve

- **trust**: official
- **url**: https://home.treasury.gov/resource-center/data-chart-center/interest-rates
- **provides**: Nominal and real par yield curve, 1 month to 30 years.
- **cadence**: daily
- **terms**: US public domain.
- **auth**: none
- **feeds**: `macro_series`, `yield_curve_1d`

## `mof_jgb` - Japan Ministry of Finance (JGB Interest Rate Historical CSV)

- **trust**: official
- **url**: https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/
- **provides**: Official daily Japanese Government Bond (JGB) par yield curve across 1Y to 40Y tenors since 1974.
- **cadence**: daily
- **terms**: Government open data (Japan MoF).
- **auth**: none
- **feeds**: `yield_curve_1d`

## `worldbank_docs` - World Bank Documents & Reports API

- **trust**: official
- **url**: https://search.worldbank.org/api/v2/wds
- **provides**: Public World Bank Policy Research Working Papers, Commodity Markets Outlooks, and macro reports with full PDF links.
- **cadence**: continuous
- **terms**: CC BY 4.0 / World Bank Open Knowledge.
- **auth**: none
- **feeds**: `research_reports`
