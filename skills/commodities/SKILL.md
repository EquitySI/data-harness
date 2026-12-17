---
name: commodities
description: Commodities in data-harness - oil (WTI, Brent), natural gas, gasoline, gold, silver, platinum, copper, aluminium, grains, softs, livestock - as futures prices, 60 years of monthly World Bank benchmark prices, commodity ETFs and CFTC positioning. Use for commodity signals, inflation/energy analysis, oil-gas-gold regimes, hedging and COT crowding.
---

# Commodities: oil, gas, gold, metals, agriculture

Four complementary sources, all in the standard tables (see `references/tables.md` for columns, `references/sources.md` for origins):

| layer | table | what | history |
|---|---|---|---|
| tradable daily price | `future_ohlcv_1d` (+ index `^SPGSCI` = S&P GSCI commodity index in `index_ohlcv_1d`, since 1984) | continuous front-month futures: `CL=F` WTI, `BZ=F` Brent, `NG=F` Henry Hub gas, `TTF=F` Dutch gas, `HO=F` heating oil, `RB=F` gasoline, `GC=F` gold, `SI=F` silver, `PL=F`, `PA=F`, `HG=F` copper, `ALI=F`, `TIO=F` iron ore, grains (`ZC ZW ZS ZL ZM ZO ZR`), softs (`KC SB CT CC OJ LBR`), livestock (`LE HE GF DC`) | 2000+ (Yahoo) |
| investable proxy | `etf_ohlcv_1d` | `category` starts with `commodity_` / `theme_`: `USO BNO UNG UNL UGA GLD IAU SGOL SLV PPLT PALL CPER DBC GSG PDBC DBA WEAT CORN SOYB CANE DBB DBO GDX GDXJ SIL COPX URA LIT REMX XLE XOP OIH` | inception+ |
| long benchmark (monthly) | `macro_series` | `global.commodity.*`: ~70 World Bank Pink Sheet prices since **1960** - crude oil average/Brent/WTI/Dubai, coal, natural gas US/Europe, LNG Japan, gold, silver, platinum, copper, aluminium, nickel, zinc, tin, iron ore, wheat, maize, rice, soybeans, palm oil, coffee, cocoa, sugar, beef, fertilisers (urea, DAP) | 1960+ |
| positioning (weekly) | `commodity_positioning_1w` | CFTC disaggregated COT: producers, swap dealers, managed money, others for ~300 commodity contracts (crude, gas, gold, copper, grains...) | 2010+ |
| physical fundamentals (weekly) | `commodity_fundamentals` | EIA Weekly Petroleum Status (US crude stocks, Cushing stocks, gasoline, distillate, US crude production, refinery utilization) & EIA Weekly Natural Gas Storage in canonical physical units (`thousand_barrels`, `thousand_barrels_per_day`, `bcf`, `percent`) | 1982+ (EIA) |

(`positioning_1w` is the financial-futures COT: equity indices, Treasuries, FX.)

## Recipes
```python
import data_harness as dh, polars as pl
# 1. oil, gas, gold on one grid (close, daily)
px = dh.load("future_ohlcv_1d", symbols=["CL=F", "BZ=F", "NG=F", "GC=F"], start="2015-01-01")
wide = px.pivot(on="symbol", index="date", values="close").sort("date")

# 2. returns WITHOUT roll gaps: continuous front-month closes jump at each roll -> use log returns only on days where |ret| is plausible,
#    or work with monthly benchmarks (macro_series) / ETFs for clean long-horizon returns.
# 3. the 60-year view: Brent vs gold, monthly
m = dh.load("macro_series", series_id=["global.commodity.crude_oil_brent", "global.commodity.gold"])  # market='global'
m.pivot(on="series_id", index="date", values="value")

# 4. managed-money net position in crude, known only after the Friday release
pos = dh.load("commodity_positioning_1w", market="us").filter(pl.col("contract_code") == "067651")   # NYMEX WTI-PHYSICAL; gold 088691, Brent last day 06765T, Henry Hub 023651
pos = pos.with_columns((pl.col("m_money_long") - pl.col("m_money_short")).alias("mm_net"))
joined = dh.asof_join(px.filter(pl.col("symbol") == "CL=F"), pos.select("available_at", "mm_net"), on="date")  # only positions already public; see /dh:point-in-time
```

## Gotchas (read before trading on this)
- **Front-month continuous series are not roll-adjusted** (`caveats` of `future_ohlcv_1d`); a close-to-close return on a roll day is a calendar artefact. Contango/backwardation changes the carry.
- **WTI is genuinely negative on 2020-04-20/21** - these rows are correct, do not drop them; log returns fail there.
- **Units differ**: futures quote USD per barrel / MMBtu / troy ounce / bushel (cents on grains); Pink Sheet prices are *monthly averages* in nominal USD (`macro_series_meta.unit`); gas in `macro_series` is $/mmbtu for US and Europe separately.
- **Pink Sheet is a monthly average, dated at month end**; `available_at` is month end + 3 days. Do not use the month's average as a signal on its first day.
- **COT**: positions are as of Tuesday, public on Friday evening (`available_at`); holiday weeks slip. `contract_code` is the stable key (`commodity` = the code's newest name, because exchanges rename products); `commodity_group` is keyword-derived - check `contract` for the exact product (several gas hubs and basis contracts exist).
- **Spot gold/oil in FRED** needs `DH_FRED_API_KEY` (optional, see `references/sources.md`); without it use the futures and Pink Sheet.

<!-- dh:generated:start -->
## Download, retrieve, explain (generated)

| do | how |
|---|---|
| **download / update** (incremental) | `dh update --skill commodities` or `python scripts/update.py` (`commodity_positioning_1w`, `positioning_1w`, `commodity_fundamentals`, `future_ohlcv_1d`); `--full` rebuilds history |
| **retrieve** | `dh get <table> --market .. --symbols .. --start .. --out file.csv`, `python scripts/retrieve.py <table> ...`, or `dh.load(...)` in Python |
| **explain** | [references/tables.md](references/tables.md) (grain, every column, time semantics, caveats, checks), [references/sources.md](references/sources.md) (origin, terms, cadence, credentials), `dh describe <table>` |

Tables: `commodity_positioning_1w`, `positioning_1w`, `commodity_fundamentals`, `future_ohlcv_1d`.
Credentials: none needed.
<!-- dh:generated:end -->
