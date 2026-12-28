"""Index constituent lists from Wikipedia -> Yahoo tickers (current members only: survivorship-biased by nature)."""

from __future__ import annotations

import io
import re
import warnings

import pandas as pd
import polars as pl

from .http import get

warnings.filterwarnings("ignore")


def _tables(url: str) -> list[pd.DataFrame]:
    html = get(url).text
    return pd.read_html(io.StringIO(html))


def _flat(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = [str(c[-1]) for c in df.columns]
    df.columns = [re.sub(r"\[.*?\]", "", str(c)).strip().lower() for c in df.columns]
    return df


def _pick(url: str, must: str, min_rows: int = 8) -> pd.DataFrame:
    for t in _tables(url):
        f = _flat(t)
        if any(must in c for c in f.columns) and len(f) >= min_rows and not any("vte" in c for c in f.columns):
            return f
    raise LookupError(f"no table with column like '{must}' at {url}")


def _clean(x) -> str:
    return re.sub(r"\[.*?\]|\s+", "", str(x)).strip()


# name: (url, market, symbol_col, name_col, sector_col, transform(sym)->yahoo, index_code)
def _us(sym): return _clean(sym).replace(".", "-")
def _sfx(suffix, dash=True):
    def f(s):
        t = _clean(s)
        t = re.sub(r"^[A-Za-z]+:", "", t)  # 'SGX:C09' -> 'C09'
        t = re.sub(r"\.(DE|PA|AS|MC|MI|SW|ST|L|AX|TO|NS|SA|SI|HK|KS)$", "", t)  # page already carries the exchange suffix
        if dash:
            t = t.replace(".", "-")
        return t + suffix
    return f
def _hk(s):
    d = re.sub(r"\D", "", str(s))
    return d.zfill(4) + ".HK" if d else ""
def _kr(s):
    d = re.sub(r"\D", "", str(s))
    return d.zfill(6) + ".KS" if d else ""
def _cn(s):
    d = re.sub(r"\D", "", str(s)).zfill(6)
    return d + (".SS" if d.startswith(("6", "9")) else ".SZ")
def _sg(s): return _sfx(".SI")(s)
def _id(s):  # ticker already carries its Yahoo suffix (EURO STOXX 50, SENSEX)
    return _clean(s)
def _sp(suffix):  # tickers with a share-class letter after a space: 'MAERSK B' -> 'MAERSK-B.CO'
    def f(s):
        t = re.sub(r"^[A-Za-z ]+:", "", str(s).replace("\xa0", " ")).strip().replace(" ", "-").replace(".", "-")
        return t + suffix if t and t.lower() != "nan" else ""
    return f
def _my(s):
    d = re.sub(r"\D", "", str(s))
    return d.zfill(4) + ".KL" if d else ""


LISTS = {
    "sp500": ("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies", "us", "symbol", "security", "gics sector", _us, "SPX"),
    "sp400": ("https://en.wikipedia.org/wiki/List_of_S%26P_400_companies", "us", "symbol", "security", "gics sector", _us, "MID"),
    "sp600": ("https://en.wikipedia.org/wiki/List_of_S%26P_600_companies", "us", "symbol", "security", "gics sector", _us, "SML"),
    "ftse100": ("https://en.wikipedia.org/wiki/FTSE_100_Index", "gb", "ticker", "company", None, _sfx(".L"), "FTSE100"),
    "dax": ("https://en.wikipedia.org/wiki/DAX", "de", "ticker", "company", None, _sfx(".DE"), "DAX"),
    "cac40": ("https://en.wikipedia.org/wiki/CAC_40", "fr", "ticker", "company", "gics sub-industry", _sfx(".PA"), "CAC40"),
    "aex": ("https://en.wikipedia.org/wiki/AEX_index", "nl", "ticker", "company", None, _sfx(".AS"), "AEX"),
    "ibex35": ("https://en.wikipedia.org/wiki/IBEX_35", "es", "ticker", "company", None, _sfx(".MC"), "IBEX35"),
    "ftsemib": ("https://en.wikipedia.org/wiki/FTSE_MIB", "it", "ticker", "company", None, _sfx(".MI"), "FTSEMIB"),
    "smi": ("https://en.wikipedia.org/wiki/Swiss_Market_Index", "ch", "ticker", "name", None, _sfx(".SW"), "SMI"),
    "omxs30": ("https://en.wikipedia.org/wiki/OMX_Stockholm_30", "se", "ticker", "company", "gics sector", _sfx(".ST"), "OMXS30"),
    "hsi": ("https://en.wikipedia.org/wiki/Hang_Seng_Index", "hk", "ticker", "name", None, _hk, "HSI"),
    "nifty50": ("https://en.wikipedia.org/wiki/NIFTY_50", "in", "symbol", "company name", "sector", _sfx(".NS"), "NIFTY50"),
    "asx200": ("https://en.wikipedia.org/wiki/S%26P/ASX_200", "au", "code", "company", "sector", _sfx(".AX"), "ASX200"),
    "tsx60": ("https://en.wikipedia.org/wiki/S%26P/TSX_60", "ca", "symbol", "company", "sector", _sfx(".TO"), "TSX60"),
    "kospi200": ("https://en.wikipedia.org/wiki/KOSPI_200", "kr", "symbol", "company", "gics sector", _kr, "KOSPI200"),
    "sti": ("https://en.wikipedia.org/wiki/Straits_Times_Index", "sg", "stock symbol", "company", None, _sg, "STI"),
    "csi300": ("https://en.wikipedia.org/wiki/CSI_300_Index", "cn", "ticker", "company", "segment", _cn, "CSI300"),
    "eurostoxx50": ("https://en.wikipedia.org/wiki/EURO_STOXX_50", "eu", "ticker", "name", "sector", _id, "SX5E"),
    "mdax": ("https://en.wikipedia.org/wiki/MDAX", "de", "symbol", "name", "industry", _sfx(".DE"), "MDAX"),
    "sensex": ("https://en.wikipedia.org/wiki/BSE_SENSEX", "in", "symbol", "company", "industry", _id, "SENSEX"),
    "niftynext50": ("https://en.wikipedia.org/wiki/NIFTY_Next_50", "in", "symbol", "company name", "sector", _sfx(".NS"), "NIFTYNEXT50"),
    "set50": ("https://en.wikipedia.org/wiki/SET50_Index_and_SET100_Index", "th", "symbol", "securities name", "sector", _sfx(".BK"), "SET50"),
    "lq45": ("https://en.wikipedia.org/wiki/LQ45", "id", "ticker", "company", None, _sfx(".JK"), "LQ45"),
    "klci": ("https://en.wikipedia.org/wiki/FTSE_Bursa_Malaysia_KLCI", "my", "stock code", "constituent name", "sector", _my, "KLCI"),
    "ta35": ("https://en.wikipedia.org/wiki/TA-35_Index", "il", "ticker", "corporation", "industry", _sfx(".TA"), "TA35"),
    "obx": ("https://en.wikipedia.org/wiki/OBX_Index", "no", "ticker symbol", "company", "icb subsector", _sp(".OL"), "OBX"),
    "omxc25": ("https://en.wikipedia.org/wiki/OMX_Copenhagen_25", "dk", "ticker symbol", "company", "icb sector", _sp(".CO"), "OMXC25"),
    "omxh25": ("https://en.wikipedia.org/wiki/OMX_Helsinki_25", "fi", "ticker", "company", "gics sector", _id, "OMXH25"),
    "bel20": ("https://en.wikipedia.org/wiki/BEL_20", "be", "ticker symbol", "company", "icb sector", _sp(".BR"), "BEL20"),
    "iseq20": ("https://en.wikipedia.org/wiki/ISEQ_20", "ie", "mnem code", "company", None, _sp(".IR"), "ISEQ20"),
    "nzx50": ("https://en.wikipedia.org/wiki/S%26P/NZX_50_Index", "nz", "ticker symbol", "company", "sector", _sfx(".NZ"), "NZX50"),
    "cacnext20": ("https://en.wikipedia.org/wiki/CAC_Next_20", "fr", "ticker symbol", "company", "icb sector", _sp(".PA"), "CACNEXT20"),
    "hscei": ("https://en.wikipedia.org/wiki/Hang_Seng_China_Enterprises_Index", "hk", "ticker", "name", "industry", _hk, "HSCEI"),
    "bovespa": ("https://en.wikipedia.org/wiki/List_of_companies_listed_on_B3", "br", "ticker", "company", "industry", _sfx(".SA", False), "IBOV"),
}


def constituents(key: str) -> pl.DataFrame:
    """-> DataFrame[symbol (Yahoo), name, sector, market, index]. Raises if the page layout changed."""
    url, market, scol, ncol, seccol, tf, index = LISTS[key]
    df = _pick(url, scol)
    cols = list(df.columns)
    sc = next(c for c in cols if scol in c)
    nc = next((c for c in cols if ncol in c), None)
    sec = next((c for c in cols if seccol and seccol in c), None)
    out = pl.DataFrame({
        "symbol": [tf(x) for x in df[sc]],
        "name": [str(x).strip() for x in df[nc]] if nc else [None] * len(df),
        "sector": [str(x).strip() for x in df[sec]] if sec else [None] * len(df),
    }).filter(~pl.col("symbol").str.to_lowercase().str.starts_with("nan") & (pl.col("symbol").str.len_chars() >= 1))
    if key == "csi300" and "exchange" in cols:
        pass  # the numeric prefix already decides .SS/.SZ
    return out.with_columns(pl.lit(market).alias("market"), pl.lit(index).alias("index")).unique("symbol")
