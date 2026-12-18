"""The JSON API (what the dashboard and `dh api` read): read-only guard, shapes, and the YAML-boolean trap."""
import json

import polars as pl
import pytest

from data_harness import api
from data_harness.paths import DATA_DIR
from data_harness.sources import listings

needs_lake = pytest.mark.skipif(not (DATA_DIR / "prices").exists(), reason="no data in this checkout")


# ---- SQL guard (no lake needed)
@pytest.mark.parametrize("q", [
    "select 1", "SELECT * FROM equity_ohlcv_1d LIMIT 5", "with x as (select 1) select * from x", "describe equity_ohlcv_1d",
    "select 'drop table' as s", "select * from instruments where name = 'copy of load'",
])
def test_sql_guard_accepts_reads(q):
    assert api.check_sql(q)


@pytest.mark.parametrize("q", [
    "drop table instruments", "select 1; select 2", "copy instruments to '/tmp/x.csv'", "select * from read_parquet('/etc/passwd')",
    "attach '/tmp/x.db'", "install httpfs", "select * from glob('/*')", "pragma database_list", "insert into t values (1)", "", "update t set a = 1",
    "select getenv('HOME')",
])
def test_sql_guard_rejects_writes_and_files(q):
    with pytest.raises(ValueError):
        api.check_sql(q)


def test_call_never_raises_and_reports_unknown_endpoints():
    assert api.call("nope")["ok"] is False
    r = api.call("sql", {"query": "drop table x"})
    assert r["ok"] is False and "read-only" in r["error"]


def test_dumps_is_strict_json():
    out = api.dumps({"a": float("nan"), "b": float("inf"), "c": [1.5, None]})
    assert json.loads(out) == {"a": None, "b": None, "c": [1.5, None]}


# ---- listings parsing (offline)
def test_us_name_cleanup():
    assert listings._short("Synchrony Financial Common Stock") == "Synchrony Financial"
    assert listings._short("Alibaba Group Holding Limited American Depositary Shares, each representing eight ordinary shares") == "Alibaba Group Holding Limited"
    assert listings._short("Apple Inc. - Common Stock") == "Apple Inc."


def test_yaml_norway_is_a_string():
    import yaml

    assert yaml.safe_load("a: [x, no]")["a"][1] is False  # the trap
    assert api.__name__  # the guard that stops it reaching the lake lives in validate.YAML_BOOLEANS
    from data_harness.validate import YAML_BOOLEANS

    assert "false" in YAML_BOOLEANS


def test_index_universe_quotes_norway():
    from data_harness import universe

    ix = universe.yaml_items("index")
    assert "false" not in set(ix["market"].cast(pl.String).str.to_lowercase())
    assert ix.filter(pl.col("symbol") == "OSEBX.OL")["market"][0] == "no"


# ---- on the real lake
@needs_lake
def test_endpoints_return_json_ready_data():
    for ep, params in [("overview", {}), ("tables", {}), ("table", {"id": "equity_ohlcv_1d"}), ("markets", {}), ("watch", {}), ("sources", {}),
                       ("skills", {}), ("quality", {}), ("search", {"q": "brent"}), ("macro_list", {"q": "unemployment"}),
                       ("instruments", {"market": "us", "limit": 3}), ("instruments", {"q": "gold"})]:
        r = api.call(ep, params)
        assert r["ok"], (ep, r)
        json.loads(api.dumps(r))


@needs_lake
def test_series_rows_compare_and_sql():
    s = api.call("series", {"table": "future_ohlcv_1d", "market": "global", "symbol": "CL=F", "start": "2024-01-01"})["data"]
    assert s["points"] > 100 and len(s["dates"]) == len(s["close"])
    r = api.call("rows", {"table": "equity_ohlcv_1d", "market": "us", "symbol": "AAPL", "limit": 3})["data"]
    assert r["returned"] == 3 and r["rows"][0]["symbol"] == "AAPL"
    c = api.call("compare", {"items": [{"table": "future_ohlcv_1d", "market": "global", "symbol": "CL=F"},
                                         {"table": "future_ohlcv_1d", "market": "global", "symbol": "BZ=F"}], "start": "2022-01-01"})["data"]
    assert c["corr"][0][1] > 0.8  # Brent and WTI move together
    assert len(c["lead_lag"]) == 41
    q = api.call("sql", {"query": "select count(*) n from instruments"})["data"]
    assert q["rows"][0]["n"] > 1000


@needs_lake
def test_every_market_code_is_iso_like():
    bad = [m["market"] for m in api.call("markets")["data"] if m["market"] in {"false", "true", "none", "null"}]
    assert not bad


# ---- /api/healthz (Docker and Traefik healthchecks)
def test_healthz_is_the_cheapest_endpoint_and_touches_no_data(monkeypatch):
    monkeypatch.setattr(api, "_has_data", lambda: pytest.fail("healthz must not look at the lake"))
    assert api.call("healthz") == {"ok": True, "data": {"status": "ok"}}
    assert "healthz" in api.ENDPOINTS and "healthz" not in api.ACTIONS


def test_healthz_over_http_with_and_without_the_api_prefix():
    import threading
    import urllib.request

    srv = api.make_server("127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        for path in ("healthz", "api/healthz"):
            with urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/{path}", timeout=10) as r:
                assert r.status == 200 and json.load(r) == {"ok": True, "data": {"status": "ok"}}
    finally:
        srv.shutdown()


def test_web_app_exposes_healthz():
    from data_harness.paths import ROOT

    route = (ROOT / "web" / "src" / "app" / "api" / "healthz" / "route.ts").read_text()
    assert "/healthz" in route and "503" in route
    assert '"healthz"' in (ROOT / "web" / "src" / "lib" / "server.ts").read_text()
    assert "/api/healthz" in (ROOT / "Dockerfile").read_text()
