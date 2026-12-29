# Data quality log

What was wrong in the data and how it was repaired, newest entry last. Current validation state: `dth validate` (0 errors; the warnings are listed in each table's caveats).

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

## 2026-12-17: research datasets (DH-01), normalization contract, `dth ingest-staged`
- New: `catalog/normalization.yaml` + `dth.normalize` (monetary scales incl. tỷ / 百万円 / 亿元 / 万元 / 억원 / 兆円, share counts, percent vs ratio vs bps, parenthesised negatives, null tokens -> null never 0, dd/mm/yyyy, ROC and Japanese-era dates, local time -> UTC `available_at`), provenance columns (`source_url`, `doc_hash`, `extraction_method`, `extractor_version`, `raw_unit`, `unit_multiplier`), raw artifact cache `~/.lazyquant/dth/raw/<source>/<doc_hash>.<ext>` (never in git), `dth ingest-staged T FILE`, skill `extract`; `dth validate` checks `extraction_method` and `doc_hash` values.
- New tables (all real downloads, every one has rows): `index_rebalance_events`, `delisting_events`, `insider_trades`, `earnings_events`, `macro_release_calendar`, `institutional_holdings`, `short_interest`, `investor_flow_1d`, `commodity_fundamentals`, `options_summary_1d`, `crypto_derivatives_1d`, `filing_documents`, `news_articles`, `research_reports`. Extended: `fundamental_facts`, `central_bank_comms`, `policy_rate_decisions`, `yield_curve_1d`, `classification`. The 37 baseline tables are kept; none lost rows.
- Reachable depth is limited by what the free feeds keep: Binance public futures statistics keep ~30 days (`crypto_derivatives_1d`), RSS feeds only the latest releases (`news_articles`), FINRA / SFC / TWSE short and flow files a few months back. `dth update` accumulates history from here on.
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

## 2026-12-17: PDF / HTML re-collection through the vision loop (DH-03a)
Every PDF went through `dth pdf-prep` (Tesseract OSD upright, 300 DPI PNGs, anymd Markdown); values were extracted from the Markdown, read again from the upright page images by a vision model (Claude Opus 5.5) and compared with `dth pdf-check`. Disagreements were looped up to three rounds (round 2: corrected Markdown parser or a 400 DPI re-render; round 3: an image-only PDF of the page PNGs through anymd OCR); what stayed unresolved was not stored or kept its lower extraction method, with a page citation below.

PDFs through the loop: 87 (5 USDA WASDE, 78 research reports, 4 SBV press releases).
- `commodity_fundamentals` + USDA WASDE (new source `usda_wasde`, files from esmis.nal.usda.gov because www.usda.gov answers HTTP 403): releases of 2026-08-12, 09-11, 10-09, 11-10 and 12-10; U.S. wheat (p. 11), corn (p. 12) and soybeans (p. 15) supply and use, current-month projection column only. 255 cells (51 per release), all 255 agree between Markdown and vision -> 255 rows, `extraction_method = agent_pdf_vision`. Caught: the yield row (bushels per acre) disagreed in 6 cells (2 per release in Oct, Nov, Dec; the Markdown cells read "53.3 Million Bushels" / "186.5 Million Bushels", which did not match the page image); still different after the 400 DPI round and the OCR round, so yields are not stored.
- `research_reports`: 12 -> 78 rows (World Bank 24, BIS 15, Fed FEDS 15, ECB 15, BoE 8, BoJ 1). Title block of page 1 (series number, title, printed date; the World Bank date from the foot of the cover) read from the page image for all 78: 234 fields, 214 agreed in round 1. Caught and corrected: (a) BoE "No. 1,219" and BoJ "2026-E-14" numbers missed by the Markdown parser (9 fields; fixed parser, agree in round 2); (b) two FEDS titles carried the feed-only suffix "(Revised)" that is not printed on the paper (feds2022072, feds2025086): the title is now the printed one, `revised` is added to `tags`, and the collector strips it (`fed_feed_title`). Unresolved after 3 rounds: 9 ECB covers (wp3305, 3306, 3308, 3310, 3311, 3315, 3316, 3317, 3318; page 1) where the author column sits beside the title and anymd (also with OCR) interleaves author names into the title line; those 9 rows keep `extraction_method = anymd_pdf` (their RSS title matches the printed title on the image). 69 rows are `agent_pdf_vision`. FEDS rows are stored as `source = fed`: the first write under `source=federalreserve.gov` was rejected by `dth validate` (a partition name cannot hold a dot); the 15 rows were re-ingested under `fed` with `dth ingest-staged` and the invalid partition folder removed.
- `central_bank_comms` + SBV (new source `sbv`, market vn): 20 press releases (FX and interbank market weekly notes, lending-rate notes), `available_at` 23:59:59 Asia/Ho_Chi_Minh of the publication date. 4 PDFs read; the vision pass checked 9 page-1 values each (week, VCB opening / closing buy and sell USD/VND, interbank VND and USD turnover and daily averages): 36 of 36 agree. The other 16 PDFs were refused by the sbv.gov.vn F5 WAF ("Request Rejected") after a few downloads; those rows carry the title only. Not bypassed.
- `macro_release_calendar` + Eurostat Euro-indicators (418 releases, 2025-01 to 2026-12) from the JSON feed behind the client-rendered calendar (plain GET, no browser); the feed answers an empty list for years before 2025 and HTTP 429 to quick successive requests (one request per year, 15 s apart). Entries whose period cannot be parsed (typos such as "Febuary") are skipped. BLS schedule pages answered for 6 rows only (the rest HTTP 403).
- `filing_documents`: 76 -> 340 sections; latest 10-K and 10-Q (Item 2 MD&A) of 40 large US issuers from SEC EDGAR HTML (no PDF).
- Not stored, with reason:
  - SBV policy-rate page: the decision is cited as "1123/QĐ-NHNN ngày 16/06/2023" but "Ngày áp dụng 19/03/2023" (effective before it was decided) and no prior rate is printed, so no `policy_rate_decisions` row was made. SBV interbank rates are not a government yield curve and are not stored in `yield_curve_1d`.
  - IMF (imf.org) and ADB (adb.org) publication sites, OPEC MOMR, US Census and www.usda.gov answer HTTP 403 (WAF) to automated clients; not bypassed.
  - HOSE (JavaScript single-page app; agent-browser's Chrome needs `--no-sandbox` on the build host, which was not used), HNX (TLS / connection failure), VSDC (connection failure), GSO / NSO Vietnam (unreachable): no new VN PDF notices.
  - BoJ: one working paper of the feed (wp26e15) broke off mid-download (IncompleteRead), so BoJ has 1 row.
- Rules held: no value was typed from an image into the lake without the Markdown agreeing; no interpolation, gaps are null; no CAPTCHA, login, paywall or WAF was bypassed; raw PDFs / PNGs stay in `~/.lazyquant/dth/raw` and `cache/pdf_prep`, not in git.
- Row counts after this pass (tables that changed; the other 42 tables are unchanged; no table has fewer rows than before, `dth validate` 0 errors):

| table | before | after |
|---|---:|---:|
| `central_bank_comms` | 1,898 | 1,938 |
| `commodity_fundamentals` | 12,785 | 13,040 |
| `earnings_events` | 21,970 | 21,974 |
| `filing_documents` | 76 | 340 |
| `insider_trades` | 873 | 1,000 |
| `macro_release_calendar` | 69 | 487 |
| `news_articles` | 429 | 433 |
| `research_reports` | 12 | 78 |
| `yield_curve_1d` | 373,874 | 374,368 |

## 2026-12-17: full refresh of all 51 tables and a new snapshot (DH-03b)
`dth restore --force` from the committed snapshot (51 tables, 173,731,624 rows), then `dth update` of every live-refreshable job (41 jobs) in three runs, each detached under a 12 GB memory cap: run 1 (prices, FX, crypto, rates, factors, positioning, commodities, macro), run 2 (26 market-structure, fundamentals, flows, filings, events and text jobs, 3h20m, 0 failed), then single-job retries. Totals: 51 tables, 173,731,624 -> 179,875,775 rows (+6,144,151); 41 tables gained rows, 30 have a later max date, 10 are unchanged (listed below).
- Every table kept or gained rows (no table has fewer rows than the restored snapshot); all 51 tables have rows. `dth validate`: 0 errors, 4 warnings (equity high < low 4,928; free float announced after its effective date 795; futures high < low 25; share_structure float above outstanding 147).
- Not advanced, with reason:
  - `index_valuation_1d` (max 2026-10-21): migrated vendor snapshot with no live source (`dth update` skips it).
  - `factor_returns_1d` (2026-09-30 -> 2026-10-30): the Kenneth French data library files end at 2026-10-30, so it stays before 2026-11-10.
  - `ownership_subsidiaries` (+50 rows, max 2026-09-23): the max is the latest report date the source gives.
  - `classification`, `classification_nodes`, `fundamental_concepts`, `instruments`, `macro_series_meta`, `ownership_network_nodes`: reference tables with no date column.
  - `policy_rate_decisions`: unchanged at 227 rows, see the known gap below (us), and BIS shows no eu / gb / jp / cn / vn rate change after 2026-11-05.
  - `capital_events`, `delisting_events`, `commodity_fundamentals`, `institutional_holdings`, `crypto_derivatives_1d`, `investor_flow_1d`, `options_summary_1d`, `short_interest`, `yield_curve_1d`: refreshed, but the source had nothing after what the DH-01 / DH-03a snapshot already held (built on 2026-12-16/17), or the max is an announced future date (`capital_events` 2036, `delisting_events` 2027).
- Known gap, not fixed here: the FOMC decision of 2026-12-09 is missing from `policy_rate_decisions` (market us). `central_bank_comms` holds the statement (https://www.federalreserve.gov/newsevents/pressreleases/monetary20261209a.htm, `available_at` 2026-12-09 19:00 UTC): "The Committee decided to raise the target range for the federal funds rate by 1/4 percentage point to 4 to 4-1/4 percent". The parser in `src/dth/refresh.py:658` (`refresh_policy_rate_decisions`) matches only `target range for the federal funds rate (at|to|of) X to Y percent` and does not accept the "by 1/4 percentage point" clause, so it logged "up to date" and wrote nothing. Run against the stored text, the same regex also misses the 2026-09-16 hike (same wording) and 2026-04-29 (hyphen stored as mojibake "3â1/2"); those two rows are already in the table from an earlier build. `refresh.py` is outside this change; no row was added by hand. The stored Fed text also contains mojibake (e.g. "â¯" for a narrow no-break space, "10 â 2 vote") in most rows since 2021. Both need a follow-up.
  - `index_ohlcv_1d` market `ar` (max 2026-10-16) and `etf_ohlcv_1d` market `tw` (max 2026-10-23): Yahoo returns no bars after those dates.
- Partial feeds (retried once; still failing, so that sub-source kept its previous rows):
  - Yahoo equity screener (`equity_ohlcv_1d` exchange listings): run 1 returned nothing for HKG, LSE, GER, CPH, SAO, SET, ATH, NZE (Yahoo throttling: the screener answers an empty list / HTTP 429 after bursts). The retry `dth update equity_ohlcv_1d --only hk,gb,de,dk,br,th,gr,nz` recovered hk, de, br, gr, nz; LSE, CPH and SET were still empty, so only the curated symbols advanced there: gb 100 of 2,587 symbols, dk 24 of 140, th 50 of 1,691 have bars after 2026-12-01; the rest end in early November.
  - Eastmoney `push2.eastmoney.com/api/qt/clist/get`: `share_structure` (cn, hk, us shares from Eastmoney) and `classification` (cn, hk Eastmoney industry) failed with connection aborted / HTTP 502; a probe afterwards got HTTP 502 and then a connection reset. Those sub-sources kept the 2026-11-10 snapshot; SZSE, TWSE/TPEx, SEC and Yahoo parts of `share_structure` and CSRC classification did refresh.
  - World Bank indicator FM.LBL.BMNY.GD.ZS (`macro_series`, connection error) and the ECB speeches CSV (`central_bank_comms` eu, connection reset; only 15 ECB documents in run 2): both recovered on the retry `dth update macro_series central_bank_comms --only worldbank,ecb` (World Bank 4,283 series, ECB 590 documents).
  - SBV press-release PDFs (`central_bank_comms` vn): 14 PDFs answered HTTP 403 from the sbv.gov.vn F5 WAF; those rows carry the title only. Not bypassed.
  - FRED: `DTH_FRED_API_KEY` is not set on the build host, so FRED series were skipped (expected).
  - `fundamental_snapshot`: Yahoo `info` for 50,659 non-VN equities took 5h48m and returned a usable answer for 484 symbols (snapshot_date 2026-12-18; 1,248 rows in all); the rest were throttled (HTTP 429 "Too Many Requests", also seen in a direct probe) or had no market cap / sector / name. A first attempt was cancelled after 2m37s while every call answered 429.
- HOSE public notices (`free_float`, source `hnx_vsd_notices`): hsx.vn opened in agent-browser without any challenge or login; the news list API behind the page (`api.hsx.vn/n/api/v1/1/news/cate`, category "Các bộ chỉ số / Tin tức") listed the review of period 10.2026, published 2026-11-02, effective 2026-11-16. Four public PDFs were read through `dth pdf-prep` (Tesseract OSD, 300 DPI, anymd Markdown), transcribed from the page images by a vision model (Claude Opus 5.5) and compared with `dth pdf-check --key page,row,column`:
  - notice 2510738 `VNALLSHARE ky 10.2026` (VNALLSHARE, 311 stocks), 2510691 `QUY MO VNAllshare` (VN30 30, VNMIDCAP 70, VN100 100, VNSMALLCAP 211), 2510698 `VNX-Index ky 10.2026` (VNX50 50, VNXALLSHARE 491), 2510695 `VNSI` (20).
  - 5,673 cells (symbol, shares for the index, free-float factor, capping factor). Round 1: 5,672 agreed; VNXALLSHARE page 4 row 114 (HAR): the Markdown shares cell was "iền 95,684,090" (overflow of the clipped company name). Round 2: a 400 DPI re-render + anymd OCR gave unreadable text; the corrected parser (trailing number token) read 95,684,090, which the vision re-check of the 400 DPI crop confirms. All 5,673 agree.
  - Written with `dth ingest-staged free_float ... --tz Asia/Ho_Chi_Minh`: 1,283 rows, `quality = exchange_document_extracted`, `available_basis = exchange_publication`, `available_at` = the notice's posting time converted to UTC (e.g. 2026-11-02 15:11:00 ICT -> 08:11:00 UTC), `effective_date` 2026-11-16, `extraction_method = agent_pdf_vision`, `doc_hash` of each PDF (raw copies in `~/.lazyquant/dth/raw/hnx_vsd_notices/`, not in git). `free_float` 38,542 -> 39,825 rows; max effective date 2026-08-03 -> 2026-11-16.
  - Not stored: the per-stock "Danh sách tỷ lệ Free-Float ... (30/09/2026)" list (notice 2510689; no index, so it does not fit the `[market, index, symbol, effective_date]` grain); the reserve lists ("DỰ PHÒNG") of VNX50 / VNMidcap / VN30 / VNSI (not constituents); thematic and sector indices (VNDIAMOND, VNFINLEAD, VNFINSELECT, VNDIVIDEND, VNSHINE, VN50 GROWTH, VNMITECH, VNPRIVGRO, VNAllshare sectors), which were never in the lake. HNX, VSDC and UPCoM notices were not collected (HNX/VSDC unreachable as logged in DH-03a); their indices still end at 2026-08-03.
- Validation notes: `equity_ohlcv_1d` high < low grew from 4,850 to 4,928 rows (vendor bars, kept as served); `share_structure` `float_not_above_outstanding`: 147 rows (0.41%, under the check's 2% limit; 54 in the 2026-11-10 snapshot, 93 in the new one), Yahoo `floatShares` counting another share class than `sharesOutstanding` (A+H, multi-class issuers), as the spec's share-class caveat says.
- Rules held: no synthetic, interpolated or zero-filled rows; no CAPTCHA, login, paywall or WAF bypassed; raw files stay in `~/.lazyquant/dth/raw`, not in git.
- Row counts, restored snapshot -> after refresh (all 51 tables; max = latest date / timestamp in the table):

| table | rows before | rows after | max date before | max date after |
|---|---:|---:|---|---|
| `capital_events` | 23,515 | 23,999 | 2036-06-24 | 2036-06-24 |
| `central_bank_comms` | 1,938 | 1,944 | 2026-12-17 07:00:00 | 2026-12-17 15:00:00 |
| `classification` | 49,351 | 50,057 |  |  |
| `classification_nodes` | 185 | 185 |  |  |
| `commodity_fundamentals` | 13,040 | 13,040 | 2027-08-31 | 2027-08-31 |
| `commodity_positioning_1w` | 172,621 | 174,313 | 2026-11-03 | 2026-12-14 |
| `corporate_actions` | 622,652 | 667,280 | 2026-11-08 | 2026-12-16 |
| `crypto_derivatives_1d` | 1,559 | 1,559 | 2026-12-16 | 2026-12-16 |
| `crypto_funding_8h` | 372,305 | 385,845 | 2026-11-09 05:00:00 | 2026-12-17 11:00:00 |
| `crypto_ohlcv_1d` | 187,600 | 220,057 | 2026-11-08 | 2026-12-16 |
| `delisting_events` | 1,378 | 1,378 | 2027-04-01 | 2027-04-01 |
| `earnings_events` | 21,974 | 23,060 | 2026-12-17 07:00:00 | 2026-12-17 13:32:31 |
| `equity_ohlcv_1d` | 140,545,365 | 146,078,029 | 2026-11-08 | 2026-12-16 |
| `etf_ohlcv_1d` | 646,266 | 650,829 | 2026-11-06 | 2026-12-16 |
| `factor_returns_1d` | 386,217 | 386,987 | 2026-09-30 | 2026-10-30 |
| `filing_documents` | 340 | 491 | 2026-12-16 21:55:54 | 2026-12-17 13:32:31 |
| `filings` | 67,811 | 71,389 | 2026-11-06 21:32:08 | 2026-12-17 13:32:31 |
| `foreign_flow_1d` | 1,022,082 | 1,045,461 | 2026-11-09 | 2026-12-17 |
| `free_float` | 38,542 | 39,825 | 2026-08-03 | 2026-11-16 |
| `fundamental_concepts` | 2,072 | 2,072 |  |  |
| `fundamental_facts` | 18,954,503 | 19,190,293 | 2026-10-10 | 2026-11-30 |
| `fundamental_ratios` | 6,132,341 | 6,272,670 | 2026-11-06 | 2026-12-16 |
| `fundamental_snapshot` | 764 | 1,248 | 2026-11-09 | 2026-12-18 |
| `future_ohlcv_1d` | 239,523 | 240,629 | 2026-11-06 | 2026-12-16 |
| `fx_ohlcv_1d` | 298,471 | 299,843 | 2026-11-07 | 2026-12-16 |
| `index_membership` | 76,028 | 94,581 | 2026-11-10 | 2026-12-17 |
| `index_ohlcv_1d` | 713,696 | 716,375 | 2026-11-06 | 2026-12-16 |
| `index_rebalance_events` | 18,566 | 19,299 | 2026-12-04 | 2026-12-04 |
| `index_valuation_1d` | 2,877 | 2,877 | 2026-10-21 | 2026-10-21 |
| `index_weights` | 11,487 | 22,945 | 2026-11-08 | 2026-12-16 |
| `insider_trades` | 1,000 | 1,086 | 2026-12-17 02:57:30 | 2026-12-17 02:57:30 |
| `institutional_holdings` | 2,846 | 2,846 | 2026-11-16 21:39:15 | 2026-11-16 21:39:15 |
| `instruments` | 51,033 | 53,155 |  |  |
| `investor_flow_1d` | 35,128 | 35,128 | 2026-12-16 | 2026-12-16 |
| `macro_release_calendar` | 487 | 489 | 2026-12-16 11:00:00 | 2026-12-17 11:00:00 |
| `macro_series` | 1,554,043 | 1,556,958 | 2026-11-09 | 2026-12-17 |
| `macro_series_meta` | 5,178 | 5,178 |  |  |
| `news_articles` | 433 | 440 | 2026-12-17 09:00:00 | 2026-12-17 15:00:00 |
| `options_summary_1d` | 38,702 | 38,729 | 2026-12-16 | 2026-12-16 |
| `order_flow_1d` | 677,334 | 698,321 | 2026-11-06 | 2026-12-17 |
| `ownership_holders` | 13,827 | 14,152 | 2026-11-04 | 2026-12-11 |
| `ownership_network_edges` | 7,723 | 18,357 | 2026-10-09 | 2026-12-11 |
| `ownership_network_nodes` | 6,028 | 13,473 |  |  |
| `ownership_subsidiaries` | 8,348 | 8,398 | 2026-09-23 | 2026-09-23 |
| `policy_rate_decisions` | 227 | 227 | 2026-11-05 | 2026-11-05 |
| `positioning_1w` | 40,537 | 41,115 | 2026-11-03 | 2026-12-14 |
| `research_reports` | 78 | 79 | 2026-12-16 15:20:00 | 2026-12-16 15:20:00 |
| `share_structure` | 20,476 | 35,887 | 2026-11-10 | 2026-12-17 |
| `short_interest` | 197,624 | 198,441 | 2026-12-16 | 2026-12-16 |
| `text_posts` | 71,135 | 80,373 | 2026-11-09 | 2026-12-17 |
| `yield_curve_1d` | 374,368 | 374,383 | 2026-12-16 | 2026-12-16 |

## 2026-12-29 - price rows that are no prices
Checked on the price tables of the committed snapshot. `dth update` no longer stores such rows and takes the stored ones out with the next update of the market; the rule is in [UPDATING.md](UPDATING.md#rows-that-are-no-prices).

- Open, high, low and volume all 0: 40 rows of shares (vn 21, br 13, my 5, us 1) and 2 of indices (ar 1, vn 1); none in ETFs, FX, futures and crypto.
- Weekend days of shares on which nothing traded or moved: sa 3,341 rows (98 Thursdays from 2010 to 2013, before its weekend moved to Friday and Saturday), il 5 rows (Fridays from 2012 to 2014).
- **Left in the lake:** 1,193 weekdays in 32 markets, about 275,000 rows of shares, on which every row is flat with volume 0. Most are public holidays that the vendor filled with the close before. Without the calendar of each exchange they cannot be told from a real day whose volumes the vendor lost.
