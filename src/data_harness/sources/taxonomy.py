"""Official sector / industry classification of the exchanges (and the best free vendor list where the exchange has none).

Every function returns DataFrame[market, symbol, scheme, level, code, name_en, name_local] for `classification` (current classification, no history).
Schemes added here:  jpx33 / jpx17 (Japan Exchange Group sectors), topix_size (TOPIX new index series tier), twse_industry (TWSE and TPEx),
csrc (CSRC industry as published by SSE and SZSE), krx_industry (KRX KIND), nasdaq (Nasdaq sector / industry), eastmoney (vendor industry, cn and hk), wics (WiseIndex).
"""

from __future__ import annotations

import io
import re
import warnings

import pandas as pd
import polars as pl

from . import http
from .indices import BROWSER

warnings.filterwarnings("ignore")
COLS = ["market", "symbol", "scheme", "level", "code", "name_en", "name_local"]
SCHEMA = {"market": pl.String, "symbol": pl.String, "scheme": pl.String, "level": pl.Int32, "code": pl.String, "name_en": pl.String, "name_local": pl.String}


def _frame(rows: list[tuple]) -> pl.DataFrame:
    return pl.DataFrame(rows, schema=SCHEMA, orient="row") if rows else pl.DataFrame(schema=SCHEMA)


def _s(x) -> str | None:
    t = str(x).strip()
    return None if t in ("", "nan", "-", "None") else t


# ---------------------------------------------------------------------------------------------------------- Japan
JPX_LIST = "https://www.jpx.co.jp/english/markets/statistics-equities/misc/tvdivq0000001vg2-att/data_e.xlsx"


def jpx() -> pl.DataFrame:
    """JPX listed issues (official): 33 and 17 sector classification and the TOPIX size tier of every domestic stock."""
    d = pd.read_excel(io.BytesIO(http.get(JPX_LIST, headers=BROWSER, timeout=120).content), dtype=str)
    d = d[d["Section/Products"].fillna("").str.contains(r"\(Domestic\)")]
    rows = []
    for _, r in d.iterrows():
        sym = f"{r['Local Code']}.T"
        for scheme, ccol, ncol in (("jpx33", "33 Sector(Code)", "33 Sector(name)"), ("jpx17", "17 Sector(Code)", "17 Sector(name)"),
                                   ("topix_size", "Size Code (New Index Series)", "Size (New Index Series)")):
            c, n = _s(r[ccol]), _s(r[ncol])
            if c and n:
                rows.append(("jp", sym, scheme, 1, c, n, None))
    return _frame(rows)


# -------------------------------------------------------------------------------------------------------- Taiwan
TWSE_INDUSTRY = {"01": "水泥工業", "02": "食品工業", "03": "塑膠工業", "04": "紡織纖維", "05": "電機機械", "06": "電器電纜", "08": "玻璃陶瓷", "09": "造紙工業",
                 "10": "鋼鐵工業", "11": "橡膠工業", "12": "汽車工業", "14": "建材營造", "15": "航運業", "16": "觀光餐旅", "17": "金融保險", "18": "貿易百貨",
                 "20": "其他", "21": "化學工業", "22": "生技醫療業", "23": "油電燃氣業", "24": "半導體業", "25": "電腦及週邊設備業", "26": "光電業",
                 "27": "通信網路業", "28": "電子零組件業", "29": "電子通路業", "30": "資訊服務業", "31": "其他電子業", "35": "綠能環保", "36": "數位雲端",
                 "37": "運動休閒", "38": "居家生活"}


def twse() -> pl.DataFrame:
    """TWSE and TPEx company basic data (official): the exchange's industry code of every listed / OTC company (Chinese name where known)."""
    rows = []
    for url, ck, ik, suf in (("https://openapi.twse.com.tw/v1/opendata/t187ap03_L", "公司代號", "產業別", ".TW"),
                             ("https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O", "SecuritiesCompanyCode", "SecuritiesIndustryCode", ".TWO")):
        for r in http.get_json(url, headers=BROWSER):
            c, i = str(r.get(ck, "")).strip(), _s(r.get(ik))
            if re.fullmatch(r"\d{4}", c) and i:
                rows.append(("tw", c + suf, "twse_industry", 1, i, TWSE_INDUSTRY.get(i), TWSE_INDUSTRY.get(i)))
    return _frame(rows)


# --------------------------------------------------------------------------------------------------------- China
SSE_LIST = "https://query.sse.com.cn/sseQuery/commonQuery.do"
SZSE_LIST = "https://www.szse.cn/api/report/ShowReport?SHOWTYPE=xlsx&CATALOGID=1110&TABKEY=tab1"


def csrc() -> pl.DataFrame:
    """SSE and SZSE stock lists (official): the CSRC industry letter and name of every A-share company."""
    rows = []
    j = http.get(SSE_LIST, params={"sqlId": "COMMON_SSE_CP_GPJCTPZ_GPLB_GP_L", "STOCK_TYPE": "1", "isPagination": "true", "pageHelp.pageSize": "3000",
                                   "pageHelp.pageNo": "1", "pageHelp.beginPage": "1", "pageHelp.cacheSize": "1", "pageHelp.endPage": "1"},
                 headers={**BROWSER, "Referer": "https://www.sse.com.cn/"}, timeout=90).json()
    for r in j.get("pageHelp", {}).get("data", []):
        c, i = str(r.get("A_STOCK_CODE", "")).strip(), _s(r.get("CSRC_CODE"))
        if re.fullmatch(r"\d{6}", c) and i:
            rows.append(("cn", c + ".SS", "csrc", 1, i, None, _s(r.get("CSRC_CODE_DESC"))))
    d = pd.read_excel(io.BytesIO(http.get(SZSE_LIST, headers=BROWSER, timeout=120).content), dtype=str)
    d.columns = [re.sub(r"\s+", "", str(c)) for c in d.columns]
    for c, ind in zip(d["A股代码"], d["所属行业"]):
        m = re.match(r"([A-Z])\s*(.*)", str(ind).strip())
        if re.fullmatch(r"\d{6}", str(c).strip()) and m:
            rows.append(("cn", str(c).strip() + ".SZ", "csrc", 1, m.group(1), None, m.group(2).strip() or None))
    return _frame(rows)


EASTMONEY = "https://push2.eastmoney.com/api/qt/clist/get"


def eastmoney_industry(market: str) -> pl.DataFrame:
    """Eastmoney industry label of every stock (aggregator, Chinese names) for cn and hk."""
    from .shares import EM_FILTER, em_symbol

    rows, page = [], 1
    while True:
        j = http.get(EASTMONEY, params={"pn": page, "pz": 100, "po": 1, "np": 1, "fltt": 2, "invt": 2, "fid": "f20", "fs": EM_FILTER[market],
                                        "ut": "bd1d9ddb04089700cf9c27f6f7426281", "fields": "f12,f100"}, headers=BROWSER, timeout=45).json()
        data = j.get("data") or {}
        for r in data.get("diff") or []:
            sym, ind = em_symbol(market, r["f12"]), _s(r.get("f100"))
            if sym and ind:
                rows.append((market, sym, "eastmoney", 1, ind, None, ind))
        if not data.get("diff") or page * 100 >= data.get("total", 0):
            break
        page += 1
    return _frame(rows)


# ----------------------------------------------------------------------------------------------------------- Korea
KIND_LIST = "https://kind.krx.co.kr/corpgeneral/corpList.do?method=download&searchType=13"


def krx() -> pl.DataFrame:
    """KRX KIND corporate list (official): the KRX industry name of every KOSPI / KOSDAQ company."""
    raw = http.get(KIND_LIST, headers=BROWSER, timeout=90).content.decode("euc-kr", "replace")
    d = pd.read_html(io.StringIO(raw), header=0, converters={"종목코드": str})[0]
    rows = []
    for mkt, code, ind in zip(d["시장구분"], d["종목코드"], d["업종"]):
        suffix = {"유가": ".KS", "코스닥": ".KQ"}.get(str(mkt).strip())
        i = _s(ind)
        if suffix and i and re.fullmatch(r"[0-9A-Z]{6}", str(code).strip()):
            rows.append(("kr", str(code).strip() + suffix, "krx_industry", 1, i, None, i))
    return _frame(rows)


# ------------------------------------------------------------------------------------------------------------- US
NASDAQ_SCREENER = "https://api.nasdaq.com/api/screener/stocks?tableonly=true&limit=25&offset=0&download=true"


def nasdaq() -> pl.DataFrame:
    """Nasdaq stock screener (the exchange's quote API): sector and industry of every US-listed stock."""
    j = http.get(NASDAQ_SCREENER, headers={**BROWSER, "Accept": "application/json", "Origin": "https://www.nasdaq.com", "Referer": "https://www.nasdaq.com/"},
                 timeout=120).json()
    rows = []
    for r in j["data"]["rows"]:
        sym = str(r["symbol"]).strip().replace("/", "-").replace(".", "-")
        for lvl, key in ((1, "sector"), (2, "industry")):
            v = _s(r.get(key))
            if sym and v:
                rows.append(("us", sym, "nasdaq", lvl, v, v, None))
    return _frame(rows)
