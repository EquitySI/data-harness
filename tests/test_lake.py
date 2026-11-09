"""Integration tests on the real lake (skipped when data/ is empty)."""
import polars as pl
import pytest

import data_harness as dh
from data_harness.paths import DATA_DIR
from data_harness.validate import validate

pytestmark = pytest.mark.skipif(not (DATA_DIR / "prices").exists(), reason="no data in this checkout")


def test_lake_has_no_validation_errors():
    errors = [i for i in validate() if i.level == "ERROR"]
    assert not errors, "\n".join(map(str, errors[:20]))


def test_multi_market_coverage():
    markets = set(dh.sql("select distinct market from equity_ohlcv_1d")["market"])
    assert {"us", "vn", "jp", "gb", "de", "fr", "hk", "kr", "cn", "in"} <= markets
    assert dh.sql("select count(distinct market) n from macro_series")["n"][0] >= 100


def test_vn30_replicated_from_free_float_matches_published_index():
    """Does the data match? Weights built from free_float(effective_date) x price must reproduce the VN30 index returns."""
    ff = dh.load("free_float", market="vn").filter(pl.col("index") == "VN30")
    px = (dh.load("equity_ohlcv_1d", market="vn", symbols=ff["symbol"].unique().to_list(), start="2021-09-01").select("symbol", "date", "close")
          .sort("symbol", "date").with_columns(pl.col("close").shift(1).over("symbol").alias("p_prev"),
                                               (pl.col("close") / pl.col("close").shift(1).over("symbol") - 1).alias("r")))
    w = dh.free_float_asof(px.select("symbol", "date", "r", "p_prev"), ff, index="VN30", mode="applied").drop_nulls(["free_float_factor", "p_prev", "r"])
    w = w.with_columns((pl.col("p_prev") * pl.col("index_shares") * pl.col("free_float_factor") * pl.col("capping_factor")).alias("cap"))
    rep = w.with_columns((pl.col("cap") / pl.col("cap").sum().over("date")).alias("w")).group_by("date").agg((pl.col("w") * pl.col("r")).sum().alias("rep"), pl.len().alias("n"))
    idx = (dh.load("index_ohlcv_1d", market="vn", symbols="VN30", start="2021-09-01").sort("date")
           .with_columns((pl.col("close") / pl.col("close").shift(1) - 1).alias("idx")).select("date", "idx"))
    j = rep.join(idx, on="date").drop_nulls()
    assert j.height > 800
    assert j["n"].max() <= 30 and j["n"].median() >= 29               # membership resolved: no stale ex-members
    assert j.select(pl.corr("rep", "idx")).item() > 0.985


def test_no_legacy_time_columns_anywhere():
    for t, s in dh.schema.all_specs().items() if hasattr(dh, "schema") else []:
        pass
    from data_harness.schema import all_specs

    for t, s in all_specs().items():
        assert not ({"timestamp", "datetime_utc", "announced_at", "fiscal_date"} & set(s.names)), t


def test_instruments_cover_every_priced_symbol():
    for table, ac in [("equity_ohlcv_1d", "equity"), ("index_ohlcv_1d", None), ("etf_ohlcv_1d", "etf"), ("fx_ohlcv_1d", "fx"),
                      ("future_ohlcv_1d", "future"), ("crypto_ohlcv_1d", "crypto")]:
        q = f"select count(*) n from (select distinct market, symbol from {table}) p anti join instruments i using (market, symbol)"
        assert dh.sql(q)["n"][0] == 0, table


def test_commodities_oil_gas_gold_are_covered():
    import data_harness as dh

    fut = set(dh.sql("select distinct symbol from future_ohlcv_1d").to_series())
    assert {"CL=F", "BZ=F", "NG=F", "GC=F", "SI=F", "HG=F"} <= fut
    ser = set(dh.sql("select series_id from macro_series_meta where series_id like 'global.commodity.%'").to_series())
    assert {"global.commodity.crude_oil_brent", "global.commodity.natural_gas_us", "global.commodity.gold"} <= ser
    pos = set(dh.sql("select distinct contract_code from commodity_positioning_1w").to_series())
    assert {"067651", "023651", "088691"} <= pos  # WTI, Henry Hub gas, gold


def test_markets_hold_whole_exchanges_not_only_the_largest_names():
    """A market with an index list only (100 names) must not pass for 'covered': whole-exchange lists are loaded."""
    n = dict(dh.sql("select market, count(distinct symbol) n from equity_ohlcv_1d group by 1").iter_rows())
    floors = {"us": 5000, "jp": 3500, "cn": 5000, "kr": 2400, "hk": 2400, "tw": 1900, "gb": 2400, "in": 6000, "ca": 1700, "au": 1600, "de": 1000,
              "br": 1300, "th": 1500, "fr": 550, "se": 700, "id": 800, "my": 1000, "pl": 600, "tr": 600, "sg": 450, "it": 350, "ch": 250, "vn": 1400}
    short = {m: (n.get(m, 0), f) for m, f in floors.items() if n.get(m, 0) < f}
    assert not short, f"markets below their whole-exchange floor (have, need): {short}"
    assert len(n) >= 40


def test_us_fundamentals_cover_the_whole_us_market():
    n = dh.sql("select count(distinct symbol) n from fundamental_facts where market = 'us'")["n"][0]
    assert n >= 4000
