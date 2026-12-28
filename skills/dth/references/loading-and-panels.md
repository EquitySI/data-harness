# Loading, querying and panels

From loading one table to a model-ready (symbol x date) panel.

## Load and query

### Pick the interface
| need | use |
|---|---|
| quick look | `dth sample <table> -n 5 --market vn` |
| ad-hoc aggregation / joins | `dth sql "select ..."` (DuckDB; **every table id is a view**) |
| analysis in Python | `dth.scan(...)` (lazy) / `dth.load(...)` (eager) -> polars |
| another language / tool | parquet glob + hive partitioning (below) |

The CLI commands above (`sample`, `get`, `sql`, `find`, `describe`, `profile`, `api`, ...) are served by a warm local daemon after the first call (~0.05-0.1 s each instead of 0.6-2.5 s; it exits after 30 idle minutes). In scripts that must not leave a process behind use `DTH_NO_DAEMON=1 dth ...` (docs/CLI_AND_DAEMON.md).

### Python (polars)
```python
import dth
import polars as pl

# lazy, with pushdown: market / symbols / start / end / any column=value are filters on the files
lf = dth.scan("equity_ohlcv_1d", market=["us", "jp"], symbols=["AAPL", "7203.T"], start="2020-01-01",
             columns=["market", "symbol", "date", "close", "adj_close", "volume"])
df = lf.sort("symbol", "date").with_columns(pl.col("adj_close").pct_change().over("symbol").alias("ret_1d")).collect()

# several markets with identical schema = one call
asia = dth.load("index_ohlcv_1d", market=["jp", "kr", "cn", "hk", "tw", "in"], start="2015-01-01")
```
`start`/`end` filter the table's time column (`dth.spec(t).time['column']`). Extra keywords filter equality/`is_in`: `dth.load("macro_series", series_id="us.yield.treasury_10y")`.

### Always: join the dimension, never expect metadata on the fact table
```python
inst = dth.load("instruments", asset_class="equity")[["market", "symbol", "name", "sector", "currency", "country"]]
px = dth.load("equity_ohlcv_1d", market="gb", start="2024-01-01").join(inst, on=["market", "symbol"], how="left")
```

### SQL (DuckDB) - best for joins and aggregations
```bash
dth sql "select market, count(distinct symbol) n_symbols, min(date), max(date) from equity_ohlcv_1d group by 1 order by 2 desc"
dth sql "select i.sector, avg(f.pe_trailing) from fundamental_snapshot f join instruments i using (market, symbol) where i.market='us' group by 1"
```
In Python: `dth.sql("...")` returns a polars DataFrame. Partition columns (`market`) are real columns in SQL.

### No package? Read the files directly
```python
from pathlib import Path
lake = Path.home() / ".lazyquant/dth/data"      # `dth doctor` prints the folder
pl.scan_parquet(str(lake / "prices/equity_ohlcv_1d/**/*.parquet"), hive_partitioning=True)
```
```sql
select * from read_parquet('~/.lazyquant/dth/data/macro/macro_series/**/*.parquet', hive_partitioning=true) where series_id = 'vn.yield.govbond_10y';
```
JavaScript: `hyparquet` + `hyparquet-compressors` (zstd) per partition file, or `duckdb` (node) with the same `read_parquet` glob.
Single partition files do **not** contain the partition column - add it from the path.

### Performance rules (the tables are millions of rows)
1. **Project columns** (`columns=[...]`) and **filter early** (`market`, `symbols`, `start`): both are pushed down to row groups.
2. Prefer `scan` -> expressions -> one `collect()`. No Python loops over symbols; use `.over("symbol")`.
3. Panels: sort once by `["symbol","date"]` before `shift/rolling` expressions; `rolling_*` need contiguous sessions per symbol.
4. Never `to_pandas()` except at the very end for a library that requires it.
5. Largest tables: `fundamental_facts` (~19M rows), `equity_ohlcv_1d` (140M rows; filter by `market`), `macro_series` (1.5M, 221 markets), `text_posts[source=truth_social]` (text). Filter by `concept`/`symbol`/`series_id` first.
6. Text columns (`text_posts.text`, `central_bank_comms.text`) are heavy: select them only when needed.

### Returns done right
```python
ret = (dth.scan("equity_ohlcv_1d", market="us", symbols="AAPL").sort("date")
         .with_columns((pl.col("adj_close") / pl.col("adj_close").shift(1) - 1).alias("total_return"),   # includes dividends
                       (pl.col("close") / pl.col("close").shift(1) - 1).alias("price_return"))             # split-adjusted only
         .collect())
```
Use `adj_close` for total return and `close` for price level / limit-hit logic. Vietnam has no `adj_close`: `close` is already vendor-adjusted.

### Checks you should run on what you loaded
`df.group_by("symbol").agg(pl.len(), pl.col("date").min(), pl.col("date").max())`; null counts of the columns you use; for panels,
the number of symbols per date (universe growth/shrink is a survivorship signal).

## Panel builder

A panel is one row per (symbol, date) with features known at the end of `date` and labels that start after it.

### Recipe (tested pattern)
```python
import polars as pl, dth as dth

# 1. universe: liquid names that EXISTED on each date (no survivorship from the vendor list for vn: delisted included)
px = dth.scan("equity_ohlcv_1d", market="vn", start="2018-01-01").select("symbol","date","close","volume").sort("symbol","date")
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
facts = dth.load("fundamental_facts", market="vn", concept=["<net_income_code>"], basis="QUARTER")
panel = dth.fundamentals_asof(lab.select("symbol","date","y_fwd5","mom20","vol20"), facts, concepts=["<net_income_code>"], basis="QUARTER")
ff = dth.load("free_float", market="vn")
panel = dth.free_float_asof(panel, ff, index="VN30", mode="applied")      # nulls = not a VN30 member on that date

# 4. daily flows are known at close of the day: use as-of date, lag one day if you trade at the close
flow = dth.load("foreign_flow_1d", market="vn").select("symbol","date",(pl.col("net_val")).alias("fnet")).with_columns(pl.col("fnet").shift(1).over("symbol"))
panel = panel.join(flow, on=["symbol","date"], how="left")
```

### Rules
- **Label last, features first, shift explicitly.** Anything computed from `date` data that you act on at `date` close is trade-able at `date+1`.
- Rolling statistics on `close` need contiguous sessions; a ticker's first 60 rows have null `adv60`/`vol20` - drop, do not fill.
- **Universe at `t`:** rows exist only for sessions the instrument traded. Use `adv60` (shifted) and listing rules, not "symbols that exist today".
- Cross-market: align by **calendar date of the session**, not by timestamp; for same-day signals Asia (closes first) -> Europe -> US. A US close on date *d* is known to Asia on *d+1*. Use `join_asof(..., strategy="backward")` on `date` with a one-day shift for the later market.
- Currency: do not compare/aggregate prices across currencies; convert with `fx_ohlcv_1d` (e.g. `USDJPY=X` close is JPY per USD) and note minor units (`GBp`).
- Winsorise and rank cross-sectionally **per date** (`.over("date")`), never globally.
- Splits for ML: chronological, with an embargo >= label horizon between train and test. Example: `train = date < d0 - embargo`, `test = date >= d0`.

### Sanity checks (always print them)
```python
panel.group_by("date").agg(pl.len()).select(pl.col("len").describe())     # breadth over time (jumps = universe bugs)
panel.select(pl.all().null_count())                                      # which features are sparse
panel.select(pl.corr("mom20","y_fwd5"))                                   # tiny, not 0.5: if large, look for leakage
```
