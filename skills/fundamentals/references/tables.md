# Tables of `fundamentals`

Generated from `catalog/` by `dh skills generate`. Types: str, f64, i64, i32, bool, date, datetime (UTC, ms, tz-naive).
Explore live: `dh describe <table>`, `dh sample <table>`, `dh sql "select ..."`.

| table | what |
|---|---|
| [`fundamental_concepts`](#fundamental_concepts) | Fundamental concept dictionary |
| [`fundamental_facts`](#fundamental_facts) | Financial statement facts (long format) |
| [`fundamental_ratios`](#fundamental_ratios) | Vendor-computed fundamental ratios |
| [`fundamental_snapshot`](#fundamental_snapshot) | Current valuation/quality snapshot (Yahoo) |
| [`share_structure`](#share_structure) | Share structure (shares outstanding, free float, foreign holdings; snapshots) |

## `fundamental_concepts` - Fundamental concept dictionary

What each `concept` code in fundamental_facts means: statement, English and local name, indentation level and the cross-market `standard_concept` when the mapping is unambiguous.

- **domain / path**: `fundamentals/fundamental_concepts`  (partition `market`, frequency `static`)
- **grain** (unique key): `market, concept`
- **time**: column `None` (static); available: None; point-in-time safe: None
- **refresh**: derived - written together with fundamental_facts
- **sources**: `sec_xbrl`, `vndirect`
- **see also**: `fundamental_facts`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `concept` | str |  | Line-item / ratio code in the source taxonomy (us-gaap tag, vn item_code). Described in fundamental_concepts. |
| `statement` | str |  | balance_sheet / income / cash_flow / ratio / other. |
| `category` | str |  | Free-form grouping inside an asset class (e.g. 'Energy', 'PoS L1', 'Size / Mid-Cap'). |
| `name_en` | str |  | English name. |
| `name_local` | str |  | Name in the local language (Vietnamese for vn). |
| `display_level` | i32 |  | Indentation level of the line item in the statement. |
| `standard_concept` | str |  | Cross-market standard name (revenue, net_income, total_assets ...) when the mapping is unambiguous; else null. |

## `fundamental_facts` - Financial statement facts (long format)

Every number from a financial statement or ratio table as one row: (market, symbol, concept, period, value).
`concept` codes are explained in `fundamental_concepts` (statement, English/local names, standard_concept mapping).
US rows come from SEC XBRL company facts WITH the real filing time; Vietnamese rows come from VNDirect and have NO
a vendor creation timestamp as available_at where plausible - see the point-in-time skill for the lag rule.

- **domain / path**: `fundamentals/fundamental_facts`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, symbol, concept, period_end, period_start, fiscal_period, basis, accession`
- **time**: column `period_end` (reference_period_end); available: available_at when present, else period_end + lag (quarter 45d, year 90d); point-in-time safe: us yes; vn only with the lag rule
- **refresh**: live - `dh refresh fundamental_facts`
- **sources**: `sec_xbrl`, `vndirect`, `vietstock_snapshot`
- **see also**: `fundamental_concepts`, `fundamental_snapshot`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `concept` | str |  | Line-item / ratio code in the source taxonomy (us-gaap tag, vn item_code). Described in fundamental_concepts. |
| `period_start` | date |  | Flow facts only (SEC). duration = period_end - period_start (3 months quarter, 6/9-month YTD, 12 months FY). |
| `period_end` | date |  | Last day of the period. Balance-sheet items are instants at period_end. |
| `fiscal_year` | i32 |  | Fiscal year of the period. |
| `fiscal_period` | str |  | Q1 / Q2 / Q3 / Q4 / FY / H1 / H2 / TTM. |
| `basis` | str |  | us: 10-K / 10-Q / 20-F / 40-F (+/A amended). vn: QUARTER / QUARTER2 / ANNUAL / ANNUAL2 / results_announcement. Pick ONE basis per analysis. |
| `value` | f64 |  | The observation (units in the series meta; see macro_series_meta.unit). |
| `currency` | str |  | ISO-4217 currency the prices/values are quoted in. |
| `filed_at` | datetime |  | UTC instant the filing/report was accepted by the regulator (subset of available_at semantics). |
| `available_at` | datetime |  | us: the SEC acceptance time of the filing. vn: the vendor's createdDate (median 30 days after period end) when it is plausible (0-120 days after period_end), else null -> apply period_end + 45d quarterly / 90d annual. results_announcement rows carry the announcement date. |
| `revised_at` | datetime |  | vn: vendor modifiedDate. A value with revised_at > available_at was restated; the stored value is the LATEST vintage. |
| `form` | str |  | Regulatory form type (10-K, 10-Q, 8-K ...). |
| `accession` | str |  | Regulator filing id (SEC accession number). |

**Caveats**
- US (SEC): facts without a fiscal period, and facts filed before the period they report (an EDGAR data error), are dropped at download; about 0.01% of rows.
- Restatements: the same (concept, period_end) can appear in several filings (different accession). For PIT use the latest row with available_at <= t (helper: dh.fundamentals_asof).
- vn mixes QUARTER (single quarter) and QUARTER2/ANNUAL2 (alternative consolidation basis) and analyst ESTIMATION rows were dropped on import. Keep ONE basis.
- Units: SEC values in reporting currency units (USD), vn values in VND.

**Checks** (`dh validate`): `filing_after_period`; `end_not_before_start`

## `fundamental_ratios` - Vendor-computed fundamental ratios

Ratios (P/E, P/B, ROE, margins, ...) computed by the vendor per report. `concept` is the ratio code, described in fundamental_concepts with statement='ratio'.

- **domain / path**: `fundamentals/fundamental_ratios`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, symbol, concept, date`
- **time**: column `date` (observation_day); available: date (vendor computed it that day); point-in-time safe: yes for date >= the filing; the vendor may recompute history
- **refresh**: live - `dh refresh fundamental_ratios`
- **sources**: `vndirect`
- **see also**: `fundamental_facts`, `fundamental_concepts`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `concept` | str |  | Line-item / ratio code in the source taxonomy (us-gaap tag, vn item_code). Described in fundamental_concepts. |
| `date` | date |  | Computation date from the vendor (NOT the fiscal period end). Valuation ratios (P/E, P/B, market cap) are daily; the others are refreshed quarterly. |
| `value` | f64 |  | The observation (units in the series meta; see macro_series_meta.unit). |

**Caveats**
- Ratios that embed price (P/E, P/B, market cap) are as of `date`, not of the fiscal period.

## `fundamental_snapshot` - Current valuation/quality snapshot (Yahoo)

A cross-section of today's valuation and quality metrics for listed equities (Yahoo `info`). Each refresh adds a new snapshot_date; history before the first snapshot does NOT exist.

- **domain / path**: `fundamentals/fundamental_snapshot`  (partition `market`, frequency `snap`)
- **grain** (unique key): `market, symbol, snapshot_date`
- **time**: column `snapshot_date` (snapshot); available: snapshot_date; point-in-time safe: only from snapshot_date onwards
- **refresh**: live - `dh refresh fundamental_snapshot`
- **sources**: `yahoo`
- **see also**: `fundamental_facts`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `snapshot_date` | date |  | Date the snapshot was taken. Snapshot tables say nothing about earlier dates. |
| `market_cap` | f64 | currency | Market capitalisation. |
| `enterprise_value` | f64 | currency | Enterprise value. |
| `pe_trailing` | f64 |  | Trailing price/earnings. |
| `pe_forward` | f64 |  | Forward price/earnings. |
| `ps_ratio` | f64 |  | Price/sales. |
| `ev_to_ebitda` | f64 |  | EV/EBITDA. |
| `profit_margin` | f64 |  | Net profit margin (ratio). |
| `operating_margin` | f64 |  | Operating margin (ratio). |
| `roe` | f64 |  | Return on equity (ratio). |
| `roa` | f64 |  | Return on assets (ratio). |
| `debt_to_equity` | f64 |  | Debt / equity. |
| `dividend_yield` | f64 |  | Dividend yield (ratio). |
| `free_cashflow` | f64 | currency | Free cash flow. |
| `beta` | f64 |  | Market beta vs the local benchmark. |

**Caveats**
- NOT usable for historical backtests: the metrics are as of snapshot_date.
- Rates are ratios (0.25 = 25%) except pe_*, ev_to_ebitda, beta which are multiples.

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
