# Data quality log: what was wrong in the original lake and how it was repaired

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
