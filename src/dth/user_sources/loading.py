"""The checks of a load and what is new in it. Pure but for `answer`, which fetches; nothing here writes.

SRC-3   `check`: only a load that is whole goes on: every row has its key once, its values have their types and its day is a day
SRC-4   `merge`: rows are new, changed or equal; the same load twice changes nothing
SRC-5   `table`: the source still has the columns and types it was described with, or the load stops
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import polars as pl

from . import values
from .description import Description
from .fetch import Key, Refused, Visit
from .formats import Raw, read
from .text import SourceError, quoted, several

FIRST, LAST = date(1500, 1, 1), date(2200, 12, 31)          # a day outside of this is a mark for "no date", or a wrong format
AGAIN = "Nothing was stored. When the new form is right, take the description out (dth source remove NAME) and add the source again"


@dataclass(frozen=True)
class Counts:
    """What a load did, by rows of the load."""

    new: int
    changed: int
    equal: int

    def __str__(self) -> str:
        return f"{self.new:,} new, {self.changed:,} changed, {self.equal:,} equal"


def table(raw: Raw, d: Description) -> pl.DataFrame:
    """The rows in the columns and types of the description. Raises when the source has other ones."""
    known, now = [c.source for c in d.columns], raw.frame.columns
    gone, added = [c for c in known if c not in now], [c for c in now if c not in known]
    if gone or added:
        what = [f"{word}: {several(names)}" for word, names in (("gone", gone), ("new", added)) if names]
        raise SourceError(f"the source has changed its columns ({'; '.join(what)}). {AGAIN}")
    out = []
    for c in d.kept:
        try:
            out.append(values.convert(raw.frame[c.source], c.type, c.date_format, d.decimal_comma).alias(c.name))
        except values.Unfit as e:
            raise SourceError(f"the column {c.name} held {c.type} and now holds {quoted(e.value)}: the source has changed its types, or the value is wrong. {AGAIN}") from None
    return pl.DataFrame(out)


def check(frame: pl.DataFrame, d: Description) -> None:
    """Raises when a row has no key, or a key that another row has, or no real day."""
    for c in d.key:
        if n := frame[c].null_count():
            raise SourceError(f"{n:,} row(s) have no value in {c}, a column of the key. Nothing was stored")
    twice = frame.filter(pl.struct(d.key).is_duplicated())
    if twice.height:
        raise SourceError(f"{twice.height:,} rows share a key ({', '.join(d.key)}), for example {several(twice.select(d.key).row(0))}. Nothing was stored")
    if d.date:
        day = frame[d.date].cast(pl.Date)
        if n := day.null_count():
            raise SourceError(f"{n:,} row(s) have no day in {d.date}. Nothing was stored")
        odd = day.filter((day < FIRST) | (day > LAST))
        if len(odd):
            raise SourceError(f"{d.date} holds {odd[0]}, which is no real day. Nothing was stored")


def merge(old: pl.DataFrame | None, new: pl.DataFrame, key: tuple[str, ...]) -> tuple[pl.DataFrame, Counts]:
    """The old rows with those of a checked load in them. A row that the load does not have stays as it is."""
    if old is None or old.is_empty():
        return new.sort(key), Counts(new.height, 0, 0)
    rest = [c for c in new.columns if c not in key]
    found = new.join(old.with_columns(pl.lit(True).alias("\0known")), on=key, how="left", suffix="\0old", nulls_equal=True, maintain_order="left")
    known = pl.col("\0known").is_not_null()
    differs = pl.any_horizontal([pl.col(c).ne_missing(pl.col(f"{c}\0old")) for c in rest]) if rest else pl.lit(False)
    marks = found.select(new=~known, changed=known & differs)
    counts = Counts(marks["new"].sum(), marks["changed"].sum(), new.height - marks["new"].sum() - marks["changed"].sum())
    fresh = new.filter(marks["new"] | marks["changed"])
    if fresh.is_empty():
        return old, counts
    return pl.concat([old.join(fresh, on=key, how="anti", nulls_equal=True), fresh.select(old.columns)]).sort(key), counts


def answer(visit: Visit, d: Description, url: str, key: Key | None, empty_is_fine: bool = False) -> pl.DataFrame:
    """The checked rows that the source has at this address now."""
    got = visit.fetch(url, key)
    raw = read(got.body, d.reading, visit.limits, got.file_name)
    if raw.frame.is_empty():
        if empty_is_fine:
            return pl.DataFrame(schema={c.name: values.DTYPES[c.type] for c in d.kept})
        raise SourceError("the source sent no rows. Nothing was stored")
    no_key_inside(raw, key)
    frame = table(raw, d)
    check(frame, d)
    return frame


def no_key_inside(raw: Raw, key: Key | None) -> None:
    """A source can send the key back, in a link for example. It is never stored."""
    if key is None:
        return
    texts = [c for c, t in raw.frame.schema.items() if t == pl.String]
    found = any(key.within(c) for c in raw.frame.columns) or any(raw.frame[c].str.contains(form, literal=True).any() for c in texts for form in key.forms)
    if found:
        raise Refused(f"the source sends the value of {key.name} back in its rows, and dth never stores a key. Nothing was stored")
