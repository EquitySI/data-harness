"""The rules of an update that is honest (logic.json: UPD and EMP), on many made-up cases."""

from __future__ import annotations

import math
from collections import Counter
from datetime import date, timedelta

import polars as pl
from hypothesis import example, given, settings
from hypothesis import strategies as st

from dth import gaps, price_rows
from logic.every import AT_ONCE, CASES, PHASES, every

# ---------------------------------------------------------------------------------------------------- what an update did not get
OK, ERROR, HALF, UNKNOWN = "ok", "error", "half", "unknown"
MARKETS = ("hu", "pl")
script = st.tuples(
    st.fixed_dictionaries({m: st.tuples(st.sampled_from((OK, ERROR, HALF)), st.sampled_from((OK, ERROR, HALF))) for m in MARKETS}),       # what the list does, twice
    st.fixed_dictionaries({m: st.lists(st.tuples(st.sampled_from((OK, ERROR, UNKNOWN)), st.sampled_from((OK, ERROR, UNKNOWN))), max_size=3) for m in MARKETS}))  # each symbol


def play(lists: dict, symbols: dict):
    """The real `Gaps` against sources that follow the script. -> its answer, how often each list and symbol was asked, what is stored, the pauses."""
    asked, stored, pauses = Counter(), set(), []
    g = gaps.Gaps(log=lambda m: None, sleep=pauses.append)
    names = {m: [f"{m}{i}" for i in range(len(symbols[m]))] for m in MARKETS}
    market_of = {s: m for m in MARKETS for s in names[m]}
    acts = {s: act for m in MARKETS for s, act in zip(names[m], symbols[m])}

    def ask(some: list[str]) -> dict[str, str]:
        lost = {}
        for s in some:
            act = acts[s][min(asked[s], 1)]
            asked[s] += 1
            if act == ERROR:
                lost[s] = f"try {asked[s]}"
            elif act == OK:
                stored.add(s)
        return lost

    for m in MARKETS:
        done: set[str] = set()

        def fetch(m=m):
            act = lists[m][min(asked[m], 1)]
            asked[m] += 1
            if act == ERROR:
                raise OSError("down")
            if act == HALF:
                raise gaps.Incomplete(names[m][:1], "page 2")
            return names[m]

        def use(got, done=done):
            g.ask(ask, [s for s in got if s not in done], market_of)
            done.update(got)

        g.listing(m, fetch, use)
    return g.settle(), asked, stored, pauses, acts, names


def reached(lists: dict, m: str, i: int) -> bool:
    """Did a list that came name symbol i of this market?"""
    tries = lists[m][:1] if lists[m][0] == OK else lists[m]
    return OK in tries or (HALF in tries and i == 0)


FIXED = [({"hu": (OK, OK), "pl": (ERROR, OK)}, {"hu": [(ERROR, OK), (UNKNOWN, OK)], "pl": [(ERROR, ERROR)]}),
         ({"hu": (HALF, ERROR), "pl": (HALF, OK)}, {"hu": [(ERROR, ERROR), (OK, OK)], "pl": [(ERROR, OK), (ERROR, ERROR)]}),
         ({"hu": (OK, OK), "pl": (OK, OK)}, {"hu": [(OK, OK)], "pl": [(UNKNOWN, OK)]})]


@every(script, *FIXED)
def test_upd_1_what_an_error_took_is_asked_for_once_more(lists, symbols):
    _, asked, stored, pauses, acts, names = play(lists, symbols)
    want = {m: 1 if lists[m][0] == OK else 2 for m in MARKETS}
    came = set()
    for m in MARKETS:
        for i, s in enumerate(names[m]):
            if reached(lists, m, i):
                want[s] = 2 if acts[s][0] == ERROR else 1
                if acts[s][0] == OK or (acts[s][0] == ERROR and acts[s][1] == OK):
                    came.add(s)
    assert +asked == Counter(want), f"UPD-R1: {lists} {symbols}: expected {want}, asked {dict(asked)}"
    assert stored == came, f"UPD-R1: {lists} {symbols}: expected {came} stored, got {stored}"
    again = any(lists[m][0] != OK for m in MARKETS) or any(n == 2 for n in want.values())
    assert pauses == [gaps.PAUSE] * again, f"UPD-R1: {lists} {symbols}: {len(pauses)} pauses"


@every(script, *FIXED)
def test_upd_2_what_is_missing_is_named_and_nothing_else(lists, symbols):
    missing, _, _, _, acts, names = play(lists, symbols)
    want = [(m, None) for m in MARKETS if lists[m][0] != OK and lists[m][1] != OK]
    for m in MARKETS:
        n = sum(reached(lists, m, i) and acts[s] == (ERROR, ERROR) for i, s in enumerate(names[m]))
        want += [(m, n)] if n else []
    assert Counter((x["market"], x["symbols"]) for x in missing) == Counter(want), f"UPD-R2: {lists} {symbols}: expected {want}, got {missing}"
    assert all(x["reason"] in ("OSError: down", "page 2", "try 2") for x in missing), f"UPD-R2: a reason is missing: {missing}"


def test_upd_2_a_symbol_that_another_list_got_is_not_missing():
    g = gaps.Gaps(log=lambda m: None, sleep=lambda s: None)
    g.ask(lambda some: {s: "locked" for s in some}, ["a", "b"], {"a": "hu", "b": "hu"})
    g.ask(lambda some: {}, ["a"], {"a": "hu"})
    assert g.settle() == [{"market": "hu", "symbols": 1, "reason": "locked"}]


def test_upd_1_the_second_time_asks_for_no_more_at_once_than_the_first(monkeypatch):
    monkeypatch.setattr(gaps, "BATCH", 2)
    asked, names = [], ["a", "b", "c", "d", "e"]
    g = gaps.Gaps(log=lambda m: None, sleep=lambda s: None)
    g.ask(lambda some: asked.append(some) or {s: "limit" for s in some}, names, dict.fromkeys(names, "hu"))
    assert g.settle() == [{"market": "hu", "symbols": 5, "reason": "limit"}]
    assert asked == [names, ["a", "b"], ["c", "d"], ["e"]]


# ---------------------------------------------------------------------------------------------------- rows that are no prices
TABLES = ("equity_ohlcv_1d", "etf_ohlcv_1d", "index_ohlcv_1d", "fx_ohlcv_1d", "future_ohlcv_1d", "crypto_ohlcv_1d")
KINDS = ("zeros", "repeat", "new price", "traded", "moved", "no volume given", "zeros but traded")
STARTS = (date(2013, 6, 10), date(2025, 12, 15), date(2026, 11, 2))              # around the new week of Riyadh, of Tel Aviv, and an ordinary time
lake = st.tuples(st.sampled_from(TABLES), st.sampled_from(("hu", "sa", "il", "us", "xx", "crypto")), st.sampled_from(STARTS),
                 st.lists(st.tuples(st.integers(0, 40), st.integers(0, 2), st.sampled_from(KINDS)), min_size=AT_ONCE, max_size=AT_ONCE))


def closed(market: str, d: date) -> bool:
    """The weekend, written once more by hand: 5 is Saturday."""
    day = d.weekday()
    if market in ("hu", "us"):
        return day in (5, 6)
    if market == "sa":
        return day in ((3, 4) if d < date(2013, 6, 29) else (4, 5))
    return market == "il" and day in ((4, 5) if d < date(2026, 1, 5) else (5, 6))


def table_of(start: date, drawn: list) -> list[tuple]:
    """symbol, date, open, high, low, close, volume, kind; one row for a symbol and a day, in the order of the lake."""
    out, last = [], {}
    for (s, d), kind in sorted({(s, d): kind for d, s, kind in drawn}.items()):
        c = last.get(s, 10.0)
        if kind in ("new price", "traded", "moved", "no volume given"):
            c += 1
        o, h, lo, v = {"zeros": (0, 0, 0, 0), "traded": (c, c, c, 5), "moved": (c, c + 1, c, 0), "no volume given": (c, c, c, None), "zeros but traded": (0, 0, 0, 5)}.get(kind, (c, c, c, 0))
        if kind != "zeros":
            last[s] = c
        out.append((f"S{s}", start + timedelta(days=d), float(o), float(h), float(lo), c, v if v is None else float(v), kind))
    return out


def no_prices(table: str, market: str, rows: list[tuple]) -> set[tuple]:
    """The statement of EMP-R1, row by row."""
    out = {r[:2] for r in rows if r[7] == "zeros"}
    if table not in ("equity_ohlcv_1d", "etf_ohlcv_1d"):
        return out
    for d in {r[1] for r in rows if closed(market, r[1])}:
        day = [r for r in rows if r[1] == d]
        if all(r[7] == "zeros" or (r[7] == "repeat" and any(x[0] == r[0] and x[1] < d and x[7] != "zeros" for x in rows)) for r in day):
            out |= {r[:2] for r in day}
    return out


def lakes(test):
    sunday = [("equity_ohlcv_1d", "hu", STARTS[2], [(4, 0, "traded"), (4, 1, "traded"), (6, 0, "repeat"), (6, 1, "zeros"), (13, 0, "traded"), (13, 1, "zeros"), (20, 0, "new price")]),
              ("equity_ohlcv_1d", "sa", STARTS[0], [(2, 0, "traded"), (3, 0, "repeat"), (24, 0, "repeat"), (25, 0, "repeat")]),
              ("index_ohlcv_1d", "us", STARTS[2], [(4, 0, "new price"), (6, 0, "repeat"), (7, 0, "zeros")])]

    def run(case):
        table, market, start, drawn = case
        rows = table_of(start, drawn)
        frame = pl.DataFrame([r[:7] for r in rows], schema={"symbol": pl.String, "date": pl.Date, **{c: pl.Float64 for c in ("open", "high", "low", "close", "volume")}}, orient="row")
        test(table, market, rows, frame)

    run.__name__, run.__module__, run.__doc__ = test.__name__, test.__module__, test.__doc__
    run = given(lake)(run)
    for case in sunday:
        run = example(case)(run)
    return settings(max_examples=math.ceil(CASES / AT_ONCE), deadline=None, database=None, phases=PHASES)(run)


@lakes
def test_emp_1_every_empty_row_goes(table, market, rows, frame):
    kept = price_rows.without(frame, price_rows.empty(frame.lazy(), table, market))
    left = no_prices(table, market, rows) & set(kept.select("symbol", "date").iter_rows())
    assert not left, f"EMP-R1: {table} {market}: expected these rows to go: {sorted(left)} of {rows}"


@lakes
def test_emp_2_no_other_row_changes(table, market, rows, frame):
    kept = price_rows.without(frame, price_rows.empty(frame.lazy(), table, market))
    gone = no_prices(table, market, rows)
    want = [r[:7] for r in rows if r[:2] not in gone]
    assert kept.rows() == want, f"EMP-R2: {table} {market}: expected {len(want)} rows as they were, got {kept.height} of {rows}"
    assert price_rows.empty(kept.lazy(), table, market).is_empty(), f"EMP-R2: {table} {market}: a second update takes more out of {rows}"


def test_emp_2_a_file_without_these_columns_is_left_alone():
    """The register describes every file of a lake, also one that a user or another program wrote."""
    frame = pl.DataFrame({"symbol": ["S"], "date": [date(2026, 11, 8)], "close": [1.0]})
    assert price_rows.empty(frame.lazy(), "equity_ohlcv_1d", "hu").is_empty()
    assert price_rows.last_day(frame.lazy(), "equity_ohlcv_1d", "hu") == date(2026, 11, 8)


@lakes
def test_emp_3_the_newest_day_is_that_of_a_real_row(table, market, rows, frame):
    gone = no_prices(table, market, rows)
    want = max((r[1] for r in rows if r[:2] not in gone), default=None)
    got = price_rows.last_day(frame.lazy(), table, market)
    assert got == want, f"EMP-R3: {table} {market}: expected {want}, got {got} of {rows}"
