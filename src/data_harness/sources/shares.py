"""Share structure per stock: shares outstanding, free float, tradable shares, market cap, foreign holdings.

Each function returns DataFrame[market, symbol, <some of FIELDS>, source]; `merge()` combines several of them by priority (first non-null wins,
the origin of shares and of float is remembered). Nothing is derived from price except what the vendor itself publishes.

    shares_outstanding   official: SEC (us, XBRL dei), TWSE/TPEx (tw), SZSE (cn); then Eastmoney (cn, hk, us); then Yahoo
    float_shares         Yahoo `floatShares` (Morningstar-style free float: excludes insiders and strategic holders). The only vendor-wide float.
    tradable_shares      exchange-listed shares that may be traded (SZSE for cn; Eastmoney cn/hk): NOT the index free float
    foreign_*            TWSE / TPEx foreign and mainland investor holdings and legal limit
"""

from __future__ import annotations

import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pandas as pd
import polars as pl

from . import http, sec
from .indices import BROWSER, _roc

FIELDS = ["shares_outstanding", "float_shares", "tradable_shares", "market_cap", "public_float_value", "foreign_shares", "foreign_ownership_ratio",
          "foreign_limit_ratio", "insider_ratio", "institution_ratio"]
SCHEMA = {"market": pl.String, "symbol": pl.String, **{f: pl.Float64 for f in FIELDS}, "currency": pl.String, "source": pl.String}


def _frame(rows: list[dict], source: str) -> pl.DataFrame:
    return pl.DataFrame({c: [r.get(c) for r in rows] if c != "source" else [source] * len(rows) for c in SCHEMA}, schema=SCHEMA)


def _num(x) -> float | None:
    try:
        v = float(str(x).replace(",", "").replace("%", "").strip())
    except ValueError:
        return None
    return None if v != v else v


def _pc(x) -> float | None:
    """percent text / number -> ratio."""
    v = _num(x)
    return None if v is None else v / 100.0


# ---------------------------------------------------------------------------------------------- Eastmoney (cn, hk, us)
EASTMONEY = "https://push2.eastmoney.com/api/qt/clist/get"
EM_FILTER = {"cn": "m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23", "hk": "m:128+t:3,m:128+t:4", "us": "m:105,m:106,m:107"}
EM_CCY = {"cn": "CNY", "hk": "HKD", "us": "USD"}


def em_symbol(market: str, code: str) -> str | None:
    code = str(code).strip()
    if market == "cn":
        if not re.fullmatch(r"\d{6}", code):
            return None
        return code + ".SS" if code[0] == "6" or code.startswith("900") else code + ".SZ" if code[0] in "023" else None   # Beijing is outside the lake
    if market == "hk":
        return (code.lstrip("0").zfill(4)) + ".HK" if re.fullmatch(r"\d{5}", code) else None
    return code.replace("_", "-").replace(".", "-") if re.fullmatch(r"[A-Z][A-Z0-9._-]{0,9}", code) else None


def eastmoney(market: str, *, log=print) -> pl.DataFrame:
    """Eastmoney quote lists (aggregator): total shares, tradable shares and market cap for every listed stock of cn / hk / us, 100 rows per call."""
    rows, page, total = [], 1, None
    while True:
        j = http.get(EASTMONEY, params={"pn": page, "pz": 100, "po": 1, "np": 1, "fltt": 2, "invt": 2, "fid": "f20", "fs": EM_FILTER[market],
                                        "ut": "bd1d9ddb04089700cf9c27f6f7426281", "fields": "f12,f14,f20,f38,f39"}, headers=BROWSER, timeout=45).json()
        data = j.get("data") or {}
        total = data.get("total", total or 0)
        for r in data.get("diff") or []:
            sym = em_symbol(market, r["f12"])
            if sym:
                rows.append({"market": market, "symbol": sym, "market_cap": _num(r.get("f20")), "shares_outstanding": _num(r.get("f38")),
                             "tradable_shares": _num(r.get("f39")) if market != "us" else None, "currency": EM_CCY[market]})
        if not data.get("diff") or page * 100 >= total:
            break
        page += 1
        time.sleep(0.1)
    return _frame(rows, "eastmoney")


# ------------------------------------------------------------------------------------------------------------- SEC (us)
def sec_shares() -> pl.DataFrame:
    """SEC XBRL 'frames' (official): cover-page shares outstanding and public float (non-affiliates' market value, annual) of every US filer."""
    inv = {}
    for t, cik in sec.cik_map().items():
        inv.setdefault(cik, []).append(t)
    today = date.today()
    quarters = []
    y, q = today.year, (today.month - 1) // 3 + 1
    for _ in range(4):
        quarters.append(f"CY{y}Q{q}I")
        q -= 1
        if q == 0:
            y, q = y - 1, 4
    def frame(tag: str, unit: str, periods: list[str]) -> dict[int, float]:
        out: dict[int, tuple[str, float]] = {}
        for p in periods:
            try:
                j = http.get_json(f"https://data.sec.gov/api/xbrl/frames/dei/{tag}/{unit}/{p}.json", headers=sec.SEC_HEADERS, timeout=90)
            except Exception:
                continue
            per_cik: dict[int, int] = {}
            for r in j.get("data", []):
                per_cik[r["cik"]] = per_cik.get(r["cik"], 0) + 1
            for r in j.get("data", []):
                if per_cik[r["cik"]] == 1 and (r["cik"] not in out or r["end"] > out[r["cik"]][0]):  # several classes of shares: ambiguous, skip
                    out[r["cik"]] = (r["end"], float(r["val"]))
        return {k: v[1] for k, v in out.items()}
    shares = frame("EntityCommonStockSharesOutstanding", "shares", quarters)
    pubfloat = frame("EntityPublicFloat", "USD", [f"CY{today.year - k}Q2I" for k in (0, 1)])
    rows = []
    for cik, tickers in inv.items():
        if len(tickers) != 1 or (cik not in shares and cik not in pubfloat):
            continue
        sym = tickers[0].replace(".", "-")
        rows.append({"market": "us", "symbol": sym, "shares_outstanding": shares.get(cik), "public_float_value": pubfloat.get(cik), "currency": "USD"})
    return _frame(rows, "sec")


# ------------------------------------------------------------------------------------------------------------- Taiwan
TWSE_CO = "https://openapi.twse.com.tw/v1/opendata/t187ap03_L"
TWSE_QFII = "https://www.twse.com.tw/rwd/zh/fund/MI_QFIIS"
TPEX_CO = "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O"
TPEX_QFII = "https://www.tpex.org.tw/openapi/v1/tpex_3insti_qfii"


def taiwan() -> pl.DataFrame:
    """TWSE and TPEx open data (official): issued shares of every listed / OTC company and the foreign + mainland investors' holding and legal limit."""
    rows: dict[str, dict] = {}
    for r in http.get_json(TWSE_CO, headers=BROWSER):
        c = str(r.get("公司代號", "")).strip()
        if re.fullmatch(r"\d{4}", c):
            rows[c + ".TW"] = {"market": "tw", "symbol": c + ".TW", "shares_outstanding": _num(r.get("已發行普通股數或TDR原股發行股數")), "currency": "TWD"}
    for r in http.get_json(TPEX_CO, headers=BROWSER):
        c = str(r.get("SecuritiesCompanyCode", "")).strip()
        if re.fullmatch(r"\d{4}", c):
            rows[c + ".TWO"] = {"market": "tw", "symbol": c + ".TWO", "shares_outstanding": _num(r.get("IssueShares")), "currency": "TWD"}
    day = date.today()
    for back in range(0, 10):  # latest trading day with data
        d = (day - timedelta(days=back)).strftime("%Y%m%d")
        j = http.get(TWSE_QFII, params={"date": d, "selectType": "ALLBUT0999", "response": "json"}, headers=BROWSER).json()
        if j.get("data"):
            for r in j["data"]:
                c = str(r[0]).strip()
                if re.fullmatch(r"\d{4}", c) and c + ".TW" in rows:
                    rows[c + ".TW"].update(foreign_shares=_num(r[5]), foreign_ownership_ratio=_pc(r[7]), foreign_limit_ratio=_pc(r[8]))
            break
    for r in http.get_json(TPEX_QFII, headers=BROWSER):
        s = str(r.get("SecuritiesCompanyCode", "")).strip() + ".TWO"
        if s in rows:
            rows[s].update(foreign_shares=_num(r.get("CurrentlySharesOC/FIHeld")), foreign_ownership_ratio=_pc(r.get("PercentageOfSharesOC/FMIHeld")),
                           foreign_limit_ratio=_pc(r.get("UpperLimitOfRegulatedInvestment")))
    return _frame(list(rows.values()), "twse_tpex")


# -------------------------------------------------------------------------------------------------------------- China
SZSE_LIST = "https://www.szse.cn/api/report/ShowReport?SHOWTYPE=xlsx&CATALOGID=1110&TABKEY=tab1"


def szse_shares() -> pl.DataFrame:
    """Shenzhen Stock Exchange A-share list (official): A-share total and tradable shares."""
    import io

    d = pd.read_excel(io.BytesIO(http.get(SZSE_LIST, headers=BROWSER, timeout=120).content), dtype=str)
    d.columns = [re.sub(r"\s+", "", str(c)) for c in d.columns]
    rows = [{"market": "cn", "symbol": str(c).strip() + ".SZ", "shares_outstanding": _num(t), "tradable_shares": _num(f), "currency": "CNY"}
            for c, t, f in zip(d["A股代码"], d["A股总股本"], d["A股流通股本"]) if re.fullmatch(r"\d{6}", str(c).strip())]
    return _frame(rows, "szse")


# --------------------------------------------------------------------------------------------------------- Yahoo (all)
def yahoo(market_of: dict[str, str], *, workers: int = 6, log=print, progress=None) -> pl.DataFrame:
    """Yahoo Finance quote summary (aggregator): shares outstanding, FLOAT shares, market cap, insider and institutional holdings.

    Two light modules per stock. A rate-limit answer (HTTP 429) puts every worker on a shared cool-down; after too many in a row the rest is skipped.
    """
    import threading

    import yfinance as yf

    lock = threading.Lock()
    state = {"until": 0.0, "hits": 0, "stop": False}

    def one(sym: str):
        for _ in range(8):
            if state["stop"]:
                return None
            wait = state["until"] - time.time()
            if wait > 0:
                time.sleep(wait)
            try:
                res = yf.Ticker(sym)._quote._fetch(["defaultKeyStatistics", "price"])["quoteSummary"]["result"][0]
                k, p = res.get("defaultKeyStatistics") or {}, res.get("price") or {}
                state["hits"] = 0
                row = {"symbol": sym, "shares_outstanding": _num(k.get("sharesOutstanding")), "float_shares": _num(k.get("floatShares")),
                       "market_cap": _num(p.get("marketCap")), "insider_ratio": _num(k.get("heldPercentInsiders")),
                       "institution_ratio": _num(k.get("heldPercentInstitutions")), "currency": p.get("currency")}
                return row if any(row[f] is not None for f in ("shares_outstanding", "float_shares", "market_cap")) else None
            except Exception as e:
                if type(e).__name__ != "YFRateLimitError" and "429" not in str(e):
                    return None            # unknown symbol, delisted, no data
                with lock:
                    if time.time() >= state["until"]:     # one episode, however many workers run into it at once
                        state["hits"] += 1
                        state["until"] = time.time() + 20 * min(state["hits"], 6)
                        if state["hits"] > 8:
                            state["stop"] = True
                            log("    ! Yahoo keeps rate-limiting: the remaining stocks are skipped (run again later)")
        return None

    rows = []
    symbols = list(market_of)
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for n, r in enumerate(ex.map(one, symbols), 1):
            if r:
                rows.append({**r, "market": market_of[r["symbol"]]})
            if n % 250 == 0 or n == len(symbols):
                log(f"    yahoo shares {n}/{len(symbols)}")
                if progress:
                    progress(n, len(symbols))
    return _frame(rows, "yahoo")


# ----------------------------------------------------------------------------------------------------------- merge
def merge(frames: list[pl.DataFrame]) -> pl.DataFrame:
    """Combine frames by priority (earlier = preferred) per (market, symbol, field). Adds shares_source / float_source and free_float_ratio.

    free_float_ratio = float_shares / the SAME vendor's shares_outstanding (so share classes agree), null if the result is not in (0, 1.05].
    """
    frames = [f for f in frames if not f.is_empty()]
    if not frames:
        return pl.DataFrame(schema={**SCHEMA, "shares_source": pl.String, "float_source": pl.String, "free_float_ratio": pl.Float64})
    keyed = []
    for rank, f in enumerate(frames):
        has = f.columns
        keyed.append(f.with_columns(pl.lit(rank).alias("_rank"),
                                    (pl.col("shares_source") if "shares_source" in has else
                                     pl.when(pl.col("shares_outstanding").is_not_null()).then(pl.col("source"))).alias("shares_source"),
                                    (pl.col("float_source") if "float_source" in has else
                                     pl.when(pl.col("float_shares").is_not_null()).then(pl.col("source"))).alias("float_source"),
                                    (pl.col("free_float_ratio") if "free_float_ratio" in has else
                                     pl.col("float_shares") / pl.col("shares_outstanding")).alias("_ratio")))
    allf = pl.concat(keyed, how="diagonal_relaxed").sort("_rank")
    keys = ["market", "symbol"]
    agg = [pl.col(c).drop_nulls().first().alias(c) for c in FIELDS + ["currency", "shares_source", "float_source"]]
    out = allf.group_by(keys, maintain_order=True).agg(agg + [pl.col("_ratio").drop_nulls().first().alias("free_float_ratio"),
                                                              pl.col("source").first().alias("source")])
    return out.with_columns(pl.when((pl.col("free_float_ratio") > 0) & (pl.col("free_float_ratio") <= 1.05)).then(pl.col("free_float_ratio")).alias("free_float_ratio"))
