# Update data and say what changed

For "update it next week and tell me what changed". It works for a table that was added with `dth source add` ([add-a-source.md](add-a-source.md)) and for every other one.

## Now: keep what you compare with
```bash
dth dates NAME --json                              # version, rows, data_to, collected_at
dth get NAME --out NAME-before.parquet             # only when the user wants to see which rows changed; not in the lake folder
```
Tell the user where the copy is. dth keeps the newest rows only, so without the copy you can say how many rows changed, but not which.

## Next week
dth has no timer. Use the scheduler of your harness or `cron`, or tell the user that they have to ask again. Never promise an update that nothing starts.
```bash
dth update NAME --json | tail -1                   # jobs[0]: "status", "rows": {"new", "changed", "equal"}, or "error"
dth dates NAME --json                              # another version = the data changed; the same version = it did not
```
| you see | say |
|---|---|
| the same `version` | nothing changed; the source was asked at `collected_at` |
| `rows.new` | so many new rows, up to `data_to` |
| `rows.changed` | the source corrected earlier values: name them, a result built on them may move |
| `"status": "partial"` | an error took a part away: `missing` names the market, how many symbols (`null`: the list of the whole exchange) and the reason. The rest is stored; run the same update again |
| `"status": "failed"` | the reason in `error`; the old rows are still there, up to the old `data_to` |

`rows` stands there for added sources only. For the other tables compare `version` and `rows` of `dth dates`. Compare a version for "not the same", never for "greater".

## Which rows
```bash
dth get NAME --out NAME-after.parquet
python - <<'PY'
import polars as pl
key = ["date", "country_id"]                       # "grain (unique key)" in `dth describe NAME`
old, new = pl.read_parquet("NAME-before.parquet"), pl.read_parquet("NAME-after.parquet")
print("new:", new.join(old, on=key, how="anti"))
both = new.join(old, on=key, suffix="_before")
print("changed:", both.filter(pl.col("value").ne_missing(pl.col("value_before"))).select(*key, "value_before", "value"))
PY
```

## An example
> **User:** Update the unemployment table next week and tell me what changed.
>
> **Agent** saves the copy, notes version 1 and sets a weekly task in its harness. A week later it runs `dth update unemployment_worldbank --json`: `{"new": 0, "changed": 41, "equal": 17515}`, and compares the two files.
>
> **Agent:** No new year yet, the last one is 2025. The World Bank corrected 41 values, all for 2024 and 2025; the largest is Spain 2025, 10.4 to 10.7. If your comparison with GDP used 2025, run it again.

**The source changed its columns or types.** The update stops, and the old rows stay. Run `dth source look ADDRESS` to see the new form and show the user the difference. When they agree:
`dth source remove NAME`, then `dth source add ... --table NAME` with the new form. The rows are kept when columns, types and key are the same as before (rename with `--column`); else choose another
table name. A source that moved is the same: remove, then add the new address.
