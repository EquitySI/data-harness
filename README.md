# data-harness

One uniform, validated, multi-market data lake for the whole world, exposed as **agent skills** (`/dh:manager`, `/dh:<skill>`), a **`dh` command**,
a **Python package** and a **web dashboard**. Projects consume it ([docs/USING_FROM_PROJECTS.md](docs/USING_FROM_PROJECTS.md)); they never
download, reshape or document data themselves.

| | |
|---|---|
| **Stocks** | 50,085 across 42 markets - whole exchanges, not only the large caps (India 6,921, US 5,870, China 5,254, Japan 3,693, UK 2,587, Korea 2,557, Hong Kong 2,551 ...) |
| **Commodities** | oil, gas, gold, silver, copper, grains, softs, livestock: futures, 71 World Bank monthly benchmarks since 1960, CFTC positioning, commodity ETFs |
| **Macro** | 5,178 series for ~190 countries (BIS, World Bank, OECD, ECB, Eurostat, BLS, central banks, FRED) |
| **Also** | indices, ETFs, FX, crypto, fundamentals (every US-listed company from SEC filings), flows, filings, central-bank text |
| **Market structure** | for vn, cn, us, eu, kr, jp, sg, hk, tw: index constituents and weights (TOPIX, Nikkei 225, CSI 300/500/1000, S&P 500/400/600, Dow, ...), shares outstanding and free float, foreign ownership, the exchanges' own sector classification |
| **Research events & positioning** | PIT index rebalances and delistings, insider trades (Form 4), earnings releases, macro release calendar, 13F holdings, short interest, investor flows, options / crypto-derivatives summaries, extracted filing sections, official news and public research reports; every extracted row carries `source_url`, `doc_hash`, `extraction_method` |
| **Size** | 51 tables, 180 million rows, 2.2 GB of Parquet (data to 2026-12-17) - and it ships with the repository, so `make install` has data in seconds |

Live numbers per table: [docs/COVERAGE.md](docs/COVERAGE.md). What was wrong and repaired: [docs/DATA_QUALITY_LOG.md](docs/DATA_QUALITY_LOG.md).

## Quick start
```bash
git clone https://github.com/EquitySI/data-harness && cd data-harness
make install            # needs uv. Installs the dh command, the skills in every agent you have, and the data into ~/.cache/equitysi-dh
dh                      # what is in the lake, how fresh it is
dh update               # bring the snapshot up to today (incremental: minutes)
```
Nothing to configure: the data path is fixed. Environment variables exist only for sources that need an account (`DH_FRED_API_KEY`, optional) for where `dh web` listens (`DH_HOST`, `DH_PORT`) and to make the dashboard read-only (`DH_READONLY=1`).

## Install and remove
| command | does |
|---|---|
| `make install` | `dh` command (uv tool) + skills in every detected agent harness + data: unpacks `snapshot/` into `~/.cache/equitysi-dh` (downloads instead only if the repo has no snapshot) |
| `make install SKIP_DATA=1` | no data; later `dh restore` (unpack the snapshot) or `dh update` (download) |
| `make install AGENT=claude,codex` | only these agents (`ALL=1` for all; `dh agents` lists the 55 supported) |
| `make update` | download the latest data, incremental |
| `make snapshot` | pack the current lake into `snapshot/` for commit (maintainers; [docs/SNAPSHOT.md](docs/SNAPSHOT.md)) |
| `make restore [FORCE=1]` | unpack `snapshot/` over the lake |
| `dh web` / `make web` | the web server: Next.js dashboard + the API it calls, on `$DH_HOST:$DH_PORT` (default `0.0.0.0:9876`; needs node >= 22; first run installs and builds it) |
| `dh tui` / `make tui` | the terminal UI ([docs/TUI.md](docs/TUI.md)); nothing to configure; key `u` updates the data |
| `make up` / `make down` | the same dashboard + CLI in Docker on http://localhost:9876 ([docs/DASHBOARD.md](docs/DASHBOARD.md)) |
| `make uninstall` | remove skills, plugins, the data lake and the command (also `dh uninstall [--keep-data]`) |
| `make status` / `test` / `validate` / `generate` | doctor / pytest / quality gate / regenerate skill files |

Claude Code only, without make: `/plugin marketplace add EquitySI/data-harness`, then `/plugin install dh@dh-skills`.

## Use it
### From an agent
| agent | entry | other skills |
|---|---|---|
| Claude Code | `/dh:manager` | `/dh:<skill>` |
| Codex | `$dh:manager` | `$dh:<skill>` |
| oh-my-pi | `/skill:manager` | `/skill:<skill>` |
| Hermes, OpenCode, Gemini CLI, Cursor ... | `dh-manager` | `dh-<skill>` |

`manager` is the single entry point: it checks the lake, picks the skill that owns the data or the method, and keeps the rules in force.

### From the terminal
```bash
dh                                   # overview: size, coverage, source trust, stale tables
dh watch                             # oil, gas, gold, indices, FX, crypto: last level and 1d / 1w / 1m / ytd / 1y change
dh markets                           # coverage by country        dh instruments toyota        dh macro unemployment --market us
dh plot CL=F --start 2025-01-01      # chart in the terminal      dh plot --series global.commodity.crude_oil_brent
dh find "brent crude"                # tables, macro series and instruments matching all words
dh describe free_float               # grain, columns, time semantics, caveats
dh get future_ohlcv_1d --symbols CL=F,GC=F,NG=F --start 2024-01-01 --out oil_gold_gas.csv
dh get index_weights --market jp --where "index=TOPIX" --sort index_weight --desc --limit 20      # filters, sorting, the SQL it ran
dh profile share_structure --market jp   # statistics: nulls, distinct, min, max, quartiles per column      dh profile share_structure --column free_float_ratio
dh sql "select market, count(distinct symbol) from equity_ohlcv_1d group by 1 order by 2 desc"
dh update commodities fx_ohlcv_1d     # download the latest data of some skills / datasets, with a progress bar (percent, ETA)      dh validate      dh doctor
dh tui                               # full-screen terminal UI, the same screens as the dashboard: datasets, filter / statistics / schema / SQL, update
```
### From Python
```python
import data_harness as dh
px = dh.load("equity_ohlcv_1d", market=["us", "jp"], symbols=["AAPL", "7203.T"], start="2020-01-01")
ff = dh.free_float_asof(panel, dh.load("free_float", market="vn"), index="VN30")     # joins on effective_date, resolves membership
fa = dh.fundamentals_asof(panel, dh.load("fundamental_facts", market="us"), concepts=["NetIncomeLoss"], duration="quarter")
```
Without the package: DuckDB / Polars over `~/.cache/equitysi-dh/data/<domain>/<table>/**/*.parquet` (hive partitioning, see `/dh:load`).

### From the browser
```bash
dh web                                 # http://localhost:9876  (starts the web server: the Next.js dashboard and the API it calls)
DH_PORT=9000 DH_HOST=127.0.0.1 dh web  # another port, loopback only          make up = the same in Docker
```
The dashboard and the terminal UI (`dh tui`) do the same three things, with the same screens; they are clients of the JSON API only (they never read the Parquet files and never write):

| screen | what you do |
|---|---|
| **Datasets** (home) | every dataset with rows, symbols, coverage, freshness, size and trust tier; search, filter by domain or "out of date"; statistics of the whole lake; open one, or press its **↻** to update just that dataset |
| **Dataset** | tabs **Data** (filter by market, symbols, dates and any column conditions, sort, page; the SQL that ran, one click to edit it), **Statistics** (rows per year, per market, every column's nulls / distinct / min / max / quartiles, the distribution of one column), **Schema** (key, time semantics, caveats, sources, columns), **SQL** |
| **SQL** | read-only DuckDB over every dataset |
| **Update data** | everything, one data skill or chosen datasets, with a progress bar (below) |

The same from the command line: `dh list`, `dh get TABLE --market jp --where "close>=100" --sort=-date --limit 50`, `dh profile TABLE [--column C]`, `dh sql "..."`, `dh update ...`.

## Update the data
One downloader behind three front ends: the command, a **button in the dashboard** (top right and per dataset) and a **window in the terminal UI** (`u`, or `U` for the highlighted dataset). Each shows a progress bar with percent and ETA, runs in the
background, can be stopped, and can watch an update the others started. An update merges the latest data into the lake (new rows added, restated rows replaced; files written atomically).
```bash
dh update                              # everything, incremental          dh update --full equity_ohlcv_1d --only in   # full history of one market
dh update commodities macro            # data skills and / or datasets    dh update --plan | --list                  # what would run, how long | every dataset and its last data date
dh update --detach                     # background, returns at once      dh update --follow | --status | --cancel   # watch, inspect, stop        --json for scripts
```
Details, exit codes, how the percent is estimated, the job files and who may start an update from the web: [docs/UPDATING.md](docs/UPDATING.md).

## Skills
| skill | for |
|---|---|
| `manager` | start here: what exists, rules, routing to the others |
| `catalog` `load` `conventions` `point-in-time` `panel` `validate` `ingest` `extract` `pdf-understand` | find, read, understand, avoid look-ahead, build panels, check quality, add data, normalize HTML / PDF / XLSX documents (`dh ingest-staged`), read PDFs exactly (`dh pdf-prep`: Tesseract OSD rotation + 300 DPI + anymd Markdown; `dh pdf-check`: Markdown-vs-Vision cross-check loop) |
| `equities` `indices-etf-factors` `market-structure` `commodities` `fx-crypto` `macro` `fundamentals` `vietnam-market` `events-text` | **data skills**: each has `scripts/update.py` (download), `scripts/retrieve.py`, `references/tables.md` (every column), `references/sources.md` (origin, terms, credentials) |

Data-skill `scripts/` and `references/` are generated from the catalog (`dh skills generate`); edit the catalog, not the generated files.

## What is in it
| domain | tables |
|---|---|
| prices | stocks of 42 markets (official exchange lists for US, JP, TW, AU, KR, CN-Shenzhen; Yahoo's screener for the other exchanges; ~35 index lists), ~100 indices (incl. the S&P GSCI commodity index), ~170 ETFs (incl. commodity and miners), 49 FX pairs, ~40 futures (oil, gas, gold, metals, grains, softs, livestock, rates, equity index), crypto (Yahoo + Binance top-100), dividends and splits, Fama-French factors (5 regions) |
| commodities | futures, 71 World Bank monthly benchmark prices since 1960 (crude oil, coal, natural gas, LNG, gold, silver, copper ...), CFTC positioning of ~330 commodity contracts |
| macro | BIS, World Bank, OECD (104 series, ~50 countries), ECB, Eurostat, BLS, NY Fed, Bank of Canada, Bank of England, optional FRED; US Treasury nominal + real curves; Fed decisions and text |
| fundamentals | SEC XBRL statements with filing times for every US-listed company (4,967 companies, 11.4M facts), VNDirect statements + ratios (VN) with publication timestamps, Yahoo valuation snapshots |
| reference | instrument master (51,033 rows), classification (GICS / ICB), index constituents |
| market structure | index weights and constituents of 9 markets (`index_weights`, `index_membership`), shares outstanding / free float / foreign holding snapshots (`share_structure`), official sector schemes (`classification`): see [skills/market-structure](skills/market-structure/SKILL.md) |
| research events (Tier 1-3) | `index_rebalance_events`, `delisting_events`, `insider_trades`, `earnings_events`, `macro_release_calendar`, `institutional_holdings`, `short_interest`, `investor_flow_1d`, `commodity_fundamentals`, `options_summary_1d`, `crypto_derivatives_1d`, `filing_documents`, `news_articles`, `research_reports`; `fundamental_facts`, `central_bank_comms`, `policy_rate_decisions`, `yield_curve_1d` extended beyond US/VN. Document extraction follows [catalog/normalization.yaml](catalog/normalization.yaml) (one canonical unit per column, `raw_unit` / `unit_multiplier` kept, parenthesised negatives, null tokens never 0, `available_at` in UTC) |
| structure / flows / events / text | Vietnam free float (point-in-time), ownership and network, foreign flow, order imbalance, CFTC positioning, perpetual funding, capital events, SEC 8-K, Fed communications, public posts |

Stock coverage per market (equity instruments; `exchange` = official list, `screener` = Yahoo's screener, aggregator tier):

| source | markets |
|---|---|
| official exchange or regulator list | us 5,870 - jp 3,693 - tw 1,990 - kr 2,557 - au 1,745 - cn-sz (part of cn 5,254) |
| screener (aggregator) | in 6,921 - gb 2,587 - hk 2,551 - ca 1,860 - th 1,691 - br 1,408 - de 1,072 - my 1,046 - id 837 - se 729 - mx 702 - pl 673 - tr 624 - fr 591 - il 522 - sg 506 - sa 374 - it 373 - ar 331 - no 286 - ch 269 - za 243 - fi 191 - es 184 - dk 140 - gr 139 - nz 121 - be 108 - nl 106 - cl 98 - co 51 - cz 47 - pt 32 - hu 28 - ie 20 (cn-sh in cn) |
| vendor API | vn 1,974 (VNDirect, including 452 delisted tickers) |

## The format in four lines
1. One table per concept, many markets inside (`market` = lowercase ISO-3166 alpha-2, or `global` / `crypto` / `eu`).
2. One dictionary: a column name has one type and one meaning everywhere (`catalog/columns.yaml`).
3. Four time words: `date` (about), `effective_date` (applies from), `available_at` (public from, UTC), `snapshot_date`.
4. Dimensions are tables (`instruments`, `classification`, `index_membership`), not repeated columns.

Real data only (no synthetic rows, no interpolation) - point-in-time by construction - every caveat next to the data (`dh describe`).

## How far to trust it
Every source has a **trust tier** in `catalog/sources.yaml` (also on the dashboard's Sources page and in each data skill's `references/sources.md`):

| tier | sources (count) | meaning |
|---|---|---|
| official | 18: SEC, CFTC, US Treasury, Fed, BLS, NY Fed, BIS, ECB, Eurostat, OECD, World Bank, Bank of Canada, Bank of England, FRED, exchange listings ... | the producer of the number |
| institutional | 2: Binance, Kenneth French Data Library | |
| aggregator | 6: Yahoo Finance (all prices), Yahoo screener, VNDirect ... | fine for research; cross-check before money decisions |
| community | 5: Wikipedia, Hacker News, Mastodon, Stack Exchange, Truth Social archive | reference only |
| derived | 1 | computed inside data-harness |

Known limits: no official list was reachable for HKEX, NSE/BSE, TMX, LSE, Deutsche Boerse and Euronext (their stock lists come from the screener); prices are
always Yahoo; index constituents are current members only (survivorship bias unless a universe is built point-in-time); IMF is not loaded.
More in [docs/DATA_QUALITY_LOG.md](docs/DATA_QUALITY_LOG.md) and in each table's `caveats`.

## Data travels with the repository
`snapshot/` holds the lake compressed per file (gzip, chunks under 90 MB, `MANIFEST.json` with sha256). `make install` / `dh restore` verify and
unpack it into `~/.cache/equitysi-dh` (about 7 s); the lake itself stays plain Parquet, never chunked. Maintainers: `dh update && dh validate && make snapshot`,
then commit `snapshot/`. Details and GitHub limits: [docs/SNAPSHOT.md](docs/SNAPSHOT.md).

## Maintain and extend
```bash
dh update && dh validate && dh stats && dh coverage --write && dh skills generate
uv run pytest -q                       # 102 tests: unit on temp lakes + integration on the real lake
```
Add instruments by editing `catalog/universes/*.yaml`; add a source or table with `/dh:ingest` (spec + `sources.yaml` + `dh skills generate` + test).
Rules for contributors and agents: [AGENTS.md](AGENTS.md).

## Repository layout
```
catalog/            columns.yaml (dictionary), tables/*.yaml (specs), sources.yaml (trust, terms), universes/*.yaml, watchlist.yaml
skills/             the agent skills (SKILL.md canonical; data skills add scripts/ and references/)
src/data_harness/   store, catalog, pit (as-of joins), validate, refresh, updater + progress (dh update), sources/*, api, explore, tui, webstack, snapshot, install, cli,
                    pdf_preprocess (dh pdf-prep / pdf-check: needs pdftoppm, tesseract + osd, anymd)
web/                Next.js dashboard (started by `dh web`)  Dockerfile, docker-compose.yml, docker-entrypoint.sh
docs/TUI.md         the terminal UI (`dh tui`)        docs/UPDATING.md   updating the data (CLI, dashboard, TUI)
snapshot/           the data, compressed and chunked           docs/   COVERAGE, DATA_QUALITY_LOG, SNAPSHOT, DASHBOARD, USING_FROM_PROJECTS
tests/              pytest
```
