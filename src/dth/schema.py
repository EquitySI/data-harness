"""Column dictionary + table specs: the single source of truth for names, types and meaning."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

import polars as pl
import yaml

from .paths import COLUMNS_FILE, TABLES_DIR

DTYPES: dict[str, Any] = {
    "str": pl.String,
    "f64": pl.Float64,
    "i64": pl.Int64,
    "i32": pl.Int32,
    "bool": pl.Boolean,
    "date": pl.Date,
    "datetime": pl.Datetime("ms"),  # always UTC, tz-naive
}


@dataclass
class Column:
    name: str
    type: str
    desc: str
    unit: str | None = None
    note: str | None = None

    @property
    def dtype(self):
        return DTYPES[self.type]


@dataclass
class TableSpec:
    id: str
    title: str
    domain: str
    description: str
    grain: list[str]
    columns: list[Column]
    partition: str | None = None
    freq: str | None = None
    time: dict = field(default_factory=dict)
    sources: list[str] = field(default_factory=list)
    refresh: dict = field(default_factory=dict)
    caveats: list[str] = field(default_factory=list)
    checks: list[dict] = field(default_factory=list)
    fks: list[dict] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    see_also: list[str] = field(default_factory=list)
    nullable_ok: list[str] = field(default_factory=list)  # columns allowed to be entirely null
    raw: dict = field(default_factory=dict)
    folder: str = ""  # where the files are when it is not <domain>/<id>

    @property
    def names(self) -> list[str]:
        return [c.name for c in self.columns]

    @property
    def stored_columns(self) -> list[Column]:
        """Columns physically inside the parquet files (the partition column lives in the path)."""
        return [c for c in self.columns if c.name != self.partition]

    def schema(self, stored: bool = False) -> dict[str, Any]:
        cols = self.stored_columns if stored else self.columns
        return {c.name: c.dtype for c in cols}

    @property
    def dir_name(self) -> str:
        return self.folder or f"{self.domain}/{self.id}"


@lru_cache(maxsize=1)
def column_dictionary() -> dict[str, Column]:
    raw = yaml.safe_load(COLUMNS_FILE.read_text())
    return {k: Column(name=k, **v) for k, v in raw.items()}


@lru_cache(maxsize=1)
def catalog_specs() -> dict[str, TableSpec]:
    """The tables of catalog/tables/*.yaml, the same for everybody."""
    dic = column_dictionary()
    out: dict[str, TableSpec] = {}
    for path in sorted(TABLES_DIR.glob("*.yaml")):
        raw = yaml.safe_load(path.read_text())
        cols: list[Column] = []
        overrides = raw.get("column_notes", {}) or {}
        for name in raw["columns"]:
            if name not in dic:
                raise KeyError(f"{path.name}: column '{name}' is not in catalog/columns.yaml")
            base = dic[name]
            note = overrides.get(name)
            cols.append(Column(base.name, base.type, base.desc, base.unit, note or base.note))
        spec = TableSpec(
            id=raw["id"], title=raw["title"], domain=raw["domain"], description=raw["description"].strip(),
            grain=raw["grain"], columns=cols, partition=raw.get("partition"), freq=raw.get("freq"),
            time=raw.get("time", {}), sources=raw.get("sources", []), refresh=raw.get("refresh", {}),
            caveats=raw.get("caveats", []), checks=raw.get("checks", []), fks=raw.get("fks", []),
            skills=raw.get("skills", []), tags=raw.get("tags", []), see_also=raw.get("see_also", []),
            nullable_ok=raw.get("nullable_ok", []), raw=raw,
        )
        if spec.id != path.stem:
            raise ValueError(f"{path.name}: id '{spec.id}' must equal the file name")
        out[spec.id] = spec
    return out


def all_specs() -> dict[str, TableSpec]:
    """Every table: those of the catalog, and those that somebody added to this lake with `dth source add`."""
    from .user_sources import tables

    own = tables.specs()
    return catalog_specs() | own if own else catalog_specs()
