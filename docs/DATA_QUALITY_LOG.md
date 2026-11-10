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
