# Dashboard, JSON API and Docker

```
 browser  ->  Next.js (web/)  ->  the dth CLI's read-only API  ->  Parquet / DuckDB          dth tui  ->  the same API, in the same process
 $DTH_HOST:$DTH_PORT              hosted by `dth web` on a private loopback port
                                \-- if that is not reachable: spawns `dth api <endpoint> '<json>'` per call
```
The dashboard reads **through the CLI** (`dth web` starts the CLI's API layer and Next.js together). It never reads Parquet files and never writes anything; every endpoint in `ENDPOINTS` is read-only.
The terminal UI (`dth tui`, [TUI.md](TUI.md)) is another client of the same layer.

## Run it
```bash
dth web                    # http://localhost:9876   - starts the API and the Next.js dashboard, Ctrl+C stops both
make web                  # the same (uv run dth web);   make web-dev = Next.js dev server with hot reload
make up                   # the same stack in Docker, also on this computer only; docker compose exec dth dth watch / dth update for the CLI inside; make down
make up-traefik           # the same in Docker behind Traefik: http://dth.equitysi.local (below; host overridable with DTH_TRAEFIK_HOST); make down-traefik
```
`dth web` needs node >= 22. On the first run (and when `web/` changed) it installs the dependencies and builds the dashboard, then starts it.

| setting | default | meaning |
|---|---|---|
| `DTH_HOST` (or `--host`) | `127.0.0.1` | address to listen on: this computer only; `0.0.0.0` = every network of the computer. In Docker it is the address of the published port |
| `DTH_PORT` (or `--port`) | `9876` | port of the dashboard |
| `DTH_READONLY` | off | `1`: nobody can start or stop an update from the page |
| `DTH_WEB_UPDATES` | off | `1`: updates can be started from the page also when the dashboard is open to a network |
| `DTH_PUBLISHED_HOST` | the address it listens on | the name people use for the dashboard, when it is neither `localhost` nor an address (next section): the name alone, without `http://` and port |

```bash
dth web                                 # http://localhost:9876, for this computer
DTH_PORT=9000 dth web                   # another port
DTH_HOST=0.0.0.0 dth web                # open to the network, see below; the same in Docker: DTH_HOST=0.0.0.0 make up
dth web --api                           # only the JSON API (default 127.0.0.1:8787), no Node needed
```
The command line wins over the environment, the environment over the defaults. A port that is already taken stops with a message.
- **Open it to a network** with `DTH_HOST=0.0.0.0` (or one address of the computer). There is **no login**: anyone who can reach the port can read the whole lake. Do it on a network you trust, or put a
  reverse proxy with authentication in front, and give its name in `DTH_PUBLISHED_HOST`. Starting an update from the page is then off; `DTH_WEB_UPDATES=1` turns it on.
- **It keeps to the lake.** The connection behind the dashboard, the terminal UI and `dth api` is limited to the folder of the lake by the settings of DuckDB (2.0 or later), and a query is one `SELECT` over its
  tables. `dth sql` and `dth.sql(...)` are your own commands and have no such limit.
- Docker: one image (Python 3.12 + the `dth` package + the Node 22 standalone Next.js build); the entrypoint is `dth web`, which listens on every address *inside* the container; the port is published on `127.0.0.1` unless `DTH_HOST` says otherwise, and `DTH_PORT` is its number
  (`DTH_PORT=9000 make up` changes the published port too).
- The lake is **never inside the image**. `docker-compose.yml` mounts the lake (`~/.lazyquant/dth`) and the folder of the register (`~/.lazyquant/db`, or `DATABASE_DIR`) read-write, nothing else of your home, and runs as your user, so files stay writable from the host. `make up` makes the two folders in `~/.lazyquant` and passes your
  `UID` and `GID`, and it mounts `~/.cache/equitysi-dh`, the place of earlier versions, when it is there. Plain `docker compose up` does none of the three: it stops when one of the two folders is missing, runs as 1000
  unless `UID` and `GID` are exported, and needs `DTH_OLD_LAKE=<folder>` for an old lake. Run `make install` (or `dth restore`) on the host first, so there is data to show.

## The names it answers at
The dashboard and `dth web --api` answer a request whose `Host` is one of these, with or without a port, and refuse every other one with `403`, also for files, errors and the health check:

- `localhost`;
- an IP address, such as `127.0.0.1`, `[::1]` or the address of the computer in your network;
- the host given with `DTH_HOST` or `--host`;
- the name in `DTH_PUBLISHED_HOST`. `make up-traefik` puts `DTH_TRAEFIK_HOST` there.

Another name for the dashboard, such as the name of the computer in your network or of a proxy of your own, is one setting:
```bash
DTH_PUBLISHED_HOST=dth.example.test DTH_HOST=0.0.0.0 dth web          # http://dth.example.test:9876; the same before `make up`
```
The dashboard then counts as open to a network, so starting an update from the page is off unless `DTH_WEB_UPDATES=1`. A proxy has to pass on the `Host` of the browser, as Traefik does.

`/api/*` and `dth web --api` give data to the pages of the dashboard itself and to programs (`curl`, a script, a service). A request that a browser sends for the page of another site (`Origin`, `Sec-Fetch-Site`) gets
`403`. A link from anywhere to a page of the dashboard opens it.

The rules stand in `web/address.mjs` for the page server, which `dth web` loads before Next.js, and in `refusal` of `src/dth/api.py` for the JSON API.

## Traefik: `http://dth.equitysi.local`
`compose.traefik.yaml` is an override of `docker-compose.yml` that puts the container on the external Docker network `traefik-network` and gives Traefik its labels:

| label | value |
|---|---|
| `traefik.http.routers.dth.rule` | ``Host(`${DTH_TRAEFIK_HOST:-dth.equitysi.local}`)`` |
| `traefik.http.routers.dth.entrypoints` | `${DTH_TRAEFIK_ENTRYPOINT:-web}` (port 80) |
| `traefik.http.services.dth.loadbalancer.server.port` | `${DTH_PORT:-9876}` (the container port; the old `DH_*` names are read when the `DTH_*` one is not set) |
| `traefik.docker.network` | `${DTH_TRAEFIK_NETWORK:-traefik-network}` |

Three environment variables change those values without editing any file (`DTH_HOST` is unrelated: it is the address of the published port):

| variable | default | meaning |
|---|---|---|
| `DTH_TRAEFIK_HOST` | `dth.equitysi.local` | the host Traefik routes to the dashboard, and the name the dashboard answers at |
| `DTH_TRAEFIK_ENTRYPOINT` | `web` | the Traefik entrypoint of the router |
| `DTH_TRAEFIK_NETWORK` | `traefik-network` | the external Docker network shared with Traefik |

Example: `DTH_TRAEFIK_HOST=dth.example.local make up-traefik` (then use `dth.example.local` in `/etc/hosts` and in the `curl` below).

```bash
docker network create traefik-network          # once; Traefik (docker provider, entrypoint `web`) must be attached to it
echo "127.0.0.1 dth.equitysi.local" | sudo tee -a /etc/hosts      # a local name needs a hosts entry (or your local DNS)
make up-traefik                                # docker compose -f docker-compose.yml -f compose.traefik.yaml up -d --build   (stops with a message if the network is missing)
curl -H 'Host: dth.equitysi.local' http://127.0.0.1/api/healthz    # {"ok":true,"data":{"status":"ok","api":true}}
make down-traefik
docker compose -f docker-compose.yml -f compose.traefik.yaml config   # what compose will run
```
The compose healthcheck calls `http://127.0.0.1:$DTH_PORT/api/healthz` inside the container (every 15 s; 20 s start period). `/api/healthz` is the cheap liveness endpoint: the Next.js server is up and the JSON API it reads (`dth web`'s in-process `healthz`) answers; it reads no data, so it stays fast while the lake is busy. It returns `503` when the API is not reachable.
The port is still published as in `docker-compose.yml`, so `http://localhost:9876` keeps working; there is still **no login** - put authentication middleware on the Traefik router if the name is reachable beyond a trusted network. The dashboard counts as open to a network here, so starting an update from the page is off, also on `localhost`; `DTH_WEB_UPDATES=1 make up-traefik` turns it on. Traefik passes on the original `Host`, and the dashboard answers at that name.
The image sets `DTH_NO_DAEMON=1`: `docker compose exec dth dth ...` runs in-process (the lake directory is shared with the host, and a daemon socket must not be). The host's `dth` daemon ([CLI_AND_DAEMON.md](CLI_AND_DAEMON.md)) is independent of the container.

## Update data from the dashboard
The sidebar button **Update data** (a **↻** on every dataset, and the link `/#update`) opens a dialog: choose everything, one data skill or datasets, optionally the full history and some markets or
sources, see the estimate, start. It then shows the progress bar with percent, current dataset, ETA and log, and the button shows `Updating NN%` until it ends; *Stop the update* cancels. The update runs
in a separate process (`dth update --detach`). A dataset that is not complete is marked *partial*, with the markets, what is missing and why. Closing the dialog or reloading the page does not stop the update. Full description: [UPDATING.md](UPDATING.md).

The two endpoints that change anything, `update_start` and `update_cancel`, accept only a `POST`, from a page of the dashboard itself or a program ([the names it answers at](#the-names-it-answers-at)).
They are on when the dashboard is for this computer only, and off when it is open to a network, unless `DTH_WEB_UPDATES=1`. `DTH_READONLY=1` turns them off everywhere. Set either in the shell or in `.env`; compose passes both. Reading the status and the plan stays open.

## Pages
The dashboard and `dth tui` ([TUI.md](TUI.md)) show the same screens.

| route | what |
|---|---|
| `/` | **Datasets**: every dataset with rows, symbols, coverage, freshness (age, out of date), size, trust tier and a **↻** update button; totals, rows-per-dataset chart, search and domain filter |
| `/d/[id]` | one dataset, four tabs (`#data`, `#stats`, `#schema`, `#sql`): **Data** = filters (market, symbols, dates, any number of column conditions), sort, page size, paging, the SQL that ran with *Open in SQL* and *Copy*, CSV of the page; **Statistics** = rows per year and per market, a profile of every column (nulls, distinct, min, max, mean, quartiles), click a column for its distribution; **Schema** = key, time semantics, refresh, sources with trust tier, caveats, columns; **SQL** = a console pre-filled with `select * from <id> limit 100` |
| `/sql` | read-only DuckDB over all datasets (each id is a view), with a dataset and column browser |

## JSON API
`dth api ENDPOINT ['{"param":"value"}']` prints `{"ok": true, "data": ...}` or `{"ok": false, "error": "..."}`. `dth web --api` serves the same on
127.0.0.1:8787: `GET /<endpoint>?a=b` or `POST /<endpoint>` with a JSON body. List parameters take comma-separated values.

| endpoint | parameters | returns |
|---|---|---|
| `healthz` | | `{"status": "ok"}`: liveness for Docker / Traefik, touches no data; the dashboard serves it as `/api/healthz` |
| `health` | | data home, whether data is present |
| `overview` | | counts (stocks, indices, ETFs, FX, futures, crypto, macro series), rows, MB, domains, source trust counts |
| `tables`, `table` | `domain`; `id` | dataset list with coverage, freshness (`age_days`, `stale`) and whether it can be updated; one dataset's spec: columns, key, time semantics, caveats, partitions |
| `search` | `q`, `limit` | tables, macro series and instruments matching all words |
| `sources` | | sources with trust, terms, cadence |
| `markets` | | coverage by market |
| `instruments` | `q`, `market`, `asset_class`, `limit` | tickers |
| `rows` | `table`, `market`, `symbols`, `start`, `end`, `where` (list of `"close>=100"` or `{col, op, value}`; op = eq ne gt ge lt le contains in null notnull), `sort`, `dir`, `columns`, `limit`, `offset` | filtered, sorted, paged rows of a dataset, the total, and the SQL that ran |
| `table_stats` | `id`, `market` | per-column profile (non-null share, distinct, min, max, mean, quartiles), rows per year and per partition; cached until the files change |
| `column_dist` | `id`, `column`, `market`, `bins`, `top` | distribution of one column: histogram (1st-99th percentile), top values, or rows per year |
| `series` | `table`, `market`, `symbol`, `columns`, `start`, `end`, `max_points` | one instrument's time series (downsampled) |
| `compare` | `items` (2-6 objects `{table, market, symbol, column?}`; macro: `{table:"macro_series", series_id}`), `start` | overlay rebased to 100, return correlation, lead-lag of the first pair |
| `relations` | `items` (2-30 objects as above), `max_lag`, `start` | correlation matrix and lead-lag pairs |
| `watch` | | the watchlist with changes and sparklines |
| `macro_list`, `macro` | `q`, `market`, `topic`, `limit`; `series_id`, `start` | search series; one series with metadata |
| `sql` | `query`, `limit` | rows of one read-only query over the tables of the lake: SELECT / WITH / FROM / DESCRIBE / SHOW TABLES / SUMMARIZE. Besides them it may use `information_schema.tables` and `.columns`, `range`, `generate_series` and `unnest`; a `PIVOT` names its values (`ON column IN (...)`). It has no folder for temporary files: a query that needs more memory than there is ends with an error |
| `skills`, `skill` | `name` | skill list; one skill with its references |
| `quality` | | validation result and freshness |
| `update_datasets` | | every refresh job with its last data date and usual duration, the data skills, the update running now |
| `update_plan` | `datasets`, `skill`, `only`, `full` | what an update would run, estimated time; starts nothing |
| `update_status` | `job_id` | state of the running (or last) update: percent, current dataset, ETA, per-dataset results, log tail |
| `update_start` (action) | `datasets`, `skill`, `only`, `full` | start an update in the background; returns the job, or the running one |
| `update_cancel` (action) | `job_id`, `force` | stop the running update |

## Develop the web app
`web/` is Next.js 16 / React 19 (App Router; `output: "standalone"` only in the Docker build, `DTH_STANDALONE=1`). Server code (`src/lib/server.ts`) talks to `DTH_SERVE_URL` (set by `dth web` to the private API port)
and falls back to `DTH_BIN` (default `dth`); the browser only calls `/api/<endpoint>`. Without `web/address.mjs` the server answers nothing: `npm run dev` and `npm run start` load it, as `dth web` does. Distributions are CSS bars (`Hist.tsx`, `Bars`) with a light and a dark palette in `globals.css`.
`cd web && npm run typecheck && npm run build` before committing UI changes.
