---
name: equities
description: Stocks across all markets in data-harness - equity_ohlcv_1d, instruments, classification (GICS/ICB), corporate_actions, currencies and minor units, survivorship, returns, calendars, universes by index. Use for any single-stock price, sector or universe question outside the Vietnam-specific microstructure.
---

# Equities

## Tables
| table | what |
|---|---|
| `equity_ohlcv_1d` | daily bars, partition `market` (us, gb, de, fr, nl, es, it, ch, se, jp, kr, cn, hk, tw, in, au, ca, br, sg, vn, ...) |
| `instruments` | name, exchange, currency, country, sector, industry, status (filter `asset_class='equity'`) |
| `classification` | `gics` level 1 for non-vn (S&P names carry the real GICS sector), `icb` levels 1-4 for vn |
| `corporate_actions` | dividends (`amount`) and splits (`ratio`) by ex-date |
| `index_membership` | (more indices, weights and float: `/dh:market-structure`) current constituents of ~35 indices (S&P 500, FTSE 100, DAX, MDAX, CAC 40, EURO STOXX 50, HSI, Nifty 50, Sensex, ASX 200, TSX 60, KOSPI 200, CSI 300, SET50, LQ45, KLCI, TA-35, OBX, OMX 25 ...) and VN history |
| `fundamental_snapshot` / `fundamental_facts` | valuation snapshot / statements (see `/dh:fundamentals`) |

## Where the universe comes from
Whole-exchange lists from the **exchanges themselves** (`exchange_listings`, trust: official): Nasdaq Trader (every US-listed ordinary share), Japan Exchange Group (Prime/Standard/Growth),
Taiwan TWSE + TPEx, ASX, Korea Exchange (KOSPI/KOSDAQ), Shenzhen. Exchanges without a reachable official list (Hong Kong, India NSE/BSE, London, Xetra, Euronext, Milan, Madrid, Nordics, SIX, Toronto/TSX-V/CSE, Sao Paulo, Mexico, Johannesburg, Singapore, Malaysia, Thailand, Indonesia, Tel Aviv, Istanbul, Warsaw, Shanghai, NZ, Saudi, Argentina, Chile ... ~35 job keys) are listed completely through Yahoo's screener (`screener`, trust: aggregator; every company with a market cap, no warrants/certificates), `instruments.source = 'screener'`. Index lists (`wikipedia`, community) and a curated large-cap list add names and `index_membership`.
`dh refresh equity_ohlcv_1d --only listings` (or `--only jp,tw,hk`) refreshes the exchange lists; a symbol Yahoo has no bars for is not asked again for 30 days.
`instruments.source` says which: `exchange`, `wikipedia`, `curated`, `yahoo`. Prices are always Yahoo (aggregator): cross-check before money decisions.

## Select a universe
```python
import data_harness as dh, polars as pl
inst = dh.load("instruments", asset_class="equity")
sp500 = dh.load("index_membership", market="us", index="SPX").sort("effective_date").unique("symbol", keep="last")   # CURRENT list
tech  = inst.filter((pl.col("market")=="us") & (pl.col("sector")=="Information Technology"))["symbol"].to_list()
px = dh.load("equity_ohlcv_1d", market="us", symbols=tech, start="2015-01-01")
```
Other lists: `index` codes in `index_membership` (`FTSE100`, `DAX`, `CAC40`, `HSI`, `NIFTY50`, `ASX200`, `TSX60`, `KOSPI200`, `STI`, `CSI300`, `IBOV`, `VN30`, ...).
`dh sql "select index, count(distinct symbol) n, max(effective_date) from index_membership group by 1 order by 2 desc"`

## Prices and returns
- `close` split-adjusted, `adj_close` split+dividend adjusted. Total return = `adj_close` pct change; price return = `close`.
- Cross-sectional work across currencies: use returns, not levels. Convert levels with `fx_ohlcv_1d`.
- **Minor units:** London (`gb`) prices are in pence (`currency=GBp`), Johannesburg in cents, Tel Aviv in agorot. Divide by 100 before comparing to GBP/ZAR/ILS.
- **Calendars differ.** Join markets by `date`; do not forward-fill a holiday into a return (a missing session is absent, not zero).
- Check suspicious bars: `high < low`, `close` outside `[low, high]` (rare in Yahoo equities), zero volume with price change.

## Corporate actions
```python
div = dh.load("corporate_actions", market="us", symbols="AAPL", action="dividend")        # ex-date, amount per share
# dividend yield (trailing 12m) on a date d:
```
Split-adjusted `close` already reflects splits. Cash dividends are only in `adj_close`. Vietnamese bonus shares / rights are in `capital_events` (not `corporate_actions`).

## Survivorship and coverage
- All non-vn universes are **today's** members/large caps: a strategy that "buys the S&P 500 constituents" over 2010-2026 sees only winners that stayed. Use them for cross-sectional factor studies with that caveat, or restrict to `index_membership` snapshots with real history (vn only).
- Vietnam includes delisted tickers (`instruments.status='delisted'`) but price history may be partial. Check `dh describe equity_ohlcv_1d` for rows/symbols per market.
- History start: 2010-01-01 for equities/ETFs (extend by changing `START_EQUITY` in `refresh.py` and `dh refresh equity_ohlcv_1d --full`).

## ADRs and dual listings
`market` is the trading venue: `TSM` (NYSE ADR) is `us`, `2330.TW` is `tw`. Link them yourself via `instruments.name`; there is no ISIN-level identity table for non-vn markets yet.

## Sector analysis
```python
sec = (px.join(inst.select("market","symbol","sector"), on=["market","symbol"])
         .sort("symbol","date").with_columns((pl.col("adj_close")/pl.col("adj_close").shift(1).over("symbol")-1).alias("r"))
         .group_by("sector","date").agg(pl.col("r").mean()))
```
Sector labels are today's classification (no history).

<!-- dh:generated:start -->
## Download, retrieve, explain (generated)

| do | how |
|---|---|
| **download / update** (incremental) | `dh update --skill equities` or `python scripts/update.py` (`investor_flow_1d`, `short_interest`, `corporate_actions`, `equity_ohlcv_1d`, `delisting_events`); `--full` rebuilds history |
| **retrieve** | `dh get <table> --market .. --symbols .. --start .. --out file.csv`, `python scripts/retrieve.py <table> ...`, or `dh.load(...)` in Python |
| **explain** | [references/tables.md](references/tables.md) (grain, every column, time semantics, caveats, checks), [references/sources.md](references/sources.md) (origin, terms, cadence, credentials), `dh describe <table>` |

Tables: `capital_events`, `insider_trades`, `investor_flow_1d`, `short_interest`, `corporate_actions`, `equity_ohlcv_1d`, `classification`, `classification_nodes`, `delisting_events`, `institutional_holdings`, `share_structure`.
Credentials: `DH_SEC_CONTACT` (optional; the source is skipped without it).
<!-- dh:generated:end -->
