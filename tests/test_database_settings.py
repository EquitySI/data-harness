"""The database contract that dth shares with hph and fsh (issue 20, DB-1 to DB-7): one test per rule, on the settings, on SQLite files, and on a
throwaway PostgreSQL server when DATABASE_BACKEND=postgres names one."""

from __future__ import annotations

import ast
import itertools
import os
import sqlite3
import stat
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

import pytest
from hypothesis import strategies as st

from conftest import DATABASE, WITH_POSTGRES
from dth import database, register
from dth.database import DatabaseError, settings
from dth.register import SqlRegister
from logic.every import every

SRC = Path(database.__file__).parent
PASSWORD = "s3cr:t/p@ss 'w\"d"
QUOTED = "s3cr%3At%2Fp%40ss%20%27w%22d"
needs_postgres = pytest.mark.skipif(not WITH_POSTGRES, reason="DATABASE_BACKEND is not postgres")


# ------------------------------------------------------------------------------------------------ DB-1
@pytest.mark.parametrize("name, backend", [(None, "sqlite"), ("", "sqlite"), ("sqlite", "sqlite"), ("SQLite ", "sqlite"), ("postgres", "postgres"), ("postgresql", "postgres"), ("pg", "postgres")])
def test_db_1_the_backend(tmp_path, name, backend):
    assert settings({"HOME": str(tmp_path)} | ({} if name is None else {"DATABASE_BACKEND": name})).backend == backend


@pytest.mark.parametrize("env", [{"DATABASE_BACKEND": "mysql"}, {"DATABASE_BACKEND": "sqlite3"}, {"DATABASE_DSN": "mysql://u:hidden@h/d"}, {"DATABASE_DSN": "sqlite://"},
                                 {"DATABASE_DSN": "sqlite:///:memory:"}, {"DATABASE_BACKEND": "pg", "POSTGRES_PORT": "54a"},
                                 {"DATABASE_BACKEND": "pg", "DATABASE_DSN": "postgresql://u:hidden@h:x/d"}])
def test_db_1_anything_else_is_one_clear_line(env):
    e = {k: v for k, v in os.environ.items() if k not in (*DATABASE, "DATABASE_BACKEND")} | {"DTH_NO_DAEMON": "1", **env}
    r = subprocess.run([sys.executable, "-m", "dth.cli", "dates", "--json"], capture_output=True, text=True, env={**e, "DTH_HOME": tempfile.gettempdir() + "/no-lake-here"})
    with pytest.raises(DatabaseError) as error:
        settings(env)
    assert "\n" not in str(error.value) and list(env)[-1] in str(error.value) and "hidden" not in str(error.value)
    assert r.returncode == 1 and r.stdout == "" and r.stderr == f"dth: {error.value}\n"


# ------------------------------------------------------------------------------------------------ DB-2
def test_db_2_the_folder_and_the_file(tmp_path):
    old = os.umask(0)
    try:
        for env, path in (({}, tmp_path / ".lazyquant" / "db" / "dth.db"), ({"DATABASE_DIR": "~/other/db"}, tmp_path / "other" / "db" / "dth.db")):
            chosen = settings({"HOME": str(tmp_path), **env})
            assert chosen.path == path and not path.parent.exists()                                # choosing makes nothing
            SqlRegister.open(chosen)
            assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700 and stat.S_IMODE(path.stat().st_mode) == 0o600
            path.parent.chmod(0o750), path.chmod(0o640)
            SqlRegister.open(chosen)
            assert stat.S_IMODE(path.parent.stat().st_mode) == 0o750 and stat.S_IMODE(path.stat().st_mode) == 0o640      # what is there is left as it is
    finally:
        os.umask(old)


# ------------------------------------------------------------------------------------------------ DB-3
def test_db_3_the_postgres_variables():
    from dth.db_postgres import SCHEMA, engine

    plain = settings({"DATABASE_BACKEND": "pg"})
    assert plain.params == {"host": "localhost", "port": "5432", "user": "lazyquant", "dbname": "lazyquant"}
    full = settings({"DATABASE_BACKEND": "pg", "POSTGRES_HOST": "h", "POSTGRES_PORT": "5433", "POSTGRES_USER": "u", "POSTGRES_PASSWORD": PASSWORD, "POSTGRES_DB": "d", "POSTGRES_SSLMODE": "require"})
    assert full.params == {"host": "h", "port": "5433", "user": "u", "password": PASSWORD, "dbname": "d", "sslmode": "require"}
    first = settings({"DATABASE_BACKEND": "pg", "DATABASE_DSN": "postgresql://h/", "POSTGRES_HOST": "not-this"})
    assert first.dsn == "postgresql://h/" and first.params == {"user": "lazyquant", "dbname": "lazyquant"}           # the DSN wins; what it leaves out has the same defaults
    whole = settings({"DATABASE_BACKEND": "pg", "DATABASE_DSN": f"postgresql://u:{QUOTED}@h:5/d"})
    assert whole.params == {} and engine(whole) is not None and SCHEMA == "dth"


@needs_postgres
def test_db_3_only_our_schema_is_touched():
    import psycopg

    from dth.db_postgres import engine

    e = engine(settings())
    with e.begin() as c:
        c.exec_driver_sql("CREATE SCHEMA IF NOT EXISTS hph")
        c.exec_driver_sql("CREATE TABLE IF NOT EXISTS hph.source (id int)")
        before = objects(c)
    reg = SqlRegister.open()
    reg.describe_catalog()
    with e.begin() as c:
        now = objects(c)
        assert {k for k in now if k[0] != "dth"} == {k for k in before if k[0] != "dth"} and any(k[0] == "dth" for k in now)
        assert c.exec_driver_sql("SELECT count(*) FROM hph.source").scalar() == 0
    assert psycopg is not None


def objects(c) -> set[tuple[str, str]]:
    return {tuple(r) for r in c.exec_driver_sql("SELECT table_schema, table_name FROM information_schema.tables WHERE table_schema NOT IN ('pg_catalog', 'information_schema')")}


# ------------------------------------------------------------------------------------------------ DB-4
PLACES = ("dsn", "folder", "default")


def subsets(names: tuple[str, ...]) -> list[tuple[str, ...]]:
    return [c for n in range(len(names) + 1) for c in itertools.combinations(names, n)]


@pytest.mark.parametrize("wrong_dsn", [False, True])
@pytest.mark.parametrize("named", subsets(PLACES[:2]), ids="+".join)
@pytest.mark.parametrize("there", subsets(PLACES), ids="+".join)
def test_db_4_which_file(there, named, wrong_dsn):
    """`there`: which files exist; `named`: which variables are set; `wrong_dsn`: a PostgreSQL address while the backend is SQLite."""
    there = set(there)
    with tempfile.TemporaryDirectory(dir="/dev/shm" if Path("/dev/shm").is_dir() else None) as tmp:
        at = {"dsn": Path(tmp) / "x" / "mine.sqlite", "folder": Path(tmp) / "dir" / "dth.db", "default": Path(tmp) / ".lazyquant" / "db" / "dth.db"}
        for place in there:
            at[place].parent.mkdir(parents=True)
            at[place].write_text(place)
        env = {"HOME": tmp} | ({"DATABASE_DIR": f"{tmp}/dir"} if "folder" in named else {})
        env |= {"DATABASE_DSN": f"sqlite:///{at['dsn']}"} if "dsn" in named else {"DATABASE_DSN": "postgresql://h/d"} if wrong_dsn else {}
        chosen = settings(env)
        want = "dsn" if "dsn" in named else "folder" if "folder" in named else "default"
        assert chosen.path == at[want], f"DB-4: variables {sorted(named)}, files {sorted(there)}: expected {want}, got {chosen.path}"
        assert {p for p in PLACES if at[p].exists()} == there and all(at[p].read_text() == p for p in there), "DB-4: choosing changed a file"
        others = {p for p in there if p != want and (p == "default" or p in named)}
        assert {p for p in PLACES if any(str(at[p]) in n for n in chosen.notes)} == others, f"DB-4: expected a note about {others}, got {chosen.notes}"
        assert any("PostgreSQL" in n for n in chosen.notes) == (wrong_dsn and "dsn" not in named)


# ------------------------------------------------------------------------------------------------ DB-5
OUR_TABLES = sorted(t.name for t in register.META.tables.values())
TABLES = st.sets(st.sampled_from([*OUR_TABLES, "hypothesis", "study", "items", "meta"]))
FACTS = st.fixed_dictionaries({}, optional={"tool": st.sampled_from(["dth", "hph", "fsh", ""]), "schema_version": st.sampled_from(["0", "1", "2", "x"])})


@every(st.tuples(TABLES, FACTS), (set(OUR_TABLES), {"tool": "dth", "schema_version": "1"}), ({"source"}, {}), (set(OUR_TABLES) | {"study"}, {"tool": "dth", "schema_version": "1"}))
def test_db_5_only_our_own_tables(found, facts):
    facts = facts if register.MARKER in found else {}
    try:
        got = register.ours(found, facts)
    except ValueError:
        got = "refused"
    want = False if not found else True if found <= set(OUR_TABLES) and facts.get("tool") == "dth" and facts.get("schema_version") in ("0", "1") else "refused"
    assert got == want, f"DB-5: tables {sorted(found)}, facts {facts}: expected {want}, got {got}"


@pytest.mark.parametrize("statements", [["CREATE TABLE study (id)"], ["CREATE TABLE source (id)"], ["CREATE TABLE dth_register (key, value)", "INSERT INTO dth_register VALUES ('tool', 'hph'), ('schema_version', '1')"]])
def test_db_5_the_file_of_another_tool_is_refused_and_not_changed(tmp_path, statements):
    path = tmp_path / "hph.db"
    db = sqlite3.connect(path)
    for s in statements:
        db.execute(s)
    db.commit(), db.close()
    before = path.read_bytes()
    chosen = settings({"DATABASE_DSN": f"sqlite:///{path}"})
    for use in (SqlRegister.open, SqlRegister.look):
        with pytest.raises(DatabaseError, match="another tool"):
            use(chosen)
    assert path.read_bytes() == before


def test_db_5_no_database_at_all_is_one_line(tmp_path):
    (tmp_path / "text.db").write_text("this is not a database, it is a long enough text" * 40)
    for path in (tmp_path / "text.db", tmp_path):
        with pytest.raises(DatabaseError) as e:
            SqlRegister.open(settings({"DATABASE_DSN": f"sqlite:///{path}"}))
        assert "\n" not in str(e.value) and str(path) in str(e.value)


# ------------------------------------------------------------------------------------------------ DB-6
def test_db_6_one_interface_and_one_module_per_backend():
    def imports(f: Path) -> set[str]:
        nodes = list(ast.walk(ast.parse(f.read_text())))
        return {a.name.split(".")[0] for n in nodes if isinstance(n, ast.Import) for a in n.names} | {n.module.split(".")[0] for n in nodes if isinstance(n, ast.ImportFrom) and n.module and not n.level}

    assert {f.name for f in SRC.rglob("*.py") if "psycopg" in imports(f)} == {"db_postgres.py"}
    assert {f.name for f in SRC.rglob("*.py") if "sqlalchemy" in imports(f)} == {"db_postgres.py", "db_sqlite.py", "register.py"}

    def functions(f: str) -> dict[str, list[str]]:
        return {n.name: [a.arg for a in n.args.args] for n in ast.parse((SRC / f).read_text()).body if isinstance(n, ast.FunctionDef)}

    assert functions("db_sqlite.py") == functions("db_postgres.py")


# ------------------------------------------------------------------------------------------------ DB-7
@pytest.mark.parametrize("env", [
    {"POSTGRES_HOST": "127.0.0.1", "POSTGRES_PORT": "1", "POSTGRES_PASSWORD": PASSWORD},
    {"DATABASE_DSN": f"postgresql://someone:{QUOTED}@127.0.0.1:1/d"},
    {"DATABASE_DSN": f"postgresql://127.0.0.1:1/d?user=someone&password={QUOTED}"},
    {"DATABASE_DSN": f"postgresql://someone:{QUOTED}@127.0.0.1:1/d?no_such_option=1"},
    {"DATABASE_DSN": f"postgresql://someone:{QUOTED}#x@127.0.0.1:1/d"},
])
def test_db_7_no_command_shows_a_password(tmp_path, env):
    e = os.environ | {"DTH_NO_DAEMON": "1", "HOME": str(tmp_path), "DTH_HOME": str(tmp_path / "lake"), "DATABASE_BACKEND": "postgres", **env}
    (tmp_path / "lake" / "data" / "prices").mkdir(parents=True)
    for words in (["doctor"], ["dates"], ["dates", "--json"], ["dates", "--rebuild"], ["update", "text_posts"], ["update", "text_posts", "--json"], ["api", "health"]):
        r = subprocess.run([sys.executable, "-m", "dth.cli", *words], capture_output=True, text=True, env=e, timeout=60)
        out = r.stdout + r.stderr
        assert "Traceback" not in out, out
        assert not [p for p in (PASSWORD, QUOTED, "s3cr") if p in out], f"DB-7: {words} shows the password: {out}"
        if words[0] == "dates":
            assert r.returncode == 1 and r.stdout == "" and r.stderr.startswith("dth: ") and r.stderr.count("\n") == 1, out
    for f in (tmp_path / "lake").rglob("*"):
        assert not f.is_file() or b"s3cr" not in f.read_bytes(), f"DB-7: the password is in {f}"


@every(st.tuples(st.text(st.characters(min_codepoint=33, max_codepoint=126), min_size=6, max_size=20).map(lambda s: "Zq9~" + s), st.sampled_from(["connection to {} failed", "a://u:{}@h/d", "password={} host=h", "x"])))
def test_db_7_an_error_text_is_redacted(password, text):
    from urllib.parse import quote

    raw = quote(password, safe="")
    for env in ({"POSTGRES_PASSWORD": password}, {"DATABASE_DSN": f"postgresql://u:{raw}@h/d"}):
        chosen = settings({"DATABASE_BACKEND": "pg", **env})
        for shown in (chosen.redact(text.format(password)), chosen.redact(text.format(raw)), repr(chosen), str(chosen), chosen.label):
            assert password not in shown and raw not in shown, f"DB-7: {password!r} is shown in {shown!r}"


@needs_postgres
def test_db_7_a_wrong_password_is_not_shown():
    e = {**os.environ, "POSTGRES_PASSWORD": f"wrong-{uuid.uuid4().hex}"}
    e.pop("DATABASE_DSN", None)
    with pytest.raises(DatabaseError) as error:
        SqlRegister.open(settings(e))
    assert "wrong-" not in str(error.value) and "\n" not in str(error.value)
