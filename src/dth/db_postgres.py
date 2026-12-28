"""The register in PostgreSQL, in the schema `dth` of a database that other tools share: what only PostgreSQL knows. db_sqlite.py has the same functions."""

from __future__ import annotations

import psycopg
from psycopg.conninfo import conninfo_to_dict
from sqlalchemy import Connection, Engine, NullPool, create_engine, text

from .database import TOOL, DatabaseError, Settings

SCHEMA = TOOL
CONNECT_SECONDS = "10"
LOCK_KEY = 0x647468               # "dth": the advisory lock of whoever writes to this schema


def exists(settings: Settings) -> bool:
    return True                   # only a connection can tell


def prepare(settings: Settings) -> None:
    pass


def engine(settings: Settings) -> Engine:
    try:
        params = {"connect_timeout": CONNECT_SECONDS, "application_name": TOOL} | conninfo_to_dict(settings.dsn) | settings.params
    except psycopg.Error:         # its text quotes the address, with the password
        raise DatabaseError("DATABASE_DSN is not a valid postgresql://user:password@host:port/database address") from None
    return create_engine("postgresql+psycopg://", creator=lambda: psycopg.connect(**params), poolclass=NullPool, hide_parameters=True)


def lock(connection: Connection) -> None:
    connection.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": LOCK_KEY})


def tables(connection: Connection) -> set[str]:
    return set(connection.execute(text("SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = :schema AND c.relkind IN ('r', 'p', 'v', 'm')"), {"schema": SCHEMA}).scalars())


def make_schema(connection: Connection) -> None:
    if not connection.scalar(text("SELECT 1 FROM pg_namespace WHERE nspname = :schema"), {"schema": SCHEMA}):      # a user may own the schema without the right to make one
        connection.execute(text(f"CREATE SCHEMA {SCHEMA}"))
