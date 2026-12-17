---
name: fundamentals
description: Financial statements and ratios in data-harness - fundamental_facts (SEC XBRL for US, VNDirect for Vietnam), the concept dictionary and standard concepts, vendor ratios, Yahoo valuation snapshots; how to build TTM metrics and screens point-in-time. Use for earnings, balance-sheet, cash-flow, valuation and quality factors.
---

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
dh sql "select concept, statement, name_en, standard_concept from fundamental_concepts where market='us' order by statement"
dh find revenue ; dh sql "select concept, name_en from fundamental_concepts where market='vn' and name_en ilike '%net revenue%'"
```
US `concept` = us-gaap tag (`Revenues`, `NetIncomeLoss`, `Assets`...) with `standard_concept` (`revenue`, `net_income`, `total_assets`, `cfo`, `capex`, `eps_diluted`, ...).
VN `concept` = vendor item code (string); ratio codes (`PRICE_TO_EARNINGS`, `ROE_TR_AVG5Q`...) live in `fundamental_concepts` with `statement='ratio'`.

## Point-in-time recipe
```python
import data_harness as dh, polars as pl
px = dh.load("equity_ohlcv_1d", market="us", symbols=["AAPL","MSFT"], start="2015-01-01").select("symbol","date","close")
f = dh.load("fundamental_facts", market="us", symbols=["AAPL","MSFT"], concept=["NetIncomeLoss","Revenues","Assets"])
panel = dh.fundamentals_asof(px, f, concepts=["NetIncomeLoss","Assets"], duration="quarter")      # single-quarter flows + latest balance sheet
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
r = dh.load("fundamental_ratios", market="vn", concept=["PRICE_TO_EARNINGS","PRICE_TO_BOOK"], start="2020-01-01")   # daily valuation, PIT as of date
snap = dh.load("fundamental_snapshot", market="us").sort("snapshot_date").unique("symbol", keep="last")             # today's cross-section only
```
Snapshots are for live screening (cheap = low `pe_trailing`, high `roe`), **not backtests**. For backtests, compute valuation from price + `fundamental_facts`.

## Caveats
- us coverage: every US-listed company in the lake that the SEC knows by ticker (about 4-5 thousand), `us-gaap` tags only (IFRS filers / foreign issuers excluded), 2009+. The refresh fetches one SEC document per company (about 20 minutes).
- Restatements: same `(concept, period_end)` appears for several filings; `fundamentals_asof` takes the newest period known and the latest restatement published by then.
- vn: ~400 most liquid HOSE/HNX stocks; statements since 2016. Bank/securities/insurance forms use different `concept` codes than non-financials - screens must be per `company_form` (see taxonomy `name_en`).
- Units: us values in reporting currency units (USD), vn in VND (not thousands). Per-share items (EPS) are per share.
- Yahoo `info` ratios: `debt_to_equity` is in percent in the vendor feed; `dividend_yield` may be a percentage or ratio depending on vendor version - inspect before use.

<!-- dh:generated:start -->
## Download, retrieve, explain (generated)

| do | how |
|---|---|
| **download / update** (incremental) | `dh update --skill fundamentals` or `python scripts/update.py` (`fundamental_facts`, `fundamental_ratios`, `fundamental_snapshot`); `--full` rebuilds history |
| **retrieve** | `dh get <table> --market .. --symbols .. --start .. --out file.csv`, `python scripts/retrieve.py <table> ...`, or `dh.load(...)` in Python |
| **explain** | [references/tables.md](references/tables.md) (grain, every column, time semantics, caveats, checks), [references/sources.md](references/sources.md) (origin, terms, cadence, credentials), `dh describe <table>` |

Tables: `earnings_events`, `fundamental_concepts`, `fundamental_facts`, `fundamental_ratios`, `fundamental_snapshot`, `share_structure`, `filing_documents`.
Credentials: `DH_SEC_CONTACT` (optional; the source is skipped without it).
<!-- dh:generated:end -->
