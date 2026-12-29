"""Which stored price rows are no prices (rules EMP-R1 to EMP-R3). Pure: a frame goes in, the keys of the empty rows come out.

1. Open, high, low and volume are all 0: the vendor had a close and nothing else. In every price table. A volume of 0 alone says nothing: indices, FX and
   shares that nobody traded have it on real days.
2. A share or an ETF on a weekend day of its market on which no row of that market traded or moved: every one has volume 0, one price for open, high, low
   and close, and that price is the close before. One row that differs, or that has no earlier close to compare with, makes the day a session.

A weekday on which nothing traded stays, although most are public holidays: without a calendar of the exchange it looks the same as a day whose volumes the
vendor lost.
"""

from __future__ import annotations

from datetime import date

import polars as pl

from .universe import MARKET_CURRENCY

TABLES = ("equity_ohlcv_1d", "index_ohlcv_1d", "etf_ohlcv_1d", "fx_ohlcv_1d", "future_ohlcv_1d", "crypto_ohlcv_1d")
BY_SESSION = ("equity_ohlcv_1d", "etf_ohlcv_1d")        # a market is one exchange calendar there, and a trade has a volume
KEY = ["symbol", "date"]
PRICES = ("open", "high", "low", "close")

THU, FRI, SAT, SUN = 4, 5, 6, 7                         # ISO
LONG_AGO = date(1, 1, 1)
# market -> (from this day on, its weekend), the oldest first. Every other market of `MARKET_CURRENCY` has Saturday and Sunday
WEEKENDS = {
    "sa": [(LONG_AGO, (THU, FRI)), (date(2013, 6, 29), (FRI, SAT))],
    "il": [(LONG_AGO, (FRI, SAT)), (date(2026, 1, 5), (SAT, SUN))],
    "eg": [(LONG_AGO, (FRI, SAT))],
}

_ZERO = pl.all_horizontal(pl.col("open", "high", "low", "volume") == 0).fill_null(False)
_FLAT = ((pl.col("volume") == 0) & pl.all_horizontal(pl.col(c) == pl.col("close") for c in PRICES[:3])).fill_null(False)


def _known(rows: pl.LazyFrame, table: str) -> bool:
    """Is it a price table with every column the rule reads? A file that another program wrote may lack some."""
    return table in TABLES and {*KEY, *PRICES, "volume"} <= set(rows.collect_schema().names())


def weekend(market: str) -> pl.Expr | None:
    """Is `date` a weekend day of this market? None: dth does not know its week."""
    if market not in MARKET_CURRENCY:
        return None
    day = pl.col("date")
    out = pl.lit(False)
    for since, days in WEEKENDS.get(market, [(LONG_AGO, (SAT, SUN))]):
        out = pl.when(day >= since).then(day.dt.weekday().is_in(days)).otherwise(out)
    return out


def empty(rows: pl.LazyFrame, table: str, market: str) -> pl.DataFrame:
    """The keys (symbol, date) of the empty rows among all rows that one market has in one table."""
    if not _known(rows, table):
        return pl.DataFrame(schema={"symbol": pl.String, "date": pl.Date})
    found = rows.filter(_ZERO).select(KEY).collect()
    closed = weekend(market) if table in BY_SESSION else None
    if closed is None:
        return found
    quiet = rows.filter(closed).group_by("date").agg((_ZERO | _FLAT).all().alias("quiet")).filter("quiet").select("date").collect()
    if quiet.is_empty():
        return found
    flat = rows.filter(~_ZERO).join(quiet.lazy(), on="date", how="semi").select(*KEY, "close").collect().sort("date")
    before = rows.filter(~_ZERO).join(flat.lazy().select("symbol").unique(), on="symbol", how="semi").select(*KEY, pl.col("close").alias("last")).collect().sort("date")
    repeats = flat.join_asof(before, on="date", by="symbol", strategy="backward", allow_exact_matches=False, check_sortedness=False)
    moved = repeats.filter(pl.col("close").ne_missing(pl.col("last"))).select("date").unique()
    return pl.concat([found, flat.join(moved, on="date", how="anti").select(KEY)])


def without(rows: pl.DataFrame, keys: pl.DataFrame) -> pl.DataFrame:
    """The same rows in the same order, less those with these keys."""
    return rows.join(keys, on=KEY, how="anti", maintain_order="left")


def last_day(rows: pl.LazyFrame, table: str, market: str) -> date | None:
    """The newest day with a real row."""
    top = rows.select(pl.col("date").max()).collect().item()
    if top is None or not _known(rows, table):
        return top
    closed = weekend(market) if table in BY_SESSION else None
    doubtful = _ZERO if closed is None else _ZERO | (closed & _FLAT)
    if rows.filter(pl.col("date") == top).select((~doubtful).any()).collect().item():
        return top                                      # almost always; the rest reads the whole market
    return rows.join(empty(rows, table, market).lazy(), on=KEY, how="anti").select(pl.col("date").max()).collect().item()
