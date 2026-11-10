"""Index constituents and weights straight from the index provider (or the ETF issuer that replicates it).

Every function returns a DataFrame with the same columns (`COLS`):
    market, index, symbol (Yahoo form), name, as_of (date of the file), weight (fraction of the index, sums to ~1, null if not published),
    shares_held (ETF holdings only), index_shares (applied / float-adjusted shares when the provider publishes them), source, source_url
`weight` is a FRACTION (0.0785 = 7.85 %), whatever unit the provider uses. Nothing is interpolated: a missing field stays null.
Official files carry the date they are valid for (`as_of`); the callers store it as `effective_date`.
"""

from __future__ import annotations

import io
import re
import warnings
from datetime import date, datetime

import pandas as pd
import polars as pl

from . import http

warnings.filterwarnings("ignore")
COLS = ["market", "index", "symbol", "name", "as_of", "weight", "shares_held", "index_shares", "source", "source_url"]
SCHEMA = {"market": pl.String, "index": pl.String, "symbol": pl.String, "name": pl.String, "as_of": pl.Date, "weight": pl.Float64,
          "shares_held": pl.Float64, "index_shares": pl.Float64, "source": pl.String, "source_url": pl.String}
BROWSER = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"}


def _frame(rows: list[dict]) -> pl.DataFrame:
    return pl.DataFrame({c: [r.get(c) for r in rows] for c in COLS}, schema=SCHEMA)


def _ymd(s) -> date | None:
    s = re.sub(r"\D", "", str(s))[:8]
    try:
        return datetime.strptime(s, "%Y%m%d").date()
    except ValueError:
        return None


def _text(raw: bytes) -> str:
    """Japanese files come as UTF-8 or Shift-JIS (cp932) depending on the file."""
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp932", "replace")


def _pct(x) -> float | None:
    """'0.0047%' / '7.85' / 0.498 (percent units) -> fraction."""
    try:
        v = float(str(x).replace("%", "").replace(",", "").strip())
    except ValueError:
        return None
    return v / 100.0


# ------------------------------------------------------------------------------------------------------ Japan
_TSE_CODE = re.compile(r"\d{3}[0-9A-Z]")
TOPIX_URL = "https://www.jpx.co.jp/automation/english/markets/indices/topix/files/topixweight_e.csv"
NIKKEI_URL = "https://indexes.nikkei.co.jp/nkave/archives/file/nikkei_stock_average_weight_jp.csv"
TOPIX_TIERS = {"TOPIX Core30": "TOPIX_CORE30", "TOPIX Large70": "TOPIX_LARGE70", "TOPIX Mid400": "TOPIX_MID400",
               "TOPIX Small 1": "TOPIX_SMALL1", "TOPIX Small 2": "TOPIX_SMALL2"}
TOPIX_BUNDLES = {"TOPIX100": ["TOPIX_CORE30", "TOPIX_LARGE70"], "TOPIX500": ["TOPIX_CORE30", "TOPIX_LARGE70", "TOPIX_MID400"]}


def topix() -> pl.DataFrame:
    """JPX: weight of every TOPIX member (about 1,700) and its size tier. Tier indices (Core30 ... Small 2) get membership rows without weight."""
    d = pd.read_csv(io.StringIO(_text(http.get(TOPIX_URL, headers=BROWSER).content)), dtype=str, keep_default_na=False)
    d.columns = ["date", "name", "code", "sector", "weight", "tier"]
    rows = []
    for dt, name, code, w, tier in zip(d["date"], d["name"], d["code"], d["weight"], d["tier"]):
        if not _TSE_CODE.fullmatch(str(code).strip()):  # trailing footer lines
            continue
        sym, as_of = f"{str(code).strip()}.T", _ymd(dt)
        base = {"market": "jp", "symbol": sym, "name": name, "as_of": as_of, "source": "jpx", "source_url": TOPIX_URL}
        rows.append({**base, "index": "TOPIX", "weight": _pct(w)})
        t = TOPIX_TIERS.get(str(tier).strip())
        if t:
            rows.append({**base, "index": t})
            rows += [{**base, "index": b} for b, parts in TOPIX_BUNDLES.items() if t in parts]
    return _frame(rows)


def nikkei225() -> pl.DataFrame:
    """Nikkei Inc.: the 225 members with their price-weighted share of the average (Nikkei's 'weight')."""
    d = pd.read_csv(io.StringIO(_text(http.get(NIKKEI_URL, headers=BROWSER).content)), dtype=str, keep_default_na=False)
    d.columns = ["date", "code", "name", "industry", "sector", "weight"]
    rows = [{"market": "jp", "index": "NI225", "symbol": f"{str(c).strip()}.T", "name": n, "as_of": _ymd(dt), "weight": _pct(w), "source": "nikkei",
             "source_url": NIKKEI_URL} for dt, c, n, w in zip(d["date"], d["code"], d["name"], d["weight"]) if _TSE_CODE.fullmatch(str(c).strip())]
    return _frame(rows)


# ----------------------------------------------------------------------------------------------------- China
CSI_BASE = "https://oss-ch.csindex.com.cn/static/html/csindex/public/uploads/file/autofile/"
CSI_INDICES = {"000300": "CSI300", "000905": "CSI500", "000852": "CSI1000", "932000": "CSI2000", "000906": "CSI800", "000016": "SSE50",
               "000010": "SSE180", "000688": "STAR50", "000510": "CSIA500", "000903": "CSI100", "000015": "SSEDIV", "000922": "CSIDIV"}


def cn_symbol(code: str) -> str | None:
    c = re.sub(r"\D", "", str(code)).zfill(6)
    if c[0] == "6" or c.startswith("900"):
        return c + ".SS"
    if c[0] in "023":
        return c + ".SZ"
    return None  # Beijing (4, 8, 92...) is outside the lake


def csi(code: str) -> pl.DataFrame:
    """China Securities Index Co.: members of one index with their weight (the file published at the last month-end); constituent list if no weights."""
    name = CSI_INDICES.get(code, code)
    rows = []
    for kind in ("closeweight/{c}closeweight", "cons/{c}cons"):
        url = CSI_BASE + kind.format(c=code) + ".xls"
        try:
            r = http.get(url, headers=BROWSER, timeout=90)
            d = pd.read_excel(io.BytesIO(r.content), dtype=str, engine="xlrd")
        except Exception:
            continue
        cols = list(d.columns)
        wcol = next((c for c in cols if "weight" in c.lower()), None)
        for i in range(len(d)):
            sym = cn_symbol(d.iloc[i, 4])
            if not sym:
                continue
            rows.append({"market": "cn", "index": name, "symbol": sym, "name": d.iloc[i, 6] if len(cols) > 6 else None, "as_of": _ymd(d.iloc[i, 0]),
                         "weight": _pct(d.iloc[i][wcol]) if wcol else None, "source": "csindex", "source_url": url})
        if rows:
            break
    return _frame(rows)


SZSE_URL = "https://www.szse.cn/api/report/ShowReport?SHOWTYPE=xlsx&CATALOGID=1747_zs&TABKEY=tab1&ZSDM={code}"
SZSE_INDICES = {"399001": "SZSE_COMPONENT", "399006": "CHINEXT", "399330": "SZSE100", "399673": "CHINEXT50", "399005": "SZSE_SME"}


def szse(code: str) -> pl.DataFrame:
    """Shenzhen Stock Exchange: constituents of one SZSE index (no weights are published), with total and tradable shares."""
    url = SZSE_URL.format(code=code)
    d = pd.read_excel(io.BytesIO(http.get(url, headers=BROWSER, timeout=120).content), dtype=str)
    d.columns = [str(c).strip() for c in d.columns]
    ccol = next(c for c in d.columns if "代码" in c)
    ncol = next((c for c in d.columns if "简称" in c), None)
    rows = []
    for i in range(len(d)):
        sym = cn_symbol(d.iloc[i][ccol])
        if sym:
            rows.append({"market": "cn", "index": SZSE_INDICES.get(code, code), "symbol": sym, "name": d.iloc[i][ncol] if ncol else None,
                         "as_of": date.today(), "source": "szse", "source_url": url})
    return _frame(rows)


# -------------------------------------------------------------------------------------------------------- US
SSGA_URL = "https://www.ssga.com/library-content/products/fund-data/etfs/us/holdings-daily-us-en-{t}.xlsx"
SSGA_ETFS = {"spy": "SPX", "mdy": "MID", "spsm": "SML", "dia": "DJIA"}


def ssga(ticker: str) -> pl.DataFrame:
    """State Street SPDR ETF holdings = official weights of the index it tracks (SPY: S&P 500, MDY: S&P 400, SPSM: S&P 600, DIA: Dow Jones)."""
    url = SSGA_URL.format(t=ticker.lower())
    raw = pd.read_excel(io.BytesIO(http.get(url, headers=BROWSER, timeout=90).content), header=None, dtype=str)
    as_of = None
    for i in range(min(8, len(raw))):
        if str(raw.iloc[i, 0]).startswith("Holdings"):
            as_of = datetime.strptime(re.sub(r"^.*As of\s*", "", str(raw.iloc[i, 1])).strip(), "%d-%b-%Y").date()
    hdr = next(i for i in range(len(raw)) if str(raw.iloc[i, 0]).strip() == "Name")
    d = raw.iloc[hdr + 1:].copy()
    d.columns = [str(c).strip() for c in raw.iloc[hdr]]
    d = d[d["Ticker"].notna() & ~d["Ticker"].astype(str).str.contains(r"^(?:-|CASH.*|USD)$|\s", regex=True)]
    rows = []
    for _, r in d.iterrows():
        w = _pct(r["Weight"])
        if w is None or w <= 0 or re.search(r"(?i)e-mini|\bearnout\b", str(r["Name"])):   # futures overlays, earn-out rights
            continue
        rows.append({"market": "us", "index": SSGA_ETFS.get(ticker.lower(), ticker.upper()), "symbol": str(r["Ticker"]).strip().replace(".", "-"),
                     "name": r["Name"], "as_of": as_of, "weight": w, "shares_held": float(str(r["Shares Held"]).replace(",", "")) if str(r["Shares Held"]).replace(",", "").replace(".", "").isdigit() else None,
                     "source": f"ssga:{ticker.upper()}", "source_url": url})
    return _frame(rows)


NASDAQ100_URL = "https://api.nasdaq.com/api/quote/list-type/nasdaq100"


def nasdaq100() -> pl.DataFrame:
    """Nasdaq: the Nasdaq-100 member list (the exchange's own quote API; no weights)."""
    j = http.get(NASDAQ100_URL, headers={**BROWSER, "Accept": "application/json", "Origin": "https://www.nasdaq.com", "Referer": "https://www.nasdaq.com/"}).json()
    rows = [{"market": "us", "index": "NDX", "symbol": r["symbol"].strip().replace(".", "-").replace("/", "-"), "name": r.get("companyName"),
             "as_of": date.today(), "source": "nasdaq", "source_url": NASDAQ100_URL} for r in j["data"]["data"]["rows"]]
    return _frame(rows)


# --------------------------------------------------------------------------------------------------- Taiwan
TPEX = "https://www.tpex.org.tw/openapi/v1/"
TPEX_INDICES = {"tpex50_constituents": "TPEX50", "tpex200_constituents": "TPEX200", "tpex_index_consti": "TPEX", "tphd_constituents": "TPEX_HIDIV"}


def tpex(endpoint: str) -> pl.DataFrame:
    """Taipei Exchange open data: members of one TPEx index (no weights)."""
    j = http.get(TPEX + endpoint, headers=BROWSER).json()
    rows = [{"market": "tw", "index": TPEX_INDICES[endpoint], "symbol": f"{r['SecuritiesCompanyCode'].strip()}.TWO", "name": r.get("CompanyName"),
             "as_of": _roc(r.get("Date")) or date.today(), "source": "tpex", "source_url": TPEX + endpoint}
            for r in j if re.fullmatch(r"\d{4}", str(r.get("SecuritiesCompanyCode", "")).strip())]
    return _frame(rows)


def _roc(s) -> date | None:
    """Republic-of-China calendar 'YYYMMDD' (1151109 = 2026-11-09) -> date."""
    s = re.sub(r"\D", "", str(s))
    if len(s) < 7:
        return None
    try:
        return date(int(s[:-4]) + 1911, int(s[-4:-2]), int(s[-2:]))
    except ValueError:
        return None


# ------------------------------------------------------------------------------------------------- Korea
WISE_URL = "https://www.wiseindex.com/Index/GetIndexComponets?ceil_yn=0&dt={dt}&sec_cd={sec}"
WICS_SECTORS = {"G10": "Energy", "G15": "Materials", "G20": "Industrials", "G25": "Consumer Discretionary", "G30": "Consumer Staples",
                "G35": "Health Care", "G40": "Financials", "G45": "IT", "G50": "Communication Services", "G55": "Utilities"}


def wics(sector: str, day: date | None = None) -> pl.DataFrame:
    """WiseIndex / FnGuide WICS sector index: members with weight in the sector and the applied (float-adjusted) share count."""
    day = day or date.today()
    for back in range(0, 7):  # the API serves trading days only
        dt = (pd.Timestamp(day) - pd.Timedelta(days=back)).strftime("%Y%m%d")
        j = http.get(WISE_URL.format(dt=dt, sec=sector), headers={**BROWSER, "Referer": "https://www.wiseindex.com/Index/Index"}).json()
        if j.get("list"):
            break
    else:
        return _frame([])
    as_of = datetime.fromtimestamp(int(re.search(r"\d+", j["info"]["TRD_DT"]).group()) / 1000).date()
    rows = [{"market": "kr", "index": f"WICS_{sector}", "symbol": r["CMP_CD"] + ".KS", "name": r["CMP_KOR"], "as_of": as_of, "weight": r["WGT"] / 100.0 if r.get("WGT") is not None else None,
             "index_shares": float(r["APT_SHR_CNT"]) if r.get("APT_SHR_CNT") is not None else None, "source": "wiseindex",
             "source_url": WISE_URL.format(dt=dt, sec=sector)} for r in j["list"]]
    return _frame(rows)


# --------------------------------------------------------------------------------------------------- Europe
WIKI_SXXP = "https://en.wikipedia.org/wiki/STOXX_Europe_600"
_SXXP_SUFFIX = {"Frankfurt Stock Exchange": ".DE", "London Stock Exchange": ".L", "SIX Swiss Exchange": ".SW", "Nasdaq Stockholm": ".ST", "Borsa Italiana": ".MI",
                "Bolsa de Madrid": ".MC", "Nasdaq Copenhagen": ".CO", "Nasdaq Helsinki": ".HE", "Warsaw Stock Exchange": ".WA", "Euronext Athens": ".AT",
                "Wiener Börse": ".VI", "Oslo Børs": ".OL", "Euronext Oslo": ".OL"}
_EURONEXT = {"France": ".PA", "Netherlands": ".AS", "Belgium": ".BR", "Portugal": ".LS", "Ireland": ".IR", "Norway": ".OL", "Italy": ".MI"}


def stoxx600() -> pl.DataFrame:
    """STOXX Europe 600 members (Wikipedia list; STOXX's own files are not downloadable without a licence). Symbols are mapped to Yahoo tickers."""
    from . import wikipedia as wiki

    d = next(f for f in (wiki._flat(t) for t in wiki._tables(WIKI_SXXP)) if len(f) >= 500 and "main listing" in f.columns)
    rows = []
    for tk, nm, listing, country in zip(d["ticker"], d["company"], d["main listing"], d["country"]):
        suffix = _EURONEXT.get(str(country).strip()) if str(listing).strip() == "Euronext" else _SXXP_SUFFIX.get(str(listing).strip())
        t = re.sub(r"\s+", "-", re.sub(r"\[.*?\]", "", str(tk)).strip()).replace(".", "-")
        if suffix and t and t.lower() != "nan":
            rows.append({"market": "eu", "index": "SXXP", "symbol": t + suffix, "name": str(nm).strip(), "as_of": date.today(), "source": "wikipedia", "source_url": WIKI_SXXP})
    return _frame(rows)
