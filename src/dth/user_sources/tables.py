"""The tables of added sources: descriptions and rows in the lake, and the table spec that the rest of dth reads.

    data/.sources/<table>/source.parquet        the description, one row with one JSON text
    data/<category>/<table>/part.parquet        the rows

Both are files of the lake, so commit.py puts them there together, or not at all (SRC-3). The repository gets neither.

An upgrade of dth can bring a table whose name somebody has given to an added one (UPG-R1). Then the table of dth has the name, the added one is read as
user_<name>, and nobody writes to its file, until `dth source rename` or `dth source remove --data` settles it. No file is moved before that.
"""

from __future__ import annotations

import json
import re
from collections.abc import Collection, Iterable
from dataclasses import dataclass, replace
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
    """The user tables that can be updated. Not one that waits for a name of its own."""
    known, waiting = descriptions(), clashes()
    return [t for t in specs() if t in known and t not in waiting and known[t].address]


# ------------------------------------------------------------------------------------ a name that dth has too now
@dataclass(frozen=True)
class Clash:
    table: str                    # the name: an added table has it, and since an upgrade one of dth too
    name: str                     # what the added one is read by
    path: str                     # its rows in the lake
    there: bool                   # are its rows there?
    shut_out: bool                # the table of dth has its rows in the very same file, so it gets none for now

    @property
    def note(self) -> str:
        if not self.there:
            return f"dth has a table {self.table} now, and the one of this name that you added has no rows any more. Take its description out: dth source remove {self.table} --data"
        return (f"dth has a table {self.table} now, like one that you added. Yours keeps its rows: read it as {self.name}. It is not updated"
                + (f", and the {self.table} of dth stays empty," if self.shut_out else "") + f" until you give yours another name: dth source rename {self.table} NEW_NAME")


def names(added: Iterable[str], catalog: Collection[str]) -> dict[str, str]:
    """The added tables whose name the catalog has too -> what each is read by: user_<name>, with a number where somebody has that name."""
    added = sorted(added)
    taken, out = {*added, *catalog}, {}
    for t in added:
        if t in catalog:
            out[t] = next(n for n in (f"user_{t}{end}" for end in ("", *(f"_{i}" for i in range(2, len(taken) + 3)))) if n not in taken)
            taken.add(out[t])
    return out


def rows_path(d) -> str:
    return f"{d.category}/{d.table}/part.parquet"


def clashes() -> dict[str, Clash]:
    """Added tables that share their name with one of the catalog, by this name."""
    known = descriptions()
    if not known:
        return {}
    from ..schema import catalog_specs

    catalog = catalog_specs()
    return {t: Clash(t, n, rows_path(known[t]), _holds_its_rows(known[t]), catalog[t].partition is None and f"{catalog[t].dir_name}/part.parquet" == rows_path(known[t]))
            for t, n in names([t for t, d in known.items() if d], catalog).items()}


def _holds_its_rows(d) -> bool:
    """Is the file at the place of an added table its own? A dth that did not keep the two apart could write the rows of its own table there."""
    from .. import store

    unit, path = staging.current(), rows_path(d)
    file = unit.files[path] if unit and path in unit.files else store.DATA_DIR / path
    if file is None or not file.exists():
        return False
    columns = _columns(file, staging.signature(file))
    return columns is None or {c.name for c in d.kept} <= columns


@lru_cache(maxsize=16)
def _columns(file: Path, signature: tuple) -> frozenset[str] | None:
    import polars as pl

    try:
        return frozenset(pl.read_parquet_schema(file))
    except Exception:             # damaged: nobody can say whose it is, so nothing may write over it
        return None


def name_of(table: str) -> str:
    """What an added table is read by."""
    clash = clashes().get(table)
    return clash.name if clash else table


def own_files(table: str, files: dict[str, Path]) -> dict[str, Path]:
    """Of the files in the folder of a table, those that are its own: a table of dth can have the folder of an added one."""
    known = clashes().values()
    if not known:
        return files
    rows, added = {c.path: c.name for c in known if c.there}, any(c.name == table for c in known)
    return {p: f for p, f in files.items() if rows.get(p, "" if added else table) == table}


def keep_apart(table: str) -> None:
    """Raises before anything is written to an added table that shares its name, or over it."""
    from .text import SourceError

    for c in clashes().values():
        if table == c.name or (table == c.table and c.there and c.shut_out):
            raise SourceError(c.note)


def notes(text: str | None = None) -> list[str]:
    """What to tell the user about each clash, or about those that a query or a name speaks of."""
    words = None if text is None else set(re.findall(r"[a-z0-9_]+", text.lower()))
    return [c.note for c in clashes().values() if words is None or {c.table, c.name} & words]


def updated_with(group: str) -> list[str]:
    """Those that `dth update --domain <group>` updates too."""
    return [t for t in jobs() if specs()[t].skills == [group]]


# ------------------------------------------------------------------------------------------------- table specs
def specs() -> dict:
    """table -> TableSpec, as if the table stood in the catalog. A table of the catalog wins over one with its name, which is here under another one."""
    known = descriptions()
    if not known:
        return {}
    other = clashes()
    return {**{t: _spec(d) for t, d in known.items() if d and t not in other}, **{c.name: _waiting(_spec(known[t]), c) for t, c in other.items()}}


def sources() -> dict[str, dict]:
    """What catalog/sources.yaml says about other sources."""
    return {OWN + t: {"name": d.host or "(taken out)", "trust": d.trust, "url": d.address or None, "provides": d.title, "auth": "key" if d.key_env else "none",
                      "env": [d.key_env] if d.key_env else [], "terms": d.licence or None, "cadence": d.every} for t, d in descriptions().items() if d}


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


def _waiting(spec, clash: Clash):
    """The spec of an added table while a table of dth has its name."""
    return replace(spec, id=clash.name, folder=spec.dir_name, refresh={"mode": "snapshot", "command": "-"}, caveats=[clash.note, *spec.caveats], raw={"origin": "user", "refresh": {"mode": "snapshot"}})


def of_user(spec) -> bool:
    return spec.raw.get("origin") == "user"


def named_in(text: str) -> bool:
    """Does this query, or name, speak of a user table?"""
    return bool(set(re.findall(r"[a-z0-9_]+", text.lower())) & set(specs()))


# ------------------------------------------------------------------------------------------------------- loads
def stored(table: str):
    """The rows in the lake, or None."""
    from .. import store

    name = name_of(table)
    return store.load(name) if store.lake_files(name) else None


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
    if table in clashes():
        raise SourceError(clashes()[table].note)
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


def _described(table: str):
    from .text import SourceError

    d = descriptions().get(table, "")
    if d == "":
        raise SourceError(f"{table} was not added with dth source add")
    if d is None:
        raise SourceError(UNREADABLE.format(table))
    return d


def remove(table: str, data: bool) -> None:
    """Take the source out; with `data`, its rows too. In one step."""
    from .. import commit, store

    with commit.session() as s:
        d, name = _described(table), name_of(table)
        rows = store.lake_files(name)
        with commit.unit(name):
            if data or not rows:
                for path in rows:
                    store.stage(path, None)
                store.stage(_path(table), None)
            else:
                save(replace(d, address="", key_env="", key_header="", key_param=""))
        _known(s, name)


def rename(table: str, new: str) -> None:
    """Give an added table another name: description and rows, in one step (UPG-R3)."""
    import polars as pl

    from .. import commit, store
    from .text import SourceError

    with commit.session() as s:
        d, name = _described(table), name_of(table)
        moved = replace(d, table=new)
        if new in descriptions() or (store.DATA_DIR / rows_path(moved)).exists():
            raise SourceError(f"{new} is there already: choose another name")
        with commit.unit(new):
            if file := store.lake_files(name).get(rows_path(d)):
                store.stage(rows_path(moved), pl.read_parquet(file, hive_partitioning=False))
                store.stage(rows_path(d), None)
            save(moved)
            store.stage(_path(table), None)
        _known(s, name, new)


def _known(session, *names_: str) -> None:
    """Tell the register and the row counts. Both are made again from the lake when this does not happen."""
    from .. import catalog

    session.register.describe_catalog()
    for table in names_:
        catalog.build_stats(only=table)


def as_dict(d) -> dict:
    return json.loads(d.to_json())
