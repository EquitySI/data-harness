"""What the lake stores, per table and market: a digest of the rows, how many there are and the last day they cover. Read from the files."""

from __future__ import annotations

import hashlib
from datetime import date, datetime, timezone
from pathlib import Path

import polars as pl

from . import price_rows, staging, store
from .schema import TableSpec, all_specs
from .versions import Content

Key = tuple[str, str | None]            # table, market (None: the table has no market column)


def contents(only: set[Key] | None = None) -> dict[Key, Content]:
    """The content of every table and market, or of those in `only`. What the lake does not hold is not in the answer."""
    out: dict[Key, Content] = {}
    for table, spec in all_specs().items():
        markets = None if only is None else {m for t, m in only if t == table}
        if markets is None or markets:
            out |= {(table, m): c for m, c in _table(table, spec, markets).items()}
    return out


def contents_of(table: str) -> dict[Key, Content]:
    """The content of one table, in every market."""
    return {(table, m): c for m, c in _table(table, all_specs()[table], None).items()}


def _table(table: str, spec: TableSpec, markets: set[str | None] | None) -> dict[str | None, Content]:
    files = store.lake_files(table)
    if spec.partition == "market":      # one file per market: its bytes are the content (a file with the same rows is never replaced)
        by_market = {Path(path).parent.name.removeprefix("market="): file for path, file in files.items()}
        return {m: _file(file, spec, m) for m, file in by_market.items() if markets is None or m in markets}
    if not files:
        return {}
    df = store.load(table)              # several markets in a file, or one market in several files
    if "market" not in spec.names:
        return {None: _rows(df, spec)}
    parts = df.partition_by("market", as_dict=True, maintain_order=True)
    return {m: _rows(part, spec) for (m,), part in parts.items() if markets is None or m in markets}


def _file(file: Path, spec: TableSpec, market: str) -> Content:
    column, rows = spec.time.get("column"), pl.scan_parquet(file, hive_partitioning=False)
    if spec.id in price_rows.TABLES:
        n, last = rows.select(pl.len()).collect().item(), price_rows.last_day(rows, spec.id, market)
    else:
        n, last = rows.select(pl.len(), pl.col(column).max().alias("last") if column else pl.lit(None).alias("last")).collect().row(0)
    return Content("file:" + staging.sha256(file), n, _day(last))


def _rows(df: pl.DataFrame, spec: TableSpec) -> Content:
    text = [pl.col(c).str.replace_all("\\", "\\\\", literal=True) for c, t in df.schema.items() if t == pl.String]      # so that \N is only ever a null
    plain = df.with_columns(*text, *(pl.col(c).to_physical() for c, t in df.schema.items() if t.is_temporal()))
    digest = hashlib.sha256(plain.write_csv(null_value="\\N").encode()).hexdigest()
    column = spec.time.get("column")
    return Content("rows:" + digest, df.height, _day(df[column].max()) if column else None)


def _day(value) -> date | None:
    return value.date() if isinstance(value, datetime) else value


def written_at(only: set[Key]) -> dict[Key, datetime]:
    """When the files that hold these were written: the best answer for data that the register did not see arrive."""
    out: dict[Key, datetime] = {}
    for table in {t for t, _ in only}:
        times = {path: file.stat().st_mtime for path, file in store.lake_files(table).items()}
        for t, market in only:
            if t == table and times:
                own = [v for path, v in times.items() if f"/market={market}/" in path] or list(times.values())
                out[t, market] = datetime.fromtimestamp(max(own), timezone.utc)
    return out
