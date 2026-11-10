---
name: point-in-time
description: Look-ahead-safe use of data-harness - the available_at / effective_date / date rules per table, helper functions (asof_join, free_float_asof, fundamentals_asof), recipes for free float, fundamentals, macro, filings, index membership, and the list of mistakes that silently leak the future. Use whenever data of different timing is joined to prices.
---

# Point-in-time (PIT)

> A row may influence a decision at time *t* only if the public could already know it at *t*.

## The four time columns
| column | answers | typical use |
|---|---|---|
| `date` | which day is this observation about | prices; macro **reference period end** (CPI for March -> Mar 31) |
| `effective_date` | when does this fact start to apply | free-float factors, index reviews, rate changes, corporate actions |
| `available_at` | when could the public first see it (UTC) | **the PIT key**: filings, macro releases, decisions, posts, statements |
| `snapshot_date` | when was this snapshot taken | `fundamental_snapshot`, current constituents: valid only from that day on |

Join rule: **filter / as-of on `available_at` (or the per-table rule below), never on `date` when a publication delay exists.**
`dh describe <table>` prints the table's own `time` rule - read it.

## Decision timing
`decision="close"`: you decide at the end of day *d*: anything published on *d* (UTC date) is usable.
`decision="open"` (stricter): you decide at the open of *d*: only things published before *d* are usable.
Add `extra_lag_days` when `available_at` is an estimate (World Bank, vendor-derived macro lags, `fundamental_facts` for vn without vendor timestamps).
Time zones: `available_at` is UTC; a Vietnam/Japan close at 08:00 UTC and a US close at 21:00 UTC fall on the same UTC date as their session, so
`close` timing is right for both; for intraday strategies handle times yourself.

## Helpers (`data_harness.pit`)
```python
import data_harness as dh
panel = dh.load("equity_ohlcv_1d", market="vn", symbols=["VCB","FPT"], start="2022-01-01").select("symbol","date","close")

# 1) generic: latest right-hand row already public (by available_at) per symbol
facts = dh.load("capital_events", market="vn", symbols=["VCB","FPT"]).filter(pl.col("available_at").is_not_null())
x = dh.asof_join(panel, facts.select("symbol","available_at","ratio"), by="symbol", decision="open")

# 2) free float: key = effective_date (never the legacy "time"); mode 'applied' = factor in force, 'known' = newest announced
ff = dh.load("free_float", market="vn")
w = dh.free_float_asof(panel, ff, index="VN30", mode="applied")

# 3) fundamentals: newest period already filed/created, restatements handled
facts = dh.load("fundamental_facts", market="vn", symbols=["VCB","FPT"], concept=["21001"])
f = dh.fundamentals_asof(panel, facts, concepts=["21001"], basis="QUARTER", extra_lag_days=0)
```

## Recipes per data type

### Free float / capping / index shares (vn)  - the classic trap
- Mine it with **`effective_date`**: the factor applies from that day. `available_at` (notice publication) is ~2 weeks earlier; null for archived-document rows.
- ~2% of notices were published **after** their effective date: a factor can only be used from `max(effective_date, available_at date)`. `free_float_asof(mode="applied")` does this.
- To trade the announcement (index-review front-running) use `mode="known"`: the factor already announced but not yet in force.
- The legacy column `time` was `announced_at`, else the **2026-10-12 scrape time** (22% of rows). It is gone; if you meet it in old code, the code is wrong.
- Key is `(index, symbol, effective_date)`: one symbol has different factors per index; choose the `index` you replicate.

### Fundamentals
- us: `available_at` = SEC acceptance time. vn: `available_at` = vendor `createdDate` (median ~30 days after period end) where plausible; otherwise rule `period_end + 45d` (quarter) / `+90d` (year) is applied by `fundamentals_asof`.
- Pick **one `basis`** (vn: `QUARTER` is the standard single-quarter consolidated basis; `ANNUAL` for annual). Use `duration='quarter'|'year'|'instant'` for us flow facts (YTD durations exist).
- Restated rows: `revised_at > available_at` means the stored value is a later vintage; to be strict use `max(available_at, revised_at)` or lag by an extra quarter.
- Valuation ratios (`fundamental_ratios`) embed the price of their `date`: PIT as of `date`.

### Macro (`macro_series`)
- `available_at = date + lag_days` unless a true release time is stored. Values are the latest revised vintage, not the first release: GDP/payrolls/CPI revisions leak slightly; for tight work use the first-print-free series (rates, yields, FX) or add lag.
- Daily market rates (yields, policy rates, SOFR) are known the same/next day.
```python
m = dh.load("macro_series", series_id=["us.inflation.cpi_all_items_sa","us.labor.unemployment_rate_bls"]).select("series_id","available_at","value")
wide = (dh.asof_join(panel_dates, m.filter(pl.col("series_id")=="us.inflation.cpi_all_items_sa"), right_available="available_at"))
```

### Events and text
`filings`, `central_bank_comms`, `policy_rate_decisions`, `text_posts`: `available_at` is exact; use `decision="open"` for next-session reaction studies. Engagement counters (likes, views) are as of download -> never features at post time.

### Index membership
`index_weights` and `share_structure` are dated snapshots too (they start at your first refresh): weights join on `effective_date`, shares on `snapshot_date`; neither backfills the past (`/dh:market-structure`).

`index_membership` is a set of dated snapshots (`effective_date`). vn has real history; other markets only the **current** list (snapshot day) -> survivorship. Take the latest snapshot with `effective_date <= t` and `available_at <= t`.

### Prices and corporate actions
Signals at close of *d* can trade at *d+1* open at the earliest. Dividends/splits: `corporate_actions.date` is the ex-date; announcement time is not stored.

## Mistakes that silently leak the future
1. Joining macro/fundamentals on `date`/`period_end` instead of `available_at` (the quarter's numbers "known" at quarter end).
2. Using `fundamental_snapshot`, `ownership_network_*`, current `classification` or current constituents in a backtest that starts earlier.
3. Free float joined on a scrape/retrieval time, or on `available_at` when you meant `effective_date` (late by 2 weeks) - or on `effective_date` alone when the notice was published late (early by weeks).
4. Forward-filling a low-frequency series on its own calendar *before* the PIT join.
5. Normalising a feature (z-score, rank) with the full-sample mean/std; standardise on trailing windows.
6. `adj_close` is adjusted with future dividends/splits: ratios of `adj_close` levels across time are fine for returns, but absolute price filters (e.g. "price > 5") must use `close`.
7. Survivorship: universes are today's listings. Vietnam has delisted tickers (`instruments.status='delisted'`); other markets do not.
8. Treating revised macro/fundamental values as what was known.

## Self-test before trusting a join
```python
assert (joined["available_at"] <= joined["date"].cast(pl.Datetime("ms")) + pl.duration(days=1)).all()   # nothing from the future
```
`tests/test_pit.py` in this repo shows the pattern on synthetic data.
