# Using data-harness from any project

**data-harness** = data, loaders, point-in-time tools, skills. A consuming project (research, trading, dashboards) never downloads,
reshapes or documents data; it asks data-harness.

## 1. Install once
```bash
git clone https://github.com/EquitySI/data-harness && cd data-harness
make install            # `dh` command + skills in every detected agent harness + data in ~/.cache/equitysi-dh
```
## 2. Use it
**From an agent** (Claude Code `/dh:manager`, `/dh:<skill>`; Codex `$dh:manager`; others `dh-manager`, `dh-<skill>`): start with `/dh:manager`.

**From Python** in any project (the lake path is fixed, nothing to configure):
```bash
uv add --editable /path/to/data-harness      # or: pip install -e /path/to/data-harness
```
```python
import data_harness as dh
px = dh.load("equity_ohlcv_1d", market="vn", symbols=["VCB", "FPT"], start="2018-01-01")
```
**From the shell**: `dh find "brent crude"`, `dh get future_ohlcv_1d --symbols CL=F --start 2024-01-01 --out wti.csv`, `dh sql "select ..."`.
**Without the package**: Polars / DuckDB over `~/.cache/equitysi-dh/data/<domain>/<table>/**/*.parquet` (hive partitioning, see `/dh:load`).

## 3. Rules for consuming code
- Pipelines call `dh.load/scan/sql` and the point-in-time helpers; they never hand-roll a join on a scrape time, `report_date` or `fiscal_date`.
- If a needed dataset is missing, add it to data-harness (`/dh:ingest`), not to the consuming project.
- Keep the lake current with `dh update` (a cron job is fine: it is incremental).

## Data comes with the repository
`snapshot/` holds a compressed copy of the lake (gzip, chunks under 90 MB, `MANIFEST.json` with checksums). `make install` unpacks it into
`~/.cache/equitysi-dh`; `dh update` then brings it to today. A maintainer refreshes it with `dh update && dh validate && make snapshot`
and commits `snapshot/`. Unchanged Parquet files compress to identical chunks, so a data update only adds the chunks of what changed.
