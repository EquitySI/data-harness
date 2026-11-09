"""SEC EDGAR: ticker -> CIK, 8-K index, and XBRL company facts (financial statements WITH the filing acceptance time)."""

from __future__ import annotations

import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime

import polars as pl

from . import http

# SEC fair access wants a contact in the User-Agent. Default is a generic client string; DH_SEC_CONTACT (data-skill credential, optional) overrides it.
CONTACT = os.environ.get("DH_SEC_CONTACT") or "research@data-harness.invalid"
SEC_HEADERS = {"User-Agent": f"data-harness/0.1 ({CONTACT})"}


def cik_map() -> dict[str, int]:
    j = http.get_json("https://www.sec.gov/files/company_tickers.json", headers=SEC_HEADERS)
    return {v["ticker"].upper(): int(v["cik_str"]) for v in j.values()}


def _submission_blocks(cik: int, since: str) -> list[dict]:
    try:
        sub = http.get_json(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", headers=SEC_HEADERS, timeout=90)
    except Exception:
        return []
    blocks = [sub["filings"]["recent"]]
    for extra in sub["filings"].get("files", []):
        if extra.get("filingTo", "9999") >= since:
            try:
                blocks.append(http.get_json(f"https://data.sec.gov/submissions/{extra['name']}", headers=SEC_HEADERS, timeout=90))
            except Exception:
                pass
    return blocks


def acceptance_times(cik: int, since: str = "2009-01-01") -> dict[str, datetime]:
    """accession number -> exact EDGAR acceptance instant (UTC, naive) for every filing since `since`."""
    out = {}
    for blk in _submission_blocks(cik, since):
        for acc, ts in zip(blk["accessionNumber"], blk["acceptanceDateTime"]):
            try:
                out[acc] = datetime.fromisoformat(ts.replace("Z", "+00:00")).replace(tzinfo=None, microsecond=0)
            except (ValueError, AttributeError):
                pass
    return out


# us-gaap tag (first match wins per standard concept) -> (standard_concept, statement, name)
CONCEPTS: list[tuple[str, str, str, str]] = [
    ("Revenues", "revenue", "income", "Revenues"),
    ("RevenueFromContractWithCustomerExcludingAssessedTax", "revenue", "income", "Revenue from contracts with customers (excl. taxes)"),
    ("SalesRevenueNet", "revenue", "income", "Sales revenue, net"),
    ("CostOfRevenue", "cost_of_revenue", "income", "Cost of revenue"),
    ("CostOfGoodsAndServicesSold", "cost_of_revenue", "income", "Cost of goods and services sold"),
    ("GrossProfit", "gross_profit", "income", "Gross profit"),
    ("ResearchAndDevelopmentExpense", "rd_expense", "income", "Research and development expense"),
    ("SellingGeneralAndAdministrativeExpense", "sga_expense", "income", "Selling, general and administrative expense"),
    ("OperatingIncomeLoss", "operating_income", "income", "Operating income (loss)"),
    ("InterestExpense", "interest_expense", "income", "Interest expense"),
    ("IncomeTaxExpenseBenefit", "income_tax", "income", "Income tax expense (benefit)"),
    ("NetIncomeLoss", "net_income", "income", "Net income (loss)"),
    ("EarningsPerShareDiluted", "eps_diluted", "income", "Earnings per share, diluted"),
    ("EarningsPerShareBasic", "eps_basic", "income", "Earnings per share, basic"),
    ("WeightedAverageNumberOfDilutedSharesOutstanding", "shares_diluted", "income", "Weighted average diluted shares"),
    ("Assets", "total_assets", "balance_sheet", "Total assets"),
    ("AssetsCurrent", "current_assets", "balance_sheet", "Total current assets"),
    ("CashAndCashEquivalentsAtCarryingValue", "cash", "balance_sheet", "Cash and cash equivalents"),
    ("InventoryNet", "inventory", "balance_sheet", "Inventory, net"),
    ("AccountsReceivableNetCurrent", "receivables", "balance_sheet", "Accounts receivable, net"),
    ("PropertyPlantAndEquipmentNet", "ppe_net", "balance_sheet", "Property, plant and equipment, net"),
    ("Goodwill", "goodwill", "balance_sheet", "Goodwill"),
    ("Liabilities", "total_liabilities", "balance_sheet", "Total liabilities"),
    ("LiabilitiesCurrent", "current_liabilities", "balance_sheet", "Total current liabilities"),
    ("LongTermDebt", "long_term_debt", "balance_sheet", "Long-term debt"),
    ("StockholdersEquity", "equity", "balance_sheet", "Total stockholders' equity"),
    ("StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest", "equity_incl_nci", "balance_sheet", "Equity incl. noncontrolling interest"),
    ("CommonStockSharesOutstanding", "shares_outstanding", "balance_sheet", "Common shares outstanding"),
    ("NetCashProvidedByUsedInOperatingActivities", "cfo", "cash_flow", "Net cash from operating activities"),
    ("NetCashProvidedByUsedInInvestingActivities", "cfi", "cash_flow", "Net cash from investing activities"),
    ("NetCashProvidedByUsedInFinancingActivities", "cff", "cash_flow", "Net cash from financing activities"),
    ("PaymentsToAcquirePropertyPlantAndEquipment", "capex", "cash_flow", "Capital expenditures (PP&E)"),
    ("PaymentsOfDividends", "dividends_paid", "cash_flow", "Dividends paid"),
    ("PaymentsForRepurchaseOfCommonStock", "buybacks", "cash_flow", "Share repurchases"),
    ("DepreciationDepletionAndAmortization", "d_and_a", "cash_flow", "Depreciation, depletion and amortization"),
]
TAGS = {t for t, *_ in CONCEPTS}
FORMS = {"10-K", "10-Q", "10-K/A", "10-Q/A", "20-F", "40-F"}


def concept_table() -> pl.DataFrame:
    return pl.DataFrame([{"market": "us", "concept": t, "statement": st, "category": None, "name_en": n, "name_local": None,
                          "display_level": None, "standard_concept": sc} for t, sc, st, n in CONCEPTS])


def company_facts(cik_by_symbol: dict[str, int], since: date = date(2009, 1, 1), workers: int = 4, log=print) -> pl.DataFrame:
    def one(item):
        sym, cik = item
        try:
            j = http.get_json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json", headers=SEC_HEADERS, timeout=120)
        except Exception:
            return []
        rows = []
        for tag, body in j.get("facts", {}).get("us-gaap", {}).items():
            if tag not in TAGS:
                continue
            for unit, items in body.get("units", {}).items():
                for i in items:
                    if i.get("form") not in FORMS or not i.get("end") or not i.get("filed"):
                        continue
                    end = date.fromisoformat(i["end"])
                    if end < since:
                        continue
                    rows.append((sym, tag, date.fromisoformat(i["start"]) if i.get("start") else None, end, i.get("fy"),
                                 (i.get("fp") or "").replace("Q4", "Q4"), i["form"], float(i["val"]), unit, date.fromisoformat(i["filed"]),
                                 i.get("accn")))
        acc = acceptance_times(cik)
        rows = [r + (acc.get(r[10]),) for r in rows]
        time.sleep(0.12)  # SEC fair access: <= 10 requests / second across the whole job
        return rows

    out = []
    items = list(cik_by_symbol.items())
    with ThreadPoolExecutor(workers) as ex:
        for n, rows in enumerate(ex.map(one, items), 1):
            out += rows
            if n % 25 == 0:
                log(f"    sec companyfacts {n}/{len(items)}")
    df = pl.DataFrame(out, schema=["symbol", "concept", "period_start", "period_end", "fiscal_year", "fiscal_period", "basis", "value", "currency",
                                   "filed_date", "accession", "accepted_at"], orient="row", infer_schema_length=None)
    if df.is_empty():
        return df
    # a fact without a fiscal period cannot be keyed, and a filing dated before the period it reports is an EDGAR data error: drop, never repair
    bad = df.filter(pl.col("fiscal_period").is_null() | (pl.col("fiscal_period") == "") | (pl.col("filed_date") < pl.col("period_end"))).height
    if bad:
        log(f"    dropped {bad:,} facts without fiscal period or filed before their period end")
        df = df.filter(~(pl.col("fiscal_period").is_null() | (pl.col("fiscal_period") == "") | (pl.col("filed_date") < pl.col("period_end"))))
    # exact EDGAR acceptance time when the submissions index has it; else the END of the filing day (conservative upper bound)
    safe = pl.col("filed_date").cast(pl.Datetime("ms")) + pl.duration(days=1)
    exact = pl.col("accepted_at").cast(pl.Datetime("ms"))
    df = df.with_columns(pl.coalesce(exact, safe).alias("available_at"), pl.coalesce(exact, pl.col("filed_date").cast(pl.Datetime("ms"))).alias("filed_at"),
                         pl.col("fiscal_year").cast(pl.Int32), pl.col("fiscal_period").replace({"": None})).drop("accepted_at")
    return df.drop("filed_date")


def filings_8k(cik_by_symbol: dict[str, int], since: str = "2016-01-01", workers: int = 4, log=print) -> pl.DataFrame:
    def one(item):
        sym, cik = item
        blocks = _submission_blocks(cik, since)
        rows = []
        for blk in blocks:
            for i, form in enumerate(blk["form"]):
                if form not in ("8-K", "8-K/A") or blk["filingDate"][i] < since:
                    continue
                acc = blk["accessionNumber"][i]
                rows.append({"market": "us", "symbol": sym, "cik": cik, "accession": acc, "form": form, "items": blk["items"][i] or None,
                             "report_date": blk["reportDate"][i] or None, "accepted": blk["acceptanceDateTime"][i],
                             "document_description": blk["primaryDocDescription"][i] or None,
                             "url": f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{blk['primaryDocument'][i]}"})
        time.sleep(0.12)
        return rows

    out = []
    items = list(cik_by_symbol.items())
    with ThreadPoolExecutor(workers) as ex:
        for n, rows in enumerate(ex.map(one, items), 1):
            out += rows
            if n % 50 == 0:
                log(f"    sec 8-K {n}/{len(items)}")
    df = pl.DataFrame(out, infer_schema_length=None)
    return df.with_columns(pl.col("accepted").str.to_datetime(strict=False, time_zone="UTC").dt.replace_time_zone(None).cast(pl.Datetime("ms")).alias("available_at"),
                           pl.col("report_date").str.to_date("%Y-%m-%d", strict=False)).drop("accepted").unique(["market", "accession"], keep="first")
