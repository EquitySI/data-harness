# `dth tui`: the lake in a terminal window

```bash
dth tui            # nothing to configure, no environment variables; needs an interactive terminal (a 120x35 window or larger is comfortable)
docker compose exec dth dth tui        # the same inside the Docker container (make up)
```
Built with [Textual](https://textual.textualize.io): keyboard and mouse, works over SSH. It reads through the same read-only layer as `dth api`, the
dashboard and the CLI views (`dth.api`), in the same process; it never writes.

## Screens (the same as the web dashboard)
| where | key | what |
|---|---|---|
| **Datasets** (tab `1`) | `Enter` | every dataset: rows, symbols, coverage, age (red = later than its cadence allows), frequency, size, title; type to search, tick *out of date only*; totals and rows per domain above and below; `Enter` opens one |
| **SQL** (tab `2`) | `F5` / `Ctrl+R` | read-only DuckDB over every dataset (each id is a view); `/` goes to the editor |
| **Dataset** | `1` Data | boxes for market, symbols, from / to dates, sort (`-column` = descending) and `where` (`close>=100; volume>1e6; sector is null; name~bank; symbol in A,B`, `;` between conditions); `Enter` or **Apply** runs; **◀ ▶** (or `p` / `n`) page; the SQL that ran is shown; **Open in SQL** edits it |
| | `2` Statistics | rows per year (sparkline) and per market, every column's null %, distinct values, min, max, mean, median; the cursor on a column shows its distribution (histogram, top values or rows per year) |
| | `3` Schema | description, key, time semantics, refresh, sources with trust tier, caveats, every column with its meaning |
| | `4` SQL | an editor pre-filled with `select * from <dataset> limit 100` |

## Keys
| key | does |
|---|---|
| `1` `2` | switch tab (inside a dataset: `1`-`4` its tabs) |
| `Enter` | open the highlighted dataset |
| `Esc` / `q` | back (from a dataset to the list); `q` on the list quits |
| `/` | focus the search or filter box |
| `r` | reload |
| `u` | **update the data** (inside a dataset: that dataset); `U` on the list: the highlighted dataset |
| `Ctrl+Q` | quit from anywhere; `Ctrl+P` command palette |

## Update the data (`u`)
A window to download the latest data: *Everything* or *Choose datasets* (arrows move, Space ticks), *Re-download the full history*, an optional *only markets / sources* box (`us,jp`),
and the plan with an estimate (`24 dataset(s), about 48m07s`). **Start update** switches to the progress view: percent bar, current dataset and step, elapsed and time left, one line per dataset
(*partial* with what is missing, when a source did not give everything) and the last log lines; **Stop the update** cancels it; **Close** or `Esc` leaves it running in the background. While an update runs (started here, in the dashboard or with `dth update` in another terminal)
the header shows `updating data NN%`, and when it ends a notice appears and every tab reloads. Details: [UPDATING.md](UPDATING.md).

## The same without the UI
`dth list` (datasets), `dth get TABLE --market jp --where "close>=100" --sort=-date --limit 50` (the Data tab; prints the SQL it ran), `dth profile TABLE [--column C]` (the Statistics tab),
`dth describe TABLE` (Schema), `dth sql "..."`, `dth update ...` print the same content as plain text for scripts and agents.
