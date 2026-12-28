"""The register in a SQLite file: what only SQLite knows. db_postgres.py has the same functions."""

from __future__ import annotations

import os
import sqlite3

from sqlalchemy import Connection, Engine, NullPool, create_engine, event

from .database import DatabaseError, Settings

SCHEMA = None                     # a file has no schemas
BUSY_SECONDS = 30


def exists(settings: Settings) -> bool:
    return settings.path.exists()


def prepare(settings: Settings) -> None:
    """Make the folder and the file, for this user only. What is there already is left as it is."""
    path = settings.path
    try:
        if not path.parent.exists():
            path.parent.parent.mkdir(parents=True, exist_ok=True)
            path.parent.mkdir(mode=0o700, exist_ok=True)
        os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    except FileExistsError:
        pass
    except OSError as e:
        raise DatabaseError(f"cannot make {path}: {e.strerror}") from None


def engine(settings: Settings) -> Engine:
    if not settings.path.is_file():
        raise DatabaseError(f"{settings.path} is not a file")
    uri = settings.path.as_uri() + "?mode=rw"             # never makes a file; `prepare` does
    e = create_engine("sqlite://", creator=lambda: sqlite3.connect(uri, uri=True, timeout=BUSY_SECONDS, isolation_level=None), poolclass=NullPool, hide_parameters=True)

    @event.listens_for(e, "connect")
    def _(connection, record):
        connection.execute("PRAGMA foreign_keys = ON")

    @event.listens_for(e, "begin")
    def _(connection):                                    # the driver's own transactions would leave CREATE TABLE outside
        connection.exec_driver_sql("BEGIN IMMEDIATE" if connection.get_execution_options().get("writes") else "BEGIN")

    return e


def lock(connection: Connection) -> None:
    """BEGIN IMMEDIATE has let in one writer already."""


def tables(connection: Connection) -> set[str]:
    return set(connection.exec_driver_sql("SELECT name FROM sqlite_master WHERE type IN ('table', 'view') AND name NOT LIKE 'sqlite\\_%' ESCAPE '\\'").scalars())


def make_schema(connection: Connection) -> None:
    pass
