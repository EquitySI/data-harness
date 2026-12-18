# Using data-harness from any project

**data-harness** = data, loaders, point-in-time tools, one agent skill, a CLI and a dashboard. A consuming project (research, trading, dashboards)
never downloads, reshapes or documents data; it asks data-harness.

## The ecosystem: data-harness -> hypo-harness
```
data-harness   acquire, normalise, document, validate; read-only for everyone else      (this repository)
     |  dh CLI (+ warm daemon)  |  Python package  |  Parquet files  |  JSON API  |  agent skill data-harness
     v
hypo-harness   hypotheses, studies, models, papers: the research harness that consumes the data   (its own repository)
```
Data flows one way. hypo-harness (and any other app: dashboards, trading code, notebooks) reads data-harness and never writes to it, never keeps its own copy of a table, never re-documents a column; research code does not live in data-harness
(AGENTS.md rule 7). When a study needs a dataset that does not exist, it is added to data-harness (`skills/data-harness/references/ingest-and-extract.md`) with a spec, a source and a trust tier, and every consumer gets it.

| a downstream app wants to ... | use | notes |
|---|---|---|
| explore or script from a shell | `dh find / describe / get / sql / api ...` | the read commands go through a warm daemon after the first call: ~0.05-0.1 s instead of 0.6-2.5 s ([CLI_AND_DAEMON.md](CLI_AND_DAEMON.md)); `DH_NO_DAEMON=1` for hermetic runs (CI, containers) |
| load frames in code | `import data_harness as dh; dh.load / scan / sql / fundamentals_asof ...` | Polars / DuckDB; `import data_harness` is cheap: modules load on first use |
| read Parquet directly | DuckDB / Polars over `~/.cache/equitysi-dh/data/<domain>/<table>/**/*.parquet` | hive partitions; the layout and column dictionary are the contract (`references/loading-and-panels.md`, `references/conventions.md` of the skill) |
| call from another service | `dh web --api` (JSON on 127.0.0.1:8787) or `dh api ENDPOINT '{json}'` | read-only endpoints, `{"ok": ..., "data" | "error"}`; liveness `GET /healthz` |
| let an agent do it | `/dh:data-harness` ([SKILLS.md](SKILLS.md)) | one skill: the agent reads the look-ahead guardrails, then the reference of the topic or dataset |

A consuming project should pin the data it used: record `dh stats` / the table's `to` date (and the `snapshot/` commit) with each result, and rerun `dh update` deliberately, not implicitly in a pipeline.

## 1. Install once
```bash
git clone https://github.com/EquitySI/data-harness && cd data-harness
make install            # `dh` command + the data-harness skill in every detected agent harness + the data of snapshot/ unpacked into ~/.cache/equitysi-dh
dh update               # snapshot -> today (incremental)
```
`make install SKIP_DATA=1` skips the data; `make uninstall` removes everything. The data path is fixed - there is nothing to configure.
Only sources that need an account read an environment variable (`DH_FRED_API_KEY`, optional; `DH_SEC_CONTACT`, optional courtesy contact for SEC).

## 2. Use it
**From an agent** (Claude Code `/dh:data-harness`; Codex `$dh:data-harness`; oh-my-pi `/skill:data-harness`; others `data-harness`): one skill; its `references/point-in-time.md`
holds the look-ahead matrix of every table and `references/domains/<group>.md` every column.

**From Python** in any project:
```bash
uv add --editable /path/to/data-harness      # or: pip install -e /path/to/data-harness
```
```python
import data_harness as dh
px = dh.load("equity_ohlcv_1d", market=["us", "jp", "in"], symbols=["AAPL", "7203.T"], start="2018-01-01")
oil = dh.load("future_ohlcv_1d", market="global", symbols=["CL=F", "BZ=F", "NG=F"], start="2020-01-01")
dh.find("unemployment japan")                                     # tables / macro series / instruments matching all words
dh.sql("select market, count(distinct symbol) from equity_ohlcv_1d group by 1")      # DuckDB; every table is a view
```
**In a terminal window**: `dh tui` ([TUI.md](TUI.md)); **in a browser**: `dh web` ([DASHBOARD.md](DASHBOARD.md)).
**From the shell** (read commands start and use a local warm daemon, see [CLI_AND_DAEMON.md](CLI_AND_DAEMON.md)): `dh find "brent crude"`, `dh get future_ohlcv_1d --symbols CL=F --start 2024-01-01 --out wti.csv`, `dh sql "select ..."`, `dh plot CL=F`.
**Without the package**: Polars / DuckDB over `~/.cache/equitysi-dh/data/<domain>/<table>/**/*.parquet` (hive partitioning, see the skill's `references/loading-and-panels.md`).
**From another service**: `dh web --api` exposes the read-only JSON API on `127.0.0.1:8787` ([DASHBOARD.md](DASHBOARD.md)); `dh api <endpoint> '<json>'` prints the same without a server.

## 3. Rules for consuming code
- Pipelines call `dh.load/scan/sql` and the point-in-time helpers; they never hand-roll a join on a scrape time, `report_date` or `fiscal_date`.
- Read a table's caveats before using it (`dh describe <table>`): survivorship, restatements, snapshots, units.
- Stock lists are today's listings and index constituents are current members: a universe built from them is survivorship-biased unless you build it point-in-time.
- Check the source tier (`dh describe`, each dataset's Schema tab in the dashboard): prices are vendor data (aggregator); cross-check before money decisions.
- If a needed dataset is missing, add it to data-harness (table spec + source, `references/ingest-and-extract.md`), not to the consuming project.
- Keep the lake current with `dh update` (a cron job is fine: it is incremental).

## 4. Data comes with the repository
`snapshot/` holds a compressed copy of the lake (gzip, chunks under 90 MB, `MANIFEST.json` with checksums). `make install` unpacks it into
`~/.cache/equitysi-dh`; `dh update` then brings it to today. A maintainer refreshes it with `dh update && dh validate && make snapshot` and commits `snapshot/`.
See [SNAPSHOT.md](SNAPSHOT.md).

## 5. Docker and Traefik
`make up` serves the dashboard and the CLI from one container on http://localhost:9876, reading the host's `~/.cache/equitysi-dh`
(`docker compose exec dh dh update` downloads into it). `make up-traefik` serves the same behind Traefik at http://dh.equitysi.local (override the host with `DH_TRAEFIK_HOST`, e.g. `DH_TRAEFIK_HOST=dh.example.local make up-traefik`). See [DASHBOARD.md](DASHBOARD.md).

## 6. In scripts and CI
`DH_NO_DAEMON=1` runs every command in-process (no background process is started or used); without it the first read command starts a daemon that exits after `DH_DAEMON_IDLE_SECS` (default 1800) of silence, and a daemon that cannot start or answer never changes a result: the command runs cold.
