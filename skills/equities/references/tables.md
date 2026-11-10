# Tables of `equities`

Generated from `catalog/` by `dh skills generate`. Types: str, f64, i64, i32, bool, date, datetime (UTC, ms, tz-naive).
Explore live: `dh describe <table>`, `dh sample <table>`, `dh sql "select ..."`.

| table | what |
|---|---|
| [`capital_events`](#capital_events) | Capital events (rights, bonus shares, issuance, charter capital) |
| [`corporate_actions`](#corporate_actions) | Dividends and stock splits |
| [`equity_ohlcv_1d`](#equity_ohlcv_1d) | Equity daily OHLCV |
| [`classification`](#classification) | Instrument classification (multi-level) |
| [`classification_nodes`](#classification_nodes) | Classification taxonomy nodes |
| [`share_structure`](#share_structure) | Share structure (shares outstanding, free float, foreign holdings; snapshots) |

## `capital_events` - Capital events (rights, bonus shares, issuance, charter capital)

Share issuance and charter-capital events of Vietnamese listed companies, with disclosure, effective, trading-start and actual execution dates.

- **domain / path**: `events/capital_events`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, symbol, event_id`
- **time**: column `effective_date` (effective); available: available_at; point-in-time safe: True
- **refresh**: live - `dh refresh capital_events`
- **sources**: `vndirect`
- **see also**: `corporate_actions`, `free_float`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `event_id` | str |  | Source event id. |
| `event_type` | str |  | Source event type code. |
| `type_desc` | str |  | Human description of the event type (local language). |
| `note` | str |  | Free-text note from the source. |
| `price` | f64 | vnd | Issue/exercise price. |
| `ratio` | f64 |  | Split ratio (new shares per old share) or issuance ratio. |
| `number_of_shares` | f64 | shares | Number of shares involved. |
| `available_at` | datetime |  | Disclosure date at 00:00 UTC (date precision only; the intraday time is not in the source). |
| `effective_date` | date |  | Date the fact takes effect (the as-of key for slowly changing facts such as free-float factors). |
| `trading_start_date` | date |  | First trading date after a corporate action. |
| `actual_date` | date |  | Actual execution date of a corporate action. |

**Caveats**
- effective_date can be in the future (planned events) up to 2036; filter on actual_date IS NOT NULL for executed events.

## `corporate_actions` - Dividends and stock splits

Cash dividends and splits by ex-date, taken from the same vendor feed as the prices (Yahoo `actions`). Use it to audit
close vs adj_close or to build total-return series yourself. Vietnamese capital events (rights, bonus shares, issuance)
are in `capital_events`.

- **domain / path**: `prices/corporate_actions`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, symbol, date, action`
- **time**: column `date` (effective); available: announced days before the ex-date; announcement time not recorded, so only use date itself as the effective date; point-in-time safe: True
- **refresh**: live - `dh refresh corporate_actions`
- **sources**: `yahoo`
- **see also**: `equity_ohlcv_1d`, `etf_ohlcv_1d`, `capital_events`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `date` | date |  | Ex-date (the first session the price trades without the entitlement). |
| `action` | str |  | HIKE / CUT / HOLD for decisions; dividend / split for corporate actions. |
| `amount` | f64 | currency per share | Cash amount per share (dividends) in the instrument currency. |
| `ratio` | f64 |  | Split ratio (new shares per old share) or issuance ratio. |

**Caveats**
- amount is per share in the instrument currency; ratio is new/old shares for splits (2.0 = 2-for-1). One of them is null per row.
- Announcement dates are not in the vendor feed: do not assume investors knew the dividend before its ex-date unless you check the filing.

**Checks** (`dh validate`): `split_ratio_positive`; `dividend_amount_positive`

## `equity_ohlcv_1d` - Equity daily OHLCV

Daily bars for listed single stocks in many markets. One partition per listing market (market=us, vn, jp, gb ...).
Metadata (name, sector, currency) is NOT repeated here: join `instruments` / `classification`.

- **domain / path**: `prices/equity_ohlcv_1d`  (partition `market`, frequency `1d`)
- **grain** (unique key): `market, symbol, date`
- **time**: column `date` (session_date); available: after the local session close; use date+1 session for signals executed at the open; point-in-time safe: True
- **refresh**: live - `dh refresh equity_ohlcv_1d`
- **sources**: `exchange_listings`, `screener`, `yahoo`, `vndirect`, `wikipedia`
- **see also**: `instruments`, `corporate_actions`, `fundamental_facts`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `date` | date |  | Observation date: the local exchange session date for prices, the reference period end for macro series. |
| `open` | f64 | local currency | Opening price. |
| `high` | f64 | local currency | Session high. |
| `low` | f64 | local currency | Session low. |
| `close` | f64 | local currency | Yahoo markets: split-adjusted, not dividend-adjusted. vn: vendor series adjusted for corporate actions (check vs corporate_actions). |
| `adj_close` | f64 | local currency | Close adjusted for splits AND dividends (total-return basis). Null where the vendor has no adjustment series. |
| `volume` | f64 |  | Traded volume in shares/contracts/base units. Null if the vendor does not report it (FX, many indices). |

**Caveats**
- Universes are today's constituents/listings: survivorship-biased (delisted names are absent). Never use them to estimate historical hit rates of 'what survived'.
- Sessions without a bar are ABSENT, not zero; vendor gaps stay null.
- Volume is in shares; Japan/HK lot-size effects are not normalised.
- adj_close is null for vn (the vendor series is already adjusted, no separate total-return series).

**Checks** (`dh validate`): `ohlc_high_ge_low`; `positive_close`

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

## `classification_nodes` - Classification taxonomy nodes

The nodes of each classification scheme (code, level, parent, English and local names). 185 ICB nodes for Vietnam.

- **domain / path**: `reference/classification_nodes`  (partition `none`, frequency `static`)
- **grain** (unique key): `scheme, code`
- **time**: column `None` (static); available: None; point-in-time safe: None
- **refresh**: live - `dh refresh classification`
- **sources**: `vndirect`
- **see also**: `classification`

| column | type | unit | meaning |
|---|---|---|---|
| `scheme` | str |  | Classification scheme: icb / gics / vendor. |
| `code` | str |  | Classification code within the scheme. |
| `level` | i32 |  | Depth in the classification hierarchy (1 = broadest). |
| `parent_code` | str |  | Code of the parent node (null at the top). |
| `name_en` | str |  | English name. |
| `name_local` | str |  | Name in the local language (Vietnamese for vn). |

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
