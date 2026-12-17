"""Tier 3 multimodal, derivatives, physical commodity, and text/PDF sources:
- commodity_fundamentals: EIA Weekly Petroleum Status XLS & EIA Weekly Natural Gas Storage XLS
- options_summary_1d: CBOE VIX term structure & PCR CSVs, Deribit BTC/ETH DVOL, VN VN30F1M basis
- crypto_derivatives_1d: Binance, OKX, and Bybit public daily open interest & long/short ratios
- filing_documents: SEC EDGAR 8-K / 10-K / 10-Q structured HTML section extraction (raw HTML cached by doc_hash)
- news_articles: Official regulatory & exchange RSS/API news (SEC, CFTC, HKEX, JPX, ECB, BoE, BoJ, VNDirect)
- research_reports: World Bank WDS & BIS Working Papers real PDFs (raw PDFs cached by doc_hash), read through `pdf_preprocess`
  (Tesseract OSD rotation + 300 DPI render, then anymd Markdown); `pypdf` text when those tools are missing
"""

from __future__ import annotations

import csv
import io
import re
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone

import polars as pl
import xlrd
from bs4 import BeautifulSoup
from pypdf import PdfReader

from .. import normalize as norm
from .. import pdf_preprocess as pdfprep
from .. import store
from . import http, sec, vnd

EXTRACTOR_VERSION = "data-harness/0.1"
WEB_HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"}


# ---------------------------------------------------------------------------------------------- 12. commodity_fundamentals (EIA)
EIA_PETROLEUM_SERIES: list[tuple[str, str, str, str]] = [
    # (series_code, commodity, metric, canonical_unit)
    ("WCRSTUS1", "crude_oil", "us_commercial_crude_stocks", "thousand_barrels"),
    ("W_EPC0_SAX_YCUOK_MBBL", "crude_oil", "cushing_crude_stocks", "thousand_barrels"),
    ("WGTSTUS1", "gasoline", "us_gasoline_stocks", "thousand_barrels"),
    ("WDISTUS1", "distillate", "us_distillate_stocks", "thousand_barrels"),
    ("WCRFPUS2", "crude_oil", "us_crude_field_production", "thousand_barrels_per_day"),
    ("WPULEUS3", "crude_oil", "us_refinery_utilization", "percent"),
]


def commodity_fundamentals_eia(log=print) -> pl.DataFrame:
    """Download and normalize official EIA Weekly Petroleum Status & Natural Gas Storage XLS files."""
    rows: list[dict] = []
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    # 1. Petroleum XLS files
    for code, comm, metric, unit in EIA_PETROLEUM_SERIES:
        url = f"https://www.eia.gov/dnav/pet/hist_xls/{code}w.xls"
        try:
            r = http.get(url, headers=WEB_HEADERS, timeout=30, retries=2)
            doc_hash, _ = norm.save_raw_artifact("eia", r.content, "xls")
            wb = xlrd.open_workbook(file_contents=r.content)
            sh = wb.sheet_by_index(1)
        except Exception as e:
            log(f"    ! eia {code}: {e}")
            continue
        for row_idx in range(3, sh.nrows):
            d_raw = sh.cell_value(row_idx, 0)
            v_raw = sh.cell_value(row_idx, 1)
            if not d_raw or v_raw == "" or v_raw is None:
                continue
            try:
                y, m, d, *_ = xlrd.xldate_as_tuple(float(d_raw), wb.datemode)
                pe = date(y, m, d)
                val = float(v_raw)
            except Exception:
                continue
            # EIA Weekly Petroleum Status Report is released on Wednesday 10:30 AM America/New_York (5 days after Friday period_end)
            rel_d = pe + timedelta(days=5)
            avail = norm.parse_datetime_utc(f"{rel_d.isoformat()} 10:30:00", tz="America/New_York")
            if avail is None or avail > now_utc:
                continue
            rows.append({
                "market": "us", "commodity": comm, "metric": metric, "period_end": pe, "available_at": avail,
                "value": val, "unit": unit, "raw_unit": unit, "unit_multiplier": 1.0,
                "agency": "EIA", "source": "eia", "source_url": url, "doc_hash": doc_hash,
                "extraction_method": "xlsx_parser", "extractor_version": EXTRACTOR_VERSION,
            })

    # 2. Natural gas storage history XLS (`ngshistory.xls`)
    ngs_url = "https://ir.eia.gov/ngs/ngshistory.xls"
    try:
        r = http.get(ngs_url, headers=WEB_HEADERS, timeout=30, retries=2)
        doc_hash, _ = norm.save_raw_artifact("eia", r.content, "xls")
        wb = xlrd.open_workbook(file_contents=r.content)
        sh = wb.sheet_by_index(0)
        # Find header row containing "Total Lower 48"
        hdr_row = None
        tot_col = None
        for ri in range(min(15, sh.nrows)):
            vals = [str(sh.cell_value(ri, ci)).strip().lower() for ci in range(sh.ncols)]
            for ci, v in enumerate(vals):
                if "total lower 48" in v:
                    hdr_row, tot_col = ri, ci
                    break
            if hdr_row is not None:
                break
        if hdr_row is not None and tot_col is not None:
            for ri in range(hdr_row + 1, sh.nrows):
                d_raw = sh.cell_value(ri, 0)
                v_raw = sh.cell_value(ri, tot_col)
                if not d_raw or v_raw == "" or v_raw is None:
                    continue
                try:
                    y, m, d, *_ = xlrd.xldate_as_tuple(float(d_raw), wb.datemode)
                    pe = date(y, m, d)
                    val = float(v_raw)
                except Exception:
                    continue
                # EIA Weekly Natural Gas Storage Report is released Thursday 10:30 AM ET (6 days after Friday period_end)
                rel_d = pe + timedelta(days=6)
                avail = norm.parse_datetime_utc(f"{rel_d.isoformat()} 10:30:00", tz="America/New_York")
                if avail is None or avail > now_utc:
                    continue
                rows.append({
                    "market": "us", "commodity": "natural_gas", "metric": "us_lower48_working_gas_storage",
                    "period_end": pe, "available_at": avail, "value": val, "unit": "bcf",
                    "raw_unit": "bcf", "unit_multiplier": 1.0, "agency": "EIA", "source": "eia",
                    "source_url": ngs_url, "doc_hash": doc_hash,
                    "extraction_method": "xlsx_parser", "extractor_version": EXTRACTOR_VERSION,
                })
    except Exception as e:
        log(f"    ! eia ngs: {e}")

    log(f"    commodity_fundamentals (us EIA): {len(rows):,} weekly observations")
    if not rows:
        return pl.DataFrame()
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "commodity", "metric", "period_end", "available_at"], keep="last")


# ---------------------------------------------------------------------------------------------- 13. options_summary_1d
def options_summary_cboe(log=print) -> pl.DataFrame:
    """Download CBOE VIX term structure (VIX, VIX9D, VIX3M, VIX6M) and Total/Equity/Index Put-Call Ratio CSVs."""
    rows: list[dict] = []
    today = date.today()
    vix_files = [
        ("VIX", "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv"),
        ("VIX9D", "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX9D_History.csv"),
        ("VIX3M", "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX3M_History.csv"),
        ("VIX6M", "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX6M_History.csv"),
    ]
    for sym, url in vix_files:
        try:
            r = http.get(url, headers=WEB_HEADERS, timeout=30, retries=2)
            reader = csv.DictReader(io.StringIO(r.text))
            for rec in reader:
                try:
                    dt = norm.parse_date(rec.get("DATE"))
                    cl = norm.parse_accounting_number(rec.get("CLOSE"))
                except ValueError:
                    continue
                if dt is None or cl is None or dt > today or cl < 0:
                    continue
                rows.append({
                    "market": "us", "symbol": sym, "date": dt,
                    "iv_open": norm.parse_accounting_number(rec.get("OPEN")),
                    "iv_high": norm.parse_accounting_number(rec.get("HIGH")),
                    "iv_low": norm.parse_accounting_number(rec.get("LOW")),
                    "iv_close": cl, "put_volume": None, "call_volume": None, "total_volume": None,
                    "put_call_ratio": None, "open_interest": None, "basis_pct": None,
                    "source": "cboe", "source_url": url, "extraction_method": "api", "extractor_version": EXTRACTOR_VERSION,
                })
        except Exception as e:
            log(f"    ! cboe {sym}: {e}")

    pcr_files = [
        ("CBOE_TOTAL", "https://cdn.cboe.com/resources/options/volume_and_call_put_ratios/totalpc.csv"),
        ("CBOE_EQUITY", "https://cdn.cboe.com/resources/options/volume_and_call_put_ratios/equitypc.csv"),
        ("CBOE_INDEX", "https://cdn.cboe.com/resources/options/volume_and_call_put_ratios/indexpc.csv"),
    ]
    for sym, url in pcr_files:
        try:
            r = http.get(url, headers=WEB_HEADERS, timeout=30, retries=2)
            lines = r.text.splitlines()
            hdr_i = next((i for i, l in enumerate(lines[:10]) if l.upper().startswith("DATE,")), None)
            if hdr_i is None:
                continue
            reader = csv.DictReader(lines[hdr_i:])
            for rec in reader:
                try:
                    dt = norm.parse_date(rec.get("DATE"))
                    pcr = norm.parse_accounting_number(rec.get("P/C Ratio"))
                    puts = norm.parse_accounting_number(rec.get("PUTS"))
                    calls = norm.parse_accounting_number(rec.get("CALLS"))
                    tot = norm.parse_accounting_number(rec.get("TOTAL"))
                except ValueError:
                    continue
                if dt is None or dt > today or (pcr is not None and pcr < 0):
                    continue
                rows.append({
                    "market": "us", "symbol": sym, "date": dt,
                    "iv_open": None, "iv_high": None, "iv_low": None, "iv_close": None,
                    "put_volume": puts, "call_volume": calls, "total_volume": tot,
                    "put_call_ratio": pcr, "open_interest": None, "basis_pct": None,
                    "source": "cboe", "source_url": url, "extraction_method": "api", "extractor_version": EXTRACTOR_VERSION,
                })
        except Exception as e:
            log(f"    ! cboe {sym}: {e}")
    log(f"    options_summary_1d (us CBOE): {len(rows):,} rows")
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "symbol", "date"], keep="last") if rows else pl.DataFrame()


def options_summary_deribit(log=print) -> pl.DataFrame:
    """Download Deribit daily BTC & ETH DVOL implied volatility index history."""
    rows: list[dict] = []
    end_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    start_ms = int(datetime(2021, 3, 24, tzinfo=timezone.utc).timestamp() * 1000)
    today = datetime.now(timezone.utc).date()
    for ccy in ("BTC", "ETH"):
        cur = start_ms
        while cur < end_ms:
            nxt = min(cur + 365 * 86400 * 1000, end_ms)
            url = f"https://www.deribit.com/api/v2/public/get_volatility_index_data?currency={ccy}&start_timestamp={cur}&end_timestamp={nxt}&resolution=1D"
            try:
                j = http.get_json(url, timeout=20, retries=2)
                data = (j.get("result") or {}).get("data") or []
            except Exception as e:
                log(f"    ! deribit {ccy}: {e}")
                break
            for pt in data:
                if len(pt) < 5:
                    continue
                dt = datetime.fromtimestamp(pt[0] / 1000, tz=timezone.utc).date()
                if dt >= today:
                    continue
                rows.append({
                    "market": "crypto", "symbol": f"{ccy}_DVOL", "date": dt,
                    "iv_open": float(pt[1]), "iv_high": float(pt[2]), "iv_low": float(pt[3]), "iv_close": float(pt[4]),
                    "put_volume": None, "call_volume": None, "total_volume": None, "put_call_ratio": None,
                    "open_interest": None, "basis_pct": None, "source": "deribit", "source_url": url,
                    "extraction_method": "api", "extractor_version": EXTRACTOR_VERSION,
                })
            cur = nxt + 86400 * 1000
            time.sleep(0.15)
    log(f"    options_summary_1d (crypto Deribit DVOL): {len(rows):,} rows")
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "symbol", "date"], keep="last") if rows else pl.DataFrame()


def options_summary_vn30f(log=print) -> pl.DataFrame:
    """Compute Vietnam VN30F1M daily volume and basis vs VN30 spot from existing lake tables."""
    if not (store.partition_files("future_ohlcv_1d") and store.partition_files("index_ohlcv_1d")):
        return pl.DataFrame()
    fut = store.load("future_ohlcv_1d", market="vn", symbols="VN30F1M").select("date", pl.col("close").alias("fut_close"), "volume")
    spot = store.load("index_ohlcv_1d", market="vn", symbols="VN30").select("date", pl.col("close").alias("spot_close"))
    j = fut.join(spot, on="date", how="inner").filter(pl.col("spot_close") > 0)
    if j.is_empty():
        return pl.DataFrame()
    df = j.select(
        pl.lit("vn").alias("market"), pl.lit("VN30F1M").alias("symbol"), "date",
        pl.lit(None, dtype=pl.Float64).alias("iv_open"), pl.lit(None, dtype=pl.Float64).alias("iv_high"),
        pl.lit(None, dtype=pl.Float64).alias("iv_low"), pl.lit(None, dtype=pl.Float64).alias("iv_close"),
        pl.lit(None, dtype=pl.Float64).alias("put_volume"), pl.lit(None, dtype=pl.Float64).alias("call_volume"),
        pl.col("volume").cast(pl.Float64).alias("total_volume"),
        pl.lit(None, dtype=pl.Float64).alias("put_call_ratio"),
        pl.lit(None, dtype=pl.Float64).alias("open_interest"),
        ((pl.col("fut_close") / pl.col("spot_close") - 1.0) * 100.0).alias("basis_pct"),
        pl.lit("vndirect").alias("source"),
        pl.lit("https://dchart-api.vndirect.com.vn/dchart/history").alias("source_url"),
        pl.lit("api").alias("extraction_method"), pl.lit(EXTRACTOR_VERSION).alias("extractor_version"),
    )
    log(f"    options_summary_1d (vn VN30F1M): {df.height:,} rows")
    return df


def options_summary_1d(log=print) -> pl.DataFrame:
    frames = [df for df in (options_summary_cboe(log=log), options_summary_deribit(log=log), options_summary_vn30f(log=log)) if not df.is_empty()]
    return pl.concat(frames, how="diagonal_relaxed") if frames else pl.DataFrame()


# ---------------------------------------------------------------------------------------------- 14. crypto_derivatives_1d
CRYPTO_DERIV_SYMS = [
    "BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "DOGEUSDT", "ADAUSDT", "AVAXUSDT",
    "LINKUSDT", "DOTUSDT", "SUIUSDT", "LTCUSDT", "UNIUSDT", "APTUSDT", "ARBUSDT", "OPUSDT",
]


def crypto_derivatives_1d(log=print) -> pl.DataFrame:
    """Download daily crypto derivatives positioning from Binance, OKX, and Bybit public APIs."""
    rows: list[dict] = []
    today = datetime.now(timezone.utc).date()

    # 1. Binance USD-M futures OI + global LSR + top trader position ratio
    for sym in CRYPTO_DERIV_SYMS:
        oi_url = f"https://fapi.binance.com/futures/data/openInterestHist?symbol={sym}&period=1d&limit=30"
        lsr_url = f"https://fapi.binance.com/futures/data/globalLongShortAccountRatio?symbol={sym}&period=1d&limit=30"
        top_url = f"https://fapi.binance.com/futures/data/topLongShortPositionRatio?symbol={sym}&period=1d&limit=30"
        try:
            oi_data = http.get_json(oi_url, timeout=15, retries=2) or []
            lsr_data = http.get_json(lsr_url, timeout=15, retries=2) or []
            top_data = http.get_json(top_url, timeout=15, retries=2) or []
        except Exception:
            continue
        by_dt: dict[date, dict] = {}
        for x in oi_data:
            dt = datetime.fromtimestamp(int(x["timestamp"]) / 1000, tz=timezone.utc).date()
            if dt >= today:
                continue
            by_dt[dt] = {
                "market": "crypto", "symbol": sym, "date": dt,
                "open_interest": float(x["sumOpenInterest"]),
                "open_interest_value": float(x["sumOpenInterestValue"]),
                "long_short_ratio": None, "top_trader_long_short_ratio": None, "basis_pct": None,
                "currency": "USDT", "source": "binance", "source_url": oi_url,
                "extraction_method": "api", "extractor_version": EXTRACTOR_VERSION,
            }
        for x in lsr_data:
            dt = datetime.fromtimestamp(int(x["timestamp"]) / 1000, tz=timezone.utc).date()
            if dt in by_dt:
                by_dt[dt]["long_short_ratio"] = float(x["longShortRatio"])
        for x in top_data:
            dt = datetime.fromtimestamp(int(x["timestamp"]) / 1000, tz=timezone.utc).date()
            if dt in by_dt:
                by_dt[dt]["top_trader_long_short_ratio"] = float(x["longShortRatio"])
        rows.extend(by_dt.values())
        time.sleep(0.1)

    # 2. OKX perpetual swaps daily OI
    for base in ("BTC", "ETH", "SOL", "XRP", "DOGE", "BNB"):
        inst = f"{base}-USDT-SWAP"
        url = f"https://www.okx.com/api/v5/rubik/stat/contracts/open-interest-history?instId={inst}&period=1D&limit=100"
        try:
            j = http.get_json(url, timeout=15, retries=2)
            for rec in j.get("data") or []:
                dt = datetime.fromtimestamp(int(rec[0]) / 1000, tz=timezone.utc).date()
                if dt >= today:
                    continue
                rows.append({
                    "market": "crypto", "symbol": inst, "date": dt,
                    "open_interest": float(rec[2]), "open_interest_value": float(rec[3]),
                    "long_short_ratio": None, "top_trader_long_short_ratio": None, "basis_pct": None,
                    "currency": "USDT", "source": "okx", "source_url": url,
                    "extraction_method": "api", "extractor_version": EXTRACTOR_VERSION,
                })
        except Exception:
            continue
        time.sleep(0.1)

    # 3. Bybit linear perpetuals daily OI & account ratio
    for sym in ("BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT"):
        oi_url = f"https://api.bybit.com/v5/market/open-interest?category=linear&symbol={sym}&intervalTime=1d&limit=100"
        ar_url = f"https://api.bybit.com/v5/market/account-ratio?category=linear&symbol={sym}&period=1d&limit=100"
        try:
            oi_list = (http.get_json(oi_url, timeout=15, retries=2).get("result") or {}).get("list") or []
            ar_list = (http.get_json(ar_url, timeout=15, retries=2).get("result") or {}).get("list") or []
        except Exception:
            continue
        ar_map: dict[date, float] = {}
        for x in ar_list:
            dt = datetime.fromtimestamp(int(x["timestamp"]) / 1000, tz=timezone.utc).date()
            buy_r, sell_r = float(x.get("buyRatio") or 0), float(x.get("sellRatio") or 0)
            if sell_r > 0:
                ar_map[dt] = buy_r / sell_r
        for x in oi_list:
            dt = datetime.fromtimestamp(int(x["timestamp"]) / 1000, tz=timezone.utc).date()
            if dt >= today:
                continue
            rows.append({
                "market": "crypto", "symbol": f"{sym}:BYBIT", "date": dt,
                "open_interest": float(x["openInterest"]), "open_interest_value": None,
                "long_short_ratio": ar_map.get(dt), "top_trader_long_short_ratio": None, "basis_pct": None,
                "currency": "USDT", "source": "bybit", "source_url": oi_url,
                "extraction_method": "api", "extractor_version": EXTRACTOR_VERSION,
            })
        time.sleep(0.1)

    log(f"    crypto_derivatives_1d (Binance/OKX/Bybit): {len(rows):,} rows")
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "symbol", "date"], keep="last") if rows else pl.DataFrame()


# ---------------------------------------------------------------------------------------------- 11. filing_documents (SEC HTML sections)
_SEC_ITEM_MAP = {
    "2.02": ("item_2_02", "Item 2.02 Results of Operations and Financial Condition"),
    "1.01": ("item_1_01", "Item 1.01 Entry into a Material Definitive Agreement"),
    "5.02": ("item_5_02", "Item 5.02 Departure/Election of Directors or Principal Officers"),
}


def _extract_8k_sections(html_text: str, items_str: str | None) -> list[tuple[str, str, str]]:
    """Extract clean structured text sections from an SEC 8-K HTML filing."""
    soup = BeautifulSoup(html_text, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    full_txt = re.sub(r"\s+", " ", soup.get_text(" ", strip=True)).strip()
    if len(full_txt) < 80:
        return []
    out: list[tuple[str, str, str]] = []
    codes = [c.strip() for c in (items_str or "").split(",") if c.strip() in _SEC_ITEM_MAP]
    for code in codes:
        sec_id, sec_title = _SEC_ITEM_MAP[code]
        m = re.search(rf"Item\s+{re.escape(code)}\b", full_txt, re.I)
        if m:
            start = m.start()
            m_next = re.search(r"Item\s+[1-9]\.\d{2}\b|SIGNATURE[S]?\b", full_txt[start + 15:], re.I)
            end = start + 15 + m_next.start() if m_next else start + 30000
            chunk = full_txt[start:min(end, start + 60000)].strip()
            if len(chunk) >= 60:
                out.append((sec_id, sec_title, chunk))
    if not out:
        sec_id, sec_title = _SEC_ITEM_MAP.get(codes[0], ("body", "8-K Filing Body")) if codes else ("body", "8-K Filing Body")
        out.append((sec_id, sec_title, full_txt[:60000]))
    return out


def _extract_10k_sections(html_text: str) -> list[tuple[str, str, str]]:
    """Extract Item 1A Risk Factors, Item 7 MD&A, and Debt Footnote from an SEC 10-K/10-Q HTML filing."""
    soup = BeautifulSoup(html_text, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    full_txt = re.sub(r"\s+", " ", soup.get_text(" ", strip=True)).strip()
    if len(full_txt) < 500:
        return []
    out: list[tuple[str, str, str]] = []
    patterns = [
        ("item_1a_risk_factors", "Item 1A Risk Factors", r"Item\s+1A\.?\s+Risk\s+Factors"),
        ("item_7_mda", "Item 7 Management's Discussion and Analysis", r"Item\s+7\.?\s+Management.{0,15}Discussion"),
        ("debt_footnote", "Debt Footnote", r"Note\s+\d+[\.\s:\-—]+(?:Long[\-\s]Term\s+)?Debt\b"),
    ]
    for sec_id, sec_title, pat in patterns:
        matches = list(re.finditer(pat, full_txt, re.I))
        if not matches:
            continue
        # Skip Table of Contents match by picking the last match before 85% of the document (or second match if >=2)
        m = matches[1] if len(matches) >= 2 else matches[0]
        chunk = full_txt[m.start():m.start() + 35000].strip()
        if len(chunk) >= 200:
            out.append((sec_id, sec_title, chunk))
    return out


def filing_documents_sec(max_8k: int = 45, max_10k: int = 12, log=print) -> pl.DataFrame:
    """Download and extract structured sections from real SEC 8-K and 10-K HTML filings."""
    rows: list[dict] = []
    # 1. Recent 8-K Item 2.02 / 1.01 / 5.02 filings from existing `filings` table
    if store.partition_files("filings"):
        f8k = (
            store.scan("filings", market="us")
            .filter(pl.col("items").is_not_null() & pl.col("items").str.contains("2.02|1.01|5.02") & pl.col("url").str.ends_with(".htm"))
            .sort("available_at", descending=True)
            .head(max_8k)
            .collect()
        )
        for r in f8k.iter_rows(named=True):
            url = r["url"]
            try:
                resp = http.get(url, headers=sec.SEC_HEADERS, timeout=25, retries=2)
                doc_hash, _ = norm.save_raw_artifact("sec_edgar", resp.content, "html")
                secs = _extract_8k_sections(resp.text, r["items"])
                for sec_id, sec_title, txt in secs:
                    rows.append({
                        "market": "us", "symbol": r["symbol"], "cik": r["cik"], "accession": r["accession"],
                        "form": r["form"], "section": sec_id, "report_date": r["report_date"],
                        "available_at": r["available_at"], "title": sec_title, "text": txt,
                        "source": "sec_edgar", "source_url": url, "doc_hash": doc_hash,
                        "extraction_method": "html_parser", "extractor_version": EXTRACTOR_VERSION,
                    })
            except Exception:
                pass
            time.sleep(0.12)

    # 2. Recent 10-K filings for mega-cap US issuers (Item 1A Risk Factors, Item 7 MD&A, Debt Footnote)
    ciks = sec.cik_map()
    mega = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "JPM", "XOM", "JNJ", "WMT", "V", "PG"][:max_10k]
    for sym in mega:
        cik = ciks.get(sym)
        if not cik:
            continue
        try:
            sub = http.get_json(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", headers=sec.SEC_HEADERS, timeout=30)
            rec = sub.get("filings", {}).get("recent", {})
            for form, acc, doc, rdate, acpt in zip(
                rec.get("form", []), rec.get("accessionNumber", []), rec.get("primaryDocument", []),
                rec.get("reportDate", []), rec.get("acceptanceDateTime", []),
            ):
                if form != "10-K" or not doc or not doc.lower().endswith(".htm"):
                    continue
                url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{doc}"
                resp = http.get(url, headers=sec.SEC_HEADERS, timeout=45, retries=2)
                doc_hash, _ = norm.save_raw_artifact("sec_edgar", resp.content, "html")
                avail = norm.parse_datetime_utc(acpt) if acpt else None
                rd = norm.parse_date(rdate) if rdate else None
                for sec_id, sec_title, txt in _extract_10k_sections(resp.text):
                    rows.append({
                        "market": "us", "symbol": sym, "cik": cik, "accession": acc,
                        "form": form, "section": sec_id, "report_date": rd, "available_at": avail,
                        "title": sec_title, "text": txt, "source": "sec_edgar", "source_url": url,
                        "doc_hash": doc_hash, "extraction_method": "html_parser", "extractor_version": EXTRACTOR_VERSION,
                    })
                break
        except Exception:
            pass
        time.sleep(0.15)

    log(f"    filing_documents (us SEC 8-K/10-K): {len(rows):,} extracted sections")
    return pl.DataFrame(rows, infer_schema_length=None).unique(["market", "accession", "section"], keep="first") if rows else pl.DataFrame()


# ---------------------------------------------------------------------------------------------- 15a. news_articles
def _rss_entries(xml_bytes: bytes) -> list[dict]:
    out = []
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return out
    for el in root.iter():
        tag = el.tag.split("}", 1)[-1].lower()
        if tag not in ("item", "entry"):
            continue
        d: dict[str, str] = {}
        for ch in el:
            ctag = ch.tag.split("}", 1)[-1].lower()
            if ctag == "link":
                href = ch.attrib.get("href") or (ch.text or "").strip()
                if href:
                    d["link"] = href
            elif ch.text and ch.text.strip():
                d.setdefault(ctag, ch.text.strip())
        if d.get("title"):
            out.append(d)
    return out


def news_articles(log=print) -> pl.DataFrame:
    """Collect official press releases and market news from SEC, CFTC, HKEX, JPX, ECB, BoE, BoJ RSS + VNDirect news API."""
    feeds = [
        ("sec_edgar", "us", "America/New_York", "en", "https://www.sec.gov/news/pressreleases.rss", sec.SEC_HEADERS),
        ("cftc", "us", "America/New_York", "en", "https://www.cftc.gov/RSS/RSSGP/rssgp.xml", WEB_HEADERS),
        ("hkex", "hk", "Asia/Hong_Kong", "en", "https://www.hkex.com.hk/Services/RSS-Feeds/News-Releases?sc_lang=en", WEB_HEADERS),
        ("jpx", "jp", "Asia/Tokyo", "en", "https://www.jpx.co.jp/english/rss/markets_news.xml", WEB_HEADERS),
        ("ecb", "eu", "Europe/Berlin", "en", "https://www.ecb.europa.eu/rss/press.html", WEB_HEADERS),
        ("boe", "gb", "Europe/London", "en", "https://www.bankofengland.co.uk/rss/news", WEB_HEADERS),
        ("boj", "jp", "Asia/Tokyo", "en", "https://www.boj.or.jp/en/rss/whatsnew.xml", WEB_HEADERS),
    ]
    rows: list[dict] = []
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    for src, mkt, tz_name, lang, url, hdrs in feeds:
        try:
            r = http.get(url, headers=hdrs, timeout=25, retries=2)
            doc_hash, _ = norm.save_raw_artifact(src, r.content, "xml")
            entries = _rss_entries(r.content)
        except Exception as e:
            log(f"    ! news {src}: {e}")
            continue
        for it in entries:
            pub = it.get("pubdate") or it.get("date") or it.get("updated")
            try:
                avail = norm.parse_datetime_utc(pub, tz=tz_name) if pub else None
            except ValueError:
                avail = None
            if avail is None or avail > now_utc:
                continue
            link = it.get("link") or url
            aid = it.get("guid") or norm.sha256_bytes(f"{src}|{link}|{it['title']}".encode())[:24]
            aid = re.sub(r"[^A-Za-z0-9_.\-:/]+", "_", aid)[:120]
            summary = BeautifulSoup(it.get("description") or it.get("summary") or "", "html.parser").get_text(" ", strip=True) or None
            rows.append({
                "source": src, "article_id": aid, "market": mkt, "date": avail.date(), "available_at": avail,
                "title": it["title"][:400], "summary": summary[:2000] if summary else None,
                "text": summary, "url": link, "lang": lang, "tags": it.get("category"),
                "doc_hash": doc_hash, "extraction_method": "api", "extractor_version": EXTRACTOR_VERSION,
            })

    # VNDirect market news & exchange disclosures
    try:
        vnd_items = vnd._rows("news", "newsGroup:disclosure", 200, log) or []
        for it in vnd_items:
            nid = str(it.get("newsId") or "").strip()
            nd = it.get("newsDate")
            nt = it.get("newsTime") or "09:00:00"
            if not nid or not nd:
                continue
            try:
                avail = norm.parse_datetime_utc(f"{nd} {nt}", tz="Asia/Ho_Chi_Minh")
            except ValueError:
                continue
            if avail is None or avail > now_utc:
                continue
            title = (it.get("newsTitle") or "").strip()
            if not title:
                continue
            body = BeautifulSoup(it.get("newsContent") or it.get("newsAbstract") or "", "html.parser").get_text(" ", strip=True) or None
            rows.append({
                "source": "vndirect", "article_id": nid, "market": "vn", "date": avail.date(), "available_at": avail,
                "title": title[:400], "summary": (it.get("newsAbstract") or "")[:1000] or None,
                "text": body[:10000] if body else None,
                "url": it.get("newsUrl") or it.get("dstockUrl"),
                "lang": (it.get("locale") or "vi").lower(),
                "tags": it.get("tagCodes") or it.get("newsType"),
                "doc_hash": None, "extraction_method": "api", "extractor_version": EXTRACTOR_VERSION,
            })
    except Exception as e:
        log(f"    ! news vndirect: {e}")

    log(f"    news_articles: {len(rows):,} articles")
    return pl.DataFrame(rows, infer_schema_length=None).unique(["source", "article_id"], keep="first") if rows else pl.DataFrame()


# ---------------------------------------------------------------------------------------------- 15b. research_reports (World Bank & BIS PDFs)
def _pypdf_text(pdf_bytes: bytes, max_pages: int, max_chars: int) -> tuple[str, int]:
    reader = PdfReader(io.BytesIO(pdf_bytes))
    n_pages = len(reader.pages)
    chunks: list[str] = []
    total = 0
    for page in reader.pages[:max_pages]:
        try:
            t = page.extract_text() or ""
        except Exception:
            t = ""
        t = re.sub(r"\s+", " ", t).strip()
        if t:
            chunks.append(t)
            total += len(t)
            if total >= max_chars:
                break
    return ("\n\n".join(chunks))[:max_chars], n_pages


_PDF_FALLBACK = {"extraction_method": "pdf_parser", "extractor_version": f"{EXTRACTOR_VERSION} pypdf"}


def _extract_pdf_text(pdf_bytes: bytes, max_pages: int = 12, max_chars: int = 50000, log=print) -> tuple[str, int, dict]:
    """Text of the first `max_pages` pages: pdf_preprocess (upright, 300 DPI) + anymd Markdown; pypdf when that fails.

    Returns (text, page_count, provenance) where provenance carries `extraction_method` and `extractor_version`.
    """
    try:
        md, n_pages, prov = pdfprep.pdf_bytes_to_markdown(pdf_bytes, max_pages=max_pages, images="none")
        text = re.sub(r"<!--\s*(?:OCR text|image[^>]*)\s*-->\n?", "", md)
        text = re.sub(r"\n{3,}", "\n\n", text).strip()
        if text:
            return text[:max_chars], n_pages, {k: prov[k] for k in ("extraction_method", "extractor_version")}
    except Exception as e:  # noqa: BLE001 - any failure of the external tools falls back to pypdf
        log(f"    ! pdf_preprocess/anymd unavailable ({e}); falling back to pypdf")
    text, n_pages = _pypdf_text(pdf_bytes, max_pages, max_chars)
    return text, n_pages, dict(_PDF_FALLBACK)


def research_reports_worldbank(limit: int = 12, log=print) -> pl.DataFrame:
    """Download public World Bank Policy Research Working Papers & Commodity Markets Outlooks PDFs and extract text via pypdf."""
    url = f"https://search.worldbank.org/api/v2/wds?format=json&rows={limit}&docty=Policy+Research+Working+Paper&srt=docdt&order=desc"
    try:
        j = http.get_json(url, headers=WEB_HEADERS, timeout=30, retries=2)
    except Exception as e:
        log(f"    ! worldbank_docs: {e}")
        return pl.DataFrame()
    rows: list[dict] = []
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    for key, d in (j.get("documents") or {}).items():
        if not isinstance(d, dict) or "id" not in d:
            continue
        rid = str(d["id"])
        pdf_url = d.get("pdfurl")
        docdt = d.get("docdt")
        if not pdf_url or not docdt:
            continue
        pdf_url = pdf_url.replace("http://", "https://")
        try:
            avail = norm.parse_datetime_utc(docdt)
        except ValueError:
            continue
        if avail is None or avail > now_utc:
            continue
        try:
            pr = http.get(pdf_url, headers=WEB_HEADERS, timeout=45, retries=2)
            if not pr.content.startswith(b"%PDF"):
                continue
            doc_hash, _ = norm.save_raw_artifact("worldbank_docs", pr.content, "pdf")
            txt, pages, prov = _extract_pdf_text(pr.content, log=log)
        except Exception:
            continue
        title = re.sub(r"\s+", " ", str(d.get("display_title") or "")).strip()
        authors = d.get("authr")
        if isinstance(authors, dict):
            authors = ", ".join(str(v) for v in authors.values())
        abstract = None
        if isinstance(d.get("abstracts"), dict):
            abstract = str(d["abstracts"].get("cdata!") or "").strip()[:2000] or None
        rows.append({
            "source": "worldbank_docs", "report_id": rid, "market": "global",
            "date": avail.date(), "available_at": avail, "title": title[:400],
            "author": str(authors)[:300] if authors else None,
            "doc_type": str(d.get("docty") or "working_paper"),
            "summary": abstract or (txt[:600] if txt else None),
            "text": txt or None, "page_count": pages, "url": pdf_url,
            "lang": "en", "tags": "worldbank,macro,working_paper",
            "doc_hash": doc_hash, **prov,
        })
        time.sleep(0.15)
    log(f"    research_reports (worldbank_docs PDFs): {len(rows):,} reports")
    return pl.DataFrame(rows, infer_schema_length=None).unique(["source", "report_id"], keep="first") if rows else pl.DataFrame()


def research_reports_bis(limit: int = 12, log=print) -> pl.DataFrame:
    """Download public BIS Working Papers PDFs from BIS RSS and extract text via pypdf."""
    rss_url = "https://www.bis.org/doclist/wppubls.rss"
    try:
        r = http.get(rss_url, headers=WEB_HEADERS, timeout=30, retries=2)
        entries = _rss_entries(r.content)
    except Exception as e:
        log(f"    ! bis wp rss: {e}")
        return pl.DataFrame()
    rows: list[dict] = []
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    for it in entries[:limit]:
        link = it.get("link") or ""
        m = re.search(r"(work\d+)\.htm", link)
        if not m:
            continue
        rid = m.group(1)
        pdf_url = f"https://www.bis.org/publ/{rid}.pdf"
        pub = it.get("date") or it.get("pubdate") or it.get("updated")
        try:
            avail = norm.parse_datetime_utc(pub, tz="Europe/Zurich") if pub else None
        except ValueError:
            avail = None
        if avail is None or avail > now_utc:
            continue
        try:
            pr = http.get(pdf_url, headers=WEB_HEADERS, timeout=45, retries=2)
            if not pr.content.startswith(b"%PDF"):
                continue
            doc_hash, _ = norm.save_raw_artifact("bis", pr.content, "pdf")
            txt, pages, prov = _extract_pdf_text(pr.content, log=log)
        except Exception:
            continue
        summary = BeautifulSoup(it.get("description") or "", "html.parser").get_text(" ", strip=True) or None
        rows.append({
            "source": "bis", "report_id": rid, "market": "global",
            "date": avail.date(), "available_at": avail, "title": it["title"][:400],
            "author": it.get("creator"), "doc_type": "working_paper",
            "summary": summary[:2000] if summary else (txt[:600] if txt else None),
            "text": txt or None, "page_count": pages, "url": pdf_url,
            "lang": "en", "tags": "bis,central_bank,working_paper",
            "doc_hash": doc_hash, **prov,
        })
        time.sleep(0.15)
    log(f"    research_reports (bis PDFs): {len(rows):,} reports")
    return pl.DataFrame(rows, infer_schema_length=None).unique(["source", "report_id"], keep="first") if rows else pl.DataFrame()


def research_reports(log=print) -> pl.DataFrame:
    frames = [df for df in (research_reports_worldbank(log=log), research_reports_bis(log=log)) if not df.is_empty()]
    return pl.concat(frames, how="diagonal_relaxed") if frames else pl.DataFrame()
