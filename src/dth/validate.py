"""Does the data match the catalog? Schema, keys, nulls, ranges, per-table checks, foreign keys, freshness."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta

import duckdb
import polars as pl

from . import price_rows
from .paths import DATA_DIR
from .schema import all_specs
from .store import create_views, partition_files, table_dir
from .user_sources.tables import of_user

MARKET_RE = re.compile(r"^[a-z][a-z0-9_]{1,24}$")
# YAML 1.1 reads an unquoted `no` (Norway) as False; such values must never become partition names
YAML_BOOLEANS = {"false", "true", "none", "null", "nan", "yes", "on", "off"}


@dataclass
class Issue:
    table: str
    level: str  # ERROR | WARN
    check: str
    detail: str

    def __str__(self) -> str:
        return f"[{self.level}] {self.table}: {self.check} - {self.detail}"


def _connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    create_views(con)
    return con


def validate(tables: list[str] | None = None, *, freshness_days: int = 10) -> list[Issue]:
    specs = all_specs()
    todo = tables or list(specs)
    issues: list[Issue] = []
    con = _connect()
    known_dirs = {s.dir_name for s in specs.values()}
    for dom in DATA_DIR.glob("*"):
        if dom.is_dir() and not dom.name.startswith("."):
            for t in dom.glob("*"):
                if t.is_dir() and f"{dom.name}/{t.name}" not in known_dirs:
                    issues.append(Issue(f"{dom.name}/{t.name}", "ERROR", "uncatalogued", "directory has no catalog/tables/*.yaml spec, and no readable description of an added source"))
    for tid in todo:
        s = specs[tid]
        files = partition_files(tid)
        if not files:
            issues.append(Issue(tid, "ERROR", "empty", "no parquet files"))
            continue
        # --- 1. physical schema of every file
        want = s.schema(stored=True)
        for f in files:
            got = pl.read_parquet_schema(f)
            if list(got) != list(want):
                issues.append(Issue(tid, "ERROR", "schema_columns", f"{f.parent.name}: {list(got)} != {list(want)}"))
                continue
            bad = {c: (str(got[c]), str(want[c])) for c in want if got[c] != want[c]}
            if bad:
                issues.append(Issue(tid, "ERROR", "schema_dtypes", f"{f.parent.name}: {bad}"))
        if s.partition:
            vals = [p.parent.name.split("=", 1)[1] for p in files if "=" in p.parent.name]
            for v in vals:
                if not MARKET_RE.match(v) or v in YAML_BOOLEANS:
                    issues.append(Issue(tid, "ERROR", "partition_value", f"'{v}' is not a valid partition (a YAML boolean? quote `no` for Norway)"))
            if len(vals) != len(files):
                issues.append(Issue(tid, "ERROR", "layout", "file outside a partition directory"))
        # --- 2. grain uniqueness
        keys = ", ".join(s.grain)
        dup = con.execute(f"SELECT count(*) FROM (SELECT {keys} FROM {tid} GROUP BY ALL HAVING count(*) > 1)").fetchone()[0]
        if dup:
            issues.append(Issue(tid, "ERROR", "grain_unique", f"{dup:,} duplicated keys on ({keys})"))
        n = con.execute(f"SELECT count(*) FROM {tid}").fetchone()[0]
        # --- 3. all-null columns, null keys
        for c in s.names:
            nn = con.execute(f'SELECT count("{c}") FROM {tid}').fetchone()[0]
            if nn == 0 and c not in s.nullable_ok and n > 0:
                issues.append(Issue(tid, "ERROR", "all_null", f"column '{c}' is entirely null (declare nullable_ok if intended)"))
            if c in s.grain and nn < n and c not in s.nullable_ok:
                issues.append(Issue(tid, "ERROR", "null_key", f"grain column '{c}' has {n - nn:,} nulls"))
        # --- 4. time column sanity
        tcol = s.time.get("column")
        if tcol and not of_user(s):                      # an added source may hold older history or a forecast; its days were checked when it was loaded
            lo, hi = con.execute(f'SELECT min("{tcol}"), max("{tcol}") FROM {tid}').fetchone()
            lo_d = lo.date() if hasattr(lo, "date") else lo
            if lo_d is not None and lo_d < date(1900, 1, 2):
                issues.append(Issue(tid, "ERROR", "time_range", f"{tcol} has sentinel-like minimum {lo_d}"))
            hi_d = hi.date() if hasattr(hi, "date") else hi
            if s.freq in ("1d", "1w") and s.refresh.get("mode") == "live" and hi_d and hi_d < date.today() - timedelta(days=s.time.get("stale_after_days", freshness_days)):
                issues.append(Issue(tid, "WARN", "stale", f"latest {tcol} is {hi_d} (>{s.time.get('stale_after_days', freshness_days)}d old)"))
            if hi_d and hi_d > date.today() + timedelta(days=2) and tcol in ("date", "available_at"):
                issues.append(Issue(tid, "ERROR", "future_dated", f"{tcol} max {hi_d} is in the future"))
        # --- 5. symbol hygiene
        if "symbol" in s.names and not of_user(s):       # there it is whatever the source calls a symbol
            bad = con.execute(f"SELECT count(*) FROM {tid} WHERE symbol IS NULL OR symbol = '' OR symbol <> trim(symbol)").fetchone()[0]
            if bad:
                issues.append(Issue(tid, "ERROR", "symbol_hygiene", f"{bad:,} empty/untrimmed symbols"))
        # --- 5b. provenance hygiene
        if "extraction_method" in s.names:
            from .normalize import allowed_extraction_methods

            allowed = ", ".join(f"'{m}'" for m in sorted(allowed_extraction_methods()))
            bad = con.execute(f"SELECT count(*) FROM {tid} WHERE extraction_method IS NOT NULL AND extraction_method NOT IN ({allowed})").fetchone()[0]
            if bad:
                issues.append(Issue(tid, "ERROR", "provenance_method", f"{bad:,} rows have unknown extraction_method"))
        if "doc_hash" in s.names:
            bad = con.execute(f"SELECT count(*) FROM {tid} WHERE doc_hash IS NOT NULL AND NOT regexp_matches(doc_hash, '^[0-9a-f]{{64}}$')").fetchone()[0]
            if bad:
                issues.append(Issue(tid, "ERROR", "provenance_hash", f"{bad:,} rows have invalid SHA-256 doc_hash"))
        # --- 6. declared checks
        for ck in s.checks:
            try:
                v = con.execute(f"SELECT count(*) FROM {tid} WHERE {ck['violation']}").fetchone()[0]
            except Exception as e:  # a bad check is a catalog bug
                issues.append(Issue(tid, "ERROR", ck["name"], f"check could not run: {e}"))
                continue
            frac = v / n if n else 0
            if frac > ck.get("max_frac", 0.0):
                issues.append(Issue(tid, "ERROR", ck["name"], f"{v:,} rows ({frac:.2%}) violate: {ck['violation']}"))
            elif v:
                issues.append(Issue(tid, "WARN", ck["name"], f"{v:,} rows ({frac:.3%}) violate: {ck['violation']}"))
        # --- 6b. price rows that are no prices
        if tid in price_rows.TABLES:
            found = {f.parent.name.removeprefix("market="): f for f in files}
            count = {m: price_rows.empty(pl.scan_parquet(f, hive_partitioning=False), tid, m).height for m, f in sorted(found.items())}
            if any(count.values()):
                where = ", ".join(f"{m} {k:,}" for m, k in count.items() if k)
                issues.append(Issue(tid, "WARN", "empty_price_rows", f"{sum(count.values()):,} rows without a price or a session ({where}): the next update of the market takes them out"))
        # --- 7. foreign keys
        for fk in s.fks:
            if fk["ref"] not in {t for t in specs if partition_files(t)}:
                issues.append(Issue(tid, "WARN", "fk", f"referenced table {fk['ref']} has no data"))
                continue
            lc, rc = fk["cols"], fk["ref_cols"]
            cond = f" WHERE {fk['where']}" if fk.get("where") else ""
            on = " AND ".join(f"l.{a} = r.{b}" for a, b in zip(lc, rc))
            q = (f"SELECT count(*) FROM (SELECT DISTINCT {', '.join(lc)} FROM {tid}) l ANTI JOIN "
                 f"(SELECT {', '.join(rc)} FROM {fk['ref']}{cond}) r ON {on}")
            orphans = con.execute(q).fetchone()[0]
            total = con.execute(f"SELECT count(*) FROM (SELECT DISTINCT {', '.join(lc)} FROM {tid})").fetchone()[0]
            frac = orphans / total if total else 0
            if frac > fk.get("max_frac", 0.0):
                ex = con.execute(q.replace("count(*)", ", ".join(f"l.{c}" for c in lc), 1) + " LIMIT 5").fetchall()
                issues.append(Issue(tid, "ERROR", "fk", f"{orphans:,}/{total:,} ({frac:.1%}) {lc} missing in {fk['ref']}, e.g. {ex}"))
    return issues


def report(issues: list[Issue]) -> str:
    if not issues:
        return "OK: all checks passed"
    e = [i for i in issues if i.level == "ERROR"]
    w = [i for i in issues if i.level == "WARN"]
    return "\n".join(str(i) for i in sorted(issues, key=lambda i: (i.level, i.table))) + f"\n\n{len(e)} errors, {len(w)} warnings"
