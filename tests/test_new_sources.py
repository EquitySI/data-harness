from datetime import date, datetime

import polars as pl
import pytest

from data_harness import normalize as norm
from data_harness import store
from data_harness.sources import derivatives_text, events, global_ext, positioning
from data_harness.validate import validate


def test_parse_form4_xml():
    xml = b"""<?xml version="1.0"?>
    <ownershipDocument>
      <issuer><issuerTradingSymbol>AAPL</issuerTradingSymbol></issuer>
      <reportingOwner>
        <reportingOwnerId><rptOwnerName>Cook Timothy D</rptOwnerName></reportingOwnerId>
        <reportingOwnerRelationship>
          <isOfficer>1</isOfficer>
          <officerTitle>Chief Executive Officer</officerTitle>
        </reportingOwnerRelationship>
      </reportingOwner>
      <nonDerivativeTable>
        <nonDerivativeTransaction>
          <transactionDate><value>2026-10-02</value></transactionDate>
          <transactionCoding><transactionCode>S</transactionCode></transactionCoding>
          <transactionAmounts>
            <transactionShares><value>50000</value></transactionShares>
            <transactionPricePerShare><value>225.50</value></transactionPricePerShare>
          </transactionAmounts>
          <postTransactionAmounts>
            <sharesOwnedFollowingTransaction><value>3280000</value></sharesOwnedFollowingTransaction>
          </postTransactionAmounts>
          <ownershipNature>
            <directOrIndirectOwnership><value>D</value></directOrIndirectOwnership>
          </ownershipNature>
        </nonDerivativeTransaction>
      </nonDerivativeTable>
    </ownershipDocument>"""
    h = norm.sha256_bytes(xml)
    rows = events._parse_form4_xml(
        xml, symbol="AAPL", cik=320193, acc="0000320193-26-000099",
        available_at=datetime(2026, 10, 4, 21, 5, 0), url="https://www.sec.gov/example.xml", doc_hash=h,
    )
    assert len(rows) == 1
    r = rows[0]
    assert r["symbol"] == "AAPL" and r["action"] == "SELL" and r["transaction_code"] == "S"
    assert r["number_of_shares"] == pytest.approx(50000.0)
    assert r["price"] == pytest.approx(225.5)
    assert r["transaction_value"] == pytest.approx(50000.0 * 225.5)
    assert r["is_direct"] is True and r["doc_hash"] == h


def test_parse_13f_infotable_scale_and_aggregation():
    xml = b"""<?xml version="1.0" encoding="UTF-8"?>
    <informationTable xmlns="http://www.sec.gov/edgar/document/thirteenf/informationtable">
      <infoTable>
        <nameOfIssuer>APPLE INC</nameOfIssuer>
        <cusip>037833100</cusip>
        <value>5000</value>
        <shrsOrPrnAmt><sshPrnamt>25000</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt>
      </infoTable>
      <infoTable>
        <nameOfIssuer>APPLE INC</nameOfIssuer>
        <cusip>037833100</cusip>
        <value>3000</value>
        <shrsOrPrnAmt><sshPrnamt>15000</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt>
      </infoTable>
    </informationTable>"""
    h = norm.sha256_bytes(xml)
    # Pre-2023 filing: reported in thousands -> unit_multiplier = 1000.0
    pre = positioning._parse_13f_infotable(
        xml, manager_id="CIK0001067983", manager_name="Berkshire Hathaway",
        period_end=date(2022, 9, 30), available_at=datetime(2022, 11, 14, 21, 0, 0),
        accession="acc-pre", url="https://www.sec.gov/pre.xml", doc_hash=h,
        name_to_sym={"APPLE INC": "AAPL"},
    )
    assert len(pre) == 1
    assert pre[0]["symbol"] == "AAPL"
    assert pre[0]["shares_held"] == pytest.approx(40000.0)
    assert pre[0]["market_value"] == pytest.approx(8_000_000.0)
    assert pre[0]["raw_unit"] == "usd_thousand" and pre[0]["unit_multiplier"] == pytest.approx(1000.0)

    # Post-2023 filing: reported in exact USD -> unit_multiplier = 1.0
    post = positioning._parse_13f_infotable(
        xml, manager_id="CIK0001067983", manager_name="Berkshire Hathaway",
        period_end=date(2025, 9, 30), available_at=datetime(2025, 11, 14, 21, 0, 0),
        accession="acc-post", url="https://www.sec.gov/post.xml", doc_hash=h,
        name_to_sym={"APPLE INC": "AAPL"},
    )
    assert post[0]["market_value"] == pytest.approx(8000.0)
    assert post[0]["raw_unit"] == "usd" and post[0]["unit_multiplier"] == pytest.approx(1.0)


def test_bea_release_helpers():
    sid, vintage = events._bea_series_id("Gross Domestic Product, 3rd Quarter 2025 (Second Estimate)")
    assert sid == "us.growth.gdp_bea" and vintage == "second"
    assert events._infer_period_end_from_title("Gross Domestic Product, 3rd Quarter 2025", date(2025, 11, 26)) == date(2025, 9, 30)
    assert events._infer_period_end_from_title("Personal Income and Outlays, October 2025", date(2025, 11, 27)) == date(2025, 10, 31)


def test_sec_html_section_extractors():
    html_8k = "<html><body><p>Item 2.02 Results of Operations and Financial Condition. On October 30, 2026, the Company issued a press release reporting quarterly revenue of $94.9 billion and diluted EPS of $1.64.</p><p>SIGNATURES</p></body></html>"
    secs = derivatives_text._extract_8k_sections(html_8k, "2.02,9.01")
    assert len(secs) == 1 and secs[0][0] == "item_2_02" and "94.9 billion" in secs[0][2]

    filler = " Detailed discussion of operations and liquidity across segments. " * 10
    html_10k = (
        f"<html><body><p>Table of Contents Item 1A. Risk Factors Item 7. Management's Discussion</p>"
        f"<p>Item 1A. Risk Factors {filler}</p>"
        f"<p>Item 7. Management's Discussion and Analysis {filler}</p>"
        f"<p>Note 10. Long-Term Debt {filler}</p></body></html>"
    )
    secs_10k = derivatives_text._extract_10k_sections(html_10k)
    ids = {s[0] for s in secs_10k}
    assert {"item_1a_risk_factors", "item_7_mda", "debt_footnote"} <= ids


def test_rss_and_global_concepts():
    rss = b"""<rss version="2.0"><channel><item><title>Policy Statement</title><link>https://example.org/1</link><pubDate>Tue, 10 Nov 2026 14:00:00 +0000</pubDate><description>Rates unchanged.</description></item></channel></rss>"""
    items = derivatives_text._rss_entries(rss)
    assert len(items) == 1 and items[0]["title"] == "Policy Statement"

    concepts = global_ext.global_concept_table()
    assert {"cn", "hk", "jp", "gb", "de"} <= set(concepts["market"].unique().to_list())


def test_validate_enforces_provenance_columns(lake):
    good_hash = norm.sha256_bytes(b"real-doc")
    df_good = pl.DataFrame([{
        "market": "us", "commodity": "crude_oil", "metric": "us_commercial_crude_stocks",
        "period_end": date(2026, 11, 6), "available_at": datetime(2026, 11, 11, 15, 30, 0),
        "value": 420000.0, "unit": "thousand_barrels", "raw_unit": "thousand_barrels",
        "unit_multiplier": 1.0, "agency": "EIA", "source": "eia",
        "source_url": "https://www.eia.gov/dnav/pet/hist_xls/WCRSTUS1w.xls",
        "doc_hash": good_hash, "extraction_method": "xlsx_parser", "extractor_version": "data-harness/0.1",
    }])
    store.write_table("commodity_fundamentals", df_good)
    assert [i for i in validate(["commodity_fundamentals"]) if i.level == "ERROR"] == []

    # Invalid extraction_method and doc_hash should be flagged by validate()
    df_bad = df_good.with_columns(pl.lit("bad_method").alias("extraction_method"), pl.lit("not-a-sha256").alias("doc_hash"))
    store.write_table("commodity_fundamentals", df_bad, mode="replace")
    errs = [i for i in validate(["commodity_fundamentals"]) if i.level == "ERROR"]
    checks = {i.check for i in errs}
    assert "provenance_method" in checks and "provenance_hash" in checks


def test_tdnet_earnings_parsing():
    html = """<table>
    <tr><td class="kjTime">15:30</td><td class="kjCode">70500</td><td class="kjName">A</td>
        <td class="kjTitle"><a href="140120261215596900.pdf">2027年４月期　第２四半期決算短信〔日本基準〕（連結）</a></td></tr>
    <tr><td class="kjTime">15:00</td><td class="kjCode">72030</td><td class="kjName">B</td>
        <td class="kjTitle"><a href="x.pdf">2026年3月期 決算短信〔IFRS〕（連結）</a></td></tr>
    <tr><td class="kjTime">15:00</td><td class="kjCode">72030</td><td class="kjName">B</td>
        <td class="kjTitle"><a href="y.pdf">2026年3月期 決算短信 (訂正)</a></td></tr>
    <tr><td class="kjTime">16:00</td><td class="kjCode">99990</td><td class="kjName">C</td>
        <td class="kjTitle"><a href="z.pdf">社債の発行について</a></td></tr></table>"""
    url = "https://www.release.tdnet.info/inbs/I_list_001_20261215.html"
    rows = events.parse_tdnet_list(html, date(2026, 12, 15), url)
    assert len(rows) == 2
    a, b = rows
    assert a["symbol"] == "7050.T" and a["period_end"] == date(2026, 10, 31) and a["fiscal_period"] == "Q2" and a["fiscal_year"] == 2027
    assert a["available_at"] == datetime(2026, 12, 15, 6, 30)  # 15:30 JST
    assert a["source_url"].endswith("/inbs/140120261215596900.pdf")
    assert b["period_end"] == date(2026, 3, 31) and b["fiscal_period"] == "FY"
    assert a["eps_actual"] is None
    assert events._tdnet_period("2027年3月期　中間決算短信〔日本基準〕") == (date(2026, 9, 30), 2027, "H1")


# ---------------------------------------------------------------------------------------------- DH-03a parsers
WASDE_MD = """<!-- page 1 -->

U.S. Wheat Supply and Use 1/

|2024/25|2025/26 Est.|2026/27 Proj.|2026/27 Proj.|
|-|-|-|-|

|Yield per Harvested Acre|51.2|53.3 Million Bushels|48.1 Million Bushels|48.1|
|-|-|-|-|-|
|Beginning Stocks|696|855|920|920|
|Production|1,979|1,989|1,534|1,534|
|Supply, Total|2,825|2,969|2,599|2,604|
|Domestic, Total|1,141|1,141|1,106|1,106|
|Exports|829|908|750|750|
|Ending Stocks|855|920|743|748|

U.S. Wheat by Class: Supply and Use
|Ending Stocks, Total Dec|339|208|106|70|24|748|

<!-- page 2 -->

U.S. Feed Grain and Corn Supply and Use 1/

2024/25 2025/26 Est. 2026/27 Proj. 2026/27 Proj. FEED GRAINS

|Ending Stocks|42.3|56.0|47.2|49.7|
|CORN|2024/25|2025/26 Est.|2026/27 Proj. November|2026/27 Proj. December|
|Production|14,892|16,964|15,893|15,893|
|Ending Stocks|1,551|2,095|1,758|1,858|

Note: Totals may not add due to rounding.

<!-- page 3 -->

U.S. Soybeans and Products Supply and Use (Domestic Measure) 1/

2024/25 2025/26 Est. 2026/27 Proj. 2026/27 Proj. SOYBEANS

Production 4,374 4,261 4,574 4,574
|Ending Stocks|325|315|300|300|

SOYBEAN MEAL
|Ending Stocks|398|340|400|400|
"""


def test_parse_wasde_markdown_takes_the_current_month_column():
    recs = derivatives_text.parse_wasde_markdown(WASDE_MD, [11, 12, 15])
    got = {(r["commodity"], r["label"], r["marketing_year"]): (r["value"], r["page"]) for r in recs}
    assert got[("wheat", "Ending Stocks", "2026/27")] == ("748", 11)        # Dec column, not Nov (743)
    assert got[("wheat", "Ending Stocks", "2024/25")] == ("855", 11)
    assert got[("corn", "Ending Stocks", "2026/27")] == ("1,858", 12)       # corn block, not feed grains (49.7)
    assert got[("corn", "Production", "2025/26")] == ("16,964", 12)
    assert got[("soybeans", "Production", "2026/27")] == ("4,574", 15)      # plain-text row anymd left outside a table
    assert got[("soybeans", "Ending Stocks", "2026/27")] == ("300", 15)     # soybeans, not soybean meal
    assert not any(r["label"].startswith("Yield") for r in recs)            # yields are not stored
    assert len([k for k in got if k[0] == "wheat"]) == 18


def test_eurostat_calendar_events():
    assert events.eurostat_period_end("November 2026") == date(2026, 11, 30)
    assert events.eurostat_period_end("February 2024") == date(2024, 2, 29)
    assert events.eurostat_period_end("Q3/2026") == date(2026, 9, 30)
    assert events.eurostat_period_end("Q4/2025") == date(2025, 12, 31)
    assert events.eurostat_period_end("2025") == date(2025, 12, 31)
    assert events.eurostat_period_end("Febuary 2025") is None and events.eurostat_period_end("") is None
    evs = [
        {"euroind": True, "start": "2026-12-01T10:00Z", "period": "November 2026", "title": "Flash estimate inflation euro area", "preliminary": False},
        {"euroind": True, "start": "2026-12-03T10:00Z", "period": "Q3/2026", "title": "Long term gvt bond yield"},
        {"euroind": True, "start": "2027-01-07T10:00Z", "period": "December 2026", "title": "Unemployment"},   # future: not stored
        {"euroind": False, "start": "2026-12-02T10:00Z", "period": "2025", "title": "News article"},          # not a Euro-indicator
        {"euroind": True, "start": "2026-12-04T10:00Z", "period": "", "title": "Retail trade"},              # no period: skipped
    ]
    rows = events.parse_eurostat_events(evs, "https://ec.europa.eu/eurostat/o/calendars/eventsJson", None, datetime(2026, 12, 17))
    assert [r["series_id"] for r in rows] == ["eu.eurostat.flash_estimate_inflation_euro_area", "eu.eurostat.long_term_government_bond_yield"]
    assert rows[0]["available_at"] == datetime(2026, 12, 1, 10, 0) and rows[0]["period_end"] == date(2026, 11, 30)
    assert rows[0]["vintage"] == "flash" and rows[1]["vintage"] == "initial" and rows[0]["extraction_method"] == "api"


def test_sbv_press_list_parsing():
    html = """<ul class="doc-list"><li><div class="d-flex"><a href="https://sbv.gov.vn/vi/w/dien-bien-tuan-30.11-04.12.2026?redirect=%2Fvi%2Fthong-cao-bao-chi" class="doc-item col-11"> <span class="gilroy-bold"><b>Diễn biến thị trường ngoại tệ và thị trường liên ngân hàng tuần từ 30.11-04.12.2026</b></span> (09/12/2026) </a> <a href="/documents/20117/11070614/30.11-4.12.2026.pdf.pdf/d56d18b4" class="doc-icon col-1"> <img src="/x"> </a></div></li>
    <li><div class="d-flex"><a href="https://sbv.gov.vn/vi/w/khong-co-file" class="doc-item col-11"><b>Thông cáo không có tệp</b> (02/12/2026) </a></div></li></ul>"""
    items = global_ext.parse_sbv_press_list(html)
    assert len(items) == 2
    assert items[0]["date"] == "09/12/2026" and items[0]["title"].startswith("Diễn biến thị trường ngoại tệ")
    assert items[0]["url"] == "https://sbv.gov.vn/vi/w/dien-bien-tuan-30.11-04.12.2026"
    assert items[0]["pdf_url"] == "https://sbv.gov.vn/documents/20117/11070614/30.11-4.12.2026.pdf.pdf/d56d18b4"
    assert items[1]["pdf_url"] is None


def test_bis_rdf_items_and_report_skip():
    rdf = b"""<?xml version="1.0"?><rdf:RDF xmlns="http://purl.org/rss/1.0/" xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns:dc="http://purl.org/dc/elements/1.1/">
    <item rdf:about="https://www.bis.org/publications/working-paper-1407-inflation-households"><title>Inflation, households</title>
    <link>https://www.bis.org/publications/working-paper-1407-inflation-households</link><dc:date>2026-12-15T09:00:00Z</dc:date><dc:creator>A. Author</dc:creator></item></rdf:RDF>"""
    items = derivatives_text._rdf_items(rdf)
    assert items[0]["link"].endswith("working-paper-1407-inflation-households") and items[0]["date"] == "2026-12-15T09:00:00Z"
    assert items[0]["creator"] == "A. Author"
    # an already stored report is not downloaded again (no network call happens)
    row = derivatives_text._report_row("bis", "work1407", "https://invalid.example/never.pdf", datetime(2026, 12, 15),
                                       title="t", author=None, doc_type="working_paper", summary=None, tags="bis",
                                       skip={("bis", "work1407")}, log=lambda m: None)
    assert row is None


def test_fed_feed_title_drops_revised_and_report_sources_are_partition_safe():
    from data_harness.validate import MARKET_RE
    assert derivatives_text.fed_feed_title("FEDS Paper: Where's The Bank? Banking Access(Revised)") == (
        "Where's The Bank? Banking Access", True)
    assert derivatives_text.fed_feed_title("How Did CECL Affect Bank Lending?") == ("How Did CECL Affect Bank Lending?", False)
    # research_reports is partitioned by source: every value must be a valid partition name (no dots)
    assert all(MARKET_RE.match(k) for k in derivatives_text.REPORT_SOURCES)
    # links from a publisher's feed are followed only on that publisher's https host
    assert derivatives_text.on_host("https://www.ecb.europa.eu//pub/pdf/scpwps/ecb.wp3318~c6.en.pdf", "www.ecb.europa.eu")
    assert not derivatives_text.on_host("https://example.test/www.ecb.europa.eu/x.pdf", "www.ecb.europa.eu")
    assert not derivatives_text.on_host("http://www.ecb.europa.eu/x.pdf", "www.ecb.europa.eu")


def test_filing_10q_mda_section():
    filler = " Liquidity and results of operations by segment. " * 10
    html = (f"<html><body><p>Item 1A. Risk Factors Item 2. Management's Discussion</p><p>Item 1A. Risk Factors {filler}</p>"
            f"<p>Item 2. Management's Discussion and Analysis {filler}</p></body></html>")
    ids = {s[0] for s in derivatives_text._extract_10k_sections(html, "10-Q")}
    assert "item_2_mda" in ids and "item_7_mda" not in ids
