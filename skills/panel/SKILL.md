---
name: panel
description: Build a model-ready (symbol x date) panel from data-harness - universe selection with liquidity and survivorship filters, returns and forward-return labels, point-in-time features from fundamentals / macro / flows, cross-market calendar alignment, train/test splits with embargo. Use when a research project needs features and labels from multiple tables.
---

# Panel builder

A panel is one row per (symbol, date) with features known at the end of `date` and labels that start after it.

## Recipe (tested pattern)
```python
import polars as pl, data_harness as dh

# 1. universe: liquid names that EXISTED on each date (no survivorship from the vendor list for vn: delisted included)
px = dh.scan("equity_ohlcv_1d", market="vn", start="2018-01-01").select("symbol","date","close","volume").sort("symbol","date")
px = px.with_columns(
    (pl.col("close") * pl.col("volume")).alias("tv"),
    (pl.col("close") / pl.col("close").shift(1).over("symbol") - 1).alias("ret_1d"),
).with_columns(
    pl.col("tv").rolling_median(60).over("symbol").shift(1).over("symbol").alias("adv60"),   # shifted: known BEFORE the day
    pl.col("ret_1d").rolling_std(20).over("symbol").alias("vol20"),
    (pl.col("close") / pl.col("close").shift(20).over("symbol") - 1).alias("mom20"),
).collect()
universe = px.filter(pl.col("adv60") > 5e9 / 1000)    # vn prices are in thousand VND: adjust the threshold to the unit!

# 2. labels: strictly after the decision (signal at close of d, enter next close, hold 5 sessions)
lab = px.with_columns((pl.col("close").shift(-6).over("symbol") / pl.col("close").shift(-1).over("symbol") - 1).alias("y_fwd5"))

# 3. PIT features from slow tables
facts = dh.load("fundamental_facts", market="vn", concept=["<net_income_code>"], basis="QUARTER")
panel = dh.fundamentals_asof(lab.select("symbol","date","y_fwd5","mom20","vol20"), facts, concepts=["<net_income_code>"], basis="QUARTER")
ff = dh.load("free_float", market="vn")
panel = dh.free_float_asof(panel, ff, index="VN30", mode="applied")      # nulls = not a VN30 member on that date

# 4. daily flows are known at close of the day: use as-of date, lag one day if you trade at the close
flow = dh.load("foreign_flow_1d", market="vn").select("symbol","date",(pl.col("net_val")).alias("fnet")).with_columns(pl.col("fnet").shift(1).over("symbol"))
panel = panel.join(flow, on=["symbol","date"], how="left")
```

## Rules
- **Label last, features first, shift explicitly.** Anything computed from `date` data that you act on at `date` close is trade-able at `date+1`.
- Rolling statistics on `close` need contiguous sessions; a ticker's first 60 rows have null `adv60`/`vol20` - drop, do not fill.
- **Universe at `t`:** rows exist only for sessions the instrument traded. Use `adv60` (shifted) and listing rules, not "symbols that exist today".
- Cross-market: align by **calendar date of the session**, not by timestamp; for same-day signals Asia (closes first) -> Europe -> US. A US close on date *d* is known to Asia on *d+1*. Use `join_asof(..., strategy="backward")` on `date` with a one-day shift for the later market.
- Currency: do not compare/aggregate prices across currencies; convert with `fx_ohlcv_1d` (e.g. `USDJPY=X` close is JPY per USD) and note minor units (`GBp`).
- Winsorise and rank cross-sectionally **per date** (`.over("date")`), never globally.
- Splits for ML: chronological, with an embargo >= label horizon between train and test. Example: `train = date < d0 - embargo`, `test = date >= d0`.

## Sanity checks (always print them)
```python
panel.group_by("date").agg(pl.len()).select(pl.col("len").describe())     # breadth over time (jumps = universe bugs)
panel.select(pl.all().null_count())                                      # which features are sparse
panel.select(pl.corr("mom20","y_fwd5"))                                   # tiny, not 0.5: if large, look for leakage
```
