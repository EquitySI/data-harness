---
name: fx-crypto
description: FX rates (49 pairs), crypto spot (Yahoo and Binance top-100) and perpetual funding rates in data-harness. Use for currency conversion, carry, crypto signals and crowding indicators. Commodities and futures are in the commodities skill.
---

# FX and crypto

## Tables
| table | content |
|---|---|
| `fx_ohlcv_1d` | ~49 pairs (G10, Asia, EM, crosses), `market=global`; `symbol=EURUSD=X` -> 1 EUR = close USD; `instruments.base/quote` |
| `crypto_ohlcv_1d` | Yahoo (`BTC-USD`, 20 majors, USD) + Binance spot (`BTCUSDT`, top-100 USDT pairs; has `quote_volume`, `trades`, `taker_buy_volume`); `market=crypto` |
| `crypto_funding_8h` | Binance USD-M perpetual funding rate every 8h |
| `crypto_derivatives_1d` | Binance, OKX, and Bybit daily open interest, notional OI, and long/short ratios |
| `options_summary_1d` | Deribit BTC & ETH daily DVOL implied volatility (plus US CBOE VIX term structure/PCR and VN30F1M basis) |

## Recipes
```python
import data_harness as dh, polars as pl
# convert JPY prices to USD: USDJPY=X close is JPY per USD
fx = dh.load("fx_ohlcv_1d", symbols="USDJPY=X").select("date", pl.col("close").alias("usdjpy"))
jp = dh.load("equity_ohlcv_1d", market="jp", symbols="7203.T", start="2020-01-01").join(fx, on="date", how="left").sort("date")
jp = jp.with_columns(pl.col("usdjpy").forward_fill(), (pl.col("close")/pl.col("usdjpy")).alias("close_usd"))   # ffill a Japanese-holiday FX gap only after the join

# carry proxy: rate differential from macro_series + FX return
# crowding: funding z-score, extreme positive = longs paying
fr = dh.load("crypto_funding_8h", symbols="BTCUSDT").with_columns(pl.col("funding_rate").rolling_mean(21).alias("fr_7d"))
```

## Caveats
- **FX**: Yahoo FX has no true close time; `close` can sit outside `[low, high]`. Use close-to-close daily moves only, never intraday logic.
- **Crypto**: 24/7. `date` is the UTC day, so a "Friday close" is 00:00 UTC Saturday; align with equity sessions by calendar date with care. Do not mix Yahoo `BTC-USD` and Binance `BTCUSDT` in one series. Only today's listed coins (survivorship; dead coins are absent).
- **Funding**: `available_at` is the settlement instant; a funding rate is known at settlement, trade after it.
- Futures, commodities and COT positioning moved to `/dh:commodities`; FX positioning (CFTC financial futures) is `positioning_1w`.
- Series history differs; check coverage with `dh describe`.

<!-- dh:generated:start -->
## Download, retrieve, explain (generated)

| do | how |
|---|---|
| **download / update** (incremental) | `dh update --skill fx-crypto` or `python scripts/update.py` (`crypto_derivatives_1d`, `crypto_funding_8h`, `crypto_ohlcv_1d`, `fx_ohlcv_1d`); `--full` rebuilds history |
| **retrieve** | `dh get <table> --market .. --symbols .. --start .. --out file.csv`, `python scripts/retrieve.py <table> ...`, or `dh.load(...)` in Python |
| **explain** | [references/tables.md](references/tables.md) (grain, every column, time semantics, caveats, checks), [references/sources.md](references/sources.md) (origin, terms, cadence, credentials), `dh describe <table>` |

Tables: `crypto_derivatives_1d`, `crypto_funding_8h`, `options_summary_1d`, `crypto_ohlcv_1d`, `fx_ohlcv_1d`.
Credentials: none needed.
<!-- dh:generated:end -->
