# The `dth` command: reference, lazy imports and the warm daemon

`dth` is the command line of dth. Two things make it fast: **it imports nothing heavy until a command needs it** (layer 1), and **the read commands are answered by a warm local daemon** (layer 2). Both are invisible: same output, same exit codes, same flags;
if the daemon is missing or breaks, the command simply runs in the process like before.

## Timings (measured)
Wall-clock milliseconds per call, `dth` started from a shell, real lake (51 tables, 180 M rows), 15 runs per cell, the three variants interleaved so they see the same machine load. *Before* = `main` at `1459c8a`; *cold* = this change with `DTH_NO_DAEMON=1`; *warm* = through the running daemon.
Measured on a desktop computer with 16 cores **while the machine was heavily loaded by other jobs (load average 50)**, so every number is pessimistic; the CPU column (user + sys) is the load-independent one.

| command | before (median / min) | cold, this change (median / min) | warm daemon (median / min) | CPU before -> cold -> warm (median) |
|---|---|---|---|---|
| `dth --help` | 577 / 237 | **73 / 45** | - (never needs it) | 568 -> 73 -> - |
| `dth list` | 638 / 366 | 517 / 275 | **58 / 34** | 634 -> 522 -> 47 |
| `dth api overview` | 1533 / 1217 | 1584 / 1135 | **97 / 52** | 2662 -> 2661 -> 51 |

An unloaded run of the same commands before the change gave `dth --help` 1.25 s, `dth list` 1.46 s, `dth api overview` 3.8 s (medians of 5); the issue's baseline on a quiet machine was 2.09 s / 2.49 s for `--help` / `list`. After: `dth --help` ~0.07 s, warm `dth list` ~0.045 s, warm `dth api overview` ~0.075 s.
Reading the table: layer 1 removes the import cost from `--help` (and from every cold command that does not need polars); layer 2 removes the rest from the read commands. A *cold* `dth list` still imports polars and yaml and a cold `dth api overview` still scans the lake, which is why the daemon exists; the first read command after an idle period (or with `DTH_NO_DAEMON=1`) pays that once more.
The warm numbers include Python's own start-up (~25 ms) and the socket round trip (~1 ms); the daemon's share is a few milliseconds.

## Command reference
Everything is `dth <command> [options]`; `dth <command> --help` lists every option. **Daemon** = answered by the warm daemon when one is running (and started by the first such command); **in-process** = always runs in the `dth` process.

| command | what it does | runs |
|---|---|---|
| `dth` / `dth overview` | what is in the lake, how fresh, where to go next | daemon |
| `dth doctor` / `dth status` | is it installed, where is the data, which skills are in which agent, snapshot, row counts; which database holds the register and whether it agrees with the lake (exit 1 when not) | in-process |
| `dth dates [TABLE...] [--market M] [--json]` / `dth dates --rebuild` | up to which day each table and market is covered, and a version that grows when its data changes / make that register again from the lake ([REGISTER.md](REGISTER.md)) | in-process |
| `dth list [--domain D]` | tables with rows, partitions, date range | daemon |
| `dth describe TABLE` | columns, keys, time semantics, caveats | daemon |
| `dth find WORDS...` | search tables, macro series, instruments, sectors | daemon |
| `dth sample TABLE [-n 5] [--market M] [--symbols A,B] [--start D] [--end D]` | first rows | daemon |
| `dth get TABLE [--market M] [--symbols A,B] [--start D] [--end D] [--filter col=v1,v2] [--where COND] [--sort COL] [--desc] [--limit N] [--out f.csv\|.parquet\|.json] [--json]` | filtered, sorted rows; `--out` is relative to where you ran it | daemon |
| `dth profile TABLE [--market M] [--column C]` | per-column statistics, distribution of one column | daemon |
| `dth sql "select ..."` | DuckDB over every table (each id is a view) | daemon |
| `dth watch` / `dth markets [Q]` / `dth instruments WORDS` / `dth macro WORDS` / `dth plot SYMBOL` | headline levels, coverage by market, tickers, macro series, terminal chart | daemon |
| `dth api ENDPOINT ['{"k":"v"}']` | the JSON API (`{"ok": true, "data": ...}`); `update_start` / `update_cancel` run in-process | daemon |
| `dth stats` | rebuild `stats.json` (row counts, coverage) | daemon |
| `dth update [DATASET\|SKILL ...] [--only vn,yahoo] [--full] [--plan\|--list\|--detach\|--follow\|--status\|--cancel\|--json]` (`dth refresh` = same) | download the latest data with a progress bar ([UPDATING.md](UPDATING.md)) | in-process |
| `dth source find WORDS` / `look URL` / `add URL --table NAME` / `list` / `show NAME` / `rename NAME NEW_NAME` / `remove NAME [--data [--yes]]`, each with `[--json]` | find open data, look at an address, make it a table that `dth update NAME` updates ([SOURCES.md](SOURCES.md)) | in-process |
| `dth validate [TABLE...] [--strict]` | the quality gate (writes `validate.json`) | in-process |
| `dth coverage [--write]` / `dth skills generate\|list` / `dth agents` | coverage report, regenerate skill files, supported harnesses | in-process |
| `dth install [--agent a,b\|--detected\|--all] [--no-data] [--no-plugin] [--dry-run]` / `dth uninstall [--yes] [--keep-data]` | skills into every harness (+ data); idempotent | in-process |
| `dth snapshot [--info]` / `dth restore [--force]` | pack / unpack the lake in `snapshot/`; a restore goes on after a stop and keeps the tables you added ([SNAPSHOT.md](SNAPSHOT.md)) | in-process |
| `dth ingest-staged TABLE FILE [--raw-unit U] [--tz TZ] [--dry-run]` | normalize and ingest staged JSONL / CSV / Parquet through the schema gate | in-process |
| `dth pdf-prep FILE.pdf ...` / `dth pdf-check MD.jsonl VISION.jsonl ...` | PDF rotation + DPI + anymd Markdown; Markdown-vs-Vision cross-check ([SKILLS.md](SKILLS.md)) | in-process |
| `dth web [--api] [--dev]` / `dth tui` | dashboard + API ([DASHBOARD.md](DASHBOARD.md)) / terminal UI ([TUI.md](TUI.md)) | in-process |
| `dth daemon start\|stop\|status\|run` | manage the daemon | in-process |
| `dth --version`, `dth --help` | | in-process (stdlib only) |

Bypass list (always in-process, the daemon refuses them too): `tui web update refresh restore snapshot install uninstall pdf-prep pdf-check ingest-staged daemon doctor status dates source`, and every command not in the "daemon" rows above (`validate`, `coverage`, `skills`, `agents`) - long-running, interactive or writing, or with a database address in their environment (`doctor`, `status`, `dates`).

## Environment variables
| variable | default | meaning |
|---|---|---|
| `DTH_NO_DAEMON` | unset | `1` (anything but empty / `0` / `false` / `no` / `off`): never start or use the daemon; every command runs in-process. Use it in CI, containers (the Docker image sets it) and when you want no background process. |
| `DTH_DAEMON_IDLE_SECS` | `1800` | seconds without a request after which the daemon exits (read when it starts; a number > 0, anything else means the default) |
| `DTH_HOME` | `~/.lazyquant/dth`, or `~/.cache/equitysi-dh` where an earlier version left a lake | another folder for the lake |
| `DTH_HOST`, `DTH_PORT`, `DTH_READONLY` | `127.0.0.1`, `9876`, off | `dth web`, and the published port of the container ([DASHBOARD.md](DASHBOARD.md)) |
| `DTH_WEB_UPDATES`, `DTH_PUBLISHED_HOST` | off, the address it listens on | `dth web` open to a network: updates from the page, and the name the dashboard answers at besides `localhost` and addresses ([DASHBOARD.md](DASHBOARD.md#the-names-it-answers-at)) |
| `DATABASE_BACKEND`, `DATABASE_DIR`, `DATABASE_DSN`, `POSTGRES_*` | SQLite in `~/.lazyquant/db` | the database of the register ([REGISTER.md](REGISTER.md)); the daemon does not use it |
| `DTH_KEY_<NAME>` | unset | the key of a source that you add with `--key-env DTH_KEY_<NAME>` ([SOURCES.md](SOURCES.md)); not sent to the daemon, no old twin |
| `DTH_OLD_LAKE` | unset | only for `docker compose up` without `make`: the folder of a lake in `~/.cache/equitysi-dh` ([DASHBOARD.md](DASHBOARD.md)); no old twin |
| `DTH_TEST_SOURCE_HOSTS` | unset | for the tests of dth only: `ip:port` of a server that is not public. Do not set it |
| `DTH_FRED_API_KEY`, `DTH_SEC_CONTACT` | optional | data sources that want an account / courtesy contact |

Each `DTH_*` variable has its old twin `DH_*`, which still works; `DTH_*` wins.

## Layer 1: lazy imports
Before, `import dth` imported polars, duckdb, pyarrow, yaml, the PDF and normalisation modules and more - about 1.2 s - for every call, even `dth --help`. Now:
- `dth/__init__.py` exposes the public names (`load`, `scan`, `sql`, `describe`, `find`, `asof_join`, ...) through PEP 562 `__getattr__`: the module that defines a name is imported when the name is first used. `dth.store` and other submodules still work as attributes.
- `cli.py` imports only `argparse` and `sys` at the top. `polars`, `catalog`, `store`, `explore`, `install`, `updater`, ... are imported inside the branch of the command that needs them. Parsing `argv`, `--help`, `--version` and handing a command to the daemon use the standard library only
  (`tests/test_daemon.py` runs them in a subprocess and fails if `polars`, `duckdb`, `pyarrow`, `yaml`, `rich`, `textual`, `pandas`, `sqlalchemy` or `psycopg` show up in `sys.modules`).
- `cli.main()` is the entry point (`dth`); `cli.run(argv)` runs one command in-process (what the daemon and the cold path call). `main(argv)` with an explicit argument list - tests, other Python code - never uses the daemon.

## Layer 2: `dth daemon`
```
dth list ──► cli.main ──► daemon.try_client (stdlib) ──{"op":"run","argv":["list"],"cwd":...,"env":{...},"tty":true}──► ~/.lazyquant/dth/run/dth.sock
                                  │ no socket / refused / garbage / stale: run cold, and start a daemon in the background          │
                                  ▼                                                                                                  ▼
                        cli.run(argv) in this process                          daemon: warm polars + duckdb + parsed catalog + 51 DuckDB views, cli.run(argv)
                                                                                 ◄──{"code":0,"stdout":"...","stderr":"..."}── printed by the client, same exit code
```
- **Where**: Unix domain socket `~/.lazyquant/dth/run/dth.sock` (mode `0600`) in a `0700` directory, pid file `dth.pid` (locked for the life of the daemon: it is the "already running" check), log `dth.log`. The server also checks the peer's uid (`SO_PEERCRED`); the client refuses a socket or directory that is not its own. Nothing listens on the network.
- **Protocol**: one JSON object per line each way. Request `{"op": "run", "argv", "cwd", "env", "tty"}` (`env` = `DTH_*`, `PATH`, `COLUMNS`, `LANG`, ... only), `{"op": "status"}`, `{"op": "stop"}`; response `{"ok": true, "code", "stdout", "stderr"}`, or `{"ok": true, "bypass": true}` / `{"stale": true}` meaning "run it yourself".
  The daemon applies the client's `cwd` and environment for the duration of the request, captures stdout / stderr (`isatty()` answers like the client's terminal, `COLUMNS` is passed) and restores everything afterwards. Requests are served one at a time.
- **Start**: the first read command finds no socket, starts `dth daemon run` detached (own session, output to `dth.log`) and **runs itself cold**, so it is no slower than before; the daemon needs ~1-2 s to warm up, and the next command is warm. A daemon is not started again within 30 s of the last start attempt (it may still be warming, or may have failed). `dth daemon start` starts it explicitly and waits until it answers; `make daemon` does the same.
- **Warm state**: polars, duckdb, pyarrow and yaml imported; every table spec parsed; a DuckDB connection with a view per table that has data for `dth sql` and `dth get`, and a second one for `dth api` that is limited to the lake, so both skip the ~50 `CREATE VIEW` statements a cold run executes.
- **Invalidation**: before each request the daemon compares a fingerprint of `stats.json`, `catalog/**/*.yaml` and the table folders; when it changed (a `dth update`, `dth stats`, an edited spec) it drops the DuckDB connection and every `lru_cache` of the package and rebuilds lazily. Views are globs over the Parquet files, so new rows are visible without a rebuild.
  When the *code* of `dth` changes (upgrade, `git pull`, an edit) the daemon answers `stale`, the client runs that command cold and the daemon exits; the next command starts a fresh one.
- **Idle exit**: after `DTH_DAEMON_IDLE_SECS` (default 1800) without a request it removes its socket and pid file and exits. `dth daemon stop` (or `SIGTERM`) does the same at once.
- **Fallback**: a missing / dead / foreign socket, a connection that is cut, a malformed answer, a daemon that cannot start, `AF_UNIX` missing (Windows): the client returns to the cold path. Commands the daemon answers are read-only (or idempotent, `dth stats`), so a retry cold is safe. `DTH_NO_DAEMON=1` skips all of it.
- **One at a time**: a long query holds the daemon; other clients wait in the socket backlog. For heavy parallel use run `DTH_NO_DAEMON=1` or use `dth web` (its API server is threaded).

```bash
dth daemon status      # running, pid 4242, up 310s, 17 request(s), exits after 1800s idle (1490s left)   (exit 1 when not running)
dth daemon stop        # stopped
dth daemon start       # explicit start; also `make daemon`
dth daemon run         # foreground, for a service manager (systemd --user, launchd, a terminal tab)
```
Difference to a cold run: an uncaught Python error prints a traceback that names the daemon's frames (same message, same exit code 1). Otherwise `tests/test_daemon.py` compares warm and cold stdout, stderr and exit code command by command.

## Run the measurement yourself
```bash
for i in 1 2 3 4 5; do /usr/bin/time -f "%e s" env DTH_NO_DAEMON=1 dth list >/dev/null; done      # cold
dth daemon start; for i in 1 2 3 4 5; do /usr/bin/time -f "%e s" dth list >/dev/null; done; dth daemon stop   # warm
```
