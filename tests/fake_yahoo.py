"""Yahoo as the update meets it: the real yfinance with its real cache, and only the answers to its requests come from here. The rows are made up."""

from __future__ import annotations

import json
from collections import Counter
from datetime import date, datetime, timedelta, timezone

import polars as pl

from dth import refresh, updater
from dth.sources import listings

Bar = tuple[date, float, float, float, float, int]                               # day, open, high, low, close, volume


def last(weekday: int, before: date | None = None) -> date:
    """The newest such weekday (0 = Monday) before today."""
    day = (before or datetime.now(timezone.utc).date()) - timedelta(days=1)
    while day.weekday() != weekday:
        day -= timedelta(days=1)
    return day


def bar(day: date, close: float = 10.0, volume: int = 100) -> Bar:
    return day, close - 1, close + 1, close - 2, close, volume


def zeros(day: date, close: float = 10.0) -> Bar:
    return day, 0.0, 0.0, 0.0, close, 0


def chart(symbol: str, rows: list[Bar] | None) -> dict:
    """What Yahoo sends for a symbol with these rows; None: it does not know the symbol."""
    if rows is None:
        return {"chart": {"result": None, "error": {"code": "Not Found", "description": "No data found, symbol may be delisted"}}}
    columns = list(zip(*sorted(rows)))
    meta = {"exchangeTimezoneName": "UTC", "currency": "USD", "instrumentType": "EQUITY", "validRanges": ["1d", "max"], "priceHint": 2, "symbol": symbol,
            "regularMarketTime": 0, "gmtoffset": 0, "timezone": "UTC", "dataGranularity": "1d", "range": "",
            "currentTradingPeriod": {p: {"start": 0, "end": 0, "timezone": "UTC", "gmtoffset": 0} for p in ("pre", "regular", "post")}}
    quote = dict(zip(("open", "high", "low", "close", "volume"), map(list, columns[1:])))
    stamps = [int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp()) for d in columns[0]]
    return {"chart": {"error": None, "result": [{"meta": meta, "timestamp": stamps, "indicators": {"quote": [quote], "adjclose": [{"adjclose": quote["close"]}]}}]}}


class Answer:
    status_code, url = 200, "https://yahoo.example"

    def __init__(self, body: dict):
        self.body, self.text = body, json.dumps(body)

    def json(self) -> dict:
        return self.body


class NotFound(Exception):
    """An HTTP error of the client that yfinance uses."""

    class response:
        status_code = 404


class Yahoo:
    """`bars`: symbol -> its rows. `errors`: symbol -> the errors that come before the first answer. `asked` counts the requests for bars."""

    def __init__(self, monkeypatch):
        from yfinance.data import YfData

        self.bars: dict[str, list[Bar]] = {}
        self.errors: dict[str, list[Exception]] = {}
        self.asked: Counter[str] = Counter()
        for name in ("get", "cache_get"):
            monkeypatch.setattr(YfData, name, lambda _, url, params=None, timeout=30: self.answer(url, params))

    def answer(self, url: str, params: dict) -> Answer:
        symbol = url.rsplit("/", 1)[1]
        if "/chart/" not in url:                                                 # yfinance looks for the first two unknown symbols elsewhere too
            raise NotFound(f"HTTP Error 404: {symbol}")
        if "range" not in params:                                                # that one only asks for the time zone
            self.asked[symbol] += 1
            if self.errors.get(symbol):
                raise self.errors[symbol].pop(0)
        return Answer(chart(symbol, self.bars.get(symbol)))


def listed(market: str, *symbols: str) -> pl.DataFrame:
    return pl.DataFrame([{"market": market, "symbol": s, "name": s, "sector": None, "exchange": "X", "source": "exchange"} for s in symbols],
                        schema={c: pl.String for c in listings.COLS})


def update(table: str = "equity_ohlcv_1d", only: str = "hu", job: str = "t") -> dict:
    assert table in refresh.JOBS
    return updater.run({"datasets": [table], "only": only}, job_id=job, echo=False, handle_signals=False)
