# Market structure (indices, float, ownership, sectors)

What an index or an exchange knows about a stock besides its price: who is in which index and with what weight, how many shares exist and how many float, how much foreigners hold, and the exchange's own sector.

## Tables
| table | content | markets |
|---|---|---|
| `index_weights` | weight of each constituent (fraction), ETF shares held, applied shares; dated snapshots | jp (TOPIX, Nikkei 225), cn (CSI 300/500/1000/2000/800/A500/100, SSE 50/180, STAR 50, dividend), us (S&P 500/400/600, Dow), kr (WICS sectors) |
| `index_membership` | constituent lists (also every index above); `quality` = official_file / etf_holdings / vendor_file / wikipedia_list | + SZSE, ChiNext, Nasdaq-100, TPEx, TOPIX tiers (Core30/Large70/Mid400/Small), STOXX 600, Hang Seng, KOSPI 200, Euro Stoxx 50, STI, VN baskets |
| `share_structure` | shares outstanding, **free-float shares and ratio**, tradable shares, market cap, foreign holding and legal limit; one snapshot per refresh | vn (HOSE), cn, us, eu, kr, jp, sg, hk, tw |
| `classification` | many schemes per stock: `jpx33` `jpx17` `topix_size` (jp), `twse_industry` (tw), `csrc` (cn), `krx_industry` `wics` (kr), `nasdaq` (us), `eastmoney` (cn, hk), `icb` (vn), `gics` | all nine |
| `free_float` | Vietnam index free-float and capping factors (exchange notices, point-in-time) | vn |
| `foreign_flow_1d` | Vietnam foreign buy/sell and remaining room | vn |

## Where each number comes from (trust)
| need | vn | cn | us | eu | kr | jp | sg | hk | tw |
|---|---|---|---|---|---|---|---|---|---|
| index weights | exchange notices (factors) | **CSI** (official) | **SPDR ETF holdings** | - | WiseIndex WICS | **JPX TOPIX, Nikkei** (official) | - | - | - |
| index members | notices | CSI, SZSE | SPDR, Nasdaq | Wikipedia (STOXX 600, SX5E, DAX ...) | Wikipedia | JPX tiers | Wikipedia | Wikipedia | TPEx |
| shares outstanding | Yahoo (HOSE only) | SZSE (official), Eastmoney | **SEC** (official), Eastmoney | Yahoo | Yahoo | Yahoo | Yahoo | Eastmoney, Yahoo | **TWSE/TPEx** (official) |
| free float | Yahoo | Yahoo; SZSE/Eastmoney `tradable_shares` | Yahoo | Yahoo | Yahoo; WICS applied shares | Yahoo | Yahoo | Yahoo | Yahoo |
| foreign holding | foreign_flow_1d (room) | - | - | - | - | - | - | - | **TWSE/TPEx** |
| sectors | ICB | CSRC, Eastmoney | Nasdaq, GICS | - | KRX, WICS | JPX 33/17 | - | Eastmoney | TWSE industry |
Trust tiers per source are in [../sources.md](../sources.md) (official / institutional / aggregator / community). **Free float is a vendor estimate (Yahoo), not the index provider's factor**: no free source publishes those (KRX needs a login, Hang Seng and STOXX are licensed).

## Recipes
```python
import data_harness as dh, polars as pl

# index weights as of a date, point-in-time (effective_date <= t AND available_at <= t), latest snapshot per stock
w = (dh.load("index_weights", market="jp").filter(pl.col("index") == "TOPIX", pl.col("effective_date") <= pl.date(2026, 10, 1))
       .sort("effective_date").group_by("symbol").last())

# free-float market cap of the CSI 300 (float ratio from the vendor, weight from the index)
ss = dh.load("share_structure", market="cn").sort("snapshot_date").group_by("symbol").last()
fcap = ss.with_columns((pl.col("market_cap") * pl.col("free_float_ratio").fill_null(1.0)).alias("float_cap"))

# foreign ownership vs legal limit in Taiwan
dh.load("share_structure", market="tw").filter(pl.col("foreign_ownership_ratio") > 0.5).sort("foreign_ownership_ratio", descending=True)

# stocks of one official sector
dh.load("classification", market="jp").filter(pl.col("scheme") == "jpx33", pl.col("name_en") == "Banks")
```
```bash
dh update --domain market-structure --plan     # what runs and how long
dh update index_weights                        # weights + constituent lists (~30 s)
dh update share_structure --only tw,sg         # one market; the full run takes an hour (Yahoo: ~5 stocks/s)
dh update classification
```

## Caveats
- **Snapshots, not history.** `index_weights` / `index_membership` / `share_structure` start at your first refresh. Join on `effective_date` (weights) or `snapshot_date` (shares); never backfill a past date with today's values.
- **Weights differ by provider**: TOPIX and CSI weights are float-adjusted market-cap weights; the Nikkei 225 weight is a price weight; SPDR weights are an ETF's holdings (equal to the index within tracking error and cash). Do not mix providers in one panel.
- **`float_shares` ≠ index free float.** It is Yahoo's (Morningstar-style) estimate; `tradable_shares` (cn, hk) is the exchange's listed-tradable count and overstates the free float when strategic holders exist. `free_float_ratio` divides a vendor's float by the same vendor's share count so share classes agree.
- **Gaps (no free machine-readable source found, 2026-11):** Hang Seng / HSCEI / HS Tech weights (hsi.com.hk API refuses scripts), KOSPI 200 and KOSDAQ 150 weights and KRX free-float (data.krx.co.kr needs a login), Euro Stoxx 50 / STOXX 600 / DAX / CAC 40 weights (licensed), TWSE Taiwan 50 weights, Russell indices (iShares and Invesco block scripts), STI weights (FTSE Russell PDF only), shares of HNX and UPCoM stocks, foreign ownership outside Taiwan and Vietnam. They are in `index_membership` (Wikipedia) without weights where a list exists.
- Eastmoney (cn, hk, us) is an unofficial aggregator API with Chinese labels: it can change or throttle without notice; the official source wins wherever both exist.
- Always say which source a number comes from: `share_structure.shares_source` / `float_source`, `index_membership.quality`, `index_weights.source`.

<!-- dh:generated:start -->
## Tables (generated)

Generated from `catalog/` by `dh skills generate`. Types: str, f64, i64, i32, bool, date, datetime (UTC, ms, tz-naive). Full point-in-time matrix: [../point-in-time.md](../point-in-time.md#pit-matrix). Explore live: `dh describe <table>`, `dh sample <table>`.

| table | what | time column | PIT |
|---|---|---|---|
| [`foreign_flow_1d`](vietnam-market.md#foreign_flow_1d) | Foreign investor trading flow (daily) | `date` | safe |
| [`investor_flow_1d`](equities.md#investor_flow_1d) | Daily institutional and cross-border investor flows | `date` | safe |
| [`short_interest`](equities.md#short_interest) | Short sale volume and reportable short positions | `date` | safe |
| [`classification`](#classification) | Instrument classification (multi-level) | `-` | NOT SAFE |
| [`delisting_events`](equities.md#delisting_events) | Equity delisting notices and events | `effective_date` | safe |
| [`index_membership`](#index_membership) | Index membership snapshots | `effective_date` | safe |
| [`index_rebalance_events`](#index_rebalance_events) | Index rebalance and constituent change events | `effective_date` | safe |
| [`index_weights`](#index_weights) | Index constituents with weights (dated snapshots) | `effective_date` | safe |
| [`free_float`](vietnam-market.md#free_float) | Index free-float and capping factors (point-in-time) | `effective_date` | safe |
| [`institutional_holdings`](#institutional_holdings) | Institutional equity holdings (SEC 13F-HR & ETF daily holdings) | `available_at` | safe |
| [`share_structure`](#share_structure) | Share structure (shares outstanding, free float, foreign holdings; snapshots) | `snapshot_date` | NOT SAFE |

Download / update: `dh update --domain market-structure` or `python scripts/update.py --domain market-structure` (`classification`, `index_membership`, `index_rebalance_events`, `index_weights`, `institutional_holdings`, `share_structure`); `--full` rebuilds history.

Also relevant here (documented in full in their own domain file):

- [`foreign_flow_1d`](vietnam-market.md#foreign_flow_1d) - Foreign investor trading flow (daily). safe: as of `date` after the close (`decision='close'`); trade the next session. **LOOK-AHEAD**: Known after the close of the session: shift by one day if you trade the same close.
- [`investor_flow_1d`](equities.md#investor_flow_1d) - Daily institutional and cross-border investor flows. safe: as of `date` after the close (`decision='close'`); trade the next session
- [`short_interest`](equities.md#short_interest) - Short sale volume and reportable short positions. safe: `dh.asof_join(panel, t, right_available='available_at')`. **LOOK-AHEAD**: `available_at` can be null or estimated: fallback rule `available_at (next-day for FINRA/TWSE; ~1-week reporting lag for HK SFC)`; never substitute a scrape time.
- [`delisting_events`](equities.md#delisting_events) - Equity delisting notices and events. safe: as-of on `effective_date`, usable from `max(effective_date, available_at)`
- [`free_float`](vietnam-market.md#free_float) - Index free-float and capping factors (point-in-time). safe: `dh.free_float_asof(panel, ff, index=..., mode='applied')`. **LOOK-AHEAD**: `available_at` can be null or estimated: fallback rule `available_at if not null else effective_date`; never substitute a scrape time.

<a id="classification"></a>
### `classification` - Instrument classification (multi-level)

Long table mapping each instrument to every level of a classification scheme: ICB (vn), GICS sector (index members), and the exchanges' own schemes - jpx33/jpx17/topix_size (jp), twse_industry (tw), csrc (cn), krx_industry and wics (kr) - plus nasdaq (us) and eastmoney (cn, hk) vendor labels. One stock can have rows in several schemes.

| | |
|---|---|
| domain / path | `reference/classification` |
| partition | `market` |
| frequency | `snap` |
| grain (unique key) | `market, symbol, scheme, level` |
| refresh | live - `dh refresh classification` |
| sources | `vndirect` (aggregator), `wikipedia` (community), `yahoo` (aggregator), `jpx` (official), `twse` (official), `tpex` (official), `szse` (official), `sse` (official), `exchange_listings` (official), `nasdaq` (official), `eastmoney` (aggregator), `wiseindex` (aggregator) |
| see also | `classification_nodes`, `instruments` |

**Look-ahead / point-in-time**

- time column: `-` (snapshot)
- available: n/a (no time column)
- pit_safe: `n/a (no time column)`
- safe join: snapshot: use only from `the refresh day` on; never backfill earlier dates
- **LOOK-AHEAD WARNING**: Snapshot table: not backtestable before its snapshot / first refresh; never backfill the past with it.
- **LOOK-AHEAD WARNING**: Today's classification only (no history): sector labels in a backtest leak the present (sector changes, survivors).

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `symbol` | str | - | no (key) | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `scheme` | str | - | no (key) | Classification scheme: icb / gics / vendor. |
| `level` | i32 | - | no (key) | Depth in the classification hierarchy (1 = broadest). |
| `code` | str | - | yes | Classification code within the scheme. |
| `name_en` | str | - | yes | English name. |
| `name_local` | str | - | yes (may be all null) | Name in the local language (Vietnamese for vn). |

**Caveats**
- Schemes are not comparable: filter on `scheme` (jpx33, csrc, nasdaq ... have their own codes and depth). Names of csrc, krx_industry, twse_industry and eastmoney are in the local language; name_en is empty where the source gives none.
- Current classification only - companies change industry; no history. Do not use it to rebuild past sector weights without a caveat.

<a id="index_membership"></a>
### `index_membership` - Index membership snapshots

Constituent lists of indices as dated snapshots: for each (index, effective_date) the full list of symbols.
Vietnam: exchange basket-change notices (VN30, VNX50, HNX30 ...) with the true announcement time. Other markets: the current
constituent list as a dated snapshot (history is NOT implied) from the index provider where a file exists (TOPIX tiers, Nikkei 225, CSI/SSE/SZSE,
Nasdaq-100, TPEx; ETF holdings for the S&P indices and the Dow; WiseIndex WICS) and from Wikipedia otherwise (STOXX 600, Hang Seng, KOSPI 200 ...).
`quality` says which: official_file | etf_holdings | vendor_file | wikipedia_list.

| | |
|---|---|
| domain / path | `reference/index_membership` |
| partition | `market` |
| frequency | `event` |
| grain (unique key) | `market, index, symbol, effective_date` |
| refresh | mixed - `dh update index_membership` |
| sources | `hnx_vsd_notices` (official), `wikipedia` (community), `jpx` (official), `nikkei` (official), `csindex` (official), `szse` (official), `ssga` (institutional), `nasdaq` (official), `tpex` (official), `wiseindex` (aggregator) |
| see also | `index_weights`, `share_structure`, `free_float`, `instruments` |

**Look-ahead / point-in-time**

- time column: `effective_date` (effective)
- available: available_at; null -> assume effective_date
- pit_safe: `yes`
- safe join: as-of on `effective_date`, usable from `max(effective_date, available_at)`
- **LOOK-AHEAD WARNING**: `available_at` can be null or estimated: fallback rule `available_at; null -> assume effective_date`; never substitute a scrape time.
- **LOOK-AHEAD WARNING**: Outside vn only the CURRENT list exists (one snapshot from the first refresh): a backtest that starts earlier is survivorship-biased.
- **LOOK-AHEAD WARNING**: Take the latest snapshot with `effective_date <= t` AND `available_at <= t`.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `index` | str | - | no (key) | Index code the row belongs to (VN30, VNX50, HNX30 ...). |
| `symbol` | str | - | no (key) | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `effective_date` | date | - | no (key) | Date the fact takes effect (the as-of key for slowly changing facts such as free-float factors). Table note: As-of key. The list is valid from this date until the next snapshot of the same index. **Time column of this table** (effective). **PIT: the fact applies from this day; usable only from `max(effective_date, available_at)`.** |
| `available_at` | datetime | - | yes (may be all null) | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. **PIT key: filter `available_at <= t` (null = unknown publication time: apply the table's fallback rule, never a scrape time).** |
| `available_basis` | str | - | yes (may be all null) | How available_at was determined (exchange_publication, publication_date_end_of_ICT_day, verified_mirror_publication, disclosure_date, acceptance_time ...). |
| `quality` | str | - | yes (may be all null) | Extraction quality label from the source pipeline. |
| `source` | str | - | yes | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |

**Caveats**
- For us/gb/de/... only the CURRENT list exists: backtests that start earlier suffer survivorship bias.
- Some vn snapshots are 'variable_count_unverified_completeness' in the source; membership may be partial.

<a id="index_rebalance_events"></a>
### `index_rebalance_events` - Index rebalance and constituent change events

Point-in-time index additions, deletions, and free-float/capping rebalance events across equity indices:
Vietnam VN30/VN100/VNX50/HNX30 transitions derived from HOSE/HNX/VSDC official notices (`free_float` and
`index_membership`), plus S&P 500 historical component additions and removals with effective dates and reasons.

| | |
|---|---|
| domain / path | `reference/index_rebalance_events` |
| partition | `market` |
| frequency | `event` |
| grain (unique key) | `market, index, symbol, effective_date, action` |
| refresh | live - `dh refresh index_rebalance_events` |
| sources | `hnx_vsd_notices` (official), `wikipedia` (community) |
| see also | `index_membership`, `index_weights`, `free_float` |

**Look-ahead / point-in-time**

- time column: `effective_date` (effective)
- available: available_at when published before effective_date; else effective_date
- pit_safe: `yes`
- safe join: as-of on `effective_date`, usable from `max(effective_date, available_at)`
- **LOOK-AHEAD WARNING**: `available_at` can be null or estimated: fallback rule `available_at when published before effective_date; else effective_date`; never substitute a scrape time.
- **LOOK-AHEAD WARNING**: Trade an announced change only from `available_at`; the change applies from `effective_date`.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `index` | str | - | no (key) | Index code the row belongs to (VN30, VNX50, HNX30 ...). |
| `symbol` | str | - | no (key) | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `effective_date` | date | - | no (key) | Date the fact takes effect (the as-of key for slowly changing facts such as free-float factors). Table note: Trading date on which the index change takes effect. **Time column of this table** (effective). **PIT: the fact applies from this day; usable only from `max(effective_date, available_at)`.** |
| `action` | str | - | no (key) | HIKE / CUT / HOLD for decisions; dividend / split for corporate actions. Table note: ADD / REMOVE / REBALANCE (free-float / capping / index-share adjustment). |
| `available_at` | datetime | - | yes (may be all null) | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. **PIT key: filter `available_at <= t` (null = unknown publication time: apply the table's fallback rule, never a scrape time).** |
| `free_float_factor` | f64 | ratio | yes (may be all null) | Free-float ratio in (0, 1]: share of outstanding shares counted by the index. |
| `capping_factor` | f64 | ratio | yes (may be all null) | Index capping factor in (0, 1]. |
| `index_shares` | i64 | shares | yes (may be all null) | Number of shares used by the index calculation. |
| `reason` | str | - | yes (may be all null) | Official or documented reason for a rebalance, delisting, or corporate event. |
| `source` | str | - | yes | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `source_url` | str | - | yes (may be all null) | URL of the page/document the row was extracted from. |
| `extraction_method` | str | - | yes | How the row was extracted: api / html_parser / xlsx_parser / agent_html / agent_browser (JS-rendered public page via agent-browser) / pdf_parser (PDF text layer, pypdf fallback) / anymd_pdf (Tesseract OSD upright 300 DPI pages + anymd Markdown) / agent_pdf_vision (anymd Markdown cross-checked against a vision reading of the page images with dh pdf-check; agent_pdf is its legacy name). Allowed values: catalog/normalization.yaml provenance.extraction_methods. |
| `extractor_version` | str | - | yes | Identifier and version of the extractor or parser (e.g. data-harness/0.1). |

**Caveats**
- Vietnam events are derived from consecutive HOSE/HNX/VSDC basket and free-float notices; the first observed snapshot is excluded from ADD events to avoid false additions.
- US S&P 500 component change events come from the curated Wikipedia S&P 500 changes log (community tier); verify against S&P Dow Jones Indices press releases before live trading.
- Direct index-provider rebalance notice PDFs for Nikkei 225, FTSE, HSI, STOXX, and CSI are behind WAF/login gates and are not scraped.

<a id="index_weights"></a>
### `index_weights` - Index constituents with weights (dated snapshots)

Weight of every constituent in an index, as published by the index provider or by the ETF that replicates it, as a dated snapshot:
TOPIX (+ size tiers) and Nikkei 225 (jp), CSI 300 / 500 / 1000 / 2000 / 800 / A500 / 100, SSE 50 / 180, STAR 50, dividend indices (cn),
S&P 500 / 400 / 600 and Dow Jones via the State Street SPDR holdings (us), WICS sector indices with float-adjusted applied shares (kr).
Every constituent of an index with weights is also written to `index_membership`; indices without published weights (Nasdaq-100, SZSE, TPEx, STOXX 600)
appear only there. KEY RULE: join on `effective_date` (the date inside the file). `available_at` is the retrieval time of the file, which is never
earlier than its publication, so `available_at <= t` is safe but late. History starts at the first refresh: earlier compositions are not implied.

| | |
|---|---|
| domain / path | `reference/index_weights` |
| partition | `market` |
| frequency | `event` |
| grain (unique key) | `market, index, symbol, effective_date` |
| refresh | live - `dh update index_weights` |
| sources | `jpx` (official), `nikkei` (official), `csindex` (official), `ssga` (institutional), `wiseindex` (aggregator) |
| see also | `index_membership`, `share_structure`, `free_float` |

**Look-ahead / point-in-time**

- time column: `effective_date` (effective)
- available: available_at (retrieval time, conservative)
- pit_safe: `yes`
- safe join: as-of on `effective_date`, usable from `max(effective_date, available_at)`
- **LOOK-AHEAD WARNING**: Dated snapshots that start at your first refresh: join on `effective_date`; never backfill a past date with today's weights.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `index` | str | - | no (key) | Index code the row belongs to (VN30, VNX50, HNX30 ...). |
| `symbol` | str | - | no (key) | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `effective_date` | date | - | no (key) | Date the fact takes effect (the as-of key for slowly changing facts such as free-float factors). Table note: Date the file is valid for (TOPIX: quarter/month end; CSI: last month-end; SPDR: holdings date; WICS: trading day). **Time column of this table** (effective). **PIT: the fact applies from this day; usable only from `max(effective_date, available_at)`.** |
| `available_at` | datetime | - | yes (may be all null) | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. **PIT key: filter `available_at <= t` (null = unknown publication time: apply the table's fallback rule, never a scrape time).** |
| `available_basis` | str | - | yes | How available_at was determined (exchange_publication, publication_date_end_of_ICT_day, verified_mirror_publication, disclosure_date, acceptance_time ...). |
| `index_weight` | f64 | ratio | yes (may be all null) | Weight of the constituent in the index as a fraction (0.0785 = 7.85 %); a full index sums to about 1. |
| `shares_held` | f64 | shares | yes (may be all null) | Shares of the constituent held by the ETF that replicates the index (ETF holdings files only). |
| `index_shares` | i64 | shares | yes (may be all null) | Number of shares used by the index calculation. Table note: Applied (float-adjusted) share count of the provider; only WICS (kr) publishes it for free. |
| `source` | str | - | yes | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `source_url` | str | - | yes (may be all null) | URL of the page/document the row was extracted from. |

**Caveats**
- Weights are provider- or ETF-specific: SPDR weights (SPY, MDY, SPSM, DIA) equal the index weights up to ETF tracking and cash (<0.5 %); the Nikkei 225 weight is a price weight; CSI weights are float-adjusted; TOPIX weights are float-adjusted market-cap weights.
- No official free-float factor is published free for these indices. Use share_structure (free_float_ratio) as an estimate.
- Current compositions only, at the date of each file: building past weights from this table needs snapshots you collected earlier. Survivorship bias for backtests that start before the first snapshot.
- Hang Seng (HSI, HSCEI, HS Tech), KOSPI 200 / KOSDAQ 150 (KRX needs a login), Euro Stoxx 50, STOXX 600, DAX, CAC 40 and the TWSE Taiwan 50 publish weights only behind a licence or login: they are in index_membership (Wikipedia) without weights.

**Checks** (`dh validate`)
- `weight_in_unit_interval`: violation `index_weight < 0 OR index_weight > 1`, tolerated 0.0

<a id="institutional_holdings"></a>
### `institutional_holdings` - Institutional equity holdings (SEC 13F-HR & ETF daily holdings)

Point-in-time institutional portfolio holdings parsed directly from official SEC EDGAR Form 13F-HR XML information
tables for major institutional investment managers (45-day PIT filing delay captured in `available_at`), plus daily
SPDR ETF holdings (`ssga`). Monetary `market_value` is normalized to canonical base USD (`raw_unit` and
`unit_multiplier` record SEC's pre-2023 thousands-of-USD vs post-2023 exact-USD reporting convention).

| | |
|---|---|
| domain / path | `structure/institutional_holdings` |
| partition | `market` |
| frequency | `event` |
| grain (unique key) | `market, manager_id, symbol, period_end, available_at` |
| refresh | live - `dh refresh institutional_holdings` |
| sources | `sec_edgar` (official), `ssga` (institutional) |
| see also | `index_weights`, `share_structure`, `insider_trades` |

**Look-ahead / point-in-time**

- time column: `available_at` (publication)
- available: available_at (SEC 13F acceptance time UTC, ~45 days after period_end)
- pit_safe: `yes`
- safe join: `dh.asof_join(panel, t, right_available='available_at')`
- **LOOK-AHEAD WARNING**: 13F holdings are public ~45 days after `period_end`: join on `available_at`.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `manager_id` | str | - | no (key) | Institutional manager or fund identifier (e.g. SEC 13F CIK or ETF ticker). |
| `manager_name` | str | - | yes | Display name of the institutional manager or fund. |
| `symbol` | str | - | no (key) | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `name` | str | - | yes (may be all null) | Display name (English where available). |
| `period_end` | date | - | no (key) | Last day of the fiscal period a fundamental fact covers. Table note: Quarter-end holdings date (13F-HR) or ETF holdings valuation date. **LOOK-AHEAD: period end, NOT publication - never join on it.** |
| `available_at` | datetime | - | no (key) | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. Table note: Exact SEC EDGAR 13F-HR acceptance timestamp (UTC ms) or ETF holdings retrieval timestamp. **Time column of this table** (publication). **PIT key: filter `available_at <= t` (null = unknown publication time: apply the table's fallback rule, never a scrape time).** |
| `shares_held` | f64 | shares | yes (may be all null) | Shares of the constituent held by the ETF that replicates the index (ETF holdings files only). |
| `market_value` | f64 | currency | yes (may be all null) | Market value of a holding or position in canonical base currency units. Table note: Normalized to canonical base USD (1 USD = 1.0); SEC 13F values prior to Jan 2023 were reported in thousands and scaled by 1000. |
| `currency` | str | - | yes | ISO-4217 currency the prices/values are quoted in. |
| `put_call` | str | - | yes (may be all null) | Option contract side (call / put) or null for underlying equity. |
| `accession` | str | - | yes (may be all null) | Regulator filing id (SEC accession number). |
| `source` | str | - | yes | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `source_url` | str | - | yes (may be all null) | URL of the page/document the row was extracted from. |
| `doc_hash` | str | - | yes (may be all null) | SHA-256 hex digest of the raw HTML/PDF/XLSX artifact cached under ~/.cache/equitysi-dh/raw/<source>/<doc_hash>.<ext>. |
| `extraction_method` | str | - | yes | How the row was extracted: api / html_parser / xlsx_parser / agent_html / agent_browser (JS-rendered public page via agent-browser) / pdf_parser (PDF text layer, pypdf fallback) / anymd_pdf (Tesseract OSD upright 300 DPI pages + anymd Markdown) / agent_pdf_vision (anymd Markdown cross-checked against a vision reading of the page images with dh pdf-check; agent_pdf is its legacy name). Allowed values: catalog/normalization.yaml provenance.extraction_methods. |
| `extractor_version` | str | - | yes | Identifier and version of the extractor or parser (e.g. data-harness/0.1). |
| `raw_unit` | str | - | yes (may be all null) | Original unit or scale reported in the source document before normalization (e.g. usd_million, ty_vnd, percent). |
| `unit_multiplier` | f64 | - | yes (may be all null) | Multiplicative factor applied to convert the raw reported number into the column's canonical unit (normalized = raw * unit_multiplier). |

**Caveats**
- ALWAYS join 13F holdings on `available_at` (filing date, up to 45 days after quarter-end), NEVER on `period_end`.
- SEC 13F XML reports CUSIPs; tickers are mapped where matched to SEC company tickers, otherwise the 9-character CUSIP is retained as `symbol` so no real holding is dropped.
- Multiple sub-manager or share-class rows for the same (manager_id, symbol, period_end, available_at) are aggregated by summing shares_held and market_value.

**Checks** (`dh validate`)
- `non_negative_holdings`: violation `shares_held < 0 OR market_value < 0`, tolerated 0.0

<a id="share_structure"></a>
### `share_structure` - Share structure (shares outstanding, free float, foreign holdings; snapshots)

One row per (stock, snapshot day): shares outstanding, the vendor's free-float shares and ratio, exchange-listed tradable shares, market cap and, where an
exchange publishes them, foreign investors' holding and legal limit. Covers Vietnam, China, US, Europe, Korea, Japan, Singapore, Hong Kong and Taiwan
(every stock of the lake in those markets). Each refresh adds a new snapshot_date; history before the first snapshot does NOT exist.
Sources by priority: SEC (us), SZSE and TWSE/TPEx (official), Eastmoney (cn, hk, us), Yahoo (everyone; the only free-float source).

| | |
|---|---|
| domain / path | `structure/share_structure` |
| partition | `market` |
| frequency | `snap` |
| grain (unique key) | `market, symbol, snapshot_date` |
| refresh | live - `dh update share_structure` |
| sources | `sec_xbrl` (official), `szse` (official), `twse` (official), `eastmoney` (aggregator), `yahoo` (aggregator) |
| see also | `free_float`, `index_weights`, `fundamental_snapshot`, `foreign_flow_1d` |

**Look-ahead / point-in-time**

- time column: `snapshot_date` (snapshot)
- available: snapshot_date
- pit_safe: `only from snapshot_date onwards`
- safe join: snapshot: use only from `snapshot_date` on; never backfill earlier dates
- **LOOK-AHEAD WARNING**: Only partly point-in-time safe: only from snapshot_date onwards. Availability rule: snapshot_date.
- **LOOK-AHEAD WARNING**: Snapshot table: not backtestable before its snapshot / first refresh; never backfill the past with it.
- **LOOK-AHEAD WARNING**: One snapshot per refresh: join on `snapshot_date`; never backfill a past date with today's shares, float or foreign room.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `symbol` | str | - | no (key) | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `snapshot_date` | date | - | no (key) | Date the snapshot was taken. Snapshot tables say nothing about earlier dates. **Time column of this table** (snapshot). **PIT: valid only from this day on; says nothing about earlier dates.** |
| `shares_outstanding` | f64 | shares | yes (may be all null) | Shares issued (ordinary / common). Source in shares_source: official filing or exchange list first, then an aggregator. |
| `float_shares` | f64 | shares | yes (may be all null) | Free-float shares as estimated by the vendor (excludes insiders and strategic holders). Not the index provider's own float. |
| `free_float_ratio` | f64 | ratio | yes (may be all null) | float_shares / shares outstanding as reported by the same vendor (so share classes agree); null when not in (0, 1.05]. |
| `tradable_shares` | f64 | shares | yes (may be all null) | Shares the exchange lists as freely tradable (e.g. SZSE tradable A shares). Larger than the investable free float when strategic holders exist. |
| `market_cap` | f64 | currency | yes (may be all null) | Market capitalisation. |
| `public_float_value` | f64 | currency | yes (may be all null) | Market value of shares held by non-affiliates at the end of the issuer's second fiscal quarter (SEC cover page, annual). |
| `currency` | str | - | yes (may be all null) | ISO-4217 currency the prices/values are quoted in. |
| `foreign_shares` | f64 | shares | yes (may be all null) | Shares held by foreign (and mainland) investors. |
| `foreign_ownership_ratio` | f64 | ratio | yes (may be all null) | Share of the company held by foreign investors, as a fraction. |
| `foreign_limit_ratio` | f64 | ratio | yes (may be all null) | Legal ceiling of foreign ownership as a fraction (1.0 = no limit). |
| `insider_ratio` | f64 | ratio | yes (may be all null) | Fraction of shares held by insiders (vendor estimate). |
| `institution_ratio` | f64 | ratio | yes (may be all null) | Fraction of shares held by institutions (vendor estimate). |
| `shares_source` | str | - | yes (may be all null) | Where shares_outstanding came from (sec, szse, twse_tpex, eastmoney, yahoo). |
| `float_source` | str | - | yes (may be all null) | Where float_shares came from (yahoo). |

**Caveats**
- NOT usable for historical backtests: values are as of snapshot_date. Use a stored series of snapshots to see changes.
- float_shares is a VENDOR estimate (Yahoo/Morningstar: excludes insiders and strategic holders), not the index provider's free-float factor, and covers whatever Yahoo covers. Where it is null, tradable_shares (cn, hk) is an upper bound of the free float.
- Share classes: shares_outstanding is the ordinary-share count of the cited source; dual-listed and multi-class issuers (A+H shares, GOOG/GOOGL) can differ between sources. free_float_ratio uses one vendor's pair so the classes agree.
- US: SEC cover-page values are the latest filing (up to a quarter old); issuers with several share classes are skipped there and fall back to Yahoo.
- foreign_* exist only for Taiwan (TWSE and TPEx foreign + mainland investors). Vietnam's foreign room is in foreign_flow_1d; Korea's and Japan's foreign ownership is not available free.
- market_cap is in the listing currency of `currency` (Yahoo, Eastmoney); quotes of China A shares are CNY.

**Checks** (`dh validate`)
- `float_not_above_outstanding`: violation `float_shares > shares_outstanding * 1.05`, tolerated 0.02
- `ratios_in_unit_interval`: violation `free_float_ratio <= 0 OR free_float_ratio > 1.05 OR foreign_ownership_ratio < 0 OR foreign_ownership_ratio > 1.0001`, tolerated 0.0
<!-- dh:generated:end -->
