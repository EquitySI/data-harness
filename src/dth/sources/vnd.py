"""VNDirect open API (finfo + dchart): Vietnamese stocks, indices, flows, ownership, statements.

Everything is returned already shaped like the catalog tables. The finfo API returns at most `size` rows per call but accepts very
large sizes, so one call per (symbol, endpoint) with size=50000 and a check against `totalElements`.
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone

import polars as pl

from ..gaps import say
from . import http

FINFO = "https://api-finfo.vndirect.com.vn/v4"
DCHART = "https://dchart-api.vndirect.com.vn/dchart/history"
H = {"User-Agent": "Mozilla/5.0"}


def _rows(path: str, q: str | None = None, size: int = 50000, log=print) -> list[dict] | None:
    url = f"{FINFO}/{path}?" + (f"q={q}&" if q else "") + f"size={size}"
    for s in (size, 10000, 3000):
        try:
            r = http.get(url.replace(f"size={size}", f"size={s}"), headers=H, timeout=90, retries=3)
            j = r.json()
            data = j.get("data", [])
            tot = j.get("totalElements")
            if tot is not None and tot > len(data):
                log(f"      ! {path} {q}: {len(data):,} of {tot:,} rows (truncated at size={s})")
            return data
        except Exception:
            continue
    return None


def _f(x):
    return float(x) if x is not None else None


def _d(x):
    return date.fromisoformat(x[:10]) if x else None


def _ts(x):
    if not x:
        return None
    try:
        return datetime.fromisoformat(x.replace("Z", "")).replace(tzinfo=None)
    except ValueError:
        return None


# ------------------------------------------------------------------------------------------------ master
def stock_master(log=print) -> pl.DataFrame:
    """Instrument master + ICB levels for every stock ever listed on HOSE/HNX/UPCOM (listed and delisted)."""
    ind = _rows("industry_classification", None, 1000, log)
    nodes, by_ticker = [], {}
    for it in ind or []:
        lvl = int(it["industryLevel"]) if str(it.get("industryLevel", "")).isdigit() else None
        code = str(it.get("industryCode", ""))
        nodes.append({"scheme": "icb", "code": code, "level": lvl, "parent_code": it.get("higherLevelCode") or None,
                      "name_en": (it.get("englishName") or "").strip(), "name_local": (it.get("vietnameseName") or "").strip()})
        for t in (it.get("codeList") or "").split(","):
            t = t.strip()
            if t and lvl:
                by_ticker.setdefault(t, {})[lvl] = (code, nodes[-1]["name_en"], nodes[-1]["name_local"])
    stocks = _rows("stocks", "type:STOCK~floor:HOSE,HNX,UPCOM", 5000, log)
    if not ind or not stocks:
        raise RuntimeError("VNDirect sent no list of the Vietnamese stocks and their industries")
    rows, cls = [], []
    for s in stocks:
        sym = s["code"]
        icb = by_ticker.get(sym, {})
        rows.append({"symbol": sym, "name": s.get("companyNameEng") or s.get("companyName"), "name_local": s.get("companyName"),
                     "exchange": s.get("floor"), "isin": s.get("isin"), "status": s.get("status"), "listed_date": _d(s.get("listedDate")),
                     "sector": icb.get(1, (None, None))[1], "industry": icb.get(4, (None, None))[1]})
        for lvl, (code, en, vi) in icb.items():
            cls.append({"market": "vn", "symbol": sym, "scheme": "icb", "level": lvl, "code": code, "name_en": en, "name_local": vi})
    return pl.DataFrame(rows, infer_schema_length=None), pl.DataFrame(cls, infer_schema_length=None), pl.DataFrame(nodes, infer_schema_length=None)


# ------------------------------------------------------------------------------------------------- prices
def bars(symbols: list[str], *, start: str = "2000-01-01", workers: int = 8, log=print) -> tuple[pl.DataFrame, dict[str, str]]:
    """-> bars, and the symbols that an error lost with its reason."""
    t0 = int(datetime.fromisoformat(start).replace(tzinfo=timezone.utc).timestamp())
    t1 = int(time.time()) + 86400

    def one(sym):
        try:
            j = http.get(DCHART, params={"resolution": "D", "symbol": sym, "from": t0, "to": t1}, headers=H, timeout=45, retries=3).json()
        except Exception as e:
            return say(e)
        if j.get("s") != "ok" or not j.get("t"):
            return None
        d = pl.DataFrame({"symbol": sym, "ts": j["t"], "open": j["o"], "high": j["h"], "low": j["l"], "close": j["c"], "volume": j["v"]})
        # dchart stamps each session at 00:00 Asia/Ho_Chi_Minh (=17:00 UTC of the day before)
        return d.with_columns(pl.from_epoch("ts", "s").dt.offset_by("7h").dt.date().alias("date")).drop("ts")

    out, bad, lost = [], [], {}
    with ThreadPoolExecutor(workers) as ex:
        for n, (sym, r) in enumerate(zip(symbols, ex.map(one, symbols)), 1):
            if isinstance(r, str):
                lost[sym] = r
            elif r is None:
                bad.append(sym)
            else:
                out.append(r)
            if n % 300 == 0:
                log(f"    dchart {n}/{len(symbols)}")
    if bad:
        log(f"    dchart: no data for {len(bad)} symbols (e.g. {bad[:5]})")
    if lost:
        log(f"    ! dchart: {len(lost)} symbols lost to an error (e.g. {next(iter(lost.items()))})")
    if not out:
        return pl.DataFrame(), lost
    df = pl.concat(out).with_columns(pl.col("open", "high", "low", "close", "volume").cast(pl.Float64), pl.lit(None, dtype=pl.Float64).alias("adj_close"))
    return df.filter(pl.col("date") < datetime.now(timezone.utc).date()), lost  # completed sessions only


# --------------------------------------------------------------------------------------------------- flows
def _per_symbol(symbols, fn, workers=8, label="", log=print):
    out = []
    with ThreadPoolExecutor(workers) as ex:
        for n, r in enumerate(ex.map(fn, symbols), 1):
            if r:
                out.extend(r)
            if n % 100 == 0:
                log(f"    {label} {n}/{len(symbols)}")
    return out


def foreign_flow(symbols, log=print) -> pl.DataFrame:
    def one(sym):
        data = _rows("foreigns", f"code:{sym}", 50000, log) or []
        res = []
        for i in data:
            if not i.get("tradingDate"):
                continue
            tot, cur = _f(i.get("totalRoom")), _f(i.get("currentRoom"))
            res.append({"symbol": sym, "date": _d(i["tradingDate"]), "exchange": i.get("floor"), "buy_val": _f(i.get("buyVal")),
                        "sell_val": _f(i.get("sellVal")), "net_val": _f(i.get("netVal")), "buy_vol": _f(i.get("buyVol")),
                        "sell_vol": _f(i.get("sellVol")), "net_vol": _f(i.get("netVol")), "total_room": tot, "current_room": cur,
                        "room_pct": (cur / tot * 100.0) if tot and cur is not None else None})
        return res
    rows = _per_symbol(symbols, one, label="foreign", log=log)
    return pl.DataFrame(rows, infer_schema_length=None) if rows else pl.DataFrame()


def order_flow(symbols, log=print) -> pl.DataFrame:
    def one(sym):
        data = _rows("trading_statistics", f"code:{sym}", 50000, log) or []
        res = []
        for i in data:
            if not i.get("tradingDate"):
                continue
            b, o = _f(i.get("bidVol")), _f(i.get("offerVol"))
            res.append({"symbol": sym, "date": _d(i["tradingDate"]), "exchange": i.get("floor"), "bid_order": _f(i.get("bidOrder")),
                        "bid_vol": b, "offer_order": _f(i.get("offerOrder")), "offer_vol": o, "avg_bid_vol": _f(i.get("avgBidVol")),
                        "avg_offer_vol": _f(i.get("avgOfferVol")),
                        "net_vol": _f(i.get("netVol")) if i.get("netVol") is not None else ((b - o) if b is not None and o is not None else None),
                        "order_imbalance": ((b - o) / (b + o)) if b is not None and o is not None and b + o > 0 else None})
        return res
    rows = _per_symbol(symbols, one, label="orderflow", log=log)
    return pl.DataFrame(rows, infer_schema_length=None) if rows else pl.DataFrame()


# ----------------------------------------------------------------------------------------------- ownership
def holders(symbols, log=print) -> pl.DataFrame:
    def one(sym):
        return [{"symbol": sym, "holder_type": i.get("shareholderType"), "holder_name": i.get("shareholderName"),
                 "role": i.get("enRoleType") or "Unknown", "number_of_shares": _f(i.get("numberOfShares")),
                 "ownership_pct": _f(i.get("ownershipPct")), "group_pct": _f(i.get("groupPct")), "effective_date": _d(i.get("effectiveDate"))}
                for i in (_rows("shareholders", f"code:{sym}", 50000, log) or [])]
    rows = _per_symbol(symbols, one, label="holders", log=log)
    df = pl.DataFrame(rows, infer_schema_length=None)
    df = df.with_columns(pl.when(pl.col("effective_date") < date(1990, 1, 1)).then(None).otherwise(pl.col("effective_date")).alias("effective_date"))
    # the vendor lists a holder once per disclosure; the grain keeps the largest stake reported for that holder / role / date
    return df.sort("ownership_pct", nulls_last=False).unique(["symbol", "holder_name", "role", "effective_date"], keep="last", maintain_order=True)


def relations(symbols, log=print) -> pl.DataFrame:
    def one(sym):
        res = []
        for i in (_rows("company_relations", f"code:{sym}", 50000, log) or []):
            en = (i.get("relationNameEn") or "").strip()
            vi = (i.get("relationNameVn") or "").strip()
            y = str(i.get("year") or "")
            res.append({"symbol": sym, "relation_type": i.get("relationType"), "relation_name": en or vi, "relation_name_local": vi or None,
                        "relation_id": int(i["relationId"]) if i.get("relationId") is not None else None,
                        "effective_date": _d(i.get("effectiveDate")), "fiscal_year": int(y) if y.isdigit() else None,
                        "ownership_pct": _f(i.get("ownershipPct")), "investment_capital": _f(i.get("investmentCapital")),
                        "unit": i.get("unit") or None})
        return res
    rows = _per_symbol(symbols, one, label="relations", log=log)
    df = pl.DataFrame(rows, infer_schema_length=None)
    return df.with_columns(pl.when(pl.col("effective_date") < date(1990, 1, 1)).then(None).otherwise(pl.col("effective_date")).alias("effective_date"))


def capital_events(symbols, log=print) -> pl.DataFrame:
    def one(sym):
        return [{"symbol": sym, "event_id": str(i.get("id", "")), "event_type": i.get("type"), "type_desc": i.get("typeDesc"),
                 "note": i.get("note"), "price": _f(i.get("price")), "ratio": _f(i.get("ratio")),
                 "number_of_shares": _f(i.get("numberOfShares")),
                 "available_at": datetime.combine(_d(i["disclosureDate"]), datetime.min.time()) if i.get("disclosureDate") else None,
                 "effective_date": _d(i.get("effectiveDate")), "trading_start_date": _d(i.get("tradingStartDate")),
                 "actual_date": _d(i.get("actualDate"))}
                for i in (_rows("events", f"code:{sym}~group:investorRight", 50000, log) or [])]
    rows = _per_symbol(symbols, one, label="events", log=log)
    return pl.DataFrame(rows, infer_schema_length=None)


# --------------------------------------------------------------------------------------------- fundamentals
def statement_taxonomy(log=print) -> pl.DataFrame:
    STMT = {"BALANCESHEET": "balance_sheet", "INCOME": "income", "CASHFLOW": "cash_flow"}
    rows = {}
    for m in _rows("financial_models", None, 10000, log) or []:
        code = str(int(m.get("itemCode", 0)))
        if code == "0" or code in rows:
            continue
        rows[code] = {"market": "vn", "concept": code, "statement": STMT.get(str(m.get("modelTypeName", "")).strip(), "other"), "category": None,
                      "name_en": (m.get("itemEnName") or "").strip() or None, "name_local": (m.get("itemVnName") or "").strip() or None,
                      "display_level": int(m["displayLevel"]) if m.get("displayLevel") is not None else None, "standard_concept": None}
    return pl.DataFrame(list(rows.values()), infer_schema_length=None)


def statements(symbols, *, since: str = "2016-01-01", log=print) -> pl.DataFrame:
    """Financial statement facts with the vendor's createdDate (-> available_at) and modifiedDate (-> revised_at)."""
    def one(sym):
        res, seen = [], set()
        for i in (_rows("financial_statements", f"code:{sym}~fiscalDate:gte:{since}", 50000, log) or []):
            if i.get("reportType") == "ESTIMATION" or i.get("numericValue") is None:
                continue
            fd = _d(i["fiscalDate"])
            code = str(int(i["itemCode"]))
            key = (fd, i["reportType"], code)
            if key in seen:
                continue
            seen.add(key)
            rt = i["reportType"]
            q = (fd.month - 1) // 3 + 1
            res.append({"symbol": sym, "concept": code, "period_end": fd, "fiscal_year": fd.year,
                        "fiscal_period": "FY" if rt.startswith("ANNUAL") else f"Q{q}", "basis": rt,
                        "value": float(i["numericValue"]), "currency": "VND",
                        "created": _ts(i.get("createdDate")), "revised_at": _ts(i.get("modifiedDate"))})
        return res
    rows = _per_symbol(symbols, one, workers=6, label="statements", log=log)
    df = pl.DataFrame(rows, infer_schema_length=None)
    if df.is_empty():
        return df
    # createdDate is a publication proxy only when it falls 0..150 days after period end (bulk back-fills do not)
    lag = (pl.col("created").dt.date() - pl.col("period_end")).dt.total_days()
    return df.with_columns(pl.when(lag.is_between(0, 150)).then(pl.col("created")).otherwise(None).alias("available_at")).drop("created")


def ratios(symbols, codes: list[str], log=print) -> pl.DataFrame:
    q_codes = ",".join(codes)

    def one(sym):
        return [{"symbol": sym, "concept": i["ratioCode"], "date": _d(i["reportDate"]), "value": float(i["value"])}
                for i in (_rows("ratios", f"code:{sym}~ratioCode:{q_codes}", 50000, log) or [])
                if i.get("value") is not None and i.get("reportDate")]
    rows = _per_symbol(symbols, one, workers=6, label="ratios", log=log)
    return pl.DataFrame(rows, infer_schema_length=None)
