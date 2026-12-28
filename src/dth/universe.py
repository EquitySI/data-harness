"""Universes: which symbols each price table should contain. Static YAML (catalog/universes/*.yaml) + public constituent lists."""

from __future__ import annotations

from datetime import date

import polars as pl
import yaml

from .paths import CATALOG_DIR
from .refdata import yahoo_market

# local minor-unit quotes: Yahoo returns pence / cents / agorot for these exchanges
MARKET_CURRENCY = {
    "us": "USD", "jp": "JPY", "gb": "GBp", "de": "EUR", "fr": "EUR", "nl": "EUR", "es": "EUR", "it": "EUR", "be": "EUR", "at": "EUR", "ie": "EUR",
    "pt": "EUR", "fi": "EUR", "ch": "CHF", "se": "SEK", "dk": "DKK", "no": "NOK", "pl": "PLN", "hk": "HKD", "cn": "CNY", "kr": "KRW", "tw": "TWD",
    "in": "INR", "au": "AUD", "nz": "NZD", "ca": "CAD", "br": "BRL", "mx": "MXN", "sg": "SGD", "th": "THB", "id": "IDR", "my": "MYR", "il": "ILa",
    "za": "ZAc", "tr": "TRY", "sa": "SAR", "vn": "VND", "gr": "EUR", "hu": "HUF", "cz": "CZK", "ar": "ARS", "cl": "CLP", "co": "COP", "eg": "EGP",
}

# constituent lists enabled by default (current members; sp400/sp600 are opt-in because of size: `--only us_sp400`)
DEFAULT_LISTS = ["sp500", "ftse100", "dax", "cac40", "aex", "ibex35", "ftsemib", "smi", "omxs30", "hsi", "nifty50", "asx200", "tsx60",
                 "kospi200", "sti", "csi300", "bovespa", "eurostoxx50", "mdax", "sensex", "niftynext50", "set50", "lq45", "klci", "ta35", "obx",
                 "omxc25", "omxh25", "bel20", "iseq20", "nzx50", "cacnext20", "hscei"]
OPTIONAL_LISTS = ["sp400", "sp600"]


def load_yaml(name: str) -> dict:
    return yaml.safe_load((CATALOG_DIR / "universes" / f"{name}.yaml").read_text())


def equity_universe(lists: list[str] | None = None, log=print) -> tuple[pl.DataFrame, pl.DataFrame]:
    """-> (instruments-like frame [market, symbol, name, sector, source], membership frame [market, index, symbol])."""
    from .sources import wikipedia

    rows, mem = [], []
    for key in (lists or DEFAULT_LISTS):
        try:
            d = wikipedia.constituents(key)
        except Exception as e:
            log(f"    ! constituents {key}: {str(e)[:80]}")
            continue
        for r in d.iter_rows(named=True):
            mk = yahoo_market(r["symbol"]) if r["market"] in ("us", "eu") else r["market"]  # multi-country lists: the suffix decides
            rows.append({"market": mk, "symbol": r["symbol"], "name": r["name"], "sector": r["sector"], "source": "wikipedia"})
            mem.append({"market": mk, "index": r["index"], "symbol": r["symbol"]})
        log(f"    constituents {key}: {d.height}")
    for sym, (name, sector) in load_yaml("equity_extra")["items"].items():
        rows.append({"market": yahoo_market(sym), "symbol": sym, "name": name, "sector": sector, "source": "curated"})
    df = pl.DataFrame(rows, infer_schema_length=None).with_columns(pl.col("market").cast(pl.String))
    # curated rows win over wikipedia (names / sector set by hand), otherwise first wins
    df = df.sort(pl.col("source") == "curated", descending=True).unique(["market", "symbol"], keep="first")
    return df, pl.DataFrame(mem, infer_schema_length=None)


def yaml_items(name: str) -> pl.DataFrame:
    """Static universes -> frame with columns market, symbol, name, category, currency, asset_class (+ base/quote for fx)."""
    y = load_yaml(name)
    rows = []
    if name == "etf":
        for s, (n, c) in y["items"].items():
            rows.append({"asset_class": "etf", "market": y["market"], "symbol": s, "name": n, "category": c, "currency": y["currency"]})
    elif name == "index":
        for s, (n, m, ac, cur) in y["items"].items():
            rows.append({"asset_class": ac, "market": m, "symbol": s, "name": n, "country": m if m != "eu" else None, "currency": cur})
    elif name == "fx":
        for s, (b, q) in y["items"].items():
            rows.append({"asset_class": "fx", "market": "global", "symbol": s, "name": f"{b}/{q}", "base": b, "quote": q, "currency": q})
    elif name == "future":
        for s, (n, c, m, cur) in y["items"].items():
            rows.append({"asset_class": "future", "market": m, "symbol": s, "name": n, "category": c, "currency": cur})
    elif name == "crypto":
        for s, (n, c) in y["items"].items():
            rows.append({"asset_class": "crypto", "market": "crypto", "symbol": s, "name": n, "category": c, "currency": "USD",
                         "base": s.split("-")[0], "quote": "USD"})
    return pl.DataFrame(rows, infer_schema_length=None)


def today() -> date:
    return date.today()
