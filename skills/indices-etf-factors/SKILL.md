---
name: indices-etf-factors
description: Benchmark indices, volatility and rate indices, ETFs (asset class, country, sector, factor, credit, commodity), index constituents and valuation, and Fama-French/momentum factor returns across regions. Use for benchmarks, hedges, regime/volatility signals and factor attribution.
---

# Indices, ETFs, factors

## Tables
| table | content |
|---|---|
| `index_ohlcv_1d` | ~100 benchmarks in 37 markets: equity indices, `^VIX ^VVIX ^VIX3M ^VXN ^OVX ^GVZ ^SKEW ^MOVE` (asset_class `volatility`), `^IRX ^FVX ^TNX ^TYX` (`rate`, close = yield %), `DX-Y.NYB`, VN indices (VNINDEX, VN30, VN100, HNX, UPCOM, 12 sector indices) |
| `etf_ohlcv_1d` | ~170 ETFs (US-listed incl. commodity, miners, sector, country, factor, bond; plus Vietnamese ETFs) + Vietnamese ETFs; group with `instruments.category` (`country_jp`, `gics_sector`, `factor_momentum`, `credit_hy`, `bond_treasury_long`, `commodity_gold`, `volatility`, `crypto`, ...) |
| `index_membership` | constituent snapshots (see `/dh:point-in-time`) |
| `index_valuation_1d` | VN-Index P/E (snapshot source) |
| `factor_returns_1d` | Fama-French 5 + momentum, markets `us developed europe japan asia_pacific_ex_japan`; value = percent/day |

## Find things
```bash
dh find volatility index      ;  dh find "country etf japan"   ;  dh sql "select category, count(*) from instruments where asset_class='etf' group by 1 order by 2 desc"
```

## Recipes
```python
import data_harness as dh, polars as pl
# risk regime: VIX level and term structure
vix = dh.load("index_ohlcv_1d", market="us", symbols=["^VIX","^VIX3M"]).pivot(on="symbol", index="date", values="close").with_columns((pl.col("^VIX3M")/pl.col("^VIX")).alias("vix_term"))

# country rotation panel: 20 country ETFs, total return
c = dh.load("instruments", asset_class="etf").filter(pl.col("category").str.starts_with("country_"))["symbol"].to_list()
rets = (dh.scan("etf_ohlcv_1d", market="us", symbols=c, start="2012-01-01").select("symbol","date","adj_close").sort("symbol","date")
          .with_columns((pl.col("adj_close")/pl.col("adj_close").shift(1).over("symbol")-1).alias("r")).collect())

# factor attribution of an ETF/strategy: regress excess returns on FF5+MOM (percent -> divide by 100 for decimals)
f = dh.load("factor_returns_1d", market="us").pivot(on="factor", index="date", values="value")
```
`factor_returns_1d.value` is percent: `ret_excess = 100*r - rf`.

## Caveats
- Indices are price indices (no dividends) unless the name says total return; ETF `adj_close` is the tradable total return.
- `^VIX`-family and rate indices have no meaningful volume; yields in `^TNX` are percent (4.25 = 4.25%, Yahoo no longer scales by 10).
- Index levels are not tradable; hedge with `etf_ohlcv_1d` or `future_ohlcv_1d` (ES=F, NQ=F...), mind roll gaps.
- Constituents for non-vn indices are **current**: survivorship. VN has dated basket history.
- Fama-French factors are revised ex-post and published with a lag (about a month): use for attribution, not live signals. `dh validate` allows a 75-day staleness for them.
- Time zones: Asian indices close before European and US ones the same `date`; align with a one-day shift for the later market.

<!-- dh:generated:start -->
## Download, retrieve, explain (generated)

| do | how |
|---|---|
| **download / update** (incremental) | `dh update --skill indices-etf-factors` or `python scripts/update.py` (`options_summary_1d`, `etf_ohlcv_1d`, `factor_returns_1d`, `index_ohlcv_1d`); `--full` rebuilds history |
| **retrieve** | `dh get <table> --market .. --symbols .. --start .. --out file.csv`, `python scripts/retrieve.py <table> ...`, or `dh.load(...)` in Python |
| **explain** | [references/tables.md](references/tables.md) (grain, every column, time semantics, caveats, checks), [references/sources.md](references/sources.md) (origin, terms, cadence, credentials), `dh describe <table>` |

Tables: `options_summary_1d`, `etf_ohlcv_1d`, `factor_returns_1d`, `index_ohlcv_1d`, `index_valuation_1d`, `index_membership`, `index_rebalance_events`, `index_weights`.
Credentials: none needed.
<!-- dh:generated:end -->
