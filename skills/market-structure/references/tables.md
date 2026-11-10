# Tables of `market-structure`

Generated from `catalog/` by `dh skills generate`. Types: str, f64, i64, i32, bool, date, datetime (UTC, ms, tz-naive).
Explore live: `dh describe <table>`, `dh sample <table>`, `dh sql "select ..."`.

| table | what |
|---|---|
| [`foreign_flow_1d`](#foreign_flow_1d) | Foreign investor trading flow (daily) |
| [`classification`](#classification) | Instrument classification (multi-level) |
| [`index_membership`](#index_membership) | Index membership snapshots |
| [`index_weights`](#index_weights) | Index constituents with weights (dated snapshots) |
| [`free_float`](#free_float) | Index free-float and capping factors (point-in-time) |
| [`share_structure`](#share_structure) | Share structure (shares outstanding, free float, foreign holdings; snapshots) |

## `foreign_flow_1d` - Foreign investor trading flow (daily)

Daily foreign buy/sell value and volume plus remaining foreign ownership room per stock (Vietnam 'GD NDTNN').

- **domain / path**: `flows/foreign_flow_1d`  (partition `market`, frequency `1d`)
- **grain** (unique key): `market, symbol, date`
- **time**: column `date` (session_date); available: after the session close; point-in-time safe: True
- **refresh**: live - `dh refresh foreign_flow_1d`
- **sources**: `vndirect`
- **see also**: `order_flow_1d`, `equity_ohlcv_1d`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `date` | date |  | Observation date: the local exchange session date for prices, the reference period end for macro series. |
| `exchange` | str |  | Exchange / board (HOSE, HNX, UPCOM, NASDAQ, NYSE, TSE ...). |
| `buy_val` | f64 | vnd | Buy value. |
| `sell_val` | f64 | vnd | Sell value. |
| `net_val` | f64 | vnd | buy_val - sell_val. |
| `buy_vol` | f64 | shares | Bought volume. |
| `sell_vol` | f64 | shares | Sold volume. |
| `net_vol` | f64 | shares | Net volume (buy - sell, or bid - offer for order flow). |
| `total_room` | f64 | shares | Total foreign ownership room. |
| `current_room` | f64 | shares | Remaining foreign room. |
| `room_pct` | f64 | percent | current_room / total_room * 100. |

**Checks** (`dh validate`): `net_equals_buy_minus_sell`

## `classification` - Instrument classification (multi-level)

Long table mapping each instrument to every level of a classification scheme: ICB (vn), GICS sector (index members), and the exchanges' own schemes - jpx33/jpx17/topix_size (jp), twse_industry (tw), csrc (cn), krx_industry and wics (kr) - plus nasdaq (us) and eastmoney (cn, hk) vendor labels. One stock can have rows in several schemes.

- **domain / path**: `reference/classification`  (partition `market`, frequency `snap`)
- **grain** (unique key): `market, symbol, scheme, level`
- **time**: column `None` (snapshot); available: None; point-in-time safe: None
- **refresh**: live - `dh refresh classification`
- **sources**: `vndirect`, `wikipedia`, `yahoo`, `jpx`, `twse`, `tpex`, `szse`, `sse`, `exchange_listings`, `nasdaq`, `eastmoney`, `wiseindex`
- **see also**: `classification_nodes`, `instruments`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `scheme` | str |  | Classification scheme: icb / gics / vendor. |
| `level` | i32 |  | Depth in the classification hierarchy (1 = broadest). |
| `code` | str |  | Classification code within the scheme. |
| `name_en` | str |  | English name. |
| `name_local` | str |  | Name in the local language (Vietnamese for vn). |

**Caveats**
- Schemes are not comparable: filter on `scheme` (jpx33, csrc, nasdaq ... have their own codes and depth). Names of csrc, krx_industry, twse_industry and eastmoney are in the local language; name_en is empty where the source gives none.
- Current classification only - companies change industry; no history. Do not use it to rebuild past sector weights without a caveat.

## `index_membership` - Index membership snapshots

Constituent lists of indices as dated snapshots: for each (index, effective_date) the full list of symbols.
Vietnam: exchange basket-change notices (VN30, VNX50, HNX30 ...) with the true announcement time. Other markets: the current
constituent list as a dated snapshot (history is NOT implied) from the index provider where a file exists (TOPIX tiers, Nikkei 225, CSI/SSE/SZSE,
Nasdaq-100, TPEx; ETF holdings for the S&P indices and the Dow; WiseIndex WICS) and from Wikipedia otherwise (STOXX 600, Hang Seng, KOSPI 200 ...).
`quality` says which: official_file | etf_holdings | vendor_file | wikipedia_list.

- **domain / path**: `reference/index_membership`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, index, symbol, effective_date`
- **time**: column `effective_date` (effective); available: available_at; null -> assume effective_date; point-in-time safe: True
- **refresh**: mixed - `dh update index_membership`
- **sources**: `hnx_vsd_notices`, `wikipedia`, `jpx`, `nikkei`, `csindex`, `szse`, `ssga`, `nasdaq`, `tpex`, `wiseindex`
- **see also**: `index_weights`, `share_structure`, `free_float`, `instruments`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `index` | str |  | Index code the row belongs to (VN30, VNX50, HNX30 ...). |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `effective_date` | date |  | As-of key. The list is valid from this date until the next snapshot of the same index. |
| `available_at` | datetime |  | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. |
| `available_basis` | str |  | How available_at was determined (exchange_publication, publication_date_end_of_ICT_day, verified_mirror_publication, disclosure_date, acceptance_time ...). |
| `quality` | str |  | Extraction quality label from the source pipeline. |
| `source` | str |  | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |

**Caveats**
- For us/gb/de/... only the CURRENT list exists: backtests that start earlier suffer survivorship bias.
- Some vn snapshots are 'variable_count_unverified_completeness' in the source; membership may be partial.

## `index_weights` - Index constituents with weights (dated snapshots)

Weight of every constituent in an index, as published by the index provider or by the ETF that replicates it, as a dated snapshot:
TOPIX (+ size tiers) and Nikkei 225 (jp), CSI 300 / 500 / 1000 / 2000 / 800 / A500 / 100, SSE 50 / 180, STAR 50, dividend indices (cn),
S&P 500 / 400 / 600 and Dow Jones via the State Street SPDR holdings (us), WICS sector indices with float-adjusted applied shares (kr).
Every constituent of an index with weights is also written to `index_membership`; indices without published weights (Nasdaq-100, SZSE, TPEx, STOXX 600)
appear only there. KEY RULE: join on `effective_date` (the date inside the file). `available_at` is the retrieval time of the file, which is never
earlier than its publication, so `available_at <= t` is safe but late. History starts at the first refresh: earlier compositions are not implied.

- **domain / path**: `reference/index_weights`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, index, symbol, effective_date`
- **time**: column `effective_date` (effective); available: available_at (retrieval time, conservative); point-in-time safe: True
- **refresh**: live - `dh update index_weights`
- **sources**: `jpx`, `nikkei`, `csindex`, `ssga`, `wiseindex`
- **see also**: `index_membership`, `share_structure`, `free_float`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `index` | str |  | Index code the row belongs to (VN30, VNX50, HNX30 ...). |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `effective_date` | date |  | Date the file is valid for (TOPIX: quarter/month end; CSI: last month-end; SPDR: holdings date; WICS: trading day). |
| `available_at` | datetime |  | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. |
| `available_basis` | str |  | How available_at was determined (exchange_publication, publication_date_end_of_ICT_day, verified_mirror_publication, disclosure_date, acceptance_time ...). |
| `index_weight` | f64 | ratio | Weight of the constituent in the index as a fraction (0.0785 = 7.85 %); a full index sums to about 1. |
| `shares_held` | f64 | shares | Shares of the constituent held by the ETF that replicates the index (ETF holdings files only). |
| `index_shares` | i64 | shares | Applied (float-adjusted) share count of the provider; only WICS (kr) publishes it for free. |
| `source` | str |  | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `source_url` | str |  | URL of the page/document the row was extracted from. |

**Caveats**
- Weights are provider- or ETF-specific: SPDR weights (SPY, MDY, SPSM, DIA) equal the index weights up to ETF tracking and cash (<0.5 %); the Nikkei 225 weight is a price weight; CSI weights are float-adjusted; TOPIX weights are float-adjusted market-cap weights.
- No official free-float factor is published free for these indices. Use share_structure (free_float_ratio) as an estimate.
- Current compositions only, at the date of each file: building past weights from this table needs snapshots you collected earlier. Survivorship bias for backtests that start before the first snapshot.
- Hang Seng (HSI, HSCEI, HS Tech), KOSPI 200 / KOSDAQ 150 (KRX needs a login), Euro Stoxx 50, STOXX 600, DAX, CAC 40 and the TWSE Taiwan 50 publish weights only behind a licence or login: they are in index_membership (Wikipedia) without weights.

**Checks** (`dh validate`): `weight_in_unit_interval`

## `free_float` - Index free-float and capping factors (point-in-time)

Free-float factor, capping factor and index shares per (index, symbol) as published in the exchange's periodic index
review notices. KEY RULE: join on `effective_date` (the day the factor starts to apply). `available_at` is when the
notice was published (about 2 weeks earlier); it is null for rows rebuilt from archived documents, in which case assume
availability on `effective_date`. NEVER join on a retrieval/scrape time.

- **domain / path**: `structure/free_float`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, index, symbol, effective_date`
- **time**: column `effective_date` (effective); available: available_at if not null else effective_date; point-in-time safe: True
- **refresh**: snapshot - snapshot table: no live source in this repo (exchange notices are PDF/HTML announcements); kept as published
- **sources**: `hnx_vsd_notices`
- **see also**: `index_membership`, `ownership_holders`, `capital_events`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `index` | str |  | Index code the row belongs to (VN30, VNX50, HNX30 ...). |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `effective_date` | date |  | As-of key: the factor applies from this date until the next effective_date of the same (index, symbol). |
| `available_at` | datetime |  | Notice publication instant; null for 'retrieval_only' rows (22% of the migrated data). |
| `available_basis` | str |  | How available_at was determined (exchange_publication, publication_date_end_of_ICT_day, verified_mirror_publication, disclosure_date, acceptance_time ...). |
| `free_float_factor` | f64 | ratio | Free-float ratio in (0, 1]: share of outstanding shares counted by the index. |
| `capping_factor` | f64 | ratio | Index capping factor in (0, 1]. |
| `index_shares` | i64 | shares | Number of shares used by the index calculation. |
| `quality` | str |  | Extraction quality label from the source pipeline. |
| `source_url` | str |  | URL of the page/document the row was extracted from. |

**Caveats**
- About 2% of rows were published AFTER their effective_date (late notices, up to 91 days). dh.free_float_asof(mode='applied') therefore starts a factor at max(effective_date, publication date), never earlier.
- Duplicates in the legacy files (one row per source document) were collapsed: the earliest available_at wins.
- Index composition is time-varying: a symbol appears only for the indices it belonged to on that effective_date.
- Legacy `time` column was 'announced_at, else the 2026-10-12 retrieval time'. It is dropped here because joining on it puts old facts in the future.

**Checks** (`dh validate`): `factor_in_unit_interval`; `announced_not_after_effective`

## `share_structure` - Share structure (shares outstanding, free float, foreign holdings; snapshots)

One row per (stock, snapshot day): shares outstanding, the vendor's free-float shares and ratio, exchange-listed tradable shares, market cap and, where an
exchange publishes them, foreign investors' holding and legal limit. Covers Vietnam, China, US, Europe, Korea, Japan, Singapore, Hong Kong and Taiwan
(every stock of the lake in those markets). Each refresh adds a new snapshot_date; history before the first snapshot does NOT exist.
Sources by priority: SEC (us), SZSE and TWSE/TPEx (official), Eastmoney (cn, hk, us), Yahoo (everyone; the only free-float source).

- **domain / path**: `structure/share_structure`  (partition `market`, frequency `snap`)
- **grain** (unique key): `market, symbol, snapshot_date`
- **time**: column `snapshot_date` (snapshot); available: snapshot_date; point-in-time safe: only from snapshot_date onwards
- **refresh**: live - `dh update share_structure`
- **sources**: `sec_xbrl`, `szse`, `twse`, `eastmoney`, `yahoo`
- **see also**: `free_float`, `index_weights`, `fundamental_snapshot`, `foreign_flow_1d`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `snapshot_date` | date |  | Date the snapshot was taken. Snapshot tables say nothing about earlier dates. |
| `shares_outstanding` | f64 | shares | Shares issued (ordinary / common). Source in shares_source: official filing or exchange list first, then an aggregator. |
| `float_shares` | f64 | shares | Free-float shares as estimated by the vendor (excludes insiders and strategic holders). Not the index provider's own float. |
| `free_float_ratio` | f64 | ratio | float_shares / shares outstanding as reported by the same vendor (so share classes agree); null when not in (0, 1.05]. |
| `tradable_shares` | f64 | shares | Shares the exchange lists as freely tradable (e.g. SZSE tradable A shares). Larger than the investable free float when strategic holders exist. |
| `market_cap` | f64 | currency | Market capitalisation. |
| `public_float_value` | f64 | currency | Market value of shares held by non-affiliates at the end of the issuer's second fiscal quarter (SEC cover page, annual). |
| `currency` | str |  | ISO-4217 currency the prices/values are quoted in. |
| `foreign_shares` | f64 | shares | Shares held by foreign (and mainland) investors. |
| `foreign_ownership_ratio` | f64 | ratio | Share of the company held by foreign investors, as a fraction. |
| `foreign_limit_ratio` | f64 | ratio | Legal ceiling of foreign ownership as a fraction (1.0 = no limit). |
| `insider_ratio` | f64 | ratio | Fraction of shares held by insiders (vendor estimate). |
| `institution_ratio` | f64 | ratio | Fraction of shares held by institutions (vendor estimate). |
| `shares_source` | str |  | Where shares_outstanding came from (sec, szse, twse_tpex, eastmoney, yahoo). |
| `float_source` | str |  | Where float_shares came from (yahoo). |

**Caveats**
- NOT usable for historical backtests: values are as of snapshot_date. Use a stored series of snapshots to see changes.
- float_shares is a VENDOR estimate (Yahoo/Morningstar: excludes insiders and strategic holders), not the index provider's free-float factor, and covers whatever Yahoo covers. Where it is null, tradable_shares (cn, hk) is an upper bound of the free float.
- Share classes: shares_outstanding is the ordinary-share count of the cited source; dual-listed and multi-class issuers (A+H shares, GOOG/GOOGL) can differ between sources. free_float_ratio uses one vendor's pair so the classes agree.
- US: SEC cover-page values are the latest filing (up to a quarter old); issuers with several share classes are skipped there and fall back to Yahoo.
- foreign_* exist only for Taiwan (TWSE and TPEx foreign + mainland investors). Vietnam's foreign room is in foreign_flow_1d; Korea's and Japan's foreign ownership is not available free.
- market_cap is in the listing currency of `currency` (Yahoo, Eastmoney); quotes of China A shares are CNY.

**Checks** (`dh validate`): `float_not_above_outstanding`; `ratios_in_unit_interval`
