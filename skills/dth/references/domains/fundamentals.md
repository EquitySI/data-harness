# Fundamentals

## Tables
| table | content | PIT? |
|---|---|---|
| `fundamental_facts` | long: `(market, symbol, concept, period_start, period_end, fiscal_year, fiscal_period, basis, value, currency, filed_at, available_at, revised_at, form, accession)` | yes (`available_at`) |
| `fundamental_concepts` | `concept -> statement, name_en, name_local, standard_concept` | static |
| `fundamental_ratios` | vendor ratios per `date` (vn: P/E, P/B, market cap, ROE, margins, turnover...) | as of `date` |
| `fundamental_snapshot` | Yahoo valuation/quality of today for ~1,900 equities (cap, PE, EV/EBITDA, margins, ROE, beta) | **snapshot only** |

## Find line items
```bash
dth sql "select concept, statement, name_en, standard_concept from fundamental_concepts where market='us' order by statement"
dth find revenue ; dth sql "select concept, name_en from fundamental_concepts where market='vn' and name_en ilike '%net revenue%'"
```
US `concept` = us-gaap tag (`Revenues`, `NetIncomeLoss`, `Assets`...) with `standard_concept` (`revenue`, `net_income`, `total_assets`, `cfo`, `capex`, `eps_diluted`, ...).
VN `concept` = vendor item code (string); ratio codes (`PRICE_TO_EARNINGS`, `ROE_TR_AVG5Q`...) live in `fundamental_concepts` with `statement='ratio'`.

## Point-in-time recipe
```python
import dth, polars as pl
px = dth.load("equity_ohlcv_1d", market="us", symbols=["AAPL","MSFT"], start="2015-01-01").select("symbol","date","close")
f = dth.load("fundamental_facts", market="us", symbols=["AAPL","MSFT"], concept=["NetIncomeLoss","Revenues","Assets"])
panel = dth.fundamentals_asof(px, f, concepts=["NetIncomeLoss","Assets"], duration="quarter")      # single-quarter flows + latest balance sheet
```
`duration`: `quarter` (80-100 days), `year` (350-380), `instant` (balance sheet), or `None`. US 10-K annual numbers can be used with `duration="year"`.

### TTM from single quarters (us)
```python
q = (f.filter(pl.col("concept")=="NetIncomeLoss").filter((pl.col("period_end")-pl.col("period_start")).dt.total_days().is_between(80,100))
       .sort("symbol","period_end","available_at").unique(["symbol","period_end"], keep="last"))
ttm = q.with_columns(pl.col("value").rolling_sum(4).over("symbol").alias("ni_ttm"))      # needs 4 consecutive quarters; Q4 standalone is NOT filed (derive FY - 9M)
```
Q4 is only reported inside the 10-K: Q4 = FY - (Q1+Q2+Q3) (check `fiscal_period`, `period_start`). For strict PIT the derived Q4 is available at the 10-K time.

### Vietnam
- Choose `basis="QUARTER"` (single-quarter consolidated) or `"ANNUAL"`. `QUARTER2/ANNUAL2` are the alternative-basis versions of the same period; do not add them to the first.
- `available_at` comes from the vendor `createdDate` where it falls 0-150 days after `period_end`; null otherwise -> `fundamentals_asof` uses `period_end + 45d` (quarter) / `+90d` (year).
- Cumulative vs single-quarter: VN `QUARTER` income/cash-flow values are the quarter's own flows; verify with a known company before relying on a `concept`.
- `RESULTS_*` concepts (basis `results_announcement`) are results-season headline numbers with the announcement date as `available_at` (usable before statements land).

## Ratios and screens
```python
r = dth.load("fundamental_ratios", market="vn", concept=["PRICE_TO_EARNINGS","PRICE_TO_BOOK"], start="2020-01-01")   # daily valuation, PIT as of date
snap = dth.load("fundamental_snapshot", market="us").sort("snapshot_date").unique("symbol", keep="last")             # today's cross-section only
```
Snapshots are for live screening (cheap = low `pe_trailing`, high `roe`), **not backtests**. For backtests, compute valuation from price + `fundamental_facts`.

## Caveats
- us coverage: every US-listed company in the lake that the SEC knows by ticker (about 4-5 thousand), `us-gaap` tags only (IFRS filers / foreign issuers excluded), 2009+. The refresh fetches one SEC document per company (about 20 minutes).
- Restatements: same `(concept, period_end)` appears for several filings; `fundamentals_asof` takes the newest period known and the latest restatement published by then.
- vn: ~400 most liquid HOSE/HNX stocks; statements since 2016. Bank/securities/insurance forms use different `concept` codes than non-financials - screens must be per `company_form` (see taxonomy `name_en`).
- Units: us values in reporting currency units (USD), vn in VND (not thousands). Per-share items (EPS) are per share.
- Yahoo `info` ratios: `debt_to_equity` is in percent in the vendor feed; `dividend_yield` may be a percentage or ratio depending on vendor version - inspect before use.

<!-- dth:generated:start -->
## Tables (generated)

Generated from `catalog/` by `dth skills generate`. Types: str, f64, i64, i32, bool, date, datetime (UTC, ms, tz-naive). Full point-in-time matrix: [../point-in-time.md](../point-in-time.md#pit-matrix). Explore live: `dth describe <table>`, `dth sample <table>`.

| table | what | time column | PIT |
|---|---|---|---|
| [`earnings_events`](events-text.md#earnings_events) | Corporate earnings release events (point-in-time) | `available_at` | safe |
| [`fundamental_concepts`](#fundamental_concepts) | Fundamental concept dictionary | `-` | static |
| [`fundamental_facts`](#fundamental_facts) | Financial statement facts (long format) | `period_end` | partial |
| [`fundamental_ratios`](#fundamental_ratios) | Vendor-computed fundamental ratios | `date` | partial |
| [`fundamental_snapshot`](#fundamental_snapshot) | Current valuation/quality snapshot (Yahoo) | `snapshot_date` | NOT SAFE |
| [`share_structure`](market-structure.md#share_structure) | Share structure (shares outstanding, free float, foreign holdings; snapshots) | `snapshot_date` | NOT SAFE |
| [`filing_documents`](events-text.md#filing_documents) | Extracted regulatory filing sections (full text) | `available_at` | safe |

Download / update: `dth update --domain fundamentals` or `python scripts/update.py --domain fundamentals` (`fundamental_facts`, `fundamental_ratios`, `fundamental_snapshot`); `--full` rebuilds history.

Also relevant here (documented in full in their own domain file):

- [`earnings_events`](events-text.md#earnings_events) - Corporate earnings release events (point-in-time). safe: `dth.asof_join(panel, t, right_available='available_at')`. **LOOK-AHEAD**: After-hours releases belong to the next session; join on `available_at`, not the fiscal period.
- [`share_structure`](market-structure.md#share_structure) - Share structure (shares outstanding, free float, foreign holdings; snapshots). NOT SAFE: snapshot: use only from `snapshot_date` on; never backfill earlier dates. **LOOK-AHEAD**: Only partly point-in-time safe: only from snapshot_date onwards. Availability rule: snapshot_date.
- [`filing_documents`](events-text.md#filing_documents) - Extracted regulatory filing sections (full text). safe: `dth.asof_join(panel, t, right_available='available_at')`. **LOOK-AHEAD**: Accepted after 20:00 UTC (16:00 New York) = next session.

<a id="fundamental_concepts"></a>
### `fundamental_concepts` - Fundamental concept dictionary

What each `concept` code in fundamental_facts means: statement, English and local name, indentation level and the cross-market `standard_concept` when the mapping is unambiguous.

| | |
|---|---|
| domain / path | `fundamentals/fundamental_concepts` |
| partition | `market` |
| frequency | `static` |
| grain (unique key) | `market, concept` |
| refresh | derived - written together with fundamental_facts |
| sources | `sec_xbrl` (official), `vndirect` (aggregator) |
| see also | `fundamental_facts` |

**Look-ahead / point-in-time**

- time column: `-` (static)
- available: n/a (no time column)
- pit_safe: `n/a (no time column)`
- safe join: dimension: join on its keys; it describes the present
- **LOOK-AHEAD WARNING**: Static dictionary of line-item codes (no time).

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `concept` | str | - | no (key) | Line-item / ratio code in the source taxonomy (us-gaap tag, vn item_code). Described in fundamental_concepts. |
| `statement` | str | - | yes | balance_sheet / income / cash_flow / ratio / other. |
| `category` | str | - | yes (may be all null) | Free-form grouping inside an asset class (e.g. 'Energy', 'PoS L1', 'Size / Mid-Cap'). |
| `name_en` | str | - | yes (may be all null) | English name. |
| `name_local` | str | - | yes (may be all null) | Name in the local language (Vietnamese for vn). |
| `display_level` | i32 | - | yes (may be all null) | Indentation level of the line item in the statement. |
| `standard_concept` | str | - | yes (may be all null) | Cross-market standard name (revenue, net_income, total_assets ...) when the mapping is unambiguous; else null. |

<a id="fundamental_facts"></a>
### `fundamental_facts` - Financial statement facts (long format)

Every number from a financial statement or ratio table as one row: (market, symbol, concept, period, value).
`concept` codes are explained in `fundamental_concepts` (statement, English/local names, standard_concept mapping).
US rows come from SEC XBRL company facts WITH the real filing time; Vietnamese rows come from VNDirect and have NO
a vendor creation timestamp as available_at where plausible - see the point-in-time skill for the lag rule.

| | |
|---|---|
| domain / path | `fundamentals/fundamental_facts` |
| partition | `market` |
| frequency | `event` |
| grain (unique key) | `market, symbol, concept, period_end, period_start, fiscal_period, basis, accession` |
| refresh | live - `dth refresh fundamental_facts` |
| sources | `sec_xbrl` (official), `vndirect` (aggregator), `vietstock_snapshot` (aggregator), `eastmoney` (aggregator), `yahoo` (aggregator) |
| see also | `fundamental_concepts`, `fundamental_snapshot` |

**Look-ahead / point-in-time**

- time column: `period_end` (reference_period_end)
- available: available_at when present, else period_end + lag (quarter 45d, year 90d)
- pit_safe: `us yes; vn only with the lag rule`
- safe join: `dth.fundamentals_asof(panel, facts, concepts=[...], basis=...)`
- **LOOK-AHEAD WARNING**: Only partly point-in-time safe: us yes; vn only with the lag rule. Availability rule: available_at when present, else period_end + lag (quarter 45d, year 90d).
- **LOOK-AHEAD WARNING**: `period_end` is the reference period end, not the publication time: join on `available_at`.
- **LOOK-AHEAD WARNING**: `available_at` can be null or estimated: fallback rule `available_at when present, else period_end + lag (quarter 45d, year 90d)`; never substitute a scrape time.
- **LOOK-AHEAD WARNING**: NEVER join on `period_end`: the quarter's numbers are not known at quarter end. Use `available_at` via `dth.fundamentals_asof`.
- **LOOK-AHEAD WARNING**: us: `available_at` = SEC acceptance time. vn: vendor `createdDate` only when it falls 0-150 days after `period_end` (sources/vnd.py; the catalog column note says 0-120), else null -> `period_end + 45d` (quarter) / `+ 90d` (year). cn/hk: Eastmoney UPDATE_DATE/NOTICE_DATE where plausible; jp/gb/de (Yahoo): always null -> 45d / 90d lag.
- **LOOK-AHEAD WARNING**: Restatements: `revised_at > available_at` means the stored value is a LATER vintage; strict PIT uses `max(available_at, revised_at)` or an extra quarter of lag.
- **LOOK-AHEAD WARNING**: US Q4 is not filed standalone: Q4 = FY - (Q1+Q2+Q3), available only at the 10-K time. Pick ONE `basis` (vn QUARTER / ANNUAL; QUARTER2/ANNUAL2 are alternative bases of the same period).
- **LOOK-AHEAD WARNING**: Values are in reporting-currency base units (vn in VND, NOT thousand VND like vn prices).

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `symbol` | str | - | no (key) | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `concept` | str | - | no (key) | Line-item / ratio code in the source taxonomy (us-gaap tag, vn item_code). Described in fundamental_concepts. |
| `period_start` | date | - | yes (may be all null) | First day of the period a flow fact covers (null for instant/balance-sheet facts and sources that do not give it). Table note: Flow facts only (SEC). duration = period_end - period_start (3 months quarter, 6/9-month YTD, 12 months FY). **Period start (no publication meaning).** |
| `period_end` | date | - | no (key) | Last day of the fiscal period a fundamental fact covers. Table note: Last day of the period. Balance-sheet items are instants at period_end. **Time column of this table** (reference_period_end). **LOOK-AHEAD: period end, NOT publication - never join on it.** |
| `fiscal_year` | i32 | - | yes | Fiscal year of the period. |
| `fiscal_period` | str | - | no (key) | Q1 / Q2 / Q3 / Q4 / FY / H1 / H2 / TTM. |
| `basis` | str | - | no (key) | Reporting basis from the source (QUARTER, ANNUAL, 10-Q, 10-K, results_announcement ...). Keep ONE per analysis. Table note: us: 10-K / 10-Q / 20-F / 40-F (+/A amended). vn: QUARTER / QUARTER2 / ANNUAL / ANNUAL2 / results_announcement. Pick ONE basis per analysis. |
| `value` | f64 | - | yes | The observation (units in the series meta; see macro_series_meta.unit). |
| `currency` | str | - | yes | ISO-4217 currency the prices/values are quoted in. |
| `filed_at` | datetime | - | yes (may be all null) | UTC instant the filing/report was accepted by the regulator (subset of available_at semantics). **Regulator acceptance time; prefer `available_at` for joins.** |
| `available_at` | datetime | - | yes (may be all null) | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. Table note: us: the SEC acceptance time of the filing. vn: the vendor's createdDate (median 30 days after period end) when it is plausible (0-120 days after period_end), else null -> apply period_end + 45d quarterly / 90d annual. results_announcement rows carry the announcement date. **PIT key: filter `available_at <= t` (null = unknown publication time: apply the table's fallback rule, never a scrape time).** |
| `revised_at` | datetime | - | yes (may be all null) | Last time the vendor modified the row (restatement). If revised_at > available_at the stored value may differ from the first-published one; use max(available_at, revised_at) to be conservative. Table note: vn: vendor modifiedDate. A value with revised_at > available_at was restated; the stored value is the LATEST vintage. **LOOK-AHEAD: later than `available_at` = the stored value is a later vintage (restatement).** |
| `form` | str | - | yes (may be all null) | Regulatory form type (10-K, 10-Q, 8-K ...). |
| `accession` | str | - | yes (may be all null) | Regulator filing id (SEC accession number). |

**Caveats**
- US (SEC): facts without a fiscal period, and facts filed before the period they report (an EDGAR data error), are dropped at download; about 0.01% of rows.
- Restatements: the same (concept, period_end) can appear in several filings (different accession). For PIT use the latest row with available_at <= t (helper: dth.fundamentals_asof).
- vn mixes QUARTER (single quarter) and QUARTER2/ANNUAL2 (alternative consolidation basis) and analyst ESTIMATION rows were dropped on import. Keep ONE basis.
- cn and hk rows come from Eastmoney financial disclosures (normalized to base CNY/HKD) with reported UPDATE_DATE/NOTICE_DATE as available_at where plausible; jp/gb/de rows come from Yahoo Finance statements with available_at = null (apply 45d quarterly / 90d annual PIT lag).
- Units: values are in reporting currency base units (USD, VND, CNY, HKD, JPY, GBP, EUR).

**Checks** (`dth validate`)
- `filing_after_period`: violation `filed_at IS NOT NULL AND filed_at::DATE < period_end`, tolerated 0.001
- `end_not_before_start`: violation `period_start IS NOT NULL AND period_end < period_start`, tolerated 0.0

<a id="fundamental_ratios"></a>
### `fundamental_ratios` - Vendor-computed fundamental ratios

Ratios (P/E, P/B, ROE, margins, ...) computed by the vendor per report. `concept` is the ratio code, described in fundamental_concepts with statement='ratio'.

| | |
|---|---|
| domain / path | `fundamentals/fundamental_ratios` |
| partition | `market` |
| frequency | `event` |
| grain (unique key) | `market, symbol, concept, date` |
| refresh | live - `dth refresh fundamental_ratios` |
| sources | `vndirect` (aggregator) |
| see also | `fundamental_facts`, `fundamental_concepts` |

**Look-ahead / point-in-time**

- time column: `date` (observation_day)
- available: date (vendor computed it that day)
- pit_safe: `yes for date >= the filing; the vendor may recompute history`
- safe join: as of `date` with lag: date (vendor computed it that day)
- **LOOK-AHEAD WARNING**: Only partly point-in-time safe: yes for date >= the filing; the vendor may recompute history. Availability rule: date (vendor computed it that day).
- **LOOK-AHEAD WARNING**: Valuation ratios embed the price of `date`: PIT as of `date` only; the vendor may recompute history after restatements.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `symbol` | str | - | no (key) | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `concept` | str | - | no (key) | Line-item / ratio code in the source taxonomy (us-gaap tag, vn item_code). Described in fundamental_concepts. |
| `date` | date | - | no (key) | Observation date: the local exchange session date for prices, the reference period end for macro series. Table note: Computation date from the vendor (NOT the fiscal period end). Valuation ratios (P/E, P/B, market cap) are daily; the others are refreshed quarterly. **Time column of this table** (observation_day). **PIT: known after the session/day of `date` closes.** |
| `value` | f64 | - | yes | The observation (units in the series meta; see macro_series_meta.unit). |

**Caveats**
- Ratios that embed price (P/E, P/B, market cap) are as of `date`, not of the fiscal period.

<a id="fundamental_snapshot"></a>
### `fundamental_snapshot` - Current valuation/quality snapshot (Yahoo)

A cross-section of today's valuation and quality metrics for listed equities (Yahoo `info`). Each refresh adds a new snapshot_date; history before the first snapshot does NOT exist.

| | |
|---|---|
| domain / path | `fundamentals/fundamental_snapshot` |
| partition | `market` |
| frequency | `snap` |
| grain (unique key) | `market, symbol, snapshot_date` |
| refresh | live - `dth refresh fundamental_snapshot` |
| sources | `yahoo` (aggregator) |
| see also | `fundamental_facts` |

**Look-ahead / point-in-time**

- time column: `snapshot_date` (snapshot)
- available: snapshot_date
- pit_safe: `only from snapshot_date onwards`
- safe join: snapshot: use only from `snapshot_date` on; never backfill earlier dates
- **LOOK-AHEAD WARNING**: Only partly point-in-time safe: only from snapshot_date onwards. Availability rule: snapshot_date.
- **LOOK-AHEAD WARNING**: Snapshot table: not backtestable before its snapshot / first refresh; never backfill the past with it.
- **LOOK-AHEAD WARNING**: Today's cross-section only: NOT backtestable. For history compute valuation from prices + `fundamental_facts`.
- **LOOK-AHEAD WARNING**: Yahoo `debt_to_equity` is in percent; `dividend_yield` may be a percent or a ratio depending on the vendor version - inspect before use.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `symbol` | str | - | no (key) | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `snapshot_date` | date | - | no (key) | Date the snapshot was taken. Snapshot tables say nothing about earlier dates. **Time column of this table** (snapshot). **PIT: valid only from this day on; says nothing about earlier dates.** |
| `market_cap` | f64 | currency | yes | Market capitalisation. |
| `enterprise_value` | f64 | currency | yes (may be all null) | Enterprise value. |
| `pe_trailing` | f64 | - | yes (may be all null) | Trailing price/earnings. |
| `pe_forward` | f64 | - | yes (may be all null) | Forward price/earnings. |
| `ps_ratio` | f64 | - | yes (may be all null) | Price/sales. |
| `ev_to_ebitda` | f64 | - | yes (may be all null) | EV/EBITDA. |
| `profit_margin` | f64 | - | yes (may be all null) | Net profit margin (ratio). |
| `operating_margin` | f64 | - | yes (may be all null) | Operating margin (ratio). |
| `roe` | f64 | - | yes (may be all null) | Return on equity (ratio). |
| `roa` | f64 | - | yes (may be all null) | Return on assets (ratio). |
| `debt_to_equity` | f64 | - | yes (may be all null) | Debt / equity. |
| `dividend_yield` | f64 | - | yes (may be all null) | Dividend yield (ratio). |
| `free_cashflow` | f64 | currency | yes (may be all null) | Free cash flow. |
| `beta` | f64 | - | yes (may be all null) | Market beta vs the local benchmark. |

**Caveats**
- NOT usable for historical backtests: the metrics are as of snapshot_date.
- Rates are ratios (0.25 = 25%) except pe_*, ev_to_ebitda, beta which are multiples.
<!-- dth:generated:end -->
