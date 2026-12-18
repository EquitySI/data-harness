# Equities

## Tables
| table | what |
|---|---|
| `equity_ohlcv_1d` | daily bars, partition `market` (us, gb, de, fr, nl, es, it, ch, se, jp, kr, cn, hk, tw, in, au, ca, br, sg, vn, ...) |
| `instruments` | name, exchange, currency, country, sector, industry, status (filter `asset_class='equity'`) |
| `classification` | `gics` level 1 for non-vn (S&P names carry the real GICS sector), `icb` levels 1-4 for vn |
| `corporate_actions` | dividends (`amount`) and splits (`ratio`) by ex-date |
| `index_membership` | (more indices, weights and float: [market-structure](market-structure.md)) current constituents of ~35 indices (S&P 500, FTSE 100, DAX, MDAX, CAC 40, EURO STOXX 50, HSI, Nifty 50, Sensex, ASX 200, TSX 60, KOSPI 200, CSI 300, SET50, LQ45, KLCI, TA-35, OBX, OMX 25 ...) and VN history |
| `fundamental_snapshot` / `fundamental_facts` | valuation snapshot / statements (see [fundamentals](fundamentals.md)) |

## Where the universe comes from
Whole-exchange lists from the **exchanges themselves** (`exchange_listings`, trust: official): Nasdaq Trader (every US-listed ordinary share), Japan Exchange Group (Prime/Standard/Growth),
Taiwan TWSE + TPEx, ASX, Korea Exchange (KOSPI/KOSDAQ), Shenzhen. Exchanges without a reachable official list (Hong Kong, India NSE/BSE, London, Xetra, Euronext, Milan, Madrid, Nordics, SIX, Toronto/TSX-V/CSE, Sao Paulo, Mexico, Johannesburg, Singapore, Malaysia, Thailand, Indonesia, Tel Aviv, Istanbul, Warsaw, Shanghai, NZ, Saudi, Argentina, Chile ... ~35 job keys) are listed completely through Yahoo's screener (`screener`, trust: aggregator; every company with a market cap, no warrants/certificates), `instruments.source = 'screener'`. Index lists (`wikipedia`, community) and a curated large-cap list add names and `index_membership`.
`dh refresh equity_ohlcv_1d --only listings` (or `--only jp,tw,hk`) refreshes the exchange lists; a symbol Yahoo has no bars for is not asked again for 30 days.
`instruments.source` says which: `exchange`, `wikipedia`, `curated`, `yahoo`. Prices are always Yahoo (aggregator): cross-check before money decisions.

## Select a universe
```python
import data_harness as dh, polars as pl
inst = dh.load("instruments", asset_class="equity")
sp500 = dh.load("index_membership", market="us", index="SPX").sort("effective_date").unique("symbol", keep="last")   # CURRENT list
tech  = inst.filter((pl.col("market")=="us") & (pl.col("sector")=="Information Technology"))["symbol"].to_list()
px = dh.load("equity_ohlcv_1d", market="us", symbols=tech, start="2015-01-01")
```
Other lists: `index` codes in `index_membership` (`FTSE100`, `DAX`, `CAC40`, `HSI`, `NIFTY50`, `ASX200`, `TSX60`, `KOSPI200`, `STI`, `CSI300`, `IBOV`, `VN30`, ...).
`dh sql "select index, count(distinct symbol) n, max(effective_date) from index_membership group by 1 order by 2 desc"`

## Prices and returns
- `close` split-adjusted, `adj_close` split+dividend adjusted. Total return = `adj_close` pct change; price return = `close`.
- Cross-sectional work across currencies: use returns, not levels. Convert levels with `fx_ohlcv_1d`.
- **Minor units:** London (`gb`) prices are in pence (`currency=GBp`), Johannesburg in cents, Tel Aviv in agorot. Divide by 100 before comparing to GBP/ZAR/ILS.
- **Calendars differ.** Join markets by `date`; do not forward-fill a holiday into a return (a missing session is absent, not zero).
- Check suspicious bars: `high < low`, `close` outside `[low, high]` (rare in Yahoo equities), zero volume with price change.

## Corporate actions
```python
div = dh.load("corporate_actions", market="us", symbols="AAPL", action="dividend")        # ex-date, amount per share
# dividend yield (trailing 12m) on a date d:
```
Split-adjusted `close` already reflects splits. Cash dividends are only in `adj_close`. Vietnamese bonus shares / rights are in `capital_events` (not `corporate_actions`).

## Survivorship and coverage
- All non-vn universes are **today's** members/large caps: a strategy that "buys the S&P 500 constituents" over 2010-2026 sees only winners that stayed. Use them for cross-sectional factor studies with that caveat, or restrict to `index_membership` snapshots with real history (vn only).
- Vietnam includes delisted tickers (`instruments.status='delisted'`) but price history may be partial. Check `dh describe equity_ohlcv_1d` for rows/symbols per market.
- History start: 2010-01-01 for equities/ETFs (extend by changing `START_EQUITY` in `refresh.py` and `dh refresh equity_ohlcv_1d --full`).

## ADRs and dual listings
`market` is the trading venue: `TSM` (NYSE ADR) is `us`, `2330.TW` is `tw`. Link them yourself via `instruments.name`; there is no ISIN-level identity table for non-vn markets yet.

## Sector analysis
```python
sec = (px.join(inst.select("market","symbol","sector"), on=["market","symbol"])
         .sort("symbol","date").with_columns((pl.col("adj_close")/pl.col("adj_close").shift(1).over("symbol")-1).alias("r"))
         .group_by("sector","date").agg(pl.col("r").mean()))
```
Sector labels are today's classification (no history).

<!-- dh:generated:start -->
## Tables (generated)

Generated from `catalog/` by `dh skills generate`. Types: str, f64, i64, i32, bool, date, datetime (UTC, ms, tz-naive). Full point-in-time matrix: [../point-in-time.md](../point-in-time.md#pit-matrix). Explore live: `dh describe <table>`, `dh sample <table>`.

| table | what | time column | PIT |
|---|---|---|---|
| [`capital_events`](vietnam-market.md#capital_events) | Capital events (rights, bonus shares, issuance, charter capital) | `effective_date` | safe |
| [`insider_trades`](events-text.md#insider_trades) | Insider trading disclosures (SEC Form 4) | `available_at` | safe |
| [`investor_flow_1d`](#investor_flow_1d) | Daily institutional and cross-border investor flows | `date` | safe |
| [`short_interest`](#short_interest) | Short sale volume and reportable short positions | `date` | safe |
| [`corporate_actions`](#corporate_actions) | Dividends and stock splits | `date` | safe |
| [`equity_ohlcv_1d`](#equity_ohlcv_1d) | Equity daily OHLCV | `date` | safe |
| [`classification`](market-structure.md#classification) | Instrument classification (multi-level) | `-` | NOT SAFE |
| [`classification_nodes`](#classification_nodes) | Classification taxonomy nodes | `-` | static |
| [`delisting_events`](#delisting_events) | Equity delisting notices and events | `effective_date` | safe |
| [`institutional_holdings`](market-structure.md#institutional_holdings) | Institutional equity holdings (SEC 13F-HR & ETF daily holdings) | `available_at` | safe |
| [`share_structure`](market-structure.md#share_structure) | Share structure (shares outstanding, free float, foreign holdings; snapshots) | `snapshot_date` | NOT SAFE |

Download / update: `dh update --domain equities` or `python scripts/update.py --domain equities` (`investor_flow_1d`, `short_interest`, `corporate_actions`, `equity_ohlcv_1d`, `delisting_events`); `--full` rebuilds history.

Also relevant here (documented in full in their own domain file):

- [`capital_events`](vietnam-market.md#capital_events) - Capital events (rights, bonus shares, issuance, charter capital). safe: as-of on `effective_date`, usable from `max(effective_date, available_at)`. **LOOK-AHEAD**: Future-dated PLANNED events exist: filter `actual_date IS NOT NULL` for executed events; `available_at` is the disclosure date.
- [`insider_trades`](events-text.md#insider_trades) - Insider trading disclosures (SEC Form 4). safe: `dh.asof_join(panel, t, right_available='available_at')`. **LOOK-AHEAD**: Use the EDGAR acceptance time (`available_at`), not the transaction date.
- [`classification`](market-structure.md#classification) - Instrument classification (multi-level). NOT SAFE: snapshot: use only from `the refresh day` on; never backfill earlier dates. **LOOK-AHEAD**: Snapshot table: not backtestable before its snapshot / first refresh; never backfill the past with it.
- [`institutional_holdings`](market-structure.md#institutional_holdings) - Institutional equity holdings (SEC 13F-HR & ETF daily holdings). safe: `dh.asof_join(panel, t, right_available='available_at')`. **LOOK-AHEAD**: 13F holdings are public ~45 days after `period_end`: join on `available_at`.
- [`share_structure`](market-structure.md#share_structure) - Share structure (shares outstanding, free float, foreign holdings; snapshots). NOT SAFE: snapshot: use only from `snapshot_date` on; never backfill earlier dates. **LOOK-AHEAD**: Only partly point-in-time safe: only from snapshot_date onwards. Availability rule: snapshot_date.

<a id="investor_flow_1d"></a>
### `investor_flow_1d` - Daily institutional and cross-border investor flows

Daily buy, sell, and net share/value flows by investor class across Taiwan (TWSE T86 foreign investors, investment
trusts, and dealers) and Hong Kong / China Stock Connect (HKEX daily Northbound SSE/SZSE and Southbound HKEX top
active stocks). Vietnam foreign flow remains in `foreign_flow_1d` untouched.

| | |
|---|---|
| domain / path | `flows/investor_flow_1d` |
| partition | `market` |
| frequency | `1d` |
| grain (unique key) | `market, symbol, date, investor_type` |
| refresh | live - `dh refresh investor_flow_1d` |
| sources | `twse` (official), `hkex` (official) |
| see also | `foreign_flow_1d`, `short_interest`, `share_structure` |

**Look-ahead / point-in-time**

- time column: `date` (observation_day)
- available: published after local exchange close (use next session)
- pit_safe: `yes`
- safe join: as of `date` after the close (`decision='close'`); trade the next session

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `symbol` | str | - | no (key) | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `date` | date | - | no (key) | Observation date: the local exchange session date for prices, the reference period end for macro series. **Time column of this table** (observation_day). **PIT: known after the session/day of `date` closes.** |
| `investor_type` | str | - | no (key) | Investor category (foreign / investment_trust / dealer / northbound_sse / northbound_szse / southbound_hk / domestic_inst / retail). Table note: tw: foreign / investment_trust / dealer; hk/cn: northbound_sse / northbound_szse / southbound_hk. |
| `buy_vol` | f64 | shares | yes (may be all null) | Bought volume. |
| `sell_vol` | f64 | shares | yes (may be all null) | Sold volume. |
| `net_vol` | f64 | shares | yes (may be all null) | Net volume (buy - sell, or bid - offer for order flow). |
| `buy_val` | f64 | vnd | yes (may be all null) | Buy value. Table note: Buy turnover in canonical base currency units (CNY for Northbound, HKD for Southbound). |
| `sell_val` | f64 | vnd | yes (may be all null) | Sell value. |
| `net_val` | f64 | vnd | yes (may be all null) | buy_val - sell_val. |
| `currency` | str | - | yes (may be all null) | ISO-4217 currency the prices/values are quoted in. |
| `source` | str | - | yes | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `source_url` | str | - | yes (may be all null) | URL of the page/document the row was extracted from. |
| `extraction_method` | str | - | yes | How the row was extracted: api / html_parser / xlsx_parser / agent_html / agent_browser (JS-rendered public page via agent-browser) / pdf_parser (PDF text layer, pypdf fallback) / anymd_pdf (Tesseract OSD upright 300 DPI pages + anymd Markdown) / agent_pdf_vision (anymd Markdown cross-checked against a vision reading of the page images with dh pdf-check; agent_pdf is its legacy name). Allowed values: catalog/normalization.yaml provenance.extraction_methods. |
| `extractor_version` | str | - | yes | Identifier and version of the extractor or parser (e.g. data-harness/0.1). |

**Caveats**
- TWSE T86 reports share volumes (buy_vol, sell_vol, net_vol); HKEX Stock Connect daily top-10 active tables report turnover values (buy_val, sell_val, net_val).
- India NSE FII-DII (HTTP 403 WAF), KRX (login required), and JPX investor-category weekly files are logged in DATA_QUALITY_LOG.md.
- Vietnam foreign flow stays in `foreign_flow_1d` and is not duplicated here.

<a id="short_interest"></a>
### `short_interest` - Short sale volume and reportable short positions

Cross-market short-selling activity combining FINRA Reg SHO daily consolidated NMS short sale volume (US), Hong Kong
SFC weekly aggregated reportable short positions (HK), and Taiwan TWSE daily margin & short-selling balances (TW).

| | |
|---|---|
| domain / path | `flows/short_interest` |
| partition | `market` |
| frequency | `1d` |
| grain (unique key) | `market, symbol, date` |
| refresh | live - `dh refresh short_interest` |
| sources | `finra` (official), `sfc_hk` (official), `twse` (official) |
| see also | `investor_flow_1d`, `share_structure`, `equity_ohlcv_1d` |

**Look-ahead / point-in-time**

- time column: `date` (observation_day)
- available: available_at (next-day for FINRA/TWSE; ~1-week reporting lag for HK SFC)
- pit_safe: `yes`
- safe join: `dh.asof_join(panel, t, right_available='available_at')`
- **LOOK-AHEAD WARNING**: `available_at` can be null or estimated: fallback rule `available_at (next-day for FINRA/TWSE; ~1-week reporting lag for HK SFC)`; never substitute a scrape time.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `symbol` | str | - | no (key) | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `date` | date | - | no (key) | Observation date: the local exchange session date for prices, the reference period end for macro series. **Time column of this table** (observation_day). **PIT: known after the session/day of `date` closes.** |
| `available_at` | datetime | - | yes (may be all null) | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. **PIT key: filter `available_at <= t` (null = unknown publication time: apply the table's fallback rule, never a scrape time).** |
| `short_volume` | f64 | shares | yes (may be all null) | Daily short sale volume. Table note: US (FINRA) / TW (TWSE) daily short sale share volume. |
| `short_exempt_volume` | f64 | shares | yes (may be all null) | Daily short-exempt sale volume. |
| `total_volume` | f64 | shares | yes (may be all null) | Total reported share volume paired with short_volume. |
| `short_ratio` | f64 | ratio | yes (may be all null) | Short volume / total volume (or short interest ratio) as a fraction in [0, 1]. Table note: short_volume / total_volume in [0, 1] for FINRA daily short sale volume. |
| `short_shares` | f64 | shares | yes (may be all null) | Aggregate reportable short position / short interest in shares. Table note: HK (SFC) weekly aggregate open short position or TW (TWSE) daily short sale open balance in shares. |
| `short_value` | f64 | currency | yes (may be all null) | Aggregate market value of reportable short positions in canonical base currency units. |
| `currency` | str | - | yes (may be all null) | ISO-4217 currency the prices/values are quoted in. |
| `source` | str | - | yes | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `source_url` | str | - | yes (may be all null) | URL of the page/document the row was extracted from. |
| `extraction_method` | str | - | yes | How the row was extracted: api / html_parser / xlsx_parser / agent_html / agent_browser (JS-rendered public page via agent-browser) / pdf_parser (PDF text layer, pypdf fallback) / anymd_pdf (Tesseract OSD upright 300 DPI pages + anymd Markdown) / agent_pdf_vision (anymd Markdown cross-checked against a vision reading of the page images with dh pdf-check; agent_pdf is its legacy name). Allowed values: catalog/normalization.yaml provenance.extraction_methods. |
| `extractor_version` | str | - | yes | Identifier and version of the extractor or parser (e.g. data-harness/0.1). |

**Caveats**
- FINRA Reg SHO reports daily short sale FLOW (volume), not open short interest stock; SFC HK and TWSE MI_MARGN report open short interest STOCK (shares).
- SFC HK short positions are published weekly (~5 business days after the Friday reporting date); use `available_at` for PIT alignment.
- KRX and JPX short-interest downloads require login or WAF clearance and are documented in DATA_QUALITY_LOG.md.

**Checks** (`dh validate`)
- `short_ratio_bounds`: violation `short_ratio < 0 OR short_ratio > 1.0001`, tolerated 0.0
- `non_negative_short_counts`: violation `short_volume < 0 OR short_shares < 0 OR short_value < 0`, tolerated 0.0

<a id="corporate_actions"></a>
### `corporate_actions` - Dividends and stock splits

Cash dividends and splits by ex-date, taken from the same vendor feed as the prices (Yahoo `actions`). Use it to audit
close vs adj_close or to build total-return series yourself. Vietnamese capital events (rights, bonus shares, issuance)
are in `capital_events`.

| | |
|---|---|
| domain / path | `prices/corporate_actions` |
| partition | `market` |
| frequency | `event` |
| grain (unique key) | `market, symbol, date, action` |
| refresh | live - `dh refresh corporate_actions` |
| sources | `yahoo` (aggregator) |
| see also | `equity_ohlcv_1d`, `etf_ohlcv_1d`, `capital_events` |

**Look-ahead / point-in-time**

- time column: `date` (effective)
- available: announced days before the ex-date; announcement time not recorded, so only use date itself as the effective date
- pit_safe: `yes`
- safe join: as-of on `date` + the stated lag (announced days before the ex-date; announcement time not recorded, so only use date itself as the effective date)
- **LOOK-AHEAD WARNING**: `date` is the ex-date; the announcement time is not stored, so a dividend/split is not usable as 'known' before its ex-date.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `symbol` | str | - | no (key) | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `date` | date | - | no (key) | Observation date: the local exchange session date for prices, the reference period end for macro series. Table note: Ex-date (the first session the price trades without the entitlement). **Time column of this table** (effective). **PIT: known after the session/day of `date` closes.** |
| `action` | str | - | no (key) | HIKE / CUT / HOLD for decisions; dividend / split for corporate actions. |
| `amount` | f64 | currency per share | yes | Cash amount per share (dividends) in the instrument currency. |
| `ratio` | f64 | - | yes | Split ratio (new shares per old share) or issuance ratio. |

**Caveats**
- amount is per share in the instrument currency; ratio is new/old shares for splits (2.0 = 2-for-1). One of them is null per row.
- Announcement dates are not in the vendor feed: do not assume investors knew the dividend before its ex-date unless you check the filing.

**Checks** (`dh validate`)
- `split_ratio_positive`: violation `action = 'split' AND (ratio IS NULL OR ratio <= 0)`, tolerated 0.0
- `dividend_amount_positive`: violation `action = 'dividend' AND (amount IS NULL OR amount <= 0)`, tolerated 0.0

<a id="equity_ohlcv_1d"></a>
### `equity_ohlcv_1d` - Equity daily OHLCV

Daily bars for listed single stocks in many markets. One partition per listing market (market=us, vn, jp, gb ...).
Metadata (name, sector, currency) is NOT repeated here: join `instruments` / `classification`.

| | |
|---|---|
| domain / path | `prices/equity_ohlcv_1d` |
| partition | `market` |
| frequency | `1d` |
| grain (unique key) | `market, symbol, date` |
| refresh | live - `dh refresh equity_ohlcv_1d` |
| sources | `exchange_listings` (official), `screener` (aggregator), `yahoo` (aggregator), `vndirect` (aggregator), `wikipedia` (community) |
| see also | `instruments`, `corporate_actions`, `fundamental_facts` |

**Look-ahead / point-in-time**

- time column: `date` (session_date)
- available: after the local session close; use date+1 session for signals executed at the open
- pit_safe: `yes`
- safe join: as of `date` after the close (`decision='close'`); trade the next session
- **LOOK-AHEAD WARNING**: `adj_close` is adjusted with FUTURE dividends/splits: fine for returns, never for absolute price filters (use `close` for 'price > 5', limit hits).
- **LOOK-AHEAD WARNING**: Universes are today's listings: survivorship bias outside vn (vn keeps delisted tickers, `instruments.status='delisted'`).
- **LOOK-AHEAD WARNING**: A signal at the close of `date` trades at the next session at the earliest. vn prices are thousand VND, vendor-adjusted, no `adj_close`.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `symbol` | str | - | no (key) | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `date` | date | - | no (key) | Observation date: the local exchange session date for prices, the reference period end for macro series. **Time column of this table** (session_date). **PIT: known after the session/day of `date` closes.** |
| `open` | f64 | local currency | yes | Opening price. |
| `high` | f64 | local currency | yes | Session high. |
| `low` | f64 | local currency | yes | Session low. |
| `close` | f64 | local currency | yes | Closing price. Split-adjusted for Yahoo-sourced tables (not dividend-adjusted); vendor-adjusted for vn. Table note: Yahoo markets: split-adjusted, not dividend-adjusted. vn: vendor series adjusted for corporate actions (check vs corporate_actions). |
| `adj_close` | f64 | local currency | yes | Close adjusted for splits AND dividends (total-return basis). Null where the vendor has no adjustment series. |
| `volume` | f64 | - | yes | Traded volume in shares/contracts/base units. Null if the vendor does not report it (FX, many indices). |

**Caveats**
- Universes are today's constituents/listings: survivorship-biased (delisted names are absent). Never use them to estimate historical hit rates of 'what survived'.
- Sessions without a bar are ABSENT, not zero; vendor gaps stay null.
- Volume is in shares; Japan/HK lot-size effects are not normalised.
- adj_close is null for vn (the vendor series is already adjusted, no separate total-return series).

**Checks** (`dh validate`)
- `ohlc_high_ge_low`: violation `high < low`, tolerated 0.001
- `positive_close`: violation `close <= 0`, tolerated 0.0

<a id="classification_nodes"></a>
### `classification_nodes` - Classification taxonomy nodes

The nodes of each classification scheme (code, level, parent, English and local names). 185 ICB nodes for Vietnam.

| | |
|---|---|
| domain / path | `reference/classification_nodes` |
| partition | `none` |
| frequency | `static` |
| grain (unique key) | `scheme, code` |
| refresh | live - `dh refresh classification` |
| sources | `vndirect` (aggregator) |
| see also | `classification` |

**Look-ahead / point-in-time**

- time column: `-` (static)
- available: n/a (no time column)
- pit_safe: `n/a (no time column)`
- safe join: dimension: join on its keys; it describes the present
- **LOOK-AHEAD WARNING**: Static code dictionary; describes today's scheme.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `scheme` | str | - | no (key) | Classification scheme: icb / gics / vendor. |
| `code` | str | - | no (key) | Classification code within the scheme. |
| `level` | i32 | - | yes | Depth in the classification hierarchy (1 = broadest). |
| `parent_code` | str | - | yes (may be all null) | Code of the parent node (null at the top). |
| `name_en` | str | - | yes | English name. |
| `name_local` | str | - | yes (may be all null) | Name in the local language (Vietnamese for vn). |

<a id="delisting_events"></a>
### `delisting_events` - Equity delisting notices and events

Point-in-time delisting events across US (SEC EDGAR Form 25 / 25-NSE voluntary and exchange-initiated delisting
filings), Japan (JPX official delisted issues table with effective delisting dates and reasons), and Vietnam
(VNDirect delisted stock registry). Essential for survivorship-bias-free equity universes.

| | |
|---|---|
| domain / path | `reference/delisting_events` |
| partition | `market` |
| frequency | `event` |
| grain (unique key) | `market, symbol, effective_date` |
| refresh | live - `dh refresh delisting_events` |
| sources | `sec_edgar` (official), `jpx` (official), `vndirect` (aggregator) |
| see also | `instruments`, `corporate_actions`, `filings` |

**Look-ahead / point-in-time**

- time column: `effective_date` (effective)
- available: available_at (filing/notice date UTC)
- pit_safe: `yes`
- safe join: as-of on `effective_date`, usable from `max(effective_date, available_at)`

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `symbol` | str | - | no (key) | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `effective_date` | date | - | no (key) | Date the fact takes effect (the as-of key for slowly changing facts such as free-float factors). Table note: Official delisting date (JPX) or Form 25 filing/effective date (US). **Time column of this table** (effective). **PIT: the fact applies from this day; usable only from `max(effective_date, available_at)`.** |
| `available_at` | datetime | - | yes (may be all null) | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. **PIT key: filter `available_at <= t` (null = unknown publication time: apply the table's fallback rule, never a scrape time).** |
| `name` | str | - | yes (may be all null) | Display name (English where available). |
| `exchange` | str | - | yes (may be all null) | Exchange / board (HOSE, HNX, UPCOM, NASDAQ, NYSE, TSE ...). |
| `form` | str | - | yes (may be all null) | Regulatory form type (10-K, 10-Q, 8-K ...). |
| `filing_id` | str | - | yes (may be all null) | Regulator or exchange filing identifier (SEC accession number, notice id ...). |
| `reason` | str | - | yes (may be all null) | Official or documented reason for a rebalance, delisting, or corporate event. |
| `source` | str | - | yes | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `source_url` | str | - | yes (may be all null) | URL of the page/document the row was extracted from. |
| `doc_hash` | str | - | yes (may be all null) | SHA-256 hex digest of the raw HTML/PDF/XLSX artifact cached under ~/.cache/equitysi-dh/raw/<source>/<doc_hash>.<ext>. |
| `extraction_method` | str | - | yes | How the row was extracted: api / html_parser / xlsx_parser / agent_html / agent_browser (JS-rendered public page via agent-browser) / pdf_parser (PDF text layer, pypdf fallback) / anymd_pdf (Tesseract OSD upright 300 DPI pages + anymd Markdown) / agent_pdf_vision (anymd Markdown cross-checked against a vision reading of the page images with dh pdf-check; agent_pdf is its legacy name). Allowed values: catalog/normalization.yaml provenance.extraction_methods. |
| `extractor_version` | str | - | yes | Identifier and version of the extractor or parser (e.g. data-harness/0.1). |

**Caveats**
- SEC Form 25 delistings generally become effective 10 days after filing with the SEC; filing date is stored in available_at and effective_date reflects the Form 25 filing/effective date.
- JPX lists upcoming scheduled delistings as well as recently completed ones; filter effective_date <= t when building historical universes.
- HKEX, KRX, and SGX do not provide unauthenticated bulk delisting feeds without login/WAF blocks.
<!-- dh:generated:end -->
