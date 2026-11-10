"""The dataset explorer's API (filters, sorting, paging, statistics, distributions) on a temporary lake."""
from datetime import date

import polars as pl
import pytest

from data_harness import api, store


@pytest.fixture()
def weights(lake, monkeypatch, tmp_path):
    monkeypatch.setattr(api, "CACHE_DIR", tmp_path / "cache")
    rows = [("jp", "TOPIX", f"{1000 + i}.T", 0.001 * (i + 1), date(2026, 9, 30), "jpx") for i in range(40)]
    rows += [("us", "SPX", f"S{i}", 0.01 * (i + 1), date(2026, 11, 6), "ssga:SPY") for i in range(10)]
    df = pl.DataFrame(rows, schema=["market", "index", "symbol", "index_weight", "effective_date", "source"], orient="row")
    store.write_table("index_weights", df, mode="replace")


def call(ep, **p):
    r = api.call(ep, p)
    assert r["ok"], r
    return r["data"]


def test_conditions_parse_from_text():
    assert api.parse_condition("close>=100") == {"col": "close", "op": "ge", "value": "100"}
    assert api.parse_condition("name ~ bank") == {"col": "name", "op": "contains", "value": "bank"}
    assert api.parse_condition("symbol in A,B") == {"col": "symbol", "op": "in", "value": "A,B"}
    assert api.parse_condition("sector is not null")["op"] == "notnull" and api.parse_condition("sector is null")["op"] == "null"
    with pytest.raises(ValueError):
        api.parse_condition("just words")


def test_rows_filter_sort_page_and_show_the_sql(weights):
    r = call("rows", table="index_weights", market="jp", where=["index_weight>0.01", {"col": "symbol", "op": "contains", "value": "10"}], sort="index_weight", dir="desc", limit=5)
    assert r["total"] == 30 and r["returned"] == 5 and r["offset"] == 0
    assert [x["index_weight"] for x in r["rows"]] == sorted((x["index_weight"] for x in r["rows"]), reverse=True)
    assert r["sql"].startswith('SELECT * FROM index_weights WHERE "market" IN (\'jp\') AND "index_weight" > 0.01') and 'ORDER BY "index_weight" DESC' in r["sql"]
    p2 = call("rows", table="index_weights", market="jp", sort="symbol", dir="asc", limit=10, offset=10)
    assert p2["offset"] == 10 and p2["rows"][0]["symbol"] == "1010.T" and p2["total"] == 40
    assert call("rows", table="index_weights", where=[{"col": "source", "op": "null"}])["total"] == 0
    assert call("rows", table="index_weights", where=[{"col": "source", "op": "in", "value": "jpx,nope"}])["total"] == 40


def test_rows_default_order_is_newest_first_and_bad_input_is_an_error(weights):
    r = call("rows", table="index_weights", limit=3)
    assert str(r["rows"][0]["effective_date"]) == "2026-11-06"
    for bad in ({"where": ["nope=1"]}, {"sort": "nope"}, {"where": ["index_weight>abc"]}):
        out = api.call("rows", {"table": "index_weights", **bad})
        assert not out["ok"]
    quote = call("rows", table="index_weights", where=[{"col": "symbol", "op": "eq", "value": "x' OR '1'='1"}])      # values are quoted, never executed
    assert quote["total"] == 0


def test_table_stats_and_distributions(weights):
    s = call("table_stats", id="index_weights")
    cols = {c["name"]: c for c in s["columns"]}
    assert s["rows"] == 50 and cols["index_weight"]["null_pct"] == 0.0 and cols["index_weight"]["max"] and "p50" in cols["index_weight"] and cols["market"]["distinct"] == 2
    assert cols["index_shares"]["null_pct"] == 100.0 and s["by_year"] == [{"year": 2026, "rows": 50}]
    assert call("table_stats", id="index_weights", market="us")["rows"] == 10
    assert call("table_stats", id="index_weights")["rows"] == 50                                                  # served from the cache the second time
    h = call("column_dist", id="index_weights", column="index_weight", bins=10)
    assert h["kind"] == "numeric" and len(h["bins"]) == 10 and sum(b["n"] for b in h["bins"]) + h["below"] + h["above"] == 50
    c = call("column_dist", id="index_weights", column="index")
    assert c["kind"] == "categorical" and {v["value"]: v["n"] for v in c["values"]} == {"TOPIX": 40, "SPX": 10}
    y = call("column_dist", id="index_weights", column="effective_date")
    assert y["kind"] == "years" and y["values"][0]["value"] == "2026"
    assert not api.call("column_dist", {"id": "index_weights", "column": "nope"})["ok"]


def test_tables_carry_freshness_and_update_flags(weights):
    t = {x["id"]: x for x in call("tables")}
    assert "age_days" in t["index_weights"] and t["index_weights"]["updatable"] is True and t["free_float"]["updatable"] is False
