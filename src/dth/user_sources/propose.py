"""What dth proposes for a table that nobody has described yet: names, types, dates, a key and a category. Each proposal says how sure it is."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations

import polars as pl

from . import values
from .description import CATEGORIES, Column

SAMPLE = 20_000
RESERVED = {"market", "doc_hash", "extraction_method"}      # dth itself gives these a meaning that a source does not know
DATE_NAMES = re.compile(r"(^|_)(date|day|time|timestamp|datetime|period|month|quarter|year|ref_date|time_period|as_of|observation_date)(_|$)")
STAMP = re.compile(r"(^|_)(last_?updated?|updated?(_at)?|modified|retrieved|downloaded|extracted|generated)(_|$)")
WORDS = {
    "prices": "price prices close open high low volume ohlc adj_close quote quotes stock stocks share_price ticker symbol etf fx exchange_rate currency crypto bitcoin coin gold silver oil brent wti futures nasdaq",
    "macro": "gdp cpi inflation unemployment employment population interest rate rates yield policy_rate money m2 trade exports imports housing house household wages debt deficit indicator country countries geo percent economy economic industrial production energy emissions temperature census",
    "fundamentals": "revenue revenues earnings eps ebitda net_income assets liabilities equity balance cash_flow dividend ratio pe pb roe fiscal statement margin",
    "reference": "isin cusip figi lei sector industry classification listing listed exchange_code code codes name dictionary lookup",
    "structure": "shares_outstanding free_float ownership holder holders subsidiary constituent constituents weight weights index_weight insider_ownership",
    "flows": "flow flows foreign_buy foreign_sell net_buy short_interest open_interest positions positioning long short holdings funding put_call",
    "events": "event events announcement filing filings meeting decision release calendar split merger delisting ipo",
    "text": "title headline body article news post comment author text summary url content speech transcript",
}


@dataclass(frozen=True)
class Guess:
    value: str | tuple[str, ...]
    sure: bool
    why: str


# ---------------------------------------------------------------------------------------------------- columns
@lru_cache(maxsize=1)
def _sql_words() -> frozenset[str]:
    import duckdb

    return frozenset(w for (w,) in duckdb.connect().execute("SELECT keyword_name FROM duckdb_keywords() WHERE keyword_category IN ('reserved', 'type_function')").fetchall())


def name_of(text: str, taken: set[str], position: int) -> str:
    """A column name of dth: small letters, digits and _, no word of SQL, not taken."""
    text = unicodedata.normalize("NFKD", text.replace("đ", "d").replace("Đ", "D"))
    name = re.sub(r"[^a-z0-9]+", "_", re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", "".join(c for c in text if not unicodedata.combining(c))).lower()).strip("_")
    if not name or len(name) > 40:
        name = f"column_{position}" if not name else name[:40].rstrip("_")
    if name[0].isdigit():
        name = f"c_{name}"
    if name in RESERVED:
        name = f"src_{name}"
    if name in _sql_words():
        name += "_"
    return name if name not in taken else next(f"{name}_{n}" for n in range(2, len(taken) + 3) if f"{name}_{n}" not in taken)


def columns(frame: pl.DataFrame, decimal_comma: bool = False) -> tuple[list[Column], dict[str, str]]:
    """A name and a type for each column. -> the columns, and by column of the source what a person should decide."""
    out: list[Column] = []
    doubts: dict[str, str] = {}
    numbers = 0
    for n, (source, dtype) in enumerate(frame.schema.items(), 1):
        series = frame[source]
        kind, date_format, doubt = values.type_of(series, source, decimal_comma)
        name = name_of(source, {c.name for c in out}, n)
        numbers += kind == "f64"
        if doubt:
            doubts[source] = f"{name}: {doubt}"
        if STAMP.search(name) and series.drop_nulls().n_unique() == 1:
            doubts[source] = f"{name} is left out: it says when the source was written, and would make every row look changed at each update (keep it with --column)"
            name = ""
        out.append(Column(source, name, *_house(name, kind, date_format)))
    long = [i for i, c in enumerate(out) if c.type == "f64" and len(c.source) > 60]
    if len(long) == 1 and numbers == 1 and "value" not in {c.name for c in out}:       # a series whose title is the name of its column
        out[long[0]] = Column(out[long[0]].source, "value", "f64")
    return out, doubts


def _house(name: str, kind: str, date_format: str) -> tuple[str, str]:
    """A whole number is stored as a decimal one where the dictionary of dth has a decimal column of this name."""
    from ..schema import column_dictionary

    known = column_dictionary().get(name)
    return ("f64" if kind == "i64" and known and known.type == "f64" else kind), date_format


def settled(cols: list[Column]) -> list[Column]:
    """One name has one type in dth: a column that has the name of another one gets a name of its own."""
    from ..schema import column_dictionary

    taken = {c.name for c in cols}
    out = []
    for c in cols:
        known = column_dictionary().get(c.name)
        if known and known.type != c.type:
            name = next(n for n in (f"src_{c.name}", *(f"src_{c.name}_{k}" for k in range(2, 99))) if n not in taken)
            taken.add(name)
            c = Column(c.source, name, c.type, c.date_format)
        out.append(c)
    return out


# ------------------------------------------------------------------------------------------------ date and key
def date_column(frame: pl.DataFrame, cols: list[Column]) -> str:
    """The column that says what day a row is about: named like one, full, and with the most different days."""
    found = [c.name for c in cols if c.name and c.type in ("date", "datetime") and frame[c.name].null_count() == 0]
    named = [c for c in found if DATE_NAMES.search(c) and not STAMP.search(c)] or found
    return max(named, key=lambda c: (c == "date", frame[c].n_unique()), default="")


def key(frame: pl.DataFrame, cols: list[Column], day: str) -> Guess:
    """The smallest set of columns that names each row once, with the day in it when there is one."""
    usable = [c.name for c in cols if c.name and c.type != "f64" and frame[c.name].null_count() == 0]
    others = [c for c in usable if c != day]
    head = frame.head(SAMPLE)
    # what tells rows apart is a name or a code with few values, not a number or a free text
    others.sort(key=lambda c: (frame.schema[c] != pl.String, head[c].n_unique()))
    varied = [c for c in others if head[c].n_unique() > 1][:12]
    ids = [c for c in varied if re.search(r"(^|_)(id|key|uuid|code)$", c)]
    tries: list[tuple[str, ...]] = [(day,)] if day else []
    tries += [(c,) for c in ids]
    if day:
        tries += [(day, *more) for n in (1, 2, 3) for more in combinations(varied, n)]
    tries += [c for n in (1, 2, 3) for c in combinations(varied, n)]
    for names in tries:
        if _unique(head, names) and (head.height == frame.height or _unique(frame, names)):
            sure = frame.height > 1 and (not day or day in names)
            return Guess(names, sure, f"{' + '.join(names)} is different in each of the {frame.height:,} rows")
    return Guess((), False, "no set of up to four columns is different in each row")


def _unique(frame: pl.DataFrame, names: tuple[str, ...]) -> bool:
    return frame.select(pl.struct(names).n_unique()).item() == frame.height


def every(frame: pl.DataFrame, day: str) -> str:
    """How often the source has a new day, by the usual gap between two days."""
    if not day:
        return "event"
    gap = frame.select(pl.col(day).cast(pl.Date).unique().sort().diff().dt.total_days().median()).item()
    if gap is None:
        return "event"
    return next((name for name, low, high in (("1d", 0.5, 4), ("1w", 5, 9), ("1m", 27, 32), ("1q", 88, 93), ("1y", 360, 370)) if low <= gap <= high), "event")


# ------------------------------------------------------------------------------------------------- category
def category(names: list[str], title: str, address: str) -> Guess:
    """One of the domains of dth, by the words in the names, the title and the address. Two words for it and a clear lead make it sure."""
    words = re.findall(r"[a-z0-9]+", " ".join([*names, title, re.sub(r"%[0-9A-Fa-f]{2}", " ", address.partition("://")[2])]).lower())
    joined = f"_{'_'.join(words)}_"
    hits = {c: sorted({w for w in WORDS[c].split() if f"_{w}_" in joined}) for c in CATEGORIES}
    first, second = sorted(CATEGORIES, key=lambda c: -len(hits[c]))[:2]
    lead = len(hits[first]) - len(hits[second])
    if not hits[first]:
        return Guess("reference", False, "nothing in its names says what it is about")
    why = f"it has the word(s) {', '.join(hits[first][:6])}" + (f"; {second} is possible too ({', '.join(hits[second][:4])})" if hits[second] else "")
    return Guess(first, len(hits[first]) >= 2 and lead >= 2, why)
