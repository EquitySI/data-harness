"""The search in open data catalogues that need no key. What is sent: the words, to a catalogue that searches itself; nothing but a request for the whole
list to one that does not. A catalogue that does not answer is named, and the others still are shown.
"""

from __future__ import annotations

import csv
import io
import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Callable
from urllib.parse import urlencode

from .fetch import MB, Limits, Net, Visit, parse
from .text import SourceError

LIMITS = Limits(size=60 * MB, unpacked=60 * MB, seconds=90)
CKAN_FORMATS = {"CSV": "csv", "TSV": "csv", "JSON": "json", "JSONL": "jsonl", "JSON LINES": "jsonl", "PARQUET": "parquet", "XLSX": "xlsx"}


@dataclass(frozen=True)
class Found:
    catalogue: str
    id: str
    address: str                  # what `dth source look` takes
    matched: tuple[str, ...]      # the words that it has
    title: str                    # this and the rest are texts of the source
    about: str = ""
    publisher: str = ""
    licence: str = ""


def _has(words: list[str], *texts: str) -> tuple[str, ...]:
    text = " ".join(texts).lower()
    return tuple(w for w in words if w in text)


def _best(found: list[Found], limit: int) -> list[Found]:
    """Those with the most of the words, the rare ones first; the shorter title is the more general one."""
    most = max((len(f.matched) for f in found), default=0)
    often = Counter(w for f in found for w in f.matched)
    return sorted((f for f in found if len(f.matched) == most and most), key=lambda f: (sum(often[w] for w in f.matched), len(f.title), f.id))[:limit]


def _json(body: bytes, name: str):
    try:
        return json.loads(body)
    except (ValueError, RecursionError):
        raise SourceError(f"{name} answered with something that is not JSON") from None


def worldbank(visit: Visit, base: str, words: list[str], limit: int) -> list[Found]:
    """World Development Indicators: the list is asked for whole and searched here."""
    answer = _json(visit.fetch(f"{base}/v2/indicator?format=json&source=2&per_page=5000").body, "the World Bank")
    rows = answer[1] if isinstance(answer, list) and len(answer) > 1 and isinstance(answer[1], list) else []
    out = []
    for r in rows:
        code, title = str(r.get("id", "")), str(r.get("name", ""))
        if re.fullmatch(r"[A-Za-z0-9_.]{2,60}", code):
            out.append(Found("worldbank", code, f"{base}/v2/country/all/indicator/{code}?format=json&per_page=20000", _has(words, code, title), title,
                             str(r.get("sourceNote", "")), str(r.get("sourceOrganization", "")), "CC BY 4.0, unless its page says otherwise"))
    return _best(out, limit)


def eurostat(visit: Visit, base: str, words: list[str], limit: int) -> list[Found]:
    """The table of contents of Eurostat: one tab separated text, searched here."""
    text = visit.fetch(f"{base}/eurostat/api/dissemination/catalogue/toc/txt?lang=en").body.decode("utf-8-sig", "replace")
    out: dict[str, Found] = {}
    for row in csv.DictReader(io.StringIO(text), delimiter="\t"):
        code, title = (row.get("code") or "").strip(), (row.get("title") or "").strip()
        if (row.get("type") or "").strip() in ("dataset", "table") and re.fullmatch(r"[A-Za-z0-9_$]{2,60}", code):
            about = f"{(row.get('data start') or '?').strip()} to {(row.get('data end') or '?').strip()}, {(row.get('values') or '?').strip()} values"
            out[code] = Found("eurostat", code, f"{base}/eurostat/api/dissemination/sdmx/2.1/data/{code}?format=SDMX-CSV", _has(words, code, title), title,
                              about, "Eurostat", "free reuse with the source named, unless its page says otherwise")
    return _best(list(out.values()), limit)


def canada(visit: Visit, base: str, words: list[str], limit: int) -> list[Found]:
    """The CKAN portal of Canada searches itself, so it gets the words."""
    answer = _json(visit.fetch(f"{base}/data/api/3/action/package_search?{urlencode({'q': ' '.join(words), 'rows': limit})}").body, "open.canada.ca")
    result = answer.get("result") if isinstance(answer, dict) else None
    out = []
    for p in (result or {}).get("results", []):
        for r in p.get("resources") or []:
            if str(r.get("format", "")).upper() not in CKAN_FORMATS:
                continue
            try:
                address = parse(str(r.get("url", ""))).url
            except SourceError:
                continue
            title = f"{p.get('title', '')}: {r.get('name', '')}"
            out.append(Found("canada", str(r.get("id", ""))[:60], address, _has(words, title, str(p.get("notes", ""))), title, str(p.get("notes", "")),
                             str((p.get("organization") or {}).get("title", "")), str(p.get("license_title", ""))))
    return out[:limit]


CATALOGUES: dict[str, tuple[str, Callable[[Visit, str, list[str], int], list[Found]]]] = {
    "worldbank": ("https://api.worldbank.org", worldbank),
    "eurostat": ("https://ec.europa.eu", eurostat),
    "canada": ("https://open.canada.ca", canada),
}


def search(words: list[str], names: list[str], limit: int, net: Net | None = None) -> tuple[list[Found], dict[str, str]]:
    """-> what was found, and why a catalogue gave no answer."""
    def ask(name: str) -> list[Found] | str:
        base, find = CATALOGUES[name]
        try:
            return find(Visit(net, LIMITS), base, words, limit)
        except SourceError as e:
            return str(e)
        except (KeyError, TypeError, AttributeError, ValueError):
            return "its answer has another form than dth knows"

    with ThreadPoolExecutor(len(names)) as pool:
        answers = dict(zip(names, pool.map(ask, names)))
    return [f for a in answers.values() if isinstance(a, list) for f in a], {n: a for n, a in answers.items() if isinstance(a, str)}
