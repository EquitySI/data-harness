---
name: dh
description: Start here. The data-harness market data lake - multi-market prices, commodities (oil, gas, gold...), macro, fundamentals, flows, text - as Parquet under ~/.cache/equitysi-dh, reachable through the `dh` command and these /dh:<skill> skills. Use before touching any market, commodity, macro, fundamental, flow or text data, or when asked to download or update data.
---

# dh: one uniform market data lake

`data-harness` is the single place where market data lives. Projects **consume** it with the `dh` command, the `data_harness` Python
package, or plain DuckDB/Polars over the Parquet files; they never download or re-format data themselves.

## Where things are (no configuration needed)
| what | where |
|---|---|
| the data (Parquet, hive-partitioned) | `~/.cache/equitysi-dh/data/<domain>/<table>/market=<m>/part.parquet` |
| logs, row-count stats | `~/.cache/equitysi-dh/cache/`, `~/.cache/equitysi-dh/stats.json` |
| catalog (columns, table specs, sources) | `catalog/` in the repository the `dh` command was installed from |
| the command | `dh` (installed by `make install`; `dh doctor` checks everything) |

```bash
dh doctor            # is the lake there? how big? which skills are installed where?
dh list              # tables, rows, coverage
dh update            # download the latest data for everything (incremental) -- or per skill: see the data skills below
```
Not installed yet: clone the repository, run `make install` (installs the command, the skills into every agent harness found and the
data into `~/.cache/equitysi-dh`), `make uninstall` / `dh uninstall` removes all of it.

## The five rules that make everything consistent
1. **One table per concept, many markets inside it.** `equity_ohlcv_1d` holds every country's stocks; `market`
   (lowercase ISO-3166 alpha-2: `us`, `vn`, `jp`, `gb`...; `global` for FX/commodities; `crypto`; `eu` for euro-area aggregates) is the partition.
2. **Same column = same name, type and meaning everywhere** (`catalog/columns.yaml`). `date`, `symbol`, `open..volume`, `value`.
3. **Four time words, never mixed up:** `date` (what day it is about), `effective_date` (when a fact starts to apply),
   `available_at` (when the public could first know it, UTC), `snapshot_date` (when a snapshot was taken) -> skill `point-in-time`.
4. **Facts about instruments live in dimension tables**, not on every price row: `instruments`, `classification`, `index_membership`.
5. **Real data only.** Nothing simulated, interpolated or zero-filled; missing is `null`. Every table's `caveats` say what is not safe.

## Find your way
| You want to... | Skill |
|---|---|
| know what exists / which table / which series | `/dh:catalog` |
| load data, query, join, work on big tables | `/dh:load` |
| understand naming, units, types, partitions | `/dh:conventions` |
| avoid look-ahead (free float, fundamentals, macro, filings) | `/dh:point-in-time` |
| build a model-ready (symbol x date) panel with labels | `/dh:panel` |
| check data quality / known issues | `/dh:validate` |
| add a ticker, a market, a source | `/dh:ingest` |
| **data skills** - each one downloads, retrieves and explains its tables (`scripts/`, `references/`): | |
| stocks of any market, corporate actions, sectors | `/dh:equities` |
| indices, ETFs, constituents, valuation, Fama-French | `/dh:indices-etf-factors` |
| **oil, gas, gold, metals, agriculture**: futures, spot, ETFs, COT | `/dh:commodities` |
| FX, crypto, perpetual funding | `/dh:fx-crypto` |
| macro series, yield curves, central banks | `/dh:macro` |
| financial statements, ratios, screens | `/dh:fundamentals` |
| Vietnam: units, free float, foreign flow, ownership | `/dh:vietnam-market` |
| filings, Fed text, social posts | `/dh:events-text` |

(Agents without plugin namespaces see the same skills as `dh-<skill>`; the entry skill is `dh`.)

## 60-second tour
```python
import data_harness as dh
dh.list_tables()                                   # what exists
print(dh.describe("equity_ohlcv_1d"))              # columns, key, time semantics, caveats
dh.find("brent crude")                             # tables / series / instruments matching ALL words
px = dh.load("equity_ohlcv_1d", market="us", symbols=["AAPL", "MSFT"], start="2020-01-01")
dh.sql("select market, count(*) from equity_ohlcv_1d group by 1")   # DuckDB, every table is a view
```
```bash
dh get future_ohlcv_1d --symbols CL=F,GC=F,NG=F --start 2024-01-01 --out oil_gas_gold.csv   # export to csv / parquet
```

## Hard rules for agents
- Never hand-type or fabricate rows. A missing source is reported, not papered over.
- Before using a table for a backtest read its `caveats` (`dh describe <table>`): survivorship, restatements, snapshots and unit quirks are listed there.
- Do not edit the lake by hand. Change data through `dh update` / `dh refresh` / a source module, then `dh validate`.
- Universe tables are today's membership: results from "stocks that exist now" are survivorship-biased unless you build the universe point-in-time.
- Credentials (environment variables) exist only for data sources that need an account, e.g. `DH_FRED_API_KEY`; they are listed in each data skill's `references/sources.md`.
