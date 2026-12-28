"""Discovery: list tables, describe one, search tables/series/instruments by words."""

from __future__ import annotations

import json
from datetime import datetime, timezone

import polars as pl

from .paths import DATA_DIR, STATS_FILE
from .schema import TableSpec, all_specs, catalog_specs
from .store import partition_files, partitions, spec_of


def spec(table: str) -> TableSpec:
    return spec_of(table)


def stats() -> dict:
    if STATS_FILE.exists():
        return json.loads(STATS_FILE.read_text())
    return {}


def build_stats(only: str | None = None) -> dict:
    """Scan every table once, or `only` this one, and store rows / symbols / date ranges per partition in stats.json."""
    known = stats() if only else {}
    out: dict = {"generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "tables": {}}
    if known:
        out = {**known, "tables": {t: v for t, v in known["tables"].items() if t != only}}
    for tid, s in all_specs().items():
        if known and tid != only:
            continue
        files = partition_files(tid)
        if not files:
            out["tables"][tid] = {"rows": 0, "partitions": {}}
            continue
        tcol = s.time.get("column")
        parts = {}
        total = 0
        for f in files:
            part = f.parent.name.split("=", 1)[1] if "=" in f.parent.name else "_"
            lf = pl.scan_parquet(f)
            aggs = [pl.len().alias("rows")]
            cols = lf.collect_schema().names()
            if "symbol" in cols:
                aggs.append(pl.col("symbol").n_unique().alias("symbols"))
            if tcol and tcol in cols:
                aggs += [pl.col(tcol).min().alias("min"), pl.col(tcol).max().alias("max")]
            r = lf.select(aggs).collect().row(0, named=True)
            r = {k: (str(v) if k in ("min", "max") and v is not None else v) for k, v in r.items()}
            r["mb"] = round(f.stat().st_size / 1e6, 2)
            parts[part] = r
            total += r["rows"]
        out["tables"][tid] = {"rows": total, "partitions": parts}
    STATS_FILE.write_text(json.dumps(out, indent=1))
    return out


def list_tables(domain: str | None = None) -> pl.DataFrame:
    st = stats().get("tables", {})
    rows = []
    for tid, s in all_specs().items():
        if domain and s.domain != domain:
            continue
        t = st.get(tid, {})
        parts = t.get("partitions", {})
        mins = [p["min"] for p in parts.values() if p.get("min")]
        maxs = [p["max"] for p in parts.values() if p.get("max")]
        rows.append({
            "table": tid, "domain": s.domain, "freq": s.freq or "", "grain": ",".join(s.grain),
            "rows": t.get("rows", 0), "partitions": ",".join(sorted(parts)) if len(parts) <= 8 else f"{len(parts)} partitions",
            "from": min(mins) if mins else "", "to": max(maxs) if maxs else "", "title": s.title,
        })
    return pl.DataFrame(rows).sort("domain", "table")


def describe(table: str, *, markdown: bool = True) -> str:
    s = spec_of(table)
    t = stats().get("tables", {}).get(table, {})
    L: list[str] = [f"# {s.id} - {s.title}", "", s.description, ""]
    L += [f"- domain: `{s.domain}`   freq: `{s.freq}`   path: `data/{s.dir_name}/" +
          (f"{s.partition}=<{s.partition}>/part.parquet`" if s.partition else "part.parquet`"),
          f"- grain (unique key): `{', '.join(s.grain)}`"]
    if s.time:
        L.append(f"- time: column `{s.time.get('column')}` ({s.time.get('kind')}); available: {s.time.get('available', '-')}; "
                 f"PIT-safe: {s.time.get('pit_safe', '-')}")
    if s.sources:
        L.append(f"- sources: {', '.join(s.sources)}   refresh: `{s.refresh.get('command', '-')}` ({s.refresh.get('mode', '-')})")
    if t:
        L.append(f"- rows: {t.get('rows'):,}")
        for p, r in sorted(t.get("partitions", {}).items()):
            L.append(f"  - {s.partition or 'part'}={p}: {r['rows']:,} rows" + (f", {r.get('symbols')} symbols" if r.get("symbols") else "")
                     + (f", {r.get('min')} .. {r.get('max')}" if r.get("min") else ""))
    L += ["", "## Columns", "", "| column | type | unit | meaning |", "|---|---|---|---|"]
    for c in s.columns:
        extra = f" {c.note}" if c.note else ""
        L.append(f"| `{c.name}` | {c.type} | {c.unit or ''} | {c.desc}{extra} |")
    if s.caveats:
        L += ["", "## Caveats", ""] + [f"- {c}" for c in s.caveats]
    if s.see_also or s.skills:
        L += ["", f"See also: {', '.join(s.see_also)}   Skills: " + ", ".join(f"/dth:{x}" for x in s.skills)]
    return "\n".join(L)


def find(query: str, limit: int = 25) -> pl.DataFrame:
    """Search table specs, macro series, instruments and classification nodes for ALL words in the query."""
    words = [w.lower() for w in query.split() if w.strip()]
    rows: list[dict] = []

    def hit(text: str) -> bool:
        t = text.lower()
        return all(w in t for w in words)

    for tid, s in all_specs().items():
        blob = " ".join([tid, s.title, s.description, " ".join(s.tags), s.domain])
        if hit(blob):
            rows.append({"kind": "table", "id": tid, "name": s.title, "where": f"dth describe {tid}"})
    for tid in ("macro_series_meta", "instruments", "classification_nodes"):
        if not partition_files(tid):
            continue
        df = pl.scan_parquet([str(f) for f in partition_files(tid)], hive_partitioning=True, missing_columns="insert",
                             extra_columns="ignore").collect()
        text_cols = [c for c in df.columns if df.schema[c] == pl.String]
        mask = pl.concat_str([pl.col(c).fill_null("") for c in text_cols], separator=" ").str.to_lowercase()
        cond = pl.lit(True)
        for w in words:
            cond = cond & mask.str.contains(w, literal=True)
        h = df.filter(cond).head(limit)
        for r in h.iter_rows(named=True):
            if tid == "macro_series_meta":
                rows.append({"kind": "series", "id": r["series_id"], "name": f"{r['name']} [{r['frequency']}, {r['unit']}]",
                             "where": f"dth.load('macro_series', series_id='{r['series_id']}')"})
            elif tid == "instruments":
                rows.append({"kind": r["asset_class"], "id": f"{r['market']}:{r['symbol']}", "name": r.get("name") or "",
                             "where": f"dth.load('{r['asset_class']}_ohlcv_1d', market='{r['market']}', symbols='{r['symbol']}')"
                             if r["asset_class"] in ("equity", "index", "etf", "fx", "future", "crypto") else ""})
            else:
                rows.append({"kind": f"{r['scheme']}-L{r['level']}", "id": r["code"], "name": r.get("name_en") or "",
                             "where": "classification"})
    return pl.DataFrame(rows, schema={"kind": pl.String, "id": pl.String, "name": pl.String, "where": pl.String}).head(limit * 3)


def coverage_markdown() -> str:
    """Human-readable coverage report generated from stats.json (committed as docs/COVERAGE.md)."""
    st = {**stats()}
    st["tables"] = {t: v for t, v in st.get("tables", {}).items() if t in catalog_specs()}         # this page is in the repository: no added source of this lake
    L = [f"# Coverage (generated {st.get('generated_at', '?')} by `dth coverage --write`)", ""]
    tot_rows = sum(t["rows"] for t in st.get("tables", {}).values())
    L.append(f"{len(st.get('tables', {}))} tables, {tot_rows:,} rows.\n")
    for dom in sorted({s.domain for s in catalog_specs().values()}):
        L += [f"## {dom}", "", "| table | rows | partitions | symbols | from | to | MB |", "|---|---:|---|---:|---|---|---:|"]
        for tid, s in sorted(catalog_specs().items()):
            if s.domain != dom:
                continue
            t = st.get("tables", {}).get(tid, {})
            parts = t.get("partitions", {})
            mins = [p["min"] for p in parts.values() if p.get("min")]
            maxs = [p["max"] for p in parts.values() if p.get("max")]
            syms = sum(p.get("symbols") or 0 for p in parts.values())
            names = ", ".join(sorted(parts)) if len(parts) <= 6 else f"{len(parts)} partitions"
            L.append(f"| `{tid}` | {t.get('rows', 0):,} | {names} | {syms or ''} | {min(mins) if mins else ''} | {max(maxs) if maxs else ''} | "
                     f"{round(sum(p['mb'] for p in parts.values()), 1)} |")
        L.append("")
    return "\n".join(L)
