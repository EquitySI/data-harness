"""`dth source`: find open data, look at an address, add it as a table, list, show, rename and remove what was added.

With --json, texts of a source stand only under `source_text`, and an error is {"ok": false, "error": ...} with exit code 1. Wrong arguments: exit code 2.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
import traceback
from dataclasses import dataclass, replace
from datetime import date, timedelta
from pathlib import Path

import polars as pl

from . import description, loading, propose, tables, values
from .description import Column, Description, checked, fill, keep_out
from .fetch import Key, Refused, Visit, read_key
from .formats import Raw, Reading, read
from .text import NOTE, SourceError, plain, quoted

MONTH = timedelta(days=31)        # how far back `look` goes for {start} when nobody said a first day


class Usage(Exception):
    """A wrong argument."""


@dataclass(frozen=True)
class Look:
    """An address with everything that dth proposes for it."""

    address: str
    reading: Reading
    columns: list[Column]
    frame: pl.DataFrame           # the kept columns, converted
    date: str
    key: propose.Guess
    category: propose.Guess
    every: str
    licence: str
    notes: list[str]
    doubts: list[str]


# ------------------------------------------------------------------------------------------------------ arguments
def _reading(a) -> Reading:
    return Reading(format=a.format or "", member=a.member or "", encoding=a.encoding or "", delimiter={"tab": "\t", "\\t": "\t"}.get(a.delimiter, a.delimiter) or "",
                   skip=-1 if a.skip_rows is None else a.skip_rows, records=a.records, sheet=a.sheet or "")


def _key(a) -> Key | None:
    if a.key_env:
        return read_key(a.key_env, a.key_header or "", a.key_param or "")
    if a.key_header or a.key_param:
        raise Usage("--key-header and --key-param need --key-env NAME, the variable that holds the key")
    return None


def _pairs(items: list[str] | None, what: str) -> dict[str, str]:
    out = {}
    for item in items or []:
        left, sep, right = item.rpartition("=")
        if not sep or not left or not right:
            raise Usage(f"{what} takes COLUMN=VALUE, not {quoted(item)}")
        out[left] = right
    return out


def _chosen(cols: list[Column], a) -> list[Column]:
    """The proposed columns with what the caller wants instead. A column is named as in the source, or as in dth."""
    own, formats, drop = _pairs(a.column, "--column"), _pairs(a.date_format, "--date-format"), set(a.drop or [])
    known = {c.source for c in cols} | {c.name for c in cols if c.name}
    for name in [*own, *formats, *drop]:
        if name not in known:
            raise Usage(f"the source has no column {quoted(name)}. It has: {', '.join(quoted(c.source) for c in cols[:40])}")
    out = []
    for c in cols:
        def of(given):
            return given.get(c.source, given.get(c.name) if c.name else None)

        if c.source in drop or c.name in drop:
            c = Column(c.source, "")
        elif wanted := of(own):
            name, _, kind = wanted.partition(":")
            if not re.fullmatch(r"[a-z_][a-z0-9_]{0,59}", name) or (kind and kind not in description.TYPES):
                raise Usage(f"--column takes SOURCE=name or SOURCE=name:type, with a type of {', '.join(description.TYPES)}")
            if name in propose.RESERVED:
                raise Usage(f"{name} has a meaning of its own in dth: choose another name")
            c = Column(c.source, name, kind or c.type, c.date_format if (kind or c.type) == c.type else "")
        if form := of(formats):
            if form not in description.PERIODS and not re.fullmatch(r"(%[YmdbByj]|[-_./, ]){2,20}", form):
                raise Usage("--date-format takes COLUMN=%d/%m/%Y (with %Y %m %d %b %B %y %j), or month, quarter, year")
            c = replace(c, name=c.name or propose.name_of(c.source, set(), 1), type="date", date_format="" if form == "%Y-%m-%d" else form)
        out.append(c)
    if not [c for c in out if c.name]:
        raise Usage("every column is left out")
    return out


# ----------------------------------------------------------------------------------------------------------- look
def _look(a) -> tuple[Look, Raw, Key | None]:
    key = _key(a)
    keep_out(key, a.url, *(str(v) for v in vars(a).values() if isinstance(v, str) and v != a.key_env))
    description.check_address(a.url)
    first = description.day(a.start) if a.start else date.today() - MONTH
    visit = Visit()
    got = visit.fetch(fill(a.url, first, date.today()), key)
    raw = read(got.body, _reading(a), visit.limits, got.file_name)
    if raw.frame.is_empty():
        raise SourceError("the source sent no rows")
    loading.no_key_inside(raw, key)
    proposed, doubts = propose.columns(raw.frame, a.decimal_comma)
    decided = _pairs(a.column, "--column").keys() | _pairs(a.date_format, "--date-format").keys() | set(a.drop or [])
    open_ = [doubts[c.source] for c in proposed if c.source in doubts and not decided & {c.source, c.name}]
    cols = propose.settled(_chosen(proposed, a))
    frame = pl.DataFrame([_converted(raw, c, a.decimal_comma) for c in cols if c.name])
    day = _named(a.date, cols, "--date") if a.date else propose.date_column(frame, cols)
    guess = propose.key(frame, cols, day)
    if a.key:
        guess = propose.Guess(tuple(_named(k.strip(), cols, "--key") for k in a.key.split(",") if k.strip()), True, "as asked")
    kind = propose.category([c.name for c in cols], " ".join([a.title or "", *(str(v) for v in raw.meta.values() if isinstance(v, str))])[:2000], a.url)
    if a.category:
        kind = propose.Guess(a.category, True, "as asked")
    licence = a.licence or next((str(v) for k, v in raw.meta.items() if k.lower() in ("license", "licence", "license_title", "rights")), "") or _licence(got.link)
    keep_out(key, licence)
    return Look(a.url, raw.reading, cols, frame, day, guess, kind, a.every or propose.every(frame, day), plain(licence), raw.notes, open_), raw, key


def _converted(raw: Raw, c: Column, decimal_comma: bool) -> pl.Series:
    try:
        return values.convert(raw.frame[c.source], c.type, c.date_format, decimal_comma).alias(c.name)
    except values.Unfit as e:
        raise SourceError(f"{c.name} cannot be {c.type}{f' ({c.date_format})' if c.date_format else ''}: it holds {quoted(e.value)}") from None


def _named(name: str, cols: list[Column], what: str) -> str:
    found = [c.name for c in cols if c.name and name in (c.name, c.source)]
    if not found:
        raise Usage(f"{what}: there is no column {quoted(name)}. There are: {', '.join(c.name for c in cols if c.name)}")
    return found[0]


def _licence(link: str) -> str:
    found = re.search(r'<([^<>]{1,300})>\s*;[^,]*rel="?licen[sc]e"?', link)
    return found[1] if found else ""


def _shown(look: Look) -> dict:
    """What `look` says, for a program. Names of columns are made by dth; everything the source wrote is under source_text."""
    days = look.frame[look.date].drop_nulls() if look.date else None
    r = look.reading
    return {
        "ok": True, "address": look.address, "format": r.format, "rows": look.frame.height,
        "reading": {"encoding": r.encoding, "delimiter": r.delimiter, "rows_above_the_header": max(r.skip, 0)},
        "columns": [{"name": c.name or None, "type": c.type if c.name else None, "date_format": c.date_format or None, "kept": bool(c.name),
                     "empty": look.frame[c.name].null_count() if c.name else None, "source_text": {"name": plain(c.source), "example": _example(look, c)}} for c in look.columns],
        "date": look.date or None, "first_day": str(days.min())[:10] if days is not None else None, "last_day": str(days.max())[:10] if days is not None else None,
        "key": {"columns": list(look.key.value), "sure": look.key.sure, "why": look.key.why},
        "category": {"value": look.category.value, "sure": look.category.sure, "why": look.category.why, "possible": list(description.CATEGORIES)},
        "every": look.every, "doubts": look.doubts, "notes": look.notes,
        "source_text": {"licence": look.licence or None, "member": plain(r.member) or None, "records": r.records and plain(r.records), "sheet": plain(r.sheet) or None}, "note": NOTE,
    }


def _example(look: Look, c: Column) -> str | None:
    if not c.name:
        return None
    first = look.frame[c.name].drop_nulls().head(1)
    return plain(first[0], 60) if len(first) else None


def look(a) -> int:
    seen, _, _ = _look(a)
    if a.json:
        return _print(_shown(seen))
    s = _shown(seen)
    print(f"{s['format']}, {s['rows']:,} rows" + (f", {s['first_day']} to {s['last_day']}" if s["date"] else "") + f", licence {quoted(seen.licence) if seen.licence else 'not stated'}\n")
    print(f"{'column':<24} {'type':<9} {'in the source':<34} example")
    for c in s["columns"]:
        kind = (c["type"] or "-") + (f" ({c['date_format']})" if c["date_format"] else "")
        print(f"{c['name'] or '(left out)':<24} {kind:<9} {quoted(c['source_text']['name'], 30):<34} {quoted(c['source_text']['example']) if c['source_text']['example'] else ''}")
    print(f"\nkey       {', '.join(s['key']['columns']) or '?'}{'' if s['key']['sure'] else '   NOT SURE'}: {s['key']['why']}")
    print(f"category  {s['category']['value']}{'' if s['category']['sure'] else '   NOT SURE'}: {s['category']['why']}")
    print(f"every     {s['every']}")
    for text in [*seen.notes, *seen.doubts]:
        print(f"note      {text}")
    print(f"\nAdd it:   dth source add {shlex.quote(a.url)} --table NAME" + ("" if seen.category.sure else f" --category {'|'.join(description.CATEGORIES)}") + ("" if seen.key.value else " --key COLUMN,COLUMN")
          + f"\n{NOTE}")
    return 0


# ------------------------------------------------------------------------------------------------------------ add
def add(a) -> int:
    _free(a.table)
    if "{start" in a.url and not a.start:
        raise Usage("the address has a {start}: say with --start YYYY-MM-DD from which day on you want the rows")
    seen, raw, key = _look(a)
    if not seen.category.sure:
        raise SourceError(f"the category is not sure (perhaps {seen.category.value}: {seen.category.why}). Say it with --category: {', '.join(description.CATEGORIES)}")
    if not a.date_format and (ways := [d for d in seen.doubts if "--date-format" in d]):
        raise SourceError(ways[0])
    title = plain(a.title or a.table.replace("_", " "), 200)
    d = checked(Description(
        table=a.table, title=title, address=a.url, category=seen.category.value, every=seen.every, key=seen.key.value, columns=tuple(seen.columns), date=seen.date, reading=seen.reading,
        decimal_comma=a.decimal_comma, first_day=a.start or "", licence=seen.licence, trust=a.trust, key_env=a.key_env or "", key_header=a.key_header or "", key_param=a.key_param or ""))
    keep_out(key, d.to_json())
    tables.fits(d)
    frame = loading.table(raw, d)
    loading.check(frame, d)
    counts = tables.add(d, frame)
    out = {"ok": True, "table": d.table, "category": d.category, "category_why": seen.category.why, "key": list(d.key), "date": d.date or None, "every": d.every,
           "rows": {"new": counts.new, "changed": counts.changed, "equal": counts.equal}, "columns": [c.name for c in d.kept], "doubts": seen.doubts, "update": f"dth update {d.table}"}
    if a.json:
        return _print(out)
    print(f"added {d.table} in {d.category} ({seen.category.why}): {counts}; key {', '.join(d.key)}")
    for text in seen.doubts:
        print(f"note: {text}")
    print(f"Read it:  dth get {d.table} --limit 5     Update it:  dth update {d.table}")
    return 0


def _free(table: str) -> None:
    """Raises when the name means something else in dth, or in SQL."""
    from ..schema import catalog_specs
    from ..skills import REFERENCE_GROUPS

    if not description.NAME.fullmatch(table):
        raise Usage("a table name has 3 to 48 small letters, digits and _, and begins with a letter")
    if table in {*catalog_specs(), *REFERENCE_GROUPS, *description.CATEGORIES, "stats", *(c.name for c in tables.clashes().values())} or propose.name_of(table, set(), 1) != table:
        raise Usage(f"{table} is taken by dth or by SQL: choose another name")


# ----------------------------------------------------------------------------------------------------------- find
def find(a) -> int:
    from .. import catalog
    from ..skills import sources
    from .catalogues import CATALOGUES, search

    words = [w for w in re.findall(r"[\w%.\-]+", " ".join(a.words).lower()) if w]
    names = [n.strip() for n in a.where.split(",") if n.strip()] if a.where else ["dth", *CATALOGUES]
    if not words or any(n not in ("dth", *CATALOGUES) for n in names):
        raise Usage(f"say what to look for; --in takes {', '.join(['dth', *CATALOGUES])}")
    own, outside = [], [n for n in names if n != "dth"]
    if "dth" in names:
        own = [{"kind": r["kind"], "id": r["id"], "where": r["where"], "source_text": {"name": plain(r["name"])}} for r in catalog.find(" ".join(words), a.limit).head(a.limit).iter_rows(named=True)]
        for k, s in sources().items():
            if all(w in " ".join([k, str(s.get("name")), str(s.get("provides"))]).lower() for w in words) and len(own) < 2 * a.limit:
                own.append({"kind": "source", "id": k, "where": "dth list", "source_text": {"name": plain(s.get("name"))}})
    found, silent = search(words, outside, a.limit) if outside else ([], {})
    out = {"ok": bool(own or found) or len(silent) < len(outside) or "dth" in names, "in_dth": own, "found": [
        {"catalogue": f.catalogue, "id": f.id, "address": f.address, "words": list(f.matched), "look": f"dth source look {shlex.quote(f.address)}",
         "source_text": {"title": plain(f.title), "about": plain(f.about, 300), "publisher": plain(f.publisher, 100), "licence": plain(f.licence, 100)}} for f in found],
        "no_answer": silent, "note": NOTE}
    if not out["ok"]:
        out["error"] = "no catalogue answered"
    if a.json:
        _print(out)
        return 0 if out["ok"] else 1
    if own:
        print("In dth already:")
        for o in own:
            print(f"  {o['kind']:<8} {o['id']:<36} {quoted(o['source_text']['name'])}   {o['where']}")
    for f in out["found"]:
        s = f["source_text"]
        print(f"\n{f['catalogue']}  {f['id']}  {quoted(s['title'], 120)}" + (f"\n  {quoted(s['about'], 160)}" if s["about"] else "") + (f"\n  licence {quoted(s['licence'])}" if s["licence"] else "") + f"\n  {f['look']}")
    for name, why in silent.items():
        print(f"\n{name} gave no answer: {why}")
    if not own and not found:
        print("nothing found")
    print(f"\n{NOTE}")
    return 0 if out["ok"] else 1


# ------------------------------------------------------------------------------------------- list, show, remove
def list_(a) -> int:
    known = tables.descriptions()
    rows = [{"table": t, "category": d.category, "every": d.every, "host": d.host, "trust": d.trust, "last_day": str(tables.last_day(t, d.date) or "") or None, "key_env": d.key_env or None,
             "source_text": {"title": d.title}} for t, d in known.items() if d and d.address]
    broken = [t for t, d in known.items() if d is None]
    kept = [t for t, d in known.items() if d and not d.address]
    clashes = tables.clashes().values()
    if a.json:
        return _print({"ok": True, "sources": rows, "without_source": kept, "unreadable": broken, "same_name": [{"table": c.table, "read_as": c.name, "say": c.note} for c in clashes], "note": NOTE})
    print(f"{'table':<30} {'category':<13} {'every':<6} {'last day':<11} {'host':<30} title" if rows else "no source was added yet: dth source find WORDS, then dth source look ADDRESS")
    for r in rows:
        print(f"{r['table']:<30} {r['category']:<13} {r['every']:<6} {r['last_day'] or '-':<11} {r['host']:<30} {quoted(r['source_text']['title'])}")
    if kept:
        print(f"without a source, the data stays: {', '.join(kept)}")
    for t in broken:
        print(tables.UNREADABLE.format(t))
    for c in clashes:
        print(c.note)
    return 0


def _described(table: str) -> Description:
    table = next((c.table for c in tables.clashes().values() if c.name == table), table)
    d = tables.descriptions().get(table, "")
    if not d:
        raise SourceError(tables.UNREADABLE.format(table) if d is None else f"{quoted(table)} was not added with dth source add (dth source list)")
    return d


def show(a) -> int:
    d = _described(a.table)
    r = d.reading
    out = {"ok": True, "table": d.table, "address": d.address or None, "category": d.category, "every": d.every, "trust": d.trust, "key": list(d.key), "date": d.date or None, "format": r.format,
           "first_day": d.first_day or None, "decimal_comma": d.decimal_comma, "key_env": d.key_env or None, "key_goes_into": {"header": d.key_header or None, "parameter": d.key_param or None},
           "columns": [{"name": c.name or None, "type": c.type if c.name else None, "date_format": c.date_format or None, "source_text": {"name": plain(c.source)}} for c in d.columns],
           "source_text": {"title": d.title, "licence": d.licence or None, "member": plain(r.member) or None, "records": r.records and plain(r.records), "sheet": plain(r.sheet) or None}, "note": NOTE}
    if a.json:
        return _print(out)
    print(f"{d.table}   {quoted(d.title)}\naddress   {d.address or '(taken out: the data stays, and is not updated)'}\nformat    {r.format}   category {d.category}   every {d.every}   trust {d.trust}")
    print(f"key       {', '.join(d.key)}   date {d.date or '-'}   licence {quoted(d.licence) if d.licence else 'not stated'}")
    if d.key_env:
        print(f"needs     the variable {d.key_env}, sent as the {'header ' + d.key_header if d.key_header else 'parameter ' + d.key_param}")
    for c in d.columns:
        print(f"  {c.name or '(left out)':<24} {c.type if c.name else '-':<9} {quoted(c.source)}")
    print(NOTE)
    return 0


def rename(a) -> int:
    d = _described(a.table)
    _free(a.new)
    tables.rename(d.table, a.new)
    if a.json:
        return _print({"ok": True, "table": a.new, "was": d.table})
    print(f"{d.table}, the table that you added, is {a.new} now, with all its rows" + (f". Update it: dth update {a.new}" if d.address else ""))
    return 0


def remove(a) -> int:
    from ..cli import _confirmed

    d = _described(a.table)
    rows = tables.stored(d.table) if a.data else None
    if a.data and not a.yes:
        if a.json:
            raise SourceError(f"this deletes the {0 if rows is None else rows.height:,} rows of {d.table}: ask the person, then add --yes")
        if not _confirmed(f"Delete the source and the {0 if rows is None else rows.height:,} rows of {d.table}? [y/N] "):
            print("nothing was removed")
            return 1
    tables.remove(d.table, a.data)
    if a.json:
        return _print({"ok": True, "table": d.table, "data": "deleted" if a.data else "kept"})
    print(f"{d.table}: the source is out" + (", and its rows are deleted" if a.data else f"; its rows stay (dth get {tables.name_of(d.table)}). Delete them too: dth source remove {d.table} --data"))
    return 0


# ------------------------------------------------------------------------------------------------------------ run
def _print(out: dict) -> int:
    print(json.dumps(out, ensure_ascii=False))
    return 0


def run(a) -> int:
    from ..database import DatabaseError
    from ..staging import LakeBusy

    try:
        return {"find": find, "look": look, "add": add, "list": list_, "show": show, "rename": rename, "remove": remove}[a.action](a)
    except Usage as e:
        code, refused, error = 2, False, str(e)
    except (SourceError, DatabaseError, LakeBusy) as e:
        code, refused, error = 1, isinstance(e, Refused), str(e)
    except Exception as e:                                                 # a mistake of dth: where, but not the text, which can hold what a source sent
        at = traceback.extract_tb(e.__traceback__)[-1]
        code, refused, error = 1, False, f"dth did not expect this: {type(e).__name__} in {Path(at.filename).name}:{at.lineno}. Please report it"
    if value := os.environ.get(getattr(a, "key_env", None) or "", ""):
        error = Key("", value).redact(error)
    if a.json:
        print(json.dumps({"ok": False, "error": error, "refused": refused}, ensure_ascii=False))
    else:
        print(f"dth source {a.action}: {error}", file=sys.stderr)
    return code
