"""Yahoo Finance daily bars (+ dividends and splits) in batches.

Rules: raw `Close` (split-adjusted) and `Adj Close` (also dividend-adjusted); bars without a close are dropped; nothing is
filled or interpolated.
"""

from __future__ import annotations

import time
import warnings
from typing import Iterable

import pandas as pd
import polars as pl
import yfinance as yf

from .. import progress

warnings.filterwarnings("ignore")
OHLCV = ["open", "high", "low", "close", "adj_close", "volume"]
EMPTY_BARS = pl.DataFrame(schema={"symbol": pl.String, "date": pl.Date, **{c: pl.Float64 for c in OHLCV}})
EMPTY_ACTIONS = pl.DataFrame(schema={"symbol": pl.String, "date": pl.Date, "action": pl.String, "amount": pl.Float64, "ratio": pl.Float64})


def utc_today():
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).date()


def _frame_to_polars(raw: pd.DataFrame, symbol: str):
    d = raw.dropna(subset=["Close"]).copy()
    if d.empty:
        return None, None
    idx = d.index
    if getattr(idx, "tz", None) is not None:
        idx = idx.tz_localize(None)
    d.index = pd.DatetimeIndex(idx).normalize()
    d = d[~d.index.duplicated(keep="last")].sort_index()
    d = d[d.index.date < utc_today()]  # a bar dated today (UTC) may still be forming: only completed days are stored
    if d.empty:
        return None, None
    bars = pl.DataFrame({
        "symbol": [symbol] * len(d), "date": pl.Series(list(d.index.date), dtype=pl.Date),
        "open": d["Open"].astype(float).values, "high": d["High"].astype(float).values, "low": d["Low"].astype(float).values,
        "close": d["Close"].astype(float).values,
        "adj_close": (d["Adj Close"] if "Adj Close" in d else d["Close"]).astype(float).values,
        "volume": d["Volume"].astype(float).values if "Volume" in d else [None] * len(d),
    }, nan_to_null=True)
    acts = []
    for col, action, key in (("Dividends", "dividend", "amount"), ("Stock Splits", "split", "ratio")):
        if col in d:
            sub = d[d[col].fillna(0) > 0]
            if len(sub):
                vals = pl.Series(key, sub[col].astype(float).values, dtype=pl.Float64)
                acts.append(pl.DataFrame({"symbol": pl.Series([symbol] * len(sub)), "date": pl.Series(list(sub.index.date), dtype=pl.Date),
                                          "action": pl.Series([action] * len(sub)),
                                          "amount": vals if key == "amount" else pl.Series([None] * len(sub), dtype=pl.Float64),
                                          "ratio": vals if key == "ratio" else pl.Series([None] * len(sub), dtype=pl.Float64)}))
    return bars, (pl.concat(acts) if acts else None)


def download(symbols: Iterable[str], *, start: str | None = "2010-01-01", chunk: int = 40, retries: int = 3,
             log=print) -> tuple[pl.DataFrame, pl.DataFrame, list[str]]:
    """-> (bars, actions, failed_symbols). start=None means the full history."""
    symbols = list(dict.fromkeys(symbols))
    bars, actions, failed = [], [], []
    for i in range(0, len(symbols), chunk):
        batch = symbols[i:i + chunk]
        raw = None
        for attempt in range(retries):
            try:
                kw = dict(tickers=batch, auto_adjust=False, actions=True, progress=False, group_by="ticker", threads=True, timeout=60)
                raw = yf.download(start=start, **kw) if start else yf.download(period="max", **kw)
                break
            except Exception as e:  # network / rate limit
                log(f"    ! batch {i // chunk}: {type(e).__name__}: {str(e)[:80]}")
                time.sleep(3 * (attempt + 1))
        if raw is None or raw.empty:
            failed += batch
            continue
        got = 0
        for sym in batch:
            try:
                sub = raw[sym] if isinstance(raw.columns, pd.MultiIndex) else raw
            except KeyError:
                failed.append(sym)
                continue
            b, a = _frame_to_polars(sub, sym)
            if b is None or b.is_empty():
                failed.append(sym)
                continue
            bars.append(b)
            if a is not None and not a.is_empty():
                actions.append(a)
            got += 1
        log(f"    yahoo {min(i + chunk, len(symbols))}/{len(symbols)}: {got}/{len(batch)} symbols ok")
        progress.sub(min(i + chunk, len(symbols)), len(symbols), "yahoo")
    return (pl.concat(bars) if bars else EMPTY_BARS), (pl.concat(actions) if actions else EMPTY_ACTIONS), failed


def info(symbols: Iterable[str], *, workers: int = 8, log=print) -> pl.DataFrame:
    """Valuation/quality snapshot + sector/industry for each symbol (Yahoo `info`)."""
    from concurrent.futures import ThreadPoolExecutor

    def one(sym: str):
        for attempt in range(2):
            try:
                i = yf.Ticker(sym).info
                if i and (i.get("marketCap") or i.get("sector") or i.get("longName")):
                    return {"symbol": sym, "name": i.get("longName") or i.get("shortName"), "sector": i.get("sector"),
                            "industry": i.get("industry"), "country": i.get("country"), "currency": i.get("currency"),
                            "exchange": i.get("exchange"), "market_cap": i.get("marketCap"), "enterprise_value": i.get("enterpriseValue"),
                            "pe_trailing": i.get("trailingPE"), "pe_forward": i.get("forwardPE"), "ps_ratio": i.get("priceToSalesTrailing12Months"),
                            "ev_to_ebitda": i.get("enterpriseToEbitda"), "profit_margin": i.get("profitMargins"),
                            "operating_margin": i.get("operatingMargins"), "roe": i.get("returnOnEquity"), "roa": i.get("returnOnAssets"),
                            "debt_to_equity": i.get("debtToEquity"), "dividend_yield": i.get("dividendYield"),
                            "free_cashflow": i.get("freeCashflow"), "beta": i.get("beta")}
            except Exception:
                time.sleep(1 + attempt)
        return None

    rows = []
    syms = list(symbols)
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for n, r in enumerate(ex.map(one, syms), 1):
            if r:
                rows.append(r)
            if n % 200 == 0:
                log(f"    yahoo info {n}/{len(syms)}")
    return pl.DataFrame(rows, infer_schema_length=None) if rows else pl.DataFrame()
