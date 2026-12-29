---
name: dth-architecture
description: >-
  Where everything of the dth repository is and which part may use which: the catalog, the package
  modules, the lake on disk, the register, the daemon, the dashboard, what is generated. Open it
  before you look for the place of something, or add, move, rename or delete a file, module or table.
---

# How dth is built

## Folders
| path | holds |
|---|---|
| `catalog/columns.yaml` | the column dictionary: name, type, meaning |
| `catalog/tables/*.yaml` | one spec per table: grain, columns, time semantics, caveats, checks, foreign keys, domain groups |
| `catalog/sources.yaml` | where each source's data comes from: url, terms, cadence, trust tier, credentials |
| `catalog/normalization.yaml` | normalization and provenance contract for PDF, HTML and XLSX |
| `catalog/universes/*.yaml`, `catalog/watchlist.yaml` | editable symbol lists; the headline series of `dth watch` and the dashboard |
| `src/dth/` | the package, below. `src/data_harness/` only keeps the old import name working |
| `skills/dth/` | the one skill for users of dth: `SKILL.md`, `references/`, `scripts/` ([docs/SKILLS.md](../../../docs/SKILLS.md)) |
| `.agents/skills/` | the skills for work on this repository. `.agents/plugins/` belongs to the user's plugin |
| `web/` | the Next.js dashboard: a client of `dth api` only, it never reads Parquet and never writes |
| `snapshot/` | a compressed copy of the lake, written only by `make snapshot` ([docs/SNAPSHOT.md](../../../docs/SNAPSHOT.md)) |
| `logic.json`, `logic/` | the rules of the risky logic, their models and recorded runs |
| `tests/`, `docs/` | pytest; one page per topic, `docs/COVERAGE.md` is generated |

## Modules of `src/dth/`
| part | modules |
|---|---|
| read and write the lake | `store`, `schema`, `catalog` (find, describe), `pit` (as-of joins), `structure`, `universe`, `refdata` |
| collect | `refresh` (the jobs), `sources/*` (one module per source), `build/*`, `updater` and `progress` (`dth update`: plan, percent, job files, lock), `gaps` (what an error took from a job: asked again, then named), `price_rows` (the pure rule: which rows are no prices) |
| documents | `normalize`, `pdf_preprocess` |
| the register | `versions` (the pure rule), `commit` (order of the steps), `staging` (files beside the lake), `register`, `db_sqlite`, `db_postgres`, `database` (settings), `measure`, `dates` ([docs/REGISTER.md](../../../docs/REGISTER.md)) |
| quality | `validate` |
| commands | `cli`, `daemon`, `env`, `explore`, `api`, `tui`, `webstack` ([docs/CLI_AND_DAEMON.md](../../../docs/CLI_AND_DAEMON.md), [docs/DASHBOARD.md](../../../docs/DASHBOARD.md)) |
| packaging | `paths`, `install`, `skills` (the generator), `snapshot` |

## What depends on what
- `cli.py`, `daemon.py` (client part), `env.py` and `__init__.py` import only the standard library. Everything heavy, SQLAlchemy too, is imported inside the command that needs it.
- The lake changes in one place: `commit.unit(dataset)`. `store.write_table` inside it writes the files beside the lake, and the commit puts files and register in place together.
- SQL that only one database knows is in `db_sqlite.py` or `db_postgres.py`, which have the same functions. No other module asks which backend it has.
- What an agent harness gets is `paths.plugin_folder()`: a small folder with the plugin manifests and `skills/`, written from `PLUGIN_ROOT`. The wheel takes the same files (`pyproject.toml`), never `.agents/skills/`.
- Research code, studies and models belong to the project that uses the data.

## The lake on disk
`~/.lazyquant/dth/`, or `~/.cache/equitysi-dh/` where an earlier version left one, or `DTH_HOME`:
`data/<domain>/<table>/<partition>=<value>/part.parquet` (zstd, hive), `data/.staging/`, `cache/`, `raw/<source>/<doc_hash>.<ext>`, `run/`, `stats.json`.
The register is not in it: `~/.lazyquant/db/dth.db`, or PostgreSQL.

## Generated, never edited by hand
`skills/dth/references/sources.md`, `skills/dth/scripts/*`, the matrix in `references/point-in-time.md` and the text between the `dth:generated` markers come from the catalog with `dth skills generate`; `docs/COVERAGE.md` with `dth coverage --write`; `logic/saved/` with the logic gate.
