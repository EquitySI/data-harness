# Instruments: the symbol dictionary of every asset class

`instruments` is the dimension every price, flow and fundamental table joins to on `(market, symbol)` (plus `asset_class` when one
symbol exists in several classes). Facts about an instrument live here, not on every price row (rule 4 in [../../SKILL.md](../../SKILL.md)).

| need | how |
|---|---|
| find a ticker by name | `dh instruments "vinamilk"` (`--market vn --class equity`), `dh find toyota`, `dh.find("brent crude")` |
| name, exchange, currency, country, sector of a symbol | `dh.load("instruments", asset_class="equity")` joined on `["market", "symbol"]` |
| minor-unit currencies | `currency` = `GBp` (pence), `ZAc` (cents), `ILa` (agorot): divide by 100 before comparing to GBP / ZAR / ILS |
| FX pair legs | `base` / `quote` (`EURUSD=X`: 1 EUR = close USD) |
| ETF groups | `category` (`country_jp`, `gics_sector`, `factor_momentum`, `credit_hy`, `commodity_gold`, ...) - [indices-etf-factors.md](indices-etf-factors.md) |
| where the universe comes from | `source` = `exchange` (official listings), `screener` (Yahoo, every company with a market cap), `wikipedia`, `curated`, `yahoo`, `vndirect`, `binance` - [equities.md](equities.md) |

```python
import data_harness as dh
inst = dh.load("instruments", asset_class="equity")[["market", "symbol", "name", "sector", "currency", "country"]]
px = dh.load("equity_ohlcv_1d", market="gb", start="2024-01-01").join(inst, on=["market", "symbol"], how="left")
```

## Look-ahead
- `instruments` is **current metadata**: today's names, sectors, exchanges and listing status. Selecting a historical universe from it
  ("stocks that exist now") is survivorship-biased; using today's sector for a past date leaks the present.
- vn keeps delisted tickers (`status='delisted'`); other markets list only what exists today.
- `sector` / `industry` are a convenience copy; the multi-scheme classification is `classification` ([market-structure.md](market-structure.md)), also current only.
- `market` is where the instrument **trades**, not where the company is domiciled (TSMC ADR `TSM` is `us`, `2330.TW` is `tw`); domicile is `country`.

<!-- dh:generated:start -->
## Tables (generated)

Generated from `catalog/` by `dh skills generate`. Types: str, f64, i64, i32, bool, date, datetime (UTC, ms, tz-naive). Full point-in-time matrix: [../point-in-time.md](../point-in-time.md#pit-matrix). Explore live: `dh describe <table>`, `dh sample <table>`.

| table | what | time column | PIT |
|---|---|---|---|
| [`instruments`](#instruments) | Instrument master (symbol dictionary) | `-` | static |

<a id="instruments"></a>
### `instruments` - Instrument master (symbol dictionary)

One row per (asset_class, market, symbol): name, exchange, currency, country, sector, industry, category. Replaces the
company/sector/country columns that used to be repeated on every price row. Search names with `dh find "<words>"`.

| | |
|---|---|
| domain / path | `reference/instruments` |
| partition | `none` |
| frequency | `static` |
| grain (unique key) | `asset_class, market, symbol` |
| refresh | derived - updated by every price refresh |
| sources | `exchange_listings` (official), `screener` (aggregator), `yahoo` (aggregator), `vndirect` (aggregator), `binance` (institutional), `wikipedia` (community) |
| see also | `classification`, `index_membership` |

**Look-ahead / point-in-time**

- time column: `-` (static)
- available: n/a (no time column)
- pit_safe: `n/a (no time column)`
- safe join: dimension: join on its keys; it describes the present
- **LOOK-AHEAD WARNING**: Current metadata (name, sector, exchange, status, listing): selecting a historical universe from it is survivorship / look-ahead.
- **LOOK-AHEAD WARNING**: vn keeps delisted tickers (`status='delisted'`, ~450); other markets list only what exists today.

**Columns**

| column | type | unit | nullable | meaning & look-ahead note |
|---|---|---|---|---|
| `asset_class` | str | - | no (key) | equity / index / etf / fx / future / crypto / rate / volatility. |
| `market` | str | - | no (key) | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str | - | no (key) | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `name` | str | - | yes | Display name (English where available). |
| `name_local` | str | - | yes (may be all null) | Name in the local language (Vietnamese for vn). |
| `exchange` | str | - | yes (may be all null) | Exchange / board (HOSE, HNX, UPCOM, NASDAQ, NYSE, TSE ...). |
| `currency` | str | - | yes (may be all null) | ISO-4217 currency the prices/values are quoted in. |
| `country` | str | - | yes (may be all null) | Country of domicile, lowercase ISO-3166 alpha-2 (may differ from market for ADRs / region listings). |
| `sector` | str | - | yes (may be all null) | Top-level sector in the scheme given by classification (GICS for US, ICB level-1 for vn, vendor otherwise). |
| `industry` | str | - | yes (may be all null) | Industry in the same scheme as sector. |
| `category` | str | - | yes (may be all null) | Free-form grouping inside an asset class (e.g. 'Energy', 'PoS L1', 'Size / Mid-Cap'). |
| `base` | str | - | yes (may be all null) | Base currency/asset of a pair (EUR in EURUSD). |
| `quote` | str | - | yes (may be all null) | Quote currency of a pair (USD in EURUSD). |
| `isin` | str | - | yes (may be all null) | ISIN if known. |
| `listed_date` | date | - | yes (may be all null) | Listing date. **Current metadata (as of the last refresh).** |
| `status` | str | - | yes (may be all null) | listed / delisted / active / inactive. |
| `source` | str | - | yes | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |

**Caveats**
- sector/industry here are a convenience copy. The authoritative multi-level scheme is in `classification`.
- Membership is as of the last refresh; delisted names are missing from the Yahoo universes (survivorship).
<!-- dh:generated:end -->
