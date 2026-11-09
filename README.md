# data-harness

One uniform, validated, multi-market data lake - exposed as **agent skills** (`/dh:manager`, `/dh:<skill>`), a `dh` command and a Python package.
Prices, **commodities (oil, gas, gold, metals, agriculture)**, macro, fundamentals, flows and text for ~20 equity markets, ~190 countries and crypto.
Projects consume it ([docs/USING_FROM_PROJECTS.md](docs/USING_FROM_PROJECTS.md)); they never download, reshape or document data themselves.

## Install
```bash
git clone https://github.com/EquitySI/data-harness && cd data-harness
make install            # dh command + skills in every detected agent harness + the data snapshot of this repository unpacked into ~/.cache/equitysi-dh
make install SKIP_DATA=1            # without data; later: dh restore (unpack the snapshot) or dh update (download)
make install AGENT=claude,codex     # only some harnesses (dh agents lists 55)
# Claude Code only, without make:  /plugin marketplace add EquitySI/data-harness  then  /plugin install dh@dh-skills
make update             # latest data, incremental (after install: minutes, not hours)
make snapshot           # pack the current lake into snapshot/ (gzip chunks < 90 MB + checksums): commit it, make install unpacks it        make uninstall    # remove everything (also: dh uninstall)
make up                 # web dashboard + CLI in Docker: http://localhost:3200 (reads the lake in ~/.cache/equitysi-dh)   make down
```
No environment setup: the data path is fixed. Variables exist only for sources that need an account (`DH_FRED_API_KEY`, optional).

## Use
| agent | entry | other skills |
|---|---|---|
| Claude Code | `/dh:manager` | `/dh:<skill>` |
| Codex | `$dh:manager` | `$dh:<skill>` |
| oh-my-pi | `/skill:manager` | `/skill:<skill>` |
| Hermes, OpenCode, Gemini CLI, Cursor, ... | `dh` | `dh-<skill>` |

```bash
dh doctor                              # installed? data size? skills where?
dh find "brent crude"                  # tables / macro series / instruments matching all words
dh describe free_float                 # grain, time semantics, caveats
dh get future_ohlcv_1d --symbols CL=F,GC=F,NG=F --start 2024-01-01 --out oil_gold_gas.csv
dh sql "select market, count(distinct symbol) from equity_ohlcv_1d group by 1 order by 2 desc"
dh update --skill commodities          # download the latest data of one skill
```
```python
import data_harness as dh
px = dh.load("equity_ohlcv_1d", market=["us", "jp"], symbols=["AAPL", "7203.T"], start="2020-01-01")
ff = dh.free_float_asof(panel, dh.load("free_float", market="vn"), index="VN30")      # joins on effective_date, resolves membership
fa = dh.fundamentals_asof(panel, dh.load("fundamental_facts", market="us"), concepts=["NetIncomeLoss"], duration="quarter")
```

## Explore it: terminal and web
```bash
dh                          # overview: size, coverage, source trust, stale tables
dh watch                    # oil, gas, gold, indices, FX, crypto: last level and 1d / 1w / 1m / ytd / 1y
dh markets                  # coverage by country        dh instruments "toyota"      dh macro "unemployment" --market us
dh plot CL=F --start 2025-01-01      # chart in the terminal       dh plot --series global.commodity.crude_oil_brent
dh api overview             # the same data as JSON        dh serve    # ... over HTTP on localhost
```
The **dashboard** (`web/`, Next.js) is a client of that CLI/API: *Overview* (headline prices with sparklines), *Explore* (any instrument; add
more to compare: rebased overlay, return correlation, lead-lag), *Relations* (correlation map of a basket and lead-lag candidates, with the time-zone caveat), *Markets* (coverage per country), *Commodities* (futures, World Bank benchmarks
since 1960, CFTC positioning), *Macro*, *Catalog* (every table: columns, key, time semantics, caveats, sources, preview rows), *SQL* (read-only DuckDB),
*Skills*, *Sources* (trust tier, terms, cadence) and *Quality* (validation and freshness). `make up` (Docker) or `make web` (from source).

## Skills
| skill | for |
|---|---|
| `dh` | start here: what exists, rules, where things are |
| `catalog` `load` `conventions` `point-in-time` `panel` `validate` `ingest` | find, read, understand, avoid look-ahead, build panels, check quality, add data |
| `equities` `indices-etf-factors` `commodities` `fx-crypto` `macro` `fundamentals` `vietnam-market` `events-text` | **data skills**: each has `scripts/update.py` (download), `scripts/retrieve.py`, `references/tables.md` (every column), `references/sources.md` (origin, terms, credentials) |

## What is in it (live numbers: [docs/COVERAGE.md](docs/COVERAGE.md))
| domain | tables |
|---|---|
| prices | stocks of ~25 markets (whole-exchange lists for US, JP, TW, AU, KR, CN-SZ + ~35 index lists), ~100 indices (incl. the S&P GSCI commodity index), ~170 ETFs (incl. commodity and miners), 49 FX pairs, ~40 futures (oil, gas, gold, metals, grains, softs, livestock, rates, equity index), crypto (Yahoo + Binance top-100), dividends and splits, Fama-French factors (5 regions) |
| commodities | futures, 71 World Bank monthly benchmark prices since 1960 (crude oil, coal, natural gas, LNG, gold, silver, copper, ...), CFTC positioning of ~330 commodity contracts |
| macro | thousands of series for ~190 countries (BIS, World Bank, OECD, ECB, Eurostat, BLS, NY Fed, BoC, BoE), US Treasury nominal + real curves, Fed decisions and text |
| fundamentals | SEC XBRL statements with filing times (every US-listed company), VNDirect statements + ratios (VN) with publication timestamps, Yahoo valuation snapshots |
| reference | instrument master, classification (GICS / ICB), index constituents |
| structure / flows / events / text | free float (point-in-time), ownership and network, foreign flow, order imbalance, CFTC positioning, perpetual funding, capital events, SEC 8-K, Fed communications, public posts |

## The format in four lines
1. One table per concept, many markets inside (`market` = lowercase ISO-3166 alpha-2, or `global` / `crypto` / `eu`).
2. One dictionary: a column name has one type and one meaning everywhere (`catalog/columns.yaml`).
3. Four time words: `date` (about), `effective_date` (applies from), `available_at` (public from, UTC), `snapshot_date`.
4. Dimensions are tables (`instruments`, `classification`, `index_membership`), not repeated columns.

Real data only (no synthetic rows, no interpolation) - point-in-time by construction - every caveat next to the data (`dh describe`).
Every source has a **trust tier**: *official* (statistical offices, central banks, exchanges, regulators), *institutional*, *aggregator* (vendor prices; cross-check before money decisions), *community* (reference only) - see the dashboard's Sources page or `catalog/sources.yaml`.

## Maintain
```bash
dh update && dh validate && dh stats && dh coverage --write && dh skills generate
uv run pytest -q
```
Add instruments by editing `catalog/universes/*.yaml`; add a source with `/dh:ingest`. Quality history: [docs/DATA_QUALITY_LOG.md](docs/DATA_QUALITY_LOG.md).
