# dth

One uniform, validated, multi-market **data layer**: acquisition, normalisation, documentation and validation of prices, commodities, macro,
fundamentals, flows and text. Consumers only read it - through **one agent skill** (`/dth:dth`), the **`dth` command**, a **Python package**,
plain **Parquet** and a **web dashboard**. **51 tables, 180 million rows, 2.2 GB of Parquet, data to 2026-12-17**, shipped in the repository (`snapshot/`).

```
dth  (data: acquire, normalise, document, validate)   ->   hypo-harness  (research: hypotheses, studies, models)   ->   decisions
      \_ skill dth   dth CLI + warm daemon   Python   Parquet   dashboard + JSON API  _/   read-only for every consumer
```
Real data only, point-in-time by construction, every caveat next to the data (`dth describe`). Research code does not live here: studies and models belong to
the consuming project ([docs/USING_FROM_PROJECTS.md](docs/USING_FROM_PROJECTS.md)).

## Quick start
```bash
git clone https://github.com/lazyquant-org/dth && cd dth
make install        # needs uv: the dth command, the dth skill in every agent harness you have, data unpacked from snapshot/ into ~/.lazyquant/dth (re-running is safe, and goes on after a stop)
dth                  # what is in the lake and how fresh        dth update   # snapshot -> today, incremental
```
[INSTALL.md](INSTALL.md) has every step, the upgrade, the removal and a text to give to your coding agent. Nothing to configure. Variables exist only for sources with an account (`DTH_FRED_API_KEY`, `DTH_SEC_CONTACT`, and `DTH_KEY_*` for one that you add), for `dth web` (`DTH_HOST`, `DTH_PORT`, `DTH_READONLY`) for the daemon (`DTH_NO_DAEMON`, `DTH_DAEMON_IDLE_SECS`) and for the database of the register (`DATABASE_*`, `POSTGRES_*`); [.env.example](.env.example) lists them.

**The old name.** This project was called data-harness. The command `dh`, `import data_harness` (with its submodules) and the `DH_*` variables still work and give the same result; a `DTH_*` variable wins over its
`DH_*` twin. A data lake in `~/.cache/equitysi-dh` is used where it is; without one the data goes to `~/.lazyquant/dth` (`dth doctor` prints the folder). `dth install` replaces the skill and the plugin of the old name.

## Use it
| how | start |
|---|---|
| **agent** | Claude Code `/dth:dth` - Codex `$dth:dth` - oh-my-pi `/skill:dth` - Hermes, OpenCode, Gemini CLI, Cursor ... `dth`: one skill, `references/` per topic and domain, `scripts/` ([docs/SKILLS.md](docs/SKILLS.md)) |
| **terminal** | `dth find "brent crude"`, `dth describe free_float`, `dth get future_ohlcv_1d --symbols CL=F --start 2024-01-01 --out wti.csv`, `dth sql "select ..."`, `dth plot CL=F`, `dth tui` |
| **Python** | `import dth; dth.load("equity_ohlcv_1d", market=["us","jp"], symbols=["AAPL"], start="2020-01-01")`, `dth.fundamentals_asof(...)`, `dth.sql(...)` |
| **Parquet** | DuckDB / Polars over `~/.lazyquant/dth/data/<domain>/<table>/**/*.parquet` (hive partitioned, see `skills/dth/references/loading-and-panels.md`) |
| **browser** | `dth web` -> http://localhost:9876, on this computer only (needs node >= 22); `make up` = Docker; `make up-traefik` = http://dth.equitysi.local, host overridable: `DTH_TRAEFIK_HOST=dth.example.local make up-traefik` ([docs/DASHBOARD.md](docs/DASHBOARD.md)) |

**Fast CLI.** `dth` imports only the standard library until a command needs data (`dth --help` 0.6-2.1 s -> ~0.07 s). The read commands (`list describe find sample get profile sql watch markets instruments macro api stats`)
go to a warm local daemon that starts itself after the first one and exits after 30 idle minutes: `dth list` 0.6-2.5 s -> ~0.05 s. `DTH_NO_DAEMON=1` runs everything in-process; any failure falls back to that. Design and measurements: [docs/CLI_AND_DAEMON.md](docs/CLI_AND_DAEMON.md).

| make | does |
|---|---|
| `install [SKIP_DATA=1] [AGENT=claude,codex\|ALL=1]` / `uninstall` | command + skill + data / remove everything |
| `update` / `snapshot` / `restore` | newest data (incremental) / pack the lake into `snapshot/` / unpack it ([docs/UPDATING.md](docs/UPDATING.md), [docs/SNAPSHOT.md](docs/SNAPSHOT.md)) |
| `web` / `tui` / `up` / `down` / `up-traefik` / `down-traefik` / `daemon` | dashboard, terminal UI ([docs/TUI.md](docs/TUI.md)), Docker, Docker behind Traefik, warm daemon |
| `status` / `test` / `validate` / `generate` | doctor / pytest / quality gate / regenerate the skill's references and scripts |

## The 51 datasets
Per table: grain, every column (type, unit, nullable, meaning), the point-in-time / look-ahead block, caveats and sources are in `dth describe <table>` and in
`skills/dth/references/domains/<group>.md` (the group is named after each table below); live row counts in [docs/COVERAGE.md](docs/COVERAGE.md).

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
`effective_date` / `available_at`, never on a scrape time (`skills/dth/references/point-in-time.md`: rules and a look-ahead matrix of every table); dimensions are tables. Every source has a **trust tier** (official, institutional, aggregator, community; `catalog/sources.yaml`):
prices are vendor data (Yahoo), index constituents are current members, so cross-check before money decisions. Known limits: [docs/DATA_QUALITY_LOG.md](docs/DATA_QUALITY_LOG.md).

## Documentation
| topic | where |
|---|---|
| the dth skill (references, scripts), how each harness calls it, the PDF Tesseract -> anymd -> Vision loop | [docs/SKILLS.md](docs/SKILLS.md) |
| every CLI command, lazy imports, `dth daemon`, `DTH_NO_DAEMON`, measured timings | [docs/CLI_AND_DAEMON.md](docs/CLI_AND_DAEMON.md) |
| dashboard, JSON API, Docker, Traefik (`dth.equitysi.local`) | [docs/DASHBOARD.md](docs/DASHBOARD.md) |
| consuming from other projects (hypo-harness, Python, CLI, Parquet) | [docs/USING_FROM_PROJECTS.md](docs/USING_FROM_PROJECTS.md) |
| updating the data, terminal UI, snapshot in git | [docs/UPDATING.md](docs/UPDATING.md), [docs/TUI.md](docs/TUI.md), [docs/SNAPSHOT.md](docs/SNAPSHOT.md) |
| adding open data that dth does not have (`dth source`) | [docs/SOURCES.md](docs/SOURCES.md) |
| up to which day the data is covered (`dth dates`), SQLite or PostgreSQL for that register | [docs/REGISTER.md](docs/REGISTER.md) |
| coverage per table, what was wrong and repaired | [docs/COVERAGE.md](docs/COVERAGE.md), [docs/DATA_QUALITY_LOG.md](docs/DATA_QUALITY_LOG.md) |
| install, check, upgrade, remove | [INSTALL.md](INSTALL.md) |
| rules for contributors and agents, and the skills for work on this repository | [AGENTS.md](AGENTS.md), `.agents/skills/` |

## Maintain and extend
```bash
dth update && dth validate && dth stats && dth coverage --write && dth skills generate && uv run pytest -q
```
Data for your own lake: `dth source add` ([docs/SOURCES.md](docs/SOURCES.md)). For everybody: add instruments in `catalog/universes/*.yaml`; add a source or table per [dth-coding](.agents/skills/dth-coding/SKILL.md) (spec + `sources.yaml` + `dth skills generate` + test). Layout: `catalog/` (specs, sources), `skills/`, `src/dth/`, `web/`, `snapshot/`, `docs/`, `tests/`.
