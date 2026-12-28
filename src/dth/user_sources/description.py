"""What dth knows about a source that somebody added: data that can be read and checked, never code.

An address may hold {start} and {end}, or {start:%Y%m%d}: the first and last day that a load asks for.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from urllib.parse import parse_qsl, urlsplit

from .fetch import Key, Refused, parse
from .formats import FORMATS, Reading
from .text import SourceError, quoted

VERSION = 1
CATEGORIES = ("prices", "macro", "fundamentals", "reference", "structure", "flows", "events", "text")          # the domains of catalog/tables/*.yaml
GROUPS = {"macro": "macro", "fundamentals": "fundamentals", "structure": "market-structure", "events": "events-text", "text": "events-text"}      # `dth update --domain`
EVERY = {"1d": 1, "1w": 7, "1m": 31, "1q": 92, "1y": 366, "event": 0}
TRUST = ("official", "institutional", "aggregator", "community")
TYPES = ("str", "f64", "i64", "bool", "date", "datetime")
PERIODS = ("month", "quarter", "year")        # a date column that names a period: its last day is stored
NAME = re.compile(r"[a-z][a-z0-9_]{2,47}")
PLACE = re.compile(r"\{(start|end)(?::((?:%[Ymdjy]|[-_./]){1,12}))?\}")
SECRET = re.compile(r"(^|[_\-.])(api[_\-]?key|apikey|access[_\-]?key|(access|auth|api|session|security)?[_\-]?token|secret|password|passwd|pwd|signature|sig|credential|authorization)$", re.I)
OVERLAP = 7                       # days that an update asks for again, because sources correct their last values


@dataclass(frozen=True)
class Column:
    source: str                   # the name in the source
    name: str                     # the name in dth; "" = left out
    type: str = "str"
    date_format: str = ""         # a date: %d/%m/%Y, or month, quarter, year; empty: as the ISO norm writes it


@dataclass(frozen=True)
class Description:
    table: str
    title: str
    address: str                  # "" = no source any more, the data stays
    category: str
    every: str
    key: tuple[str, ...]
    columns: tuple[Column, ...]
    date: str = ""                # the column that says what day a row is about
    reading: Reading = field(default_factory=Reading)
    decimal_comma: bool = False
    first_day: str = ""           # what {start} is when nothing is stored
    licence: str = ""             # as the source or the person states it
    trust: str = "community"
    key_env: str = ""
    key_header: str = ""
    key_param: str = ""

    @property
    def kept(self) -> list[Column]:
        return [c for c in self.columns if c.name]

    @property
    def host(self) -> str:
        return urlsplit(self.address).hostname or ""

    @property
    def windowed(self) -> bool:
        return bool(PLACE.search(self.address))

    def to_json(self) -> str:
        return json.dumps({"description": VERSION, **asdict(self)}, sort_keys=True, ensure_ascii=False)

    @classmethod
    def from_json(cls, text: str) -> Description:
        d = json.loads(text)
        if d.pop("description") != VERSION:
            raise ValueError("written by another version of dth")
        return checked(cls(**{**d, "key": tuple(d["key"]), "columns": tuple(Column(**c) for c in d["columns"]), "reading": Reading(**d["reading"])}))


def checked(d: Description) -> Description:
    """The same description, or an error that says what is wrong with it."""
    if not NAME.fullmatch(d.table):
        raise SourceError("a table name has 3 to 48 small letters, digits and _, and begins with a letter")
    for what, value, known in (("category", d.category, CATEGORIES), ("--every", d.every, EVERY), ("trust", d.trust, TRUST), ("format", d.reading.format, FORMATS)):
        if value not in known:
            raise SourceError(f"{what} is one of {', '.join(known)}, not {quoted(value)}")
    names = [c.name for c in d.kept]
    if len(set(names)) != len(names) or not all(re.fullmatch(r"[a-z_][a-z0-9_]{0,59}", n) for n in names):
        raise SourceError("each column needs a name of its own, of small letters, digits and _")
    types = {c.name: c.type for c in d.kept}
    if not d.key:
        raise SourceError("no set of columns names each row once: give the key with --key a,b")
    if len(set(d.key)) != len(d.key) or not set(d.key) <= set(names):
        raise SourceError(f"the key {', '.join(d.key)} is not made of columns of the table: {', '.join(names)}")
    if any(types[k] == "f64" for k in d.key):
        raise SourceError("a column of decimal numbers cannot be part of the key")
    if any(c.type not in TYPES for c in d.columns):
        raise SourceError(f"a type is one of {', '.join(TYPES)}")
    if d.date and types.get(d.date) not in ("date", "datetime"):
        raise SourceError(f"the date column {quoted(d.date)} is not a date")
    if d.address:
        check_address(d.address)
    if d.first_day:
        day(d.first_day)
    return d


def day(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise SourceError(f"{quoted(text)} is not a day (YYYY-MM-DD)") from None


def check_address(template: str) -> None:
    """An address that can be saved: public in form, its places known, and no key in it (SRC-6)."""
    url = fill(template, date(2000, 1, 1), date(2000, 1, 2))
    if "{" in url or "}" in url:
        raise SourceError("an address can hold {start} and {end}, also as {start:%Y%m%d}, and no other braces")
    parse(url)
    parts = urlsplit(url)
    for name, value in [*parse_qsl(parts.query, keep_blank_values=True), *parse_qsl(parts.fragment)]:
        if value and (SECRET.search(name) or (name.lower() in ("key", "appid", "app_id") and _random(value))):
            raise Refused(f"the parameter {quoted(name)} looks like a key, and dth never saves one: put it into a variable DTH_KEY_... and use --key-env and --key-param")


def _random(value: str) -> bool:
    return len(value) >= 16 and bool(re.search(r"\d", value)) and bool(re.search(r"[A-Za-z]", value)) and value.isalnum()


def keep_out(key: Key | None, *texts: str) -> None:
    """The value of a key is never stored: not in an address, and not when a source sends it back."""
    if key and any(key.within(t) for t in texts):
        raise Refused(f"the value of {key.name} stands in what would be stored: nothing was stored")


def fill(template: str, start: date, end: date) -> str:
    return PLACE.sub(lambda m: (start if m[1] == "start" else end).strftime(m[2] or "%Y-%m-%d"), template)


def window(d: Description, last: date | None, today: date, full: bool = False) -> str:
    """The address of one load: from a week before the last stored day, or from the first day, to today."""
    first = day(d.first_day) if d.first_day else date(1900, 1, 1)
    return fill(d.address, first if full or last is None else max(first, last - timedelta(days=OVERLAP)), today)
