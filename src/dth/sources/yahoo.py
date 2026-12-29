"""Yahoo Finance daily bars (+ dividends and splits) in batches.

Rules: raw `Close` (split-adjusted) and `Adj Close` (also dividend-adjusted); bars without a close are dropped; nothing is
filled or interpolated. A symbol that an error lost is told apart from one that Yahoo does not know: `yf.download` gives an empty table for both.
"""

from __future__ import annotations

import os
import re
import sqlite3
import time
import warnings
from collections import Counter
from collections.abc import Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

import pandas as pd
import platformdirs
import polars as pl
import yfinance as yf
from yfinance.exceptions import YFTickerMissingError

from .. import progress
from ..gaps import say
from ..paths import CACHE_DIR

warnings.filterwarnings("ignore")
THREADS = min(16, os.cpu_count() or 1)      # each one may wait to write the time zone of a new symbol into the cache of yfinance
NO_SUCH_DATA = re.compile(r"no data|not found|delisted|doesn't exist", re.I)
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


def use_own_cache() -> None:
    """Give yfinance a cache in the lake's own folder.

    By default every program of this user shares one SQLite file, and each new symbol is a commit there. While another program writes, the queue for the
    lock gets longer than the 5 seconds that yfinance waits, and the symbol is lost with "database is locked". Only one update of a lake runs at a time.
    """
    folder = CACHE_DIR / "yfinance"
    mine, shared = folder / "tkr-tz.db", Path(platformdirs.user_cache_dir()) / "py-yfinance" / "tkr-tz.db"
    if not mine.exists() and shared.exists():                       # the time zones that are known already, or each symbol costs one more request
        folder.mkdir(parents=True, exist_ok=True)
        new = mine.with_suffix(".new")
        new.unlink(missing_ok=True)
        try:
            old, copy = sqlite3.connect(f"{shared.as_uri()}?mode=ro", uri=True), sqlite3.connect(new)
            try:
                old.backup(copy)
            finally:
                old.close()
                copy.close()
            new.replace(mine)
        except sqlite3.Error:
            new.unlink(missing_ok=True)
    yf.set_tz_cache_location(str(folder))


@contextmanager
def _errors_shown() -> Iterator[None]:
    """yfinance hides an error of a request by default and says "possibly delisted" instead."""
    debug = yf.config.debug
    before, debug.hide_exceptions = debug.hide_exceptions, False
    try:
        yield
    finally:
        debug.hide_exceptions = before


def _is_unknown(e: Exception) -> bool:
    """Did Yahoo answer that it has no such symbol, or no bars of it for these days?"""
    if isinstance(e, YFTickerMissingError):
        reason = getattr(e, "yahoo_reason", None)
        return "status_code" not in str(e) and (reason is None or bool(NO_SUCH_DATA.search(reason)))
    return getattr(getattr(e, "response", None), "status_code", None) == 404


def _one(symbol: str, start: str | None) -> tuple[pl.DataFrame | None, pl.DataFrame | None, str | None]:
    """-> bars, actions, why an error lost it. All None: Yahoo has nothing for it."""
    try:
        raw = yf.Ticker(symbol).history(**({"start": start} if start else {"period": "max"}), auto_adjust=False, actions=True, timeout=60)
    except Exception as e:
        return None, None, None if _is_unknown(e) else say(e)
    return (None, None, None) if raw.empty else (*_frame_to_polars(raw, symbol), None)


def download(symbols: Iterable[str], *, start: str | None = "2010-01-01", chunk: int = 40,
             log=print) -> tuple[pl.DataFrame, pl.DataFrame, list[str], dict[str, str]]:
    """-> (bars, actions, symbols without data, symbols that an error lost with its reason). start=None means the full history."""
    symbols = list(dict.fromkeys(symbols))
    bars, actions, nothing, lost = [], [], [], {}
    for i in range(0, len(symbols), chunk):
        batch = symbols[i:i + chunk]
        with _errors_shown(), ThreadPoolExecutor(min(THREADS, len(batch))) as pool:
            answers = list(pool.map(lambda s: _one(s, start), batch))
        for sym, (b, a, why) in zip(batch, answers):
            if why:
                lost[sym] = why
            elif b is None:
                nothing.append(sym)
            else:
                bars.append(b)
                if a is not None:
                    actions.append(a)
        errors = Counter(why for _, _, why in answers if why)
        log(f"    yahoo {min(i + chunk, len(symbols))}/{len(symbols)}: {sum(b is not None for b, _, _ in answers)}/{len(batch)} symbols ok"
            + (f", {errors.total()} lost ({errors.most_common(1)[0][0]})" if errors else ""))
        progress.sub(min(i + chunk, len(symbols)), len(symbols), "yahoo")
    return (pl.concat(bars) if bars else EMPTY_BARS), (pl.concat(actions) if actions else EMPTY_ACTIONS), nothing, lost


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
