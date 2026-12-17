from datetime import date, datetime

import polars as pl
import pytest

from data_harness import normalize as norm


def test_normalization_contract_loads():
    cfg = norm.normalization_contract()
    assert cfg["version"] == 1
    assert "provenance" in cfg
    assert {"api", "html_parser", "agent_html", "agent_pdf", "xlsx_parser"} <= norm.allowed_extraction_methods()
    assert {"anymd_pdf", "agent_pdf_vision", "agent_browser", "pdf_parser"} <= norm.allowed_extraction_methods()


def test_accounting_numbers_and_nulls():
    assert norm.parse_accounting_number("(1,234.50)") == -1234.5
    assert norm.parse_accounting_number("−500.25") == -500.25
    assert norm.parse_accounting_number("1,234.5-") == -1234.5
    assert norm.parse_accounting_number("$42,000") == 42000.0
    assert norm.parse_accounting_number("HK$1,500.5") == 1500.5
    assert norm.parse_accounting_number("0") == 0.0
    for token in ("", " ", "-", "—", "–", "--", "N/A", "n.a.", "n/a", "null", "None", "…", "không có", "暂无"):
        assert norm.parse_accounting_number(token) is None, f"expected None for {token!r}"
    with pytest.raises(ValueError):
        norm.parse_accounting_number("not-a-number")
    with pytest.raises(ValueError):
        norm.parse_accounting_number(True)


def test_monetary_scales_multilingual():
    val, mult = norm.normalize_monetary("12.5", raw_unit="billion")
    assert val == pytest.approx(12.5e9) and mult == pytest.approx(1e9)

    val, mult = norm.normalize_monetary("(450.2)", raw_unit="tỷ VND")
    assert val == pytest.approx(-450.2e9) and mult == pytest.approx(1e9)

    val, mult = norm.normalize_monetary("1,250", raw_unit="百万円")
    assert val == pytest.approx(1.25e9) and mult == pytest.approx(1e6)

    val, mult = norm.normalize_monetary("35.4", raw_unit="亿元")
    assert val == pytest.approx(3.54e9) and mult == pytest.approx(1e8)

    val, mult = norm.normalize_monetary("800", raw_unit="万元")
    assert val == pytest.approx(8.0e6) and mult == pytest.approx(1e4)

    val, mult = norm.normalize_monetary("250", raw_unit="백만원")
    assert val == pytest.approx(2.5e8) and mult == pytest.approx(1e6)

    val, mult = norm.normalize_monetary("5.5", raw_unit="兆円")
    assert val == pytest.approx(5.5e12) and mult == pytest.approx(1e12)

    # Inline unit parsing
    val, mult = norm.normalize_monetary("$12.5M")
    assert val == pytest.approx(12.5e6) and mult == pytest.approx(1e6)

    val, mult = norm.normalize_monetary("450 tỷ VND")
    assert val == pytest.approx(450e9) and mult == pytest.approx(1e9)

    # Convert billion -> million target canonical unit
    val, mult = norm.normalize_monetary("2.5", raw_unit="billion", canonical_unit="million")
    assert val == pytest.approx(2500.0) and mult == pytest.approx(1000.0)

    # Null stays None (never 0.0)
    val, mult = norm.normalize_monetary("—", raw_unit="million")
    assert val is None


def test_share_counts_normalization():
    val, mult = norm.normalize_shares("1,250.5", raw_unit="thousand_shares")
    assert val == pytest.approx(1_250_500.0) and mult == pytest.approx(1e3)

    val, mult = norm.normalize_shares("42.3", raw_unit="million_shares")
    assert val == pytest.approx(42_300_000.0) and mult == pytest.approx(1e6)

    val, mult = norm.normalize_shares("500", raw_unit="万股")
    assert val == pytest.approx(5_000_000.0) and mult == pytest.approx(1e4)


def test_rates_percentages_ratios_bps():
    val, mult = norm.normalize_rate("4.25%", canonical_unit="percent")
    assert val == pytest.approx(4.25) and mult == pytest.approx(1.0)

    val, mult = norm.normalize_rate("4.25%", canonical_unit="ratio")
    assert val == pytest.approx(0.0425) and mult == pytest.approx(0.01)

    val, mult = norm.normalize_rate("25 bps", canonical_unit="percent")
    assert val == pytest.approx(0.25) and mult == pytest.approx(0.01)

    val, mult = norm.normalize_rate("25", raw_unit="bps", canonical_unit="ratio")
    assert val == pytest.approx(0.0025) and mult == pytest.approx(1e-4)

    val, mult = norm.normalize_rate("(1.5%)", canonical_unit="ratio")
    assert val == pytest.approx(-0.015) and mult == pytest.approx(0.01)


def test_commodity_units():
    val, mult = norm.normalize_commodity("420.5", "million_barrels", "thousand_barrels")
    assert val == pytest.approx(420_500.0) and mult == pytest.approx(1000.0)

    val, mult = norm.normalize_commodity("100", "bcm", "bcf")
    assert val == pytest.approx(3531.466672)

    val, mult = norm.normalize_commodity("2,500", "thousand_metric_tons", "million_metric_tons")
    assert val == pytest.approx(2.5) and mult == pytest.approx(1e-3)

    with pytest.raises(ValueError):
        norm.normalize_commodity("100", "barrels", "metric_tons")


def test_dates_and_calendars():
    assert norm.parse_date("2026-11-15") == date(2026, 11, 15)
    assert norm.parse_date("15/11/2026", dayfirst=True) == date(2026, 11, 15)
    assert norm.parse_date("25/04/2026") == date(2026, 4, 25)
    assert norm.parse_date("115/11/09") == date(2026, 11, 9)
    assert norm.parse_date("1151109") == date(2026, 11, 9)
    assert norm.parse_date("民國115年11月9日") == date(2026, 11, 9)
    assert norm.parse_date("令和6年5月1日") == date(2024, 5, 1)
    assert norm.parse_date("R6.5.1") == date(2024, 5, 1)
    assert norm.parse_date("平成31年4月30日") == date(2019, 4, 30)
    assert norm.parse_date("ngày 15 tháng 11 năm 2026") == date(2026, 11, 15)
    assert norm.parse_date("2026年11月15日") == date(2026, 11, 15)
    assert norm.parse_date("Nov 15, 2026") == date(2026, 11, 15)
    assert norm.parse_date("15-Nov-26") == date(2026, 11, 15)
    assert norm.parse_date("1900-01-01") is None
    assert norm.parse_date("—") is None


def test_datetime_utc_conversion():
    # US Eastern (EDT = UTC-4 in July)
    assert norm.parse_datetime_utc("2026-07-15 14:00:00", tz="America/New_York") == datetime(2026, 7, 15, 18, 0, 0)
    # Vietnam (ICT = UTC+7) inferred from market='vn'
    assert norm.parse_datetime_utc("2026-11-10 15:30:00", market="vn") == datetime(2026, 11, 10, 8, 30, 0)
    # Tokyo (JST = UTC+9)
    assert norm.parse_datetime_utc("2026-11-10 15:00:00", market="jp") == datetime(2026, 11, 10, 6, 0, 0)
    # Explicit offset ISO
    assert norm.parse_datetime_utc("2026-11-10T10:30:00+02:00") == datetime(2026, 11, 10, 8, 30, 0)
    # RFC 2822 RSS date
    assert norm.parse_datetime_utc("Tue, 10 Nov 2026 14:15:00 +0000") == datetime(2026, 11, 10, 14, 15, 0)


def test_raw_artifact_cache_and_path_traversal(tmp_path):
    h, p = norm.save_raw_artifact("sec_edgar", b"<html>hello</html>", "html", raw_dir=tmp_path)
    assert len(h) == 64
    assert p == tmp_path / "sec_edgar" / f"{h}.html"
    assert p.read_bytes() == b"<html>hello</html>"
    # Idempotent rewrite
    h2, p2 = norm.save_raw_artifact("sec_edgar", b"<html>hello</html>", "html", raw_dir=tmp_path)
    assert h2 == h and p2 == p
    # Rejects traversal
    with pytest.raises(ValueError):
        norm.save_raw_artifact("../escape", b"x", "html", raw_dir=tmp_path)
    with pytest.raises(ValueError):
        norm.save_raw_artifact("sec_edgar", b"x", "../sh", raw_dir=tmp_path)


def test_value_column_with_physical_commodity_raw_unit():
    """A generic `value` column whose raw_unit is a physical unit (USDA 'Million Bushels') converts within its family."""
    df = pl.DataFrame({
        "market": ["us", "us", "us"], "commodity": ["corn", "wheat", "corn"], "metric": ["a", "b", "c"],
        "period_end": ["2027-08-31", "2027-05-31", "2027-08-31"], "available_at": ["2026-12-10 17:00:00"] * 3,
        "value": ["1,858", "748", "49.7"], "unit": ["million_bushels", "bushels", "million_metric_tons"],
        "raw_unit": ["Million Bushels", "million_bushels", "Million Metric Tons"], "agency": ["USDA"] * 3,
        "source": ["usda_wasde"] * 3, "extraction_method": ["agent_pdf_vision"] * 3, "extractor_version": ["t"] * 3,
    })
    out = norm.normalize_dataframe("commodity_fundamentals", df, tz="UTC")
    assert out["value"].to_list() == [1858.0, 748_000_000.0, 49.7]
    assert out["unit_multiplier"].to_list() == [1.0, 1.0e6, 1.0]
    with pytest.raises(ValueError):
        norm.normalize_commodity("10", "Million Bushels", "barrels")   # never across physical families
