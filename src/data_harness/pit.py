"""Point-in-time helpers. The rule they all enforce:

    a row may influence a decision at date d only if it was publicly available by then.

``decision`` says when on day d the decision is made:
  'close' (default): end of day d  -> a row published any time on day d (UTC date) is usable on d
  'open'           : start of day d -> only rows published on d-1 or earlier are usable on d
``extra_lag_days`` adds a safety margin on top (use it when available_at is an estimate).
"""

from __future__ import annotations

import polars as pl

DEFAULT_FUNDAMENTAL_LAG = {
    "QUARTER": 45, "QUARTER2": 45, "ANNUAL": 90, "ANNUAL2": 90,   # vn vendor statements have no publication time
    "10-Q": 0, "10-K": 0,                                         # us rows have real filing times
}


def _avail_date(avail: pl.Expr, decision: str, extra_lag_days: int) -> pl.Expr:
    d = avail.dt.date()
    if decision == "open":
        d = d + pl.duration(days=1)
    elif decision != "close":
        raise ValueError("decision must be 'close' or 'open'")
    return d + pl.duration(days=extra_lag_days)


def asof_join(left: pl.DataFrame | pl.LazyFrame, right: pl.DataFrame | pl.LazyFrame, *, on: str = "date",
              by: str | list[str] | None = None, right_available: str = "available_at", decision: str = "close",
              extra_lag_days: int = 0, tolerance: str | None = None, suffix: str = "_r") -> pl.DataFrame:
    """Attach to each left row the latest right row that was ALREADY available (by ``right_available``).

    left needs a Date column ``on``; right needs the Datetime column ``right_available`` (rows with null are dropped:
    fill them first, e.g. with ``coalesce``). ``by`` are exact-match keys (e.g. 'symbol').
    """
    l = left.lazy() if isinstance(left, pl.DataFrame) else left
    r = right.lazy() if isinstance(right, pl.DataFrame) else right
    r = r.filter(pl.col(right_available).is_not_null()).with_columns(
        _avail_date(pl.col(right_available), decision, extra_lag_days).alias("__usable_from"))
    out = l.sort(on).join_asof(r.sort("__usable_from"), left_on=on, right_on="__usable_from", by=by,
                               strategy="backward", tolerance=tolerance, suffix=suffix,
                               check_sortedness=False)  # both sides are sorted on the key just above
    return out.drop("__usable_from").collect()


def available_asof(df: pl.DataFrame, t, *, available: str = "available_at", decision: str = "close") -> pl.DataFrame:
    """Rows of ``df`` that were public at date/datetime ``t`` (single cut-off, e.g. for a point-in-time snapshot)."""
    return df.filter(_avail_date(pl.col(available), decision, 0) <= pl.lit(t))


def free_float_asof(panel: pl.DataFrame, free_float: pl.DataFrame, *, index: str, mode: str = "applied",
                    decision: str = "close") -> pl.DataFrame:
    """Attach the free-float factor of ``index`` to a (symbol, date) panel, resolving index MEMBERSHIP at the same time.

    The table holds one complete snapshot per (index, effective_date): every member and its factors. For each date the snapshot
    in force is resolved first, then members are matched, so a stock that left the index gets null factors (a plain as-of join
    by symbol would keep its last factor forever).

    mode='applied': snapshot in force on that date (starts at its effective_date, but never before it was public: 2% of notices
                    were published late). Use for weights / market-cap maths.
    mode='known'  : newest snapshot ANNOUNCED by that date (available_at, falling back to effective_date), possibly not yet in force.
                    Use to trade the announcement or forecast an index review. ``effective_date`` in the result tells when it starts.
    Rows of ``panel`` whose symbol is not in the resolved snapshot keep null factor columns. Never join on a scrape/retrieval time.
    """
    ff = free_float.filter(pl.col("index") == index)
    if ff.is_empty():
        raise ValueError(f"no free_float rows for index '{index}'")
    avail_date = pl.col("available_at").dt.date().fill_null(pl.col("effective_date"))
    if mode == "applied":
        usable = pl.max_horizontal(pl.col("effective_date"), avail_date)
    elif mode == "known":
        usable = avail_date + pl.duration(days=1 if decision == "open" else 0)
    else:
        raise ValueError("mode must be 'applied' or 'known'")
    ff = ff.with_columns(usable.alias("__u")).with_columns(pl.col("__u").max().over("effective_date").alias("__snap_from"))
    snaps = ff.select("effective_date", "__snap_from").unique("effective_date").sort("__snap_from")
    dates = panel.select("date").unique().sort("date")
    in_force = dates.join_asof(snaps, left_on="date", right_on="__snap_from", strategy="backward").select("date", "effective_date")
    members = ff.select("symbol", "effective_date", "free_float_factor", "capping_factor", "index_shares")
    return panel.join(in_force, on="date", how="left").join(members, on=["symbol", "effective_date"], how="left")


def fundamentals_asof(panel: pl.DataFrame, facts: pl.DataFrame, *, concepts: list[str], basis: str | list[str] | None = None,
                      duration: str | None = None, lag_days: dict[str, int] | None = None, decision: str = "close",
                      extra_lag_days: int = 0) -> pl.DataFrame:
    """Wide point-in-time fundamentals: for every (symbol, date) the latest value of each concept that was already public.

    - known_at = available_at when present, else period_end + lag by basis (vn: quarter 45d, annual 90d)
    - keeps the newest PERIOD known (a later filing that only republishes an older comparative does not regress the value);
      restatements of the same period overwrite it from their own publication time.
    - duration: 'quarter' (80-100 days), 'year' (350-380 days), 'instant' (balance sheet) or None (all) for flow facts.
    """
    lags = {**DEFAULT_FUNDAMENTAL_LAG, **(lag_days or {})}
    f = facts.filter(pl.col("concept").is_in(concepts))
    if basis is not None:
        f = f.filter(pl.col("basis").is_in([basis] if isinstance(basis, str) else basis))
    if duration:
        dur = (pl.col("period_end") - pl.col("period_start")).dt.total_days()
        f = f.filter({"quarter": dur.is_between(80, 100), "year": dur.is_between(350, 380),
                      "instant": pl.col("period_start").is_null()}[duration])
    lag = pl.col("basis").replace_strict(lags, default=0, return_dtype=pl.Int64)
    fallback = pl.col("period_end").cast(pl.Datetime("ms")) + pl.duration(days=lag)
    f = f.with_columns(pl.coalesce(pl.col("available_at"), fallback).alias("known_at"))
    f = f.sort("known_at").with_columns(pl.col("period_end").cum_max().over(["symbol", "concept"]).alias("__cm"))
    f = f.filter(pl.col("period_end") == pl.col("__cm"))
    out = panel
    for c in concepts:
        r = f.filter(pl.col("concept") == c).select("symbol", "known_at", pl.col("value").alias(c),
                                                   pl.col("period_end").alias(f"{c}__period_end"))
        r = r.unique(subset=["symbol", "known_at"], keep="last")
        out = asof_join(out, r, by="symbol", right_available="known_at", decision=decision, extra_lag_days=extra_lag_days)
    return out
