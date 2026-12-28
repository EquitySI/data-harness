"""Which database holds the register: SQLite (default) or PostgreSQL, from the environment. Standard library only; nothing is opened here.

    DATABASE_BACKEND    sqlite (default) | postgres (also: postgresql, pg)
    DATABASE_DIR        SQLite: the folder of dth.db, hph.db and fsh.db (default ~/.lazyquant/db)
    DATABASE_DSN        sqlite:///<file>, or postgresql://...
    POSTGRES_HOST, POSTGRES_PORT, POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB, POSTGRES_SSLMODE     PostgreSQL without a DSN

These variables are shared with the tools hph and fsh. On PostgreSQL the three share one database, each in its own schema; this one is `dth`.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import parse_qsl, quote, unquote, urlsplit

TOOL = "dth"
FILE_NAME = f"{TOOL}.db"
SQLITE, POSTGRES = "sqlite", "postgres"
BACKENDS = {"": SQLITE, "sqlite": SQLITE, "postgres": POSTGRES, "postgresql": POSTGRES, "pg": POSTGRES}
POSTGRES_SCHEMES = ("postgresql", "postgres")
DEFAULT_NAME = "lazyquant"                       # the PostgreSQL user and database
SECRET = re.compile(r"password|passwd", re.I)


class DatabaseError(Exception):
    """One line for the user. It never holds a password."""


@dataclass(frozen=True)
class Settings:
    backend: str
    path: Path | None = None                                         # SQLite
    dsn: str = field(default="", repr=False)                         # PostgreSQL, one of the two
    params: dict[str, str] = field(default_factory=dict, repr=False)
    label: str = ""                                                  # for people: no password in it
    secrets: tuple[str, ...] = field(default=(), repr=False)
    notes: tuple[str, ...] = ()                                      # what `dth doctor` should say about the choice

    def redact(self, text: str) -> str:
        """`text` without a password: not the known ones, nor anything that stands where a URL has one."""
        for secret in self.secrets:
            text = text.replace(secret, "***")
        text = re.sub(r"(\w://[^\s:/@]*):[^\s@]*@", r"\1:***@", text)
        return re.sub(r"(\w*(?:password|passwd)\w*\s*=\s*)('[^']*'|[^\s&]+)", r"\1***", text, flags=re.I)


def settings(env: dict[str, str] | None = None) -> Settings:
    """The database that the environment selects. Raises DatabaseError with one line that says what is wrong."""
    env = {k: v.strip() for k, v in (os.environ if env is None else env).items()}
    name = env.get("DATABASE_BACKEND", "").lower()
    if name not in BACKENDS:
        raise DatabaseError(f"DATABASE_BACKEND={name!r} is not known: use sqlite or postgres")
    dsn = env.get("DATABASE_DSN", "")
    scheme = dsn.split(":", 1)[0].lower() if dsn else ""
    if dsn and scheme != "sqlite" and scheme not in POSTGRES_SCHEMES:
        raise DatabaseError("DATABASE_DSN must start with sqlite:/// or postgresql://")
    if BACKENDS[name] == POSTGRES:
        return _postgres(env, dsn if scheme in POSTGRES_SCHEMES else "", ignored=scheme == "sqlite")
    return _sqlite(env, dsn if scheme == "sqlite" else "", ignored=scheme in POSTGRES_SCHEMES)


# ------------------------------------------------------------------------------------------------------ SQLite
def _expand(path: str, env: dict[str, str]) -> Path:
    if path == "~" or path.startswith("~/"):
        path = str(_home(env)) + path[1:]
    return Path(path).absolute()


def _home(env: dict[str, str]) -> Path:
    return Path(env.get("HOME") or Path.home())


def _sqlite(env: dict[str, str], dsn: str, *, ignored: bool) -> Settings:
    """The first that applies: the DSN, DATABASE_DIR, the default folder. (dth never had a database before, so it has no older variable or place.)"""
    default = _home(env) / ".lazyquant" / "db" / FILE_NAME
    folder = env.get("DATABASE_DIR", "")
    if dsn:
        if not dsn.lower().startswith("sqlite:///") or dsn[10:] in ("", ":memory:") or "?" in dsn:
            raise DatabaseError("DATABASE_DSN for SQLite must name a file: sqlite:///relative.db or sqlite:////absolute/path.db")
        path = _expand(unquote(dsn[10:]), env)
    elif folder:
        path = _expand(folder, env) / FILE_NAME
    else:
        path = default
    others = [p for p in dict.fromkeys([*([_expand(folder, env) / FILE_NAME] if folder else []), default]) if p != path and p.exists()]
    notes = [f"{p} exists too and is not used" for p in others]
    if ignored:
        notes.append("DATABASE_DSN names PostgreSQL and is not used: set DATABASE_BACKEND=postgres to use it")
    return Settings(SQLITE, path=path, label=f"SQLite {path}", notes=tuple(notes))


def files(env: dict[str, str] | None = None) -> set[Path]:
    """Every database file, of any of the three tools, that this environment can mean. `dth uninstall` keeps them."""
    env = dict(os.environ if env is None else env)
    folders = [_home(env) / ".lazyquant" / "db", *([_expand(env["DATABASE_DIR"].strip(), env)] if env.get("DATABASE_DIR", "").strip() else [])]
    found = {p for folder in folders for p in folder.glob("*.db*")}
    dsn = env.get("DATABASE_DSN", "").strip()
    if dsn.lower().startswith("sqlite:///") and dsn[10:]:
        path = _expand(unquote(dsn[10:]), env)
        found |= {p for p in path.parent.glob("*") if p.name.startswith(path.name)}          # with its journal
    return found


# -------------------------------------------------------------------------------------------------- PostgreSQL
def _port(text: str, name: str) -> str:
    if not text.isascii() or not text.isdigit() or not 0 < int(text) < 65536:
        raise DatabaseError(f"{name} must be a port number (1 to 65535)")
    return text


def _postgres(env: dict[str, str], dsn: str, *, ignored: bool) -> Settings:
    notes = ("DATABASE_DSN names a SQLite file and is not used: DATABASE_BACKEND is postgres",) if ignored else ()
    if dsn:
        return _postgres_dsn(dsn, notes)
    params = {"host": env.get("POSTGRES_HOST") or "localhost", "port": _port(env.get("POSTGRES_PORT") or "5432", "POSTGRES_PORT"),
              "user": env.get("POSTGRES_USER") or DEFAULT_NAME, "dbname": env.get("POSTGRES_DB") or DEFAULT_NAME}
    if env.get("POSTGRES_SSLMODE"):
        params["sslmode"] = env["POSTGRES_SSLMODE"]
    password = env.get("POSTGRES_PASSWORD", "")
    label = _label(params["user"], params["host"], params["port"], params["dbname"])
    return Settings(POSTGRES, params=params | ({"password": password} if password else {}), label=label, secrets=_forms(password), notes=notes)


def _postgres_dsn(dsn: str, notes: tuple[str, ...]) -> Settings:
    bad = DatabaseError("DATABASE_DSN is not a valid postgresql://user:password@host:port/database address")
    try:
        url = urlsplit(dsn)
        query = dict(parse_qsl(url.query, keep_blank_values=True))
        host = url.netloc.rpartition("@")[2]                          # libpq allows several hosts, so this is not taken apart
        _ = url.port if "," not in host else None                     # a ValueError for a port that is no number
    except ValueError:
        raise bad from None
    if "://" not in dsn or url.fragment:                              # a `#` in a password cuts the address short
        raise bad
    user, name = unquote(url.username or query.get("user", "")), unquote(url.path.lstrip("/")) or query.get("dbname", "")
    missing = {k: DEFAULT_NAME for k, v in (("user", user), ("dbname", name)) if not v}
    raw = [url.password or "", *(v for k, v in query.items() if SECRET.search(k))]
    secrets = _forms(*raw)
    label = _label(user or DEFAULT_NAME, host or query.get("host", "localhost"), "", name or DEFAULT_NAME)
    return Settings(POSTGRES, dsn=dsn, params=missing, label=label, secrets=secrets, notes=notes)


def _forms(*passwords: str) -> tuple[str, ...]:
    """Every way a password can stand in a message, the longest first."""
    return tuple(sorted({form for p in passwords if p for form in (p, unquote(p), quote(p, safe=""), quote(unquote(p), safe=""))}, key=len, reverse=True))


def _label(user: str, host: str, port: str, name: str) -> str:
    return f"PostgreSQL {user}@{host}{':' + port if port else ''}/{name}, schema {TOOL}"
