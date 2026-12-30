# Using dth from any project

**dth** = data, loaders, point-in-time tools, one agent skill, a CLI and a dashboard. A consuming project (research, trading, dashboards)
never downloads, reshapes or documents data; it asks dth.

## The ecosystem: dth -> hypo-harness
```
dth   acquire, normalise, document, validate; read-only for everyone else      (this repository)
     |  dth CLI (+ warm daemon)  |  Python package  |  Parquet files  |  JSON API  |  agent skill dth
     v
hypo-harness   hypotheses, studies, models, papers: the research harness that consumes the data   (its own repository)
```
Data flows one way. hypo-harness (and any other app: dashboards, trading code, notebooks) reads dth and never writes to it, never keeps its own copy of a table, never re-documents a column; research code does not live in dth
(AGENTS.md rule 7). When a study needs a dataset that does not exist, it is added to dth ([dth-coding](../.agents/skills/dth-coding/SKILL.md)) with a spec, a source and a trust tier, and every consumer gets it.

| a downstream app wants to ... | use | notes |
|---|---|---|
| explore or script from a shell | `dth find / describe / get / sql / api ...` | the read commands go through a warm daemon after the first call: ~0.05-0.1 s instead of 0.6-2.5 s ([CLI_AND_DAEMON.md](CLI_AND_DAEMON.md)); `DTH_NO_DAEMON=1` for hermetic runs (CI, containers) |
| load frames in code | `import dth; dth.load / scan / sql / fundamentals_asof ...` | Polars / DuckDB; `import dth` is cheap: modules load on first use |
| read Parquet directly | DuckDB / Polars over `~/.lazyquant/dth/data/<domain>/<table>/**/*.parquet` | hive partitions; the layout and column dictionary are the contract (`references/loading-and-panels.md`, `references/conventions.md` of the skill) |
| call from another service | `dth web --api` (JSON on 127.0.0.1:8787) or `dth api ENDPOINT '{json}'` | read-only endpoints, `{"ok": ..., "data" | "error"}`; liveness `GET /healthz` |
| let an agent do it | `/dth:dth` ([SKILLS.md](SKILLS.md)) | one skill: the agent reads the look-ahead guardrails, then the reference of the topic or dataset |

A consuming project should pin the data it used: record the entries of `dth dates --json` (last day covered and `version` per table and market, [REGISTER.md](REGISTER.md)) and the `snapshot/` commit with each result, and rerun `dth update` deliberately, not implicitly in a pipeline.

## 1. Install once
```bash
git clone https://github.com/lazyquant-org/dth && cd dth
make install            # `dth` command + the dth skill in every detected agent harness + the data of snapshot/ unpacked into ~/.lazyquant/dth
dth update               # snapshot -> today (incremental)
```
More, and how to upgrade: [INSTALL.md](../INSTALL.md). `make install SKIP_DATA=1` skips the data; `make uninstall` removes everything. There is nothing to configure: the data goes to `~/.lazyquant/dth`, or stays in `~/.cache/equitysi-dh` when an earlier version put it there (`dth doctor` prints the folder in use).
Only sources that need an account read an environment variable (`DTH_FRED_API_KEY`, optional; `DTH_SEC_CONTACT`, optional courtesy contact for SEC).

## 2. Use it
**From an agent** (Claude Code `/dth:dth`; Codex `$dth:dth`; oh-my-pi `/skill:dth`; others `dth`): one skill; its `references/point-in-time.md`
holds the look-ahead matrix of every table and `references/domains/<group>.md` every column.

**From Python** in any project:
```bash
uv add --editable /path/to/dth      # or: pip install -e /path/to/dth
```
```python
import dth
px = dth.load("equity_ohlcv_1d", market=["us", "jp", "in"], symbols=["AAPL", "7203.T"], start="2018-01-01")
oil = dth.load("future_ohlcv_1d", market="global", symbols=["CL=F", "BZ=F", "NG=F"], start="2020-01-01")
dth.find("unemployment japan")                                     # tables / macro series / instruments matching all words
dth.sql("select market, count(distinct symbol) from equity_ohlcv_1d group by 1")      # DuckDB; every table is a view
```
**In a terminal window**: `dth tui` ([TUI.md](TUI.md)); **in a browser**: `dth web` ([DASHBOARD.md](DASHBOARD.md)).
**From the shell** (read commands start and use a local warm daemon, see [CLI_AND_DAEMON.md](CLI_AND_DAEMON.md)): `dth find "brent crude"`, `dth get future_ohlcv_1d --symbols CL=F --start 2024-01-01 --out wti.csv`, `dth sql "select ..."`, `dth plot CL=F`.
**Without the package**: Polars / DuckDB over `~/.lazyquant/dth/data/<domain>/<table>/**/*.parquet` (hive partitioning, see the skill's `references/loading-and-panels.md`).
**From another service**: `dth web --api` exposes the read-only JSON API on `127.0.0.1:8787` ([DASHBOARD.md](DASHBOARD.md)); a service that calls it by a name needs that name in `DTH_PUBLISHED_HOST` ([the names it answers at](DASHBOARD.md#the-names-it-answers-at)); `dth api <endpoint> '<json>'` prints the same without a server.

## 3. Rules for consuming code
- Pipelines call `dth.load/scan/sql` and the point-in-time helpers; they never hand-roll a join on a scrape time, `report_date` or `fiscal_date`.
- Read a table's caveats before using it (`dth describe <table>`): survivorship, restatements, snapshots, units.
- Stock lists are today's listings and index constituents are current members: a universe built from them is survivorship-biased unless you build it point-in-time.
- Check the source tier (`dth describe`, each dataset's Schema tab in the dashboard): prices are vendor data (aggregator); cross-check before money decisions.
- If a needed dataset is missing, add it to dth (table spec + source, [dth-coding](../.agents/skills/dth-coding/SKILL.md)), not to the consuming project.
- Keep the lake current with `dth update` (a cron job is fine: it is incremental).

## 4. Data comes with the repository
`snapshot/` holds a compressed copy of the lake (gzip, chunks under 90 MB, `MANIFEST.json` with checksums). `make install` unpacks it into
`~/.lazyquant/dth`; `dth update` then brings it to today. A maintainer refreshes it with `dth update && dth validate && make snapshot` and commits `snapshot/`.
See [SNAPSHOT.md](SNAPSHOT.md).

## 5. Docker and Traefik
`make up` serves the dashboard and the CLI from one container on http://localhost:9876, for this computer only, reading the host's `~/.lazyquant/dth`
(`docker compose exec dth dth update` downloads into it). `make up-traefik` serves the same behind Traefik at http://dth.equitysi.local (override the host with `DTH_TRAEFIK_HOST`, e.g. `DTH_TRAEFIK_HOST=dth.example.local make up-traefik`). See [DASHBOARD.md](DASHBOARD.md).

## 6. In scripts and CI
`DTH_NO_DAEMON=1` runs every command in-process (no background process is started or used); without it the first read command starts a daemon that exits after `DTH_DAEMON_IDLE_SECS` (default 1800) of silence, and a daemon that cannot start or answer never changes a result: the command runs cold.
