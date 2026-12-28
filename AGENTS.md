# AGENTS.md - dth

`dth` is a general-purpose **data layer**: acquisition, normalisation, documentation and validation of multi-market data
(prices, commodities, macro, fundamentals, flows, text). Consumers only read it.

This page has the rules that always apply. Before you change something, open the skill for it and read it whole.

| skill | open it when you |
|---|---|
| [`dth-architecture`](.agents/skills/dth-architecture/SKILL.md) | look for the place of something, or add, move, rename or delete a file, a module or a table |
| [`dth-coding`](.agents/skills/dth-coding/SKILL.md) | change code, a table spec or a source, or add a dataset, a command or a variable |
| [`dth-testing`](.agents/skills/dth-testing/SKILL.md) | write or change a test, run the checks, or touch a rule of `logic.json` |
| [`dth-contributing`](.agents/skills/dth-contributing/SKILL.md) | change a document, commit, or open a pull request |

They are for work on this repository and are not installed anywhere. [`skills/`](skills) is for **users**: its one skill, `dth`, is how an agent uses the data.

## Use the data
| agent | entry |
|---|---|
| Claude Code | `/dth:dth` |
| Codex | `$dth:dth` |
| oh-my-pi (omp) | `/skill:dth` |
| Hermes, OpenCode, Gemini CLI, Cursor, ... (any skills directory) | `dth` |

Or read [`skills/dth/SKILL.md`](skills/dth/SKILL.md) here. [INSTALL.md](INSTALL.md) installs, upgrades and removes dth. Pages by topic: [docs/SKILLS.md](docs/SKILLS.md) (the user's skill, the PDF loop),
[docs/CLI_AND_DAEMON.md](docs/CLI_AND_DAEMON.md) (every command and variable), [docs/UPDATING.md](docs/UPDATING.md), [docs/REGISTER.md](docs/REGISTER.md) (`dth dates`, SQLite or PostgreSQL),
[docs/DASHBOARD.md](docs/DASHBOARD.md) (web, JSON API, Docker, Traefik), [docs/TUI.md](docs/TUI.md), [docs/SNAPSHOT.md](docs/SNAPSHOT.md).

## Non-negotiables
1. **Real data only.** No synthetic rows, interpolation or zero-fill; gaps are `null`. If no free real source exists, don't create the table.
2. **One format.** Same column = same name/type/meaning (`catalog/columns.yaml`); table specs in `catalog/tables/*.yaml`; sources in `catalog/sources.yaml`; `dth validate` must pass (no ERROR) before and after any change.
3. **Point-in-time.** Join slow facts on `effective_date` / `available_at`, never on a scrape time or a reference date that precedes publication. Read `skills/dth/references/point-in-time.md`.
4. **No hand edits of the lake.** Change data through a source module + `dth refresh` / `dth update`.
5. **Document what you learn.** New caveat -> the table spec's `caveats`; new table/source -> spec + `sources.yaml` + `dth skills generate` + test.
6. **Say how far to trust a source.** Every id in a table spec's `sources:` has a `trust` tier (official / institutional / aggregator / community) in `catalog/sources.yaml`. Prefer the producer of the number (statistical office, central bank, exchange, regulator).
7. **Research code does not live here.** Studies, models and papers belong in the consuming project; this repo has data, tools, the skill.
8. **The user's skill is generated where it can be.** `skills/dth/references/sources.md`, `scripts/*`, the PIT matrix of `references/point-in-time.md` and the blocks between the `dth:generated` markers (`SKILL.md`, `references/domains/*.md`) come from the catalog (`dth skills generate`); only edit the hand-written parts. A new dataset is a table spec, never a new skill.
9. **The thin `dth` path stays light.** `cli.py`, `daemon.py` (client part) and `__init__.py` import the standard library only; polars, duckdb, pyarrow, yaml, textual, sqlalchemy come inside the command that needs them (`tests/test_daemon.py` fails otherwise). A daemon failure must never change a result: the command runs cold.
10. **The old names keep working.** `dh`, `import data_harness` and `DH_*` give the same result as the new ones, and a lake in `~/.cache/equitysi-dh` is used where it is.
11. **This repository is public.** No credential, personal path, computer name or private data in a file, a commit or a pull request.

## Commands
```bash
uv sync --extra dev && uv run pytest -q      # tests; those that need a lake or a tool skip themselves without it
dth validate                                 # quality gate of the lake
dth skills generate                          # after a change in catalog/
dth stats && dth coverage --write            # row counts, docs/COVERAGE.md
```
