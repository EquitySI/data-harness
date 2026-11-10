# `dh tui`: the lake in a terminal window

```bash
dh tui            # nothing to configure, no environment variables; needs an interactive terminal (a 120x35 window or larger is comfortable)
docker compose exec dh dh tui        # the same inside the Docker container (make up)
```
Built with [Textual](https://textual.textualize.io): keyboard and mouse, works over SSH. It reads through the same read-only layer as `dh api`, the
dashboard and the CLI views (`data_harness.api`), in the same process; it never writes.

## Tabs
| key | tab | what |
|---|---|---|
| `1` | Overview | size, coverage by asset class, source trust, stale tables, last validation, rows per domain |
| `2` | Watch | the headline series of `catalog/watchlist.yaml` (oil, gas, gold, indices, FX, crypto): last, 1d / 1w / 1m / ytd / 1y, trend; `Enter` opens a chart |
| `3` | Markets | coverage per country (stocks, indices, ETFs, fundamentals, macro series); type to filter; `Enter` lists that market's instruments in *Find* |
| `4` | Find | search any ticker, name or sector across stocks, indices, ETFs, FX, futures, crypto; optional market box (`us`, `jp`, ...); `Enter` opens a chart |
| `5` | Macro | search the 5,000+ macro series (unemployment, brent, policy rate ...); `Enter` opens a chart |
| `6` | Catalog | the 35 tables; highlight one to read its description, key, time semantics, sources with trust tier, caveats and every column |
| `7` | SQL | read-only DuckDB over every table (each table id is a view); `F5` or `Ctrl+R` runs, `/` goes to the editor |

## Keys
| key | does |
|---|---|
| `1`-`7` | switch tab (also click the tab) |
| `/` | focus the search box (or the SQL editor) of the current tab |
| `Esc` | back from a search box to the list |
| `Enter` | open the chart of the selected row |
| `r` | reload the current tab |
| `u` | **update the data** (see below) |
| `q` / `Ctrl+Q` | quit (`q` closes a chart first) |
| `Ctrl+P` | command palette (themes, quit) |

**Chart window**: `1`-`6` range (1M 6M 1Y 5Y 10Y Max), `l` log scale, `Esc` or `q` close. It shows the number of points, last, min, max and the change over the range.
Price series use the split-adjusted close; macro series their value. For the overlay and correlation of several series, use the web dashboard (`dh web`, Explore and Relations).

## Update the data (`u`)
A window to download the latest data: *Everything* or *Choose datasets* (arrows move, Space ticks), *Re-download the full history*, an optional *only markets / sources* box (`us,jp`),
and the plan with an estimate (`24 dataset(s), about 48m07s`). **Start update** switches to the progress view: percent bar, current dataset and step, elapsed and time left, one line per dataset
and the last log lines; **Stop the update** cancels it; **Close** or `Esc` leaves it running in the background. While an update runs (started here, in the dashboard or with `dh update` in another terminal)
the header shows `updating data NN%`, and when it ends a notice appears and every tab reloads. Details: [UPDATING.md](UPDATING.md).

## Same views without the UI
`dh` (overview), `dh watch`, `dh markets`, `dh instruments WORDS`, `dh macro WORDS`, `dh plot SYMBOL`, `dh describe TABLE`, `dh sql "..."` print the same content
as plain text for scripts and agents; `dh plot` and the TUI chart share one renderer.
