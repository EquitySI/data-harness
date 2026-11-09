---
name: vietnam-market
description: Everything specific to Vietnam (market=vn) in data-harness - units (thousand VND), exchanges and delisted tickers, ICB sectors, index baskets and free float (join on effective_date!), foreign trading flow and room, order-book imbalance, ownership and corporate network, capital events, statements and PIT lags. Use for any VN30/VNINDEX/HOSE/HNX/UPCOM work.
---

# Vietnam market

## What is in the lake
| table (market=vn) | content |
|---|---|
| `equity_ohlcv_1d` | every ticker ever served by VNDirect on HOSE / HNX / UPCOM (~1,900 incl. delisted), up to 2000 |
| `index_ohlcv_1d` | VNINDEX, VN30, VN100, VNMIDCAP, HNX, HNX30, UPCOM, 12 ICB sector indices (VNCOND, VNCONS, VNENE, VNFIN, VNHEAL, VNIND, VNIT, VNMAT, VNREAL, VNUTI, ...) |
| `etf_ohlcv_1d` | 14 VN ETFs (E1VFVN30, FUEVFVND, ...) + `VNM` (NYSE Arca, market=us) and `00885` (TWSE, market=tw) |
| `future_ohlcv_1d` | VN30F1M (front-month VN30 futures) |
| `instruments`, `classification` (ICB L1-L4), `classification_nodes` | master data; `status` listed/delisted; `exchange` HOSE/HNX/UPCOM |
| `index_membership`, `free_float` | basket history and free-float / capping / index shares per index review |
| `foreign_flow_1d`, `order_flow_1d` | foreign buy/sell value+volume+room; bid/offer order statistics |
| `ownership_holders`, `ownership_subsidiaries`, `ownership_network_*`, `capital_events` | shareholders, subsidiaries/associates/auditors, graph (snapshot), issuance/rights/bonus events |
| `fundamental_facts`, `fundamental_ratios`, `fundamental_concepts` | statements (since 2016), daily valuation ratios, line-item dictionary |
| `macro_series` (`vn.*`) | SBV policy rates, interbank, FX (central/commercial/free market), gold, 1y/10y gov-bond, CPI, PMI, IIP, retail, exports, FDI; World Bank annual |
| `index_valuation_1d` | VN-Index P/E |

## Units and conventions (the easy way to be 1000x wrong)
- **Prices are in thousand VND**: VCB 56.8 = 56,800 VND. Traded value = `close * volume * 1000` VND. Turnover filters must use that.
- Prices are vendor-adjusted for corporate actions (no separate `adj_close`); there is no dividend-only view. Ex-date gaps of dividends/bonus shares are already smoothed.
- Foreign flows (`buy_val`, ...) and fundamentals are in VND (not thousands). `room_pct = current_room / total_room * 100`.
- Daily price limits (approx.): +/-7% HOSE, +/-10% HNX, +/-15% UPCOM; limit-up/down hits censor returns - check `abs(ret)` near the limit before treating a return as free-moving.
- Sessions are absent on weekends/holidays (Tet = 7-9 missing weekdays). Do not forward-fill returns across them.

## Free float, capping, index shares - mine with `effective_date`
`free_float` = the exchange's periodic index-review notices: for each `(index, effective_date)` the full list of members with
`free_float_factor`, `capping_factor`, `index_shares`.
```python
import data_harness as dh, polars as pl
ff = dh.load("free_float", market="vn")
panel = dh.load("equity_ohlcv_1d", market="vn", symbols=ff.filter(pl.col("index")=="VN30")["symbol"].unique().to_list(), start="2021-01-01") \
          .select("symbol","date","close").sort("symbol","date") \
          .with_columns(pl.col("close").shift(1).over("symbol").alias("p_prev"), (pl.col("close")/pl.col("close").shift(1).over("symbol")-1).alias("r"))
w = dh.free_float_asof(panel, ff, index="VN30", mode="applied").drop_nulls("free_float_factor")
w = w.with_columns((pl.col("p_prev")*pl.col("index_shares")*pl.col("free_float_factor")*pl.col("capping_factor")).alias("cap")) \
     .with_columns((pl.col("cap")/pl.col("cap").sum().over("date")).alias("weight"))          # replicates the index weights day by day
```
Test in this repo (`tests/test_vn_free_float.py`): VN30 returns replicated this way match the published VN30 index (correlation 0.994, ~10 bp mean absolute daily gap; the remainder is price adjustment and index-share changes between reviews).

Rules (each one was a bug in the legacy lake):
1. **Join on `effective_date`.** The legacy `time` column was the announcement time, or - for 22% of rows - the scrape time (2026-10-12): joining on it put 2018 facts in 2026. It no longer exists.
2. `available_at` = notice publication (about 14 days before effective). Null = archived document, publication unknown -> assume `effective_date`.
3. 2% of notices were published **after** the effective date (up to 91 days): the factor cannot be used before publication. `free_float_asof(mode="applied")` handles it; do not hand-roll.
4. The factor depends on the **index**: VN30, VN100, VNX50, VNALLSHARE, VNMIDCAP, VNSMALLCAP, VNSI, HNX30, HNXLARGECAP, HNXMIDSMALLCAP, UPXLARGE/MEDIUM/SMALL ... choose one.
5. A snapshot is the complete member list on that date. A stock absent from the snapshot in force is not a member (the helper returns nulls).
6. `capping_factor`/`index_shares` are null for some non-VN30 indices (older documents): weights for those indices are free-float only.
7. Reviews are semi-annual for VN30 (effective first Monday of Feb/Aug) with extra quarterly changes; see `dh sql "select distinct effective_date from free_float where index='VN30' order by 1"`.

Index changes ahead of effective date (front-running the review): `mode="known"` gives the snapshot announced but not yet in force; build the event as `effective_date` of the new snapshot and measure returns from `available_at`.

## Index baskets
`index_membership` (market=vn): constituent snapshots from exchange notices with `available_at` (true announcement) and `quality`
(`count_checked` = member count verified; `variable_count_unverified_completeness`, `derived_membership_requires_complete_prior_state` = lower confidence).

## Foreign flow and room
```python
f = dh.load("foreign_flow_1d", market="vn", symbols="VHM", start="2023-01-01")      # net_val > 0 = foreigners net buy (VND)
f = f.with_columns((pl.col("net_val")/ (pl.col("buy_val")+pl.col("sell_val"))).alias("fnet_ratio"))
```
Room near 0 = foreigners cannot buy more (premium on foreign-limit stocks); `room_pct` is the remaining share of the foreign ownership limit.
Known after the close of the session (use shifted by one day if you trade the same close).

## Order flow
`order_flow_1d.order_imbalance = (bid_vol - offer_vol)/(bid_vol+offer_vol)` in [-1, 1]. Counts and volumes are for the whole session (daily statistic), not the open book.

## Ownership, subsidiaries, network
`ownership_holders` (major shareholders with `effective_date`), `ownership_subsidiaries` (subsidiaries/associates/auditors/parent), `ownership_network_edges/nodes`
(derived **snapshot**, PageRank and degree). Unknown ownership is null (the legacy builder invented 50%/1%). The graph is not point-in-time: use it for the present cross-section only.
`capital_events`: rights, bonus shares, issuance with `available_at` (disclosure date), `effective_date`, `actual_date`; future-dated planned events exist (filter `actual_date IS NOT NULL` for executed).

## Fundamentals
`fundamental_facts` (basis `QUARTER`/`ANNUAL`; `available_at` from vendor createdDate, median 30 days after period end; null -> rule 45/90 days). Bank/securities/insurance use different item codes than non-financials.
Valuation ratios (`PRICE_TO_EARNINGS`, `PRICE_TO_BOOK`, `MARKETCAP`, ...) are daily in `fundamental_ratios`. Details: `/dh:fundamentals`.

## Survivorship
Delisted tickers are in `instruments` (`status='delisted'`, ~450) and their prices are included where the vendor serves them. Membership snapshots are real history. Still check
`dh describe equity_ohlcv_1d` for symbols per year before concluding anything about the size of the universe.

<!-- dh:generated:start -->
## Download, retrieve, explain (generated)

| do | how |
|---|---|
| **download / update** (incremental) | `dh update --skill vietnam-market` or `python scripts/update.py` (`capital_events`, `foreign_flow_1d`, `order_flow_1d`, `ownership_holders`, `ownership_network_edges`, `ownership_subsidiaries`); `--full` rebuilds history |
| **retrieve** | `dh get <table> --market .. --symbols .. --start .. --out file.csv`, `python scripts/retrieve.py <table> ...`, or `dh.load(...)` in Python |
| **explain** | [references/tables.md](references/tables.md) (grain, every column, time semantics, caveats, checks), [references/sources.md](references/sources.md) (origin, terms, cadence, credentials), `dh describe <table>` |

Tables: `capital_events`, `foreign_flow_1d`, `order_flow_1d`, `fundamental_facts`, `fundamental_ratios`, `macro_series`, `equity_ohlcv_1d`, `future_ohlcv_1d`, `index_ohlcv_1d`, `index_valuation_1d`, `classification`, `classification_nodes`, `index_membership`, `free_float`, `ownership_holders`, `ownership_network_edges`, `ownership_network_nodes`, `ownership_subsidiaries`.
Credentials: `DH_FRED_API_KEY`, `DH_SEC_CONTACT` (optional; the source is skipped without it).
<!-- dh:generated:end -->
