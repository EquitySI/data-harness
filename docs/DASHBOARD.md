# Dashboard, JSON API and Docker

```
 browser  ->  Next.js (web/)  ->  the dh CLI's read-only API  ->  Parquet / DuckDB          dh tui  ->  the same API, in the same process
 $DH_HOST:$DH_PORT              hosted by `dh web` on a private loopback port
                                \-- if that is not reachable: spawns `dh api <endpoint> '<json>'` per call
```
The dashboard reads **through the CLI** (`dh web` starts the CLI's API layer and Next.js together). It never reads Parquet files and never writes anything; every endpoint in `ENDPOINTS` is read-only.
The terminal UI (`dh tui`, [TUI.md](TUI.md)) is another client of the same layer.

## Run it
```bash
dh web                    # http://localhost:9876   - starts the API and the Next.js dashboard, Ctrl+C stops both
make web                  # the same (uv run dh web);   make web-dev = Next.js dev server with hot reload
make up                   # the same stack in Docker; docker compose exec dh dh watch / dh update for the CLI inside; make down
```
`dh web` needs node >= 22. On the first run (and when `web/` changed) it installs the dependencies and builds the dashboard, then starts it.

| setting | default | meaning |
|---|---|---|
| `DH_HOST` (or `--host`) | `0.0.0.0` | interface to listen on; `127.0.0.1` = this machine only |
| `DH_PORT` (or `--port`) | `9876` | port of the dashboard |

```bash
export DH_PORT=9876 DH_HOST=0.0.0.0     # these are the defaults; set them only to change them
dh web
DH_PORT=9000 DH_HOST=127.0.0.1 dh web
dh web --api                           # only the JSON API (default 127.0.0.1:8787), no Node needed
```
The command line wins over the environment, the environment over the defaults. A port that is already taken stops with a message.
- **No login.** With `DH_HOST=0.0.0.0` anyone who can reach the port can read the whole lake (the SQL page is read-only, but it reads everything). Use `127.0.0.1`
  on an untrusted network, or put a reverse proxy with authentication in front.
- Docker: one image (Python 3.12 + the `dh` package + the Node 22 standalone Next.js build); the entrypoint is `dh web`, with `DH_HOST=0.0.0.0` and `DH_PORT` from the environment
  (`DH_PORT=9000 docker compose up -d` changes the published port too).
- The lake is **never inside the image**. `docker-compose.yml` mounts `~/.cache/equitysi-dh` read-write at `/home/dh/.cache/equitysi-dh` and runs as your user
  (`UID`/`GID`, default 1000) so files stay writable from the host. Run `make install` (or `dh restore`) on the host first, so there is data to show.

## Update data from the dashboard
The sidebar button **Update data** (and the Overview page, or the link `/#update`) opens a dialog: choose everything, one data skill or datasets, optionally the full history and some markets or
sources, see the estimate, start. It then shows the progress bar with percent, current dataset, ETA and log, and the button shows `Updating NN%` until it ends; *Stop the update* cancels. The update runs
in a separate process (`dh update --detach`), so closing the dialog or reloading the page does not stop it. Full description: [UPDATING.md](UPDATING.md).

The two endpoints that change anything, `update_start` and `update_cancel`, accept only a same-origin `POST`, and are refused with `DH_READONLY=1` (`DH_READONLY=1 dh web`, or `environment:` in docker-compose).
The dashboard has no login: without `DH_READONLY`, whoever can reach the port can start an update. Reading the status and the plan stays open.

## Pages
| route | what |
|---|---|
| `/` | headline series (`catalog/watchlist.yaml`): last level, 1d / 1w / 1m / ytd / 1y change, sparklines; coverage and freshness counters |
| `/explore` | one or many instruments (stocks, indices, ETFs, FX, futures, crypto): price chart, rebased overlay, return correlation, lead-lag |
| `/relations` | correlation map of a basket and lead-lag candidates; warns when the lag is smaller than the time-zone gap between markets |
| `/markets`, `/markets/[code]` | coverage per country: stocks, indices, ETFs, fundamentals, macro series; instrument list of one market |
| `/commodities` | futures, World Bank Pink Sheet benchmarks since 1960, CFTC positioning |
| `/macro` | search and chart any of the 5,000+ macro series |
| `/catalog`, `/catalog/[id]` | every table: grain, columns, time semantics, caveats, sources, preview rows |
| `/sql` | read-only DuckDB over all tables (each table id is a view) |
| `/skills`, `/skills/[name]` | the skill documents |
| `/sources` | every source with trust tier, terms, cadence, credentials |
| `/quality` | last `dh validate` result and table freshness |

## JSON API
`dh api ENDPOINT ['{"param":"value"}']` prints `{"ok": true, "data": ...}` or `{"ok": false, "error": "..."}`. `dh web --api` serves the same on
127.0.0.1:8787: `GET /<endpoint>?a=b` or `POST /<endpoint>` with a JSON body. List parameters take comma-separated values.

| endpoint | parameters | returns |
|---|---|---|
| `health` | | data home, whether data is present |
| `overview` | | counts (stocks, indices, ETFs, FX, futures, crypto, macro series), rows, MB, domains, source trust counts |
| `tables`, `table` | `domain`; `id` | table list with coverage; one table's spec: columns, key, time semantics, caveats, partitions |
| `search` | `q`, `limit` | tables, macro series and instruments matching all words |
| `sources` | | sources with trust, terms, cadence |
| `markets` | | coverage by market |
| `instruments` | `q`, `market`, `asset_class`, `limit` | tickers |
| `rows` | `table`, `market`, `symbols`, `columns`, `order`, `limit` | rows of a table |
| `series` | `table`, `market`, `symbol`, `columns`, `start`, `end`, `max_points` | one instrument's time series (downsampled) |
| `compare` | `items` (2-6 objects `{table, market, symbol, column?}`; macro: `{table:"macro_series", series_id}`), `start` | overlay rebased to 100, return correlation, lead-lag of the first pair |
| `relations` | `items` (2-30 objects as above), `max_lag`, `start` | correlation matrix and lead-lag pairs |
| `watch` | | the watchlist with changes and sparklines |
| `macro_list`, `macro` | `q`, `market`, `topic`, `limit`; `series_id`, `start` | search series; one series with metadata |
| `sql` | `query`, `limit` | rows of a read-only query: one statement, starting with SELECT / WITH / FROM / DESCRIBE / SHOW / SUMMARIZE, no write keywords |
| `skills`, `skill` | `name` | skill list; one skill with its references |
| `quality` | | validation result and freshness |
| `update_datasets` | | every refresh job with its last data date and usual duration, the data skills, the update running now |
| `update_plan` | `datasets`, `skill`, `only`, `full` | what an update would run, estimated time; starts nothing |
| `update_status` | `job_id` | state of the running (or last) update: percent, current dataset, ETA, per-dataset results, log tail |
| `update_start` (action) | `datasets`, `skill`, `only`, `full` | start an update in the background; returns the job, or the running one |
| `update_cancel` (action) | `job_id`, `force` | stop the running update |

## Develop the web app
`web/` is Next.js 16 / React 19 (App Router; `output: "standalone"` only in the Docker build, `DH_STANDALONE=1`). Server code (`src/lib/server.ts`) talks to `DH_SERVE_URL` (set by `dh web` to the private API port)
and falls back to `DH_BIN` (default `dh`); the browser only calls `/api/<endpoint>`. Charts are plain SVG (`Chart.tsx`) with a light and a dark palette in `globals.css`.
`cd web && npm run typecheck && npm run build` before committing UI changes.
