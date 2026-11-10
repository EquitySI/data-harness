# Using data-harness from any project

**data-harness** = data, loaders, point-in-time tools, skills, a CLI and a dashboard. A consuming project (research, trading, dashboards)
never downloads, reshapes or documents data; it asks data-harness.

## 1. Install once
```bash
git clone https://github.com/EquitySI/data-harness && cd data-harness
make install            # `dh` command + skills in every detected agent harness + the data of snapshot/ unpacked into ~/.cache/equitysi-dh
dh update               # snapshot -> today (incremental)
```
`make install SKIP_DATA=1` skips the data; `make uninstall` removes everything. The data path is fixed - there is nothing to configure.
Only sources that need an account read an environment variable (`DH_FRED_API_KEY`, optional; `DH_SEC_CONTACT`, optional courtesy contact for SEC).

## 2. Use it
**From an agent** (Claude Code `/dh:manager`, `/dh:<skill>`; Codex `$dh:manager`; oh-my-pi `/skill:manager`; others `dh-manager`, `dh-<skill>`): start with the manager.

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
**From the shell**: `dh find "brent crude"`, `dh get future_ohlcv_1d --symbols CL=F --start 2024-01-01 --out wti.csv`, `dh sql "select ..."`, `dh plot CL=F`.
**Without the package**: Polars / DuckDB over `~/.cache/equitysi-dh/data/<domain>/<table>/**/*.parquet` (hive partitioning, see `/dh:load`).
**From another service**: `dh web --api` exposes the read-only JSON API on `127.0.0.1:8787` ([DASHBOARD.md](DASHBOARD.md)); `dh api <endpoint> '<json>'` prints the same without a server.

## 3. Rules for consuming code
- Pipelines call `dh.load/scan/sql` and the point-in-time helpers; they never hand-roll a join on a scrape time, `report_date` or `fiscal_date`.
- Read a table's caveats before using it (`dh describe <table>`): survivorship, restatements, snapshots, units.
- Stock lists are today's listings and index constituents are current members: a universe built from them is survivorship-biased unless you build it point-in-time.
- Check the source tier (`dh describe`, each dataset's Schema tab in the dashboard): prices are vendor data (aggregator); cross-check before money decisions.
- If a needed dataset is missing, add it to data-harness (`/dh:ingest`), not to the consuming project.
- Keep the lake current with `dh update` (a cron job is fine: it is incremental).

## 4. Data comes with the repository
`snapshot/` holds a compressed copy of the lake (gzip, chunks under 90 MB, `MANIFEST.json` with checksums). `make install` unpacks it into
`~/.cache/equitysi-dh`; `dh update` then brings it to today. A maintainer refreshes it with `dh update && dh validate && make snapshot` and commits `snapshot/`.
See [SNAPSHOT.md](SNAPSHOT.md).

## 5. Docker
`make up` serves the dashboard and the CLI from one container on http://localhost:9876, reading the host's `~/.cache/equitysi-dh`
(`docker compose exec dh dh update` downloads into it). See [DASHBOARD.md](DASHBOARD.md).
