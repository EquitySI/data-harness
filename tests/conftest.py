import os

import pytest

import dth.staging as staging
import dth.store as store
import dth.validate as validate

DATABASE = ("DATABASE_DSN", "DATABASE_DIR", "POSTGRES_HOST", "POSTGRES_PORT", "POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB", "POSTGRES_SSLMODE")
WITH_POSTGRES = os.environ.get("DATABASE_BACKEND", "").strip().lower() in ("postgres", "postgresql", "pg")      # a throwaway server that the caller started


@pytest.fixture(autouse=True)
def own_register(tmp_path_factory, monkeypatch):
    """No test opens the register of the person who runs it: SQLite in a temporary folder, or the throwaway PostgreSQL server that was asked for."""
    if not WITH_POSTGRES:
        for name in (*DATABASE, "DATABASE_BACKEND"):
            monkeypatch.delenv(name, raising=False)
        monkeypatch.setenv("DATABASE_DIR", str(tmp_path_factory.mktemp("db")))
    yield
    staging.set_current(None)


@pytest.fixture()
def lake(tmp_path, monkeypatch):
    """An empty temporary lake: every table path resolves under it."""
    root = tmp_path / "lake"
    root.mkdir()
    monkeypatch.setattr(store, "DATA_DIR", root)
    monkeypatch.setattr(validate, "DATA_DIR", root)
    return root
