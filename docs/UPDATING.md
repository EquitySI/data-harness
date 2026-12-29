# Updating the data: `dth update`, the dashboard button, the TUI window

One downloader, three front ends. They start the same code (`src/dth/updater.py`), show the same progress and can watch each other's runs.

| where | how |
|---|---|
| command line | `dth update` (all) or `dth update <dataset|skill> ...`; a progress bar with percent and ETA |
| web dashboard | sidebar button **Update data** (also on the Datasets page, a **↻** on every dataset row and on the dataset page, and the link `/#update`): choose what, start, watch the bar, stop |
| terminal UI | key `u`: the same window; the header shows `updating data NN%` while one runs |

## What an update does
It downloads the latest data from the sources again and **merges it into the lake**: new rows are added, and rows the source now reports differently (restated
macro values, adjusted prices) replace the stored ones. Incremental by default: each symbol starts from its last stored date minus 7 days; symbols not stored yet get their full
history. `--full` re-downloads the whole history. Each dataset is all or nothing: stop an update at any moment, and the datasets that were finished stay updated while the running one stays as it was and starts again from its beginning the next time ([REGISTER.md](REGISTER.md)). `dth dates` says up to which day each table and market is covered now.
Data older than the source keeps (a delisted symbol the vendor no longer serves) is never deleted.

## Command line
```bash
dth update                                  # everything, incremental
dth update commodities macro                # data skills ...
dth update future_ohlcv_1d fx_ohlcv_1d      # ... and / or datasets (tables or job names; aliases such as `instruments` or `corporate_actions` work)
dth update --skill equities --only us,jp    # one skill, restricted to markets or sources (comma list)
dth update --full equity_ohlcv_1d --only in # re-download the full history of one market
dth update --skill market-structure         # index weights + members, share structure (free float), official sectors (~30 s; share_structure ~15 min)
dth update index_weights --only csindex     # one provider / market / index of a job (cn, jp, us, kr, tw, eu, ssga, CSI300 ...)
dth update --list                           # every dataset: last data date, age, usual duration (incremental / full), what it feeds
dth update --plan commodities               # what would run and how long it usually takes; starts nothing
dth update --detach                         # run in the background and return at once (this is what the dashboard does)
dth update --follow                         # attach to the running update (started anywhere) and show the bar
dth update --status                         # state of the running or last update, per dataset
dth update --cancel [--force]               # stop it (SIGTERM; --force = SIGKILL)
dth update --json                           # one JSON object per progress change on stdout, for scripts
dth update -v                               # every log line instead of the bar (also what you get when stdout is not a terminal)
dth refresh ...                             # the same command under its old name
```
Dataset names: `dth update --list` (24 jobs, in the order they run: prices first, because later jobs read the instruments they create). A skill name expands to the tables that skill owns.
`--only` takes market codes (`us`, `jp`, `vn` ...) or source ids (`yahoo`, `worldbank`, `bis`, `sec` ...); what a job accepts is in its table's page of `dth describe`.

Exit codes: `0` finished and complete, `1` finished with failed or partial datasets (the others were updated) or failed, also when the register cannot be opened or another process writes to the lake, `2` bad arguments (unknown dataset), `3` another update is running, `130` cancelled.
A failing source never stops the rest: it is reported (`✗ name`) and listed at the end.

## When a part is missing
A dataset is **partial** (`!`) when an error took something away and the rest came: the list of symbols of an exchange, or the bars of some symbols (a limit, a timeout, a locked file). What came is stored.
At the end of the dataset dth waits 30 seconds and asks once more for what is missing. What is missing then stands at the end of the update, in `dth update --status`, in the dashboard and in the TUI, and the exit code is `1`:
```text
update partial in 6m12s (100%) - not complete: equity_ohlcv_1d. What came is stored; the next dth update asks for the rest
  missing  hu: its list of symbols (RuntimeError: ...)
  missing  jp: 14 symbols (YFRateLimitError: ...)
```
Run the same dataset again to fill the gap, for one market with `--only hu`. A symbol the source does not know (delisted, renamed) is no error and is not counted.
This holds for the prices, from Yahoo, VNDirect and Binance. The other datasets still write a source that failed to the log only, on a line that starts with `!`.

In `--json` and the job file the state of the run is `done`, `partial_jobs` names the datasets, and such a job has `"status": "partial"` and `"missing": [{"market": "jp", "symbols": 14, "reason": "..."}]`; `"symbols": null` is a list.

## Rows that are no prices
Some vendors send a row for a day without a session. dth does not store these, and the next update of a market takes out those that an earlier version stored:
- open, high, low and volume are all 0, in every price table;
- for shares and ETFs, a weekend day on which no row of the market traded or moved. The weekend is that of the market on that date: Tel Aviv has Saturday and Sunday since January 2026, Riyadh Friday and Saturday since June 2013. One trade or one new price in the market makes the day a session.

The update says how many it took out (`empty rows taken out: br 4`; `"removed": {"br": 4}` in the job), `dth validate` warns about those that are still stored, and `dth dates` takes the newest day from the other rows.
A volume of 0 alone is no reason: indices and FX have none. A weekday on which nothing moved, mostly a public holiday, stays too: telling it from a real day needs the calendar of the exchange.

## Memory and cache
An update of all shares (`equity_ohlcv_1d`) needs **about 8 GB of memory**. With less, update one market at a time: `dth update equity_ohlcv_1d --only us`.
yfinance keeps the time zones of symbols in a small database that every program of the user shares, and a program that writes to it locks the others out. dth has its own in `yfinance/` of its cache folder; the first update copies what the shared one knows.

## Tables that you added
A table from `dth source add` ([SOURCES.md](SOURCES.md)) is a dataset like the others: `dth update NAME`, `dth update` and the domain groups include it. For such a table the update also counts its rows: `12 new, 3 changed, 940 equal`,
in `--json` as `"rows"` of its job, and a failed one says why in `"error"`. When the source has other columns or types than before, the update stops and the old rows stay.

## Where it runs
Linux and macOS, and Windows in WSL. Native Windows cannot write to a lake: the file lock that keeps two writers apart is missing there.

## Progress and percent
The percent is **an estimate**: each dataset has a weight, its duration in the previous run (kept in `~/.lazyquant/dth/cache/update_timing.json`; built-in guesses the first time,
roughly 15 minutes for equities), plus a fixed 15 s for the final coverage-stats rebuild. Inside the long downloads (Yahoo batches, exchange lists market by market, SEC company
batches, macro providers) the running dataset reports how far it is, so the bar moves smoothly; short datasets jump when they finish. The ETA is the remaining weight at the speed measured so far.
The bar never goes backwards and shows 100% only when everything including the stats rebuild is done.

## One update at a time
A lock (`cache/jobs/update.lock`, with the process id) allows a single update. A second `dth update`, button click or `u` while one runs is refused and shows the running job instead
(exit code 3 on the command line). A lock left by a crashed process is detected and ignored.

## Job files
Every run writes `~/.lazyquant/dth/cache/jobs/<id>.json` (state, percent, per-dataset results, the last log lines; written at most four times a second), and a background run
also `<id>.log` (the full log). The last 25 runs are kept. This is how the dashboard and the TUI watch a run that another process executes, and what `--follow` and `--status` read.
States: `queued` (process starting), `running`, `done` (possibly with `failed_jobs` or `partial_jobs`), `failed` (the run itself crashed), `cancelled`.

## In the dashboard
Sidebar **Update data**: *Everything*, *One data skill* or *Choose datasets* (with the last data date and usual duration of each), *Re-download the full history*, *Only some markets or sources*,
and an estimate (`24 datasets, about 48m`). Start closes nothing: the dialog turns into the progress view (percent, current dataset and step, elapsed and time left, a line per dataset, the log) and the
button in the sidebar shows `Updating 37%` while it runs, also after you close the dialog or reload the page. *Stop the update* asks for confirmation; *Force stop* appears if it does not stop.
When it ends, **Reload the page with the new data** refreshes what you see.

Who may start an update: the endpoints `update_start` and `update_cancel` accept only a `POST` of a page of the dashboard itself. The dashboard has no login, so when it is open to a network (`DTH_HOST`, Traefik) both are off;
**`DTH_WEB_UPDATES=1`** turns them on there. **`DTH_READONLY=1`** turns them off everywhere (the status and the plan stay visible). More: [DASHBOARD.md](DASHBOARD.md).
The command line and the TUI are local and never affected.

## In the terminal UI
`u` opens the window (`U` on a highlighted dataset, or `u` inside a dataset, opens it with that dataset ticked): *Everything* or *Choose datasets* (Space ticks), *Re-download the full history*, *only* markets or sources, the plan with the estimate, **Start update**. The view then shows the bar, percent,
datasets and log; **Stop the update** stops it; **Close** (or Esc) leaves it running. A running update, whoever started it, shows in the header, and when it finishes a notice appears and the tabs reload.

## Docker
The compose file mounts the lake read-write, so `docker compose exec dth dth update ...` and the dashboard button both write into `~/.lazyquant/dth` on the host. The container uses the Python of the image;
nothing else is needed. `DTH_READONLY=1 make up` gives a read-only dashboard.

## Snapshot
An update changes the lake in `~/.lazyquant/dth`, not the `snapshot/` of the repository. To publish a new snapshot: `dth update && dth validate && make snapshot` ([SNAPSHOT.md](SNAPSHOT.md)).
