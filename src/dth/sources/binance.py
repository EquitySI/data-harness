"""Binance public market data (no key): daily spot klines and USD-M perpetual funding rates."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import polars as pl

from ..gaps import say
from . import http

SPOT = "https://api.binance.com/api/v3"
FAPI = "https://fapi.binance.com/fapi/v1"
STABLES = {"USDC", "TUSD", "FDUSD", "USDP", "BUSD", "DAI", "EUR", "EURI", "USD1", "XUSD", "AEUR", "UST", "USDE", "PAXG"}


def top_usdt_pairs(n: int = 100) -> pl.DataFrame:
    info = http.get_json(f"{SPOT}/exchangeInfo", timeout=120)["symbols"]
    ok = {s["symbol"]: s["baseAsset"] for s in info if s["status"] == "TRADING" and s["quoteAsset"] == "USDT" and s["isSpotTradingAllowed"]
          and s["baseAsset"] not in STABLES and not s["baseAsset"].endswith(("UP", "DOWN", "BULL", "BEAR"))}
    t = http.get_json(f"{SPOT}/ticker/24hr", timeout=120)
    df = pl.DataFrame([{"symbol": x["symbol"], "quote_volume": float(x["quoteVolume"])} for x in t if x["symbol"] in ok])
    df = df.with_columns(pl.col("symbol").replace_strict(ok, default=None).alias("base")).sort("quote_volume", descending=True).head(n)
    return df


def klines(symbols: list[str], start: str = "2017-08-01", workers: int = 6, log=print) -> tuple[pl.DataFrame, dict[str, str]]:
    """-> bars, and the symbols of which an error took some or all bars, with its reason."""
    t_start = int(datetime.fromisoformat(start).replace(tzinfo=timezone.utc).timestamp() * 1000)
    now_ms = int(time.time() * 1000)

    lost: dict[str, str] = {}

    def one(sym):
        rows, cur = [], t_start
        while cur < now_ms:
            try:
                k = http.get_json(f"{SPOT}/klines", params={"symbol": sym, "interval": "1d", "startTime": cur, "limit": 1000}, timeout=60)
            except Exception as e:
                lost[sym] = say(e)
                break
            if not k:
                break
            for r in k:
                if r[6] > now_ms:  # candle not closed yet
                    continue
                rows.append((sym, datetime.fromtimestamp(r[0] / 1000, timezone.utc).date(), float(r[1]), float(r[2]), float(r[3]), float(r[4]),
                             float(r[5]), float(r[7]), float(r[8]), float(r[9])))
            cur = k[-1][0] + 86_400_000
            if len(k) < 1000:
                break
        return rows

    out = []
    with ThreadPoolExecutor(workers) as ex:
        for n, rows in enumerate(ex.map(one, symbols), 1):
            out += rows
            if n % 25 == 0:
                log(f"    binance klines {n}/{len(symbols)}")
    df = pl.DataFrame(out, schema={"symbol": pl.String, "date": pl.Date, **{c: pl.Float64 for c in ["open", "high", "low", "close", "volume", "quote_volume", "trades", "taker_buy_volume"]}}, orient="row")
    return df.with_columns(pl.lit(None, dtype=pl.Float64).alias("adj_close")), lost


def funding(symbols: list[str], start: str = "2019-09-01", workers: int = 6, log=print) -> pl.DataFrame:
    t_start = int(datetime.fromisoformat(start).replace(tzinfo=timezone.utc).timestamp() * 1000)

    def one(sym):
        rows, cur = [], t_start
        while True:
            try:
                k = http.get_json(f"{FAPI}/fundingRate", params={"symbol": sym, "startTime": cur, "limit": 1000}, timeout=60)
            except Exception:
                break
            if not k:
                break
            for r in k:
                rows.append((sym, datetime.fromtimestamp(r["fundingTime"] / 1000, timezone.utc).replace(tzinfo=None).replace(microsecond=0),
                             float(r["fundingRate"]), float(r["markPrice"]) if r.get("markPrice") not in (None, "") else None))
            cur = k[-1]["fundingTime"] + 1
            if len(k) < 1000:
                break
        return rows

    out = []
    with ThreadPoolExecutor(workers) as ex:
        for n, rows in enumerate(ex.map(one, symbols), 1):
            out += rows
            if n % 25 == 0:
                log(f"    binance funding {n}/{len(symbols)}")
    return pl.DataFrame(out, schema={"symbol": pl.String, "available_at": pl.Datetime("ms"), "funding_rate": pl.Float64, "mark_price": pl.Float64}, orient="row")
