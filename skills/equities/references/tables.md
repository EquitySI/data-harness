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

Long table mapping each instrument to every level of a classification scheme (ICB 4 levels for Vietnam, GICS sector for US, vendor sector/industry elsewhere).

- **domain / path**: `reference/classification`  (partition `market`, frequency `snap`)
- **grain** (unique key): `market, symbol, scheme, level`
- **time**: column `None` (snapshot); available: None; point-in-time safe: None
- **refresh**: live - `dh refresh classification`
- **sources**: `vndirect`, `wikipedia`, `yahoo`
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
