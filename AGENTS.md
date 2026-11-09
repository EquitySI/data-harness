# AGENTS.md - data-harness

`data-harness` is a general-purpose **data layer**: acquisition, normalisation, documentation and validation of multi-market data
(prices, commodities, macro, fundamentals, flows, text). Consumers only read it. Everything an agent needs is in **skills**.

## Use it through skills
| agent | entry | another skill |
|---|---|---|
| Claude Code | `/dh` | `/dh:<skill>` |
| Codex | `$dh:dh` | `$dh:<skill>` |
| oh-my-pi (omp) | `/skill:dh` | `/skill:<skill>` |
| Hermes, OpenCode, Gemini CLI, Cursor, ... (any skills directory) | `dh` | `dh-<skill>` |

Start with **`/dh`**. Core skills: `dh` `catalog` `load` `conventions` `point-in-time` `panel` `validate` `ingest`.
Data skills (each one downloads, retrieves and explains its tables - `scripts/` + `references/`): `equities` `indices-etf-factors`
`commodities` `fx-crypto` `macro` `fundamentals` `vietnam-market` `events-text`.

## Install / remove (no environment setup)
```bash
make install              # `dh` command, skills in every detected harness, data in ~/.cache/equitysi-dh (SKIP_DATA=1 to skip the download)
make update               # download the latest data (incremental)
make uninstall            # remove skills, plugins, the data lake and the command  (also: dh uninstall)
```
Environment variables exist only for data sources that need an account: `DH_FRED_API_KEY` (optional), `DH_SEC_CONTACT` (optional
courtesy contact for SEC). Nothing else is configurable; the data path is fixed.

## Non-negotiables
1. **Real data only.** No synthetic rows, interpolation or zero-fill; gaps are `null`. If no free real source exists, don't create the table.
2. **One format.** Same column = same name/type/meaning (`catalog/columns.yaml`); table specs in `catalog/tables/*.yaml`; sources in `catalog/sources.yaml`; `dh validate` must pass (no ERROR) before and after any change.
3. **Point-in-time.** Join slow facts on `effective_date` / `available_at`, never on a scrape time or a reference date that precedes publication. Read `/dh:point-in-time`.
4. **No hand edits of the lake.** Change data through a source module + `dh refresh` / `dh update`.
5. **Document what you learn.** New caveat -> the table spec's `caveats`; new table/source -> spec + `sources.yaml` + `dh skills generate` + test.
6. **Research code does not live here.** Studies, models and papers belong in the consuming project; this repo has data, tools, skills.
7. **Skills are generated where they can be.** `skills/<data-skill>/references/*` and `scripts/*` come from the catalog (`dh skills generate`); only edit the hand-written parts of `SKILL.md`.

## Layout
```
catalog/columns.yaml        the column dictionary (name, type, meaning)
catalog/tables/*.yaml       one spec per table: grain, columns, time semantics, caveats, checks, foreign keys, skills
catalog/sources.yaml        where each source's data comes from (url, terms, cadence, credentials)
catalog/universes/*.yaml    editable symbol lists (ETFs, indices, FX, futures, crypto, curated equities, FRED series)
skills/<skill>/SKILL.md     the agent skills (canonical); data skills add scripts/ and references/
src/data_harness/           store (read/write), catalog (find/describe), pit (as-of joins), validate, refresh, install, sources/*, build/*, cli
~/.cache/equitysi-dh/       data/<domain>/<table>/<partition>=<value>/part.parquet (zstd, hive), cache/, stats.json
docs/                       COVERAGE.md (generated), DATA_QUALITY_LOG.md, USING_FROM_PROJECTS.md
tests/                      pytest (unit on temp lakes + integration on the real lake)
```

## Commands
```bash
dh doctor | list | describe T | find WORDS | sample T | get T ... | sql "..."      # discover and query
dh update [--skill S] [--full]    dh refresh T... [--only vn,yahoo] [--full]       # download latest data
dh validate [T...]                                                                  # quality gate
dh stats && dh coverage --write   dh skills generate                                # derived files
dh install [--agent claude,codex] [--no-data]   dh uninstall [--yes] [--keep-data]  # packaging
uv run pytest -q
```
