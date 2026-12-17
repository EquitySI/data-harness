"""Tier 2 positioning, institutional holdings, short interest, and institutional investor flow sources:
- institutional_holdings: US SEC 13F-HR XML information tables + SPDR ETF daily holdings
- short_interest: US FINRA Reg SHO daily short sale volume, HK SFC weekly reportable short positions CSV, TW TWSE MI_MARGN
- investor_flow_1d: TW TWSE T86 daily institutional flows (foreign / investment_trust / dealer), HK/CN HKEX Stock Connect
"""

from __future__ import annotations

import csv
import io
import json
import re
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta

import polars as pl

from .. import normalize as norm
from .. import store
from . import http, sec

EXTRACTOR_VERSION = "data-harness/0.1"
WEB_HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"}

# Major institutional 13F-HR filers (CIK -> display name)
MANAGERS_13F: list[tuple[int, str]] = [
    (1067983, "Berkshire Hathaway Inc."),
    (102909, "The Vanguard Group, Inc."),
    (1364742, "BlackRock, Inc."),
    (93751, "State Street Corp."),
    (1350694, "Bridgewater Associates, LP"),
    (1037389, "Renaissance Technologies LLC"),
    (1423053, "Citadel Advisors LLC"),
    (1273087, "Millennium Management LLC"),
    (1603466, "Point72 Asset Management, L.P."),
    (315066, "FMR LLC (Fidelity)"),
    (1336528, "Pershing Square Capital Management, L.P."),
    (1656456, "Appaloosa LP"),
    (1167483, "Tiger Global Management LLC"),
    (1135730, "Coatue Management, L.L.C."),
    (1061768, "Baupost Group LLC"),
]


# ---------------------------------------------------------------------------------------------- 6. institutional_holdings
def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _find_child(elem: ET.Element, name: str) -> ET.Element | None:
    for ch in elem:
        if _strip_ns(ch.tag).lower() == name.lower():
            return ch
    return None


def _child_text(elem: ET.Element | None, name: str) -> str | None:
    if elem is None:
        return None
    ch = _find_child(elem, name)
    if ch is None or ch.text is None:
        return None
    t = ch.text.strip()
    return t or None


def _parse_13f_infotable(
    xml_bytes: bytes,
    *,
    manager_id: str,
    manager_name: str,
    period_end: date,
    available_at: datetime,
    accession: str,
    url: str,
    doc_hash: str,
    name_to_sym: dict[str, str],
) -> list[dict]:
    """Parse SEC 13F-HR XML informationTable. SEC switched 13F value reporting from $thousands to exact $USD in Jan 2023."""
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return []
    # SEC 13F-HR rule: filings submitted before 2023-01-03 reported value in thousands of USD; on/after 2023-01-03 in exact USD.
    in_thousands = available_at.date() < date(2023, 1, 3)
    raw_unit = "usd_thousand" if in_thousands else "usd"
    mult = 1000.0 if in_thousands else 1.0

    # Aggregate multiple sub-manager / voting-authority rows sharing (symbol, put_call)
    agg: dict[tuple[str, str | None], dict] = {}
    for el in root.iter():
        if _strip_ns(el.tag).lower() != "infotable":
            continue
        issuer = _child_text(el, "nameOfIssuer")
        cusip = (_child_text(el, "cusip") or "").upper()
        val_s = _child_text(el, "value")
        shrs_el = _find_child(el, "shrsOrPrnAmt")
        shrs_s = _child_text(shrs_el, "sshPrnamt")
        put_call_raw = _child_text(el, "putCall")
        put_call = put_call_raw.lower() if put_call_raw and put_call_raw.lower() in ("put", "call") else None
        if not cusip or not val_s:
            continue
        try:
            raw_val = norm.parse_accounting_number(val_s)
            shrs = norm.parse_accounting_number(shrs_s) if shrs_s else None
        except ValueError:
            continue
        if raw_val is None or raw_val < 0:
            continue
        mv = raw_val * mult
        norm_name = re.sub(r"[^A-Z0-9]+", " ", (issuer or "").upper()).strip()
        sym = name_to_sym.get(norm_name) or cusip
        key = (sym, put_call)
        if key in agg:
            agg[key]["market_value"] += mv
            if shrs is not None:
                agg[key]["shares_held"] = (agg[key]["shares_held"] or 0.0) + max(shrs, 0.0)
        else:
            agg[key] = {
                "market": "us", "manager_id": manager_id, "manager_name": manager_name,
                "symbol": sym, "name": issuer, "period_end": period_end, "available_at": available_at,
                "shares_held": max(shrs, 0.0) if shrs is not None else None,
                "market_value": mv, "currency": "USD", "put_call": put_call,
                "accession": accession, "source": "sec_edgar", "source_url": url,
                "doc_hash": doc_hash, "extraction_method": "api", "extractor_version": EXTRACTOR_VERSION,
                "raw_unit": raw_unit, "unit_multiplier": mult,
            }
    # Keep top 150 positions per manager-filing by market_value so snapshot size stays lean while retaining institutional core
    top = sorted(agg.values(), key=lambda x: -(x["market_value"] or 0.0))[:150]
    # Grain is (market, manager_id, symbol, period_end, available_at) -> if same symbol has both equity & option, keep highest MV row
    by_sym: dict[str, dict] = {}
    for row in top:
        if row["symbol"] not in by_sym:
            by_sym[row["symbol"]] = row
    return list(by_sym.values())


def institutional_holdings_13f(managers: list[tuple[int, str]] | None = None, quarters_per_manager: int = 2, log=print) -> pl.DataFrame:
    """Download and parse recent SEC EDGAR 13F-HR XML information tables for major institutional managers."""
    mgrs = managers or MANAGERS_13F
    # Build uppercase issuer name -> US ticker lookup from existing instruments table
    name_to_sym: dict[str, str] = {}
    if store.partition_files("instruments"):
        inst = store.load("instruments", asset_class="equity", market="us").select("symbol", "name").drop_nulls()
        for r in inst.iter_rows(named=True):
            k = re.sub(r"[^A-Z0-9]+", " ", r["name"].upper()).strip()
            name_to_sym.setdefault(k, r["symbol"])
            # also short prefix without INC / CORP
            k2 = re.sub(r"\b(INC|CORP|CORPORATION|CO|LTD|PLC|HOLDINGS|GROUP)\b", "", k).strip()
            k2 = re.sub(r"\s+", " ", k2)
            if len(k2) >= 4:
                name_to_sym.setdefault(k2, r["symbol"])

    rows: list[dict] = []
    for cik, mgr_name in mgrs:
        try:
            sub = http.get_json(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", headers=sec.SEC_HEADERS, timeout=30)
        except Exception as e:
            log(f"    ! 13F submissions CIK {cik}: {e}")
            continue
        rec = sub.get("filings", {}).get("recent", {})
        got = 0
        for form, acc, rdate, acpt in zip(
            rec.get("form", []), rec.get("accessionNumber", []),
            rec.get("reportDate", []), rec.get("acceptanceDateTime", []),
        ):
            if form != "13F-HR" or not rdate or not acpt:
                continue
            acc_nodash = acc.replace("-", "")
            idx_url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc_nodash}/index.json"
            try:
                idx = http.get_json(idx_url, headers=sec.SEC_HEADERS, timeout=25, retries=2)
                items = idx.get("directory", {}).get("item", [])
                xml_cands = [
                    it["name"] for it in items
                    if it.get("name", "").lower().endswith(".xml")
                    and "primary_doc" not in it["name"].lower()
                    and "xsl" not in it["name"].lower()
                ]
                if not xml_cands:
                    continue
                # pick largest xml (information table)
                info_name = max(
                    xml_cands,
                    key=lambda nm: int(next((it.get("size") or 0 for it in items if it.get("name") == nm), 0) or 0),
                )
                xml_url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc_nodash}/{info_name}"
                r = http.get(xml_url, headers=sec.SEC_HEADERS, timeout=45, retries=2)
                doc_hash, _ = norm.save_raw_artifact("sec_13f", r.content, "xml")
                pe = norm.parse_date(rdate)
                avail = norm.parse_datetime_utc(acpt)
                if pe is None or avail is None:
                    continue
                parsed = _parse_13f_infotable(
                    r.content, manager_id=f"CIK{cik:010d}", manager_name=mgr_name,
                    period_end=pe, available_at=avail, accession=acc, url=xml_url,
                    doc_hash=doc_hash, name_to_sym=name_to_sym,
                )
                if parsed:
                    rows.extend(parsed)
                    got += 1
            except Exception as e:
                log(f"    ! 13F {mgr_name} {acc}: {e}")
            time.sleep(0.15)
            if got >= quarters_per_manager:
                break
    log(f"    institutional_holdings (us SEC 13F-HR): {len(rows):,} rows")
    if not rows:
        return pl.DataFrame()
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "manager_id", "symbol", "period_end", "available_at"], keep="first")


def institutional_holdings_ssga(log=print) -> pl.DataFrame:
    """Include SPDR ETF holdings already present in `index_weights` (SPY, MDY, SPSM, DIA) as daily institutional holdings."""
    if not store.partition_files("index_weights"):
        return pl.DataFrame()
    iw = store.load("index_weights", market="us").filter(pl.col("source") == "ssga")
    if iw.is_empty():
        return pl.DataFrame()
    etf_names = {"SPX": ("SPY", "SPDR S&P 500 ETF Trust"), "SP400": ("MDY", "SPDR S&P MidCap 400 ETF Trust"),
                 "SP600": ("SPSM", "SPDR Portfolio S&P 600 Small Cap ETF"), "DJI": ("DIA", "SPDR Dow Jones Industrial Average ETF Trust")}
    rows = []
    for r in iw.iter_rows(named=True):
        mid, mname = etf_names.get(r["index"], (r["index"], f"SPDR {r['index']} ETF"))
        avail = r["available_at"] or datetime(r["effective_date"].year, r["effective_date"].month, r["effective_date"].day)
        rows.append({
            "market": "us", "manager_id": mid, "manager_name": mname, "symbol": r["symbol"],
            "name": None, "period_end": r["effective_date"], "available_at": avail,
            "shares_held": r["shares_held"], "market_value": None, "currency": "USD",
            "put_call": None, "accession": None, "source": "ssga", "source_url": r["source_url"],
            "doc_hash": None, "extraction_method": "xlsx_parser", "extractor_version": EXTRACTOR_VERSION,
            "raw_unit": "shares", "unit_multiplier": 1.0,
        })
    log(f"    institutional_holdings (us SPDR ETFs): {len(rows):,} rows")
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "manager_id", "symbol", "period_end", "available_at"], keep="first") if rows else pl.DataFrame()


def institutional_holdings(log=print) -> pl.DataFrame:
    frames = [df for df in (institutional_holdings_13f(log=log), institutional_holdings_ssga(log=log)) if not df.is_empty()]
    return pl.concat(frames, how="diagonal_relaxed") if frames else pl.DataFrame()


# ---------------------------------------------------------------------------------------------- 7. short_interest
def short_interest_finra(days: int = 30, log=print) -> pl.DataFrame:
    """Download recent FINRA Reg SHO daily consolidated NMS short sale volume text files."""
    # Filter to symbols present in US equity instruments to keep dataset focused and clean
    us_syms: set[str] = set()
    if store.partition_files("instruments"):
        us_syms = set(store.load("instruments", asset_class="equity", market="us")["symbol"].to_list())
    rows: list[dict] = []
    d = date.today() - timedelta(days=1)
    fetched = 0
    checked = 0
    while fetched < days and checked < days * 2 + 15:
        checked += 1
        if d.weekday() < 5:
            ds = d.strftime("%Y%m%d")
            url = f"https://cdn.finra.org/equity/regsho/daily/CNMSshvol{ds}.txt"
            try:
                r = http.get(url, headers=WEB_HEADERS, timeout=20, retries=1)
                avail = datetime(d.year, d.month, d.day) + timedelta(days=1)
                for line in r.text.splitlines()[1:]:
                    parts = line.split("|")
                    if len(parts) < 5:
                        continue
                    sym = parts[1].strip()
                    if us_syms and sym not in us_syms:
                        continue
                    try:
                        sv = float(parts[2])
                        sev = float(parts[3])
                        tv = float(parts[4])
                    except ValueError:
                        continue
                    if tv <= 0 or sv < 0:
                        continue
                    ratio = min(sv / tv, 1.0)
                    rows.append({
                        "market": "us", "symbol": sym, "date": d, "available_at": avail,
                        "short_volume": sv, "short_exempt_volume": sev, "total_volume": tv,
                        "short_ratio": ratio, "short_shares": None, "short_value": None,
                        "currency": "USD", "source": "finra", "source_url": url,
                        "extraction_method": "api", "extractor_version": EXTRACTOR_VERSION,
                    })
                fetched += 1
            except Exception:
                pass
        d -= timedelta(days=1)
    log(f"    short_interest (us FINRA Reg SHO, {fetched} sessions): {len(rows):,} rows")
    if not rows:
        return pl.DataFrame()
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "symbol", "date"], keep="last")


def short_interest_sfc_hk(weeks: int = 20, log=print) -> pl.DataFrame:
    """Download official Hong Kong SFC weekly aggregated reportable short positions CSVs."""
    index_url = "https://www.sfc.hk/en/Regulatory-functions/Market/Short-position-reporting/Aggregated-reportable-short-positions-of-specified-shares"
    try:
        r = http.get(index_url, headers=WEB_HEADERS, timeout=30)
        csv_urls = list(dict.fromkeys(re.findall(r"https?://[^\s\"'<>]+Short_Position_Reporting_Aggregated_Data_\d{8}\.csv", r.text)))
    except Exception as e:
        log(f"    ! sfc_hk index: {e}")
        return pl.DataFrame()
    rows: list[dict] = []
    for url in csv_urls[:weeks]:
        try:
            rc = http.get(url, headers=WEB_HEADERS, timeout=20, retries=2)
            reader = csv.reader(io.StringIO(rc.text))
            next(reader, None)  # header
            for cols in reader:
                if len(cols) < 5:
                    continue
                try:
                    dt = norm.parse_date(cols[0], dayfirst=True)
                    sh = norm.parse_accounting_number(cols[3])
                    val = norm.parse_accounting_number(cols[4])
                except ValueError:
                    continue
                if dt is None or sh is None:
                    continue
                code = cols[1].strip().zfill(4)
                sym = f"{code}.HK"
                # SFC publishes weekly Friday data ~7 calendar days later
                avail = datetime(dt.year, dt.month, dt.day) + timedelta(days=7)
                if avail > datetime.now():
                    avail = datetime(dt.year, dt.month, dt.day) + timedelta(days=1)
                rows.append({
                    "market": "hk", "symbol": sym, "date": dt, "available_at": avail,
                    "short_volume": None, "short_exempt_volume": None, "total_volume": None,
                    "short_ratio": None, "short_shares": max(sh, 0.0), "short_value": max(val, 0.0) if val is not None else None,
                    "currency": "HKD", "source": "sfc_hk", "source_url": url,
                    "extraction_method": "api", "extractor_version": EXTRACTOR_VERSION,
                })
        except Exception:
            continue
        time.sleep(0.1)
    log(f"    short_interest (hk SFC, {min(len(csv_urls), weeks)} weeks): {len(rows):,} rows")
    if not rows:
        return pl.DataFrame()
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "symbol", "date"], keep="last")


def short_interest_twse(log=print) -> pl.DataFrame:
    """Fetch latest TWSE daily margin & short-selling open balance (`MI_MARGN`)."""
    url = "https://openapi.twse.com.tw/v1/exchangeReport/MI_MARGN"
    try:
        data = http.get_json(url, headers=WEB_HEADERS, timeout=25)
    except Exception as e:
        log(f"    ! twse MI_MARGN: {e}")
        return pl.DataFrame()
    # Find latest business date <= yesterday
    dt = date.today() - timedelta(days=1)
    while dt.weekday() >= 5:
        dt -= timedelta(days=1)
    avail = datetime(dt.year, dt.month, dt.day) + timedelta(days=1)
    rows: list[dict] = []
    for item in data or []:
        code = str(item.get("股票代號") or "").strip()
        if not re.fullmatch(r"\d{4,6}", code):
            continue
        try:
            short_sell = norm.parse_accounting_number(item.get("融券賣出"))
            short_bal = norm.parse_accounting_number(item.get("融券今日餘額"))
        except ValueError:
            continue
        if short_sell is None and short_bal is None:
            continue
        # TWSE MI_MARGN reports in lots of 1,000 shares (張) -> normalize to exact shares!
        sv_shares = max(short_sell * 1000.0, 0.0) if short_sell is not None else None
        sb_shares = max(short_bal * 1000.0, 0.0) if short_bal is not None else None
        rows.append({
            "market": "tw", "symbol": f"{code}.TW", "date": dt, "available_at": avail,
            "short_volume": sv_shares, "short_exempt_volume": None, "total_volume": None,
            "short_ratio": None, "short_shares": sb_shares, "short_value": None,
            "currency": "TWD", "source": "twse", "source_url": url,
            "extraction_method": "api", "extractor_version": EXTRACTOR_VERSION,
        })
    log(f"    short_interest (tw TWSE MI_MARGN): {len(rows):,} rows")
    if not rows:
        return pl.DataFrame()
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "symbol", "date"], keep="last")


def short_interest(log=print) -> pl.DataFrame:
    frames = []
    for name, fn in (("finra", short_interest_finra), ("sfc_hk", short_interest_sfc_hk), ("twse", short_interest_twse)):
        try:
            df = fn(log=log)
            if not df.is_empty():
                frames.append(df)
        except Exception as e:
            log(f"    ! short_interest {name}: {e}")
    return pl.concat(frames, how="diagonal_relaxed") if frames else pl.DataFrame()


# ---------------------------------------------------------------------------------------------- 8. investor_flow_1d
def investor_flow_twse(days: int = 15, log=print) -> pl.DataFrame:
    """Fetch recent TWSE T86 daily institutional investor buy/sell/net flows (foreign, investment_trust, dealer)."""
    rows: list[dict] = []
    d = date.today() - timedelta(days=1)
    fetched = 0
    checked = 0
    while fetched < days and checked < days * 2 + 15:
        checked += 1
        if d.weekday() < 5:
            ds = d.strftime("%Y%m%d")
            url = f"https://www.twse.com.tw/rwd/en/fund/T86?date={ds}&selectType=ALLBUT0999&response=json"
            try:
                j = http.get_json(url, headers=WEB_HEADERS, timeout=20, retries=1)
                if j.get("stat") == "OK" and j.get("data"):
                    for rec in j["data"]:
                        if len(rec) < 15:
                            continue
                        code = str(rec[0]).strip()
                        if not re.fullmatch(r"\d{4,6}", code):
                            continue
                        sym = f"{code}.TW"
                        # Columns in T86 EN: [0]=Code, [1..3]=Foreign ex-dealer (Buy,Sell,Diff),
                        # [7..9]=Investment Trust (Buy,Sell,Diff), [10]=Dealer Diff, [11..13]=Dealer Proprietary (Buy,Sell,Diff)
                        groups = [
                            ("foreign", rec[1], rec[2], rec[3]),
                            ("investment_trust", rec[7], rec[8], rec[9]),
                            ("dealer", rec[11], rec[12], rec[13]),
                        ]
                        for inv_type, b_s, s_s, n_s in groups:
                            try:
                                bv = norm.parse_accounting_number(b_s)
                                sv = norm.parse_accounting_number(s_s)
                                nv = norm.parse_accounting_number(n_s)
                            except ValueError:
                                continue
                            if bv == 0 and sv == 0 and nv == 0:
                                continue
                            rows.append({
                                "market": "tw", "symbol": sym, "date": d, "investor_type": inv_type,
                                "buy_vol": bv, "sell_vol": sv, "net_vol": nv,
                                "buy_val": None, "sell_val": None, "net_val": None,
                                "currency": "TWD", "source": "twse", "source_url": url,
                                "extraction_method": "api", "extractor_version": EXTRACTOR_VERSION,
                            })
                    fetched += 1
            except Exception:
                pass
            time.sleep(0.25)
        d -= timedelta(days=1)
    log(f"    investor_flow_1d (tw TWSE T86, {fetched} sessions): {len(rows):,} rows")
    if not rows:
        return pl.DataFrame()
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "symbol", "date", "investor_type"], keep="last")


def investor_flow_hkex(days: int = 20, log=print) -> pl.DataFrame:
    """Fetch HKEX Stock Connect daily top-10 active stocks buy/sell/net turnover (Northbound SSE/SZSE & Southbound HK)."""
    rows: list[dict] = []
    d = date.today() - timedelta(days=1)
    fetched = 0
    checked = 0
    while fetched < days and checked < days * 2 + 15:
        checked += 1
        if d.weekday() < 5:
            ds = d.strftime("%Y%m%d")
            url = f"https://www.hkex.com.hk/eng/csm/DailyStat/data_tab_daily_{ds}e.js"
            try:
                r = http.get(url, headers=WEB_HEADERS, timeout=15, retries=1)
                m = re.search(r"tabData\s*=\s*(\[.*\])", r.text, re.S)
                if not m:
                    d -= timedelta(days=1)
                    continue
                tabs = json.loads(m.group(1))
                any_rows = False
                for tab in tabs:
                    mkt_label = (tab.get("market") or "").lower()
                    if "sse northbound" in mkt_label:
                        mkt, inv_type, ccy, suffix = "cn", "northbound_sse", "CNY", ".SS"
                    elif "szse northbound" in mkt_label:
                        mkt, inv_type, ccy, suffix = "cn", "northbound_szse", "CNY", ".SZ"
                    elif "southbound" in mkt_label:
                        mkt, inv_type, ccy, suffix = "hk", "southbound_hk", "HKD", ".HK"
                    else:
                        continue
                    for block in tab.get("content", []):
                        tbl = block.get("table") or {}
                        schema = tbl.get("schema") or []
                        tr_list = tbl.get("tr") or []
                        # Top 10 active table has 6 columns: Rank, Code, Name, Buy, Sell, Total
                        if not schema or len(schema[0]) < 6:
                            continue
                        for tr in tr_list:
                            cells = tr.get("td") or []
                            if not cells:
                                continue
                            row_vals = cells[0] if isinstance(cells[0], list) else cells
                            if len(row_vals) < 6:
                                continue
                            code = str(row_vals[1]).strip()
                            if not code.isdigit():
                                continue
                            sym = f"{code.zfill(4)}{suffix}" if suffix == ".HK" else f"{code.zfill(6)}{suffix}"
                            try:
                                bv = norm.parse_accounting_number(row_vals[3])
                                sv = norm.parse_accounting_number(row_vals[4])
                            except ValueError:
                                continue
                            if bv is None or sv is None:
                                continue
                            rows.append({
                                "market": mkt, "symbol": sym, "date": d, "investor_type": inv_type,
                                "buy_vol": None, "sell_vol": None, "net_vol": None,
                                "buy_val": bv, "sell_val": sv, "net_val": bv - sv,
                                "currency": ccy, "source": "hkex", "source_url": url,
                                "extraction_method": "api", "extractor_version": EXTRACTOR_VERSION,
                            })
                            any_rows = True
                if any_rows:
                    fetched += 1
            except Exception:
                pass
            time.sleep(0.15)
        d -= timedelta(days=1)
    log(f"    investor_flow_1d (hk/cn HKEX Stock Connect, {fetched} sessions): {len(rows):,} rows")
    if not rows:
        return pl.DataFrame()
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "symbol", "date", "investor_type"], keep="last")


def investor_flow_1d(log=print) -> pl.DataFrame:
    frames = [df for df in (investor_flow_twse(log=log), investor_flow_hkex(log=log)) if not df.is_empty()]
    return pl.concat(frames, how="diagonal_relaxed") if frames else pl.DataFrame()
