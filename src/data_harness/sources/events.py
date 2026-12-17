"""Tier 1 point-in-time event sources:
- index_rebalance_events (VN HOSE/HNX/VSDC notices via free_float/index_membership + US S&P 500 component changes)
- delisting_events (US SEC Form 25/25-NSE, JP JPX delisted stocks, VN VNDirect delisted registry)
- insider_trades (US SEC EDGAR Form 4 XML filings)
- earnings_events (US SEC 8-K Item 2.02 + XBRL actuals, VN results announcements, CN/HK Eastmoney disclosures)
- macro_release_calendar (US BEA & BLS official schedules, EU Eurostat release calendar)
"""

from __future__ import annotations

import re
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

import polars as pl
from bs4 import BeautifulSoup

from .. import normalize as norm
from .. import store
from . import http, sec, vnd

EXTRACTOR_VERSION = "data-harness/0.1"
WEB_HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"}


# ---------------------------------------------------------------------------------------------- 1. index_rebalance_events
def index_rebalance_events_vn(log=print) -> pl.DataFrame:
    """Derive point-in-time VN index additions, deletions, and free-float/capping rebalance events from HOSE/HNX/VSDC notices."""
    if not store.partition_files("free_float"):
        return pl.DataFrame()
    ff = store.load("free_float", market="vn").sort(["index", "effective_date", "symbol"])
    rows: list[dict] = []
    for (idx_name,), grp in ff.group_by(["index"], maintain_order=True):
        dates = sorted(grp["effective_date"].unique().to_list())
        if len(dates) < 2:
            continue
        prev_map: dict[str, dict] = {}
        for pos, dt in enumerate(dates):
            cur_df = grp.filter(pl.col("effective_date") == dt)
            cur_map = {r["symbol"]: r for r in cur_df.iter_rows(named=True)}
            if pos == 0:
                prev_map = cur_map
                continue
            added = set(cur_map) - set(prev_map)
            removed = set(prev_map) - set(cur_map)
            common = set(cur_map) & set(prev_map)
            avail_dt = cur_df["available_at"].drop_nulls().min()
            for sym in sorted(added):
                r = cur_map[sym]
                rows.append({
                    "market": "vn", "index": idx_name, "symbol": sym, "effective_date": dt, "action": "ADD",
                    "available_at": r.get("available_at") or avail_dt, "free_float_factor": r.get("free_float_factor"),
                    "capping_factor": r.get("capping_factor"), "index_shares": r.get("index_shares"),
                    "reason": "Periodic index basket review addition", "source": "hnx_vsd_notices",
                    "source_url": r.get("source_url"), "extraction_method": "api", "extractor_version": EXTRACTOR_VERSION,
                })
            for sym in sorted(removed):
                old = prev_map[sym]
                rows.append({
                    "market": "vn", "index": idx_name, "symbol": sym, "effective_date": dt, "action": "REMOVE",
                    "available_at": avail_dt, "free_float_factor": old.get("free_float_factor"),
                    "capping_factor": old.get("capping_factor"), "index_shares": old.get("index_shares"),
                    "reason": "Periodic index basket review deletion", "source": "hnx_vsd_notices",
                    "source_url": old.get("source_url"), "extraction_method": "api", "extractor_version": EXTRACTOR_VERSION,
                })
            for sym in sorted(common):
                cur, old = cur_map[sym], prev_map[sym]
                changed = (
                    cur.get("free_float_factor") != old.get("free_float_factor")
                    or cur.get("capping_factor") != old.get("capping_factor")
                    or cur.get("index_shares") != old.get("index_shares")
                )
                if changed:
                    rows.append({
                        "market": "vn", "index": idx_name, "symbol": sym, "effective_date": dt, "action": "REBALANCE",
                        "available_at": cur.get("available_at") or avail_dt, "free_float_factor": cur.get("free_float_factor"),
                        "capping_factor": cur.get("capping_factor"), "index_shares": cur.get("index_shares"),
                        "reason": "Free-float / capping / index-shares rebalance", "source": "hnx_vsd_notices",
                        "source_url": cur.get("source_url"), "extraction_method": "api", "extractor_version": EXTRACTOR_VERSION,
                    })
            prev_map = cur_map
    log(f"    index_rebalance_events (vn): {len(rows):,} events")
    return pl.DataFrame(rows, infer_schema_length=None) if rows else pl.DataFrame()


def index_rebalance_events_sp500(log=print) -> pl.DataFrame:
    """Parse Wikipedia's S&P 500 historical component changes (`id='changes'`) and constituent `Date added` (`id='constituents'`)."""
    url = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
    r = http.get(url, timeout=30)
    norm.save_raw_artifact("wikipedia", r.content, "html")
    soup = BeautifulSoup(r.text, "html.parser")
    rows: list[dict] = []
    tbl = soup.find("table", {"id": "changes"})
    if tbl is not None:
        for tr in tbl.find_all("tr"):
            tds = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
            if len(tds) < 6:
                continue
            raw_dt, add_sym, _, rem_sym, _, reason = tds[:6]
            try:
                eff = norm.parse_date(re.sub(r"\[.*?\]", "", raw_dt).strip())
            except ValueError:
                continue
            if eff is None:
                continue
            clean_reason = re.sub(r"\[\d+\]", "", reason).strip() or None
            avail = datetime(eff.year, eff.month, eff.day)
            if add_sym.strip():
                rows.append({
                    "market": "us", "index": "SPX", "symbol": add_sym.strip().replace(".", "-").upper(),
                    "effective_date": eff, "action": "ADD", "available_at": avail,
                    "free_float_factor": None, "capping_factor": None, "index_shares": None,
                    "reason": clean_reason, "source": "wikipedia", "source_url": url,
                    "extraction_method": "html_parser", "extractor_version": EXTRACTOR_VERSION,
                })
            if rem_sym.strip():
                rows.append({
                    "market": "us", "index": "SPX", "symbol": rem_sym.strip().replace(".", "-").upper(),
                    "effective_date": eff, "action": "REMOVE", "available_at": avail,
                    "free_float_factor": None, "capping_factor": None, "index_shares": None,
                    "reason": clean_reason, "source": "wikipedia", "source_url": url,
                    "extraction_method": "html_parser", "extractor_version": EXTRACTOR_VERSION,
                })
    const_tbl = soup.find("table", {"id": "constituents"})
    if const_tbl is not None:
        for tr in const_tbl.find_all("tr"):
            tds = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
            if len(tds) < 6:
                continue
            sym = tds[0].strip().replace(".", "-").upper()
            raw_dt = re.sub(r"\[.*?\]", "", tds[5]).strip()
            if not sym or not raw_dt:
                continue
            try:
                eff = norm.parse_date(raw_dt)
            except ValueError:
                continue
            if eff is None:
                continue
            rows.append({
                "market": "us", "index": "SPX", "symbol": sym, "effective_date": eff, "action": "ADD",
                "available_at": datetime(eff.year, eff.month, eff.day),
                "free_float_factor": None, "capping_factor": None, "index_shares": None,
                "reason": "S&P 500 index constituent addition", "source": "wikipedia", "source_url": url,
                "extraction_method": "html_parser", "extractor_version": EXTRACTOR_VERSION,
            })
    log(f"    index_rebalance_events (us SPX): {len(rows):,} events")
    if not rows:
        return pl.DataFrame()
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "index", "symbol", "effective_date", "action"], keep="first")


def index_rebalance_events(log=print) -> pl.DataFrame:
    frames = [df for df in (index_rebalance_events_vn(log=log), index_rebalance_events_sp500(log=log)) if not df.is_empty()]
    return pl.concat(frames, how="diagonal_relaxed") if frames else pl.DataFrame()


# ---------------------------------------------------------------------------------------------- 2. delisting_events
def delisting_events_us(start_date: str = "2020-01-01", max_pages: int = 8, log=print) -> pl.DataFrame:
    """Fetch SEC EDGAR Form 25 / 25-NSE delisting filings via EFTS search API."""
    cik_to_sym: dict[int, str] = {}
    try:
        for sym, cik in sec.cik_map().items():
            cik_to_sym.setdefault(cik, sym)
    except Exception:
        pass
    rows: list[dict] = []
    end_dt = date.today().isoformat()
    for page in range(max_pages):
        offset = page * 100
        url = (
            f"https://efts.sec.gov/LATEST/search-index?forms=25,25-NSE"
            f"&dateRange=custom&startdt={start_date}&enddt={end_dt}&from={offset}&size=100"
        )
        try:
            r = http.get(url, headers=sec.SEC_HEADERS, timeout=30)
            j = r.json()
        except Exception as e:
            log(f"    ! sec form25 page {page}: {e}")
            break
        hits = j.get("hits", {}).get("hits", [])
        if not hits:
            break
        for h in hits:
            src = h.get("_source", {})
            adsh = src.get("adsh") or h.get("_id", "").split(":")[0]
            fdate_s = src.get("file_date")
            if not fdate_s:
                continue
            try:
                fdate = date.fromisoformat(fdate_s[:10])
            except ValueError:
                continue
            ciks = src.get("ciks") or []
            names = src.get("display_names") or []
            raw_name = names[0] if names else ""
            # extract ticker in parentheses e.g. "ACME CORP (ACME) (CIK 0001234567)"
            sym = None
            m_tick = re.search(r"\(([A-Z]{1,6}(?:-[A-Z])?)\)\s*\(CIK", raw_name)
            if m_tick:
                sym = m_tick.group(1)
            cik_int = None
            if ciks:
                try:
                    cik_int = int(ciks[0])
                except ValueError:
                    cik_int = None
            if not sym and cik_int and cik_int in cik_to_sym:
                sym = cik_to_sym[cik_int]
            if not sym and cik_int:
                sym = f"CIK{cik_int:010d}"
            if not sym:
                continue
            clean_name = re.sub(r"\s*\(CIK\s+\d+\)\s*$", "", raw_name).strip() or None
            form = src.get("form") or "25"
            doc_url = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{adsh.replace('-', '')}/" if (cik_int and adsh) else None
            rows.append({
                "market": "us", "symbol": sym, "effective_date": fdate,
                "available_at": datetime(fdate.year, fdate.month, fdate.day),
                "name": clean_name, "exchange": "NYSE/NASDAQ" if form == "25-NSE" else "US",
                "form": form, "filing_id": adsh or None,
                "reason": "Exchange-initiated delisting (Form 25-NSE)" if form == "25-NSE" else "Voluntary delisting (Form 25)",
                "source": "sec_edgar", "source_url": doc_url, "doc_hash": None,
                "extraction_method": "api", "extractor_version": EXTRACTOR_VERSION,
            })
        time.sleep(0.15)
    log(f"    delisting_events (us SEC Form 25): {len(rows):,} rows")
    if not rows:
        return pl.DataFrame()
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "symbol", "effective_date"], keep="first")


def delisting_events_jp(log=print) -> pl.DataFrame:
    """Parse JPX official delisted issues HTML table."""
    url = "https://www.jpx.co.jp/english/listing/stocks/delisted/index.html"
    r = http.get(url, headers=WEB_HEADERS, timeout=30)
    doc_hash, _ = norm.save_raw_artifact("jpx", r.content, "html")
    soup = BeautifulSoup(r.text, "html.parser")
    rows: list[dict] = []
    for tr in soup.select("table tr"):
        tds = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
        if len(tds) < 5:
            continue
        raw_dt, name, code, seg, reason = tds[:5]
        code = code.strip()
        if not re.fullmatch(r"[0-9A-Z]{4,5}", code):
            continue
        try:
            eff = norm.parse_date(raw_dt)
        except ValueError:
            continue
        if eff is None:
            continue
        rows.append({
            "market": "jp", "symbol": f"{code}.T", "effective_date": eff,
            "available_at": None, "name": name or None, "exchange": f"TSE {seg}".strip(),
            "form": "JPX_DELIST", "filing_id": f"JPX-{code}-{eff.isoformat()}",
            "reason": reason or None, "source": "jpx", "source_url": url, "doc_hash": doc_hash,
            "extraction_method": "html_parser", "extractor_version": EXTRACTOR_VERSION,
        })
    log(f"    delisting_events (jp JPX): {len(rows):,} rows")
    if not rows:
        return pl.DataFrame()
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "symbol", "effective_date"], keep="first")


def delisting_events_vn(log=print) -> pl.DataFrame:
    """Fetch official Vietnam delisted tickers with real delistedDate from VNDirect finfo API."""
    data = vnd._rows("stocks", "status:delisted~type:STOCK", 5000, log) or []
    rows: list[dict] = []
    for s in data:
        sym = (s.get("code") or "").strip()
        d_raw = s.get("delistedDate")
        if not sym or not d_raw:
            continue
        try:
            eff = norm.parse_date(d_raw)
        except ValueError:
            continue
        if eff is None:
            continue
        rows.append({
            "market": "vn", "symbol": sym, "effective_date": eff,
            "available_at": datetime(eff.year, eff.month, eff.day),
            "name": s.get("companyNameEng") or s.get("companyName"),
            "exchange": s.get("floor"), "form": "DELISTED", "filing_id": f"VND-{sym}-{eff.isoformat()}",
            "reason": "Delisted from Vietnam exchange", "source": "vndirect",
            "source_url": "https://api-finfo.vndirect.com.vn/v4/stocks?q=status:delisted~type:STOCK",
            "doc_hash": None, "extraction_method": "api", "extractor_version": EXTRACTOR_VERSION,
        })
    log(f"    delisting_events (vn VNDirect): {len(rows):,} rows")
    if not rows:
        return pl.DataFrame()
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "symbol", "effective_date"], keep="first")


def delisting_events(log=print) -> pl.DataFrame:
    frames = []
    for name, fn in (("us", delisting_events_us), ("jp", delisting_events_jp), ("vn", delisting_events_vn)):
        try:
            df = fn(log=log)
            if not df.is_empty():
                frames.append(df)
        except Exception as e:
            log(f"    ! delisting_events {name}: {e}")
    return pl.concat(frames, how="diagonal_relaxed") if frames else pl.DataFrame()


# ---------------------------------------------------------------------------------------------- 3. insider_trades
TOP_US_INSIDER_SYMS = [
    "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "JPM", "V", "MA",
    "UNH", "XOM", "JNJ", "PG", "HD", "COST", "ABBV", "CRM", "NFLX", "AMD",
    "ORCL", "BAC", "WMT", "KO", "PEP", "MRK", "ADBE", "CSCO", "TMO", "ACN",
    "DIS", "INTC", "QCOM", "TXN", "IBM", "GS", "MS", "CAT", "GE", "BA",
]

_FORM4_ACTION = {"P": "BUY", "S": "SELL", "A": "AWARD", "M": "EXERCISE", "F": "TAX_WITHHOLD", "G": "GIFT", "C": "CONVERSION", "D": "DISPOSITION"}


def _xml_text(node: ET.Element | None, path: str) -> str | None:
    if node is None:
        return None
    el = node.find(path)
    if el is None or el.text is None:
        return None
    t = el.text.strip()
    return t or None


def _parse_form4_xml(xml_bytes: bytes, *, symbol: str, cik: int, acc: str, available_at: datetime | None, url: str, doc_hash: str) -> list[dict]:
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return []
    issuer_sym = (_xml_text(root, ".//issuerTradingSymbol") or symbol).split(",")[0].strip().upper()
    if not issuer_sym or issuer_sym == "NONE":
        issuer_sym = symbol
    owner = root.find(".//reportingOwner")
    owner_name = _xml_text(owner, ".//rptOwnerName") or "Unknown"
    title = _xml_text(owner, ".//officerTitle")
    if not title:
        roles = []
        if _xml_text(owner, ".//isDirector") in ("1", "true"):
            roles.append("Director")
        if _xml_text(owner, ".//isTenPercentOwner") in ("1", "true"):
            roles.append("10% Owner")
        if _xml_text(owner, ".//isOfficer") in ("1", "true"):
            roles.append("Officer")
        title = ", ".join(roles) or None

    rows: list[dict] = []
    for idx, tx in enumerate(root.findall(".//nonDerivativeTransaction"), 1):
        tdate_s = _xml_text(tx, ".//transactionDate/value")
        tcode = (_xml_text(tx, ".//transactionCoding/transactionCode") or "").upper()
        shares_s = _xml_text(tx, ".//transactionAmounts/transactionShares/value")
        price_s = _xml_text(tx, ".//transactionAmounts/transactionPricePerShare/value")
        after_s = _xml_text(tx, ".//postTransactionAmounts/sharesOwnedFollowingTransaction/value")
        dir_s = _xml_text(tx, ".//ownershipNature/directOrIndirectOwnership/value")
        if not tcode or not shares_s:
            continue
        try:
            tdate = norm.parse_date(tdate_s) if tdate_s else None
        except ValueError:
            tdate = None
        try:
            shares = abs(norm.parse_accounting_number(shares_s) or 0.0)
        except ValueError:
            continue
        try:
            price = norm.parse_accounting_number(price_s) if price_s else None
        except ValueError:
            price = None
        try:
            after = norm.parse_accounting_number(after_s) if after_s else None
        except ValueError:
            after = None
        tx_val = (shares * price) if (price is not None and price >= 0) else None
        rows.append({
            "market": "us", "symbol": issuer_sym, "filing_id": acc, "line_id": f"ND{idx}",
            "date": tdate, "available_at": available_at, "cik": cik,
            "insider_name": owner_name, "insider_title": title, "transaction_code": tcode,
            "action": _FORM4_ACTION.get(tcode, "OTHER"), "number_of_shares": shares,
            "price": price, "transaction_value": tx_val, "currency": "USD",
            "shares_after": after, "is_direct": None if not dir_s else (dir_s.upper() == "D"),
            "source": "sec_edgar", "source_url": url, "doc_hash": doc_hash,
            "extraction_method": "api", "extractor_version": EXTRACTOR_VERSION,
        })
    return rows


def insider_trades_us(symbols: list[str] | None = None, per_company: int = 8, log=print) -> pl.DataFrame:
    """Fetch and parse real SEC EDGAR Form 4 XML filings for US issuers."""
    syms = symbols or TOP_US_INSIDER_SYMS
    ciks = sec.cik_map()
    targets = [(s, ciks[s]) for s in syms if s in ciks]
    rows: list[dict] = []

    def fetch_one(item: tuple[str, int]) -> list[dict]:
        sym, cik = item
        out: list[dict] = []
        try:
            sub = http.get_json(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", headers=sec.SEC_HEADERS, timeout=30)
        except Exception:
            return []
        rec = sub.get("filings", {}).get("recent", {})
        forms = rec.get("form", [])
        accs = rec.get("accessionNumber", [])
        docs = rec.get("primaryDocument", [])
        acpts = rec.get("acceptanceDateTime", [])
        got = 0
        for form, acc, doc, acpt in zip(forms, accs, docs, acpts):
            if form != "4" or not doc:
                continue
            # strip XSLT viewer prefix like "xslF345X05/form4.xml" -> "form4.xml"
            raw_doc = doc.split("/")[-1]
            if not raw_doc.lower().endswith(".xml"):
                continue
            url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{raw_doc}"
            try:
                r = http.get(url, headers=sec.SEC_HEADERS, timeout=20, retries=2)
                doc_hash, _ = norm.save_raw_artifact("sec_form4", r.content, "xml")
                avail = norm.parse_datetime_utc(acpt) if acpt else None
                parsed = _parse_form4_xml(r.content, symbol=sym, cik=cik, acc=acc, available_at=avail, url=url, doc_hash=doc_hash)
                if parsed:
                    out.extend(parsed)
                    got += 1
            except Exception:
                pass
            time.sleep(0.12)
            if got >= per_company:
                break
        return out

    with ThreadPoolExecutor(max_workers=4) as ex:
        for res in ex.map(fetch_one, targets):
            rows.extend(res)
    log(f"    insider_trades (us SEC Form 4): {len(rows):,} transactions across {len(targets)} issuers")
    if not rows:
        return pl.DataFrame()
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "symbol", "filing_id", "line_id"], keep="first")


# ---------------------------------------------------------------------------------------------- 4. earnings_events
def earnings_events_us(log=print) -> pl.DataFrame:
    """Pair SEC 8-K Item 2.02 (Results of Operations) acceptance timestamps with SEC XBRL quarterly EPS/revenue/net income."""
    if not store.partition_files("filings"):
        return pl.DataFrame()
    f8k = (
        store.scan("filings", market="us")
        .filter(pl.col("items").is_not_null() & pl.col("items").str.contains("2.02"))
        .select("symbol", "accession", "form", "report_date", "available_at", "url")
        .collect()
    )
    if f8k.is_empty():
        return pl.DataFrame()

    # Load XBRL quarterly actuals (Revenue, NetIncomeLoss, EarningsPerShareDiluted) from fundamental_facts
    facts_map: dict[tuple[str, date], dict] = {}
    if store.partition_files("fundamental_facts"):
        ff = (
            store.scan("fundamental_facts", market="us")
            .filter(
                pl.col("symbol").is_in(f8k["symbol"].unique().to_list())
                & pl.col("concept").is_in([
                    "Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet",
                    "NetIncomeLoss", "EarningsPerShareDiluted", "EarningsPerShareBasic",
                ])
                & pl.col("fiscal_period").is_in(["Q1", "Q2", "Q3", "Q4", "FY"])
            )
            .select("symbol", "concept", "period_start", "period_end", "fiscal_year", "fiscal_period", "value", "currency", "available_at")
            .collect()
        )
        # Prefer single-quarter (~90d) duration for Q1-Q3 and FY for annual
        for r in ff.sort("available_at").iter_rows(named=True):
            ps, pe = r["period_start"], r["period_end"]
            if ps and pe and (pe - ps).days > 110 and r["fiscal_period"] != "FY":
                continue
            slot = facts_map.setdefault((r["symbol"], pe), {"fiscal_year": r["fiscal_year"], "fiscal_period": r["fiscal_period"], "currency": r["currency"]})
            c = r["concept"]
            if c in ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet") and "revenue_actual" not in slot:
                slot["revenue_actual"] = r["value"]
            elif c == "NetIncomeLoss" and "net_income_actual" not in slot:
                slot["net_income_actual"] = r["value"]
            elif c in ("EarningsPerShareDiluted", "EarningsPerShareBasic") and "eps_actual" not in slot:
                slot["eps_actual"] = r["value"]

    # Index available period_ends per symbol for clean matching (latest period_end in [available_date - 120d, available_date])
    by_sym: dict[str, list[date]] = {}
    for sym, pe in facts_map:
        by_sym.setdefault(sym, []).append(pe)
    for v in by_sym.values():
        v.sort()

    rows: list[dict] = []
    for r in f8k.iter_rows(named=True):
        avail = r["available_at"]
        if avail is None:
            continue
        ad = avail.date()
        sym = r["symbol"]
        # match most recent quarter end within [ad - 120d, ad]
        cands = [d for d in by_sym.get(sym, []) if ad - timedelta(days=120) <= d <= ad]
        pe = cands[-1] if cands else (r["report_date"] if (r["report_date"] and r["report_date"] <= ad) else ad)
        info = facts_map.get((sym, pe), {})
        rows.append({
            "market": "us", "symbol": sym, "period_end": pe, "available_at": avail,
            "fiscal_year": info.get("fiscal_year"), "fiscal_period": info.get("fiscal_period"),
            "eps_actual": info.get("eps_actual"), "revenue_actual": info.get("revenue_actual"),
            "net_income_actual": info.get("net_income_actual"), "currency": info.get("currency") or "USD",
            "form": r["form"], "accession": r["accession"], "source": "sec_edgar",
            "source_url": r["url"], "extraction_method": "api", "extractor_version": EXTRACTOR_VERSION,
        })
    log(f"    earnings_events (us SEC 8-K 2.02): {len(rows):,} events")
    if not rows:
        return pl.DataFrame()
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "symbol", "period_end", "available_at"], keep="first")


def earnings_events_vn(log=print) -> pl.DataFrame:
    """Extract Vietnam earnings announcement events from existing VN results announcements."""
    if not store.partition_files("fundamental_facts"):
        return pl.DataFrame()
    vn = (
        store.scan("fundamental_facts", market="vn")
        .filter((pl.col("basis") == "results_announcement") & pl.col("available_at").is_not_null())
        .select("symbol", "period_end", "available_at", "fiscal_year", "fiscal_period", "concept", "value", "currency")
        .collect()
    )
    if vn.is_empty():
        return pl.DataFrame()
    grouped = (
        vn.group_by(["symbol", "period_end", "available_at"])
        .agg(
            pl.col("fiscal_year").drop_nulls().first().alias("fiscal_year"),
            pl.col("fiscal_period").drop_nulls().first().alias("fiscal_period"),
            pl.col("currency").drop_nulls().first().alias("currency"),
        )
        .filter(pl.col("available_at").dt.date() >= pl.col("period_end"))
        .with_columns(
            pl.lit("vn").alias("market"),
            pl.lit(None, dtype=pl.Float64).alias("eps_actual"),
            pl.lit(None, dtype=pl.Float64).alias("revenue_actual"),
            pl.lit(None, dtype=pl.Float64).alias("net_income_actual"),
            pl.lit("RESULTS").alias("form"),
            pl.lit(None, dtype=pl.String).alias("accession"),
            pl.lit("vietstock_snapshot").alias("source"),
            pl.lit(None, dtype=pl.String).alias("source_url"),
            pl.lit("api").alias("extraction_method"),
            pl.lit(EXTRACTOR_VERSION).alias("extractor_version"),
        )
    )
    log(f"    earnings_events (vn): {grouped.height:,} events")
    return grouped


def earnings_events_eastmoney(log=print) -> pl.DataFrame:
    """Fetch China A-share earnings release disclosures with official NOTICE/UPDATE_DATE from Eastmoney."""
    # Sample top liquid CSI 300 A-shares
    cn_syms = [
        "600519", "601318", "600036", "601166", "600900", "601398", "600030", "601899",
        "600276", "603259", "600887", "601288", "600809", "601012", "600309", "601088",
        "000858", "000333", "002594", "300750", "000001", "002415", "300059", "000568",
    ]
    rows: list[dict] = []
    for code in cn_syms:
        suffix = ".SS" if code.startswith(("6", "9")) else ".SZ"
        url = (
            "https://datacenter-web.eastmoney.com/api/data/v1/get"
            f'?reportName=RPT_LICO_FN_CPD&columns=ALL&filter=(SECURITY_CODE="{code}")&pageSize=16&sortColumns=REPORTDATE&sortTypes=-1'
        )
        try:
            j = http.get_json(url, headers=WEB_HEADERS, timeout=20, retries=2)
            items = (j.get("result") or {}).get("data") or []
        except Exception:
            continue
        for it in items:
            rd = it.get("REPORTDATE")
            ud = it.get("UPDATE_DATE") or it.get("NOTICE_DATE")
            if not rd or not ud:
                continue
            try:
                pe = norm.parse_date(rd)
                avail = norm.parse_datetime_utc(ud, market="cn")
            except ValueError:
                continue
            if pe is None or avail is None or avail.date() < pe or avail.date() > date.today():
                continue
            fp = {3: "Q1", 6: "H1", 9: "Q3", 12: "FY"}.get(pe.month, "Q4")
            rows.append({
                "market": "cn", "symbol": f"{code}{suffix}", "period_end": pe, "available_at": avail,
                "fiscal_year": pe.year, "fiscal_period": fp,
                "eps_actual": norm.parse_accounting_number(it.get("BASIC_EPS")),
                "revenue_actual": norm.parse_accounting_number(it.get("TOTAL_OPERATE_INCOME")),
                "net_income_actual": norm.parse_accounting_number(it.get("PARENT_NETPROFIT")),
                "currency": "CNY", "form": "A_SHARE_REPORT", "accession": None,
                "source": "eastmoney", "source_url": url,
                "extraction_method": "api", "extractor_version": EXTRACTOR_VERSION,
            })
        time.sleep(0.1)
    log(f"    earnings_events (cn Eastmoney): {len(rows):,} events")
    if not rows:
        return pl.DataFrame()
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "symbol", "period_end", "available_at"], keep="first")


def _tdnet_period(title: str) -> tuple[date, int, str] | None:
    """Fiscal period of a TDnet 決算短信 title, e.g. `2027年4月期 第2四半期決算短信` -> (2026-10-31, 2027, 'Q2')."""
    import unicodedata

    s = unicodedata.normalize("NFKC", title)
    m = re.search(r"(20\d{2})年\s*(\d{1,2})月期", s)
    if not m:
        return None
    fy, mo = int(m.group(1)), int(m.group(2))
    if not 1 <= mo <= 12:
        return None
    q = re.search(r"第\s*([123])\s*四半期", s)
    interim = q is None and "中間" in s
    back = (12 - 3 * int(q.group(1))) if q else (6 if interim else 0)
    total = fy * 12 + (mo - 1) - back
    y, m0 = divmod(total, 12)
    nxt = date(y + (m0 == 11), (m0 + 1) % 12 + 1, 1)
    return nxt - timedelta(days=1), fy, (f"Q{q.group(1)}" if q else "H1" if interim else "FY")


def parse_tdnet_list(html: str, day: date, url: str) -> list[dict]:
    """Earnings releases (決算短信) from one TDnet daily disclosure page; time is JST -> UTC. Corrections (訂正) are skipped."""
    rows: list[dict] = []
    for tr in BeautifulSoup(html, "html.parser").select("tr"):
        tm, code, name, title = (tr.select_one(f"td.{c}") for c in ("kjTime", "kjCode", "kjName", "kjTitle"))
        if not (tm and code and title):
            continue
        ttl = title.get_text(" ", strip=True)
        if "決算短信" not in ttl or "訂正" in ttl:
            continue
        per = _tdnet_period(ttl)
        sym = code.get_text(strip=True)[:4]
        if per is None or not re.fullmatch(r"[0-9][0-9A-Z]{3}", sym):
            continue
        avail = norm.parse_datetime_utc(f"{day.isoformat()} {tm.get_text(strip=True)}:00", tz="Asia/Tokyo")
        a = title.find("a")
        rows.append({
            "market": "jp", "symbol": f"{sym}.T", "period_end": per[0], "available_at": avail, "fiscal_year": per[1], "fiscal_period": per[2],
            "eps_actual": None, "revenue_actual": None, "net_income_actual": None, "currency": "JPY", "form": "TDNET_KESSAN_TANSHIN",
            "accession": None, "source": "tdnet", "source_url": url.rsplit("/", 1)[0] + "/" + a["href"] if a and a.get("href") else url,
            "extraction_method": "html_parser", "extractor_version": EXTRACTOR_VERSION,
        })
    return rows


def earnings_events_jp(days: int = 31, log=print) -> pl.DataFrame:
    """Japan earnings release timestamps from the TSE TDnet daily lists (the last ~30 days stay online)."""
    rows: list[dict] = []
    today = date.today()
    for back in range(days):
        day = today - timedelta(days=back)
        if day.weekday() >= 5:
            continue
        for page in range(1, 30):
            url = f"https://www.release.tdnet.info/inbs/I_list_{page:03d}_{day:%Y%m%d}.html"
            try:
                r = http.get(url, headers=WEB_HEADERS, timeout=30, retries=2)
            except Exception:
                break
            if page == 1:
                norm.save_raw_artifact("tdnet", r.content, "html")
            rows += parse_tdnet_list(r.content.decode("utf-8", errors="replace"), day, url)
            time.sleep(0.1)
    log(f"    earnings_events (jp TDnet): {len(rows):,} events")
    if not rows:
        return pl.DataFrame()
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "symbol", "period_end", "available_at"], keep="first")


def earnings_events(log=print) -> pl.DataFrame:
    frames = [df for df in (earnings_events_us(log=log), earnings_events_vn(log=log), earnings_events_eastmoney(log=log), earnings_events_jp(log=log)) if not df.is_empty()]
    return pl.concat(frames, how="diagonal_relaxed") if frames else pl.DataFrame()


# ---------------------------------------------------------------------------------------------- 5. macro_release_calendar
_MONTH_MAP = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
}


def _infer_period_end_from_title(title: str, release_date: date) -> date:
    low = title.lower()
    # e.g. "3rd Quarter 2025", "Q3 2025"
    m_q = re.search(r"(?:(1st|2nd|3rd|4th)\s+quarter|q([1-4]))\s+(\d{4})", low)
    if m_q:
        q = {"1st": 1, "2nd": 2, "3rd": 3, "4th": 4}.get(m_q.group(1), int(m_q.group(2) or 4))
        yr = int(m_q.group(3))
        end_m = q * 3
        return date(yr + (end_m == 12), end_m % 12 + 1, 1) - timedelta(days=1)
    # e.g. "October 2025"
    m_m = re.search(r"\b(january|february|march|april|may|june|july|august|september|october|november|december)\s+(\d{4})\b", low)
    if m_m:
        mo, yr = _MONTH_MAP[m_m.group(1)], int(m_m.group(2))
        return date(yr + (mo == 12), mo % 12 + 1, 1) - timedelta(days=1)
    # e.g. "Annual 2025" or "2025"
    m_y = re.search(r"\b(20\d{2})\b", low)
    if m_y:
        yr = int(m_y.group(1))
        if yr <= release_date.year:
            return date(yr, 12, 31) if yr < release_date.year else (date(release_date.year, release_date.month, 1) - timedelta(days=1))
    # fallback: end of month preceding release_date
    return date(release_date.year, release_date.month, 1) - timedelta(days=1)


def _bea_series_id(title: str) -> tuple[str, str]:
    low = title.lower()
    vintage = "initial"
    if "second estimate" in low:
        vintage = "second"
    elif "third estimate" in low:
        vintage = "third"
    elif "revised" in low or "update" in low:
        vintage = "revised"
    if "gross domestic product" in low or "gdp" in low:
        return "us.growth.gdp_bea", vintage
    if "personal income" in low or "pce" in low:
        return "us.inflation.pce_bea", vintage
    if "international trade" in low:
        return "us.trade.goods_services_bea", vintage
    if "international transactions" in low:
        return "us.trade.current_account_bea", vintage
    if "international investment" in low:
        return "us.trade.iip_bea", vintage
    slug = re.sub(r"[^a-z0-9]+", "_", low)[:36].strip("_")
    return f"us.other.{slug}_bea", vintage


def macro_release_calendar_bea(log=print) -> pl.DataFrame:
    """Parse official BEA release schedule HTML (`bea.gov/news/schedule/full`), keeping realized releases <= today."""
    url = "https://www.bea.gov/news/schedule/full"
    r = http.get(url, headers=WEB_HEADERS, timeout=30)
    doc_hash, _ = norm.save_raw_artifact("bea", r.content, "html")
    soup = BeautifulSoup(r.text, "html.parser")
    rows: list[dict] = []
    cur_year: int | None = None
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    for tr in soup.select("table tr"):
        cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
        if not cells:
            continue
        m_yr = re.search(r"Year\s+(20\d{2})", cells[0])
        if m_yr:
            cur_year = int(m_yr.group(1))
            continue
        if len(cells) < 3 or cur_year is None:
            continue
        dt_cell, _, rel_name = cells[0], cells[1], cells[2]
        if not rel_name:
            continue
        # e.g. "January 8 8:30 AM" or "January 88:30 AM"
        m = re.match(r"([A-Za-z]+)\s+(\d{1,2})\s*(\d{1,2}:\d{2}\s*[AP]M)?", dt_cell)
        if not m or m.group(1).lower() not in _MONTH_MAP:
            continue
        mo, dy = _MONTH_MAP[m.group(1).lower()], int(m.group(2))
        tm_s = (m.group(3) or "8:30 AM").strip()
        try:
            avail = norm.parse_datetime_utc(f"{mo:02d}/{dy:02d}/{cur_year} {tm_s}", tz="America/New_York")
        except ValueError:
            continue
        if avail is None or avail > now_utc:
            continue
        sid, vintage = _bea_series_id(rel_name)
        pe = _infer_period_end_from_title(rel_name, avail.date())
        rows.append({
            "market": "us", "series_id": sid, "period_end": pe, "available_at": avail,
            "release_name": rel_name, "agency": "BEA", "vintage": vintage,
            "value": None, "unit": None, "source": "bea", "source_url": url,
            "doc_hash": doc_hash, "extraction_method": "html_parser", "extractor_version": EXTRACTOR_VERSION,
        })
    log(f"    macro_release_calendar (us BEA): {len(rows):,} releases")
    if not rows:
        return pl.DataFrame()
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "series_id", "period_end", "available_at"], keep="first")


def macro_release_calendar_bls(log=print) -> pl.DataFrame:
    """Parse official BLS release schedules (CPI, Employment Situation, PPI) using polite research UA."""
    pages = [
        ("us.inflation.cpi_bls", "Consumer Price Index", "https://www.bls.gov/schedule/news_release/cpi.htm"),
        ("us.labor.empsit_bls", "Employment Situation", "https://www.bls.gov/schedule/news_release/empsit.htm"),
        ("us.inflation.ppi_bls", "Producer Price Index", "https://www.bls.gov/schedule/news_release/ppi.htm"),
    ]
    rows: list[dict] = []
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    for sid, label, url in pages:
        try:
            r = http.get(url, headers={"User-Agent": "data-harness/0.1 (research@data-harness.invalid)"}, timeout=20)
            if "Access Denied" in r.text:
                continue
            doc_hash, _ = norm.save_raw_artifact("bls", r.content, "html")
        except Exception:
            continue
        soup = BeautifulSoup(r.text, "html.parser")
        for tr in soup.select("table tr"):
            tds = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
            if len(tds) < 3:
                continue
            ref_m, rel_d, rel_t = tds[0], tds[1], tds[2]
            try:
                rd = norm.parse_date(rel_d)
            except ValueError:
                continue
            if rd is None:
                continue
            tm_clean = rel_t.replace("a.m.", "AM").replace("p.m.", "PM").replace("EST", "").replace("EDT", "").strip() or "08:30 AM"
            try:
                avail = norm.parse_datetime_utc(f"{rd.month:02d}/{rd.day:02d}/{rd.year} {tm_clean}", tz="America/New_York")
            except ValueError:
                avail = norm.parse_datetime_utc(f"{rd.isoformat()} 08:30:00", tz="America/New_York")
            if avail is None or avail > now_utc:
                continue
            pe = _infer_period_end_from_title(ref_m, rd)
            rows.append({
                "market": "us", "series_id": sid, "period_end": pe, "available_at": avail,
                "release_name": f"{label} ({ref_m})", "agency": "BLS", "vintage": "initial",
                "value": None, "unit": None, "source": "bls", "source_url": url,
                "doc_hash": doc_hash, "extraction_method": "html_parser", "extractor_version": EXTRACTOR_VERSION,
            })
    log(f"    macro_release_calendar (us BLS): {len(rows):,} releases")
    if not rows:
        return pl.DataFrame()
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "series_id", "period_end", "available_at"], keep="first")


EUROSTAT_CALENDAR = "https://ec.europa.eu/eurostat/o/calendars/eventsJson"
_EUROSTAT_ALIASES = {"long term gvt bond yield": "long term government bond yield",
                     "long-term government bond yield": "long term government bond yield",
                     "economic sentiment indicator & business climate indicator":
                         "economic sentiment indicator & business and consumer survey results"}


def eurostat_period_end(period: str | None) -> date | None:
    """'November 2026' -> 2026-11-30, 'Q3/2026' -> 2026-09-30, '2025' -> 2025-12-31, anything else -> None."""
    p = re.sub(r"\s+", " ", (period or "").strip())
    m = re.fullmatch(r"([A-Za-z]+) (\d{4})", p)
    if m:
        try:
            d = norm.parse_date(f"1 {m.group(1)} {m.group(2)}")
        except ValueError:  # the calendar has typos ('Febuary'): such rows are skipped, not guessed
            return None
        if d:
            nxt = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
            return nxt - timedelta(days=1)
    m = re.fullmatch(r"Q([1-4])/(\d{4})", p)
    if m:
        q, y = int(m.group(1)), int(m.group(2))
        return date(y + (q == 4), (q * 3) % 12 + 1, 1) - timedelta(days=1)
    m = re.fullmatch(r"(\d{4})", p)
    if m:
        return date(int(m.group(1)), 12, 31)
    return None


def parse_eurostat_events(events: list[dict], url: str, doc_hash: str | None, now_utc: datetime) -> list[dict]:
    rows = []
    for ev in events:
        if not ev.get("euroind") or not ev.get("start") or not ev.get("title"):
            continue
        avail = norm.parse_datetime_utc(ev["start"].replace("Z", "+00:00"))
        pe = eurostat_period_end(ev.get("period"))
        if avail is None or pe is None or avail > now_utc:
            continue
        title = re.sub(r"\s+", " ", ev["title"]).strip()
        key = _EUROSTAT_ALIASES.get(title.lower(), title.lower())
        slug = re.sub(r"[^a-z0-9]+", "_", key).strip("_")
        rows.append({
            "market": "eu", "series_id": f"eu.eurostat.{slug}", "period_end": pe, "available_at": avail,
            "release_name": title, "agency": "Eurostat",
            "vintage": "flash" if "flash" in key else ("preliminary" if ev.get("preliminary") else "initial"),
            "value": None, "unit": None, "source": "eurostat", "source_url": url, "doc_hash": doc_hash,
            "extraction_method": "api", "extractor_version": EXTRACTOR_VERSION,
        })
    return rows


def macro_release_calendar_eurostat(start_year: int = 2025, log=print) -> pl.DataFrame:
    """Eurostat Euro-indicators release calendar: the JSON feed behind the (client-rendered) release-calendar page.

    One request per year; every release already published (start <= now) with its exact UTC release time.
    The feed keeps the calendar from 2025 on (earlier years answer an empty list).
    """
    rows: list[dict] = []
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    for year in range(start_year, now_utc.year + 1):
        params = {"start": f"{year}-01-01T00:00:00+01:00", "end": f"{year + 1}-01-01T00:00:00+01:00", "theme": "",
                  "category": "", "keywords": "", "isEuroindicator": "true", "authorInclude": "", "authorExclude": ""}
        try:
            r = http.get(EUROSTAT_CALENDAR, params=params, headers={**WEB_HEADERS, "Accept": "application/json"},
                         timeout=60, retries=6)
            events = r.json()
            doc_hash, _ = norm.save_raw_artifact("eurostat", r.content, "json")
        except Exception as e:  # noqa: BLE001 - one year failing must not drop the others
            log(f"    ! eurostat calendar {year}: {e}")
            continue
        rows.extend(parse_eurostat_events(events, r.url, doc_hash, now_utc))
        time.sleep(15)  # the feed answers HTTP 429 to quick successive requests
    log(f"    macro_release_calendar (eu Eurostat): {len(rows):,} releases")
    if not rows:
        return pl.DataFrame()
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "series_id", "period_end", "available_at"], keep="first")


def macro_release_calendar(log=print) -> pl.DataFrame:
    frames = []
    for name, fn in (("bea", macro_release_calendar_bea), ("bls", macro_release_calendar_bls), ("eurostat", macro_release_calendar_eurostat)):
        try:
            df = fn(log=log)
            if not df.is_empty():
                frames.append(df)
        except Exception as e:
            log(f"    ! macro_release_calendar {name}: {e}")
    return pl.concat(frames, how="diagonal_relaxed") if frames else pl.DataFrame()
