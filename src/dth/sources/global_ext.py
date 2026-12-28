"""Tier 2 global extensions to existing tables:
- fundamental_facts (+ fundamental_concepts): CN & HK (Eastmoney with NOTICE/UPDATE_DATE), JP/GB/DE (Yahoo Finance statements)
- yield_curve_1d: JP (MoF JGB 1Y-40Y), EU (ECB AAA sovereign), GB (Bank of England IADB gilts), CA (Bank of Canada Valet)
- central_bank_comms: EU (ECB speeches CSV + press RSS), GB (BoE news/speeches RSS), JP (BoJ What's New RSS)
- policy_rate_decisions: EU (ECB), GB (BoE), JP (BoJ), CN (PBoC), VN (SBV) from official BIS bulk policy rate data
"""

from __future__ import annotations

import csv
import io
import re
import time
import xml.etree.ElementTree as ET
import zipfile
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlparse

import polars as pl
import yfinance as yf
from bs4 import BeautifulSoup

from .. import normalize as norm
from . import http

WEB_HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"}

# ---------------------------------------------------------------------------------------------- 9. fundamental_facts (CN/HK/JP/GB/DE)
CN_CODES = [
    "600519", "601318", "600036", "601166", "600900", "601398", "600030", "601899", "600276", "603259",
    "600887", "601288", "600809", "601012", "600309", "601088", "601988", "601628", "600000", "601668",
    "000858", "000333", "002594", "300750", "000001", "002415", "300059", "000568", "002352", "000651",
]

HK_CODES = [
    "00700", "09988", "03690", "01299", "00941", "00005", "00939", "01398", "03988", "02318",
    "01810", "09618", "09999", "01211", "00388", "00001", "00002", "00016", "00027", "00883",
    "00857", "00386", "02628", "00669", "02020", "01093", "02269", "09888", "00011", "00066",
]

GLOBAL_YF_SYMS: dict[str, tuple[str, list[str]]] = {
    "jp": ("JPY", [
        "7203.T", "6758.T", "8306.T", "6861.T", "9983.T", "9984.T", "8035.T", "6501.T", "9432.T", "8058.T",
        "8316.T", "4063.T", "8001.T", "7974.T", "6098.T", "4502.T", "8766.T", "9433.T", "6367.T", "7267.T",
    ]),
    "gb": ("GBP", [
        "AZN.L", "SHEL.L", "HSBA.L", "ULVR.L", "BP.L", "RIO.L", "GSK.L", "REL.L", "DGE.L", "BATS.L",
        "LSEG.L", "NG.L", "BARC.L", "LLOY.L", "GLEN.L", "BA.L", "CPG.L", "EXPN.L", "PRU.L", "VOD.L",
    ]),
    "de": ("EUR", [
        "SAP.DE", "SIE.DE", "ALV.DE", "DTE.DE", "AIR.DE", "MUV2.DE", "MBG.DE", "BMW.DE", "BAS.DE", "BAYN.DE",
        "DHL.DE", "IFX.DE", "ADS.DE", "DB1.DE", "RWE.DE", "VOW3.DE", "DBK.DE", "HEN3.DE", "MRK.DE", "EOAN.DE",
    ]),
}

EM_CN_CONCEPTS = [
    ("TOTAL_OPERATE_INCOME", "revenue", "income", "Total operating revenue (CN)"),
    ("PARENT_NETPROFIT", "net_income", "income", "Net profit attributable to parent (CN)"),
    ("BASIC_EPS", "eps_basic", "income", "Basic earnings per share (CN)"),
    ("BPS", "book_value_per_share", "balance_sheet", "Book value per share (CN)"),
    ("MGJYXJJE", "cfo_per_share", "cash_flow", "Operating cash flow per share (CN)"),
]

EM_HK_CONCEPTS = [
    ("OPERATE_INCOME", "revenue", "income", "Operating revenue (HK)"),
    ("HOLDER_PROFIT", "net_income", "income", "Profit attributable to shareholders (HK)"),
    ("BASIC_EPS", "eps_basic", "income", "Basic earnings per share (HK)"),
    ("DILUTED_EPS", "eps_diluted", "income", "Diluted earnings per share (HK)"),
    ("BPS", "book_value_per_share", "balance_sheet", "Book value per share (HK)"),
]

YF_CONCEPTS = {
    "Total Revenue": ("revenue", "income"),
    "Cost Of Revenue": ("cost_of_revenue", "income"),
    "Gross Profit": ("gross_profit", "income"),
    "Operating Income": ("operating_income", "income"),
    "Net Income": ("net_income", "income"),
    "Basic EPS": ("eps_basic", "income"),
    "Diluted EPS": ("eps_diluted", "income"),
    "Total Assets": ("total_assets", "balance_sheet"),
    "Current Assets": ("current_assets", "balance_sheet"),
    "Cash And Cash Equivalents": ("cash", "balance_sheet"),
    "Total Liabilities Net Minority Interest": ("total_liabilities", "balance_sheet"),
    "Current Liabilities": ("current_liabilities", "balance_sheet"),
    "Long Term Debt": ("long_term_debt", "balance_sheet"),
    "Stockholders Equity": ("equity", "balance_sheet"),
    "Ordinary Shares Number": ("shares_outstanding", "balance_sheet"),
    "Operating Cash Flow": ("cfo", "cash_flow"),
    "Investing Cash Flow": ("cfi", "cash_flow"),
    "Financing Cash Flow": ("cff", "cash_flow"),
    "Capital Expenditure": ("capex", "cash_flow"),
    "Free Cash Flow": ("free_cashflow", "cash_flow"),
}


def global_concept_table() -> pl.DataFrame:
    rows = []
    for c, sc, st, nm in EM_CN_CONCEPTS:
        rows.append({"market": "cn", "concept": c, "statement": st, "category": None, "name_en": nm, "name_local": None, "display_level": None, "standard_concept": sc})
    for c, sc, st, nm in EM_HK_CONCEPTS:
        rows.append({"market": "hk", "concept": c, "statement": st, "category": None, "name_en": nm, "name_local": None, "display_level": None, "standard_concept": sc})
    for mkt in ("jp", "gb", "de"):
        for c, (sc, st) in YF_CONCEPTS.items():
            rows.append({"market": mkt, "concept": c, "statement": st, "category": None, "name_en": c, "name_local": None, "display_level": None, "standard_concept": sc})
    return pl.DataFrame(rows, infer_schema_length=None)


def fundamentals_eastmoney_cn_hk(log=print) -> pl.DataFrame:
    """Fetch China A-share & Hong Kong financial statement facts from Eastmoney with official UPDATE_DATE."""
    rows: list[dict] = []
    today = date.today()
    for code in CN_CODES:
        suffix = ".SS" if code.startswith(("6", "9")) else ".SZ"
        url = f'https://datacenter-web.eastmoney.com/api/data/v1/get?reportName=RPT_LICO_FN_CPD&columns=ALL&filter=(SECURITY_CODE="{code}")&pageSize=20&sortColumns=REPORTDATE&sortTypes=-1'
        try:
            items = (http.get_json(url, headers=WEB_HEADERS, timeout=20, retries=2).get("result") or {}).get("data") or []
        except Exception:
            continue
        for it in items:
            try:
                pe = norm.parse_date(it.get("REPORTDATE"))
            except ValueError:
                continue
            if pe is None or pe > today:
                continue
            ud = it.get("UPDATE_DATE") or it.get("NOTICE_DATE")
            avail = None
            if ud:
                try:
                    av = norm.parse_datetime_utc(ud, market="cn")
                    if av and pe <= av.date() <= today:
                        avail = av
                except ValueError:
                    pass
            fp = {3: "Q1", 6: "H1", 9: "Q3", 12: "FY"}.get(pe.month, "Q4")
            for field, *_ in EM_CN_CONCEPTS:
                val = it.get(field)
                if val is None:
                    continue
                try:
                    fv = float(val)
                except (TypeError, ValueError):
                    continue
                rows.append({
                    "market": "cn", "symbol": f"{code}{suffix}", "concept": field,
                    "period_start": None, "period_end": pe, "fiscal_year": pe.year, "fiscal_period": fp,
                    "basis": "EASTMONEY_CN", "value": fv, "currency": "CNY",
                    "filed_at": avail, "available_at": avail, "revised_at": None,
                    "form": "A_SHARE", "accession": f"EM-{code}-{pe.isoformat()}",
                })
        time.sleep(0.08)

    for code in HK_CODES:
        sym = f"{code.lstrip('0').zfill(4)}.HK"
        url = f'https://datacenter.eastmoney.com/securities/api/data/v1/get?reportName=RPT_HKF10_FN_MAININDICATOR&columns=ALL&filter=(SECURITY_CODE="{code}")&pageSize=20&sortColumns=REPORT_DATE&sortTypes=-1'
        try:
            items = (http.get_json(url, headers=WEB_HEADERS, timeout=20, retries=2).get("result") or {}).get("data") or []
        except Exception:
            continue
        for it in items:
            try:
                pe = norm.parse_date(it.get("REPORT_DATE"))
            except ValueError:
                continue
            if pe is None or pe > today:
                continue
            fp_code = str(it.get("DATE_TYPE_CODE") or "")
            fp = {"001": "FY", "002": "H1", "003": "Q1", "004": "Q3"}.get(fp_code, "FY" if pe.month == 12 else "H1")
            ccy = str(it.get("CURRENCY") or "HKD")[:3].upper()
            if ccy not in ("HKD", "CNY", "RMB", "USD"):
                ccy = "HKD"
            if ccy == "RMB":
                ccy = "CNY"
            for field, *_ in EM_HK_CONCEPTS:
                val = it.get(field)
                if val is None:
                    continue
                try:
                    fv = float(val)
                except (TypeError, ValueError):
                    continue
                rows.append({
                    "market": "hk", "symbol": sym, "concept": field,
                    "period_start": None, "period_end": pe, "fiscal_year": pe.year, "fiscal_period": fp,
                    "basis": "EASTMONEY_HK", "value": fv, "currency": ccy,
                    "filed_at": None, "available_at": None, "revised_at": None,
                    "form": "HK_REPORT", "accession": f"EMHK-{code}-{pe.isoformat()}",
                })
        time.sleep(0.08)
    log(f"    fundamental_facts (cn/hk Eastmoney): {len(rows):,} facts")
    if not rows:
        return pl.DataFrame()
    return pl.DataFrame(rows, infer_schema_length=None).unique(
        ["market", "symbol", "concept", "period_end", "period_start", "fiscal_period", "basis", "accession"], keep="last"
    )


def fundamentals_yahoo_global(log=print) -> pl.DataFrame:
    """Fetch annual and quarterly financial statements via yfinance for major JP, GB, DE equities (available_at=null -> use PIT lag)."""
    rows: list[dict] = []
    today = date.today()
    for mkt, (default_ccy, syms) in GLOBAL_YF_SYMS.items():
        for sym in syms:
            try:
                t = yf.Ticker(sym)
                frames = [
                    ("ANNUAL", "FY", t.income_stmt),
                    ("ANNUAL", "FY", t.balance_sheet),
                    ("ANNUAL", "FY", t.cashflow),
                    ("QUARTER", "Q", t.quarterly_income_stmt),
                    ("QUARTER", "Q", t.quarterly_balance_sheet),
                ]
            except Exception:
                continue
            for basis, fp_tag, pdf in frames:
                if pdf is None or pdf.empty:
                    continue
                for col in pdf.columns:
                    try:
                        pe = col.date() if hasattr(col, "date") else date.fromisoformat(str(col)[:10])
                    except Exception:
                        continue
                    if pe > today or pe < date(1990, 1, 1):
                        continue
                    fp = "FY" if fp_tag == "FY" else f"Q{(pe.month - 1) // 3 + 1}"
                    for concept_name in pdf.index:
                        cname = str(concept_name)
                        if cname not in YF_CONCEPTS:
                            continue
                        val = pdf.at[concept_name, col]
                        if val is None or (isinstance(val, float) and val != val):
                            continue
                        try:
                            fv = float(val)
                        except (TypeError, ValueError):
                            continue
                        rows.append({
                            "market": mkt, "symbol": sym, "concept": cname,
                            "period_start": None, "period_end": pe, "fiscal_year": pe.year, "fiscal_period": fp,
                            "basis": f"YAHOO_{basis}", "value": fv, "currency": default_ccy,
                            "filed_at": None, "available_at": None, "revised_at": None,
                            "form": basis, "accession": f"YF-{sym}-{pe.isoformat()}-{basis}",
                        })
            time.sleep(0.1)
    log(f"    fundamental_facts (jp/gb/de Yahoo): {len(rows):,} facts")
    if not rows:
        return pl.DataFrame()
    return pl.DataFrame(rows, infer_schema_length=None).unique(
        ["market", "symbol", "concept", "period_end", "period_start", "fiscal_period", "basis", "accession"], keep="last"
    )


def fundamentals_global(log=print) -> pl.DataFrame:
    frames = [df for df in (fundamentals_eastmoney_cn_hk(log=log), fundamentals_yahoo_global(log=log)) if not df.is_empty()]
    return pl.concat(frames, how="diagonal_relaxed") if frames else pl.DataFrame()


# ---------------------------------------------------------------------------------------------- 10a. yield_curve_1d (JP/EU/GB/CA)
def yield_curve_jgb(log=print) -> pl.DataFrame:
    """Download Japan Ministry of Finance official daily JGB yield curve CSVs (1Y-40Y)."""
    urls = [
        "https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/historical/jgbcme_all.csv",
        "https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/jgbcme.csv",
    ]
    rows: list[dict] = []
    today = date.today()
    for url in urls:
        try:
            r = http.get(url, headers=WEB_HEADERS, timeout=45)
            lines = r.text.splitlines()
        except Exception as e:
            log(f"    ! mof_jgb {url}: {e}")
            continue
        hdr_idx = next((i for i, l in enumerate(lines[:10]) if l.startswith("Date,")), None)
        if hdr_idx is None:
            continue
        reader = csv.reader(lines[hdr_idx:])
        header = [h.strip() for h in next(reader)]
        for cols in reader:
            if len(cols) < 2:
                continue
            try:
                dt = norm.parse_date(cols[0])
            except ValueError:
                continue
            if dt is None or dt > today:
                continue
            for tenor, raw_v in zip(header[1:], cols[1:]):
                if not tenor:
                    continue
                try:
                    yv = norm.parse_accounting_number(raw_v)
                except ValueError:
                    continue
                if yv is None:
                    continue
                rows.append({"market": "jp", "curve": "jgb_par", "tenor": tenor, "date": dt, "yield_pct": yv})
    log(f"    yield_curve_1d (jp MoF JGB): {len(rows):,} rows")
    if not rows:
        return pl.DataFrame()
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "curve", "tenor", "date"], keep="last")


def yield_curve_ecb(start: str = "2015-01-01", log=print) -> pl.DataFrame:
    """Download Euro-area AAA sovereign yield curve from ECB Data Portal (`YC` dataflow)."""
    tenors = ["3M", "6M", "1Y", "2Y", "3Y", "5Y", "7Y", "10Y", "20Y", "30Y"]
    key = "+".join(f"SR_{t}" for t in tenors)
    url = f"https://data-api.ecb.europa.eu/service/data/YC/B.U2.EUR.4F.G_N_A.SV_C_YM.{key}?startPeriod={start}&format=csvdata"
    try:
        r = http.get(url, headers=WEB_HEADERS, timeout=60, retries=2)
    except Exception as e:
        log(f"    ! ecb yield curve: {e}")
        return pl.DataFrame()
    rows: list[dict] = []
    today = date.today()
    reader = csv.DictReader(io.StringIO(r.text))
    for rec in reader:
        tp = rec.get("TIME_PERIOD")
        ov = rec.get("OBS_VALUE")
        dc = rec.get("DATA_TYPE_FM") or ""
        if not tp or not ov or not dc.startswith("SR_"):
            continue
        tenor = dc[3:]
        try:
            dt = date.fromisoformat(tp[:10])
            yv = float(ov)
        except ValueError:
            continue
        if dt > today:
            continue
        rows.append({"market": "eu", "curve": "ecb_aaa_spot", "tenor": tenor, "date": dt, "yield_pct": yv})
    log(f"    yield_curve_1d (eu ECB AAA): {len(rows):,} rows")
    if not rows:
        return pl.DataFrame()
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "curve", "tenor", "date"], keep="last")


def yield_curve_boe(log=print) -> pl.DataFrame:
    """Download UK Gilt yields from Bank of England IADB CSV."""
    series = {
        "IUDMNPY": ("gilt_par", "10Y"),
        "IUDSNZC": ("gilt_spot", "5Y"),
        "IUDMNZC": ("gilt_spot", "10Y"),
        "IUDLNZC": ("gilt_spot", "20Y"),
        "IUDMIZC": ("gilt_real_implied_inf", "10Y"),
    }
    codes = ",".join(series.keys())
    today = date.today()
    dateto = today.strftime("%d/%b/%Y")
    url = f"https://www.bankofengland.co.uk/boeapps/database/_iadb-fromshowcolumns.asp?csv.x=yes&Datefrom=01/Jan/2010&Dateto={dateto}&SeriesCodes={codes}&CSVF=TN&UsingCodes=Y&VPD=Y&VFD=N"
    try:
        r = http.get(url, headers=WEB_HEADERS, timeout=45, retries=2)
    except Exception as e:
        log(f"    ! boe gilts: {e}")
        return pl.DataFrame()
    rows: list[dict] = []
    reader = csv.DictReader(io.StringIO(r.text))
    for rec in reader:
        ds = rec.get("DATE")
        if not ds:
            continue
        try:
            dt = norm.parse_date(ds)
        except ValueError:
            continue
        if dt is None or dt > today:
            continue
        for code, (curve, tenor) in series.items():
            raw_v = rec.get(code)
            if not raw_v:
                continue
            try:
                yv = norm.parse_accounting_number(raw_v)
            except ValueError:
                continue
            if yv is not None:
                rows.append({"market": "gb", "curve": curve, "tenor": tenor, "date": dt, "yield_pct": yv})
    log(f"    yield_curve_1d (gb BoE Gilts): {len(rows):,} rows")
    if not rows:
        return pl.DataFrame()
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "curve", "tenor", "date"], keep="last")


def yield_curve_boc(log=print) -> pl.DataFrame:
    """Download Bank of Canada benchmark sovereign bond yields via Valet JSON API."""
    url = "https://www.bankofcanada.ca/valet/observations/group/bond_yields_benchmark/json?start_date=2010-01-01"
    try:
        j = http.get_json(url, headers=WEB_HEADERS, timeout=45, retries=2)
    except Exception as e:
        log(f"    ! boc yields: {e}")
        return pl.DataFrame()
    tmap = {
        "BD.CDN.2YR.DQ.YLD": ("goc_benchmark", "2Y"),
        "BD.CDN.3YR.DQ.YLD": ("goc_benchmark", "3Y"),
        "BD.CDN.5YR.DQ.YLD": ("goc_benchmark", "5Y"),
        "BD.CDN.7YR.DQ.YLD": ("goc_benchmark", "7Y"),
        "BD.CDN.10YR.DQ.YLD": ("goc_benchmark", "10Y"),
        "BD.CDN.LONG.DQ.YLD": ("goc_benchmark", "30Y"),
        "BD.CDN.RRB.DQ.YLD": ("goc_real", "LONG"),
    }
    rows: list[dict] = []
    today = date.today()
    for obs in j.get("observations", []):
        ds = obs.get("d")
        if not ds:
            continue
        try:
            dt = date.fromisoformat(ds[:10])
        except ValueError:
            continue
        if dt > today:
            continue
        for code, (curve, tenor) in tmap.items():
            v_obj = obs.get(code)
            if isinstance(v_obj, dict) and v_obj.get("v"):
                try:
                    yv = float(v_obj["v"])
                except ValueError:
                    continue
                rows.append({"market": "ca", "curve": curve, "tenor": tenor, "date": dt, "yield_pct": yv})
    log(f"    yield_curve_1d (ca BoC): {len(rows):,} rows")
    if not rows:
        return pl.DataFrame()
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "curve", "tenor", "date"], keep="last")


def yield_curves_global(log=print) -> pl.DataFrame:
    frames = []
    for name, fn in (("jp", yield_curve_jgb), ("eu", yield_curve_ecb), ("gb", yield_curve_boe), ("ca", yield_curve_boc)):
        try:
            df = fn(log=log)
            if not df.is_empty():
                frames.append(df)
        except Exception as e:
            log(f"    ! yield_curve_1d {name}: {e}")
    return pl.concat(frames, how="diagonal_relaxed") if frames else pl.DataFrame()


# ---------------------------------------------------------------------------------------------- 10b. central_bank_comms (ECB/BoE/BoJ)
def _parse_rss_items(xml_bytes: bytes) -> list[dict]:
    items = []
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return items
    for el in root.iter():
        tag = el.tag.split("}", 1)[-1].lower()
        if tag not in ("item", "entry"):
            continue
        row: dict[str, str] = {}
        for ch in el:
            ctag = ch.tag.split("}", 1)[-1].lower()
            if ctag == "link":
                href = ch.attrib.get("href") or (ch.text or "").strip()
                if href:
                    row["link"] = href
            elif ch.text and ch.text.strip():
                row.setdefault(ctag, ch.text.strip())
        if row.get("title") and row.get("link"):
            items.append(row)
    return items


def central_bank_comms_ecb(since: str = "2020-01-01", log=print) -> pl.DataFrame:
    """Download official ECB speeches CSV (`all_ECB_speeches.csv`) + ECB press releases RSS."""
    rows: list[dict] = []
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    # 1. ECB speeches CSV (pipe-delimited, full text!)
    sp_url = "https://www.ecb.europa.eu/press/key/shared/data/all_ECB_speeches.csv"
    try:
        r = http.get(sp_url, headers=WEB_HEADERS, timeout=90, retries=2)
        csv.field_size_limit(10_000_000)
        reader = csv.DictReader(io.StringIO(r.content.decode("utf-8-sig", errors="replace")), delimiter="|")
        for idx, rec in enumerate(reader):
            ds = (rec.get("date") or "").strip()
            if not ds or ds < since:
                continue
            body = (rec.get("contents") or "").strip()
            if len(body) < 100:
                continue
            try:
                avail = norm.parse_datetime_utc(f"{ds} 12:00:00", tz="Europe/Berlin")
            except ValueError:
                continue
            if avail is None or avail > now_utc:
                continue
            title = (rec.get("title") or "").strip()[:300]
            speaker = (rec.get("speakers") or "").strip() or None
            # Deterministic canonical URL per speech row
            slug = norm.sha256_bytes(f"{ds}|{speaker}|{title}".encode())[:16]
            rows.append({
                "market": "eu", "bank": "ecb", "doc_type": "speech", "available_at": avail,
                "title": title, "speaker": speaker, "venue": None,
                "url": f"{sp_url}#{ds}-{slug}", "text": body[:60000],
            })
    except Exception as e:
        log(f"    ! ecb speeches csv: {e}")

    # 2. ECB press releases RSS
    rss_url = "https://www.ecb.europa.eu/rss/press.html"
    try:
        r = http.get(rss_url, headers=WEB_HEADERS, timeout=30, retries=2)
        for it in _parse_rss_items(r.content):
            pub = it.get("pubdate") or it.get("date") or it.get("updated")
            try:
                avail = norm.parse_datetime_utc(pub, tz="Europe/Berlin")
            except ValueError:
                continue
            if avail is None or avail > now_utc:
                continue
            body = BeautifulSoup(it.get("description") or it.get("title") or "", "html.parser").get_text(" ", strip=True)
            rows.append({
                "market": "eu", "bank": "ecb", "doc_type": "press_release", "available_at": avail,
                "title": it["title"][:300], "speaker": None, "venue": None, "url": it["link"], "text": body,
            })
    except Exception as e:
        log(f"    ! ecb press rss: {e}")
    log(f"    central_bank_comms (eu ECB): {len(rows):,} docs")
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "bank", "url"], keep="first") if rows else pl.DataFrame()


def central_bank_comms_boe_boj(log=print) -> pl.DataFrame:
    """Download official Bank of England & Bank of Japan RSS communications."""
    feeds = [
        ("gb", "boe", "Europe/London", "https://www.bankofengland.co.uk/rss/news"),
        ("jp", "boj", "Asia/Tokyo", "https://www.boj.or.jp/en/rss/whatsnew.xml"),
    ]
    rows: list[dict] = []
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    for mkt, bank, tz_name, url in feeds:
        try:
            r = http.get(url, headers=WEB_HEADERS, timeout=30, retries=2)
            items = _parse_rss_items(r.content)
        except Exception as e:
            log(f"    ! {bank} rss: {e}")
            continue
        for it in items:
            pub = it.get("pubdate") or it.get("date") or it.get("updated")
            try:
                avail = norm.parse_datetime_utc(pub, tz=tz_name) if pub else None
            except ValueError:
                avail = None
            if avail is None or avail > now_utc:
                continue
            desc = BeautifulSoup(it.get("description") or it.get("summary") or it["title"], "html.parser").get_text(" ", strip=True)
            low = it["title"].lower()
            dtype = "speech" if "speech" in low else ("minutes" if "minutes" in low else "press_release")
            rows.append({
                "market": mkt, "bank": bank, "doc_type": dtype, "available_at": avail,
                "title": it["title"][:300], "speaker": None, "venue": None,
                "url": it["link"], "text": desc or it["title"],
            })
    log(f"    central_bank_comms (gb BoE / jp BoJ): {len(rows):,} docs")
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "bank", "url"], keep="first") if rows else pl.DataFrame()


SBV_PRESS = "https://sbv.gov.vn/vi/thong-cao-bao-chi"


def parse_sbv_press_list(html: str) -> list[dict]:
    """Items of the SBV press-release list: title, publication date (dd/mm/yyyy), page url, attached PDF url."""
    out = []
    for m in re.finditer(r'<a href="([^"]+)"[^>]*class="doc-item[^"]*"[^>]*>(.*?)</a>\s*(?:<a href="([^"]+)"[^>]*class="doc-icon)?',
                         html, re.S):
        text = BeautifulSoup(m.group(2), "html.parser").get_text(" ", strip=True)
        d = re.search(r"\((\d{2}/\d{2}/\d{4})\)\s*$", text)
        if not d:
            continue
        page = m.group(1).split("?", 1)[0]
        pdf = m.group(3)
        out.append({"title": text[:d.start()].strip(), "date": d.group(1), "url": page,
                    "pdf_url": ("https://sbv.gov.vn" + pdf if pdf and pdf.startswith("/") else pdf)})
    return out


def central_bank_comms_sbv(limit: int = 20, log=print) -> pl.DataFrame:
    """State Bank of Vietnam press releases (Vietnamese): list page + the attached PDF read through pdf_preprocess
    (Tesseract OSD upright, 300 DPI, `vie` OCR when a page has no text layer) and anymd Markdown.

    SBV prints only the publication date; `available_at` is the end of that day in Asia/Ho_Chi_Minh (never earlier than
    the release, so it stays point-in-time safe).
    """
    from .. import pdf_preprocess as pdfprep

    try:
        html = http.get(SBV_PRESS, headers=WEB_HEADERS, timeout=40, retries=2).text
    except Exception as e:  # noqa: BLE001
        log(f"    ! sbv press list: {e}")
        return pl.DataFrame()
    rows: list[dict] = []
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    for it in parse_sbv_press_list(html)[:limit]:
        avail = norm.parse_datetime_utc(f"{norm.parse_date(it['date'], dayfirst=True).isoformat()} 23:59:59", tz="Asia/Ho_Chi_Minh")
        if avail is None or avail > now_utc:
            continue
        text = None
        if it["pdf_url"] and urlparse(it["pdf_url"]).hostname == "sbv.gov.vn":
            try:
                pdf = http.get(it["pdf_url"], headers=WEB_HEADERS, timeout=60, retries=2).content
                if pdf.startswith(b"%PDF"):
                    digest, _ = norm.save_raw_artifact("sbv", pdf, "pdf")
                    md, _n, _prov = pdfprep.pdf_bytes_to_markdown(pdf, max_pages=8, images="none",
                                                                  work_dir=pdfprep.PREP_DIR / digest)
                    text = re.sub(r"<!--\s*(?:OCR text|image[^>]*)\s*-->\n?", "", md).strip()[:50000] or None
            except Exception as e:  # noqa: BLE001 - keep the release with its title when the PDF cannot be read
                log(f"    ! sbv pdf {it['pdf_url']}: {e}")
        rows.append({
            "market": "vn", "bank": "sbv", "doc_type": "press_release", "available_at": avail,
            "title": it["title"][:300], "speaker": None, "venue": None, "url": it["url"], "text": text or it["title"],
        })
        time.sleep(0.3)
    log(f"    central_bank_comms (vn SBV press releases): {len(rows):,} docs")
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "bank", "url"], keep="first") if rows else pl.DataFrame()


def central_bank_comms_global(log=print) -> pl.DataFrame:
    frames = [df for df in (central_bank_comms_ecb(log=log), central_bank_comms_boe_boj(log=log), central_bank_comms_sbv(log=log))
              if not df.is_empty()]
    return pl.concat(frames, how="diagonal_relaxed") if frames else pl.DataFrame()


# ---------------------------------------------------------------------------------------------- 10c. policy_rate_decisions (ECB/BoE/BoJ/PBoC/SBV)
def policy_rate_decisions_bis(since: date = date(2005, 1, 1), log=print) -> pl.DataFrame:
    """Derive official central-bank policy rate changes (ECB, BoE, BoJ, PBoC, SBV) from BIS bulk policy rate series (`WS_CBPOL_csv_flat.zip`)."""
    url = "https://data.bis.org/static/bulk/WS_CBPOL_csv_flat.zip"
    try:
        r = http.get(url, headers=WEB_HEADERS, timeout=90, retries=2)
    except Exception as e:
        log(f"    ! bis policy rates: {e}")
        return pl.DataFrame()
    # Map BIS REF_AREA -> (market, bank, display_name)
    targets = {
        "XM": ("eu", "ecb", "ECB Main Refinancing / Policy Rate"),
        "GB": ("gb", "boe", "Bank of England Bank Rate"),
        "JP": ("jp", "boj", "Bank of Japan Policy Rate"),
        "CN": ("cn", "pboc", "People's Bank of China Policy Rate"),
        "VN": ("vn", "sbv", "State Bank of Vietnam Refinancing Rate"),
    }
    series_daily: dict[str, dict[date, float]] = {}
    series_monthly: dict[str, dict[date, float]] = {}
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        name = next(n for n in z.namelist() if n.endswith(".csv"))
        with z.open(name) as fh:
            reader = csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig"))
            # Detect column names robustly (BIS flat CSV uses FREQ:Frequency, REF_AREA:Reference area, TIME_PERIOD:Time period or TIME_PERIOD, OBS_VALUE)
            fnames = reader.fieldnames or []
            col_freq = next((c for c in fnames if c.startswith("FREQ")), "FREQ")
            col_area = next((c for c in fnames if c.startswith("REF_AREA")), "REF_AREA")
            col_tp = next((c for c in fnames if c.startswith("TIME_PERIOD")), "TIME_PERIOD")
            col_val = next((c for c in fnames if c.startswith("OBS_VALUE")), "OBS_VALUE")
            for rec in reader:
                area_raw = (rec.get(col_area) or "").split(":")[0].strip()
                if area_raw not in targets:
                    continue
                freq_raw = (rec.get(col_freq) or "").split(":")[0].strip()
                tp = (rec.get(col_tp) or "").strip()
                ov = (rec.get(col_val) or "").strip()
                if not tp or not ov:
                    continue
                try:
                    val = float(ov)
                except ValueError:
                    continue
                if freq_raw == "D" and len(tp) == 10:
                    try:
                        dt = date.fromisoformat(tp)
                    except ValueError:
                        continue
                    series_daily.setdefault(area_raw, {})[dt] = val
                elif freq_raw == "M" and len(tp) == 7:
                    try:
                        y, m = int(tp[:4]), int(tp[5:7])
                        dt = date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)
                    except ValueError:
                        continue
                    series_monthly.setdefault(area_raw, {})[dt] = val

    rows: list[dict] = []
    today = date.today()
    for area, (mkt, bank, label) in targets.items():
        pts = series_daily.get(area) or series_monthly.get(area)
        if not pts:
            continue
        ordered = sorted((d, v) for d, v in pts.items() if d <= today)
        prev_rate: float | None = None
        for dt, rate in ordered:
            if prev_rate is not None and abs(rate - prev_rate) > 1e-6 and dt >= since:
                chg = round((rate - prev_rate) * 100.0, 4)
                rows.append({
                    "market": mkt, "bank": bank, "meeting_date": dt,
                    "available_at": datetime(dt.year, dt.month, dt.day),
                    "effective_date": dt,
                    "action": "HIKE" if chg > 0 else "CUT",
                    "change_bps": chg, "rate_before": prev_rate, "rate_after": rate,
                    "rate_low_after": None, "title": f"{label}: {prev_rate:.2f}% -> {rate:.2f}%",
                    "url": "https://data.bis.org/topics/CBPOL",
                })
            prev_rate = rate
    log(f"    policy_rate_decisions (eu/gb/jp/cn/vn BIS): {len(rows):,} rate changes")
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "bank", "meeting_date"], keep="last") if rows else pl.DataFrame()
