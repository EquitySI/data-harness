"""Read-only JSON API over the lake, for UIs and scripts.

    dth api <endpoint> ['{"param": "value"}']     one JSON document on stdout:  {"ok": true, "data": ...}
    dth web --api [--port 8787]                    the same endpoints over HTTP on localhost (keeps Python and DuckDB warm)

Every function takes a params dict and returns JSON-ready data. Nothing here writes to the lake directly; the two ACTIONS (update_start, update_cancel) start and stop the downloader. The web dashboard (web/) is a thin client of these
endpoints; so are `dth overview`, `dth markets`, `dth watch`, `dth plot` and `dth tui`.
"""

from __future__ import annotations

import contextlib
import ipaddress
import json
import math
import os
import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from functools import lru_cache
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse

import polars as pl
import yaml

from . import catalog, env, store
from .paths import CACHE_DIR, CATALOG_DIR, DATA_DIR, HOME, SKILLS_DIR
from .schema import all_specs

MAX_ROWS = 5000
PRICE_TABLES = {"equity": "equity_ohlcv_1d", "index": "index_ohlcv_1d", "volatility": "index_ohlcv_1d", "rate": "index_ohlcv_1d", "etf": "etf_ohlcv_1d",
                "fx": "fx_ohlcv_1d", "future": "future_ohlcv_1d", "crypto": "crypto_ohlcv_1d"}


# ------------------------------------------------------------------------------------------------ JSON helpers
def _enc(o: Any):
    if isinstance(o, (datetime, date)):
        return o.isoformat()
    if isinstance(o, Decimal):
        return float(o)
    if isinstance(o, (set, tuple)):
        return list(o)
    raise TypeError(f"not JSON serialisable: {type(o)}")


def _clean(x: Any) -> Any:
    """NaN / inf -> None (JSON has neither), recursively."""
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    return x


def dumps(obj: Any) -> str:
    return json.dumps(_clean(obj), default=_enc, ensure_ascii=False, separators=(",", ":"))


def _rows(df: pl.DataFrame) -> list[dict]:
    return _clean(df.to_dicts())


def _p(params: dict, key: str, default=None):
    v = params.get(key, default)
    return default if v in ("", None) else v


def _list(v) -> list[str] | None:
    if v in (None, ""):
        return None
    return [s for s in (v if isinstance(v, list) else str(v).split(",")) if s != ""]


def _int(params: dict, key: str, default: int, lo: int = 1, hi: int = MAX_ROWS) -> int:
    try:
        return max(lo, min(hi, int(params.get(key, default))))
    except (TypeError, ValueError):
        return default


# ------------------------------------------------------------------------------------------------ reference data
@lru_cache(maxsize=1)
def _catalog_sources() -> dict:
    return yaml.safe_load((CATALOG_DIR / "sources.yaml").read_text()) or {}


def _sources() -> dict:
    from .user_sources import tables

    return _catalog_sources() | tables.sources()


@lru_cache(maxsize=1)
def _watchlist() -> dict:
    return yaml.safe_load((CATALOG_DIR / "watchlist.yaml").read_text())["groups"]


_NAMES: dict[str, str] | None = None
_FIXED = {"eu": "Euro area", "global": "Global", "crypto": "Crypto", "vn": "Vietnam", "us": "United States", "gb": "United Kingdom", "kr": "South Korea",
          "tw": "Taiwan", "hk": "Hong Kong", "ru": "Russia", "ir": "Iran", "sy": "Syria", "ve": "Venezuela", "la": "Laos", "eg": "Egypt"}


def market_names() -> dict[str, str]:
    """market code -> display name. World Bank country list, cached on disk; offline falls back to the built-in names."""
    global _NAMES
    if _NAMES is not None:
        return _NAMES
    f = CACHE_DIR / "country_names.json"
    names: dict[str, str] = {}
    try:
        names = json.loads(f.read_text())
    except (OSError, ValueError):
        try:
            from .sources import http

            ctry = http.get_json("https://api.worldbank.org/v2/country", params={"format": "json", "per_page": 400}, timeout=8)[1]
            names = {c["iso2Code"].lower(): c["name"] for c in ctry if c["region"]["id"] != "NA" and len(c["iso2Code"]) == 2}
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps(names))
        except Exception:
            from .refdata import COUNTRY_ISO

            for k, v in COUNTRY_ISO.items():
                if len(k) > 3:
                    names.setdefault(v, k)
    _NAMES = {**names, **_FIXED}
    return _NAMES


def _has_data() -> bool:
    return DATA_DIR.exists() and any(DATA_DIR.rglob("*.parquet"))


# ------------------------------------------------------------------------------------------------ catalog endpoints
def health(params: dict) -> dict:
    return {"ok": True, "data_home": str(HOME), "has_data": _has_data(), "now": datetime.now(timezone.utc).isoformat(timespec="seconds")}


def healthz(params: dict) -> dict:
    """Liveness for Docker / Traefik: touches no data, answers in microseconds."""
    return {"status": "ok"}


def _table_stats(tid: str) -> dict:
    t = catalog.stats().get("tables", {}).get(tid, {})
    parts = t.get("partitions", {})
    mins = [p["min"] for p in parts.values() if p.get("min")]
    maxs = [p["max"] for p in parts.values() if p.get("max")]
    return {"rows": t.get("rows", 0), "partitions": len(parts), "mb": round(sum(p.get("mb", 0) for p in parts.values()), 1),
            "symbols": sum(p.get("symbols") or 0 for p in parts.values()), "from": min(mins) if mins else None, "to": max(maxs) if maxs else None}


def _trust(source_ids: list[str]) -> list[dict]:
    src = _sources()
    return [{"id": i, "name": src.get(i, {}).get("name", i), "trust": src.get(i, {}).get("trust", "unknown"), "url": src.get(i, {}).get("url")} for i in source_ids]


def tables(params: dict) -> list[dict]:
    out = []
    for tid, s in all_specs().items():
        if _p(params, "domain") and s.domain != params["domain"]:
            continue
        out.append({"id": tid, "title": s.title, "domain": s.domain, "freq": s.freq, "grain": s.grain, "partition": s.partition,
                    "time_column": s.time.get("column"), "time_kind": s.time.get("kind"), "skills": s.skills, "tags": s.tags,
                    "sources": _trust(s.sources), "columns": len(s.columns), **_table_stats(tid)})
    from .refresh import ALIASES, SNAPSHOT_ONLY, jobs

    known = jobs()
    for r in out:
        r["updatable"] = r["id"] in known or r["id"] in ALIASES
        r["update_note"] = SNAPSHOT_ONLY.get(r["id"])
        r["age_days"], r["stale"] = _age(r)
    return sorted(out, key=lambda r: (r["domain"], r["id"]))


FRESH_DAYS = {"1d": 5, "1w": 10, "8h": 2, "1m": 45}


def _age(t: dict) -> tuple[int | None, bool]:
    """Days since the newest data point, and whether that is later than the table's cadence allows (event and snapshot tables are never stale)."""
    if not t.get("to") or t.get("time_kind") == "static":
        return None, False
    try:
        age = (date.today() - date.fromisoformat(str(t["to"])[:10])).days
    except ValueError:
        return None, False
    limit = FRESH_DAYS.get(t.get("freq"))
    return max(age, 0), bool(limit and age > limit)


def table(params: dict) -> dict:
    tid = params["id"]
    s = store.spec_of(tid)
    st = catalog.stats().get("tables", {}).get(tid, {})
    parts = [{"partition": k, **v} for k, v in sorted(st.get("partitions", {}).items(), key=lambda kv: -(kv[1].get("rows") or 0))]
    return {"id": tid, "title": s.title, "domain": s.domain, "description": s.description, "freq": s.freq, "grain": s.grain, "partition": s.partition,
            "path": f"{s.dir_name}/" + (f"{s.partition}=<{s.partition}>/part.parquet" if s.partition else "part.parquet"),
            "time": s.time, "refresh": s.refresh, "caveats": s.caveats, "see_also": s.see_also, "skills": s.skills, "tags": s.tags,
            "fks": s.fks, "checks": [c.get("name") or c.get("type") or str(c)[:60] for c in s.checks],
            "columns": [{"name": c.name, "type": c.type, "unit": c.unit, "desc": c.desc, "note": c.note, "key": c.name in s.grain} for c in s.columns],
            "sources": _trust(s.sources), "partitions_detail": parts, **_table_stats(tid)}


def search(params: dict) -> list[dict]:
    q = str(_p(params, "q", "")).strip()
    if not q:
        return []
    return _rows(catalog.find(q, limit=_int(params, "limit", 25, 1, 100)))


def sources(params: dict) -> list[dict]:
    used: dict[str, list[str]] = {}
    for tid, s in all_specs().items():
        for x in s.sources:
            used.setdefault(x, []).append(tid)
    return [{"id": k, "name": v.get("name", k), "trust": v.get("trust", "unknown"), "url": v.get("url"), "provides": v.get("provides"), "auth": v.get("auth", "none"),
             "env": v.get("env", []), "terms": v.get("terms"), "cadence": v.get("cadence"), "notes": v.get("notes"), "tables": used.get(k, [])}
            for k, v in _sources().items()]


# ------------------------------------------------------------------------------------------------ overview / markets
def overview(params: dict) -> dict:
    st = catalog.stats()
    tbl = tables({})
    doms: dict[str, dict] = {}
    for t in tbl:
        d = doms.setdefault(t["domain"], {"domain": t["domain"], "tables": 0, "rows": 0, "mb": 0.0})
        d["tables"] += 1
        d["rows"] += t["rows"]
        d["mb"] = round(d["mb"] + t["mb"], 1)
    by_id = {t["id"]: t for t in tbl}
    sym = lambda t: by_id.get(t, {}).get("symbols", 0)  # noqa: E731
    markets = set()
    for tid, s in all_specs().items():
        if s.partition == "market":
            markets |= set(st.get("tables", {}).get(tid, {}).get("partitions", {}))
    macro_series = by_id.get("macro_series_meta", {}).get("rows", 0)
    return {"generated_at": st.get("generated_at"), "tables": len(tbl), "tables_with_data": sum(1 for t in tbl if t["rows"]), "rows": sum(t["rows"] for t in tbl),
            "mb": round(sum(t["mb"] for t in tbl), 1), "markets": len(markets - {"global", "crypto"}), "domains": sorted(doms.values(), key=lambda d: -d["rows"]),
            "counts": {"equities": sym("equity_ohlcv_1d"), "indices": sym("index_ohlcv_1d"), "etfs": sym("etf_ohlcv_1d"), "fx_pairs": sym("fx_ohlcv_1d"),
                       "futures": sym("future_ohlcv_1d"), "crypto": sym("crypto_ohlcv_1d"), "macro_series": macro_series},
            "has_data": _has_data(), "data_home": str(HOME), "trust": _trust_mix()}


def _trust_mix() -> dict[str, int]:
    mix: dict[str, int] = {}
    src = _sources()
    used = {x for s in all_specs().values() for x in s.sources}
    for i in used:
        t = src.get(i, {}).get("trust", "unknown")
        mix[t] = mix.get(t, 0) + 1
    return mix


MARKET_TABLES = [("equity_ohlcv_1d", "equities"), ("index_ohlcv_1d", "indices"), ("etf_ohlcv_1d", "etfs"), ("fundamental_facts", "fundamentals"),
                 ("free_float", "free_float"), ("foreign_flow_1d", "flows")]


def markets(params: dict) -> list[dict]:
    st = catalog.stats().get("tables", {})
    names = market_names()
    rows: dict[str, dict] = {}
    for tid, label in MARKET_TABLES:
        for m, p in st.get(tid, {}).get("partitions", {}).items():
            r = rows.setdefault(m, {"market": m, "name": names.get(m, m.upper()), "first": None, "last": None})
            r[label] = p.get("symbols") or 0
            if label in ("equities", "indices"):
                r["first"] = min(filter(None, [r["first"], p.get("min")]), default=None)
                r["last"] = max(filter(None, [r["last"], p.get("max")]), default=None)
    if "macro_series_meta" in all_specs() and store.partition_files("macro_series_meta"):
        m = store.load("macro_series_meta").group_by("market").len()
        for mk, n in m.iter_rows():
            r = rows.setdefault(mk, {"market": mk, "name": names.get(mk, mk.upper()), "first": None, "last": None})
            r["macro_series"] = n
    for tid in ("commodity_positioning_1w", "positioning_1w", "yield_curve_1d", "central_bank_comms", "filings"):
        for m, p in st.get(tid, {}).get("partitions", {}).items():
            rows.setdefault(m, {"market": m, "name": names.get(m, m.upper()), "first": None, "last": None})[tid] = p.get("rows") or 0
    out = list(rows.values())
    for r in out:
        r["datasets"] = sum(1 for k, v in r.items() if k not in ("market", "name", "first", "last") and v)
    return sorted(out, key=lambda r: (-(r.get("equities") or 0), -r["datasets"], r["market"]))


# ------------------------------------------------------------------------------------------------ instruments / rows / series
def instruments(params: dict) -> list[dict]:
    q = str(_p(params, "q", "")).lower().split()
    df = store.load("instruments")
    if _p(params, "market"):
        df = df.filter(pl.col("market").is_in(_list(params["market"])))
    if _p(params, "asset_class"):
        df = df.filter(pl.col("asset_class").is_in(_list(params["asset_class"])))
    if q:
        text = pl.concat_str([pl.col(c).fill_null("") for c in ("symbol", "name", "sector", "exchange", "category")], separator=" ").str.to_lowercase()
        for w in q:
            df = df.filter(text.str.contains(w, literal=True))
    df = df.with_columns(pl.col("asset_class").replace_strict(PRICE_TABLES, default=None).alias("table"))
    exact = pl.col("symbol").str.to_lowercase().is_in(q) if q else pl.col("symbol").is_null()
    df = df.sort(exact, pl.col("asset_class") != "equity", pl.col("symbol"), descending=[True, False, False])
    return _rows(df.select("asset_class", "market", "symbol", "name", "exchange", "sector", "currency", "table").head(_int(params, "limit", 50, 1, 500)))


def _filters(params: dict) -> dict:
    f = {}
    for item in _list(params.get("filter")) or []:
        k, _, v = item.partition("=")
        if k and v:
            f[k] = v.split("|")
    return f


# ---- filters shared by rows / stats / distributions: one place builds the WHERE clause, so the SQL shown to the user is exactly what ran
NUMERIC = {"f64", "i64", "i32"}
OPS = {"eq": "=", "ne": "<>", "gt": ">", "ge": ">=", "lt": "<", "le": "<="}
SYMBOLS = {"=": "eq", "!=": "ne", "<>": "ne", ">": "gt", ">=": "ge", "<": "lt", "<=": "le", "~": "contains"}
_COND = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*(>=|<=|!=|<>|=|>|<|~|\s+in\s+|\s+is\s+not\s+null\s*$|\s+is\s+null\s*$)\s*(.*?)\s*$", re.I)


def parse_condition(text: str) -> dict:
    """'close>=100' / 'symbol in AAPL,MSFT' / 'name~bank' / 'sector is null' / 'sector is not null' -> {col, op, value} (the same shape the web form sends)."""
    m = _COND.match(text)
    if not m:
        raise ValueError(f"cannot read the condition '{text}': write column OP value, OP is one of = != > >= < <= ~ (contains) in, 'is null', 'is not null'")
    col, op, val = m.group(1), m.group(2).strip().lower(), m.group(3)
    op = {"in": "in", "is null": "null", "is not null": "notnull"}.get(re.sub(r"\s+", " ", op), None) or SYMBOLS[op]
    return {"col": col, "op": op, "value": val}


def _ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


_NUMBER = re.compile(r"[+-]?([0-9]+\.?[0-9]*|\.[0-9]+)([eE][+-]?[0-9]+)?")


def _literal(col, value: str) -> str:
    v = str(value).strip()
    if col.type in NUMERIC:
        digits = v.replace(",", "")
        if not _NUMBER.fullmatch(digits):
            raise ValueError(f"'{value}' is not a number (column {col.name} is {col.type})")
        return digits
    if col.type == "bool":
        if v.lower() not in ("true", "false", "1", "0"):
            raise ValueError(f"'{value}' is not true/false (column {col.name})")
        return "true" if v.lower() in ("true", "1") else "false"
    return "'" + v.replace("'", "''") + "'"


def where_clauses(spec, params: dict) -> list[str]:
    """SQL conditions for market / symbols / start / end / filter (legacy `col=a|b`) / where (list of conditions as text or {col, op, value})."""
    cols = {c.name: c for c in spec.columns}
    out: list[str] = []

    def one_of(name: str, vals: list[str] | None) -> None:
        if vals:
            if name not in cols:
                raise KeyError(f"'{name}' is not a column of {spec.id}: {spec.names}")
            out.append(f"{_ident(name)} IN ({', '.join(_literal(cols[name], v) for v in vals)})")

    one_of("market", _list(params.get("market")))
    one_of("symbol", _list(params.get("symbols") or params.get("symbol")))
    tcol = spec.time.get("column")
    if tcol and _p(params, "start"):
        out.append(f"{_ident(tcol)} >= {_literal(cols[tcol], str(params['start'])[:10] if cols[tcol].type in ('date', 'datetime') else params['start'])}")
    if tcol and _p(params, "end"):
        out.append(f"{_ident(tcol)} <= {_literal(cols[tcol], str(params['end'])[:10] if cols[tcol].type in ('date', 'datetime') else params['end'])}")
    for item in _list(params.get("filter")) or []:
        k, _, v = item.partition("=")
        if k and v:
            one_of(k, v.split("|"))
    for c in params.get("where") or []:
        c = parse_condition(c) if isinstance(c, str) else c
        name, op, val = c.get("col"), c.get("op"), str(c.get("value", ""))
        if not name:
            continue
        if name not in cols:
            raise KeyError(f"'{name}' is not a column of {spec.id}: {', '.join(spec.names)}")
        col, ident = cols[name], _ident(name)
        if op in OPS:
            if val == "":
                continue
            out.append(f"{ident} {OPS[op]} {_literal(col, val)}")
        elif op == "contains":
            if val != "":
                out.append(f"lower(cast({ident} AS VARCHAR)) LIKE '%' || lower({_literal(type('C', (), {'type': 'str', 'name': name}), val)}) || '%'")
        elif op == "in":
            vals = [v for v in re.split(r"[,|]", val) if v.strip()]
            if vals:
                out.append(f"{ident} IN ({', '.join(_literal(col, v) for v in vals)})")
        elif op == "null":
            out.append(f"{ident} IS NULL")
        elif op == "notnull":
            out.append(f"{ident} IS NOT NULL")
        else:
            raise ValueError(f"unknown operator '{op}' (eq ne gt ge lt le contains in null notnull)")
    return out


def _where_sql(clauses: list[str]) -> str:
    return (" WHERE " + " AND ".join(clauses)) if clauses else ""


def rows(params: dict) -> dict:
    """Rows of one dataset with filters (market, symbols, start, end, where = list of conditions), sorting and paging. Also returns the SQL that was run."""
    tid = params["table"]
    s = store.spec_of(tid)
    want = [c for c in (_list(params.get("columns")) or s.names) if c in s.names]
    clauses = where_clauses(s, params)
    tcol = s.time.get("column")
    sort = _p(params, "sort")
    if sort and sort not in s.names:
        raise KeyError(f"cannot sort by '{sort}': not a column of {tid}")
    direction = str(params.get("dir") or params.get("order") or ("asc" if sort else "desc")).lower()
    order = ""
    if sort:
        order = f" ORDER BY {_ident(sort)} {'DESC' if direction == 'desc' else 'ASC'} NULLS LAST"
    elif tcol and direction != "none":
        order = f" ORDER BY {_ident(tcol)} {'ASC' if direction == 'asc' else 'DESC'} NULLS LAST"
    limit, offset = _int(params, "limit", 100), _int(params, "offset", 0, 0, 10**9)
    where = _where_sql(clauses)
    total = store.api_sql(f"SELECT count(*) AS n FROM {tid}{where}")["n"][0]
    df = store.api_sql(f"SELECT {', '.join(_ident(c) for c in want)} FROM {tid}{where}{order} LIMIT {limit} OFFSET {offset}")
    shown = f"SELECT * FROM {tid}{where}{order} LIMIT {limit}" + (f" OFFSET {offset}" if offset else "")
    return {"table": tid, "total": int(total), "returned": df.height, "offset": offset, "columns": [{"name": c, "type": str(df.schema[c])} for c in df.columns],
            "rows": _rows(df), "sql": shown}


def _signature(tid: str) -> str:
    fs = store.partition_files(tid)
    return f"{len(fs)}:{sum(f.stat().st_size for f in fs)}:{max((int(f.stat().st_mtime) for f in fs), default=0)}"


def table_stats(params: dict) -> dict:
    """Per-column profile of a dataset (non-null share, distinct, min, max, mean, quartiles), rows per partition and rows per year. Cached until the files change."""
    tid = params["id"]
    s = store.spec_of(tid)
    clauses = where_clauses(s, {"market": params.get("market")})
    key = re.sub(r"[^A-Za-z0-9_-]", "_", f"{tid}__{_p(params, 'market', 'all')}")
    cache = CACHE_DIR / "table_stats" / f"{key}.json"
    sig = _signature(tid)
    try:
        c = json.loads(cache.read_text())
        if c.get("sig") == sig:
            return c["data"]
    except (OSError, ValueError):
        pass
    sel = ["count(*) AS n"]
    for i, c in enumerate(s.columns):
        q = _ident(c.name)
        sel += [f"count({q}) AS nn{i}", f"approx_count_distinct({q}) AS d{i}", f"cast(min({q}) AS VARCHAR) AS mn{i}", f"cast(max({q}) AS VARCHAR) AS mx{i}"]
        if c.type in NUMERIC:
            sel += [f"avg({q}) AS av{i}", f"stddev_samp({q}) AS sd{i}", f"approx_quantile({q}, 0.25) AS q1{i}", f"approx_quantile({q}, 0.5) AS q2{i}", f"approx_quantile({q}, 0.75) AS q3{i}"]
    r = store.api_sql(f"SELECT {', '.join(sel)} FROM {tid}{_where_sql(clauses)}").row(0, named=True)
    n = int(r["n"])
    cols = []
    for i, c in enumerate(s.columns):
        nn = int(r[f"nn{i}"] or 0)
        cols.append({"name": c.name, "type": c.type, "key": c.name in s.grain, "non_null": nn, "null_pct": round(100 * (1 - nn / n), 2) if n else None,
                     "distinct": int(r[f"d{i}"] or 0), "min": r[f"mn{i}"], "max": r[f"mx{i}"],
                     **({"mean": r[f"av{i}"], "std": r[f"sd{i}"], "p25": r[f"q1{i}"], "p50": r[f"q2{i}"], "p75": r[f"q3{i}"]} if c.type in NUMERIC else {})})
    tcol = s.time.get("column")
    by_year = []
    if tcol and any(c.name == tcol and c.type in ("date", "datetime") for c in s.columns):
        by_year = [{"year": int(y), "rows": int(k)} for y, k in store.api_sql(f"SELECT year({_ident(tcol)}) AS y, count(*) AS k FROM {tid}{_where_sql(clauses)} GROUP BY 1 ORDER BY 1").iter_rows() if y]
    st = catalog.stats().get("tables", {}).get(tid, {}).get("partitions", {})
    by_part = sorted(({"partition": k, "rows": v.get("rows") or 0, "symbols": v.get("symbols")} for k, v in st.items()), key=lambda x: -x["rows"])
    data = _clean({"id": tid, "market": _p(params, "market"), "rows": n, "columns": cols, "by_year": by_year, "by_partition": by_part, "time_column": tcol})
    if not n:                      # no file for a market that is not there
        return data
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps({"sig": sig, "data": data}))
    except OSError:
        pass
    return data


def column_dist(params: dict) -> dict:
    """Distribution of one column: histogram (numbers, 1st-99th percentile), top values (text, flags) or rows per year (dates)."""
    tid, name = params["id"], params["column"]
    s = store.spec_of(tid)
    col = next((c for c in s.columns if c.name == name), None)
    if col is None:
        raise KeyError(f"'{name}' is not a column of {tid}")
    clauses = where_clauses(s, {"market": params.get("market")})
    where, q = _where_sql(clauses), _ident(name)
    head = store.api_sql(f"SELECT count(*) AS n, count({q}) AS nn, approx_count_distinct({q}) AS d FROM {tid}{where}").row(0, named=True)
    out = {"id": tid, "column": name, "type": col.type, "total": int(head["n"]), "nulls": int(head["n"] - head["nn"]), "distinct": int(head["d"])}
    if col.type in NUMERIC:
        bins = _int(params, "bins", 30, 5, 100)
        r = store.api_sql(f"SELECT approx_quantile({q}, 0.01) AS lo, approx_quantile({q}, 0.99) AS hi, min({q}) AS mn, max({q}) AS mx FROM {tid}{where}").row(0, named=True)
        lo, hi = r["lo"], r["hi"]
        if lo is None:
            return {**out, "kind": "numeric", "bins": [], "range": None}
        if hi <= lo:
            lo, hi = r["mn"], r["mx"]
        if hi <= lo:
            return {**out, "kind": "numeric", "bins": [{"lo": lo, "hi": hi, "n": int(head["nn"])}], "range": [lo, hi], "below": 0, "above": 0}
        w = (hi - lo) / bins
        cond = f"{q} IS NOT NULL" if not clauses else " AND ".join(clauses + [f"{q} IS NOT NULL"])
        counts = store.api_sql(f"SELECT least(cast(floor(({q} - {lo}) / {w}) AS INTEGER), {bins - 1}) AS b, count(*) AS k FROM {tid} WHERE {cond} AND {q} >= {lo} AND {q} <= {hi} GROUP BY 1")
        by = dict(counts.iter_rows())
        below = store.api_sql(f"SELECT count(*) AS k FROM {tid} WHERE {cond} AND {q} < {lo}")["k"][0]
        above = store.api_sql(f"SELECT count(*) AS k FROM {tid} WHERE {cond} AND {q} > {hi}")["k"][0]
        return _clean({**out, "kind": "numeric", "range": [lo, hi], "below": int(below), "above": int(above),
                       "bins": [{"lo": lo + i * w, "hi": lo + (i + 1) * w, "n": int(by.get(i, 0))} for i in range(bins)], "min": r["mn"], "max": r["mx"]})
    if col.type in ("date", "datetime"):
        yr = store.api_sql(f"SELECT year({q}) AS y, count(*) AS k FROM {tid}{where} GROUP BY 1 ORDER BY 1")
        return {**out, "kind": "years", "values": [{"value": str(int(y)), "n": int(k)} for y, k in yr.iter_rows() if y is not None]}
    top = _int(params, "top", 20, 3, 100)
    tv = store.api_sql(f"SELECT cast({q} AS VARCHAR) AS v, count(*) AS k FROM {tid}{where} GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT {top}")
    shown = int(tv["k"].sum()) if tv.height else 0
    return {**out, "kind": "categorical", "values": [{"value": v, "n": int(k)} for v, k in tv.iter_rows() if v is not None], "other": max(0, int(head["nn"]) - shown)}


def _default_cols(tid: str) -> list[str]:
    names = store.spec_of(tid).names
    return [c for c in ("close", "adj_close", "volume") if c in names] or [c for c in names if c in ("value", "mm_net", "rate", "ownership_pct", "free_float_pct")][:1]


def series(params: dict) -> dict:
    """Column-oriented time series for charts: {dates:[...], <column>:[...]}."""
    tid = params["table"]
    s = store.spec_of(tid)
    tcol = s.time.get("column") or "date"
    cols = _list(params.get("columns")) or _default_cols(tid)
    flt = _filters(params)
    if tid == "macro_series" and _p(params, "series_id"):
        flt["series_id"] = [params["series_id"]]
    lf = store.scan(tid, market=_list(params.get("market")), symbols=_list(params.get("symbol")), start=_p(params, "start"), end=_p(params, "end"), **flt)
    df = lf.select([tcol] + cols).drop_nulls(tcol).sort(tcol).collect()
    n, cap = df.height, _int(params, "max_points", 2500, 50, 20000)
    step = max(1, math.ceil(n / cap))
    if step > 1:
        df = df.gather_every(step)
    out = {"table": tid, "points": n, "step": step, "dates": [v.isoformat() for v in df[tcol].to_list()]}
    for c in cols:
        out[c] = _clean(df[c].to_list())
    if len(df):
        last = df.row(-1, named=True)
        out["last"] = {k: v for k, v in last.items() if k != tcol}
        out["last_date"] = out["dates"][-1]
    return out


def _closes(item: dict, start: str | None) -> pl.DataFrame:
    col = item.get("column") or ("adj_close" if "adj_close" in store.spec_of(item["table"]).names else "close")
    flt = {"series_id": [item["series_id"]]} if item["table"] == "macro_series" else {}
    tcol = store.spec_of(item["table"]).time.get("column") or "date"
    sym = None if item["table"] == "macro_series" else item["symbol"]
    df = store.scan(item["table"], market=_list(item.get("market")), symbols=sym, start=start, **flt).select(tcol, col).drop_nulls().collect()
    if item["table"] != "macro_series":
        df = df.filter(pl.col(col) > 0)
    return df.rename({tcol: "date", col: "v"}).with_columns(pl.col("date").cast(pl.Date)).unique("date").sort("date")


def compare(params: dict) -> dict:
    """Overlay of 2-6 series rebased to 100 at the first common date, return correlations and the lead-lag profile of the first pair."""
    items = params["items"]
    start = _p(params, "start")
    frames = []
    for i, it in enumerate(items[:6]):
        d = _closes(it, start)
        if d.is_empty():
            raise ValueError(f"no data for {it}")
        frames.append(d.rename({"v": f"s{i}"}))
    j = frames[0]
    for f in frames[1:]:
        j = j.join(f, on="date", how="full", coalesce=True)
    j = j.sort("date")
    names = [f"s{i}" for i in range(len(frames))]
    common = j.drop_nulls(names)
    if common.height < 20:
        raise ValueError("fewer than 20 dates in common")
    rebased = {n: _clean((common[n] / common[n][0] * 100).to_list()) for n in names}
    ret = common.select([pl.col(n).log().diff().alias(n) for n in names]).drop_nulls()
    corr = [[_clean(ret.select(pl.corr(a, b)).item()) for b in names] for a in names]
    out: dict[str, Any] = {"dates": [d.isoformat() for d in common["date"].to_list()], "rebased": rebased, "names": names, "corr": corr, "common_days": common.height}
    if len(names) >= 2:
        a, b = ret["s0"].to_numpy(), ret["s1"].to_numpy()
        lags = []
        for k in range(-20, 21):
            x, y = (a[:len(a) - k], b[k:]) if k >= 0 else (a[-k:], b[:len(b) + k])
            lags.append({"lag": k, "corr": _clean(float(pl.DataFrame({"x": x, "y": y}).select(pl.corr("x", "y")).item())) if len(x) > 30 else None})
        out["lead_lag"] = lags  # lag k > 0: series 1 follows series 0 by k observations
    return out


def relations(params: dict) -> dict:
    """Pairwise relations inside a basket of 2-30 series: correlation of daily returns (pairwise-complete) and the lead-lag profile of every pair.

    Exploration, not evidence: calendar-day alignment makes a lag of 1 between regions (Asia closes before the US) partly a time-zone artefact.
    """
    import numpy as np

    items = params["items"][:30]
    start = _p(params, "start")
    maxlag = _int(params, "max_lag", 5, 1, 20)
    rets: dict[str, pl.DataFrame] = {}
    labels = []
    for it in items:
        label = it.get("label") or it.get("symbol") or it.get("series_id")
        d = _closes(it, start)
        if d.height < 30:
            continue
        labels.append(label)
        rets[label] = d.select("date", (pl.col("v") / pl.col("v").shift(1) - 1).alias(label) if it["table"] != "macro_series" else pl.col("v").diff().alias(label)).drop_nulls()
    if len(labels) < 2:
        raise ValueError("need at least two series with data")
    j = rets[labels[0]]
    for lb in labels[1:]:
        j = j.join(rets[lb], on="date", how="full", coalesce=True)
    j = j.sort("date")
    X = j.select(labels).to_numpy().astype(float)
    n = len(labels)
    corr = [[None] * n for _ in range(n)]
    pairs = []
    for a in range(n):
        corr[a][a] = 1.0
        for b in range(a + 1, n):
            x, y = X[:, a], X[:, b]
            m = ~(np.isnan(x) | np.isnan(y))
            if m.sum() < 30:
                continue
            c0 = float(np.corrcoef(x[m], y[m])[0, 1])
            corr[a][b] = corr[b][a] = c0
            best_k, best_c = None, 0.0  # strongest correlation at a non-zero lag: lag k > 0 = b follows a by k observations
            for k in range(-maxlag, maxlag + 1):
                if k == 0:
                    continue
                xa, yb = (x[:len(x) - k], y[k:]) if k > 0 else (x[-k:], y[:len(y) + k])
                mk = ~(np.isnan(xa) | np.isnan(yb))
                if mk.sum() >= 30:
                    ck = float(np.corrcoef(xa[mk], yb[mk])[0, 1])
                    if best_k is None or abs(ck) > abs(best_c):
                        best_k, best_c = k, ck
            pairs.append({"a": labels[a], "b": labels[b], "ia": a, "ib": b, "corr": c0, "n": int(m.sum()), "best_lag": best_k, "best_lag_corr": best_c if best_k else None,
                          "lag_beats_same_day": bool(best_k and abs(best_c) > abs(c0))})
    pairs.sort(key=lambda p: -abs(p["corr"]))
    used = [{k: it.get(k) for k in ("table", "market", "symbol", "series_id", "label")} for it in items]
    return {"labels": labels, "corr": corr, "pairs": pairs, "days": j.height, "start": str(j["date"][0]), "end": str(j["date"][-1]), "items": used, "max_lag": maxlag}


def watch(params: dict) -> list[dict]:
    """Headline series: last value, changes over 1d / 1w / 1m / ytd / 1y and a sparkline of the last ~120 observations."""
    out = []
    since = date.today() - timedelta(days=400)
    for group, items in _watchlist().items():
        entries = []
        for label, tid, market, symbol in items:
            try:
                df = store.scan(tid, market=market, symbols=symbol, start=since, columns=["date", "close"]).drop_nulls().sort("date").collect()
            except Exception:
                continue
            if df.height < 2:
                continue
            closes, dates = df["close"].to_list(), df["date"].to_list()
            last, d1 = closes[-1], dates[-1]

            def chg(days: int):
                ref = [c for c, d in zip(closes, dates) if d <= d1 - timedelta(days=days)]
                return (last / ref[-1] - 1) * 100 if ref and ref[-1] else None

            ytd = [c for c, d in zip(closes, dates) if d < date(d1.year, 1, 1)]
            entries.append({"label": label, "table": tid, "market": market, "symbol": symbol, "last": last, "date": d1,
                            "d1": (last / closes[-2] - 1) * 100 if closes[-2] else None, "w1": chg(7), "m1": chg(30), "y1": chg(365),
                            "ytd": (last / ytd[-1] - 1) * 100 if ytd and ytd[-1] else None, "spark": closes[-120:]})
        out.append({"group": group, "items": entries})
    return _clean(out)


# ------------------------------------------------------------------------------------------------ macro
def macro_list(params: dict) -> dict:
    df = store.load("macro_series_meta")
    for k in ("market", "topic", "source", "frequency"):
        if _p(params, k):
            df = df.filter(pl.col(k).is_in(_list(params[k])))
    q = str(_p(params, "q", "")).lower().split()
    if q:
        text = pl.concat_str([pl.col(c).fill_null("") for c in ("series_id", "name", "topic", "source", "description")], separator=" ").str.to_lowercase()
        for w in q:
            df = df.filter(text.str.contains(w, literal=True))
    facets = {k: _rows(df.group_by(k).len().sort("len", descending=True).head(40).rename({k: "value", "len": "n"})) for k in ("topic", "source", "frequency")}
    return {"total": df.height, "facets": facets, "series": _rows(df.sort("series_id").head(_int(params, "limit", 100, 1, 1000)))}


def macro(params: dict) -> dict:
    sid = params["series_id"]
    meta = store.load("macro_series_meta", series_id=sid)
    if meta.is_empty():
        raise KeyError(f"unknown series '{sid}'. Try: dth find <words>")
    mk = meta["market"][0]
    return {"meta": _rows(meta)[0], "series": series({"table": "macro_series", "series_id": sid, "market": mk, "columns": "value", "start": params.get("start")})}


# ------------------------------------------------------------------------------------------------ SQL (read-only)
_FORBIDDEN = re.compile(r"\b(attach|detach|copy|export|import|install|load|pragma|call|set|create|drop|alter|insert|update|delete|truncate|vacuum|checkpoint|"
                        r"read_[a-z_]+|glob|write_[a-z_]+|parquet_[a-z_]+|sniff_csv|getenv|current_setting|duckdb_[a-z_]+)\b", re.I)


def check_sql(query: str) -> str:
    """The query without its last semicolon. An early, clear message for what is no read; store.api_sql decides what a query may do."""
    q = query.strip().rstrip(";").strip()
    if not q or ";" in q:
        raise ValueError("one statement at a time")
    if not re.match(r"^(select|with|from|describe|show|summarize|explain)\b", q, re.I):
        raise ValueError("read-only: the statement must start with SELECT, WITH, FROM, DESCRIBE, SHOW or SUMMARIZE")
    stripped = re.sub(r"'[^']*'", "''", q)  # string literals may contain any word
    bad = _FORBIDDEN.search(stripped)
    if bad:
        raise ValueError(f"'{bad.group(0)}' is not allowed in a read-only query (tables are views named like their ids; see Catalog)")
    return q


def sql(params: dict) -> dict:
    q = check_sql(str(params.get("query", "")))
    limit = _int(params, "limit", 1000)
    df = store.api_sql(f"SELECT * FROM ({q}\n) LIMIT {limit + 1}")
    more = df.height > limit
    df = df.head(limit)
    return {"columns": [{"name": c, "type": str(df.schema[c])} for c in df.columns], "rows": _rows(df), "returned": df.height, "truncated": more}


# ------------------------------------------------------------------------------------------------ skills / quality


def _skill_meta(d) -> dict:
    txt = (d / "SKILL.md").read_text()
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", txt, re.S)
    fm = yaml.safe_load(m.group(1)) if m else {}
    return {"name": d.name, "description": (fm or {}).get("description", ""), "body": m.group(2) if m else txt, "data": (d / "scripts" / "update.py").exists()}


def skills(params: dict) -> list[dict]:
    out = []
    for d in sorted(SKILLS_DIR.glob("*/SKILL.md")):
        m = _skill_meta(d.parent)
        out.append({k: m[k] for k in ("name", "description", "data")})
    return out


def skill(params: dict) -> dict:
    name = re.sub(r"[^a-z0-9-]", "", str(params["name"]))
    d = SKILLS_DIR / name
    if not (d / "SKILL.md").exists():
        raise KeyError(f"unknown skill '{name}'")
    m = _skill_meta(d)
    refs = {f.name: f.read_text() for f in sorted((d / "references").glob("*.md"))} if (d / "references").exists() else {}
    return {**m, "references": refs}


def quality(params: dict) -> dict:
    f = HOME / "validate.json"
    report = json.loads(f.read_text()) if f.exists() else None
    fresh = []
    today = date.today()
    expected = {"1d": 5, "1w": 10, "8h": 2, "1m": 45, "event": None, "snap": None, "mixed": None}
    for t in tables({}):
        if not t["to"] or t["time_kind"] == "static":
            continue
        try:
            age = (today - date.fromisoformat(str(t["to"])[:10])).days
        except ValueError:
            continue
        limit = expected.get(t["freq"])
        fresh.append({"table": t["id"], "last": str(t["to"])[:10], "age_days": max(age, 0), "future_dated": age < 0, "freq": t["freq"],
                      "stale": bool(limit and age > limit)})
    return {"validate": report, "freshness": sorted(fresh, key=lambda r: -r["age_days"])}


# ------------------------------------------------------------------------------------------------ data updates (see updater.py)
def update_datasets(params: dict) -> dict:
    """What can be updated: every refresh job with its last data date and expected duration, the data skills, and the update running now (if any)."""
    from . import progress, updater

    return {"datasets": updater.datasets(), "skills": updater.known_names()["skills"], "running": progress.running()}


def update_plan(params: dict) -> dict:
    """What an update with these parameters (datasets, skill, only, full) would run, with estimated times. Starts nothing."""
    from . import updater

    return updater.plan(params)


def update_status(params: dict) -> dict:
    """State of the running update, or of the last one (or of `job_id`): percent, current dataset, ETA, per-dataset results, log tail."""
    from . import updater

    job = updater.status(params.get("job_id"))
    return {"job": job, "running": bool(job and job.get("state") in ("running", "queued"))}


def update_start(params: dict) -> dict:
    """ACTION: start an update in the background (datasets, skill, only, full). Returns at once; poll update_status. Refused while one is running."""
    from . import updater

    return updater.start(params)


def update_cancel(params: dict) -> dict:
    """ACTION: stop the running update. Finished datasets stay updated; files are written atomically."""
    from . import updater

    return updater.cancel(params.get("job_id"), bool(params.get("force")))


# ------------------------------------------------------------------------------------------------ dispatch
ENDPOINTS: dict[str, Callable[[dict], Any]] = {
    "health": health, "healthz": healthz, "overview": overview, "tables": tables, "table": table, "search": search, "sources": sources, "markets": markets,
    "instruments": instruments, "rows": rows, "table_stats": table_stats, "column_dist": column_dist, "series": series, "compare": compare, "relations": relations, "watch": watch, "macro_list": macro_list, "macro": macro,
    "sql": sql, "skills": skills, "skill": skill, "quality": quality, "update_datasets": update_datasets, "update_plan": update_plan, "update_status": update_status,
}
# The only endpoints that change anything: they start / stop the downloader. A server can switch them off (updates_allowed).
ACTIONS: dict[str, Callable[[dict], Any]] = {"update_start": update_start, "update_cancel": update_cancel}


UPDATES_OFF = "updates are off on this server: it is read-only (DTH_READONLY), or open to the network without DTH_WEB_UPDATES=1"


def call(endpoint: str, params: dict | None = None, *, actions: bool = True) -> dict:
    """-> {"ok": True, "data": ...} or {"ok": False, "error": ...}. Never raises. `actions=False` refuses the endpoints that start or stop an update."""
    fn = ENDPOINTS.get(endpoint)
    if fn is None and endpoint in ACTIONS:
        if not actions:
            return {"ok": False, "error": UPDATES_OFF}
        fn = ACTIONS[endpoint]
    if fn is None:
        return {"ok": False, "error": f"unknown endpoint '{endpoint}'. Endpoints: {', '.join([*ENDPOINTS, *ACTIONS])}"}
    try:
        return {"ok": True, "data": fn(params or {})}
    except KeyError as e:
        return {"ok": False, "error": str(e.args[0]) if e.args else "not found"}
    except ValueError as e:  # a request the user can fix (unknown dataset, ...): the message alone
        return {"ok": False, "error": str(e)[:400]}
    except Exception as e:  # a UI must get a message, not a stack trace
        return {"ok": False, "error": f"{type(e).__name__}: {str(e)[:400]}"}


# ------------------------------------------------------------------------------------------------ HTTP (dth web)
def _address(host: str):
    try:
        return ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return None


def is_local(host: str) -> bool:
    """Does this name or address reach this computer only?"""
    ip = _address(host)
    return ip.is_loopback if ip else host.lower() == "localhost"


def reached_at(host: str) -> str:
    """Where people reach a server that listens on `host`: DTH_PUBLISHED_HOST when something stands before it (a port of Docker, a proxy)."""
    return env.get("PUBLISHED_HOST").strip() or host


def updates_allowed(host: str) -> bool:
    """May a page start or stop an update? Not with DTH_READONLY, and on a server that others can reach only with DTH_WEB_UPDATES=1."""
    if env.get("READONLY"):
        return False
    return is_local(reached_at(host)) or env.get("WEB_UPDATES").strip().lower() not in ("", "0", "false", "no", "off")


NOT_THIS_NAME = "the dashboard answers at an address, as localhost and at the name in DTH_PUBLISHED_HOST: set DTH_PUBLISHED_HOST to the name you use (docs/DASHBOARD.md)"
NOT_THIS_PAGE = "data goes to the dashboard itself and to programs, not to a page of another site"
_HOST = re.compile(r"(?:\[([^][%]*)\]|([^][:]*))(?::[0-9]+)?")


def refusal(target: str, headers, host: str) -> str | None:
    """Why a server that was given `host` does not answer this request, or None. web/address.mjs has the same rules for the page server.

    One Host line, with an address, localhost, `host` or the name in DTH_PUBLISHED_HOST. A browser says where a request comes from (Origin, Sec-Fetch-Site):
    data goes to the pages of this server only. A program sends neither."""
    def sent(name: str) -> list[str]:
        return [v.strip(" \t").lower() for v in headers.get_all(name) or []]

    hosts = sent("Host")
    m = _HOST.fullmatch(hosts[0]) if len(hosts) == 1 else None
    if m is None or not target.startswith("/"):
        return NOT_THIS_NAME
    six, name = m.groups()
    ip = _address(name if six is None else six)
    if not (ip and ip.version == (4 if six is None else 6)) and (not name or name not in ("localhost", host.strip().lower(), reached_at(host).lower())):
        return NOT_THIS_NAME
    if any(o not in (f"http://{hosts[0]}", f"https://{hosts[0]}") for o in sent("Origin")) or any(s not in ("same-origin", "none") for s in sent("Sec-Fetch-Site")):
        return NOT_THIS_PAGE
    return None


def make_server(host: str = "127.0.0.1", port: int = 8787, *, updates: Callable[[], bool] | None = None):
    """Tiny HTTP server: GET /<endpoint>?a=b  or  POST /<endpoint> with a JSON body. Read-only by construction (see ENDPOINTS). port 0 = any free port.

    `updates` answers whether the ACTIONS are on; default: what `updates_allowed` says about `host`."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    updates = updates or (lambda: updates_allowed(host))

    class H(BaseHTTPRequestHandler):
        def _reply(self, status: int, body: dict) -> None:
            raw = dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def parse_request(self) -> bool:
            """Every request, of any method, comes through here first."""
            if not super().parse_request():
                return False
            why = refusal(self.path, self.headers, host)
            if why is None:
                return True
            self._reply(403, {"ok": False, "error": why})
            self.close_connection = True
            with contextlib.suppress(OSError, ValueError):      # take what the client still sends, or it loses the answer
                self.connection.settimeout(1)
                self.rfile.read(min(max(int(self.headers.get("Content-Length") or 0), 0), 65536))
            return False

        def _run(self, params: dict) -> None:
            ep = urlparse(self.path).path.strip("/").removeprefix("api/")
            if ep in ACTIONS and self.command != "POST":        # starting or stopping an update; `refusal` came first
                return self._reply(403, {"ok": False, "error": "this action needs a POST"})
            res = call(ep, params, actions=updates())
            self._reply(200 if res["ok"] else (404 if ep not in ENDPOINTS and ep not in ACTIONS else 400), res)

        def do_GET(self):  # noqa: N802
            q = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
            self._run(q)

        def do_POST(self):  # noqa: N802
            n = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                return self._reply(400, {"ok": False, "error": "body must be JSON"})
            self._run(body if isinstance(body, dict) else {})

        def log_message(self, *a):  # quiet
            pass

    return ThreadingHTTPServer((host, port), H)


def serve(host: str = "127.0.0.1", port: int = 8787) -> None:
    """Blocking JSON API only (`dth web --api`); the dashboard stack is dth.webstack."""
    srv = make_server(host, port)
    print(f"dth web --api: http://{host}:{srv.server_address[1]}/<endpoint>   endpoints: {', '.join(ENDPOINTS)}", flush=True)
    srv.serve_forever()
