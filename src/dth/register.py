"""The register: which sources, tables and categories dth has, every collection run, and up to which day each table and market is covered.

It holds facts about the lake, never market data. SQLAlchemy Core on SQLite or PostgreSQL (database.py says which); `versions.py` decides when a
version changes and `commit.py` when it is written.
"""

from __future__ import annotations

import hashlib
import json
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator

import sqlalchemy as sa

from . import db_postgres, db_sqlite
from .database import SQLITE, TOOL, DatabaseError, Settings, settings
from .versions import Content, Entry

SCHEMA_VERSION = 1
MARKER = "dth_register"           # its presence says: this file or schema is ours
REASON_LENGTH = 500


class UtcDateTime(sa.TypeDecorator):
    """An aware UTC time on both backends. SQLite stores it without a zone."""

    impl = sa.DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else value.astimezone(timezone.utc) if dialect.name == "postgresql" else value.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(self, value, dialect):
        return None if value is None else value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)


META = sa.MetaData(schema=TOOL)   # SQLite has no schemas: there the name is translated away
Text, Time = sa.String, UtcDateTime
register = sa.Table(MARKER, META, sa.Column("key", Text, primary_key=True), sa.Column("value", Text, nullable=False))
source = sa.Table("source", META, sa.Column("id", Text, primary_key=True), sa.Column("name", Text, nullable=False), sa.Column("url", Text), sa.Column("trust", Text),
                  sa.Column("cadence", Text))
category = sa.Table("category", META, sa.Column("id", Text, primary_key=True))
dataset = sa.Table("dataset", META, sa.Column("id", Text, primary_key=True), sa.Column("title", Text, nullable=False), sa.Column("domain", Text, nullable=False),
                   sa.Column("frequency", Text), sa.Column("time_column", Text))
dataset_source = sa.Table("dataset_source", META, sa.Column("dataset", sa.ForeignKey(dataset.c.id), primary_key=True), sa.Column("source", sa.ForeignKey(source.c.id), primary_key=True),
                          sa.Column("position", sa.Integer, nullable=False))
dataset_category = sa.Table("dataset_category", META, sa.Column("dataset", sa.ForeignKey(dataset.c.id), primary_key=True),
                            sa.Column("category", sa.ForeignKey(category.c.id), primary_key=True))
lake_table = sa.Table("lake", META, sa.Column("id", Text, primary_key=True), sa.Column("built_at", Time, nullable=False))
run_table = sa.Table("collection_run", META, sa.Column("id", Text, primary_key=True), sa.Column("lake", Text, nullable=False), sa.Column("dataset", Text, nullable=False),
                     sa.Column("state", Text, sa.CheckConstraint("state IN ('running', 'done', 'failed')"), nullable=False), sa.Column("started_at", Time, nullable=False),
                     sa.Column("finished_at", Time), sa.Column("reason", Text), sa.Index("collection_run_by_lake", "lake", "started_at"))
data_file = sa.Table("data_file", META, sa.Column("lake", sa.ForeignKey(lake_table.c.id), primary_key=True), sa.Column("path", Text, primary_key=True),
                     sa.Column("size", sa.BigInteger, nullable=False), sa.Column("written_ns", sa.BigInteger, nullable=False), sa.Column("sha256", Text, nullable=False))
# a table without a market column has the market '' here, and null in every answer
data_date = sa.Table("data_date", META, sa.Column("lake", sa.ForeignKey(lake_table.c.id), primary_key=True), sa.Column("dataset", Text, primary_key=True),
                     sa.Column("market", Text, primary_key=True), sa.Column("data_to", sa.Date), sa.Column("collected_at", Time, nullable=False),
                     sa.Column("version", sa.BigInteger, sa.CheckConstraint("version >= 1"), nullable=False), sa.Column("rows", sa.BigInteger, nullable=False),
                     sa.Column("digest", Text, nullable=False))
Key = tuple[str, str | None]


def ours(found: set[str], facts: dict[str, str]) -> bool:
    """Is a file or schema with these tables, and these facts in its marker table, the register of dth? False: it is empty. Raises ValueError for anything else."""
    if not found:
        return False
    version = facts.get("schema_version", "")
    if facts.get("tool") == TOOL and version.isdigit() and int(version) > SCHEMA_VERSION:
        raise ValueError("was written by a newer dth: upgrade this one")
    if facts.get("tool") != TOOL or not version.isdigit() or not found <= {t.name for t in META.tables.values()}:
        raise ValueError("holds the tables of another tool: dth does not use it. Choose another place with DATABASE_DIR or DATABASE_DSN")
    return True


class SqlRegister:
    """The register port of commit.Session. Each method is one transaction."""

    def __init__(self, chosen: Settings):
        self.settings = chosen
        self.backend = db_sqlite if chosen.backend == SQLITE else db_postgres
        self.engine = self.backend.engine(chosen).execution_options(schema_translate_map={TOOL: self.backend.SCHEMA})

    @classmethod
    def open(cls, chosen: Settings | None = None) -> SqlRegister:
        """The register of the database that the environment selects; made there when it has none."""
        chosen = chosen or settings()
        backend = db_sqlite if chosen.backend == SQLITE else db_postgres
        backend.prepare(chosen)
        self = cls(chosen)
        with self._transaction(writes=False) as c:
            ready = self._ours(c)
        if not ready:
            with self._transaction() as c:
                if not self._ours(c):                    # else another process was faster
                    self.backend.make_schema(c)
                    META.create_all(c, checkfirst=False)
                    c.execute(sa.insert(register), [{"key": "tool", "value": TOOL}, {"key": "schema_version", "value": str(SCHEMA_VERSION)}])
        return self

    @classmethod
    def look(cls, chosen: Settings | None = None) -> SqlRegister | None:
        """The same, but nothing is made: None when there is no register yet."""
        chosen = chosen or settings()
        if not (db_sqlite if chosen.backend == SQLITE else db_postgres).exists(chosen):
            return None
        self = cls(chosen)
        with self._transaction(writes=False) as c:
            return self if self._ours(c) else None

    def _ours(self, c: sa.Connection) -> bool:
        """True: our register. False: nothing at all. Anything else belongs to somebody else and is refused (DB-5)."""
        found = self.backend.tables(c)
        facts = {k: v for k, v in c.execute(sa.select(register.c.key, register.c.value))} if MARKER in found else {}
        try:
            return ours(found, facts)
        except ValueError as e:
            raise DatabaseError(f"{self.settings.label} {e}") from None

    @contextmanager
    def _transaction(self, writes: bool = True) -> Iterator[sa.Connection]:
        """One transaction; every error of the database as one line without a password."""
        try:
            with self.engine.execution_options(writes=writes).begin() as c:
                if writes:
                    self.backend.lock(c)
                yield c
        except sa.exc.SQLAlchemyError as e:
            message = self._line(e.orig if isinstance(e, sa.exc.DBAPIError) and e.orig else e)
        except self.backend_errors as e:
            message = self._line(e)
        else:
            return
        raise DatabaseError(message)                      # outside the except: the first error is not shown, it can quote the address

    @property
    def backend_errors(self) -> tuple[type[Exception], ...]:
        import sqlite3

        return (sqlite3.Error,) if self.settings.backend == SQLITE else (db_postgres.psycopg.Error,)

    def _line(self, e: BaseException) -> str:
        return self.settings.redact(f"{self.settings.label}: " + " ".join(str(e).split())[:REASON_LENGTH])

    # ------------------------------------------------------------------------------------------------ the catalog
    def describe_catalog(self) -> None:
        """Bring sources, tables and categories up to the catalog of this version of dth."""
        rows = _catalog_rows()
        mark = hashlib.sha256(json.dumps({t.name: r for t, r in rows.items()}, sort_keys=True, default=str).encode()).hexdigest()
        stored = sa.select(register.c.value).where(register.c.key == "catalog")
        with self._transaction(writes=False) as c:
            if c.scalar(stored) == mark:
                return
        with self._transaction() as c:
            for table in reversed(rows):
                c.execute(sa.delete(table))
            for table, values in rows.items():
                if values:
                    c.execute(sa.insert(table), values)
            c.execute(sa.delete(register).where(register.c.key == "catalog"))
            c.execute(sa.insert(register), {"key": "catalog", "value": mark})

    # ------------------------------------------------------------------------------------------------------- runs
    def begin(self, lake: str, run: str, dataset: str, at: datetime) -> None:
        with self._transaction() as c:
            c.execute(sa.insert(run_table), {"id": run, "lake": lake, "dataset": dataset, "state": "running", "started_at": at})

    def finish(self, lake: str, run: str, at: datetime, changed: dict[Key, Entry], files: dict[str, tuple | None]) -> None:
        """The commit of an update: its run is done, and its entries and files are the registered ones."""
        with self._transaction() as c:
            done = c.execute(sa.update(run_table).where(run_table.c.id == run, run_table.c.state == "running").values(state="done", finished_at=at))
            if done.rowcount != 1:
                raise DatabaseError("this update is not open in the register any more: nothing was written")
            _put(c, lake, changed, files)

    def fail(self, run: str, at: datetime, reason: str) -> None:
        with self._transaction() as c:
            c.execute(sa.update(run_table).where(run_table.c.id == run, run_table.c.state == "running")
                      .values(state="failed", finished_at=at, reason=self.settings.redact(" ".join(reason.split()))[:REASON_LENGTH]))

    def state(self, run: str) -> str | None:
        with self._transaction(writes=False) as c:
            return c.scalar(sa.select(run_table.c.state).where(run_table.c.id == run))

    def running(self, lake: str) -> list[str]:
        with self._transaction(writes=False) as c:
            return list(c.scalars(sa.select(run_table.c.id).where(run_table.c.lake == lake, run_table.c.state == "running").order_by(run_table.c.started_at, run_table.c.id)))

    def last_runs(self, lake: str, limit: int = 20) -> list[dict]:
        with self._transaction(writes=False) as c:
            q = sa.select(run_table).where(run_table.c.lake == lake).order_by(run_table.c.started_at.desc(), run_table.c.id).limit(limit)
            return [dict(r) for r in c.execute(q).mappings()]

    # ------------------------------------------------------------------------------------------- what the lake holds
    def knows(self, lake: str) -> bool:
        with self._transaction(writes=False) as c:
            return c.scalar(sa.select(lake_table.c.id).where(lake_table.c.id == lake)) is not None

    def entries(self, lake: str) -> dict[Key, Entry]:
        with self._transaction(writes=False) as c:
            rows = c.execute(sa.select(data_date).where(data_date.c.lake == lake).order_by(data_date.c.dataset, data_date.c.market)).all()
        return {(r.dataset, r.market or None): Entry(Content(r.digest, r.rows, r.data_to), r.version, r.collected_at) for r in rows}

    def files(self, lake: str) -> dict[str, tuple[int, int, str]]:
        """path -> size, time and digest of every file, as they were when the register took them."""
        with self._transaction(writes=False) as c:
            return {r.path: (r.size, r.written_ns, r.sha256) for r in c.execute(sa.select(data_file).where(data_file.c.lake == lake))}

    def replace(self, lake: str, at: datetime, entries: dict[Key, Entry], files: dict[str, tuple]) -> None:
        """All entries and files of this lake at once. Its runs stay."""
        with self._transaction() as c:
            for table in (data_date, data_file):
                c.execute(sa.delete(table).where(table.c.lake == lake))
            c.execute(sa.delete(lake_table).where(lake_table.c.id == lake))
            c.execute(sa.insert(lake_table), {"id": lake, "built_at": at})
            _put(c, lake, entries, files)


def _put(c: sa.Connection, lake: str, entries: dict[Key, Entry], files: dict[str, tuple | None]) -> None:
    for (table, market), e in entries.items():
        c.execute(sa.delete(data_date).where(data_date.c.lake == lake, data_date.c.dataset == table, data_date.c.market == (market or "")))
        c.execute(sa.insert(data_date), {"lake": lake, "dataset": table, "market": market or "", "data_to": e.content.data_to, "collected_at": e.collected_at,
                                         "version": e.version, "rows": e.content.rows, "digest": e.content.digest})
    for path, facts in files.items():
        c.execute(sa.delete(data_file).where(data_file.c.lake == lake, data_file.c.path == path))
        if facts:
            c.execute(sa.insert(data_file), {"lake": lake, "path": path, "size": facts[0], "written_ns": facts[1], "sha256": facts[2]})


def _catalog_rows() -> dict[sa.Table, list[dict]]:
    """The rows of the five catalog tables, parents first."""
    from .schema import all_specs
    from .skills import INSTRUMENTS, REFERENCE_GROUPS, sources, tables_of
    from .user_sources import tables

    known, specs, own = sources() | tables.sources(), all_specs(), tables.specs().values()
    used = dict.fromkeys(s for spec in specs.values() for s in spec.sources)
    return {
        source: [{"id": k, "name": known.get(k, {}).get("name") or k, **{f: known.get(k, {}).get(f) for f in ("url", "trust", "cadence")}} for k in dict.fromkeys([*known, *used])],
        category: [{"id": g} for g in REFERENCE_GROUPS],
        dataset: [{"id": s.id, "title": s.title, "domain": s.domain, "frequency": s.freq, "time_column": s.time.get("column")} for s in specs.values()],
        dataset_source: [{"dataset": s.id, "source": k, "position": n} for s in specs.values() for n, k in enumerate(dict.fromkeys(s.sources))],
        dataset_category: [{"dataset": s.id, "category": g} for g in REFERENCE_GROUPS for s in [*tables_of(g), *(s for s in own if g in (s.skills or [INSTRUMENTS]))]],
    }
