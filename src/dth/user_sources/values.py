"""The type of a raw column, and its strict conversion: a value that does not fit is found, never dropped (rule SRC-5)."""

from __future__ import annotations

from datetime import datetime, timezone

import polars as pl

from .description import PERIODS

EMPTY = ("", "NA", "N/A", "n/a", "NaN", "nan", "null", "NULL", "None", ".", "..", "-", ":", "#N/A")       # how sources write "no value" in a column of numbers or dates
WHOLE = r"^-?(0|[1-9][0-9]{0,18})$"
NUMBER = r"^[+-]?([0-9]+(\.[0-9]*)?|\.[0-9]+)([eE][+-]?[0-9]{1,3})?$"
COMMA_NUMBER = r"^[+-]?([0-9]+(,[0-9]*)?|,[0-9]+)([eE][+-]?[0-9]{1,3})?$"
MOMENT = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}(:[0-9]{2}(\.[0-9]{1,9})?)?(Z|[+-][0-9]{2}:?[0-9]{2})?$"
DAYS = ("%Y-%m-%d", "%Y/%m/%d", "%d.%m.%Y", "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y", "%m-%d-%Y", "%d %b %Y", "%d-%b-%Y", "%b %d, %Y", "%d %B %Y", "%B %d, %Y")
SHAPE = {"%Y": "[0-9]{4}", "%m": "[0-9]{1,2}", "%d": "[0-9]{1,2}", "%b": "[A-Za-z]{3}", "%B": "[A-Za-z]{3,9}", "%y": "[0-9]{2}", "%j": "[0-9]{3}"}
PERIOD = {"month": r"^([0-9]{4})[-/]?M?([0-9]{2})$", "quarter": r"^([0-9]{4})[- ]?[Qq]([1-4])$", "year": r"^([12][0-9]{3})$"}
DTYPES = {"str": pl.String, "f64": pl.Float64, "i64": pl.Int64, "bool": pl.Boolean, "date": pl.Date, "datetime": pl.Datetime("ms")}
EXACT = 2**53


class Unfit(Exception):
    """A value is not of the type; .value is the first one."""

    def __init__(self, value):
        super().__init__(value)
        self.value = value


def _filled(s: pl.Series) -> pl.Series:
    """Without what means "no value"."""
    s = s.str.strip_chars()
    return s.to_frame("v").select(pl.when(~pl.col("v").is_in(EMPTY)).then("v")).to_series()


def _all(s: pl.Series, pattern: str) -> bool:
    return bool(s.str.contains(pattern).all())


# ------------------------------------------------------------------------------------------- which type it has
def type_of(s: pl.Series, name: str, decimal_comma: bool = False) -> tuple[str, str, str]:
    """-> type, date format, and a doubt that a person has to settle ("" = none)."""
    base = s.dtype.base_type()
    if base == pl.Null:
        return "str", "", "it holds no value at all"
    if base != pl.String:
        kind = {pl.Float64: "f64", pl.Boolean: "bool", pl.Date: "date", pl.Datetime: "datetime", pl.Int64: "i64"}[base]
        return ("date", "year", "") if kind == "i64" and _is_year(s.cast(pl.String), name) else (kind, "", "")
    full = _filled(s).drop_nulls()
    if full.is_empty():
        return "str", "", "it holds no value at all"
    if _is_year(full, name):
        return "date", "year", ""
    if _all(full, WHOLE) and full.cast(pl.Int64, strict=False).null_count() == 0:
        return "i64", "", ""
    if _all(full, NUMBER) and not _codes(full):
        return "f64", "", ""
    if _all(full, COMMA_NUMBER) and full.str.contains(",", literal=True).any() and not _codes(full):
        return ("f64", "", "") if decimal_comma else ("str", "", "its numbers have a decimal comma: read them with --decimal-comma")
    if set(full.str.to_lowercase().unique()) <= {"true", "false"}:
        return "bool", "", ""
    if _all(full, MOMENT):
        return "datetime", "", "" if _all(full, r"(Z|[+-][0-9]{2}:?[0-9]{2})$") else "its times name no zone and are taken as UTC"
    for period in ("quarter", "month"):
        if _all(full, PERIOD[period]) and _fits(full, period):
            return "date", period, ""
    found = [f for f in DAYS if _fits(full, f)]
    if len(found) > 1 and any(not _dates(full, found[0]).equals(_dates(full, f)) for f in found[1:]):
        return "str", "", f"its dates can be read in {len(found)} ways ({', '.join(found)}): say which with --date-format"
    if found:
        return "date", "" if found[0] == "%Y-%m-%d" else found[0], ""
    return "str", "", ""


def _is_year(full: pl.Series, name: str) -> bool:
    last = name.lower().replace("_", " ").split()[-1:] or [""]
    if last[0] not in ("year", "date", "period", "time", "yr", "annee", "jahr"):
        return False
    return _all(full.drop_nulls(), PERIOD["year"])


def _codes(full: pl.Series) -> bool:
    """0012 is a code, not the number 12."""
    return bool(full.str.contains(r"^[+-]?0[0-9]").any())


def _fits(full: pl.Series, date_format: str) -> bool:
    found = _dates(full, date_format)
    return found is not None and found.null_count() == 0


def _dates(s: pl.Series, date_format: str) -> pl.Series | None:
    """The day of each text, null where it has none in this format."""
    if date_format in PERIODS:
        parts = s.to_frame("v").select(pl.col("v").str.extract(PERIOD[date_format], 1).cast(pl.Int32).alias("y"),
                                       (pl.col("v").str.extract(PERIOD[date_format], 2).cast(pl.Int32) if date_format != "year" else pl.lit(12, pl.Int32)).alias("m"))
        month = pl.col("m") * 3 if date_format == "quarter" else pl.col("m")
        fine = parts.with_columns(pl.when(month.is_between(1, 12)).then(month).alias("m"))
        return fine.select(pl.date("y", "m", 1).dt.month_end()).to_series()
    shape = date_format.replace(".", r"\.")
    for sign, pattern in SHAPE.items():
        shape = shape.replace(sign, pattern)
    fits = s.to_frame("v").select(pl.when(pl.col("v").str.contains(f"^{shape}$")).then("v")).to_series()
    try:
        return fits.str.to_date(date_format, strict=False)
    except pl.exceptions.PolarsError:
        return None


# --------------------------------------------------------------------------------------------- strict conversion
def convert(s: pl.Series, kind: str, date_format: str = "", decimal_comma: bool = False) -> pl.Series:
    """The column in this type. Raises Unfit for the first value that is not of it."""
    base = s.dtype.base_type()
    if base == pl.Null:
        return s.cast(DTYPES[kind])
    if kind == "str":
        if base != pl.String:
            raise Unfit(s.drop_nulls().first())
        return s.to_frame("v").select(pl.when(pl.col("v") != "").then("v")).to_series()
    if base == pl.String:
        full = _filled(s)
        out = _from_text(full, kind, date_format, decimal_comma)
    else:
        full, out = s, _from_values(s, kind, date_format)
    if out is None:
        raise Unfit(full.drop_nulls().first())
    wrong = full.filter(full.is_not_null() & out.is_null())
    if len(wrong):
        raise Unfit(wrong.first())
    return out


def _from_text(s: pl.Series, kind: str, date_format: str, decimal_comma: bool) -> pl.Series | None:
    v = pl.col("v")
    frame = s.to_frame("v")
    if kind == "i64":
        return frame.select(pl.when(v.str.contains(WHOLE)).then(v).cast(pl.Int64, strict=False)).to_series()
    if kind == "f64":
        v = v.str.replace(",", ".", literal=True) if decimal_comma else v
        out = frame.select(pl.when(pl.col("v").str.contains(COMMA_NUMBER if decimal_comma else NUMBER)).then(v).cast(pl.Float64, strict=False)).to_series()
        return out.to_frame("v").select(pl.when(pl.col("v").is_finite()).then("v")).to_series()
    if kind == "bool":
        low = v.str.to_lowercase()
        return frame.select(pl.when(low == "true").then(True).when(low == "false").then(False)).to_series()
    if kind == "date":
        return _dates(s, date_format or "%Y-%m-%d")
    moments = {t: _moment(t) for t in frame.filter(v.str.contains(MOMENT)).to_series().unique()}
    return s.replace_strict(moments, default=None, return_dtype=DTYPES["datetime"]) if moments else pl.Series([None] * len(s), dtype=DTYPES["datetime"])


def _moment(text: str) -> datetime | None:
    try:
        t = datetime.fromisoformat(text)
        return t.astimezone(timezone.utc).replace(tzinfo=None) if t.tzinfo else t
    except (ValueError, OverflowError):
        return None


def _from_values(s: pl.Series, kind: str, date_format: str) -> pl.Series | None:
    base, v, frame = s.dtype.base_type(), pl.col("v"), s.to_frame("v")
    if DTYPES[kind].base_type() == base:
        return s.cast(DTYPES[kind])
    if kind == "f64" and base == pl.Int64:
        return frame.select(pl.when(v.is_between(-EXACT, EXACT)).then(v).cast(pl.Float64)).to_series()
    if kind == "i64" and base == pl.Float64:
        return frame.select(pl.when((v == v.floor()) & v.is_between(-EXACT, EXACT)).then(v).cast(pl.Int64, strict=False)).to_series()
    if kind == "date" and date_format in PERIODS and base == pl.Int64:
        return _dates(s.cast(pl.String), date_format)
    if kind == "datetime" and base == pl.Date:
        return s.cast(DTYPES["datetime"])
    if kind == "date" and base == pl.Datetime:
        return frame.select(pl.when(v.dt.truncate("1d") == v).then(v).cast(pl.Date)).to_series()
    return None
