from datetime import date, datetime

import polars as pl

import data_harness as dh


def d(y, m, dd):
    return date(y, m, dd)


def test_asof_join_close_vs_open():
    panel = pl.DataFrame({"symbol": ["A"] * 3, "date": [d(2024, 1, 1), d(2024, 1, 2), d(2024, 1, 3)]})
    right = pl.DataFrame({"symbol": ["A"], "available_at": [datetime(2024, 1, 2, 15, 0)], "v": [1.0]})
    close = dh.asof_join(panel, right, by="symbol", decision="close")
    opn = dh.asof_join(panel, right, by="symbol", decision="open")
    assert close["v"].to_list() == [None, 1.0, 1.0]       # published on the 2nd: usable at the close of the 2nd
    assert opn["v"].to_list() == [None, None, 1.0]        # usable at the open of the 3rd


def ff_rows(rows):
    return pl.DataFrame(rows, schema={"index": pl.String, "symbol": pl.String, "effective_date": pl.Date, "available_at": pl.Datetime("ms"),
                                      "free_float_factor": pl.Float64, "capping_factor": pl.Float64, "index_shares": pl.Int64}, orient="row")


def test_free_float_membership_and_late_notice():
    ff = ff_rows([
        ("VN30", "AAA", d(2024, 1, 1), datetime(2023, 12, 15), 0.5, 1.0, 100), ("VN30", "BBB", d(2024, 1, 1), datetime(2023, 12, 15), 0.4, 1.0, 100),
        # second review: BBB leaves, CCC joins; the notice was published LATE (Feb 10) for an effective date of Feb 1
        ("VN30", "AAA", d(2024, 2, 1), datetime(2024, 2, 10), 0.6, 1.0, 100), ("VN30", "CCC", d(2024, 2, 1), datetime(2024, 2, 10), 0.3, 1.0, 100),
    ])
    dates = [d(2024, 1, 15), d(2024, 2, 5), d(2024, 2, 12)]
    panel = pl.DataFrame({"symbol": [s for s in ("AAA", "BBB", "CCC") for _ in dates], "date": dates * 3})
    out = dh.free_float_asof(panel, ff, index="VN30", mode="applied").sort("symbol", "date")
    got = {(r["symbol"], r["date"]): r["free_float_factor"] for r in out.iter_rows(named=True)}
    assert got[("AAA", d(2024, 1, 15))] == 0.5 and got[("BBB", d(2024, 1, 15))] == 0.4
    assert got[("AAA", d(2024, 2, 5))] == 0.5                      # late notice: old factor still applies on Feb 5
    assert got[("BBB", d(2024, 2, 5))] == 0.4
    assert got[("AAA", d(2024, 2, 12))] == 0.6 and got[("CCC", d(2024, 2, 12))] == 0.3
    assert got[("BBB", d(2024, 2, 12))] is None                    # left the index: no stale factor
    known = dh.free_float_asof(panel, ff, index="VN30", mode="known").sort("symbol", "date")
    kg = {(r["symbol"], r["date"]): r["free_float_factor"] for r in known.iter_rows(named=True)}
    assert kg[("CCC", d(2024, 1, 15))] is None and kg[("AAA", d(2024, 2, 12))] == 0.6


def facts(rows):
    return pl.DataFrame(rows, schema={"symbol": pl.String, "concept": pl.String, "period_start": pl.Date, "period_end": pl.Date, "basis": pl.String,
                                      "value": pl.Float64, "available_at": pl.Datetime("ms")}, orient="row")


def test_fundamentals_asof_lag_rule_restatement_and_comparatives():
    f = facts([
        ("A", "ni", d(2023, 10, 1), d(2023, 12, 31), "10-Q", 10.0, datetime(2024, 2, 1)),
        ("A", "ni", d(2024, 1, 1), d(2024, 3, 31), "10-Q", 11.0, datetime(2024, 5, 1)),
        ("A", "ni", d(2023, 10, 1), d(2023, 12, 31), "10-Q", 99.0, datetime(2024, 6, 1)),   # later filing republishes an OLD quarter (comparative)
        ("A", "ni", d(2024, 1, 1), d(2024, 3, 31), "10-Q", 12.0, datetime(2024, 7, 1)),     # restatement of Q1
    ])
    panel = pl.DataFrame({"symbol": ["A"] * 4, "date": [d(2024, 1, 15), d(2024, 5, 15), d(2024, 6, 15), d(2024, 7, 15)]})
    out = dh.fundamentals_asof(panel, f, concepts=["ni"], duration="quarter").sort("date")
    assert out["ni"].to_list() == [None, 11.0, 11.0, 12.0]          # comparative of Q4 must not regress the value; restatement wins from its publication
    # no publication time: quarterly lag rule of 45 days after period end
    g = facts([("B", "rev", d(2024, 1, 1), d(2024, 3, 31), "QUARTER", 5.0, None)]).with_columns(pl.col("available_at").cast(pl.Datetime("ms")))
    pb = pl.DataFrame({"symbol": ["B", "B"], "date": [d(2024, 5, 10), d(2024, 5, 20)]})
    ob = dh.fundamentals_asof(pb, g, concepts=["rev"], basis="QUARTER").sort("date")
    assert ob["rev"].to_list() == [None, 5.0]
