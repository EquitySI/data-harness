# data-harness

One uniform, validated, multi-market **data layer**: acquisition, normalisation, documentation and validation of prices, commodities, macro,
fundamentals, flows and text. Consumers only read it - through **one agent skill** (`/dh:data-harness`), the **`dh` command**, a **Python package**,
plain **Parquet** and a **web dashboard**. **51 tables, 180 million rows, 2.2 GB of Parquet, data to 2026-12-17**, shipped in the repository (`snapshot/`).

```
data-harness  (data: acquire, normalise, document, validate)   ->   hypo-harness  (research: hypotheses, studies, models)   ->   decisions
      \_ skill data-harness   dh CLI + warm daemon   Python   Parquet   dashboard + JSON API  _/   read-only for every consumer
```
Real data only, point-in-time by construction, every caveat next to the data (`dh describe`). Research code does not live here: studies and models belong to
the consuming project ([docs/USING_FROM_PROJECTS.md](docs/USING_FROM_PROJECTS.md)).

## Quick start
```bash
git clone https://github.com/EquitySI/data-harness && cd data-harness
make install        # needs uv: the dh command, the data-harness skill in every agent harness you have, data unpacked from snapshot/ into ~/.cache/equitysi-dh (re-running is safe)
dh                  # what is in the lake and how fresh        dh update   # snapshot -> today, incremental
```
Nothing to configure: the data path is fixed. Variables exist only for sources with an account (`DH_FRED_API_KEY`, `DH_SEC_CONTACT`), for `dh web` (`DH_HOST`, `DH_PORT`, `DH_READONLY`) and for the daemon (`DH_NO_DAEMON`, `DH_DAEMON_IDLE_SECS`).

## Use it
| how | start |
|---|---|
| **agent** | Claude Code `/dh:data-harness` - Codex `$dh:data-harness` - oh-my-pi `/skill:data-harness` - Hermes, OpenCode, Gemini CLI, Cursor ... `data-harness`: one skill, `references/` per topic and domain, `scripts/` ([docs/SKILLS.md](docs/SKILLS.md)) |
| **terminal** | `dh find "brent crude"`, `dh describe free_float`, `dh get future_ohlcv_1d --symbols CL=F --start 2024-01-01 --out wti.csv`, `dh sql "select ..."`, `dh plot CL=F`, `dh tui` |
| **Python** | `import data_harness as dh; dh.load("equity_ohlcv_1d", market=["us","jp"], symbols=["AAPL"], start="2020-01-01")`, `dh.fundamentals_asof(...)`, `dh.sql(...)` |
| **Parquet** | DuckDB / Polars over `~/.cache/equitysi-dh/data/<domain>/<table>/**/*.parquet` (hive partitioned, see `skills/data-harness/references/loading-and-panels.md`) |
| **browser** | `dh web` -> http://localhost:9876 (needs node >= 22); `make up` = Docker; `make up-traefik` = http://dh.equitysi.local, host overridable: `DH_TRAEFIK_HOST=dh.example.local make up-traefik` ([docs/DASHBOARD.md](docs/DASHBOARD.md)) |

**Fast CLI.** `dh` imports only the standard library until a command needs data (`dh --help` 0.6-2.1 s -> ~0.07 s). The read commands (`list describe find sample get profile sql watch markets instruments macro api doctor stats`)
go to a warm local daemon that starts itself after the first one and exits after 30 idle minutes: `dh list` 0.6-2.5 s -> ~0.05 s. `DH_NO_DAEMON=1` runs everything in-process; any failure falls back to that. Design and measurements: [docs/CLI_AND_DAEMON.md](docs/CLI_AND_DAEMON.md).

| make | does |
|---|---|
| `install [SKIP_DATA=1] [AGENT=claude,codex\|ALL=1]` / `uninstall` | command + skill + data / remove everything |
| `update` / `snapshot` / `restore` | newest data (incremental) / pack the lake into `snapshot/` / unpack it ([docs/UPDATING.md](docs/UPDATING.md), [docs/SNAPSHOT.md](docs/SNAPSHOT.md)) |
| `web` / `tui` / `up` / `down` / `up-traefik` / `down-traefik` / `daemon` | dashboard, terminal UI ([docs/TUI.md](docs/TUI.md)), Docker, Docker behind Traefik, warm daemon |
| `status` / `test` / `validate` / `generate` | doctor / pytest / quality gate / regenerate the skill's references and scripts |

## The 51 datasets
Per table: grain, every column (type, unit, nullable, meaning), the point-in-time / look-ahead block, caveats and sources are in `dh describe <table>` and in
`skills/data-harness/references/domains/<group>.md` (the group is named after each table below); live row counts in [docs/COVERAGE.md](docs/COVERAGE.md).

### prices (9)
- `equity_ohlcv_1d` - daily OHLCV of 50,000+ stocks, whole exchanges (official lists for US, JP, TW, AU, KR, CN-SZ; Yahoo screener elsewhere); 42 markets, 146M rows. *skill* `equities`
- `index_ohlcv_1d` - ~100 equity, volatility and rate indices (incl. S&P GSCI); 37 markets. `indices-etf-factors`
- `etf_ohlcv_1d` - ~170 ETFs incl. commodity and miners; us, tw, vn. `indices-etf-factors`
- `index_valuation_1d` - index P/E, P/B and yield multiples; vn. `indices-etf-factors`
- `factor_returns_1d` - Fama-French factors from the Kenneth French library; us, developed, europe, japan, asia-pacific ex-Japan. `indices-etf-factors`
- `future_ohlcv_1d` - ~40 continuous futures: oil, gas, gold, metals, grains, softs, livestock, rates, equity indices; global, us, eu, vn. `commodities`
- `fx_ohlcv_1d` - 49 FX pairs; global. `fx-crypto`
- `crypto_ohlcv_1d` - crypto daily OHLCV (Yahoo + Binance top-100); crypto. `fx-crypto`
- `corporate_actions` - dividends and stock splits; 41 markets. `equities`

### macro (5)
- `macro_series` - 5,178 long-format series for ~190 countries (BIS, World Bank incl. 71 monthly commodity benchmarks since 1960, OECD, ECB, Eurostat, BLS, central banks, FRED); 221 partitions. `macro`
- `macro_series_meta` - dictionary of those series: title, unit, frequency, topic, source. `macro`
- `yield_curve_1d` - government nominal and real yield curves; us, eu, gb, jp, ca. `macro`
- `macro_release_calendar` - official release calendar with vintages; us, eu. `macro`
- `commodity_fundamentals` - physical supply, demand and inventories (EIA and similar); us. `commodities`

### fundamentals (4)
- `fundamental_facts` - financial statements in long form with filing times, 19M facts: every US-listed company from SEC XBRL, plus cn, de, gb, hk, jp. `fundamentals`
- `fundamental_concepts` - concept dictionary for the facts (taxonomy, unit, statement). `fundamentals`
- `fundamental_ratios` - vendor-computed ratios with publication timestamps; vn (VNDirect). `fundamentals`
- `fundamental_snapshot` - current valuation and quality snapshot (Yahoo); 13 markets. `fundamentals`

### reference (7)
- `instruments` - the instrument master: 53,000 symbols across stocks, indices, ETFs, FX, futures, crypto. `instruments`
- `classification` - multi-level sector classification (GICS / ICB / official schemes); 25 markets. `market-structure`
- `classification_nodes` - the taxonomy nodes behind `classification`. `equities`
- `index_membership` - index constituent snapshots; 33 markets. `market-structure`
- `index_weights` - constituents with weights (TOPIX, Nikkei 225, CSI 300/500/1000, S&P 500/400/600, Dow ...); cn, jp, kr, us. `market-structure`
- `index_rebalance_events` - point-in-time index additions and deletions; us, vn. `market-structure`
- `delisting_events` - delisting notices and events; jp, us, vn. `equities`

### structure (7)
- `share_structure` - shares outstanding, free float and foreign holdings snapshots; 21 markets. `market-structure`
- `institutional_holdings` - SEC 13F-HR and ETF daily holdings; us. `market-structure`
- `free_float` - index free-float and capping factors, point-in-time; vn. `vietnam-market`
- `ownership_holders` - major shareholders over time; vn. `vietnam-market`
- `ownership_subsidiaries` - subsidiaries, associates, affiliates, auditors; vn. `vietnam-market`
- `ownership_network_edges` / `ownership_network_nodes` - derived corporate ownership graph; vn. `vietnam-market`

### flows (9)
- `foreign_flow_1d` - foreign investor trading flow; vn. `vietnam-market`
- `order_flow_1d` - order-book supply and demand statistics; vn. `vietnam-market`
- `investor_flow_1d` - institutional and cross-border investor flows; hk, tw. `equities`
- `short_interest` - short-sale volume and reportable short positions; hk, tw, us. `equities`
- `options_summary_1d` - implied-volatility term structure and put-call ratios; us, vn, crypto. `indices-etf-factors`
- `positioning_1w` - CFTC Traders-in-Financial-Futures positioning; us. `commodities`
- `commodity_positioning_1w` - CFTC disaggregated positioning of ~330 commodity contracts; us. `commodities`
- `crypto_derivatives_1d` - perpetual and futures open interest, basis, positioning; crypto. `fx-crypto`
- `crypto_funding_8h` - Binance USD-M perpetual funding rates; crypto. `fx-crypto`

### events (6)
- `earnings_events` - earnings release events, point-in-time; cn, jp, us, vn. `events-text`
- `insider_trades` - SEC Form 4 insider disclosures; us. `events-text`
- `filings` - regulatory filings index (SEC 8-K); us. `events-text`
- `capital_events` - rights, bonus shares, issuance, charter capital; vn. `vietnam-market`
- `policy_rate_decisions` - central-bank policy rate decisions; cn, eu, gb, jp, us. `macro`
- `central_bank_comms` - central-bank communications, full text; eu, gb, jp, us, vn. `events-text`

### text (4)
- `filing_documents` - extracted sections of regulatory filings, full text; us. `events-text`
- `news_articles` - official exchange, regulator and central-bank news (BoE, BoJ, CFTC, ECB, HKEX, JPX ...). `events-text`
- `research_reports` - public institutional macro and market research PDFs (BIS, BoE, BoJ, ECB, Fed, World Bank). `events-text`
- `text_posts` - public posts from Hacker News, Mastodon, Stack Exchange, Truth Social. `events-text`

## Rules of the format
One table per concept, many markets inside (`market` = lowercase ISO-3166 alpha-2, or `global` / `crypto` / `eu`); one dictionary (`catalog/columns.yaml`); four time words (`date`, `effective_date`, `available_at`, `snapshot_date`) - join slow facts on
`effective_date` / `available_at`, never on a scrape time (`skills/data-harness/references/point-in-time.md`: rules and a look-ahead matrix of every table); dimensions are tables. Every source has a **trust tier** (official, institutional, aggregator, community; `catalog/sources.yaml`):
prices are vendor data (Yahoo), index constituents are current members, so cross-check before money decisions. Known limits: [docs/DATA_QUALITY_LOG.md](docs/DATA_QUALITY_LOG.md).

## Documentation
| topic | where |
|---|---|
| the data-harness skill (references, scripts), how each harness calls it, the PDF Tesseract -> anymd -> Vision loop | [docs/SKILLS.md](docs/SKILLS.md) |
| every CLI command, lazy imports, `dh daemon`, `DH_NO_DAEMON`, measured timings | [docs/CLI_AND_DAEMON.md](docs/CLI_AND_DAEMON.md) |
| dashboard, JSON API, Docker, Traefik (`dh.equitysi.local`) | [docs/DASHBOARD.md](docs/DASHBOARD.md) |
| consuming from other projects (hypo-harness, Python, CLI, Parquet) | [docs/USING_FROM_PROJECTS.md](docs/USING_FROM_PROJECTS.md) |
| updating the data, terminal UI, snapshot in git | [docs/UPDATING.md](docs/UPDATING.md), [docs/TUI.md](docs/TUI.md), [docs/SNAPSHOT.md](docs/SNAPSHOT.md) |
| coverage per table, what was wrong and repaired | [docs/COVERAGE.md](docs/COVERAGE.md), [docs/DATA_QUALITY_LOG.md](docs/DATA_QUALITY_LOG.md) |
| rules for contributors and agents | [AGENTS.md](AGENTS.md) |

## Maintain and extend
```bash
dh update && dh validate && dh stats && dh coverage --write && dh skills generate && uv run pytest -q
```
Add instruments in `catalog/universes/*.yaml`; add a source or table per `skills/data-harness/references/ingest-and-extract.md` (spec + `sources.yaml` + `dh skills generate` + test). Layout: `catalog/` (specs, sources), `skills/`, `src/data_harness/`, `web/`, `snapshot/`, `docs/`, `tests/`.
