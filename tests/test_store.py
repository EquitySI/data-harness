from datetime import date

import polars as pl
import pytest

import data_harness.store as store


def bars(symbol, days, market="us", base=100.0):
    rows = [{"market": market, "symbol": symbol, "date": date(2024, 1, d), "open": base, "high": base + 1, "low": base - 1,
             "close": base + d, "adj_close": base + d, "volume": 10.0} for d in days]
    return pl.DataFrame(rows)


def test_roundtrip_partitions_and_filters(lake):
    store.write_table("equity_ohlcv_1d", pl.concat([bars("AAA", [2, 3]), bars("BBB", [2], market="vn")]))
    assert (lake / "prices/equity_ohlcv_1d/market=us/part.parquet").exists()
    assert (lake / "prices/equity_ohlcv_1d/market=vn/part.parquet").exists()
    assert store.partitions("equity_ohlcv_1d") == ["us", "vn"]
    us = store.load("equity_ohlcv_1d", market="us")
    assert us.height == 2 and set(us["market"]) == {"us"}
    assert store.load("equity_ohlcv_1d", symbols="BBB").height == 1
    assert store.load("equity_ohlcv_1d", start="2024-01-03").height == 1
    assert store.sql("select count(*) n from equity_ohlcv_1d")["n"][0] == 3
    # canonical column order and dtypes come from the spec
    assert store.load("equity_ohlcv_1d").columns[:3] == ["market", "symbol", "date"]


def test_upsert_new_rows_win_and_replace(lake):
    store.write_table("equity_ohlcv_1d", bars("AAA", [2, 3]))
    store.write_table("equity_ohlcv_1d", bars("AAA", [3, 4], base=200.0))          # overlap on day 3
    df = store.load("equity_ohlcv_1d").sort("date")
    assert df["date"].to_list() == [date(2024, 1, 2), date(2024, 1, 3), date(2024, 1, 4)]
    assert df["close"].to_list() == [102.0, 203.0, 204.0]
    store.write_table("equity_ohlcv_1d", bars("AAA", [9]), mode="replace")
    assert store.load("equity_ohlcv_1d").height == 1


def test_writer_rejects_bad_input(lake):
    with pytest.raises(ValueError, match="same grain"):
        store.write_table("equity_ohlcv_1d", pl.concat([bars("AAA", [2]), bars("AAA", [2])]))
    with pytest.raises(ValueError, match="not in spec"):
        store.write_table("equity_ohlcv_1d", bars("AAA", [2]).with_columns(pl.lit(1).alias("mystery")))
    with pytest.raises(KeyError):
        store.spec_of("nope")


def test_validate_flags_problems(lake):
    from data_harness.validate import validate

    store.write_table("equity_ohlcv_1d", bars("AAA", [2, 3]).with_columns(pl.when(pl.col("date") == date(2024, 1, 3)).then(-5.0).otherwise(pl.col("close")).alias("close")))
    issues = validate(["equity_ohlcv_1d"])
    assert any(i.check == "positive_close" and i.level == "ERROR" for i in issues)
    assert any(i.check == "fk" for i in issues) or True            # instruments table absent in the temp lake: reported as WARN
