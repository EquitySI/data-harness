"""Terminal views over the JSON API: `dth overview`, `dth markets`, `dth watch`, `dth instruments`, `dth macro`, `dth plot`."""

from __future__ import annotations

import shutil
import sys

import polars as pl

from . import api

BLOCKS = "▁▂▃▄▅▆▇█"
RESET, GREEN, RED, DIM, BOLD = "\033[0m", "\033[32m", "\033[31m", "\033[2m", "\033[1m"


def _tty() -> bool:
    return sys.stdout.isatty()


def _c(text: str, code: str) -> str:
    return f"{code}{text}{RESET}" if _tty() else text


def _data(endpoint: str, params: dict | None = None):
    r = api.call(endpoint, params or {})
    if not r["ok"]:
        raise SystemExit(f"dth: {r['error']}")
    return r["data"]


def spark(values: list[float | None], width: int = 40) -> str:
    v = [x for x in values if x is not None]
    if not v:
        return ""
    if len(v) > width:  # average into `width` buckets
        k = len(v) / width
        v = [sum(v[int(i * k):max(int((i + 1) * k), int(i * k) + 1)]) / max(1, len(v[int(i * k):max(int((i + 1) * k), int(i * k) + 1)])) for i in range(width)]
    lo, hi = min(v), max(v)
    if hi == lo:
        return BLOCKS[3] * len(v)
    return "".join(BLOCKS[min(7, int((x - lo) / (hi - lo) * 8))] for x in v)


FILL = " ▁▂▃▄▅▆▇█"


def area_rows(vals: list[float], width: int, height: int) -> list[str]:
    """Area chart as `height` text rows (top first), `min(width, len(vals))` columns wide, eighth-block vertical resolution. The lowest value keeps a sliver."""
    k = len(vals) / width if len(vals) > width else 1
    cols = [vals[min(len(vals) - 1, int((i + 1) * k) - 1) if k > 1 else i] for i in range(min(width, len(vals)))]
    lo, hi = min(cols), max(cols)
    span = (hi - lo) or 1.0
    eighths = [1 + round((v - lo) / span * (height * 8 - 1)) for v in cols]
    return ["".join(FILL[max(0, min(8, e - r * 8))] for e in eighths) for r in range(height - 1, -1, -1)]


def pct(x: float | None) -> str:
    if x is None:
        return "      -"
    s = f"{x:+7.2f}%"
    return _c(s, GREEN if x > 0 else RED if x < 0 else DIM)


def _fmt(x: float) -> str:
    return f"{x:,.2f}" if abs(x) < 1e5 else f"{x:,.0f}"


def overview() -> None:
    o = _data("overview")
    print(_c("dth", BOLD), f" {o['tables_with_data']}/{o['tables']} tables with data, {o['rows']:,} rows, {o['mb']:,.0f} MB, {o['markets']} markets   ({o['data_home']})")
    c = o["counts"]
    print(f"  equities {c['equities']:,}   indices {c['indices']:,}   ETFs {c['etfs']:,}   FX pairs {c['fx_pairs']:,}   futures {c['futures']:,}   "
          f"crypto {c['crypto']:,}   macro series {c['macro_series']:,}")
    print(f"  sources by trust: " + ", ".join(f"{k} {v}" for k, v in sorted(o["trust"].items(), key=lambda kv: -kv[1])))
    print(f"  as of {o['generated_at']}\n")
    print(pl.DataFrame(o["domains"]))
    q = _data("quality")
    stale = [f for f in q["freshness"] if f["stale"]]
    if stale:
        print(_c(f"\n{len(stale)} stale table(s): ", RED) + ", ".join(f"{f['table']} ({f['age_days']}d)" for f in stale) + "   -> dth update")
    print("\nNext: dth watch | dth markets | dth find <words> | dth describe <table> | dth plot <symbol> | dth sql \"...\"   (dth -h for everything)")


def markets(limit: int = 60, query: str | None = None) -> None:
    m = _data("markets")
    if query:
        m = [r for r in m if query.lower() in (r["market"] + " " + r["name"]).lower()]
    df = pl.DataFrame(m, infer_schema_length=None)
    keep = [c for c in ("market", "name", "equities", "indices", "etfs", "fundamentals", "macro_series", "first", "last") if c in df.columns]
    with pl.Config(tbl_rows=limit, tbl_cols=20, tbl_width_chars=200):
        print(df.select(keep).head(limit))
    print(f"{len(m)} markets. Detail: dth instruments --market <code>   dth find <country or topic>")


def watch() -> None:
    w = _data("watch")
    width = shutil.get_terminal_size((100, 20)).columns
    for g in w:
        print(_c(f"\n{g['group']}", BOLD))
        for it in g["items"]:
            line = f"  {it['label']:<26} {_fmt(it['last']):>12}  {pct(it['d1'])} {pct(it['w1'])} {pct(it['m1'])} {pct(it['ytd'])} {pct(it['y1'])}  {it['date']}"
            if width >= 120:
                line += "  " + spark(it["spark"], 24)
            print(line)
    print(_c("\n  columns: last | 1 day | 1 week | 1 month | year to date | 1 year      (dth plot <symbol> for a chart)", DIM))


def instruments(q: str, market: str | None, asset_class: str | None, limit: int) -> None:
    r = _data("instruments", {"q": q, "market": market, "asset_class": asset_class, "limit": limit})
    if not r:
        print("no instrument matches; try dth find <words> (it also searches tables and macro series)")
        return
    with pl.Config(tbl_rows=limit, tbl_cols=12, tbl_width_chars=220, fmt_str_lengths=50):
        print(pl.DataFrame(r, infer_schema_length=None).select("asset_class", "market", "symbol", "name", "exchange", "currency", "table"))


def macro(q: str, market: str | None, topic: str | None, limit: int) -> None:
    r = _data("macro_list", {"q": q, "market": market, "topic": topic, "limit": limit})
    print(f"{r['total']:,} series match" + (f" (showing {limit})" if r["total"] > limit else ""))
    with pl.Config(tbl_rows=limit, tbl_cols=12, tbl_width_chars=220, fmt_str_lengths=55):
        print(pl.DataFrame(r["series"], infer_schema_length=None).select("series_id", "name", "frequency", "unit", "source"))
    print("Chart one:  dth plot --series <series_id>")


def plot(symbol: str | None, series_id: str | None, table: str | None, market: str | None, column: str | None, start: str | None, height: int = 12) -> None:
    if series_id:
        d = _data("macro", {"series_id": series_id, "start": start})
        s, title = d["series"], f"{series_id} - {d['meta']['name']} [{d['meta']['unit']}]"
        col = "value"
    else:
        if not table:
            hits = _data("instruments", {"q": symbol, "market": market, "limit": 20})
            exact = [h for h in hits if h["symbol"].lower() == symbol.lower() and h["table"]] or [h for h in hits if h["table"]]
            if not exact:
                raise SystemExit(f"no price series found for '{symbol}'. Try: dth instruments {symbol}")
            h = exact[0]
            table, market = h["table"], market or h["market"]
            if len(exact) > 1 and exact[0]["symbol"].lower() == symbol.lower():
                print(_c(f"({len(exact)} matches; showing {h['market']}:{h['symbol']} {h['name']} - add --market to choose)", DIM))
            symbol, title = h["symbol"], f"{h['symbol']} - {h['name']} ({table}, {h['market']})"
        else:
            title = f"{symbol} ({table})"
        col = column or "close"
        s = _data("series", {"table": table, "market": market, "symbol": symbol, "columns": col, "start": start})
    y, x = s[col], s["dates"]
    pts = [(d, v) for d, v in zip(x, y) if v is not None]
    if not pts:
        raise SystemExit("no data in that range")
    width = min(shutil.get_terminal_size((100, 20)).columns - 14, 110)
    vals = [v for _, v in pts]
    lo, hi = min(vals), max(vals)
    print(_c(title, BOLD))
    rows = area_rows(vals, width, height)
    for i, line in enumerate(rows):
        lab = _fmt(hi) if i == 0 else _fmt(lo) if i == height - 1 else ""
        print(f"{lab:>12} │{_c(line, GREEN if vals[-1] >= vals[0] else RED)}")
    n = len(rows[0])
    print(f"{'':>12} └{'─' * n}")
    print(f"{'':>13}{pts[0][0]}{pts[-1][0]:>{max(1, n - 10)}}")
    chg = (vals[-1] / vals[0] - 1) * 100 if vals[0] else None
    print(f"  {len(pts):,} points  first {_fmt(vals[0])}  last {_fmt(vals[-1])}  min {_fmt(lo)}  max {_fmt(hi)}  change {pct(chg).strip()}")
