# Dashboard, JSON API and Docker

```
 browser  ->  Next.js dashboard (web/)  ->  JSON API (data_harness.api, loopback only)  ->  Parquet / DuckDB
              $DH_HOST:$DH_PORT          started by `dh serve` on a private port
                                         \-- fallback: spawns `dh api <endpoint> '<json>'` if the API is not reachable
```
The dashboard is a **client of the API only**. It never reads Parquet files and never writes anything; every endpoint in `ENDPOINTS` is read-only.

## Run it
```bash
dh serve                  # http://localhost:9876   - starts the JSON API and the dashboard, Ctrl+C stops both
make web                  # the same (uv run dh serve);   make web-dev = Next.js dev server with hot reload
make up                   # the same stack in Docker; docker compose exec dh dh watch / dh update for the CLI inside; make down
```
`dh serve` needs node >= 22. On the first run (and when `web/` changed) it installs the dependencies and builds the dashboard, then starts it.

| setting | default | meaning |
|---|---|---|
| `DH_HOST` (or `--host`) | `0.0.0.0` | interface to listen on; `127.0.0.1` = this machine only |
| `DH_PORT` (or `--port`) | `9876` | port of the dashboard |

```bash
export DH_PORT=9876 DH_HOST=0.0.0.0     # these are the defaults; set them only to change them
dh serve
DH_PORT=9000 DH_HOST=127.0.0.1 dh serve
dh serve --api                           # only the JSON API (default 127.0.0.1:8787), no Node needed
```
The command line wins over the environment, the environment over the defaults. A port that is already taken stops with a message.
- **No login.** With `DH_HOST=0.0.0.0` anyone who can reach the port can read the whole lake (the SQL page is read-only, but it reads everything). Use `127.0.0.1`
  on an untrusted network, or put a reverse proxy with authentication in front.
- Docker: one image (Python 3.12 + the `dh` package + the Node 22 standalone Next.js build); the entrypoint is `dh serve`, with `DH_HOST=0.0.0.0` and `DH_PORT` from the environment
  (`DH_PORT=9000 docker compose up -d` changes the published port too).
- The lake is **never inside the image**. `docker-compose.yml` mounts `~/.cache/equitysi-dh` read-write at `/home/dh/.cache/equitysi-dh` and runs as your user
  (`UID`/`GID`, default 1000) so files stay writable from the host. Run `make install` (or `dh restore`) on the host first, so there is data to show.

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
`dh api ENDPOINT ['{"param":"value"}']` prints `{"ok": true, "data": ...}` or `{"ok": false, "error": "..."}`. `dh serve --api` serves the same on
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

## Develop the web app
`web/` is Next.js 16 / React 19 (App Router; `output: "standalone"` only in the Docker build, `DH_STANDALONE=1`). Server code (`src/lib/server.ts`) talks to `DH_SERVE_URL` (set by `dh serve` to the private API port)
and falls back to `DH_BIN` (default `dh`); the browser only calls `/api/<endpoint>`. Charts are plain SVG (`Chart.tsx`) with a light and a dark palette in `globals.css`.
`cd web && npm run typecheck && npm run build` before committing UI changes.
