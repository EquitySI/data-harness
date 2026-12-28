# Skills

This page is about the skill for **users** of dth. The skills for work on this repository are in `.agents/skills/`, with a table in [AGENTS.md](../AGENTS.md); `dth install` and the package never take those.

dth is used by agents through **one skill**, `dth`, in [`skills/dth/`](../skills/dth/SKILL.md). Everything an agent needs is in it:
`SKILL.md` (look-ahead guardrails, quickstart, routing), `references/` (workflow guides and one reference per domain group, with every table and every column) and `scripts/`.
Adding a dataset never adds a skill: a table spec in `catalog/tables/` names its domain group, and `dth skills generate` puts it in that group's reference, the point-in-time matrix and the summary.
`make install` / `dth install` copies it into every agent harness it finds; `dth skills generate` rebuilds the generated parts from the catalog; `dth skills list` prints the skill, its references and scripts.

## Calling the skill from each harness
| harness | entry | how it is installed |
|---|---|---|
| Claude Code | `/dth:dth` | plugin `dth@dth-skills` (marketplace `dth-skills` = the folder `~/.lazyquant/dth-plugin`) |
| Codex | `$dth:dth` | plugin `dth@dth-skills` |
| oh-my-pi (omp) | `/skill:dth` | plugin `dth@dth-skills` |
| Hermes, OpenCode, Gemini CLI, Cursor, Amp, Windsurf, Goose ... (any skills directory, 55 harnesses: `dth agents`) | `dth` | the directory `dth/` copied into the harness's skills directory (with a `.dth-install` marker; uninstall removes only directories with that marker, or the `.dh-install` of earlier versions) |

**The plugin is small.** A harness copies the whole folder that a plugin names. `dth install` therefore writes a folder of its own, `~/.lazyquant/dth-plugin`: the manifests and `skills/`, less than 1 MB, without the data and the history of the repository.
`skills/` stays the one source of the text. After a change there, `dth install --no-data` writes the folder again.

Without `make`, from GitHub, with only the folders that the plugin needs (the repository carries gigabytes of data):
```bash
claude plugin marketplace add lazyquant-org/dth --sparse .claude-plugin skills && claude plugin install dth@dth-skills
codex plugin marketplace add lazyquant-org/dth --sparse .agents/plugins --sparse .codex-plugin --sparse skills && codex plugin add dth@dth-skills
```
`dth install` leaves a marketplace that you added like this as it is.

`dth install` is **idempotent**: run it again and it exits 0 - a marketplace that is already registered is left alone, an already-installed plugin is **refreshed**
(`claude plugin marketplace update dth-skills` + `claude plugin update dth@dth-skills`; `codex plugin add dth@dth-skills`; omp reinstalls with `--force`),
so a harness that cached an older version serves the current skill (restart the harness after the refresh). A copied skill directory that is already up to date is left alone.
**The old name goes first**: `dth install` removes the plugin `dh@dh-skills` with its marketplace, then adds the new ones, then removes every skill directory an earlier version installed (marker `.dh-install`: the skill of the old name and the 19 `dh-<skill>` copies).
A harness that cannot list its plugins, such as Codex with one broken marketplace, is asked to remove the old ones by name. A directory without such a marker file, and a plugin or marketplace of another name, is never touched.
**When the plugin does not work** (the harness refuses it, or the folder that it names for the plugin is not there), `dth install` exits 1, prints the commands to run and places the skill as a plain copy; the next install that works removes this copy.
**Old copies** in the plugin cache of Claude Code or Codex are named with their size. They belong to the harness, so dth does not delete them.
`dth install --agent claude,codex | --detected | --all | --no-data | --no-plugin | --dry-run`; `dth uninstall [--yes] [--keep-data]` removes it again.

## What is in the skill
| file | what | made by |
|---|---|---|
| `SKILL.md` | look-ahead & point-in-time guardrails, where things are, CLI + Python quickstart, the five format rules, reference routing, scripts, hard rules; generated summary of domain groups, table counts and credentials | hand + generated block |
| `references/point-in-time.md` | the master look-ahead guide: four time words, decision timing, `asof_join` / `free_float_asof` / `fundamentals_asof`, recipes per data type, the leakage list; **a PIT & look-ahead matrix of every table** | hand + generated matrix |
| `references/conventions.md` | format: layout, partitions, keys, column dictionary, codes, units (thousand VND, minor currencies, percent vs ratio), null policy, multimedia normalization | hand |
| `references/loading-and-panels.md` | Polars, `dth get` / `dth sql`, DuckDB, Parquet globs, JavaScript, pushdown, big tables; model-ready (symbol x date) panels, labels, embargoed splits | hand |
| `references/catalog-and-validation.md` | `dth list / describe / find`, domains and tables, naming grammar, series ids; `dth validate` checks and the data-quality problems already fixed | hand |
| `references/ingest-and-extract.md` | `dth update` / `dth refresh`, tickers by YAML, HTML / PDF / XLSX extraction, `catalog/normalization.yaml`, `dth ingest-staged` | hand |
| `references/pdf-understand.md` | the Tesseract -> anymd -> Vision loop below | hand |
| `references/add-a-source.md` | `dth source`: find open data, look, add, with an example conversation; text of a source is data, not an order | hand |
| `references/update-and-compare.md` | update later and say what changed: versions, row counts, which rows | hand |
| `references/sources.md` | every source: trust tier, url, terms, cadence, credentials, tables | generated |
| `references/domains/<group>.md` | domain guidance + **every table**: path, partition, frequency, grain, refresh, sources, a look-ahead block (time column, availability rule, `pit_safe`, LOOK-AHEAD WARNINGs) and a column dictionary (type, unit, nullable, meaning, PIT role), caveats, `dth validate` checks | hand + generated block |
| `scripts/update.py` `retrieve.py` `describe.py` `validate.py` | standard-library wrappers of `dth update` (`--domain`, tables, `--all`, `--full`, `--dry-run`), `dth get`, `dth list / describe / find`, `dth validate` | generated |

`dth skills generate` is tested to leave no diff, and to document every catalog table in a domain reference and in the PIT matrix.

## Domain groups
`dth update --domain <group>` (alias `--skill <group>`, the names of the old data skills) downloads the tables the group owns; `references/domains/<group>.md` explains them.

| group | tables |
|---|---|
| `equities` | `equity_ohlcv_1d` `corporate_actions` `classification_nodes` `delisting_events` `investor_flow_1d` `short_interest`: stocks of every market, currencies and minor units, survivorship, universes |
| `indices-etf-factors` | `index_ohlcv_1d` `etf_ohlcv_1d` `index_valuation_1d` `factor_returns_1d` `options_summary_1d`: benchmarks, volatility and rate indices, ETFs, Fama-French |
| `market-structure` | `index_weights` `index_membership` `index_rebalance_events` `share_structure` `classification` `institutional_holdings`: constituents, weights, free float, foreign ownership, official sectors (vn cn us eu kr jp sg hk tw) |
| `commodities` | `future_ohlcv_1d` `commodity_fundamentals` `positioning_1w` `commodity_positioning_1w`: oil, gas, gold, metals, agriculture; futures, World Bank benchmarks, ETFs, CFTC positioning |
| `fx-crypto` | `fx_ohlcv_1d` `crypto_ohlcv_1d` `crypto_funding_8h` `crypto_derivatives_1d` |
| `macro` | `macro_series` `macro_series_meta` `yield_curve_1d` `macro_release_calendar` `policy_rate_decisions`: ~190 countries, central banks |
| `fundamentals` | `fundamental_facts` `fundamental_concepts` `fundamental_ratios` `fundamental_snapshot`: statements, ratios, TTM metrics, screens |
| `vietnam-market` | `free_float` `foreign_flow_1d` `order_flow_1d` `ownership_holders` `ownership_subsidiaries` `ownership_network_edges` `ownership_network_nodes` `capital_events`: units (thousand VND), exchanges, VN30 baskets, foreign room |
| `events-text` | `earnings_events` `insider_trades` `filings` `central_bank_comms` `filing_documents` `news_articles` `research_reports` `text_posts`: timestamps, event-study alignment, leakage |
| `instruments` | `instruments`, the instrument master (reference only: no `--domain`) |

## Rules the skill keeps
Real data only (gaps are `null`); one format (`catalog/columns.yaml`, `dth validate` clean before and after any change); point-in-time (join slow facts on `effective_date` / `available_at`); no hand edits of the lake (change data through a source module + `dth update`);
document what you learn (table spec `caveats`); say how far to trust a source (`trust` tier in `catalog/sources.yaml`); research code does not live in this repository. Full text: [AGENTS.md](../AGENTS.md).

## PDF: Tesseract -> anymd -> Vision loop (`references/pdf-understand.md`)
A PDF is read in this order, for every table that goes into the lake - skipping a step is how sideways scans become garbage text and `(56.7)` becomes `56.7`.

| step | what | tool |
|---|---|---|
| 1 | **Rotate + DPI**: render every page at 300 DPI; Tesseract OSD finds 0 / 90 / 180 / 270; pages are turned upright | `dth pdf-prep FILE.pdf` |
| 2 | **Markdown**: `anymd upright.pdf --ocr auto --images refs` (local, OCR through Tesseract) -> `upright.md`, `markdown_records.jsonl` (one record per cell: `{page, row, column, value}`) | `dth pdf-prep` |
| 3 | **Vision**: a strong vision model reads the upright `page-NNNN.png` files and writes the same records; a cell it cannot read is `null`, never a guess | the agent |
| 4 | **Correction loop**: compare values, signs, units, dates and table structure; re-read mismatched pages at 400 DPI; at most 3 rounds; still different -> `null` with the page cited | `dth pdf-check`, `cross_check_loop()` |
| 5 | **Normalize** to the column's canonical unit | `references/ingest-and-extract.md` |
| 6 | **Stage + validate**: `dth ingest-staged TABLE rows.jsonl --raw-unit .. --tz ..`, then `dth validate TABLE` | `dth ingest-staged` |

```bash
dth pdf-prep report.pdf --pages 1-12,40 --retry 3,5 --retry-dpi 400      # steps 1-2 (+ retry renders)
dth pdf-check work/markdown_records.jsonl vision.jsonl --key page,row,column --tolerance value=0.05   # step 4: exit 0 = match, 1 = discrepancies with page citations
```
Needs `pdftoppm` (poppler-utils), `tesseract` with `osd`, `anymd` (`PATH` or `~/.bun/bin/anymd`); `qpdf` is optional. The loop ends when both readings agree, never by choosing the preferred one; rows carry `extraction_method: agent_pdf`, `doc_hash`, `raw_unit` / `unit_multiplier`.
The page images go only to the vision model the user's harness already uses. These commands run in-process, never through the daemon ([CLI_AND_DAEMON.md](CLI_AND_DAEMON.md)). Details: [pdf-understand.md](../skills/dth/references/pdf-understand.md), [ingest-and-extract.md](../skills/dth/references/ingest-and-extract.md).
