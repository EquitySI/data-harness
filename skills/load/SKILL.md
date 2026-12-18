---
name: load
description: How to load and query data-harness tables from Python (polars), the dh CLI, DuckDB SQL, plain parquet globs and JavaScript - column projection, predicate pushdown, universe selection, joins to instruments, big-table (chunked) workflows. Use before writing any data-loading code.
---

# Load and query

## Pick the interface
| need | use |
|---|---|
| quick look | `dh sample <table> -n 5 --market vn` |
| ad-hoc aggregation / joins | `dh sql "select ..."` (DuckDB; **every table id is a view**) |
| analysis in Python | `dh.scan(...)` (lazy) / `dh.load(...)` (eager) -> polars |
| another language / tool | parquet glob + hive partitioning (below) |

The CLI commands above (`sample`, `get`, `sql`, `find`, `describe`, `profile`, `api`, ...) are served by a warm local daemon after the first call (~0.05-0.1 s each instead of 0.6-2.5 s; it exits after 30 idle minutes). In scripts that must not leave a process behind use `DH_NO_DAEMON=1 dh ...` (docs/CLI_AND_DAEMON.md).

## Python (polars)
```python
import data_harness as dh
import polars as pl

# lazy, with pushdown: market / symbols / start / end / any column=value are filters on the files
lf = dh.scan("equity_ohlcv_1d", market=["us", "jp"], symbols=["AAPL", "7203.T"], start="2020-01-01",
             columns=["market", "symbol", "date", "close", "adj_close", "volume"])
df = lf.sort("symbol", "date").with_columns(pl.col("adj_close").pct_change().over("symbol").alias("ret_1d")).collect()

# several markets with identical schema = one call
asia = dh.load("index_ohlcv_1d", market=["jp", "kr", "cn", "hk", "tw", "in"], start="2015-01-01")
```
`start`/`end` filter the table's time column (`dh.spec(t).time['column']`). Extra keywords filter equality/`is_in`: `dh.load("macro_series", series_id="us.yield.treasury_10y")`.

## Always: join the dimension, never expect metadata on the fact table
```python
inst = dh.load("instruments", asset_class="equity")[["market", "symbol", "name", "sector", "currency", "country"]]
px = dh.load("equity_ohlcv_1d", market="gb", start="2024-01-01").join(inst, on=["market", "symbol"], how="left")
```

## SQL (DuckDB) - best for joins and aggregations
```bash
dh sql "select market, count(distinct symbol) n_symbols, min(date), max(date) from equity_ohlcv_1d group by 1 order by 2 desc"
dh sql "select i.sector, avg(f.pe_trailing) from fundamental_snapshot f join instruments i using (market, symbol) where i.market='us' group by 1"
```
In Python: `dh.sql("...")` returns a polars DataFrame. Partition columns (`market`) are real columns in SQL.

## No package? Read the files directly
```python
from pathlib import Path
lake = Path.home() / ".cache/equitysi-dh/data"
pl.scan_parquet(str(lake / "prices/equity_ohlcv_1d/**/*.parquet"), hive_partitioning=True)
```
```sql
select * from read_parquet('~/.cache/equitysi-dh/data/macro/macro_series/**/*.parquet', hive_partitioning=true) where series_id = 'vn.yield.govbond_10y';
```
JavaScript: `hyparquet` + `hyparquet-compressors` (zstd) per partition file, or `duckdb` (node) with the same `read_parquet` glob.
Single partition files do **not** contain the partition column - add it from the path.

## Performance rules (the tables are millions of rows)
1. **Project columns** (`columns=[...]`) and **filter early** (`market`, `symbols`, `start`): both are pushed down to row groups.
2. Prefer `scan` -> expressions -> one `collect()`. No Python loops over symbols; use `.over("symbol")`.
3. Panels: sort once by `["symbol","date"]` before `shift/rolling` expressions; `rolling_*` need contiguous sessions per symbol.
4. Never `to_pandas()` except at the very end for a library that requires it.
5. Largest tables: `fundamental_facts` (~19M rows), `equity_ohlcv_1d` (140M rows; filter by `market`), `macro_series` (1.5M, 221 markets), `text_posts[source=truth_social]` (text). Filter by `concept`/`symbol`/`series_id` first.
6. Text columns (`text_posts.text`, `central_bank_comms.text`) are heavy: select them only when needed.

## Returns done right
```python
ret = (dh.scan("equity_ohlcv_1d", market="us", symbols="AAPL").sort("date")
         .with_columns((pl.col("adj_close") / pl.col("adj_close").shift(1) - 1).alias("total_return"),   # includes dividends
                       (pl.col("close") / pl.col("close").shift(1) - 1).alias("price_return"))             # split-adjusted only
         .collect())
```
Use `adj_close` for total return and `close` for price level / limit-hit logic. Vietnam has no `adj_close`: `close` is already vendor-adjusted.

## Checks you should run on what you loaded
`df.group_by("symbol").agg(pl.len(), pl.col("date").min(), pl.col("date").max())`; null counts of the columns you use; for panels,
the number of symbols per date (universe growth/shrink is a survivorship signal).
