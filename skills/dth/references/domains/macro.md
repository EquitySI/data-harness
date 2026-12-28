# Macro

## Tables
| table | content |
|---|---|
| `macro_series` | `(market, series_id, date, value, available_at)` - every macro series of every country, ~5,000 series |
| `macro_series_meta` | `series_id -> name, topic, frequency, unit, seasonal_adj, lag_days, source, source_code` |
| `yield_curve_1d` | Sovereign daily yield curves: US Treasury (nominal/real), Japan MoF JGB (1Y-40Y), Euro-area ECB AAA, UK BoE Gilts, Canada BoC |
| `macro_release_calendar` | Official BEA and BLS macro release dates and exact publication timestamps (UTC ms) |
| `policy_rate_decisions` | Fed, ECB, BoE, BoJ, PBoC, and SBV policy rate decisions/changes: announcement time (UTC), rate before/after, bps change |
| `central_bank_comms` | Fed, ECB, BoE, and BoJ statements, minutes, speeches, press releases (full text) |

Sources: OECD (monthly unemployment rate, CPI inflation y/y and the composite leading indicator for ~50 countries, from 1990), BIS (policy rates, long CPI, residential property prices, effective exchange rates for ~60 countries), World Bank (24 annual indicators for ~190 countries),
ECB (rates, AAA euro yield curve, M3), Eurostat (HICP, unemployment, GDP, industrial production for EU states), BLS (US CPI/PPI/jobs), NY Fed (SOFR/EFFR),
Bank of Canada, Bank of England, US Treasury, and a migrated vendor snapshot for Vietnam and FRED-derived US series.

## Find a series
```bash
dth find "policy rate"                       # series ids: us.rate.fed_funds_effective, br.rate.policy_rate_bis, ...
dth find inflation vn
dth sql "select topic, frequency, count(*) from macro_series_meta group by 1,2 order by 3 desc"
dth sql "select market, count(*) from macro_series_meta where name ilike '%unemployment%' group by 1 order by 2 desc limit 20"
```
Naming `<market>.<topic>.<name>[_source]`; several sources for one concept coexist (`us.labor.unemployment_rate_sa`-style FRED names and `us.labor.unemployment_rate_bls`; `*_wb` annual World Bank; `*_bis`; `*_eurostat`; `*_oecd`). Do not average different sources; choose one and note it.

## Load and align
```python
import dth, polars as pl
s = dth.load("macro_series", series_id=["us.yield.treasury_10y","us.yield.treasury_2y"], start="2000-01-01")
w = s.pivot(on="series_id", index="date", values="value").with_columns((pl.col("us.yield.treasury_10y")-pl.col("us.yield.treasury_2y")).alias("slope_10_2"))

# PIT monthly CPI onto a daily panel: newest print already public (available_at), then use value
cpi = dth.load("macro_series", series_id="us.inflation.cpi_all_items_sa").select("available_at","value").sort("available_at")
days = dth.load("index_ohlcv_1d", market="us", symbols="^GSPC").select("date")
x = dth.asof_join(days, cpi, right_available="available_at", decision="open")        # lagged
```
- Frequencies mix (1d/1w/1m/1q/1y): never join two series on `date` equality. As-of join each on `available_at`, then compute.
- Year-over-year of a monthly index: `value / value.shift(12) - 1` **after** sorting a single `series_id`; with `date` = month end.
- Annual World Bank data (`*_wb`) has `available_at` ~ 9 months after year end: use only for cross-country structure, not timing.
- Units: `macro_series_meta.unit` (percent, index, usd_bn, vnd_bn, usd_mn, lcu_per_usd, ...). Rates are in percent.

## Yield curves
```python
yc = dth.load("yield_curve_1d", market="us", curve="treasury_par", tenor=["2Y","10Y","30Y"]).pivot(on="tenor", index="date", values="yield_pct")
real = dth.load("yield_curve_1d", curve="treasury_real", tenor="10Y")          # TIPS; breakeven = nominal 10Y - real 10Y (same date)
```
Not every tenor exists for the full history (2M since 2018, 20Y gap 1987-93).

## Monetary policy events
```python
dec = dth.load("policy_rate_decisions", market="us")                      # available_at = official release instant (UTC)
txt = dth.load("central_bank_comms", market="us", doc_type="press_release")   # FOMC statements with full text
```
Event study: align the *first session whose close is after* `available_at` (statements come at 14:00 New York = 18:00/19:00 UTC, i.e. same-day close).
Minutes publish 3 weeks after the meeting; speeches are timestamped when posted. See [events-text](events-text.md).

## Caveats
- Revised vintages, not first releases (`macro_series` caveat). `available_at` is `date + lag_days` where the source has no release time - a conservative estimate; the `lag_days` per series is in the dictionary.
- Vietnam series (`vn.*`, source `vendor_snapshot`) are not refreshed automatically; World Bank VN annual series are.
- FRED is optional: set `DTH_FRED_API_KEY` (free key) and `dth update --domain macro` also pulls the series in `catalog/universes/fred.yaml`. OECD is included (SDMX API, anonymous). IMF's data API refuses anonymous bulk access and its WEO mixes forecasts with actuals, so it is not loaded. US series come from BLS, NY Fed, Treasury, BIS and the earlier FRED set (`us.*` ids with FRED codes in `source_code`, not refreshable without the key).
- Commodity benchmark prices (crude oil, gas, gold, ...) are `global.commodity.*` monthly series from the World Bank Pink Sheet - see [commodities](commodities.md).

<!-- dth:generated:start -->
## Tables (generated)

Generated from `catalog/` by `dth skills generate`. Types: str, f64, i64, i32, bool, date, datetime (UTC, ms, tz-naive). Full point-in-time matrix: [../point-in-time.md](../point-in-time.md#pit-matrix). Explore live: `dth describe <table>`, `dth sample <table>`.

| table | what | time column | PIT |
|---|---|---|---|
| [`central_bank_comms`](events-text.md#central_bank_comms) | Central-bank communications (full text) | `available_at` | safe |
| [`policy_rate_decisions`](#policy_rate_decisions) | Central-bank policy rate decisions | `meeting_date` | safe |
| [`commodity_positioning_1w`](commodities.md#commodity_positioning_1w) | Commodity futures positioning by trader class (CFTC Disaggregated Futures-Only) | `date` | safe |
| [`positioning_1w`](commodities.md#positioning_1w) | Futures positioning by trader class (CFTC Traders in Financial Futures) | `date` | safe |
| [`commodity_fundamentals`](commodities.md#commodity_fundamentals) | Physical commodity supply, demand, and inventory fundamentals | `period_end` | safe |
| [`macro_release_calendar`](#macro_release_calendar) | Official macroeconomic release calendar and vintages | `available_at` | safe |
| [`macro_series`](#macro_series) | Macro and cross-sectional time series (long format) | `date` | partial |
| [`macro_series_meta`](#macro_series_meta) | Macro series dictionary | `-` | static |
| [`yield_curve_1d`](#yield_curve_1d) | Government yield curves (long) | `date` | safe |
| [`research_reports`](events-text.md#research_reports) | Public institutional macro and market research reports (PDFs) | `available_at` | safe |

Download / update: `dth update --domain macro` or `python scripts/update.py --domain macro` (`policy_rate_decisions`, `macro_release_calendar`, `macro_series`, `yield_curve_1d`); `--full` rebuilds history.

Also relevant here (documented in full in their own domain file):

- [`central_bank_comms`](events-text.md#central_bank_comms) - Central-bank communications (full text). safe: `dth.asof_join(panel, t, right_available='available_at')`. **LOOK-AHEAD**: Minutes publish ~3 weeks after the meeting (`available_at` = release, not meeting date); speeches are timestamped when posted, often after delivery.
- [`commodity_positioning_1w`](commodities.md#commodity_positioning_1w) - Commodity futures positioning by trader class (CFTC Disaggregated Futures-Only). safe: `dth.asof_join(panel, t, right_available='available_at')` - never on `date`. **LOOK-AHEAD**: `date` is the reference period end, not the publication time: join on `available_at`.
- [`positioning_1w`](commodities.md#positioning_1w) - Futures positioning by trader class (CFTC Traders in Financial Futures). safe: `dth.asof_join(panel, t, right_available='available_at')` - never on `date`. **LOOK-AHEAD**: `date` is the reference period end, not the publication time: join on `available_at`.
- [`commodity_fundamentals`](commodities.md#commodity_fundamentals) - Physical commodity supply, demand, and inventory fundamentals. safe: `dth.asof_join(panel, t, right_available='available_at')` - never on `period_end`. **LOOK-AHEAD**: `period_end` is the reference period end, not the publication time: join on `available_at`.
- [`research_reports`](events-text.md#research_reports) - Public institutional macro and market research reports (PDFs). safe: `dth.asof_join(panel, t, right_available='available_at')`

<a id="policy_rate_decisions"></a>
### `policy_rate_decisions` - Central-bank policy rate decisions

One row per policy rate decision or official policy rate change across Fed (us), ECB (eu), Bank of England (gb), Bank of Japan (jp), PBoC (cn), and SBV (vn) with UTC release time, effective date, and rate before/after.

| | |
|---|---|
| domain / path | `events/policy_rate_decisions` |
| partition | `market` |
| frequency | `event` |
| grain (unique key) | `market, bank, meeting_date` |
| refresh | derived - `dth refresh policy_rate_decisions` |
| sources | `federalreserve.gov` (official), `fred` (official), `bis` (official), `boe` (official) |
| see also | `central_bank_comms`, `macro_series` |

**Look-ahead / point-in-time**

- time column: `meeting_date` (event)
- available: available_at (official release instant, UTC)
- pit_safe: `yes`
- safe join: `dth.asof_join(panel, t, right_available='available_at')` - never on `meeting_date`
- **LOOK-AHEAD WARNING**: Join on `available_at` (e.g. 14:00 New York = 18:00/19:00 UTC; the same-day close already reflects it), not `meeting_date`.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `bank` | str | - | no (key) | Central bank code (fed, ecb, boj, sbv ...). |
| `meeting_date` | date | - | no (key) | Date of the policy meeting (decision day). **Time column of this table** (event). **Decision day; join on `available_at` instead.** |
| `available_at` | datetime | - | yes | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. **PIT key: filter `available_at <= t` (null = unknown publication time: apply the table's fallback rule, never a scrape time).** |
| `effective_date` | date | - | yes | Date the fact takes effect (the as-of key for slowly changing facts such as free-float factors). **PIT: the fact applies from this day; usable only from `max(effective_date, available_at)`.** |
| `action` | str | - | yes | HIKE / CUT / HOLD for decisions; dividend / split for corporate actions. |
| `change_bps` | f64 | bps | yes | Change of the policy rate in basis points. |
| `rate_before` | f64 | percent | yes | Policy rate (upper bound of the target range) before the decision. |
| `rate_after` | f64 | percent | yes | Policy rate (upper bound) after the decision. |
| `rate_low_after` | f64 | percent | yes (may be all null) | Lower bound of the target range after the decision (null if the bank targets a point). |
| `title` | str | - | yes (may be all null) | Title/headline. |
| `url` | str | - | yes (may be all null) | Canonical URL of the document / filing / post. |

**Checks** (`dth validate`)
- `available_before_effective`: violation `available_at::DATE > effective_date`, tolerated 0.0

<a id="macro_release_calendar"></a>
### `macro_release_calendar` - Official macroeconomic release calendar and vintages

Official statistical agency release dates and exact publication times (converted from local agency timezones to UTC
ms) from the US Bureau of Economic Analysis (BEA: GDP, PCE, International Trade) and Eurostat's Euro-indicators release
calendar (HICP flash and final, GDP flash and main aggregates, unemployment, industrial production, retail trade,
producer prices, sentiment, government debt and deficit ... since 2016), read from the JSON feed behind Eurostat's
client-rendered release-calendar page. The source module also tries BLS (CPI, Employment Situation, PPI), which answers
HTTP 403 to automated clients (see caveats).

| | |
|---|---|
| domain / path | `macro/macro_release_calendar` |
| partition | `market` |
| frequency | `event` |
| grain (unique key) | `market, series_id, period_end, available_at` |
| refresh | live - `dth refresh macro_release_calendar` |
| sources | `bea` (official), `bls` (official), `eurostat` (official) |
| see also | `macro_series`, `macro_series_meta`, `policy_rate_decisions` |

**Look-ahead / point-in-time**

- time column: `available_at` (publication)
- available: available_at (official agency schedule/release UTC)
- pit_safe: `yes`
- safe join: `dth.asof_join(panel, t, right_available='available_at')`
- **LOOK-AHEAD WARNING**: Exact BEA / BLS publication instants: use them to time macro events instead of the reference period.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `series_id` | str | - | no (key) | Hierarchical macro series id: <market>.<topic>.<name>, e.g. us.rate.fed_funds, vn.cpi.index. See macro_series_meta. |
| `period_end` | date | - | no (key) | Last day of the fiscal period a fundamental fact covers. Table note: Reference period end covered by the scheduled or published statistical release. **LOOK-AHEAD: period end, NOT publication - never join on it.** |
| `available_at` | datetime | - | no (key) | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. Table note: Official agency release timestamp in UTC ms (e.g. 08:30 America/New_York converted to UTC). **Time column of this table** (publication). **PIT key: filter `available_at <= t` (null = unknown publication time: apply the table's fallback rule, never a scrape time).** |
| `release_name` | str | - | yes | Official title of a macroeconomic statistical release. |
| `agency` | str | - | yes | Issuing statistical agency or authority (BLS, BEA, Eurostat, EIA ...). |
| `vintage` | str | - | yes (may be all null) | Vintage label of a statistical release (initial / second / third / revised / scheduled). |
| `value` | f64 | - | yes (may be all null) | The observation (units in the series meta; see macro_series_meta.unit). |
| `unit` | str | - | yes (may be all null) | Unit of value (percent, index, usd_bn, vnd_bn, ...). |
| `source` | str | - | yes | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `source_url` | str | - | yes (may be all null) | URL of the page/document the row was extracted from. |
| `doc_hash` | str | - | yes (may be all null) | SHA-256 hex digest of the raw HTML/PDF/XLSX artifact cached under ~/.lazyquant/dth/raw/<source>/<doc_hash>.<ext>. |
| `extraction_method` | str | - | yes | How the row was extracted: api / html_parser / xlsx_parser / agent_html / agent_browser (JS-rendered public page via agent-browser) / pdf_parser (PDF text layer, pypdf fallback) / anymd_pdf (Tesseract OSD upright 300 DPI pages + anymd Markdown) / agent_pdf_vision (anymd Markdown cross-checked against a vision reading of the page images with dth pdf-check; agent_pdf is its legacy name). Allowed values: catalog/normalization.yaml provenance.extraction_methods. |
| `extractor_version` | str | - | yes | Identifier and version of the extractor or parser (e.g. dth/0.1). |

**Caveats**
- Only releases already published (available_at <= download time) are stored, with the official release timestamp; filter `available_at <= t` for PIT backtests.
- BLS schedule pages (CPI, Employment Situation, PPI) often answer HTTP 403 (Access Denied) to automated clients; rows exist only for the releases already published on a page that answered (a handful), so BLS coverage is thin. Logged in DATA_QUALITY_LOG.md.
- Eurostat rows (market=eu, series_id eu.eurostat.<release>) come from https://ec.europa.eu/eurostat/o/calendars/eventsJson (Euro-indicators only); `period_end` is the end of the reference month / quarter / year the calendar names; entries whose period cannot be read (typos such as 'Febuary', empty periods) are skipped, not guessed. vintage = flash for flash estimates. The feed keeps the calendar from 2025 on (earlier years answer an empty list), so Eurostat history starts 2025-01.
- Values are null for schedule-only calendar entries; join with `macro_series` by `series_id` and `period_end`.
- GSO Vietnam (gso.gov.vn / nso.gov.vn) was unreachable from the build host (connection error) and is logged in DATA_QUALITY_LOG.md.

<a id="macro_series"></a>
### `macro_series` - Macro and cross-sectional time series (long format)

Every macroeconomic / rates / monetary / trade series of every country in ONE long table: (market, series_id, date, value).
What a series is (name, unit, frequency, source code, publication lag) lives in `macro_series_meta`. Find series with
`dth find "<words>"`. Frequencies mix (daily rates, monthly CPI, annual World Bank); never join two series on `date`
without thinking about frequency and `available_at`.

| | |
|---|---|
| domain / path | `macro/macro_series` |
| partition | `market` |
| frequency | `mixed` |
| grain (unique key) | `market, series_id, date` |
| refresh | live - `dth refresh macro_series` |
| sources | `fred` (official), `oecd` (official), `worldbank` (official), `worldbank_pinksheet` (official), `bis` (official), `ecb` (official), `eurostat` (official), `bls` (official), `nyfed` (official), `boc` (official), `boe` (official), `vndirect_widata_snapshot` (aggregator), `treasury` (official) |
| see also | `macro_series_meta`, `yield_curve_1d`, `policy_rate_decisions` |

**Look-ahead / point-in-time**

- time column: `date` (reference_period_end)
- available: available_at; see macro_series_meta.lag_days
- pit_safe: `approximately: values are the latest revised vintage, not first release`
- safe join: `dth.asof_join(panel, t, right_available='available_at')` - never on `date`
- **LOOK-AHEAD WARNING**: Only partly point-in-time safe: approximately: values are the latest revised vintage, not first release. Availability rule: available_at; see macro_series_meta.lag_days.
- **LOOK-AHEAD WARNING**: `date` is the reference period end, not the publication time: join on `available_at`.
- **LOOK-AHEAD WARNING**: `available_at` can be null or estimated: fallback rule `available_at; see macro_series_meta.lag_days`; never substitute a scrape time.
- **LOOK-AHEAD WARNING**: NEVER join on `date` (reference period end: CPI for March is dated Mar 31). Join on `available_at` = `date + lag_days` unless a true release time is stored (`macro_series_meta.lag_days`).
- **LOOK-AHEAD WARNING**: Values are the LATEST REVISED vintage, not the first release: GDP / payrolls / CPI revisions leak; add lag or prefer unrevised market series (rates, yields, FX) for tight work.
- **LOOK-AHEAD WARNING**: World Bank annual series (`*_wb`) become available ~9 months after year end: cross-country structure only, not timing. Pink Sheet commodity prices are monthly averages dated at month end (+3 days).
- **LOOK-AHEAD WARNING**: Never forward-fill a low-frequency series on its own calendar before the PIT join, and never join two series of different frequency on `date` equality.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `series_id` | str | - | no (key) | Hierarchical macro series id: <market>.<topic>.<name>, e.g. us.rate.fed_funds, vn.cpi.index. See macro_series_meta. |
| `date` | date | - | no (key) | Observation date: the local exchange session date for prices, the reference period end for macro series. Table note: Reference-period END for flow/index series (CPI for March -> 2026-03-31); the observation day for market rates. **Time column of this table** (reference_period_end). **LOOK-AHEAD: reference period end, NOT publication - join on `available_at`.** |
| `value` | f64 | - | yes | The observation (units in the series meta; see macro_series_meta.unit). |
| `available_at` | datetime | - | yes | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. Table note: Real publication instant when the source gives one; otherwise date + macro_series_meta.lag_days at 00:00 (an approximation, marked in meta). **PIT key: filter `available_at <= t` (null = unknown publication time: apply the table's fallback rule, never a scrape time).** |

**Caveats**
- FRED/World Bank/BIS/ECB serve REVISED data, not real-time vintages. GDP, payrolls and CPI can change after first release.
- available_at is an estimate (date + lag). For backtests that must be conservative, add margin.
- vn.* series migrated from a vendor snapshot are not refreshed automatically.

**Checks** (`dth validate`)
- `has_meta`: violation `series_id NOT IN (SELECT series_id FROM macro_series_meta)`, tolerated 0.0

<a id="macro_series_meta"></a>
### `macro_series_meta` - Macro series dictionary

One row per series_id: what it measures, unit, frequency, source and the typical publication lag. Search it with `dth find`.

| | |
|---|---|
| domain / path | `macro/macro_series_meta` |
| partition | `none` |
| frequency | `static` |
| grain (unique key) | `series_id` |
| refresh | derived - written together with macro_series |
| sources | `fred` (official), `worldbank` (official), `worldbank_pinksheet` (official), `bis` (official), `ecb` (official), `eurostat` (official), `bls` (official), `nyfed` (official), `boc` (official), `boe` (official), `vndirect_widata_snapshot` (aggregator) |
| see also | `macro_series` |

**Look-ahead / point-in-time**

- time column: `-` (static)
- available: n/a (no time column)
- pit_safe: `n/a (no time column)`
- safe join: dimension: join on its keys; it describes the present
- **LOOK-AHEAD WARNING**: Static dictionary (unit, frequency, `lag_days`): `lag_days` is the rule that builds `macro_series.available_at`.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `series_id` | str | - | no (key) | Hierarchical macro series id: <market>.<topic>.<name>, e.g. us.rate.fed_funds, vn.cpi.index. See macro_series_meta. |
| `market` | str | - | yes | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `name` | str | - | yes | Display name (English where available). |
| `topic` | str | - | yes | Macro topic bucket: rate, yield, inflation, growth, labor, money, credit, trade, fx, housing, fiscal, sentiment, commodity, other. |
| `frequency` | str | - | yes | 1d / 1w / 1m / 1q / 1y / event. |
| `unit` | str | - | yes | Unit of value (percent, index, usd_bn, vnd_bn, ...). |
| `seasonal_adj` | str | - | yes | sa / nsa / na. |
| `lag_days` | i32 | - | yes | Typical publication lag in days after the reference period end (used to build available_at when the vendor gives none). |
| `source` | str | - | yes | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `source_code` | str | - | yes | Id of the series at the source (FRED id, World Bank indicator, BIS key ...). |
| `description` | str | - | yes (may be all null) | Long description. |

**Checks** (`dth validate`)
- `has_observations`: violation `series_id NOT IN (SELECT series_id FROM macro_series)`, tolerated 0.0

<a id="yield_curve_1d"></a>
### `yield_curve_1d` - Government yield curves (long)

Daily sovereign yield curves by tenor across US Treasury (nominal/real), Japan MoF JGB (1Y-40Y), Euro-area ECB AAA sovereign, UK Bank of England gilt, and Canada Bank of Canada benchmarks.

| | |
|---|---|
| domain / path | `macro/yield_curve_1d` |
| partition | `market` |
| frequency | `1d` |
| grain (unique key) | `market, curve, tenor, date` |
| refresh | live - `dth refresh yield_curve_1d` |
| sources | `treasury` (official), `mof_jgb` (official), `ecb` (official), `boe` (official), `boc` (official) |
| see also | `macro_series`, `index_ohlcv_1d` |

**Look-ahead / point-in-time**

- time column: `date` (observation_day)
- available: published after local sovereign market close (use next session)
- pit_safe: `yes`
- safe join: as of `date` after the close (`decision='close'`); trade the next session

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. Partition column (in the path, not inside the file). |
| `curve` | str | - | no (key) | Yield curve id (treasury_par, treasury_real ...). |
| `tenor` | str | - | no (key) | Curve tenor (1M, 3M, 2Y, 10Y ...). |
| `date` | date | - | no (key) | Observation date: the local exchange session date for prices, the reference period end for macro series. **Time column of this table** (observation_day). **PIT: known after the session/day of `date` closes.** |
| `yield_pct` | f64 | percent | yes | Yield in percent. |

**Caveats**
- Tenors started at different dates (US 2M in 2018, 20Y gap 1987-1993; JGB 40Y in 2007). Check per market and tenor.
- Curve conventions vary by issuer: US Treasury and JGB are par yields; ECB AAA is Svensson spot/zero-coupon; BoE and BoC are benchmark par yields.
<!-- dth:generated:end -->
