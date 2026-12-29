# The register: what the lake holds and up to which day

dth keeps a register of its sources, tables, categories, collection runs and data dates in a small database: SQLite, or PostgreSQL when you select it. The market data is not in it: that stays Parquet in the lake.

## `dth dates`
```bash
dth dates                                  # every table and market
dth dates equity_ohlcv_1d --market us      # one
dth dates --json                           # for programs
dth dates --rebuild                        # make the register again from the files of the lake; loads nothing
```
`--json` answers a list with one object per table and market:
```json
[{"table": "equity_ohlcv_1d", "market": "us", "data_to": "2026-12-17", "collected_at": "2026-12-18T01:12:09Z", "version": 14, "rows": 25731904, "source": "yahoo"}]
```
| field | meaning |
|---|---|
| `table`, `market` | `market` is `null` for a table that has none |
| `data_to` | the last day covered, `YYYY-MM-DD`; `null` for a table without a time. In a price table the newest day with a real price: [rows that are no prices](UPDATING.md#rows-that-are-no-prices) do not count |
| `collected_at` | when an update last collected it, UTC; an update that found nothing new changes only this |
| `version` | a whole number that goes up by one exactly when an update changed the stored data |
| `rows` | rows stored |
| `source` | the ids of the table's sources, comma-separated ([sources.md](../skills/dth/references/sources.md)) |

**To see whether data changed, compare `version` for "not the same", never for "greater".** A new database counts from 1 again, so a lower number also means that you must read the data again.

Without a lake the answer is an empty list. A lake that is not in the register yet, such as one of an earlier version, gets its entries from its files at the first `dth dates` or update; that reads every file once.
An entry that an earlier version made from a row that is no price keeps its day until the next update of that market, or `dth dates --rebuild`.

## How an update and the register stay together
Each dataset of a `dth update` is one unit: all of its files and its entries in the register change, or none.

1. The new files are written beside the lake, in `data/.staging/`.
2. One database transaction records the run, the versions and the dates. This is the moment the update counts.
3. The files move into the lake.

A source that was added with `dth source add` is in the register too, as `user.<table>`. Its table and its address are described there for the lake that wrote last; the dates and versions are kept for each lake.
When an upgrade of dth brings a table with the name of an added one, the added one is listed as `user_<name>` ([SOURCES.md](SOURCES.md#when-an-upgrade-brings-a-table-with-your-name)). The next `dth dates` or update makes the register again from the files once; every other table keeps its version.

An update that fails, is cancelled or is killed before step 2 changes no data, no date and no version; its run is recorded as failed, with the reason. After step 2 the next `dth dates` or update moves the remaining files. One process at a time writes to a lake.
On Windows this needs WSL: the lock that keeps two writers apart does not exist on native Windows, so `dth update`, `dth source add` and `dth restore` do not run there. Reading Parquet files does.

`dth doctor` names the database in use, the last failed runs, and the files that are not as the register knows them, for example after a copy of files by hand. `dth dates --rebuild` repairs that. Several lakes can be in one database: each has its own id in `data/.lake-id`. A copied lake has the same id, so give the copy its own database, or delete that file in the copy.

## Which database
dth shares these variables with the tools `hph` and `fsh`. Without any of them the register is in `~/.lazyquant/db/dth.db`. [.env.example](../.env.example) lists them.

| variable | default | meaning |
|---|---|---|
| `DATABASE_BACKEND` | `sqlite` | `sqlite` or `postgres` (`postgresql` and `pg` mean the same) |
| `DATABASE_DIR` | `~/.lazyquant/db` | SQLite: the folder of `dth.db`, `hph.db` and `fsh.db` |
| `DATABASE_DSN` | | `sqlite:////absolute/file.db` or `postgresql://user:password@host:5432/database` |
| `POSTGRES_HOST`, `POSTGRES_PORT` | `localhost`, `5432` | PostgreSQL without a DSN |
| `POSTGRES_USER`, `POSTGRES_DB` | `lazyquant` | |
| `POSTGRES_PASSWORD`, `POSTGRES_SSLMODE` | | |

- `DATABASE_BACKEND` decides. A DSN of the other backend is not used, and `dth doctor` says so.
- SQLite: the DSN, then `DATABASE_DIR`, then the default folder. dth makes the folder with mode 0700 and the file with 0600. It refuses a file with the tables of another tool.
- PostgreSQL: the database must exist. dth makes the schema `dth` in it and uses no other schema.
- **Docker:** `docker-compose.yml` passes these variables to the container when they are set in your shell or in `.env`, so that both use one register. `localhost` in a container is the container, not your
  computer: for a PostgreSQL on the host use a name that both can reach, such as the address of the host in your network. The container mounts the folder in `DATABASE_DIR`, or `~/.lazyquant/db`, so with SQLite
  both use the same file. The folder has to be there. A SQLite file in `DATABASE_DSN` is not mounted: use `DATABASE_DIR`.
- No command, log or error shows a password. `dth dates` and `dth doctor` run in your own process, never in the [daemon](CLI_AND_DAEMON.md).
- `dth uninstall` keeps every database, also one inside the folder of the lake.
