"""Public text sources: Truth Social archive, Hacker News, Stack Exchange, Mastodon, Federal Reserve communications.

Only raw text, timestamps and engagement counters are stored. No sentiment, no return labels: consumers derive those.
Returned frames match `text_posts` / `central_bank_comms`.
"""

from __future__ import annotations

import concurrent.futures
import html
import re
import time
from datetime import datetime, timezone

import polars as pl
from bs4 import BeautifulSoup

from . import http

_TAG_RE = re.compile(r"<[^>]+>")
FED_BASE = "https://www.federalreserve.gov"


def _clean(raw: str | None) -> str:
    return html.unescape(_TAG_RE.sub(" ", raw or "")).strip()


def _safe_json(url, params=None, **kw):
    try:
        return http.get_json(url, params=params, **kw)
    except Exception:
        return None


def truth_social(log=print) -> pl.DataFrame:
    data = _safe_json("https://ix.cnn.io/data/truth-social/truth_archive.json", timeout=180)
    if not data:
        return pl.DataFrame()
    rows = [{"source": "truth_social", "post_id": str(p["id"]), "available_at": p["created_at"], "author": "donald_trump", "text": _clean(p.get("content")),
             "url": p.get("url"), "has_media": bool(p.get("media")), "score": int(p.get("favourites_count") or 0),
             "n_replies": int(p.get("replies_count") or 0), "n_reposts": int(p.get("reblogs_count") or 0)} for p in data]
    return _finish(pl.DataFrame(rows, infer_schema_length=None))


def _finish(df: pl.DataFrame) -> pl.DataFrame:
    if df.is_empty():
        return df
    if df.schema["available_at"] == pl.String:
        df = df.with_columns(pl.col("available_at").str.to_datetime(time_zone="UTC").dt.replace_time_zone(None))
    df = df.with_columns(pl.col("available_at").cast(pl.Datetime("ms")))
    return df.with_columns(pl.col("available_at").dt.date().alias("date")).unique(["source", "post_id"], keep="last")


HN_QUERIES = ["federal reserve", "inflation", "interest rates", "recession", "tariffs", "bitcoin", "stock market", "treasury yields",
              "oil price", "bank run", "central bank", "gold price", "earnings", "ipo", "short squeeze", "yield curve"]


def hackernews(start_year: int = 2015, min_points: int = 10, log=print) -> pl.DataFrame:
    now = datetime.now(timezone.utc)
    wins = []
    for y in range(start_year, now.year + 1):
        for q in range(4):
            lo = datetime(y, 3 * q + 1, 1, tzinfo=timezone.utc)
            hi = datetime(y + (q == 3), (3 * q + 3) % 12 + 1, 1, tzinfo=timezone.utc)
            if lo > now:
                break
            wins.append((int(lo.timestamp()), int(hi.timestamp())))
    rows: dict[str, dict] = {}
    for query in HN_QUERIES:
        for lo, hi in wins:
            j = _safe_json("https://hn.algolia.com/api/v1/search_by_date", {"query": query, "tags": "story", "hitsPerPage": 100,
                                                                              "numericFilters": f"created_at_i>={lo},created_at_i<{hi},points>={min_points}"})
            for h in (j or {}).get("hits", []):
                oid = h["objectID"]
                if oid in rows:
                    rows[oid]["matched"].add(query)
                    continue
                rows[oid] = {"source": "hackernews", "post_id": oid, "available_at": datetime.fromtimestamp(h["created_at_i"], timezone.utc).replace(tzinfo=None),
                             "author": h.get("author"), "title": h.get("title"), "text": _clean(h.get("story_text")) or None, "url": h.get("url"),
                             "score": int(h.get("points") or 0), "n_replies": int(h.get("num_comments") or 0), "matched": {query}}
            time.sleep(0.1)
        log(f"    hackernews '{query}': {len(rows):,} stories")
    for r in rows.values():
        r["matched_query"] = ",".join(sorted(r.pop("matched")))
    return _finish(pl.DataFrame(list(rows.values()), infer_schema_length=None)) if rows else pl.DataFrame()


SE_SITES = ["money", "quant", "economics"]


def stackexchange(pages_per_site: int = 15, log=print) -> pl.DataFrame:
    rows = []
    for site in SE_SITES:
        for page in range(1, pages_per_site + 1):
            j = _safe_json("https://api.stackexchange.com/2.3/questions", {"site": site, "page": page, "pagesize": 100, "order": "desc", "sort": "votes", "filter": "withbody"})
            if not j:
                break
            for q in j.get("items", []):
                rows.append({"source": f"stackexchange_{site}", "post_id": f"{site}_{q['question_id']}",
                             "available_at": datetime.fromtimestamp(q["creation_date"], timezone.utc).replace(tzinfo=None),
                             "title": html.unescape(q.get("title", "")), "text": _clean(q.get("body")), "tags": ",".join(q.get("tags", [])),
                             "score": int(q.get("score") or 0), "n_views": int(q.get("view_count") or 0), "n_answers": int(q.get("answer_count") or 0),
                             "url": q.get("link")})
            if not j.get("has_more"):
                break
            time.sleep(max(float(j.get("backoff", 0)), 0.3))
        log(f"    stackexchange {site}: {len(rows):,} questions")
    return _finish(pl.DataFrame(rows, infer_schema_length=None)) if rows else pl.DataFrame()


MASTODON_TAGS = ["stocks", "economy", "inflation", "bitcoin", "crypto", "markets", "fed", "trading", "investing", "finance", "recession", "tariffs"]


def mastodon(pages: int = 30, log=print) -> pl.DataFrame:
    rows: dict[str, dict] = {}
    for tag in MASTODON_TAGS:
        max_id = None
        for _ in range(pages):
            params = {"limit": 40, **({"max_id": max_id} if max_id else {})}
            page = _safe_json(f"https://mastodon.social/api/v1/timelines/tag/{tag}", params)
            if not page:
                break
            for p in page:
                if p["id"] in rows:
                    rows[p["id"]]["matched"].add(tag)
                    continue
                rows[p["id"]] = {"source": "mastodon", "post_id": p["id"], "available_at": p["created_at"], "author": p["account"]["acct"],
                                 "lang": p.get("language"), "text": _clean(p.get("content")), "url": p.get("url"),
                                 "n_replies": int(p.get("replies_count") or 0), "n_reposts": int(p.get("reblogs_count") or 0),
                                 "score": int(p.get("favourites_count") or 0), "tags": ",".join(t["name"] for t in p.get("tags", [])) or None, "matched": {tag}}
            max_id = page[-1]["id"]
            time.sleep(0.3)
        log(f"    mastodon #{tag}: {len(rows):,} posts")
    for r in rows.values():
        r["matched_query"] = ",".join(sorted(r.pop("matched")))
    df = pl.DataFrame(list(rows.values()), infer_schema_length=None) if rows else pl.DataFrame()
    return _finish(df.filter(pl.col("text").str.len_chars() > 0)) if rows else df


def _fed_json(name: str):
    try:
        import json
        r = http.get(f"{FED_BASE}/json/{name}", timeout=90)
        return json.loads(r.content.decode("utf-8-sig"))
    except Exception:
        return None


def _fed_text(path: str) -> str:
    for attempt in range(3):
        try:
            node = BeautifulSoup(http.get(FED_BASE + path, timeout=60).text, "html.parser").select_one("#article")
            return node.get_text("\n", strip=True) if node else ""
        except Exception:
            time.sleep(2 ** attempt)
    return ""


def fed_communications(since: str = "2016-01-01", have: set[str] | None = None, log=print) -> pl.DataFrame:
    """FOMC statements/minutes (monetary-policy press releases) and speeches/testimony. `have` = urls already stored (skipped)."""
    press = _fed_json("ne-press.json") or []
    speeches = _fed_json("ne-speeches.json") or []
    if not press or not speeches:
        log("    ! federal reserve: a list of its documents could not be read")
    items = [("press_release", p.get("d"), p.get("t"), None, None, p.get("l")) for p in press if p.get("pt") == "Monetary Policy"]
    items += [("speech", s.get("d"), s.get("t"), s.get("s"), s.get("lo"), s.get("l")) for s in speeches]
    parsed = []
    for kind, d, title, speaker, venue, link in items:
        try:
            ts = datetime.strptime(d, "%m/%d/%Y %I:%M:%S %p")
        except (TypeError, ValueError):
            continue
        if ts.strftime("%Y-%m-%d") >= since and link and link.endswith(".htm") and (not have or FED_BASE + link not in have):
            parsed.append((kind, ts, title, speaker, venue, link))
    if not parsed:
        return pl.DataFrame()
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        texts = list(ex.map(lambda x: _fed_text(x[5]), parsed))
    rows = [{"market": "us", "bank": "fed", "doc_type": kind, "available_at": ts, "title": html.unescape(title or ""), "speaker": html.unescape(speaker or "") or None,
             "venue": html.unescape(venue or "") or None, "url": FED_BASE + link, "text": text}
            for (kind, ts, title, speaker, venue, link), text in zip(parsed, texts) if text]
    df = pl.DataFrame(rows, infer_schema_length=None)
    # the Fed feed publishes US/Eastern wall-clock times
    return df.with_columns(pl.col("available_at").cast(pl.Datetime("ms")).dt.replace_time_zone("America/New_York", ambiguous="earliest")
                           .dt.convert_time_zone("UTC").dt.replace_time_zone(None))
