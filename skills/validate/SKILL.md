---
name: validate
description: Check that data matches the catalog (schema, keys, null columns, ranges, per-table business checks, foreign keys, freshness) and learn the data-quality problems already found and fixed in the legacy lake. Use after any refresh or when a result looks too good.
---

# Validate

```bash
dh validate                    # every table; exit 1 on ERROR
dh validate equity_ohlcv_1d free_float
dh stats                       # rebuild catalog/stats.json (coverage per partition)
```
Output lines: `[ERROR]`/`[WARN] table: check - detail`. A clean lake prints `OK: all checks passed` (WARN allowed).

## What is checked (from the specs)
- **layout**: every directory is a catalogued table; partition values are lowercase slugs; no stray files.
- **schema**: physical column names, order and dtypes equal the spec (via `catalog/columns.yaml`).
- **grain**: key unique; no nulls in key columns (except `nullable_ok`).
- **all-null columns** (unless declared `nullable_ok`); sentinel dates (< 1900); future dates in `date`/`available_at`.
- **symbols**: not empty, trimmed.
- **declared checks** (`checks:` in the table spec): OHLC order, positive prices, `net = buy - sell`, factor in (0,1], available_at vs effective_date, etc. with a tolerated violation fraction.
- **foreign keys** (`fks:`): symbols in price tables exist in `instruments`.
- **freshness**: live daily tables older than 10 days (`stale_after_days` per table) -> WARN.

## Writing a new check
Add to the table's yaml:
```yaml
checks:
  - {name: volume_not_negative, violation: "volume < 0", max_frac: 0.0}     # DuckDB SQL over the table
```
`max_frac` is the tolerated share of violating rows (0.001 = 0.1%). Errors above it fail; below it WARN.

## Problems found in the original lake (all fixed in the harness; full log in docs/DATA_QUALITY_LOG.md)
| problem | effect | now |
|---|---|---|
| free float `time` = announcement, else the 2026-10-12 scrape time (22% rows) | facts of 2018 placed in 2026 | column dropped; join on `effective_date`, `available_at` null if unknown |
| free float 43,377 rows with 4,835 exact repeats (one per source doc) | double counting in weights | collapsed to the earliest announcement |
| VN30 free-float file = strict subset of the main file; `changes_observed` = derived diff | redundancy / drift | removed (diffs are one window function) |
| 795 free-float notices published after their effective date | look-ahead if applied from effective date | helper starts them at publication |
| `vn_corporate_network_*` injected 50% / 1% weights when ownership unknown | ~half of subsidiary weights fabricated | rebuilt with nulls |
| `global_macro_indicators_monthly` was 13,540 DAILY rows (1948-) of mixed frequency | wrong frequency assumptions, 94% null column | split into series with true frequency |
| `*_macro_daily` files (asia/cn/eu/hk/jp/kr) were FX pairs, `us_yield_curve_daily` & `global_cross_asset_volatility_daily` were wide copies of index data, `global_macro_daily` a long copy of 6 tables | 4 places for the same price, drift | one table per concept |
| `vn_macro_monthly` had PMI twice (identical) | confusion | one series |
| `vn_financial_statements`: ESTIMATION rows (forecasts) mixed with actuals; no publication date; 5 conflicting duplicate keys | leakage via forecasts | estimates dropped; `available_at` from vendor createdDate |
| `vn_financial_ratios` `year`/`quarter` = calendar quarter of report_date | misread as fiscal period | dropped |
| company / sector / country repeated on every price row, free-text sectors | storage, inconsistency | `instruments` + `classification` |
| shareholders / subsidiaries: sentinel dates 1900/1753 | broken time axes | null |
| `global_corporate_fundamentals` undated snapshot | looked like history | `fundamental_snapshot` with `snapshot_date` |
| time columns `date`, `timestamp`, `time`, `datetime_utc`, `fiscal_date`, `report_date`, `announced_at` | joins on the wrong one | the four time words |
| vendor markets mixed: ADRs/NYSE-listed ETFs filed under 'asia'/'vn' | wrong market | `market` = listing venue |

## When a result looks too good
1. Re-run `dh validate`. 2. Look for `available_at` > the date you used. 3. Check universe size by date. 4. Check the table caveats
(`dh describe`). 5. Compare a number against an independent table (e.g. VN30 replicated from `free_float` vs `index_ohlcv_1d` VN30; see tests).
