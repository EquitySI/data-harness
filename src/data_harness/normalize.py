"""Multimedia (PDF / HTML / XLSX) normalization, provenance, raw artifact cache, and staged ingest gate.

Every rule is loaded from `catalog/normalization.yaml` so CLI, Python callers, and extraction agents enforce one contract:
  - Monetary scales (thousand/K/nghìn, million/M/triệu/百万円/백만원, billion/B/tỷ/亿元/억원, trillion/T/兆円, 万元 ...) -> table's canonical unit
  - Share counts (thousands/millions/万股/千株 ...) -> exact shares
  - Rates/percentages/ratios/bps -> column's declared unit (percent vs ratio vs bps)
  - Physical commodity units -> canonical unit within the same physical family
  - Accounting signs and nulls: `(1,234.5)` -> -1234.5; `—`, `-`, `N/A`, `n.a.`, blank -> None (never 0.0)
  - Dates & timezones: dd/mm/yyyy, ROC calendar, Japanese eras, Vietnamese/Chinese/English text -> ISO date; `available_at` -> UTC tz-naive ms
  - Raw artifact cache: `~/.cache/equitysi-dh/raw/<source>/<doc_hash>.<ext>` (never in git)
  - Validated staging gate: `ingest_staged(table, input_path)` / `dh ingest-staged <table> <input_path>`
"""

from __future__ import annotations

import hashlib
import math
import re
import shutil
import tempfile
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
from functools import lru_cache
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import polars as pl
import yaml

from . import paths, store

SOURCE_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,63}$")
EXT_RE = re.compile(r"^[a-z0-9]{1,10}$")
DOC_HASH_RE = re.compile(r"^[0-9a-f]{64}$")
_NUM_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")

_MONETARY_CANONICAL_UNIT_RE = re.compile(r"^(?:currency|currency_base|vnd|usd|eur|gbp|jpy|cny|hkd|krw|twd|sgd|inr)(?:_(?:base|k|thousand|mn|million|bn|billion|tn|trillion))?$")


@lru_cache(maxsize=1)
def normalization_contract() -> dict[str, Any]:
    """Load `catalog/normalization.yaml` (cached)."""
    return yaml.safe_load(paths.NORMALIZATION_FILE.read_text())


def _null_tokens() -> set[str]:
    return {str(t).strip().lower() for t in normalization_contract().get("null_tokens", [])}


def _monetary_units() -> dict[str, float]:
    raw = normalization_contract()["monetary_scales"]["units"]
    return {str(k).strip().lower(): float(v) for k, v in raw.items()}


def _share_units() -> dict[str, float]:
    raw = normalization_contract()["share_scales"]["units"]
    return {str(k).strip().lower(): float(v) for k, v in raw.items()}


def _rate_units() -> dict[str, float]:
    raw = normalization_contract()["rate_scales"]["units"]
    return {str(k).strip().lower(): float(v) for k, v in raw.items()}


def _currency_symbols() -> dict[str, str]:
    return dict(normalization_contract().get("currency_symbols", {}))


def _commodity_families() -> dict[str, dict[str, Any]]:
    return dict(normalization_contract().get("commodity_units", {}))


def _commodity_key(u: str) -> str:
    """'Million Bushels' and 'million_bushels' name the same physical unit."""
    return re.sub(r"[\s\-]+", "_", str(u).strip().lower())


def _is_commodity_unit(key: str) -> bool:
    k = _commodity_key(key)
    return any(k in {_commodity_key(u) for u in fam.get("units", {})} for fam in _commodity_families().values())


def allowed_extraction_methods() -> set[str]:
    return set(normalization_contract().get("provenance", {}).get("extraction_methods", []))


# ---------------------------------------------------------------------------------------------- raw artifact cache
def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _validate_artifact_parts(source: str, ext: str, doc_hash: str | None = None) -> tuple[str, str]:
    src = source.strip().lower()
    if not SOURCE_RE.fullmatch(src) or ".." in src:
        raise ValueError(f"invalid raw artifact source id: {source!r}")
    clean_ext = ext.strip().lower().lstrip(".")
    if not EXT_RE.fullmatch(clean_ext):
        raise ValueError(f"invalid raw artifact extension: {ext!r}")
    if doc_hash is not None and not DOC_HASH_RE.fullmatch(doc_hash):
        raise ValueError(f"invalid doc_hash (expected 64 lowercase hex chars): {doc_hash!r}")
    return src, clean_ext


def raw_artifact_path(source: str, doc_hash: str, ext: str, *, raw_dir: Path | None = None) -> Path:
    src, clean_ext = _validate_artifact_parts(source, ext, doc_hash)
    base = (raw_dir or paths.RAW_DIR).resolve()
    dest = (base / src / f"{doc_hash}.{clean_ext}").resolve()
    if base not in dest.parents:
        raise ValueError("raw artifact path escapes RAW_DIR")
    return dest


def save_raw_artifact(source: str, content: bytes | str, ext: str, *, raw_dir: Path | None = None) -> tuple[str, Path]:
    """Store raw HTML/PDF/XLSX bytes under `~/.cache/equitysi-dh/raw/<source>/<doc_hash>.<ext>` atomically."""
    raw = content.encode("utf-8") if isinstance(content, str) else bytes(content)
    digest = sha256_bytes(raw)
    dest = raw_artifact_path(source, digest, ext, raw_dir=raw_dir)
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".tmp")
        tmp.write_bytes(raw)
        tmp.replace(dest)
    return digest, dest


# ---------------------------------------------------------------------------------------------- accounting numbers
def _strip_currency_prefix_suffix(s: str) -> tuple[str, str | None]:
    found_ccy: str | None = None
    # sort longest symbols first so US$ / HK$ / NT$ match before $
    syms = sorted(_currency_symbols().items(), key=lambda kv: -len(kv[0]))
    for sym, code in syms:
        if s.startswith(sym):
            rest = s[len(sym):].strip()
            if rest and (rest[0].isdigit() or rest[0] in "+-.("):
                return rest, code
        if s.endswith(sym):
            rest = s[:-len(sym)].strip()
            if rest and (rest[-1].isdigit() or rest[-1] in ".)%kKmMbBtT"):
                return rest, code
    return s, found_ccy


def parse_accounting_number(raw: Any) -> float | None:
    """Parse an accounting number into float or None (never 0.0 for null tokens).

    Handles:
      - parenthesized negatives: `(1,234.5)` -> -1234.5
      - Unicode minus `−1,234.5` and trailing minus `1,234.5-` -> -1234.5
      - null tokens: `—`, `–`, `-`, `N/A`, `n.a.`, blank -> None
      - thousands separators `,`, space, NBSP; leading/trailing currency symbols
    """
    if raw is None:
        return None
    if isinstance(raw, bool):
        raise ValueError(f"boolean is not a valid numeric value: {raw!r}")
    if isinstance(raw, (int, float)):
        v = float(raw)
        return None if (math.isnan(v) or math.isinf(v)) else v
    s = str(raw).strip()
    if s.lower() in _null_tokens():
        return None
    # normalize Unicode spaces and minus signs
    s = s.replace("\u00a0", " ").replace("\u202f", " ").replace("\u2212", "-").replace("\u2013", "-").replace("\u2014", "-").strip()
    if s.lower() in _null_tokens():
        return None

    neg = False
    if s.startswith("(") and s.endswith(")"):
        neg = True
        s = s[1:-1].strip()
    elif s.endswith("-") and len(s) > 1 and s[0] != "-":
        neg = True
        s = s[:-1].strip()

    s, _ = _strip_currency_prefix_suffix(s)
    # strip trailing % or bps only if caller uses parse_accounting_number directly? No: leave % / scale detection to specialized parsers,
    # except clean plain numbers here.
    s = s.replace(",", "").replace(" ", "").replace("_", "")
    if s.startswith("+"):
        s = s[1:]
    if s.startswith("-"):
        neg = not neg
        s = s[1:]
    if not s or not _NUM_RE.fullmatch(s):
        raise ValueError(f"cannot parse accounting number: {raw!r}")
    val = float(s)
    if math.isnan(val) or math.isinf(val):
        return None
    return -val if neg and val != 0.0 else (0.0 if val == 0.0 else val)


# ---------------------------------------------------------------------------------------------- unit scales
def _extract_inline_unit(text: str, unit_map: dict[str, float]) -> tuple[str, str | None]:
    """Detect a trailing or leading scale suffix embedded in a numeric cell like `'12.5 billion'` or `'450 tỷ VND'` or `'1,200M'`."""
    s = text.strip()
    neg_wrap = s.startswith("(") and s.endswith(")")
    inner = s[1:-1].strip() if neg_wrap else s
    inner_clean, _ = _strip_currency_prefix_suffix(inner)
    low = inner_clean.lower()
    # match longest token first; for single-letter suffixes (k/m/b/t) require a preceding digit
    for tok in sorted(unit_map.keys(), key=len, reverse=True):
        if tok in ("1", "unit", "units", "one", "ones", "base", "currency", "currency_base"):
            continue
        if low.endswith(tok):
            prefix = inner_clean[:len(inner_clean) - len(tok)].strip()
            if not prefix:
                continue
            if len(tok) == 1 and not prefix[-1].isdigit():
                continue
            # avoid matching inside alphabetic words
            if len(tok) > 1 and tok.isascii() and prefix[-1].isalpha():
                continue
            num_part = f"({prefix})" if neg_wrap else prefix
            return num_part, tok
    return text, None


def _clean_unit_key(u: str) -> str:
    s = u.strip().lower()
    s = re.sub(r"\s+", " ", s)
    return s


def resolve_monetary_multiplier(raw_unit: str | None, canonical_unit: str = "currency_base") -> tuple[float, str]:
    """Return `(multiplier, resolved_raw_unit)` to convert from `raw_unit` into `canonical_unit`."""
    units = _monetary_units()
    canon_key = _clean_unit_key(canonical_unit or "currency_base")
    canon_factor = _lookup_monetary_unit(canon_key, units)
    if raw_unit is None or str(raw_unit).strip() == "":
        return 1.0, canon_key
    raw_key = _clean_unit_key(str(raw_unit))
    raw_factor = _lookup_monetary_unit(raw_key, units)
    return raw_factor / canon_factor, raw_key


def _lookup_monetary_unit(key: str, units: dict[str, float]) -> float:
    if key in units:
        return units[key]
    # strip known currency codes like "usd million", "jpy_million", "eur billion", "vnd_thousand"
    parts = re.split(r"[\s_\-/]+", key)
    ccys = {c.lower() for c in _currency_symbols().values()}
    filtered = [p for p in parts if p and p not in ccys and p not in ("in", "of")]
    if not filtered:
        return 1.0
    joined_space = " ".join(filtered)
    joined_under = "_".join(filtered)
    for cand in (joined_space, joined_under, filtered[-1]):
        if cand in units:
            return units[cand]
    raise ValueError(f"unknown monetary unit {key!r} (check catalog/normalization.yaml)")


def normalize_monetary(raw: Any, raw_unit: str | None = None, canonical_unit: str = "currency_base") -> tuple[float | None, float]:
    """Normalize a monetary value to `canonical_unit`, returning `(normalized_value, multiplier)`."""
    if raw is None:
        return None, 1.0
    units = _monetary_units()
    detected_unit = raw_unit
    cell = raw
    if isinstance(raw, str):
        if raw.strip().lower() in _null_tokens():
            return None, 1.0
        if detected_unit is None:
            cell, detected_unit = _extract_inline_unit(raw, units)
    num = parse_accounting_number(cell)
    if num is None:
        return None, 1.0
    mult, _ = resolve_monetary_multiplier(detected_unit, canonical_unit)
    return num * mult, mult


def normalize_shares(raw: Any, raw_unit: str | None = None, canonical_unit: str = "shares") -> tuple[float | None, float]:
    """Normalize a share count to exact shares (`unit: shares`), returning `(normalized_shares, multiplier)`."""
    if raw is None:
        return None, 1.0
    units = _share_units()
    detected_unit = raw_unit
    cell = raw
    if isinstance(raw, str):
        if raw.strip().lower() in _null_tokens():
            return None, 1.0
        if detected_unit is None:
            cell, detected_unit = _extract_inline_unit(raw, units)
    num = parse_accounting_number(cell)
    if num is None:
        return None, 1.0
    canon_key = _clean_unit_key(canonical_unit or "shares")
    if canon_key not in units:
        raise ValueError(f"unknown canonical share unit: {canonical_unit!r}")
    if detected_unit is None or str(detected_unit).strip() == "":
        mult = 1.0
    else:
        rk = _clean_unit_key(str(detected_unit))
        if rk not in units:
            raise ValueError(f"unknown share unit: {detected_unit!r}")
        mult = units[rk] / units[canon_key]
    return num * mult, mult


def normalize_rate(raw: Any, raw_unit: str | None = None, canonical_unit: str = "percent") -> tuple[float | None, float]:
    """Normalize rates/percentages/ratios/bps cleanly to `canonical_unit` (`percent`, `ratio`, or `bps`)."""
    if raw is None:
        return None, 1.0
    units = _rate_units()
    canon_key = _clean_unit_key(canonical_unit)
    if canon_key not in units:
        raise ValueError(f"unknown canonical rate unit: {canonical_unit!r} (expected percent | ratio | bps)")
    detected_unit = raw_unit
    cell = raw
    if isinstance(raw, str):
        s = raw.strip()
        if s.lower() in _null_tokens():
            return None, 1.0
        neg_wrap = s.startswith("(") and s.endswith(")")
        inner = s[1:-1].strip() if neg_wrap else s
        low = inner.lower()
        if low.endswith("%"):
            inner = inner[:-1].strip()
            detected_unit = detected_unit or "percent"
        elif low.endswith("bps"):
            inner = inner[:-3].strip()
            detected_unit = detected_unit or "bps"
        elif low.endswith("bp"):
            inner = inner[:-2].strip()
            detected_unit = detected_unit or "bps"
        elif low.endswith("pct"):
            inner = inner[:-3].strip()
            detected_unit = detected_unit or "percent"
        cell = f"({inner})" if neg_wrap else inner
    num = parse_accounting_number(cell)
    if num is None:
        return None, 1.0
    if detected_unit is None or str(detected_unit).strip() == "":
        mult = 1.0
    else:
        rk = _clean_unit_key(str(detected_unit))
        if rk not in units:
            raise ValueError(f"unknown rate unit: {detected_unit!r}")
        mult = units[rk] / units[canon_key]
    return num * mult, mult


def resolve_commodity_multiplier(raw_unit: str, canonical_unit: str) -> float:
    """Resolve multiplier between two physical commodity units in the SAME physical family."""
    rk = _commodity_key(raw_unit)
    ck = _commodity_key(canonical_unit)
    if rk == ck:
        return 1.0
    for fam in _commodity_families().values():
        umap = {_commodity_key(k): float(v) for k, v in fam.get("units", {}).items()}
        if rk in umap and ck in umap:
            return umap[rk] / umap[ck]
    raise ValueError(f"cannot convert physical commodity unit {raw_unit!r} -> {canonical_unit!r} (incompatible or unknown units)")


def normalize_commodity(raw: Any, raw_unit: str, canonical_unit: str) -> tuple[float | None, float]:
    """Normalize a physical commodity number from `raw_unit` into `canonical_unit`."""
    num = parse_accounting_number(raw)
    if num is None:
        return None, 1.0
    mult = resolve_commodity_multiplier(raw_unit, canonical_unit)
    return num * mult, mult


# ---------------------------------------------------------------------------------------------- dates & timezones
_MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}


def _min_valid_date() -> date:
    return date.fromisoformat(normalization_contract().get("dates", {}).get("min_valid_date", "1900-01-02"))


def _check_date(d: date) -> date | None:
    return None if d < _min_valid_date() else d


def _parse_japanese_era(s: str) -> date | None:
    eras = normalization_contract().get("dates", {}).get("japanese_eras", {})
    for info in eras.values():
        base = int(info["base_year"])
        for alias in info["aliases"]:
            # e.g. 令和6年5月1日 or 令和元年5月1日
            m = re.fullmatch(rf"{re.escape(alias)}\s*(元|\d{{1,2}})\s*年\s*(\d{{1,2}})\s*月\s*(\d{{1,2}})\s*日?", s, re.I)
            if m:
                yr = 1 if m.group(1) == "元" else int(m.group(1))
                return date(base + yr, int(m.group(2)), int(m.group(3)))
            # e.g. R6.5.1 or R06/05/01 or H31-04-30
            m = re.fullmatch(rf"{re.escape(alias)}\s*(\d{{1,2}})[./\-](\d{{1,2}})[./\-](\d{{1,2}})", s, re.I)
            if m:
                return date(base + int(m.group(1)), int(m.group(2)), int(m.group(3)))
    return None


def parse_date(raw: Any, *, dayfirst: bool = False) -> date | None:
    """Normalize ISO, dd/mm/yyyy, mm/dd/yyyy, ROC calendar, Japanese eras, CJK/VN, and textual English dates to ISO `date`."""
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return _check_date(raw.date())
    if isinstance(raw, date):
        return _check_date(raw)
    s = str(raw).strip()
    if s.lower() in _null_tokens():
        return None
    # ISO timestamp prefix
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})(?:[T\s].*)?$", s)
    if m:
        return _check_date(date(int(m.group(1)), int(m.group(2)), int(m.group(3))))
    # YYYY/MM/DD or YYYY.MM.DD
    m = re.fullmatch(r"(\d{4})[/.](\d{1,2})[/.](\d{1,2})", s)
    if m:
        return _check_date(date(int(m.group(1)), int(m.group(2)), int(m.group(3))))
    # Compact YYYYMMDD
    if re.fullmatch(r"\d{8}", s):
        return _check_date(date(int(s[:4]), int(s[4:6]), int(s[6:8])))
    # Japanese era
    jp = _parse_japanese_era(s)
    if jp is not None:
        return _check_date(jp)
    # ROC calendar: 民國115年11月9日 or 115/11/09 or 115-11-09 or 1151109 (7 digits)
    roc_offset = int(normalization_contract().get("dates", {}).get("roc_offset_years", 1911))
    m = re.fullmatch(r"(?:中華民國|民國)?\s*(\d{2,3})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日?", s)
    if m:
        y = int(m.group(1))
        if y < 300:
            return _check_date(date(y + roc_offset, int(m.group(2)), int(m.group(3))))
    m = re.fullmatch(r"(\d{3})[/\-.](\d{1,2})[/\-.](\d{1,2})", s)
    if m:
        return _check_date(date(int(m.group(1)) + roc_offset, int(m.group(2)), int(m.group(3))))
    if re.fullmatch(r"\d{7}", s):
        y = int(s[:3])
        if 50 <= y <= 200:
            return _check_date(date(y + roc_offset, int(s[3:5]), int(s[5:7])))
    # Western CJK: 2026年11月15日
    m = re.fullmatch(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日?", s)
    if m:
        return _check_date(date(int(m.group(1)), int(m.group(2)), int(m.group(3))))
    # Vietnamese: ngày 15 tháng 11 năm 2026 or 15 tháng 11, 2026
    m = re.fullmatch(r"(?:ngày\s+)?(\d{1,2})\s+tháng\s+(\d{1,2})(?:,?\s+năm|\s*,)\s+(\d{4})", s, re.I)
    if m:
        return _check_date(date(int(m.group(3)), int(m.group(2)), int(m.group(1))))
    # Slash / dash / dot with 4-digit year at end: dd/mm/yyyy or mm/dd/yyyy
    m = re.fullmatch(r"(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})", s)
    if m:
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if a > 12:
            return _check_date(date(y, b, a))
        if b > 12:
            return _check_date(date(y, a, b))
        return _check_date(date(y, b, a) if dayfirst else date(y, a, b))
    # Textual English: "Nov 15, 2026", "November 15 2026"
    m = re.fullmatch(r"([A-Za-z]+)\.?\s+(\d{1,2}),?\s+(\d{4})", s)
    if m and m.group(1).lower() in _MONTHS:
        return _check_date(date(int(m.group(3)), _MONTHS[m.group(1).lower()], int(m.group(2))))
    # Textual English: "15 Nov 2026", "15-Nov-2026", "15-Nov-26"
    m = re.fullmatch(r"(\d{1,2})[\s\-]+([A-Za-z]+)\.?[\s\-,]+(\d{2,4})", s)
    if m and m.group(2).lower() in _MONTHS:
        yr = int(m.group(3))
        if yr < 100:
            yr += 2000 if yr < 70 else 1900
        return _check_date(date(yr, _MONTHS[m.group(2).lower()], int(m.group(1))))
    raise ValueError(f"cannot parse date: {raw!r}")


def market_timezone(market: str | None) -> str:
    tzs = normalization_contract().get("market_timezones", {})
    if market and market.lower() in tzs:
        return tzs[market.lower()]
    return "UTC"


def _to_utc_naive_ms(dt: datetime, tz: str | None = None, market: str | None = None) -> datetime:
    if dt.tzinfo is None:
        zone = ZoneInfo(tz or market_timezone(market))
        dt = dt.replace(tzinfo=zone)
    utc = dt.astimezone(timezone.utc).replace(tzinfo=None)
    # millisecond precision
    return utc.replace(microsecond=(utc.microsecond // 1000) * 1000)


def parse_datetime_utc(raw: Any, *, tz: str | None = None, market: str | None = None, dayfirst: bool = False) -> datetime | None:
    """Parse a publication timestamp and convert from local exchange/agency timezone to UTC tz-naive ms."""
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return _to_utc_naive_ms(raw, tz=tz, market=market)
    if isinstance(raw, date):
        return _to_utc_naive_ms(datetime(raw.year, raw.month, raw.day), tz=tz, market=market)
    s = str(raw).strip()
    if s.lower() in _null_tokens():
        return None
    # ISO-8601 (handles Z and +/-HH:MM offsets)
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00").replace("z", "+00:00"))
        return _to_utc_naive_ms(dt, tz=tz, market=market)
    except ValueError:
        pass
    # RFC 2822 (RSS / Atom / HTTP dates)
    if "," in s and any(m in s.lower() for m in ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")):
        try:
            dt = parsedate_to_datetime(s)
            return _to_utc_naive_ms(dt, tz=tz, market=market)
        except (TypeError, ValueError):
            pass
    # Common local formats with time
    fmts = [
        "%Y/%m/%d %H:%M:%S", "%Y/%m/%d %H:%M",
        "%d/%m/%Y %H:%M:%S" if dayfirst else "%m/%d/%Y %H:%M:%S",
        "%d/%m/%Y %H:%M" if dayfirst else "%m/%d/%Y %H:%M",
        "%m/%d/%Y %I:%M:%S %p", "%m/%d/%Y %I:%M %p",
        "%d-%m-%Y %H:%M:%S", "%d-%m-%Y %H:%M",
        "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M",
    ]
    for fmt in fmts:
        try:
            return _to_utc_naive_ms(datetime.strptime(s, fmt), tz=tz, market=market)
        except ValueError:
            continue
    # Fallback to date-only (00:00:00 in source timezone -> UTC)
    d = parse_date(s, dayfirst=dayfirst)
    if d is None:
        return None
    return _to_utc_naive_ms(datetime(d.year, d.month, d.day), tz=tz, market=market)


# ---------------------------------------------------------------------------------------------- DataFrame normalization
def _column_kind(col_unit: str | None) -> str:
    if not col_unit:
        return "plain"
    u = _clean_unit_key(col_unit)
    if u in _rate_units():
        return "rate"
    if u in _share_units():
        return "shares"
    if _MONETARY_CANONICAL_UNIT_RE.match(u) or u in ("local currency", "currency per share"):
        return "monetary"
    for fam in _commodity_families().values():
        if u in {_clean_unit_key(k) for k in fam.get("units", {})}:
            return "commodity"
    return "plain"


def normalize_dataframe(
    table: str,
    df: pl.DataFrame,
    *,
    raw_unit: str | None = None,
    unit_columns: dict[str, str] | None = None,
    tz: str | None = None,
    dayfirst: bool = False,
    strict: bool = True,
) -> pl.DataFrame:
    """Apply `catalog/normalization.yaml` rules and conform `df` to `catalog/tables/<table>.yaml`."""
    spec = store.spec_of(table)
    extra = [c for c in df.columns if c not in spec.names]
    if extra and strict:
        raise ValueError(f"{table}: columns not in spec: {extra}")
    if df.is_empty():
        return store.conform(df, spec, strict=strict)

    unit_overrides = dict(unit_columns or {})
    spec_col_units = dict(spec.raw.get("column_units") or {})
    has_raw_unit_col = "raw_unit" in df.columns
    has_market_col = "market" in df.columns
    markets_list = df["market"].to_list() if has_market_col else [None] * df.height
    row_raw_units = df["raw_unit"].to_list() if has_raw_unit_col else [None] * df.height
    row_units = df["unit"].cast(pl.String).to_list() if "unit" in df.columns else [None] * df.height
    applied_multipliers: list[float | None] = [None] * df.height
    applied_raw_units: list[str | None] = list(row_raw_units)

    out_cols: dict[str, pl.Series] = {}
    for col in spec.columns:
        if col.name not in df.columns:
            continue
        series = df[col.name]
        # Provenance checks
        if col.name == "extraction_method":
            allowed = allowed_extraction_methods()
            bad = [v for v in series.drop_nulls().to_list() if str(v) not in allowed]
            if bad:
                raise ValueError(f"{table}: invalid extraction_method {bad[0]!r}; allowed: {sorted(allowed)}")
            out_cols[col.name] = series.cast(pl.String)
            continue
        if col.name == "doc_hash":
            bad = [v for v in series.drop_nulls().to_list() if not DOC_HASH_RE.fullmatch(str(v))]
            if bad:
                raise ValueError(f"{table}: invalid doc_hash {bad[0]!r}; expected 64 lowercase hex chars")
            out_cols[col.name] = series.cast(pl.String)
            continue
        if col.name == "unit_multiplier":
            out_cols[col.name] = series.cast(pl.Float64)
            continue

        # Date columns
        if col.type == "date":
            if series.dtype == pl.Date:
                vals = [_check_date(v) if v is not None else None for v in series.to_list()]
            else:
                vals = [parse_date(v, dayfirst=dayfirst) for v in series.to_list()]
            out_cols[col.name] = pl.Series(col.name, vals, dtype=pl.Date)
            continue

        # Datetime columns -> UTC tz-naive ms
        if col.type == "datetime":
            if isinstance(series.dtype, pl.Datetime) and series.dtype.time_zone:
                out_cols[col.name] = series.dt.convert_time_zone("UTC").dt.replace_time_zone(None).cast(pl.Datetime("ms"))
            elif isinstance(series.dtype, pl.Datetime) and tz is None:
                out_cols[col.name] = series.cast(pl.Datetime("ms"))
            else:
                vals = [parse_datetime_utc(v, tz=tz, market=m, dayfirst=dayfirst) for v, m in zip(series.to_list(), markets_list)]
                out_cols[col.name] = pl.Series(col.name, vals, dtype=pl.Datetime("ms"))
            continue

        # Numeric columns
        if col.type in ("f64", "i64", "i32"):
            canon_unit = spec_col_units.get(col.name) or col.unit
            kind = _column_kind(canon_unit)
            col_raw_unit = unit_overrides.get(col.name) or raw_unit
            # Only apply global/row raw_unit scaling to columns that represent measurable values (not counts/ids/years)
            scalable = col.name in unit_overrides or (kind in ("monetary", "shares", "rate", "commodity") and col.name not in ("fiscal_year", "cik", "display_level", "display_order", "level", "lag_days"))
            # Also allow scaling `value` if raw_unit or row raw_unit is supplied
            if col.name == "value" and (col_raw_unit or has_raw_unit_col):
                scalable = True
            needs_parse = series.dtype == pl.String or series.dtype == pl.Object or (scalable and (col_raw_unit is not None or has_raw_unit_col))
            if not needs_parse:
                out_cols[col.name] = series.cast(col.dtype)
                continue

            vals_out: list[float | int | None] = []
            for idx, v in enumerate(series.to_list()):
                ru = unit_overrides.get(col.name) or (row_raw_units[idx] if scalable else None) or (raw_unit if scalable else None)
                if not scalable or ru is None:
                    if kind == "rate" and isinstance(v, str) and ("%" in v or "bp" in v.lower()):
                        nv, mult = normalize_rate(v, None, canon_unit or "percent")
                    elif kind == "monetary" and isinstance(v, str):
                        nv, mult = normalize_monetary(v, None, canon_unit or "currency_base")
                    elif kind == "shares" and isinstance(v, str):
                        nv, mult = normalize_shares(v, None, "shares")
                    else:
                        nv, mult = parse_accounting_number(v), 1.0
                else:
                    if kind == "rate":
                        nv, mult = normalize_rate(v, ru, canon_unit or "percent")
                    elif kind == "shares":
                        nv, mult = normalize_shares(v, ru, "shares")
                    elif kind == "commodity":
                        nv, mult = normalize_commodity(v, ru, canon_unit)
                    else:
                        # monetary or generic `value` with monetary/share/rate raw_unit
                        rk = _clean_unit_key(str(ru))
                        if _is_commodity_unit(rk):
                            # a physical quantity: convert into the row's `unit` when it is in the same family, else keep as printed
                            target = row_units[idx] if row_units[idx] and _is_commodity_unit(_clean_unit_key(row_units[idx])) else ru
                            nv, mult = normalize_commodity(v, ru, target)
                        elif rk in _rate_units():
                            nv, mult = normalize_rate(v, ru, canon_unit if (canon_unit and _clean_unit_key(canon_unit) in _rate_units()) else "percent")
                        elif rk in _share_units() and rk not in _monetary_units():
                            nv, mult = normalize_shares(v, ru, "shares")
                        else:
                            nv, mult = normalize_monetary(v, ru, canon_unit or "currency_base")
                if mult != 1.0 and applied_multipliers[idx] is None:
                    applied_multipliers[idx] = mult
                    if applied_raw_units[idx] is None and ru is not None:
                        applied_raw_units[idx] = str(ru)
                if nv is None:
                    vals_out.append(None)
                elif col.type in ("i64", "i32"):
                    vals_out.append(int(round(nv)))
                else:
                    vals_out.append(float(nv))
            out_cols[col.name] = pl.Series(col.name, vals_out, dtype=col.dtype)
            continue

        # String / Bool columns: trim empty strings on symbol, normalize null tokens on nullable strings
        if col.type == "str":
            if col.name == "symbol":
                out_cols[col.name] = series.cast(pl.String).str.strip_chars()
            else:
                out_cols[col.name] = series.cast(pl.String)
            continue
        out_cols[col.name] = series.cast(col.dtype)

    # Populate unit_multiplier / raw_unit when the table spec includes them and scaling was applied
    if "unit_multiplier" in spec.names and "unit_multiplier" not in out_cols and any(m is not None for m in applied_multipliers):
        out_cols["unit_multiplier"] = pl.Series("unit_multiplier", [m if m is not None else 1.0 for m in applied_multipliers], dtype=pl.Float64)
    if "raw_unit" in spec.names and "raw_unit" not in out_cols and any(u is not None for u in applied_raw_units):
        out_cols["raw_unit"] = pl.Series("raw_unit", applied_raw_units, dtype=pl.String)

    rebuilt = pl.DataFrame(out_cols)
    return store.conform(rebuilt, spec, strict=strict)


# ---------------------------------------------------------------------------------------------- staging ingest gate
def _read_staged_file(path: Path) -> pl.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"staged input not found: {path}")
    suf = path.suffix.lower()
    if suf == ".parquet":
        return pl.read_parquet(path)
    if suf == ".csv":
        return pl.read_csv(path, infer_schema_length=0)
    if suf in (".jsonl", ".ndjson"):
        return pl.read_ndjson(path)
    if suf == ".json":
        import json

        data = json.loads(path.read_text())
        if isinstance(data, dict) and "rows" in data:
            data = data["rows"]
        if not isinstance(data, list):
            raise ValueError(f"JSON staged input must be a list of objects or {{'rows': [...]}}: {path}")
        return pl.DataFrame(data, infer_schema_length=None) if data else pl.DataFrame()
    raise ValueError(f"unsupported staged input format {suf!r} (expected .jsonl, .ndjson, .json, .csv, .parquet)")


def ingest_staged(
    table: str,
    input_path: str | Path | pl.DataFrame,
    *,
    mode: str = "upsert",
    raw_unit: str | None = None,
    unit_columns: dict[str, str] | None = None,
    tz: str | None = None,
    dayfirst: bool = False,
    validate_after: bool = True,
    dry_run: bool = False,
    strict: bool = True,
) -> dict[str, Any]:
    """Normalize a staged JSONL/CSV/Parquet file (or DataFrame), write via `store.write_table`, and run `dh validate <table>`.

    Rolls back the table directory if post-write validation reports any ERROR so bad data never persists in the lake.
    """
    from .validate import validate

    df_in = input_path if isinstance(input_path, pl.DataFrame) else _read_staged_file(Path(input_path))
    if df_in.is_empty():
        raise ValueError(f"{table}: staged input has 0 rows (refusing to create an empty stub)")

    df = normalize_dataframe(
        table,
        df_in,
        raw_unit=raw_unit,
        unit_columns=unit_columns,
        tz=tz,
        dayfirst=dayfirst,
        strict=strict,
    )
    if dry_run:
        return {"table": table, "dry_run": True, "rows_in": df_in.height, "rows_written": 0, "partitions": [], "errors": [], "warnings": []}

    tdir = store.table_dir(table)
    backup_dir: Path | None = None
    tmp_ctx: tempfile.TemporaryDirectory | None = None
    if validate_after:
        tmp_ctx = tempfile.TemporaryDirectory(prefix="dh_staged_bak_")
        if tdir.exists():
            backup_dir = Path(tmp_ctx.name) / "backup"
            shutil.copytree(tdir, backup_dir)

    try:
        res = store.write_table(table, df, mode=mode, strict=strict)
        errors: list[str] = []
        warnings: list[str] = []
        if validate_after:
            issues = validate([table])
            errors = [str(i) for i in issues if i.level == "ERROR"]
            warnings = [str(i) for i in issues if i.level == "WARN"]
            if errors:
                # roll back to pre-ingest state
                if tdir.exists():
                    shutil.rmtree(tdir)
                if backup_dir is not None and backup_dir.exists():
                    shutil.copytree(backup_dir, tdir)
                raise ValueError(f"staged ingest validation failed for {table}:\n" + "\n".join(errors))
        return {
            "table": table,
            "dry_run": False,
            "rows_in": df_in.height,
            "rows_written": res["rows"],
            "partitions": res["partitions"],
            "errors": errors,
            "warnings": warnings,
        }
    finally:
        if tmp_ctx is not None:
            tmp_ctx.cleanup()
