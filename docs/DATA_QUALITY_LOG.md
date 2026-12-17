# Data quality log

What was wrong in the data and how it was repaired, newest entry last. Current validation state: `dh validate` (0 errors; the warnings are listed in each table's caveats).

## First conversion - the original lake
Written when the first lake (70 loose files, 3.1M rows) was converted into the 34 catalogued tables. Every drop and repair is listed.


- equity_ohlcv_1d: dropped 9,887 rows (null close or duplicate key)
- equities: 'sector' kept only for US (GICS names set in the legacy script); other markets had free-text sectors ('Financials / Banking', 'Automotive', ...) that are replaced by Yahoo's sector on refresh
- index_ohlcv_1d: dropped 22,365 rows (null close or duplicate key)
- us_yield_curve_daily / global_cross_asset_volatility_daily were wide, derived and carried VIX twice: converted to index rows (^IRX ^FVX ^TNX ^TYX ^VIX ^VVIX ^OVX ^GVZ), spreads dropped (derivable)
- global_macro_daily (cross_asset) was a duplicate long copy of other tables: merged by symbol, no separate table
- etf_ohlcv_1d: dropped 7,542 rows (null close or duplicate key)
- vn_etf_market_daily: 'value_vnd' (traded value) dropped (= close*volume approx); VNM (NYSE Arca) and 00885 (TWSE) are partitioned under their LISTING market (us / tw), not vn
- fx_ohlcv_1d: dropped 15,615 rows (null close or duplicate key)
- fx: the per-country *_macro_daily files (asia/cn/eu/hk/jp/kr) were FX pairs filed under macro/; they are now one fx table
- future_ohlcv_1d: dropped 5,022 rows (null close or duplicate key)
- crypto_ohlcv_1d: dropped 3,648 rows (null close or duplicate key)
- crypto_market_daily (btc/eth ratio, 30d vols, rolling correlations) dropped: derived from crypto_ohlcv_1d + index_ohlcv_1d
- vn prices: values are in THOUSAND VND (VCB 56.8 = 56,800 VND); instruments.currency='VND', see equities skill
- vn_industry_sectors_icb.code_list (ticker list per node) dropped: it is the inverse of classification
- vn instruments include 452 DELISTED tickers (status='delisted'): usable for survivorship-aware universes
- global_corporate_fundamentals had no date: snapshot_date set to the file date 2026-10-25; pb_ratio dropped (12% null, recomputable) and refresh adds the real Yahoo book-value fields
- us_macro_daily carried a daily-grid column for WALCL (95% null); the weekly H.4.1 table is the single source now
- global_macro_indicators_monthly was labelled monthly but has 13,540 DAILY rows from 1948 (mixed frequencies, one grid): split into individual series with their true frequency
- vn_macro_monthly.pmi_manufacturing and pmi_manufacturing_widata were identical on all 19 overlapping months: merged
- macro_series: 65 series, 252,220 observations ([{'market': 'us', 'len': 172882}, {'market': 'vn', 'len': 79338}])
- text: hackernews/mastodon/stackexchange/truth_social unified in text_posts; legacy 'tags_matched'/'matched_queries' (search terms used to collect) kept as matched_query, separate from real author tags
- free_float: 43,377 legacy rows -> 38,542. 4,835 exact repeats (one row per source document) collapsed, earliest announcement kept. Legacy `time` (= announced_at, else the 2026-10-12 scrape time for 8,032 rows) dropped; join on effective_date. vn_vn30_free_float_history (strict subset, identical factors) and vn_free_float_changes_observed (derived diff) removed
- index_membership: 261 basket snapshots exploded to 55,120 (index, symbol, effective_date) rows
- ownership_holders: sentinel effective_date (1900-09-10) -> null; exact duplicates removed; Vietnamese role text dropped (English kept)
- ownership_network_*: NOT copied. The legacy builder substituted 50% (subsidiaries) / 1% (holders) when ownership was unknown, which fabricated ~half of the subsidiary edge weights; both tables are rebuilt from ownership_holders + ownership_subsidiaries with NULL for unknown
- fundamental_facts(vn): 1,008,139 statement rows -> 1,004,794; dropped 2,530 analyst ESTIMATION rows (no publication date; forecasts mixed with actuals), 5 keys whose duplicate vendor models disagree, and 805+ repeated rows
- fundamental_ratios: legacy `year`/`quarter` were the calendar quarter of report_date (redundant) and are dropped; ratio names moved to fundamental_concepts

## 2026-11-10 - whole exchanges, official lists, trust tiers, snapshot
- Coverage was "largest names only" outside US/VN/JP/TW/AU/KR/CN-SZ (India 112, UK 100, Hong Kong 95, Germany 86, Canada 59 ... index constituents). Now whole exchanges: 49,798 stocks in 42 markets (was 3,885 in 20). Official lists where reachable (Nasdaq Trader, JPX, TWSE/TPEx, ASX, KRX, SZSE); Yahoo's screener (trust: aggregator, only companies with a market cap, so no warrants or certificates) for the rest - Hong Kong 2,551, India 6,921, UK 2,587, Canada 1,860 (TSX + TSX Venture + CSE), Germany 1,072, Brazil 1,408 ...
- The Yahoo screener throttles bursts with empty answers: the downloader now backs off and retries; failed exchanges are re-run with `--only <market>`.
- BUG: Norway's market code `no` was read as the boolean `false` by YAML, creating a market named "false" (index OSEBX.OL). Quoted in the universe; lake repaired; validate now rejects YAML-boolean partition names.
- BUG: US fundamentals covered 15 companies (the join with an incomplete snapshot table). Now every US-listed company the SEC knows by ticker: 4,967 companies, 11.4M facts. 962 facts dropped as invalid (no fiscal period, or filed before the period they report).
- BUG: incremental price downloads started every batch at the oldest last-bar date of any symbol in it, so one delisted ticker re-downloaded years for 400 others. Symbols are now grouped by recency.
- New source OECD (unemployment, CPI inflation, composite leading indicator; 104 series, ~50 countries). IMF is not loaded: the anonymous API is blocked and WEO mixes forecasts with actuals.
- Every source now has a trust tier (official / institutional / aggregator / community) in `catalog/sources.yaml`.
- Remaining limits: no official list was reachable for HKEX, NSE/BSE, TMX, LSE, Deutsche Boerse, Euronext (screener used); prices are always Yahoo (aggregator); constituents of indices are current members only (survivorship).
- Validation after this change: 0 errors, 3 documented warnings (equity rows with high < low from the vendor: 4,850; free float announced after its effective date: 795; futures high < low: 25).

## 2026-11-10: market structure for vn, cn, us, eu, kr, jp, sg, hk, tw
- New tables `index_weights` (weights as a fraction of the index, from JPX TOPIX + size tiers, Nikkei 225, CSI/SSE indices, SPDR ETF holdings for S&P 500/400/600 and the Dow, WiseIndex WICS) and `share_structure` (shares outstanding, vendor free float, tradable shares, market cap, Taiwan foreign holdings; one snapshot per refresh). `index_membership` gained TOPIX tiers, Nikkei 225, 12 CSI/SSE indices, 4 SZSE indices, Nasdaq-100, TPEx indices, WICS and the STOXX 600; `classification` gained jpx33/jpx17/topix_size, twse_industry, csrc, krx_industry, wics, nasdaq and eastmoney schemes.
- Found while building: SPDR holdings contain futures overlays and earn-out rights with zero or negative weight (SPSM: E-mini Russell 2000, OmniAb earn-outs) - dropped; a missing WICS weight was first read as 0.0 - now null; the English Nikkei CSV answers scripts with an empty body (the Japanese one is used); JPX/Nikkei files end with footer lines that are not constituents.
- Not available for free as machine-readable files (so no weights, only Wikipedia member lists where they exist): Hang Seng family, KOSPI 200 / KOSDAQ 150 (KRX needs a login), Euro Stoxx 50 / STOXX 600 / DAX / CAC 40, TWSE Taiwan 50, Russell indices, STI.
- `float_shares` is Yahoo's estimate, fetched only for index members (one call per stock, rate limited); the official bulk sources give shares outstanding for the rest.

## 2026-12-17: research datasets (DH-01), normalization contract, `dh ingest-staged`
- New: `catalog/normalization.yaml` + `data_harness.normalize` (monetary scales incl. tỷ / 百万円 / 亿元 / 万元 / 억원 / 兆円, share counts, percent vs ratio vs bps, parenthesised negatives, null tokens -> null never 0, dd/mm/yyyy, ROC and Japanese-era dates, local time -> UTC `available_at`), provenance columns (`source_url`, `doc_hash`, `extraction_method`, `extractor_version`, `raw_unit`, `unit_multiplier`), raw artifact cache `~/.cache/equitysi-dh/raw/<source>/<doc_hash>.<ext>` (never in git), `dh ingest-staged T FILE`, skill `extract`; `dh validate` checks `extraction_method` and `doc_hash` values.
- New tables (all real downloads, every one has rows): `index_rebalance_events`, `delisting_events`, `insider_trades`, `earnings_events`, `macro_release_calendar`, `institutional_holdings`, `short_interest`, `investor_flow_1d`, `commodity_fundamentals`, `options_summary_1d`, `crypto_derivatives_1d`, `filing_documents`, `news_articles`, `research_reports`. Extended: `fundamental_facts`, `central_bank_comms`, `policy_rate_decisions`, `yield_curve_1d`, `classification`. The 37 baseline tables are kept; none lost rows.
- Reachable depth is limited by what the free feeds keep: Binance public futures statistics keep ~30 days (`crypto_derivatives_1d`), RSS feeds only the latest releases (`news_articles`), FINRA / SFC / TWSE short and flow files a few months back. `dh update` accumulates history from here on.
- Blocked, paywalled or unreachable from the build host (no table created for them, no empty stub; only that sub-source is skipped):
  - Index rebalance notices of Nikkei 225, FTSE, Hang Seng, STOXX and CSI: provider PDFs behind WAF / login. S&P 500 changes come from the Wikipedia change log (community tier), VN from HOSE/HNX/VSDC basket and free-float notices.
  - Delistings: HKEX, KRX, SGX have no unauthenticated bulk feed (WAF / login). Covered: SEC Form 25, JPX, VN.
  - Insider disclosures: HKEX SDI, UK RNS, Vietnamese insider filings have no unauthenticated bulk machine-readable feed. Covered: SEC Form 4 (US).
  - Earnings: HK and EU company release feeds have no free bulk machine-readable source that was found (HKEXnews is a search UI; ESEF filings need per-issuer discovery) and are not stored; JP is covered from TSE TDnet only for the ~30 days it keeps online (release timestamp and fiscal period, no values). Covered: US (8-K Item 2.02 + XBRL), CN (Eastmoney, 24 large caps), VN (VNDirect / Vietstock snapshot), JP (TDnet). No analyst consensus is stored.
  - Macro release calendar: BLS schedule pages answer HTTP 403 "Access Denied" to automated clients; Eurostat's release calendar answers 200 but is rendered client-side (Liferay) with no static markup or JSON to parse; GSO Vietnam (connection error from the build host), BoJ / NBS (no machine-readable calendar). Covered: US BEA release schedule (69 rows). OPEC MOMR, IEA and USDA WASDE downloads answered HTTP 403 (WAF) or need a subscription; `commodity_fundamentals` holds EIA weekly petroleum and gas storage.
  - Short interest: KRX (login), JPX (WAF). Covered: FINRA Reg SHO volume (flow, not open interest), SFC HK weekly short positions, TWSE margin / short balance.
  - Investor flows: India NSE FII-DII (HTTP 403 WAF), KRX (login), JPX category files. Covered: TWSE T86, HKEX Stock Connect top 10.
  - Options: HNX derivatives pages fail TLS from the build host (VN30F summary is built from VNDirect bars and VN30 spot, with exact basis).
  - Central banks: ECB, BoE, BoJ communications and decisions are stored (PBoC decisions via BIS policy-rate series); the State Bank of Vietnam publishes no machine-readable decision or communication feed that was reachable, so `central_bank_comms` / `policy_rate_decisions` have no `vn` rows, and PBoC and SBV press text is not stored.
  - Research: sell-side broker PDFs are paywalled and excluded; only free public institutional PDFs are ingested.
- Rules held: no synthetic rows, no interpolation, gaps are null; timestamps of scraping never go into `available_at` or `date`.
