# Skills

data-harness is used by agents through **19 skills** in `skills/<name>/SKILL.md`. Everything an agent needs is in them; **`manager`** is the entry point (it checks the lake, routes to the skill that owns the data or the method, keeps the rules in force).
`make install` / `dh install` copies them into every agent harness it finds; `dh skills generate` rebuilds the generated parts from the catalog (`dh skills list` prints the names).

## Calling a skill from each harness
| harness | entry | another skill | how it is installed |
|---|---|---|---|
| Claude Code | `/dh:manager` | `/dh:<skill>` | plugin `dh@dh-skills` (marketplace `dh-skills` = this repository) |
| Codex | `$dh:manager` | `$dh:<skill>` | plugin `dh@dh-skills` |
| oh-my-pi (omp) | `/skill:manager` | `/skill:<skill>` | plugin `dh@dh-skills` |
| Hermes, OpenCode, Gemini CLI, Cursor, Amp, Windsurf, Goose ... (any skills directory, 55 harnesses: `dh agents`) | `dh-manager` | `dh-<skill>` | directories `dh-<skill>/` copied into the harness's skills directory (each carries a `.dh-install` marker; uninstall removes only those) |

Without `make`: Claude Code `/plugin marketplace add EquitySI/data-harness`, then `/plugin install dh@dh-skills`.
`dh install` is **idempotent**: run it again and it exits 0 - a marketplace or plugin that is already registered is reported ("already registered / installed") and left alone, skill directories are replaced in place, skills that no longer exist are pruned.
`dh install --agent claude,codex | --detected | --all | --skill NAME | --no-data | --no-plugin | --dry-run`; `dh uninstall [--yes] [--keep-data]` removes them again.

## The 19 skills
### Core (10): method, no data of their own
| skill | use it to |
|---|---|
| `manager` | **start here**: what exists, the five format rules, routing table, hard rules for agents, fast terminal tour (`dh watch`, `dh find`, `dh api`, `dh web`, `dh tui`, the warm daemon) |
| `catalog` | find out what exists: list tables, describe columns / keys / caveats, search tables, macro series, instruments, sectors; coverage and freshness |
| `load` | load and query: Polars, `dh get` / `dh sql`, DuckDB, plain Parquet globs, JavaScript; projection and predicate pushdown, big tables |
| `conventions` | the format specification: layout, partitions, keys, column names, dtypes, units, time words, symbol and market codes, null policy |
| `point-in-time` | look-ahead-safe joins: `available_at` / `effective_date` rules per table, `asof_join`, `free_float_asof`, `fundamentals_asof`, the list of silent leaks |
| `panel` | model-ready (symbol x date) panels: universes with liquidity and survivorship filters, labels, PIT features, calendars, embargoed splits |
| `validate` | `dh validate`: schema, keys, ranges, business checks, foreign keys, freshness; the data-quality problems already found and fixed |
| `ingest` | add or refresh data: `dh update`, new tickers / markets by YAML, a new source module + table spec, the validated writer, keeping the catalog true |
| `extract` | HTML / PDF / XLSX to normalized rows: `catalog/normalization.yaml`, raw artifact cache, provenance columns, `dh ingest-staged` gate |
| `pdf-understand` | read a PDF exactly: the Tesseract -> anymd -> Vision loop below |

### Data (9): each downloads, retrieves and explains its tables
Every data skill has `scripts/update.py` (download: calls `dh update --skill <name>`), `scripts/retrieve.py` (export rows: calls `dh get`), `references/tables.md` (grain, every column with type / unit / meaning, time semantics, caveats, checks) and `references/sources.md` (origin, terms, cadence, trust tier, credentials).
These and the generated block of `SKILL.md` come from the catalog (`dh skills generate`, tested to have no diff); only the hand-written text of `SKILL.md` is edited by hand.

| skill | tables |
|---|---|
| `equities` | `equity_ohlcv_1d` `corporate_actions` `classification_nodes` `delisting_events` `investor_flow_1d` `short_interest`: stocks of every market, currencies and minor units, survivorship, universes |
| `indices-etf-factors` | `index_ohlcv_1d` `etf_ohlcv_1d` `index_valuation_1d` `factor_returns_1d` `options_summary_1d`: benchmarks, volatility and rate indices, ETFs, Fama-French |
| `market-structure` | `index_weights` `index_membership` `index_rebalance_events` `share_structure` `classification` `institutional_holdings`: constituents, weights, free float, foreign ownership, official sectors (vn cn us eu kr jp sg hk tw) |
| `commodities` | `future_ohlcv_1d` `commodity_fundamentals` `positioning_1w` `commodity_positioning_1w`: oil, gas, gold, metals, agriculture; futures, World Bank benchmarks, ETFs, CFTC positioning |
| `fx-crypto` | `fx_ohlcv_1d` `crypto_ohlcv_1d` `crypto_funding_8h` `crypto_derivatives_1d` |
| `macro` | `macro_series` `macro_series_meta` `yield_curve_1d` `macro_release_calendar` `policy_rate_decisions`: ~190 countries, central banks |
| `fundamentals` | `fundamental_facts` `fundamental_concepts` `fundamental_ratios` `fundamental_snapshot`: statements, ratios, TTM metrics, screens |
| `vietnam-market` | `free_float` `foreign_flow_1d` `order_flow_1d` `ownership_*` `capital_events`: units (thousand VND), exchanges, VN30 baskets, foreign room |
| `events-text` | `earnings_events` `insider_trades` `filings` `central_bank_comms` `filing_documents` `news_articles` `research_reports` `text_posts`: timestamps, event-study alignment, leakage |

(`instruments`, the instrument master, belongs to `catalog` / `manager`.)

## Rules every skill keeps
Real data only (gaps are `null`); one format (`catalog/columns.yaml`, `dh validate` clean before and after any change); point-in-time (join slow facts on `effective_date` / `available_at`); no hand edits of the lake (change data through a source module + `dh update`);
document what you learn (table spec `caveats`); say how far to trust a source (`trust` tier in `catalog/sources.yaml`); research code does not live in this repository. Full text: [AGENTS.md](../AGENTS.md).

## PDF: Tesseract -> anymd -> Vision loop (`pdf-understand`)
A PDF is read in this order, for every table that goes into the lake - skipping a step is how sideways scans become garbage text and `(56.7)` becomes `56.7`.

| step | what | tool |
|---|---|---|
| 1 | **Rotate + DPI**: render every page at 300 DPI; Tesseract OSD finds 0 / 90 / 180 / 270; pages are turned upright | `dh pdf-prep FILE.pdf` |
| 2 | **Markdown**: `anymd upright.pdf --ocr auto --images refs` (local, OCR through Tesseract) -> `upright.md`, `markdown_records.jsonl` (one record per cell: `{page, row, column, value}`) | `dh pdf-prep` |
| 3 | **Vision**: a strong vision model reads the upright `page-NNNN.png` files and writes the same records; a cell it cannot read is `null`, never a guess | the agent |
| 4 | **Correction loop**: compare values, signs, units, dates and table structure; re-read mismatched pages at 400 DPI; at most 3 rounds; still different -> `null` with the page cited | `dh pdf-check`, `cross_check_loop()` |
| 5 | **Normalize** to the column's canonical unit | `/dh:extract` |
| 6 | **Stage + validate**: `dh ingest-staged TABLE rows.jsonl --raw-unit .. --tz ..`, then `dh validate TABLE` | `dh ingest-staged` |

```bash
dh pdf-prep report.pdf --pages 1-12,40 --retry 3,5 --retry-dpi 400      # steps 1-2 (+ retry renders)
dh pdf-check work/markdown_records.jsonl vision.jsonl --key page,row,column --tolerance value=0.05   # step 4: exit 0 = match, 1 = discrepancies with page citations
```
Needs `pdftoppm` (poppler-utils), `tesseract` with `osd`, `anymd` (`PATH` or `~/.bun/bin/anymd`); `qpdf` is optional. The loop ends when both readings agree, never by choosing the preferred one; rows carry `extraction_method: agent_pdf`, `doc_hash`, `raw_unit` / `unit_multiplier`.
The page images go only to the vision model the user's harness already uses. These commands run in-process, never through the daemon ([CLI_AND_DAEMON.md](CLI_AND_DAEMON.md)). Details: `skills/pdf-understand/SKILL.md`, `skills/extract/SKILL.md`.
