import json
from datetime import date, datetime

import polars as pl
import pytest

import data_harness as dh
from data_harness import cli, store


def test_ingest_staged_jsonl_normalizes_and_writes(lake, tmp_path):
    staged = tmp_path / "staged.jsonl"
    rows = [
        {
            "market": "us",
            "symbol": "AAPL",
            "concept": "Revenues",
            "period_start": "2025-10-01",
            "period_end": "Dec 31, 2025",
            "fiscal_year": 2026,
            "fiscal_period": "Q1",
            "basis": "10-Q",
            "value": "124.3",
            "currency": "USD",
            "filed_at": "2026-01-31 16:30:00",
            "available_at": "2026-01-31 16:30:00",
            "form": "10-Q",
            "accession": "0000320193-26-000001",
        },
        {
            "market": "us",
            "symbol": "AAPL",
            "concept": "NetIncomeLoss",
            "period_start": "2025-10-01",
            "period_end": "2025-12-31",
            "fiscal_year": 2026,
            "fiscal_period": "Q1",
            "basis": "10-Q",
            "value": "(1.5)",
            "currency": "USD",
            "filed_at": "2026-01-31 16:30:00",
            "available_at": "2026-01-31 16:30:00",
            "form": "10-Q",
            "accession": "0000320193-26-000001",
        },
    ]
    staged.write_text("\n".join(json.dumps(r) for r in rows) + "\n")

    res = dh.ingest_staged("fundamental_facts", staged, raw_unit="billion", tz="America/New_York")
    assert res["rows_written"] == 2
    assert res["errors"] == []

    df = store.load("fundamental_facts", market="us").sort("concept")
    assert df.height == 2
    by_c = dict(zip(df["concept"].to_list(), df["value"].to_list()))
    assert by_c["Revenues"] == pytest.approx(124.3e9)
    assert by_c["NetIncomeLoss"] == pytest.approx(-1.5e9)
    # 16:30 EST (UTC-5 in January) -> 21:30 UTC
    assert df["available_at"][0] == datetime(2026, 1, 31, 21, 30, 0)
    assert df["period_end"][0] == date(2025, 12, 31)


def test_ingest_staged_csv_and_parquet_and_dry_run(lake, tmp_path):
    csv_path = tmp_path / "curves.csv"
    csv_path.write_text(
        "market,curve,tenor,date,yield_pct\n"
        "us,treasury_par,10Y,15/01/2026,4.25%\n"
        "us,treasury_par,2Y,15/01/2026,385 bps\n"
    )
    dry = dh.ingest_staged("yield_curve_1d", csv_path, dayfirst=True, dry_run=True)
    assert dry["dry_run"] is True and dry["rows_written"] == 0
    assert not store.partition_files("yield_curve_1d")

    res = dh.ingest_staged("yield_curve_1d", csv_path, dayfirst=True)
    assert res["rows_written"] == 2
    df = store.load("yield_curve_1d", market="us").sort("tenor")
    assert df["yield_pct"].to_list() == pytest.approx([4.25, 3.85])
    assert df["date"].to_list() == [date(2026, 1, 15), date(2026, 1, 15)]

    # Parquet upsert
    pq_path = tmp_path / "curves_add.parquet"
    pl.DataFrame([{"market": "us", "curve": "treasury_par", "tenor": "5Y", "date": date(2026, 1, 15), "yield_pct": 4.05}]).write_parquet(pq_path)
    res2 = dh.ingest_staged("yield_curve_1d", pq_path)
    assert res2["rows_written"] == 3


def test_ingest_staged_rejects_empty_and_rolls_back_on_validation_error(lake, tmp_path):
    empty_path = tmp_path / "empty.json"
    empty_path.write_text("[]")
    with pytest.raises(ValueError, match="0 rows"):
        dh.ingest_staged("yield_curve_1d", empty_path)

    # First write valid row
    good = pl.DataFrame([{"market": "us", "symbol": "AAA", "date": date(2025, 1, 2), "open": 10.0, "high": 11.0, "low": 9.0, "close": 10.5, "adj_close": 10.5, "volume": 100.0}])
    store.write_table("equity_ohlcv_1d", good)

    # Now attempt staged ingest with negative close (violates positive_close check in equity_ohlcv_1d)
    bad_path = tmp_path / "bad.jsonl"
    bad_path.write_text(json.dumps({"market": "us", "symbol": "BBB", "date": "2025-01-02", "open": 10.0, "high": 11.0, "low": 9.0, "close": -5.0, "adj_close": -5.0, "volume": 100.0}) + "\n")
    with pytest.raises(ValueError, match="validation failed"):
        dh.ingest_staged("equity_ohlcv_1d", bad_path)

    # Rollback restored the original 1-row state
    after = store.load("equity_ohlcv_1d")
    assert after.height == 1 and after["symbol"][0] == "AAA"


def test_cli_ingest_staged(lake, tmp_path):
    csv_path = tmp_path / "cli_curve.csv"
    csv_path.write_text("market,curve,tenor,date,yield_pct\njp,jgb,10Y,令和6年5月1日,0.92%\n")
    rc = cli.main(["ingest-staged", "yield_curve_1d", str(csv_path)])
    assert rc == 0
    df = store.load("yield_curve_1d", market="jp")
    assert df.height == 1
    assert df["date"][0] == date(2024, 5, 1)
    assert df["yield_pct"][0] == pytest.approx(0.92)
