"""Official exchange listings -> Yahoo tickers. The universe of each market comes from the exchange (or its regulator), not from a vendor.

Every function returns DataFrame[market, symbol (Yahoo), name, sector, exchange]. `sector` is the exchange's own classification when it has one
(it is kept as text in `instruments.sector` only when it is a GICS name; otherwise it is left null and the native label goes to `category`).
Only ordinary shares are kept (no ETFs, warrants, rights, preferreds, test issues).
"""

from __future__ import annotations

import io
import re
import warnings

import pandas as pd
import polars as pl

from ..gaps import Incomplete, say
from . import http

warnings.filterwarnings("ignore")
COLS = ["market", "symbol", "name", "sector", "exchange", "source"]

NASDAQ_DIR = "https://www.nasdaqtrader.com/dynamic/SymDir/"
JPX_LIST = "https://www.jpx.co.jp/english/markets/statistics-equities/misc/tvdivq0000001vg2-att/data_e.xlsx"
TWSE_LIST = "https://openapi.twse.com.tw/v1/opendata/t187ap03_L"
TPEX_LIST = "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O"
ASX_LIST = "https://www.asx.com.au/asx/research/ASXListedCompanies.csv"
KRX_LIST = "https://kind.krx.co.kr/corpgeneral/corpList.do?method=download&searchType=13"
SZSE_LIST = "https://www.szse.cn/api/report/ShowReport?SHOWTYPE=xlsx&CATALOGID=1110&TABKEY=tab1"

_NOT_COMMON = re.compile(r"\b(warrants?|rights?|units?|preferred|pfd|notes?|debentures?|bonds?|trust certificates?|subordinated|etn|etf)\b|%|\bdue\b", re.I)


def _frame(rows: list[dict], source: str = "exchange") -> pl.DataFrame:
    return pl.DataFrame({c: [r.get(c, source) if c == "source" else r[c] for r in rows] for c in COLS}, schema={c: pl.String for c in COLS})


_SUFFIX = re.compile(r"\s*[-,]?\s*(class [a-z0-9]+\s+)?(common (stock|shares)|ordinary shares?|american depositary (shares|receipts?)|depositary shares|shares of beneficial interest|"
                     r"capital stock|common units?|limited partnership interests?)\b.*$", re.I)


def _short(name: str) -> str:
    return _SUFFIX.sub("", name.split(" - ")[0]).strip() or name.strip()


def us() -> pl.DataFrame:
    """Nasdaq Trader symbol directory (all NASDAQ, NYSE, NYSE American, Cboe, IEX listings)."""
    out = []
    n = pd.read_csv(io.StringIO(http.get(NASDAQ_DIR + "nasdaqlisted.txt").text), sep="|", dtype=str)
    n = n[n["Test Issue"].eq("N") & n["ETF"].eq("N")].rename(columns={"Symbol": "sym", "Security Name": "name"})
    n["exchange"] = "NASDAQ"
    o = pd.read_csv(io.StringIO(http.get(NASDAQ_DIR + "otherlisted.txt").text), sep="|", dtype=str)
    o = o[o["Test Issue"].eq("N") & o["ETF"].eq("N")].rename(columns={"ACT Symbol": "sym", "Security Name": "name"})
    o["exchange"] = o["Exchange"].map({"N": "NYSE", "A": "NYSE American", "P": "NYSE Arca", "Z": "Cboe BZX", "V": "IEX"}).fillna("Other")
    for df in (n, o):
        for sym, name, exch in zip(df["sym"], df["name"], df["exchange"]):
            if not isinstance(sym, str) or "$" in sym or " " in sym or not isinstance(name, str) or _NOT_COMMON.search(name):
                continue
            out.append({"market": "us", "symbol": sym.replace(".", "-"), "name": _short(name), "sector": None, "exchange": exch})
    return _frame(out).unique("symbol", keep="first")


def jp() -> pl.DataFrame:
    """Japan Exchange Group: domestic stocks of the Prime, Standard and Growth markets."""
    d = pd.read_excel(io.BytesIO(http.get(JPX_LIST, timeout=120).content), dtype=str)
    d = d[d["Section/Products"].fillna("").str.contains(r"\(Domestic\)")]
    out = [{"market": "jp", "symbol": f"{c}.T", "name": n, "sector": None, "exchange": re.sub(r"\s*\(Domestic\)|\s*Market", "", s).strip()}
           for c, n, s in zip(d["Local Code"], d["Name (English)"], d["Section/Products"])]
    return _frame(out)


def tw() -> pl.DataFrame:
    """Taiwan Stock Exchange (listed, .TW) and Taipei Exchange (OTC, .TWO) open data."""
    out = []
    for url, ck, nk, suf, ex in ((TWSE_LIST, "公司代號", "公司簡稱", ".TW", "TWSE"), (TPEX_LIST, "SecuritiesCompanyCode", "CompanyAbbreviation", ".TWO", "TPEx")):
        for r in http.get_json(url):
            code = str(r.get(ck, "")).strip()
            if re.fullmatch(r"\d{4}", code):  # 4-digit codes are ordinary shares; ETFs/warrants/bonds use other lengths
                out.append({"market": "tw", "symbol": code + suf, "name": str(r.get(nk, "")).strip(), "sector": None, "exchange": ex})
    return _frame(out)


def au() -> pl.DataFrame:
    """ASX listed companies (official CSV). ETPs and trusts without a GICS group are dropped."""
    txt = http.get(ASX_LIST).text
    d = pd.read_csv(io.StringIO(txt.split("\n", 2)[2]), dtype=str)
    d = d[d["GICS industry group"].notna() & ~d["GICS industry group"].str.contains("Not Applic", na=False)]
    out = [{"market": "au", "symbol": f"{c}.AX", "name": n.title() if n.isupper() else n, "sector": None, "exchange": "ASX"}
           for c, n in zip(d["ASX code"], d["Company name"]) if re.fullmatch(r"[A-Z0-9]{3,4}", str(c))]
    return _frame(out)


def kr() -> pl.DataFrame:
    """Korea Exchange KIND: KOSPI (.KS) and KOSDAQ (.KQ)."""
    html = http.get(KRX_LIST, timeout=120).content.decode("euc-kr", "ignore")
    d = pd.read_html(io.StringIO(html), converters={"종목코드": str})[0]
    out = []
    for name, mk, code in zip(d["회사명"], d["시장구분"], d["종목코드"]):
        code = str(code).zfill(6)
        if mk not in ("유가", "코스닥") or re.search(r"스팩|리츠|제\d+호", str(name)):  # SPACs and REITs are not ordinary operating companies
            continue
        out.append({"market": "kr", "symbol": code + (".KS" if mk == "유가" else ".KQ"), "name": str(name), "sector": None,
                    "exchange": "KOSPI" if mk == "유가" else "KOSDAQ"})
    return _frame(out)


def cn_sz() -> pl.DataFrame:
    """Shenzhen Stock Exchange A shares."""
    d = pd.read_excel(io.BytesIO(http.get(SZSE_LIST, timeout=120).content), dtype=str)
    out = [{"market": "cn", "symbol": str(c).zfill(6) + ".SZ", "name": (e if isinstance(e, str) and e else str(n)).strip(), "sector": None, "exchange": "SZSE"}
           for c, n, e in zip(d["A股代码"], d["A股简称"], d["英文名称"]) if str(c).strip().isdigit()]
    return _frame(out)


# ---- exchanges without a reachable official list: Yahoo's screener enumerates the whole exchange (aggregator, flagged source='screener')
SCREENER = {  # job key -> Yahoo exchange codes. Only companies with a market cap (warrants, certificates and other derivatives have none)
    "hk": ["HKG"], "in": ["NSI", "BSE"], "gb": ["LSE"], "de": ["GER"], "fr": ["PAR"], "nl": ["AMS"], "be": ["BRU"], "pt": ["LIS"], "it": ["MIL"], "es": ["MCE"],
    "se": ["STO"], "dk": ["CPH"], "fi": ["HEL"], "no": ["OSL"], "ch": ["EBS"], "ie": ["ISE"], "ca": ["TOR", "VAN", "CNQ"], "br": ["SAO"], "mx": ["MEX"],
    "za": ["JNB"], "sg": ["SES"], "my": ["KLS"], "th": ["SET"], "id": ["JKT"], "il": ["TLV"], "tr": ["IST"], "pl": ["WSE"], "gr": ["ATH"], "hu": ["BUD"],
    "cz": ["PRA"], "cn_sh": ["SHH"], "nz": ["NZE"], "sa": ["SAU"], "ar": ["BUE"], "cl": ["SGO"], "co": ["BVC"],
}


def screener(key: str) -> pl.DataFrame:
    """Every listed company (with a market cap) of the exchange(s) of `key`, via Yahoo's screener, largest first. A page that does not come is an error:
    `Incomplete` with what the other pages had, or RuntimeError when there was nothing."""
    import time

    import yfinance as yf
    from yfinance import EquityQuery

    from ..refdata import yahoo_market

    out, failed = [], []
    for code in SCREENER[key]:
        q = EquityQuery("and", [EquityQuery("eq", ["exchange", code]), EquityQuery("gt", ["intradaymarketcap", 0])])
        off = 0
        while off < 9750:
            quotes, error = [], None
            for attempt in range(6):  # Yahoo throttles bursts with empty answers: back off and ask again
                try:
                    quotes, error = yf.screen(q, size=250, offset=off, sortField="intradaymarketcap", sortAsc=False).get("quotes", []), None
                except Exception as e:
                    error = say(e)
                if quotes or (off > 0 and not error):   # a later page may legitimately be empty (end of list)
                    break
                time.sleep(8 * (attempt + 1))
            if not quotes and off == 0 and not error:
                error = "only empty answers"
            if error:
                failed.append(f"{code} from {off:,} on: {error}")
            for x in quotes:
                sym = x.get("symbol")
                if sym and x.get("quoteType") == "EQUITY":
                    out.append({"market": yahoo_market(sym), "symbol": sym, "name": x.get("longName") or x.get("shortName") or sym, "sector": None,
                                "exchange": x.get("fullExchangeName") or code})
            if len(quotes) < 250:
                break
            off += 250
            time.sleep(1.0)
        time.sleep(3.0)
    if not out:
        raise RuntimeError(f"Yahoo screener returned nothing for {SCREENER[key]}" + (f": {failed[0]}" if failed else ""))
    got = _frame(out, source="screener").unique("symbol", keep="first")
    if failed:
        raise Incomplete(got, f"Yahoo screener, {'; '.join(failed)}")
    return got


LISTINGS = {"us": us, "jp": jp, "tw": tw, "au": au, "kr": kr, "cn": cn_sz, **{k: (lambda k=k: screener(k)) for k in SCREENER}}
