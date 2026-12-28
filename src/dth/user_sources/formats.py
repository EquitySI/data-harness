"""The bytes of a source to a table of raw columns: CSV, JSON, JSON lines, Parquet, XLSX, and the same in ZIP or GZIP.

Nothing here runs anything from a file: no macro, no formula, no pickle. Everything is counted while it is unpacked (SRC-2), and a file that is not whole is
an error, never a shorter table (SRC-3).
"""

from __future__ import annotations

import codecs
import csv
import io
import json
import math
import zipfile
import zlib
from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time
from typing import Any, Iterator

import polars as pl

from .fetch import BLOCK, Limits, Meter, Refused
from .text import SourceError, quoted, several

FORMATS = ("csv", "json", "jsonl", "parquet", "xlsx")
ENDINGS = {"csv": "csv", "tsv": "csv", "txt": "csv", "tab": "csv", "json": "json", "geojson": "json", "jsonl": "jsonl", "ndjson": "jsonl", "parquet": "parquet", "pq": "parquet", "xlsx": "xlsx"}
DELIMITERS = ",;\t|"
FLAT = {pl.String: pl.String, pl.Categorical: pl.String, pl.Enum: pl.String, pl.Boolean: pl.Boolean, pl.Date: pl.Date, pl.Null: pl.Null, pl.Float32: pl.Float64, pl.Float64: pl.Float64,
        pl.Decimal: pl.Float64, **{t: pl.Int64 for t in (pl.Int8, pl.Int16, pl.Int32, pl.Int64, pl.UInt8, pl.UInt16, pl.UInt32, pl.UInt64)}}
BIG = 2**63


@dataclass(frozen=True)
class Reading:
    """How to read the bytes. What is empty is found out by looking, and then written into the description, so that the next load reads the same way."""

    format: str = ""
    member: str = ""              # the file in a ZIP that has several
    encoding: str = ""            # CSV, JSON
    delimiter: str = ""           # CSV
    skip: int = -1                # CSV, XLSX: rows above the header
    records: str | None = None    # JSON: where the rows are, such as data.items; "" is the top
    sheet: str = ""               # XLSX with several sheets


@dataclass(frozen=True)
class Raw:
    frame: pl.DataFrame           # columns named as in the source
    reading: Reading
    meta: dict = field(default_factory=dict)          # what stands beside the rows of a JSON answer
    notes: list[str] = field(default_factory=list)    # what a person should know about the reading


def read(body: bytes, reading: Reading = Reading(), limits: Limits = Limits(), file_name: str = "") -> Raw:
    """The table in these bytes. Raises SourceError when it is not whole, not a table, or over a limit."""
    try:
        return _weighed(_read(body, reading, limits, file_name), limits)
    except RecursionError:
        raise SourceError("the data is nested too deeply") from None


def _read(body: bytes, reading: Reading, limits: Limits, file_name: str) -> Raw:
    room = Meter(limits.unpacked, "bytes when unpacked")
    if body[:2] == b"\x1f\x8b":
        body, file_name = gunzip(body, room), file_name.removesuffix(".gz")
    if body[:4] in (b"PK\x03\x04", b"PK\x05\x06"):
        with _zip(body) as archive:
            names = [i.filename for i in archive.infolist() if not i.is_dir()]
            if "xl/workbook.xml" not in names:
                member = _member(names, reading.member)
                body, file_name = _unzip(archive, member, room), member
                if body[:2] == b"\x1f\x8b" or (body[:4] == b"PK\x03\x04" and not _is_xlsx(body)):
                    raise SourceError(f"{quoted(member)} in the ZIP is packed once more: dth unpacks once")
    found = _format(body, file_name)
    if reading.format and found != reading.format and not {found, reading.format} <= {"csv", "json", "jsonl"}:
        raise SourceError(f"the source sends {found}, not {reading.format}")
    reading = replace(reading, format=reading.format or found)
    return {"csv": _csv, "json": _json, "jsonl": _jsonl, "parquet": _parquet, "xlsx": _xlsx}[reading.format](body, reading, limits)


def _weighed(raw: Raw, limits: Limits) -> Raw:
    """A small file can name one long text a million times: what counts is what the table holds."""
    frame = raw.frame
    if frame.width > limits.columns:
        raise Refused(f"the table has {frame.width:,} columns, more than the limit of {limits.columns:,}: nothing was stored")
    if frame.height > limits.rows:
        raise Refused(f"the table has more than {limits.rows:,} rows, the limit of dth: nothing was stored")
    texts = [c for c, t in frame.schema.items() if t == pl.String]
    if texts:
        Meter(limits.unpacked, "bytes of text").take(sum(n or 0 for n in frame.select(pl.col(texts).str.len_bytes().cast(pl.Int64).sum()).row(0)))
    return raw


# ------------------------------------------------------------------------------------------------ packed files
def gunzip(body: bytes, room: Meter) -> bytes:
    out, rest = [], body
    while rest:
        unpack = zlib.decompressobj(31)
        data = rest
        while not unpack.eof:
            try:
                block = unpack.decompress(data, min(BLOCK, room.left + 1))
            except zlib.error:
                raise SourceError("the GZIP file is damaged") from None
            data = unpack.unconsumed_tail
            if not block and not data and not unpack.eof:
                raise SourceError("the GZIP file is not complete")
            room.take(len(block))
            out.append(block)
        rest = unpack.unused_data
        if rest[:2] != b"\x1f\x8b":                                        # zeros or a remark after the last part
            break
    return b"".join(out)


def _zip(body: bytes) -> zipfile.ZipFile:
    try:
        return zipfile.ZipFile(io.BytesIO(body))
    except (zipfile.BadZipFile, ValueError, NotImplementedError, OSError):
        raise SourceError("the ZIP file is damaged or not complete") from None


def _is_xlsx(body: bytes) -> bool:
    with _zip(body) as archive:
        return "xl/workbook.xml" in archive.namelist()


def _member(names: list[str], wanted: str) -> str:
    """The one data file of a ZIP. Names are only compared, nothing is written to a disk."""
    usable = [n for n in names if n.lower().rpartition(".")[2] in ENDINGS and not n.startswith("__MACOSX/")]
    if wanted:
        if wanted not in names:
            raise SourceError(f"the ZIP has no file {quoted(wanted)} (any more). It has: {several(names)}")
        return wanted
    if len(usable) != 1:
        raise SourceError(f"the ZIP has {len(usable)} files that can be a table; name one with --member. It has: {several(usable or names, 20)}")
    return usable[0]


def _unzip(archive: zipfile.ZipFile, member: str, room: Meter) -> bytes:
    blocks = []
    try:
        with archive.open(member) as f:
            while block := f.read(min(BLOCK, room.left + 1)):
                room.take(len(block))
                blocks.append(block)
    except (zipfile.BadZipFile, zlib.error, EOFError, ValueError, NotImplementedError, OSError):
        raise SourceError(f"{quoted(member)} in the ZIP is damaged or packed in a way dth does not know") from None
    except RuntimeError:                                                   # zipfile's word for a password
        raise Refused(f"{quoted(member)} in the ZIP needs a password: dth does not get round it") from None
    return b"".join(blocks)


def _format(body: bytes, file_name: str) -> str:
    if body[:4] == b"PAR1":
        return "parquet"
    if body[:4] == b"PK\x03\x04":
        return "xlsx"
    if body[:4] == b"%PDF":
        raise SourceError("this is a PDF, not a table: read it with `dth pdf-prep` (references/pdf-understand.md of the skill)")
    if body[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise SourceError("this is an old Excel file (.xls): dth reads XLSX, CSV, JSON and Parquet")
    start = body[:4000].lstrip(codecs.BOM_UTF8 + b" \t\r\n\0").lower()
    if start[:1] == b"<":
        what = "a web page" if b"<html" in start or b"<!doctype html" in start else "XML"
        raise SourceError(f"the source sends {what}, not a table. Look for the address of the file itself; a page can also be a login, which dth does not get round")
    if start[:1] in (b"{", b"["):
        ending = ENDINGS.get(file_name.lower().rpartition(".")[2])
        return ending if ending in ("json", "jsonl") else "jsonl" if _lines_of_json(body) else "json"
    if b"\0" in body[:4000] and not body.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        raise SourceError("this is a format dth does not know. It reads CSV, JSON, JSON lines, Parquet and XLSX, also in ZIP or GZIP")
    return "csv"


def _lines_of_json(body: bytes) -> bool:
    first, _, rest = body.lstrip().partition(b"\n")
    try:
        return isinstance(json.loads(first), dict) and rest.lstrip()[:1] == b"{"
    except (ValueError, RecursionError):
        return False


def _text(body: bytes, reading: Reading) -> tuple[str, str]:
    for encoding in [reading.encoding] if reading.encoding else ["utf-16"] if body[:2] in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE) else ["utf-8", "cp1252"]:
        try:
            return codecs.decode(body, encoding).removeprefix("\ufeff"), encoding
        except (ValueError, LookupError):
            continue
    raise SourceError(f"the text is not written in {quoted(reading.encoding)}" if reading.encoding else "the text is in an encoding that dth cannot tell: name it with --encoding")


# -------------------------------------------------------------------------------------------------------- CSV
def _csv(body: bytes, reading: Reading, limits: Limits) -> Raw:
    text, encoding = _text(body, reading)
    notes = [f"the text is read as {encoding}, a guess"] if encoding == "cp1252" and not reading.encoding else []
    head = [line for line in text[:200_000].splitlines()[:200] if line.strip()][:50]
    if not head:
        raise SourceError("the source sent an empty file")
    delimiter = reading.delimiter or _delimiter(head)
    reading = replace(reading, encoding=encoding, delimiter=delimiter)
    rows = (row for row in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True) if row)
    try:
        return _with_header(rows, reading, limits, notes)
    except csv.Error as e:
        raise SourceError(f"the CSV is not valid: {quoted(e)}") from None


def _delimiter(lines: list[str]) -> str:
    """The one that cuts most lines into the same number of fields, more than one."""
    def score(d: str) -> tuple[int, int]:
        try:
            widths = Counter(len(row) for row in csv.reader(lines, delimiter=d) if len(row) > 1)
        except csv.Error:
            return 0, 0
        return max(((n, width) for width, n in widths.items()), default=(0, 0))

    return max(DELIMITERS, key=score)


def _with_header(rows: Iterator[list], reading: Reading, limits: Limits, notes: list[str]) -> Raw:
    """CSV and XLSX: rows of cells, the first of them names the columns. Remarks above it are skipped."""
    first = []
    for row in rows:
        first.append(row)
        if len(first) == 50:
            break
    skip = reading.skip
    if skip < 0:
        usual = Counter(len(_trim(r)) for r in first).most_common(1)[0][0] if first else 0
        width = max((len(_trim(r)) for r in first), default=0)
        usual = width if sum(len(_trim(r)) == width for r in first) * 2 >= len(first) else usual
        skip = next((n for n, r in enumerate(first) if len(_trim(r)) >= usual), 0)
        if skip:
            notes.append(f"{skip} row(s) above the header are left out")
    if len(first) <= skip:
        raise SourceError("the source has no header where it had one" if reading.skip > 0 else "the source sent no rows")
    names = _names(_trim(first[skip]))
    if len(names) > limits.columns:
        raise Refused(f"the table has {len(names):,} columns, more than the limit of {limits.columns:,}: nothing was stored")

    def checked() -> Iterator[list]:
        count = skip + 1
        for part in (first[skip + 1:], rows):
            for row in part:
                count += 1
                if len(row) > len(names):
                    row = _trim(row) + [None] * (len(names) - len(_trim(row)))
                elif len(row) < len(names) and reading.format == "xlsx":
                    row = row + [None] * (len(names) - len(row))
                if len(row) != len(names):
                    raise SourceError(f"row {count} has {len(row)} cells and the header has {len(names)}: the file is damaged, or its header is another row (--skip-rows)")
                yield row

    return Raw(_frame(names, checked(), limits), replace(reading, skip=skip), notes=notes)


def _trim(row: list) -> list:
    n = len(row)
    while n and (row[n - 1] is None or row[n - 1] == ""):
        n -= 1
    return row[:n]


def _names(cells: list) -> list[str]:
    """The names as they stand there; an empty one gets a number, a repeated one too."""
    out: list[str] = []
    for n, cell in enumerate(cells, 1):
        name = "" if cell is None else str(cell).strip()
        name = name or f"column {n}"
        out.append(name if name not in out else next(f"{name} ({k})" for k in range(2, n + 2) if f"{name} ({k})" not in out))
    return out


def _frame(names: list[str], rows: Iterator[list], limits: Limits) -> pl.DataFrame:
    """Rows of Python values to columns of one type each, in parts, so that a big file needs no memory for a second copy."""
    parts, block, room, count = [], [], Meter(limits.unpacked, "bytes of text"), 0
    kinds: list[set[type]] = [set() for _ in names]

    def close() -> None:
        columns = [list(c) for c in zip(*block)] if block else [[] for _ in names]
        for known, values in zip(kinds, columns):
            known.update({type(v) for v in values} - {type(None)})
            if int in known and any(type(v) is int and not -BIG <= v < BIG for v in values):
                known.add(float)
        room.take(sum(len(v) for c in columns for v in c if type(v) is str))
        parts.append(columns)
        block.clear()

    for row in rows:
        count += 1
        if count > limits.rows:
            raise Refused(f"the table has more than {limits.rows:,} rows, the limit of dth: nothing was stored")
        block.append(row)
        if len(block) == 50_000:
            close()
    close()
    return pl.concat([pl.DataFrame([_series(n, k, v) for n, k, v in zip(names, kinds, columns)]) for columns in parts]) if names else pl.DataFrame()


def _series(name: str, kinds: set[type], values: list) -> pl.Series:
    if kinds <= {str}:
        return pl.Series(name, values, dtype=pl.String if kinds else pl.Null)
    if kinds == {bool}:
        return pl.Series(name, values, dtype=pl.Boolean)
    if kinds == {int}:
        return pl.Series(name, values, dtype=pl.Int64)
    if kinds <= {int, float}:
        return pl.Series(name, [None if v is None else _float(v) for v in values], dtype=pl.Float64)
    if kinds == {date}:
        return pl.Series(name, values, dtype=pl.Date)
    if kinds <= {date, datetime}:
        return pl.Series(name, [datetime(v.year, v.month, v.day) if type(v) is date else v for v in values], dtype=pl.Datetime("ms"))
    return pl.Series(name, [v if v is None or type(v) is str else _as_text(v) for v in values], dtype=pl.String)


def _float(v: Any) -> float | None:
    try:
        v = float(v)
    except OverflowError:
        return None
    return v if math.isfinite(v) else None


def _as_text(v: Any) -> str:
    return v.isoformat() if isinstance(v, (date, time)) else json.dumps(v, ensure_ascii=False, sort_keys=True)


# ------------------------------------------------------------------------------------------------------- JSON
def _loads(text: str, what: str) -> Any:
    try:
        return json.loads(text, parse_constant=lambda _: None)             # NaN and Infinity are no values
    except ValueError as e:
        where = f" (line {e.lineno})" if isinstance(e, json.JSONDecodeError) else ""
        raise SourceError(f"the {what} is not valid or not complete{where}") from None


def _json(body: bytes, reading: Reading, limits: Limits) -> Raw:
    text, encoding = _text(body, reading)
    data = _loads(text, "JSON")
    if reading.records is None:
        path = _find_records(data)
        if path is None:
            raise SourceError("the JSON has no list of rows: name the place with --records, such as data.items")
    else:
        path = reading.records
    found = data
    for step in path.split(".") if path else []:
        if isinstance(found, dict) and step in found:
            found = found[step]
        elif isinstance(found, list) and step.isdigit() and int(step) < len(found):
            found = found[int(step)]
        else:
            raise SourceError(f"the JSON has nothing at {quoted(path)} (any more)")
    if not isinstance(found, (list, dict)) or (isinstance(found, dict) and not _columnar(found)):
        raise SourceError(f"the JSON has no list of rows at {quoted(path or 'the top')}")
    meta = _beside(data, path)
    _whole(meta)
    if isinstance(found, dict):
        names = [k for k, v in found.items() if isinstance(v, list)]
        frame = _frame(names, (list(row) for row in zip(*(map(_cell, found[n]) for n in names))), limits)
    elif found and all(isinstance(r, list) for r in found):
        return replace(_with_header(iter([[_cell(c) for c in r] for r in found]), replace(reading, encoding=encoding, records=path), limits, []), meta=meta)
    else:
        frame = _objects(found, limits)
    return Raw(frame, replace(reading, encoding=encoding, records=path), meta)


def _jsonl(body: bytes, reading: Reading, limits: Limits) -> Raw:
    text, encoding = _text(body, reading)
    rows = [_loads(line, f"JSON in line {n}") for n, line in enumerate(text.split("\n"), 1) if line.strip()]
    return Raw(_objects(rows, limits), replace(reading, encoding=encoding))


def _columnar(v: Any) -> bool:
    """{"time": [..], "price": [..]}: lists of one length with plain values."""
    lists = [x for x in v.values() if isinstance(x, list)] if isinstance(v, dict) else []
    return len(lists) > 1 and len(lists[0]) > 0 and len({len(x) for x in lists}) == 1 and not any(isinstance(c, (dict, list)) for x in lists for c in x[:3])


def _find_records(data: Any) -> str | None:
    """The biggest table in a JSON answer, at most four steps down."""
    best, level = (0, None), [("", data)]
    for _ in range(5):
        below = []
        for path, v in level:
            if isinstance(v, list) and v and (all(isinstance(r, dict) for r in v) or (len(v) > 1 and all(isinstance(r, list) and r for r in v) and all(isinstance(c, str) for c in v[0]))):
                best = max(best, (len(v), path), key=lambda b: b[0])
            elif _columnar(v):
                best = max(best, (max(len(x) for x in v.values() if isinstance(x, list)), path), key=lambda b: b[0])
            if isinstance(v, dict):
                below += [(f"{path}.{k}" if path else k, x) for k, x in v.items() if isinstance(x, (dict, list)) and "." not in k and k]
            elif isinstance(v, list) and len(v) <= 20:
                below += [(f"{path}.{n}" if path else str(n), x) for n, x in enumerate(v) if isinstance(x, (dict, list))]
        level = below[:10_000]
    if best[1] is None and data == []:
        return ""
    return best[1]


def _beside(data: Any, path: str) -> dict:
    """The plain values that stand next to the rows, on the way to them."""
    out: dict = {}
    steps = path.split(".") if path else []
    for n in range(len(steps)):
        places = [data] if isinstance(data, dict) else [x for x in data if isinstance(x, dict)] if isinstance(data, list) and len(data) <= 20 else []
        for place in places:
            out |= {k: v for k, v in place.items() if isinstance(v, (str, int, float, bool))}
            for name in ("meta", "metadata", "_meta", "pagination", "paging", "links"):
                if isinstance(place.get(name), dict):
                    out |= {k: v for k, v in place[name].items() if isinstance(v, (str, int, float, bool))}
        data = data[int(steps[n])] if isinstance(data, list) else data[steps[n]]
    return out


def _whole(meta: dict) -> None:
    """Many addresses answer in pages. One page is not the table."""
    low = {k.lower().replace("_", ""): v for k, v in meta.items()}
    pages = [int(v) for k in ("pages", "totalpages", "pagecount") if str(v := low.get(k, "")).isdigit()]
    if any(p > 1 for p in pages) or low.get("hasmore") is True or low.get("hasnext") is True or any(isinstance(low.get(k), str) and low[k] for k in ("next", "nextpage", "nextpagetoken", "nexturl", "nextlink")):
        raise SourceError("the source gives its answer in pages and this is one of them: ask for all rows in the address (often per_page, limit or pageSize)")


def _objects(rows: list, limits: Limits) -> pl.DataFrame:
    names: dict[str, int] = {}
    flat = []
    for n, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise SourceError(f"row {n} is not a record with names")
        cells = list(_flat(row))
        row = dict(cells)
        if len(row) != len(cells):
            raise SourceError(f"row {n} has two values with one name")
        for k in row:
            names.setdefault(k, len(names))
        if len(names) > limits.columns:
            raise Refused(f"the table has more than {limits.columns:,} columns, the limit of dth: nothing was stored")
        flat.append(row)
    return _frame(list(names), ([row.get(k) for k in names] for row in flat), limits)


def _flat(row: dict, before: str = "") -> Iterator[tuple[str, Any]]:
    for k, v in row.items():
        if isinstance(v, dict) and v:
            yield from _flat(v, f"{before}{k}.")
        else:
            yield before + k, _cell(v)


def _cell(v: Any) -> Any:
    return _as_text(v) if isinstance(v, (dict, list)) else _float(v) if type(v) is float else v


# ---------------------------------------------------------------------------------------------------- Parquet
def _parquet(body: bytes, reading: Reading, limits: Limits) -> Raw:
    """With pyarrow, not with polars: for a damaged file polars can ask for all the memory there is and take the whole process down. A batch of one column at a
    time, checked and counted before it is unfolded, because a small file can name one long text a million times."""
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    is_, broken = pa.types, SourceError("the Parquet file is damaged or not complete")

    def is_text(t: pa.DataType) -> bool:
        return is_text(t.value_type) if is_.is_dictionary(t) else is_.is_string(t) or is_.is_large_string(t)

    try:
        about = pq.read_metadata(io.BytesIO(body))
        rows, columns, size = about.num_rows, about.num_columns, sum(about.row_group(n).total_byte_size for n in range(about.num_row_groups))
        types = {f.name: f.type for f in about.schema.to_arrow_schema()}
    except Exception:
        raise broken from None
    if rows > limits.rows or columns > limits.columns:
        raise Refused(f"the table has {rows:,} rows and {columns:,} columns; the limits are {limits.rows:,} and {limits.columns:,}: nothing was stored")
    Meter(limits.unpacked, "bytes when unpacked").take(max(size, rows * columns, 0))
    texts = [c for c, t in types.items() if is_text(t)]
    usable = [c for c, t in types.items() if is_text(t) or any(f(t) for f in (is_.is_integer, is_.is_floating, is_.is_boolean, is_.is_date, is_.is_timestamp, is_.is_decimal128, is_.is_null))]
    odd = [c for c in types if c not in usable]
    room = Meter(limits.unpacked, "bytes of text")
    try:
        file, series = pq.ParquetFile(io.BytesIO(body), read_dictionary=texts), []
        for c in usable:
            parts = []
            for batch in file.iter_batches(columns=[c], use_threads=False):
                part = batch.column(batch.schema.get_field_index(c))       # a column "a" brings "a.b" with it
                part.validate(full=True)
                if c in texts:
                    room.take(pc.sum(pc.take(pc.binary_length(part.dictionary), part.indices)).as_py() or 0)
                    part = part.dictionary_decode()
                parts.append(part)
            series.append(pl.Series(c, pl.from_arrow(pa.chunked_array(parts, None if parts else types[c]))))
        frame = pl.DataFrame(series)
    except Refused:
        raise
    except (Exception, pl.exceptions.PanicException):                      # a panic of polars is no Exception
        raise broken from None
    if usable and frame.height != rows:
        raise broken
    notes = [f"left out, because they are no plain values: {several(odd)}"] if odd else []
    plain = []
    for c, t in frame.schema.items():
        e = pl.col(c)
        if t.base_type() == pl.Datetime:
            e = (e.dt.convert_time_zone("UTC").dt.replace_time_zone(None) if t.time_zone else e).cast(pl.Datetime("ms"))
        else:
            e = e.cast(FLAT[t.base_type()])
        plain.append(pl.when(e.is_finite()).then(e).alias(c) if t.is_float() else e.alias(c))
    try:
        return Raw(frame.select(plain), reading, notes=notes)
    except pl.exceptions.PolarsError:
        raise SourceError("a number in the Parquet file is too big for dth") from None


# ------------------------------------------------------------------------------------------------------- XLSX
def _xlsx(body: bytes, reading: Reading, limits: Limits) -> Raw:
    """Values as they were saved. A macro in the file is never read, and a formula is never calculated."""
    import openpyxl

    with _zip(body) as archive:
        room = Meter(limits.unpacked, "bytes when unpacked")
        for part in archive.infolist():
            room.take(part.file_size)                                      # zipfile gives no more than this, whatever the packed data holds
            if part.filename.endswith((".xml", ".rels")):
                start = _unzip(archive, part.filename, Meter(limits.unpacked, "bytes when unpacked")).replace(b"\0", b"")
                if b"<!DOCTYPE" in start or b"<!ENTITY" in start:
                    raise Refused("the XLSX file defines its own XML entities: dth does not read it")
    try:
        book = openpyxl.load_workbook(io.BytesIO(body), read_only=True, data_only=True, keep_links=False)
    except Exception:
        raise SourceError("the XLSX file is damaged") from None
    notes = []
    names = [s.title for s in book.worksheets if s.sheet_state == "visible"] or [s.title for s in book.worksheets]
    if reading.sheet and reading.sheet not in book.sheetnames:
        raise SourceError(f"the file has no sheet {quoted(reading.sheet)} (any more). It has: {several(names, 20)}")
    if not names:
        raise SourceError("the XLSX file has no sheet with cells")
    sheet = reading.sheet or names[0]
    if not reading.sheet and len(names) > 1:
        reading = replace(reading, sheet=sheet)
        notes.append(f"the file has {len(names)} sheets and this is the first; another one with --sheet: {several(names, 20)}")
    page = book[sheet]
    page.reset_dimensions()                                                # what the file says about its own size can be wrong

    def rows() -> Iterator[list]:
        for row in page.iter_rows(values_only=True):
            row = _trim([_excel(c) for c in row[:limits.columns + 1]])
            if row:
                yield row

    try:
        return _with_header(rows(), reading, limits, notes)
    except (SourceError, RecursionError):
        raise
    except Exception:
        raise SourceError("the XLSX file is damaged") from None
    finally:
        book.close()


def _excel(v: Any) -> Any:
    if isinstance(v, datetime):
        return v.date() if (v.hour, v.minute, v.second, v.microsecond) == (0, 0, 0, 0) else v
    if v is None or type(v) in (str, int, date, bool):
        return None if v == "" else v
    return _float(v) if type(v) is float else str(v)
