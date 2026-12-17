---
name: macro
description: Macroeconomic, rates and central-bank data across ~190 countries in data-harness - macro_series (long) and its dictionary, yield curves, policy-rate decisions and Fed text. How to find a series, align frequencies, build PIT macro features, compare countries. Use for any inflation, growth, labor, money, credit, rate, yield, FX-macro or monetary-policy question.
---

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
dh find "policy rate"                       # series ids: us.rate.fed_funds_effective, br.rate.policy_rate_bis, ...
dh find inflation vn
dh sql "select topic, frequency, count(*) from macro_series_meta group by 1,2 order by 3 desc"
dh sql "select market, count(*) from macro_series_meta where name ilike '%unemployment%' group by 1 order by 2 desc limit 20"
```
Naming `<market>.<topic>.<name>[_source]`; several sources for one concept coexist (`us.labor.unemployment_rate_sa`-style FRED names and `us.labor.unemployment_rate_bls`; `*_wb` annual World Bank; `*_bis`; `*_eurostat`; `*_oecd`). Do not average different sources; choose one and note it.

## Load and align
```python
import data_harness as dh, polars as pl
s = dh.load("macro_series", series_id=["us.yield.treasury_10y","us.yield.treasury_2y"], start="2000-01-01")
w = s.pivot(on="series_id", index="date", values="value").with_columns((pl.col("us.yield.treasury_10y")-pl.col("us.yield.treasury_2y")).alias("slope_10_2"))

# PIT monthly CPI onto a daily panel: newest print already public (available_at), then use value
cpi = dh.load("macro_series", series_id="us.inflation.cpi_all_items_sa").select("available_at","value").sort("available_at")
days = dh.load("index_ohlcv_1d", market="us", symbols="^GSPC").select("date")
x = dh.asof_join(days, cpi, right_available="available_at", decision="open")        # lagged
```
- Frequencies mix (1d/1w/1m/1q/1y): never join two series on `date` equality. As-of join each on `available_at`, then compute.
- Year-over-year of a monthly index: `value / value.shift(12) - 1` **after** sorting a single `series_id`; with `date` = month end.
- Annual World Bank data (`*_wb`) has `available_at` ~ 9 months after year end: use only for cross-country structure, not timing.
- Units: `macro_series_meta.unit` (percent, index, usd_bn, vnd_bn, usd_mn, lcu_per_usd, ...). Rates are in percent.

## Yield curves
```python
yc = dh.load("yield_curve_1d", market="us", curve="treasury_par", tenor=["2Y","10Y","30Y"]).pivot(on="tenor", index="date", values="yield_pct")
real = dh.load("yield_curve_1d", curve="treasury_real", tenor="10Y")          # TIPS; breakeven = nominal 10Y - real 10Y (same date)
```
Not every tenor exists for the full history (2M since 2018, 20Y gap 1987-93).

## Monetary policy events
```python
dec = dh.load("policy_rate_decisions", market="us")                      # available_at = official release instant (UTC)
txt = dh.load("central_bank_comms", market="us", doc_type="press_release")   # FOMC statements with full text
```
Event study: align the *first session whose close is after* `available_at` (statements come at 14:00 New York = 18:00/19:00 UTC, i.e. same-day close).
Minutes publish 3 weeks after the meeting; speeches are timestamped when posted. See `/dh:events-text`.

## Caveats
- Revised vintages, not first releases (`macro_series` caveat). `available_at` is `date + lag_days` where the source has no release time - a conservative estimate; the `lag_days` per series is in the dictionary.
- Vietnam series (`vn.*`, source `vendor_snapshot`) are not refreshed automatically; World Bank VN annual series are.
- FRED is optional: set `DH_FRED_API_KEY` (free key) and `dh update --skill macro` also pulls the series in `catalog/universes/fred.yaml`. OECD is included (SDMX API, anonymous). IMF's data API refuses anonymous bulk access and its WEO mixes forecasts with actuals, so it is not loaded. US series come from BLS, NY Fed, Treasury, BIS and the earlier FRED set (`us.*` ids with FRED codes in `source_code`, not refreshable without the key).
- Commodity benchmark prices (crude oil, gas, gold, ...) are `global.commodity.*` monthly series from the World Bank Pink Sheet - see `/dh:commodities`.

<!-- dh:generated:start -->
## Download, retrieve, explain (generated)

| do | how |
|---|---|
| **download / update** (incremental) | `dh update --skill macro` or `python scripts/update.py` (`policy_rate_decisions`, `macro_release_calendar`, `macro_series`, `yield_curve_1d`); `--full` rebuilds history |
| **retrieve** | `dh get <table> --market .. --symbols .. --start .. --out file.csv`, `python scripts/retrieve.py <table> ...`, or `dh.load(...)` in Python |
| **explain** | [references/tables.md](references/tables.md) (grain, every column, time semantics, caveats, checks), [references/sources.md](references/sources.md) (origin, terms, cadence, credentials), `dh describe <table>` |

Tables: `central_bank_comms`, `policy_rate_decisions`, `commodity_positioning_1w`, `positioning_1w`, `commodity_fundamentals`, `macro_release_calendar`, `macro_series`, `macro_series_meta`, `yield_curve_1d`, `research_reports`.
Credentials: `DH_FRED_API_KEY` (optional; the source is skipped without it).
<!-- dh:generated:end -->
