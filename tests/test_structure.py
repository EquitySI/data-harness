"""Market-structure sources and jobs: parsers on canned files, merge priority, and the jobs on a temporary lake (no network)."""

import io
from datetime import date

import pandas as pd
import polars as pl
import pytest

from data_harness import store, structure
from data_harness.sources import indices, shares, taxonomy


class Resp:
    def __init__(self, content=b"", payload=None):
        self.content, self._p = content, payload
        self.text = content.decode("utf-8", "replace") if isinstance(content, bytes) else content

    def json(self):
        return self._p


def test_roc_dates_and_cn_symbols():
    assert indices._roc("1151109") == date(2026, 11, 9)
    assert indices._roc("") is None
    assert [indices.cn_symbol(c) for c in ("600519", "000001", "300750", "688008", "830799", "920001")] == ["600519.SS", "000001.SZ", "300750.SZ", "688008.SS", None, None]
    assert indices._pct("0.0047%") == pytest.approx(0.000047) and indices._pct("7.85") == pytest.approx(0.0785) and indices._pct("x") is None


def test_topix_weights_and_tiers_skip_footer(monkeypatch):
    csv = ("Date,Issue,Code,Sector,Component Weight (TOPIX),New Index Series Code\n"
           "20260930,Toyota,7203,Transport,3.1%,TOPIX Core30\n20260930,Small Co,1301,Foods,0.0047%,TOPIX Small 1\n"
           "Notes: weights are float adjusted,,,,,\n").encode()
    monkeypatch.setattr(indices.http, "get", lambda *a, **k: Resp(csv))
    d = indices.topix()
    top = d.filter(pl.col("index") == "TOPIX")
    assert sorted(top["symbol"]) == ["1301.T", "7203.T"] and top["weight"].sum() == pytest.approx(0.031047)
    assert set(d["index"]) == {"TOPIX", "TOPIX_CORE30", "TOPIX100", "TOPIX500", "TOPIX_SMALL1"}   # Core30 is inside TOPIX 100 and 500
    assert d["as_of"].unique().to_list() == [date(2026, 9, 30)]
    assert d.filter(pl.col("index") == "TOPIX_SMALL1")["weight"].null_count() == 1                  # tiers carry membership only


def test_ssga_holdings_drop_cash_and_futures(monkeypatch):
    rows = [["Fund Name:", "SPDR TEST", *[None] * 6], ["Ticker Symbol:", "SPY", *[None] * 6], ["Holdings:", "As of 06-Nov-2026", *[None] * 6], [None] * 8,
            ["Name", "Ticker", "Identifier", "SEDOL", "Weight", "Sector", "Shares Held", "Local Currency"],
            ["APPLE INC", "AAPL", "x", "y", "7.85", "-", "177,421,707", "USD"], ["BERKSHIRE", "BRK.B", "x", "y", "1.5", "-", "100", "USD"],
            ["U.S. Dollar", "CASH_USD", "x", "y", "0.5", "-", "1", "USD"], ["E-MINI RUSS", "RTYZ6", "x", "y", "-0.01", "-", "1", "USD"],
            ["Before investing, consider...", None, None, None, None, None, None, None]]
    monkeypatch.setattr(indices.http, "get", lambda *a, **k: Resp(b"x"))
    monkeypatch.setattr(indices.pd, "read_excel", lambda *a, **k: pd.DataFrame(rows))
    d = indices.ssga("spy")
    assert d["symbol"].to_list() == ["AAPL", "BRK-B"] and d["index"].unique().to_list() == ["SPX"]
    assert d["as_of"][0] == date(2026, 11, 6) and d["weight"][0] == pytest.approx(0.0785) and d["shares_held"][0] == 177421707.0


def test_wics_keeps_missing_weight_null(monkeypatch):
    payload = {"info": {"TRD_DT": "/Date(1794150000000)/"}, "list": [{"CMP_CD": "005930", "CMP_KOR": "Samsung", "WGT": 37.49, "APT_SHR_CNT": 100},
                                                                      {"CMP_CD": "000660", "CMP_KOR": "Hynix", "WGT": None, "APT_SHR_CNT": None}]}
    monkeypatch.setattr(indices.http, "get", lambda *a, **k: Resp(b"x", payload))
    d = indices.wics("G45", date(2026, 11, 9))
    assert d["weight"].to_list() == [pytest.approx(0.3749), None] and d["index_shares"].to_list() == [100.0, None]   # no zero-fill


def test_em_symbols_and_merge_priority():
    assert shares.em_symbol("cn", "600519") == "600519.SS" and shares.em_symbol("cn", "000001") == "000001.SZ" and shares.em_symbol("cn", "830799") is None
    assert shares.em_symbol("hk", "00700") == "0700.HK" and shares.em_symbol("hk", "80700") == "80700.HK" and shares.em_symbol("us", "BRK_B") == "BRK-B"
    official = shares._frame([{"market": "tw", "symbol": "2330.TW", "shares_outstanding": 100.0, "foreign_ownership_ratio": 0.7}], "twse_tpex")
    vendor = shares._frame([{"market": "tw", "symbol": "2330.TW", "shares_outstanding": 90.0, "float_shares": 45.0, "market_cap": 5.0},
                            {"market": "jp", "symbol": "7203.T", "shares_outstanding": 10.0, "float_shares": 20.0}], "yahoo")
    m = shares.merge([official, vendor]).sort("symbol")
    tw = m.filter(pl.col("symbol") == "2330.TW").row(0, named=True)
    assert tw["shares_outstanding"] == 100.0 and tw["shares_source"] == "twse_tpex" and tw["float_shares"] == 45.0 and tw["float_source"] == "yahoo"
    assert tw["free_float_ratio"] == pytest.approx(0.5)                    # vendor float / vendor shares, not the official count
    assert tw["foreign_ownership_ratio"] == 0.7 and tw["market_cap"] == 5.0
    assert m.filter(pl.col("symbol") == "7203.T")["free_float_ratio"][0] is None   # float above shares: not a ratio


def test_twse_industry_names():
    assert taxonomy.TWSE_INDUSTRY["24"] == "半導體業" and "99" not in taxonomy.TWSE_INDUSTRY


@pytest.fixture()
def inst(lake):
    store.write_table("instruments", pl.DataFrame({"asset_class": ["equity"] * 4, "market": ["jp", "jp", "kr", "de"], "symbol": ["7203.T", "1301.T", "005930.KS", "SAP.DE"],
                                                   "name": list("abcd"), "exchange": ["Prime", "Prime", "KOSPI", "XETRA"], "source": ["t"] * 4}), mode="replace")


def test_index_weights_job_writes_weights_and_membership(inst, monkeypatch):
    def fake_topix():
        return indices._frame([{"market": "jp", "index": "TOPIX", "symbol": "7203.T", "name": "T", "as_of": date(2026, 9, 30), "weight": 0.03, "source": "jpx", "source_url": "u"},
                               {"market": "jp", "index": "TOPIX_CORE30", "symbol": "7203.T", "name": "T", "as_of": date(2026, 9, 30), "source": "jpx", "source_url": "u"}])

    def fake_wics():
        return indices._frame([{"market": "kr", "index": "WICS_G45", "symbol": "005930.KS", "name": "S", "as_of": date(2026, 11, 8), "weight": 0.37, "index_shares": 5e9,
                                "source": "wiseindex", "source_url": "u"}])

    def fake_sxxp():
        return indices._frame([{"market": "eu", "index": "SXXP", "symbol": "SAP.DE", "name": "SAP", "as_of": date(2026, 11, 10), "source": "wikipedia", "source_url": "u"},
                               {"market": "eu", "index": "SXXP", "symbol": "ZZZ.PA", "name": "not in lake", "as_of": date(2026, 11, 10), "source": "wikipedia", "source_url": "u"}])

    monkeypatch.setattr(structure, "_providers", lambda: [("jpx", "jp", "TOPIX", fake_topix), ("wiseindex", "kr", "WICS_G45", fake_wics), ("wikipedia", "eu", "SXXP", fake_sxxp),
                                                           ("csindex", "cn", "CSI300", lambda: (_ for _ in ()).throw(RuntimeError("down")))])
    structure.refresh_index_weights(False, None)                       # a failing provider is skipped, the others are written
    w = store.load("index_weights")
    assert sorted(w["index"]) == ["TOPIX", "WICS_G45"] and w.filter(pl.col("index") == "TOPIX")["index_weight"][0] == 0.03
    assert w.filter(pl.col("index") == "WICS_G45")["index_shares"][0] == 5_000_000_000 and w["available_basis"].unique().to_list() == ["retrieval_time"]
    m = store.load("index_membership")
    assert set(m["index"]) == {"TOPIX", "TOPIX_CORE30", "WICS_G45", "SXXP"}
    assert m.filter(pl.col("index") == "SXXP")["market"].to_list() == ["de"]            # listing market from the lake; names outside it dropped
    assert dict(zip(m["index"], m["quality"]))["TOPIX"] == "official_file" and dict(zip(m["index"], m["quality"]))["SXXP"] == "wikipedia_list"
    structure.refresh_index_weights(False, None)                       # idempotent
    assert store.load("index_weights").height == 2


def test_share_structure_job_float_for_members_and_carry_over(inst, monkeypatch):
    store.write_table("index_membership", pl.DataFrame({"market": ["jp"], "index": ["TOPIX"], "symbol": ["7203.T"], "effective_date": [date(2026, 9, 30)]}), mode="replace")
    calls = []

    def fake_yahoo(market_of, **kw):
        calls.append(sorted(market_of))
        return shares._frame([{"market": m, "symbol": s, "shares_outstanding": 100.0, "float_shares": 80.0} for s, m in market_of.items()], "yahoo")

    monkeypatch.setattr(shares, "yahoo", fake_yahoo)
    structure.refresh_share_structure(False, ["jp"])
    d = store.load("share_structure")
    assert calls == [["7203.T"]]                                       # not 1301.T: not an index member
    assert d["symbol"].to_list() == ["7203.T"] and d["free_float_ratio"][0] == pytest.approx(0.8) and d["float_source"][0] == "yahoo"
    structure.refresh_share_structure(False, ["jp"])                   # fetched less than YAHOO_TTL_DAYS ago: carried over, no new call
    assert calls == [["7203.T"]] and store.load("share_structure")["free_float_ratio"][0] == pytest.approx(0.8)
