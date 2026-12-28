"""Reading and writing tables. One physical layout for everything:

    data/<domain>/<table>/<partition>=<value>/part.parquet      (partitioned tables)
    data/<domain>/<table>/part.parquet                          (unpartitioned tables)

The partition column (``market`` for most tables, ``source`` for text) lives in the path, hive style.
"""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Iterable, Sequence

import polars as pl

from . import staging
from .paths import DATA_DIR
from .schema import TableSpec, all_specs

COMPRESSION = "zstd"


def spec_of(table: str) -> TableSpec:
    specs = all_specs()
    if table not in specs:
        close = [t for t in specs if table in t or t in table][:5]
        raise KeyError(f"unknown table '{table}'. Try: dth list. Similar: {close}")
    return specs[table]


def table_dir(table: str) -> Path:
    return DATA_DIR / spec_of(table).dir_name


def lake_files(table: str) -> dict[str, Path]:
    """Path in the lake -> the file to read. During an update these are its own files where it has written some (see staging.py)."""
    from .user_sources import tables

    return tables.own_files(table, staging.overlay(DATA_DIR, spec_of(table).dir_name))


def partition_files(table: str) -> list[Path]:
    return list(lake_files(table).values())


def partitions(table: str) -> list[str]:
    s = spec_of(table)
    if not s.partition:
        return []
    prefix = f"{s.partition}="
    return sorted(f.parent.name[len(prefix):] for f in partition_files(table) if f.parent.name.startswith(prefix))


def _as_list(x) -> list | None:
    if x is None:
        return None
    return [x] if isinstance(x, (str, date, datetime)) else list(x)


def scan(table: str, *, market=None, symbols=None, start=None, end=None, columns: Sequence[str] | None = None,
         where: pl.Expr | None = None, **filters) -> pl.LazyFrame:
    """Lazy scan of a table, always with the full spec schema (partition column included).

    market / symbols / any ``column=value`` keyword filters are pushed down. ``start``/``end`` filter on the
    table's time column (``spec.time['column']``), inclusive.
    """
    s = spec_of(table)
    files = partition_files(table)
    if not files:
        raise FileNotFoundError(f"table '{table}' has no data yet (run: dth refresh {table})")
    lf = pl.scan_parquet([str(f) for f in files], hive_partitioning=True, extra_columns="ignore",
                         missing_columns="insert", cast_options=pl.ScanCastOptions(integer_cast="upcast", float_cast="upcast"))
    if s.partition and s.partition not in lf.collect_schema().names():
        lf = lf.with_columns(pl.lit(None, dtype=pl.String).alias(s.partition))
    flt: dict[str, list] = {}
    if market is not None:
        flt["market"] = _as_list(market)
    if symbols is not None:
        flt["symbol"] = _as_list(symbols)
    for k, v in filters.items():
        flt[k] = _as_list(v)
    for col, vals in flt.items():
        if col not in s.names:
            raise KeyError(f"'{col}' is not a column of {table}: {s.names}")
        lf = lf.filter(pl.col(col).is_in(vals))
    tcol = s.time.get("column")
    if tcol and (start is not None or end is not None):
        if start is not None:
            lf = lf.filter(pl.col(tcol) >= _coerce(start, s.schema()[tcol]))
        if end is not None:
            lf = lf.filter(pl.col(tcol) <= _coerce(end, s.schema()[tcol]))
    if where is not None:
        lf = lf.filter(where)
    lf = lf.select([c for c in s.names])  # canonical column order
    if columns:
        lf = lf.select(list(columns))
    return lf


def _coerce(v, dtype):
    if isinstance(v, str):
        if dtype == pl.Date:
            return date.fromisoformat(v[:10])
        return datetime.fromisoformat(v)
    if dtype == pl.Date and isinstance(v, datetime):
        return v.date()
    return v


def load(table: str, **kw) -> pl.DataFrame:
    """Eager version of :func:`scan`."""
    return scan(table, **kw).collect()


def sql(query: str, *, tables: Iterable[str] | None = None):
    """Run DuckDB SQL where every table id is a view (hive partitions exposed). Returns a polars DataFrame."""
    import duckdb

    con = duckdb.connect()
    create_views(con, tables)
    return pl.from_arrow(con.sql(query).to_arrow_table())


def create_views(con, tables: Iterable[str] | None = None) -> int:
    """A view per table that has data. -> how many. A view reads the folder at query time. It lists the files during an update, the update's own included, and when
    an added table and one of dth can be in one folder."""
    from .user_sources.tables import clashes

    n, listed = 0, {t for c in clashes().values() for t in (c.table, c.name)}
    for t, s in all_specs().items():
        if tables is not None and t not in tables:
            continue
        files = partition_files(t)
        if not files:
            continue
        where = [f"{DATA_DIR / s.dir_name}/**/*.parquet"] if staging.current() is None and t not in listed else [str(f) for f in files]
        quoted = ", ".join("'" + w.replace("'", "''") + "'" for w in where)
        con.execute(f"CREATE VIEW {t} AS SELECT * FROM read_parquet([{quoted}], hive_partitioning=true, union_by_name=true)")
        n += 1
    return n


# ---------------------------------------------------------------------------------------------- writing
def conform(df: pl.DataFrame, spec: TableSpec, *, strict: bool = True) -> pl.DataFrame:
    """Select + cast to the spec schema; missing nullable columns become null. Raises on unknown columns."""
    extra = [c for c in df.columns if c not in spec.names]
    if extra and strict:
        raise ValueError(f"{spec.id}: columns not in spec: {extra}")
    exprs = []
    for c in spec.columns:
        if c.name in df.columns:
            e = pl.col(c.name)
            src = df.schema[c.name]
            if src == pl.String and c.type in ("f64", "i64", "i32"):
                e = e.str.replace_all(",", "").cast(c.dtype, strict=False)
            elif c.type == "datetime" and isinstance(src, pl.Datetime) and src.time_zone:
                e = e.dt.convert_time_zone("UTC").dt.replace_time_zone(None).cast(c.dtype)
            else:
                e = e.cast(c.dtype)
            exprs.append(e.alias(c.name))
        else:
            exprs.append(pl.lit(None, dtype=c.dtype).alias(c.name))
    return df.select(exprs)


def write_table(table: str, df: pl.DataFrame, *, mode: str = "upsert", strict: bool = True, markets: Iterable[str] | None = None) -> dict:
    """Validate shape, then write one file per partition.

    mode='upsert'  : merge into existing partitions by grain, new rows win (default; safe for incremental refresh)
    mode='replace' : the partitions present in ``df`` are overwritten entirely
    mode='replace_all': delete the whole table first, then write

    Inside an update the files are staged and become part of the lake with the rest of it (commit.py); a call outside one is an update of its own.
    ``markets``: the markets that were collected, when ``df`` also holds rows of others (default: every market in ``df``).
    """
    if staging.current() is None:
        from . import commit

        with commit.unit(table):
            return write_table(table, df, mode=mode, strict=strict, markets=markets)
    s = spec_of(table)
    df = conform(df, s, strict=strict)
    grain = s.grain
    if df.is_empty():
        return {"table": table, "rows": 0, "partitions": []}
    from .user_sources import tables

    tables.keep_apart(table)
    if mode == "replace_all":
        for path in lake_files(table):
            stage(path, None)
    written = []
    groups = df.partition_by(s.partition, as_dict=True) if s.partition else {(None,): df}
    for key, part in groups.items():
        value = key[0] if isinstance(key, tuple) else key
        if s.partition and (value is None or str(value) == ""):
            raise ValueError(f"{table}: null/empty {s.partition} in {part.height} rows")
        folder = f"{s.dir_name}/{s.partition}={value}" if s.partition else s.dir_name
        path = f"{folder}/part.parquet"
        old_file = lake_files(table).get(path)
        stored_cols = [c.name for c in s.stored_columns]
        part = part.select(stored_cols) if s.partition else part
        if mode == "upsert" and old_file:
            old = pl.read_parquet(old_file, hive_partitioning=False)
            if s.partition:
                old = old.with_columns(pl.lit(value).alias(s.partition))
                part = part.with_columns(pl.lit(value).alias(s.partition))
            old = conform(old, s, strict=False)
            part = conform(part, s, strict=False)
            part = pl.concat([old, part]).unique(subset=grain, keep="last", maintain_order=True)
            if s.partition:
                part = part.drop(s.partition)
        dupes = part.select(pl.struct([g for g in grain if g != s.partition]).is_duplicated().sum()).item()
        if dupes:
            raise ValueError(f"{table}[{value}]: {dupes} rows share the same grain {grain}")
        stage(path, part.sort([g for g in grain if g != s.partition], nulls_last=True))
        written.append((value, part.height))
    if "market" not in s.names:
        mark_collected(table, None)
    else:
        for m in df["market"].unique() if markets is None else markets:
            mark_collected(table, m)
    return {"table": table, "rows": sum(n for _, n in written), "partitions": written}


def stage(path: str, df: pl.DataFrame | None) -> None:
    """Replace one file of the lake (None: remove it) when the open update is committed."""
    unit = staging.current()
    if unit is None:
        raise RuntimeError("no update is open")
    unit.before.setdefault(path, staging.signature(DATA_DIR / path))
    target = unit.staged_path(path)
    if df is None:
        target.unlink(missing_ok=True)
        unit.files[path] = None
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    df.write_parquet(tmp, compression=COMPRESSION, statistics=True, row_group_size=262_144)
    tmp.replace(target)
    unit.files[path] = target


def mark_collected(table: str, market: str | None) -> None:
    """The open update asked the source for this market and has its answer, also when that answer was "nothing new"."""
    unit = staging.current()
    if unit:
        unit.collected.add((table, market))
