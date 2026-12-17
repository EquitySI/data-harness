---
name: market-structure
description: Index constituents and weights, free float and shares outstanding, foreign ownership and official sector classification for Vietnam, China, US, Europe (EU members), Korea, Japan, Singapore, Hong Kong and Taiwan. Use to build index-like or float-adjusted portfolios, size universes, check foreign room, or group stocks by an exchange's own sectors. Download, retrieve and explain every table from here.
---

# Market structure (indices, float, ownership, sectors)

What an index or an exchange knows about a stock besides its price: who is in which index and with what weight, how many shares exist and how many float, how much foreigners hold, and the exchange's own sector.

## Tables
| table | content | markets |
|---|---|---|
| `index_weights` | weight of each constituent (fraction), ETF shares held, applied shares; dated snapshots | jp (TOPIX, Nikkei 225), cn (CSI 300/500/1000/2000/800/A500/100, SSE 50/180, STAR 50, dividend), us (S&P 500/400/600, Dow), kr (WICS sectors) |
| `index_membership` | constituent lists (also every index above); `quality` = official_file / etf_holdings / vendor_file / wikipedia_list | + SZSE, ChiNext, Nasdaq-100, TPEx, TOPIX tiers (Core30/Large70/Mid400/Small), STOXX 600, Hang Seng, KOSPI 200, Euro Stoxx 50, STI, VN baskets |
| `share_structure` | shares outstanding, **free-float shares and ratio**, tradable shares, market cap, foreign holding and legal limit; one snapshot per refresh | vn (HOSE), cn, us, eu, kr, jp, sg, hk, tw |
| `classification` | many schemes per stock: `jpx33` `jpx17` `topix_size` (jp), `twse_industry` (tw), `csrc` (cn), `krx_industry` `wics` (kr), `nasdaq` (us), `eastmoney` (cn, hk), `icb` (vn), `gics` | all nine |
| `free_float` | Vietnam index free-float and capping factors (exchange notices, point-in-time) | vn |
| `foreign_flow_1d` | Vietnam foreign buy/sell and remaining room | vn |

## Where each number comes from (trust)
| need | vn | cn | us | eu | kr | jp | sg | hk | tw |
|---|---|---|---|---|---|---|---|---|---|
| index weights | exchange notices (factors) | **CSI** (official) | **SPDR ETF holdings** | - | WiseIndex WICS | **JPX TOPIX, Nikkei** (official) | - | - | - |
| index members | notices | CSI, SZSE | SPDR, Nasdaq | Wikipedia (STOXX 600, SX5E, DAX ...) | Wikipedia | JPX tiers | Wikipedia | Wikipedia | TPEx |
| shares outstanding | Yahoo (HOSE only) | SZSE (official), Eastmoney | **SEC** (official), Eastmoney | Yahoo | Yahoo | Yahoo | Yahoo | Eastmoney, Yahoo | **TWSE/TPEx** (official) |
| free float | Yahoo | Yahoo; SZSE/Eastmoney `tradable_shares` | Yahoo | Yahoo | Yahoo; WICS applied shares | Yahoo | Yahoo | Yahoo | Yahoo |
| foreign holding | foreign_flow_1d (room) | - | - | - | - | - | - | - | **TWSE/TPEx** |
| sectors | ICB | CSRC, Eastmoney | Nasdaq, GICS | - | KRX, WICS | JPX 33/17 | - | Eastmoney | TWSE industry |
Trust tiers per source are in `references/sources.md` (official / institutional / aggregator / community). **Free float is a vendor estimate (Yahoo), not the index provider's factor**: no free source publishes those (KRX needs a login, Hang Seng and STOXX are licensed).

## Recipes
```python
import data_harness as dh, polars as pl

# index weights as of a date, point-in-time (effective_date <= t AND available_at <= t), latest snapshot per stock
w = (dh.load("index_weights", market="jp").filter(pl.col("index") == "TOPIX", pl.col("effective_date") <= pl.date(2026, 10, 1))
       .sort("effective_date").group_by("symbol").last())

# free-float market cap of the CSI 300 (float ratio from the vendor, weight from the index)
ss = dh.load("share_structure", market="cn").sort("snapshot_date").group_by("symbol").last()
fcap = ss.with_columns((pl.col("market_cap") * pl.col("free_float_ratio").fill_null(1.0)).alias("float_cap"))

# foreign ownership vs legal limit in Taiwan
dh.load("share_structure", market="tw").filter(pl.col("foreign_ownership_ratio") > 0.5).sort("foreign_ownership_ratio", descending=True)

# stocks of one official sector
dh.load("classification", market="jp").filter(pl.col("scheme") == "jpx33", pl.col("name_en") == "Banks")
```
```bash
dh update --skill market-structure --plan      # what runs and how long
dh update index_weights                        # weights + constituent lists (~30 s)
dh update share_structure --only tw,sg         # one market; the full run takes an hour (Yahoo: ~5 stocks/s)
dh update classification
```

## Caveats
- **Snapshots, not history.** `index_weights` / `index_membership` / `share_structure` start at your first refresh. Join on `effective_date` (weights) or `snapshot_date` (shares); never backfill a past date with today's values.
- **Weights differ by provider**: TOPIX and CSI weights are float-adjusted market-cap weights; the Nikkei 225 weight is a price weight; SPDR weights are an ETF's holdings (equal to the index within tracking error and cash). Do not mix providers in one panel.
- **`float_shares` ≠ index free float.** It is Yahoo's (Morningstar-style) estimate; `tradable_shares` (cn, hk) is the exchange's listed-tradable count and overstates the free float when strategic holders exist. `free_float_ratio` divides a vendor's float by the same vendor's share count so share classes agree.
- **Gaps (no free machine-readable source found, 2026-11):** Hang Seng / HSCEI / HS Tech weights (hsi.com.hk API refuses scripts), KOSPI 200 and KOSDAQ 150 weights and KRX free-float (data.krx.co.kr needs a login), Euro Stoxx 50 / STOXX 600 / DAX / CAC 40 weights (licensed), TWSE Taiwan 50 weights, Russell indices (iShares and Invesco block scripts), STI weights (FTSE Russell PDF only), shares of HNX and UPCoM stocks, foreign ownership outside Taiwan and Vietnam. They are in `index_membership` (Wikipedia) without weights where a list exists.
- Eastmoney (cn, hk, us) is an unofficial aggregator API with Chinese labels: it can change or throttle without notice; the official source wins wherever both exist.
- Always say which source a number comes from: `share_structure.shares_source` / `float_source`, `index_membership.quality`, `index_weights.source`.

<!-- dh:generated:start -->
## Download, retrieve, explain (generated)

| do | how |
|---|---|
| **download / update** (incremental) | `dh update --skill market-structure` or `python scripts/update.py` (`classification`, `index_membership`, `index_rebalance_events`, `index_weights`, `institutional_holdings`, `share_structure`); `--full` rebuilds history |
| **retrieve** | `dh get <table> --market .. --symbols .. --start .. --out file.csv`, `python scripts/retrieve.py <table> ...`, or `dh.load(...)` in Python |
| **explain** | [references/tables.md](references/tables.md) (grain, every column, time semantics, caveats, checks), [references/sources.md](references/sources.md) (origin, terms, cadence, credentials), `dh describe <table>` |

Tables: `foreign_flow_1d`, `investor_flow_1d`, `short_interest`, `classification`, `delisting_events`, `index_membership`, `index_rebalance_events`, `index_weights`, `free_float`, `institutional_holdings`, `share_structure`.
Credentials: `DH_SEC_CONTACT` (optional; the source is skipped without it).
<!-- dh:generated:end -->
