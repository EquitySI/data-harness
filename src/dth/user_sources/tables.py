"""The tables of added sources: descriptions and rows in the lake, and the table spec that the rest of dth reads.

    data/.sources/<table>/source.parquet        the description, one row with one JSON text
    data/<category>/<table>/part.parquet        the rows

Both are files of the lake, so commit.py puts them there together, or not at all (SRC-3). The repository gets neither.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date
from functools import lru_cache
from pathlib import Path

from .. import staging

FOLDER = ".sources"
FILE = "source.parquet"
OWN = "user."                     # the id of the source of a user table is user.<table>
UNREADABLE = "the stored description of {} cannot be read: it is damaged, or a newer dth wrote it"


# ----------------------------------------------------------------------------------------------- descriptions
def _path(table: str) -> str:
    return f"{FOLDER}/{table}/{FILE}"


def _files() -> dict[str, Path]:
    """table -> the file with its description, the open run's own included. One that the run removes stays readable until the commit."""
    from .. import store

    found = {p.parent.name: p for p in (store.DATA_DIR / FOLDER).glob(f"*/{FILE}")}
    if unit := staging.current():
        found |= {path.split("/")[1]: file for path, file in unit.files.items() if file and path.startswith(f"{FOLDER}/")}
    return dict(sorted(found.items()))


def descriptions() -> dict:
    """table -> its Description, or None when the file cannot be read."""
    files = _files()
    return _read(tuple((t, str(f), staging.signature(f)) for t, f in files.items())) if files else {}


@lru_cache(maxsize=4)
def _read(files: tuple) -> dict:
    import polars as pl

    from .description import Description

    out: dict = {}
    for table, file, _ in files:
        try:
            d = Description.from_json(pl.read_parquet(file)["description"][0])
            out[table] = d if d.table == table else None
        except Exception:         # damaged, or of a newer dth: the other tables still work, `dth source list` names this one
            out[table] = None
    return out


def get(table: str):
    return descriptions().get(table)


def jobs() -> list[str]:
    """The user tables that can be updated."""
    return [t for t in specs() if get(t).address]


def updated_with(group: str) -> list[str]:
    """Those that `dth update --domain <group>` updates too."""
    return [t for t in jobs() if specs()[t].skills == [group]]


# ------------------------------------------------------------------------------------------------- table specs
def specs() -> dict:
    """table -> TableSpec, as if the table stood in the catalog. A table of the catalog wins over one with its name."""
    known = descriptions()
    if not known:
        return {}
    from ..schema import catalog_specs

    return {t: _spec(d) for t, d in known.items() if d and t not in catalog_specs()}


def sources() -> dict[str, dict]:
    """What catalog/sources.yaml says about other sources."""
    return {OWN + t: {"name": get(t).host or "(taken out)", "trust": get(t).trust, "url": get(t).address or None, "provides": get(t).title, "auth": "key" if get(t).key_env else "none",
                      "env": [get(t).key_env] if get(t).key_env else [], "terms": get(t).licence or None, "cadence": get(t).every} for t in specs()}


@lru_cache(maxsize=256)
def _spec(d):
    from ..schema import Column, TableSpec
    from .description import GROUPS
    from .text import NOTE, quoted

    where = f"from {d.host} with `dth source add`" if d.address else "with `dth source add`; its source was taken out, so it is not updated any more"
    return TableSpec(
        id=d.table, title=quoted(d.title, 120), domain=d.category, grain=list(d.key), freq=d.every,
        description=f"Added {where}. Not a table of the dth catalog.",
        columns=[Column(c.name, c.type, f"{quoted(c.source)} in the source") for c in d.kept],
        time={"column": d.date, "kind": "observation_day", "available": "unknown: the source does not say when a value was published", "pit_safe": False} if d.date else {},
        sources=[OWN + d.table], refresh={"mode": "live", "command": f"dth update {d.table}"} if d.address else {"mode": "snapshot", "command": "-"},
        caveats=[NOTE, "Values are as the source gave them last: earlier values of a corrected row are not kept, and the day of publication is not known.",
                 f"Licence as stated: {quoted(d.licence, 200)}" if d.licence else "The source states no licence: look at its terms before you pass the data on."],
        skills=[GROUPS[d.category]] if d.category in GROUPS else [], tags=["user"], nullable_ok=[c.name for c in d.kept if c.name not in d.key],
        raw={"origin": "user", "refresh": {"mode": "live" if d.address else "snapshot"}},
    )


def of_user(spec) -> bool:
    return spec.raw.get("origin") == "user"


def named_in(text: str) -> bool:
    """Does this query, or name, speak of a user table?"""
    import re

    return bool(set(re.findall(r"[a-z0-9_]+", text.lower())) & set(specs()))


# ------------------------------------------------------------------------------------------------------- loads
def stored(table: str):
    """The rows in the lake, or None."""
    from .. import store

    return store.load(table) if store.lake_files(table) else None


def put(d, frame):
    """Write a checked load into the open update. -> what was new in it (SRC-4: nothing new, nothing written)."""
    from .. import store
    from .loading import merge

    rows, counts = merge(stored(d.table), frame, d.key)
    if counts.new or counts.changed:
        store.write_table(d.table, rows, mode="replace")
    store.mark_collected(d.table, None)
    return counts


def save(d) -> None:
    """Write a description into the open update."""
    import polars as pl

    from .. import store

    if get(d.table) != d:
        store.stage(_path(d.table), pl.DataFrame({"description": [d.to_json()]}))


def last_day(table: str, column: str) -> date | None:
    rows = stored(table) if column else None
    value = None if rows is None else rows[column].max()
    return value.date() if hasattr(value, "date") else value


def update(table: str, full: bool = False, visit=None):
    """`dth update NAME`: the rows that the source has now. Runs inside the update of this table."""
    from .description import window
    from .fetch import Visit, read_key
    from .loading import answer
    from .text import SourceError

    d = get(table)
    if d is None or not d.address:
        raise SourceError(f"{table} has no source any more: add it again with dth source add")
    last, today = last_day(table, d.date), date.today()
    url = window(d, last, today, full)
    key = read_key(d.key_env, d.key_header, d.key_param) if d.key_env else None
    try:
        return put(d, answer(visit or Visit(), d, url, key, empty_is_fine=d.windowed and last is not None))
    except SourceError as e:
        raise type(e)(key.redact(str(e)) if key else str(e)) from None


# ------------------------------------------------------------------------------------------------ add and remove
def add(d, frame):
    """A new source with its first rows, in one step. On rows that an earlier source left behind when they have the same form."""
    from .. import commit

    with commit.session() as s:
        fits(d)
        with commit.unit(d.table):
            save(d)
            counts = put(d, frame)
        _known(s, d.table)
    return counts


def fits(d) -> None:
    """Raises when there is a table of this name that the new source would spoil."""
    from .text import SourceError

    old = descriptions().get(d.table, "")
    if old is None:
        raise SourceError(UNREADABLE.format(d.table))
    if not old or old == d:
        return
    if old.address:
        raise SourceError(f"{d.table} is there already, with another description (dth source show {d.table}). Take that one out first, or choose another name")
    if ([(c.name, c.type) for c in old.kept], old.key, old.date, old.category) != ([(c.name, c.type) for c in d.kept], d.key, d.date, d.category):
        raise SourceError(f"{d.table} still has the rows of an earlier source, with other columns, types, key or category: choose another name, or delete them (dth source remove {d.table} --data)")


def remove(table: str, data: bool) -> None:
    """Take the source out; with `data`, its rows too. In one step."""
    from .. import commit, store
    from ..schema import catalog_specs
    from .text import SourceError

    with commit.session() as s:
        d = descriptions().get(table, "")
        if d == "":
            raise SourceError(f"{table} was not added with dth source add")
        if d is None:
            raise SourceError(UNREADABLE.format(table))
        catalogued = table in catalog_specs()                              # since an upgrade of dth: the rows are those of the catalog now
        with commit.unit(table):
            if data or catalogued:
                for path in {} if catalogued else store.lake_files(table):
                    store.stage(path, None)
                store.stage(_path(table), None)
            else:
                save(replace(d, address="", key_env="", key_header="", key_param=""))
        _known(s, table)


def _known(session, table: str) -> None:
    """Tell the register and the row counts. Both are made again from the lake when this does not happen."""
    from .. import catalog

    session.register.describe_catalog()
    catalog.build_stats(only=table)


def as_dict(d) -> dict:
    return json.loads(d.to_json())
