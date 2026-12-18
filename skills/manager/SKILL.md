---
name: manager
description: Start here - the manager of all data-harness skills. The data-harness market data lake - multi-market prices, commodities (oil, gas, gold...), macro, fundamentals, flows, text - as Parquet under ~/.cache/equitysi-dh, reachable through the `dh` command and these /dh:<skill> skills. Use before touching any market, commodity, macro, fundamental, flow or text data, or when asked to download or update data.
---

# manager: one uniform market data lake (`/dh:manager`)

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
dh                   # overview: size, coverage by asset class, trust of sources, stale tables
dh update            # download the latest data (incremental), with a progress bar; `dh update commodities macro`, `--plan`, `--list`, `--detach`, `--follow`, `--cancel` (docs/UPDATING.md)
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

## What the manager does
`/dh:manager` is the single entry point for every other skill. Given a request it (1) checks the lake is installed and fresh (`dh doctor`, `dh`),
(2) picks the skill below that owns the data or the method, (3) loads it, and (4) keeps the hard rules in force while that skill works.
To refresh data, run the owning data skill's `scripts/update.py` (or `dh update --skill <name>`); to understand data, read its `references/`.

## Find your way
| You want to... | Skill |
|---|---|
| know what exists / which table / which series | `/dh:catalog` |
| load data, query, join, work on big tables | `/dh:load` |
| understand naming, units, types, partitions | `/dh:conventions` |
| avoid look-ahead (free float, fundamentals, macro, filings) | `/dh:point-in-time` |
| build a model-ready (symbol x date) panel with labels | `/dh:panel` |
| check data quality / known issues | `/dh:validate` |
| extract & normalize HTML / PDF / XLSX documents, stage ingest | `/dh:extract` |
| read a PDF exactly: rotate upright + 300 DPI (`dh pdf-prep`), anymd Markdown, vision cross-check loop (`dh pdf-check`) | `/dh:pdf-understand` |
| add a ticker, a market, a source | `/dh:ingest` |
| **data skills** - each one downloads, retrieves and explains its tables (`scripts/`, `references/`): | |
| stocks of any market, corporate actions, sectors | `/dh:equities` |
| indices, ETFs, valuation, Fama-French | `/dh:indices-etf-factors` |
| **index weights and constituents, free float, shares outstanding, foreign ownership, official sectors** (vn cn us eu kr jp sg hk tw) | `/dh:market-structure` |
| **oil, gas, gold, metals, agriculture**: futures, spot, ETFs, COT | `/dh:commodities` |
| FX, crypto, perpetual funding | `/dh:fx-crypto` |
| macro series, yield curves, central banks | `/dh:macro` |
| financial statements, ratios, screens | `/dh:fundamentals` |
| Vietnam: units, free float, foreign flow, ownership | `/dh:vietnam-market` |
| filings, Fed text, social posts | `/dh:events-text` |

(Agents without plugin namespaces see the same skills as `dh-<skill>`; the manager is `dh-manager`.)

## Explore from the terminal (or the web dashboard)
```bash
dh watch                         # latest level and 1d / 1w / 1m / ytd / 1y change of oil, gas, gold, indices, FX, crypto ...
dh markets [country]             # coverage by market: stocks, indices, ETFs, fundamentals, macro series
dh instruments "vinamilk"        # find a ticker (name, sector, exchange); --market vn --class equity
dh macro unemployment --market us   # find macro series;   dh plot --series us.labor.unemployment_rate_oecd
dh plot CL=F --start 2025-01-01  # chart in the terminal;  dh find / describe / sql for tables
dh get TABLE --market jp --where "close>=100" --sort=-date --limit 50   # filtered rows (the dataset Data tab);  dh profile TABLE [--column C]  # statistics (the Statistics tab)
dh api overview                  # the same as JSON (what the dashboard reads)
dh daemon status                 # the read commands (list, describe, find, sql, api, ...) run in a warm local daemon that starts itself: ~0.05-0.1 s instead of 0.6-2.5 s; DH_NO_DAEMON=1 = in-process (docs/CLI_AND_DAEMON.md)
dh tui                           # terminal UI = the web dashboard: datasets, filter / statistics / schema / SQL per dataset, update (keys 1-2, Enter opens a dataset, u updates)
dh web                           # web server: the Next.js dashboard and its API on $DH_HOST:$DH_PORT, default 0.0.0.0:9876
```
A web dashboard (Next.js, in `web/`) shows the same: `dh web` starts it on http://localhost:9876 (needs node >= 22; set `DH_PORT` / `DH_HOST` to change where it listens), or `make up` runs it in Docker (`make up-traefik` behind Traefik at http://dh.equitysi.local; `DH_TRAEFIK_HOST=dh.example.local make up-traefik` changes the host).
It is a client of the CLI/API only; it never reads the Parquet files itself and never writes.

## Trust
Every source has a trust tier (each data skill's `references/sources.md`, `catalog/sources.yaml`, each dataset's Schema tab in the dashboard):
**official** (statistical offices, central banks, exchanges, regulators: SEC, BIS, ECB, OECD, World Bank, CFTC, Treasury ...),
**institutional**, **aggregator** (vendor prices such as Yahoo: fine for research, cross-check before money decisions), **community** (reference only).
Stock universes come from **official exchange listings** (US, JP, TW, AU, KR, CN-Shenzhen) plus index lists; prices from the vendor.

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
- Numbers from a PDF go through `/dh:pdf-understand` (upright pages, anymd Markdown, vision cross-check until they match) before `/dh:extract` stages them.
- Before using a table for a backtest read its `caveats` (`dh describe <table>`): survivorship, restatements, snapshots and unit quirks are listed there.
- Do not edit the lake by hand. Change data through `dh update` / `dh refresh` / a source module, then `dh validate`.
- Universe tables are today's membership: results from "stocks that exist now" are survivorship-biased unless you build the universe point-in-time.
- Credentials (environment variables) exist only for data sources that need an account, e.g. `DH_FRED_API_KEY` (and `DH_HOST` / `DH_PORT` choose where `dh web` listens); they are listed in each data skill's `references/sources.md`.
