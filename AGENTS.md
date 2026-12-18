# AGENTS.md - data-harness

`data-harness` is a general-purpose **data layer**: acquisition, normalisation, documentation and validation of multi-market data
(prices, commodities, macro, fundamentals, flows, text). Consumers only read it. Everything an agent needs is in **one skill**, `data-harness`.

## Use it through the skill
| agent | entry |
|---|---|
| Claude Code | `/dh:data-harness` |
| Codex | `$dh:data-harness` |
| oh-my-pi (omp) | `/skill:data-harness` |
| Hermes, OpenCode, Gemini CLI, Cursor, ... (any skills directory) | `data-harness` |

Start with **`/dh:data-harness`** (`skills/data-harness/SKILL.md`: look-ahead guardrails, quickstart, routing; the skill, its references and the PDF loop: `docs/SKILLS.md`; the CLI and its warm daemon: `docs/CLI_AND_DAEMON.md`).
Workflow guides in `skills/data-harness/references/`: `point-in-time` (with a look-ahead matrix of every table) `conventions` `loading-and-panels` `catalog-and-validation` `ingest-and-extract` `pdf-understand` `sources`.
Datasets in `references/domains/<group>.md` (every table: PIT block, every column): `equities` `indices-etf-factors` `market-structure` `commodities` `fx-crypto` `macro` `fundamentals` `vietnam-market` `events-text` `instruments`;
`dh update --domain <group>` (alias `--skill`) downloads one group. A new dataset is a table spec + `dh skills generate`, never a new skill.

## Install / remove (no environment setup)
```bash
make install              # `dh` command, the skill in every detected harness (old dh-<skill> copies pruned, an installed plugin refreshed), data in ~/.cache/equitysi-dh (unpacked from snapshot/; downloads only if the repo has no snapshot; SKIP_DATA=1 to skip); idempotent: re-running exits 0
make update               # download the latest data (incremental)
make snapshot             # pack the lake into snapshot/ (gzip chunks < 90 MB, MANIFEST.json with sha256) - commit it; `make install` / `dh restore` unpack it
make uninstall            # remove the skill, plugins, the data lake and the command  (also: dh uninstall)
dh web                    # web server: Next.js dashboard (+ the API it calls) on $DH_HOST:$DH_PORT, default 0.0.0.0:9876; needs node >= 22; `make web` = same
dh tui                    # terminal UI (no configuration); `make tui` = same
make up                   # the same dashboard + dh CLI in Docker on http://localhost:9876 (make down)
make up-traefik           # the same behind Traefik on http://dh.equitysi.local (compose.traefik.yaml, external network traefik-network; make down-traefik); host override: DH_TRAEFIK_HOST=dh.example.local make up-traefik; health: /api/healthz
```
PDF reading needs `pdftoppm` (poppler-utils), `tesseract` (+ `osd` data) and `anymd` (PATH or `~/.bun/bin/anymd`); `qpdf` is optional.
Environment variables exist only for data sources that need an account: `DH_FRED_API_KEY` (optional), `DH_SEC_CONTACT` (optional
courtesy contact for SEC), and `DH_HOST` / `DH_PORT` for where `dh web` listens (default 0.0.0.0:9876), `DH_TRAEFIK_HOST` / `DH_TRAEFIK_NETWORK` / `DH_TRAEFIK_ENTRYPOINT` for `make up-traefik` (default `dh.equitysi.local` / `traefik-network` / `web`), and `DH_READONLY=1` to stop the dashboard from starting updates, and for the CLI daemon `DH_NO_DAEMON=1` (run everything in-process) and `DH_DAEMON_IDLE_SECS` (default 1800). Nothing else is configurable; the data path is fixed.

## Non-negotiables
1. **Real data only.** No synthetic rows, interpolation or zero-fill; gaps are `null`. If no free real source exists, don't create the table.
2. **One format.** Same column = same name/type/meaning (`catalog/columns.yaml`); table specs in `catalog/tables/*.yaml`; sources in `catalog/sources.yaml`; `dh validate` must pass (no ERROR) before and after any change.
3. **Point-in-time.** Join slow facts on `effective_date` / `available_at`, never on a scrape time or a reference date that precedes publication. Read `skills/data-harness/references/point-in-time.md`.
4. **No hand edits of the lake.** Change data through a source module + `dh refresh` / `dh update`.
5. **Document what you learn.** New caveat -> the table spec's `caveats`; new table/source -> spec + `sources.yaml` + `dh skills generate` + test.
6. **Say how far to trust a source.** Every id in a table spec's `sources:` has a `trust` tier (official / institutional / aggregator / community) in `catalog/sources.yaml`. Prefer the producer of the number (statistical office, central bank, exchange, regulator).
7. **Research code does not live here.** Studies, models and papers belong in the consuming project; this repo has data, tools, the skill.
8. **The skill is generated where it can be.** `skills/data-harness/references/sources.md`, `scripts/*`, the PIT matrix of `references/point-in-time.md` and the blocks between the `dh:generated` markers (`SKILL.md`, `references/domains/*.md`) come from the catalog (`dh skills generate`); only edit the hand-written parts.
9. **The thin `dh` path stays light.** `cli.py`, `daemon.py` (client part) and `__init__.py` import the standard library only; polars, duckdb, pyarrow, yaml, textual come inside the command that needs them (`tests/test_daemon.py` fails otherwise). A daemon failure must never change a result: the command runs cold.

## Layout
```
catalog/columns.yaml        the column dictionary (name, type, meaning)
catalog/normalization.yaml  multimedia (PDF/HTML/XLSX) normalization and provenance contract
catalog/tables/*.yaml       one spec per table: grain, columns, time semantics, caveats, checks, foreign keys, skills
catalog/sources.yaml        where each source's data comes from (url, terms, cadence, credentials)
catalog/universes/*.yaml    editable symbol lists (ETFs, indices, FX, futures, crypto, curated equities, FRED series)
skills/data-harness/        the one agent skill: SKILL.md, references/ (guides + domains/<group>.md per dataset group), scripts/ (stdlib wrappers of dh)
snapshot/                   versioned, chunked, compressed copy of the lake (written by `make snapshot`; the lake itself stays plain Parquet in the cache)
catalog/watchlist.yaml      headline series of `dh watch` and the dashboard home page
src/data_harness/           store (read/write), catalog (find/describe), pit (as-of joins), validate, refresh (jobs), updater + progress (dh update: plan, percent, job files, lock), install, sources/*, build/*, cli (stdlib-only at import: lazy imports),
                            daemon (warm local daemon + thin client for the read commands, `dh daemon`; docs/CLI_AND_DAEMON.md),
                            pdf_preprocess (dh pdf-prep / pdf-check: Tesseract OSD rotation, DPI render, anymd Markdown, Markdown-vs-Vision loop),
                            api (read-only JSON endpoints, `dh api` / `dh web`), explore (terminal views), tui (`dh tui`), webstack (`dh web`)
web/                        Next.js dashboard: a client of `dh api` only (never reads Parquet, never writes); Dockerfile + docker-compose.yml + compose.traefik.yaml at the root
~/.cache/equitysi-dh/       data/<domain>/<table>/<partition>=<value>/part.parquet (zstd, hive), cache/, raw/<source>/<doc_hash>.<ext>, stats.json
docs/                       COVERAGE.md (generated), DATA_QUALITY_LOG.md, USING_FROM_PROJECTS.md (data-harness -> hypo-harness), SNAPSHOT.md (shipping the data in git), DASHBOARD.md (web, JSON API, Docker, Traefik), TUI.md, UPDATING.md (dh update, the dashboard button, the TUI window),
                            SKILLS.md (the data-harness skill, harnesses, the PDF loop), CLI_AND_DAEMON.md (every command, lazy imports, the daemon, timings)
tests/                      pytest (unit on temp lakes + integration on the real lake)
```

## Commands
```bash
dh | watch | markets | instruments WORDS | macro WORDS | plot SYMBOL                   # explore (terminal charts, coverage, find tickers)
dh tui                                                                              # the same screens as the dashboard in a terminal: datasets, filter / statistics / schema / SQL, update (docs/TUI.md)
dh get T --where "close>=100" --sort=-date --limit 50   dh profile T [--column C]  # filtered rows, statistics (what the dataset page shows)
dh doctor | list | describe T | find WORDS | sample T | get T ... | sql "..."      # discover and query (read commands: served by the warm daemon after the first call)
dh daemon start|stop|status|run                                                     # the warm daemon; auto-starts, exits after DH_DAEMON_IDLE_SECS; DH_NO_DAEMON=1 = never (docs/CLI_AND_DAEMON.md)
dh api ENDPOINT ['{"k":"v"}']   dh web [--api] [--dev]                             # JSON for UIs; `dh web` = dashboard + API on $DH_HOST:$DH_PORT, `--api` = JSON only
dh update [DATASET|DOMAIN ...] [--domain G] [--only vn,yahoo] [--full] [--plan|--dry-run|--list|--detach|--follow|--status|--cancel|--json]   # download latest data, progress bar; `dh refresh` = same (docs/UPDATING.md)
dh update --domain market-structure   |   dh update index_weights --only cn,jp   # weights, float, official sectors (references/domains/market-structure.md)
dh validate [T...]                                                                  # quality gate
dh ingest-staged T FILE [--raw-unit U] [--tz TZ] [--dry-run]                        # normalize and ingest staged JSONL/CSV/Parquet via schema gate
dh pdf-prep FILE.pdf [--dpi 300] [--pages 1-12] [--retry 3 --retry-dpi 400]          # Tesseract OSD rotation + DPI render + anymd Markdown (references/pdf-understand.md)
dh pdf-check MARKDOWN.jsonl VISION.jsonl [--key row,column] [--tolerance value=0.05] # Markdown-vs-Vision cross-check (exit 1 on mismatch)
dh stats && dh coverage --write   dh skills generate | list                         # derived files; the skill's references and scripts
dh install [--agent claude,codex] [--no-data]   dh uninstall [--yes] [--keep-data]  # packaging
dh snapshot [--info]   dh restore [--force]                                         # data snapshot kept in git (chunks < 90 MB)
uv run pytest -q
```
