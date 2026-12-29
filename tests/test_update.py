"""`dth update`: planning, progress (percent, jobs, lock, cancel) and the command line. Jobs are fakes: no network, no lake."""
import argparse
import json
import os
import sqlite3
from datetime import date, timedelta
from pathlib import Path

import fake_yahoo
import polars as pl
import pytest

from dth import commit, dates, gaps, progress, refresh, store, updater, validate
from dth.sources import listings, wikipedia


@pytest.fixture()
def fake(lake, tmp_path, monkeypatch):
    jobs = tmp_path / "jobs"
    monkeypatch.setattr(progress, "JOBS_DIR", jobs)
    monkeypatch.setattr(progress, "LOCK_FILE", jobs / "update.lock")
    monkeypatch.setattr(progress, "TIMING_FILE", tmp_path / "timing.json")
    monkeypatch.setattr(progress, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(progress, "FLUSH_EVERY", 0)
    monkeypatch.setattr(refresh, "purge_incomplete", lambda tables: None)
    monkeypatch.setattr(refresh, "build_stats", lambda: None)
    monkeypatch.setattr(refresh.yahoo, "use_own_cache", lambda: None)
    seen = []

    def alpha(full, only):
        seen.append(("alpha", full, only))
        for i in range(1, 5):
            progress.sub(i, 4, "alpha batch")

    def beta(full, only):
        raise RuntimeError("source is down")

    def gamma(full, only):
        seen.append(("gamma", full, only))
        with progress.frame(0, 0.5):
            progress.sub(1, 2)
        with progress.frame(0.5, 1.0):
            progress.sub(1, 1)

    monkeypatch.setattr(refresh, "JOBS", {"alpha": alpha, "beta": beta, "gamma": gamma})
    monkeypatch.setattr(refresh, "ALIASES", {"alpha_extra": ["alpha"]})
    return seen


def states_of(job_id):
    return json.loads((progress.JOBS_DIR / f"{job_id}.json").read_text())


def test_normalize_validates_names():
    p = updater.normalize({"datasets": "equity_ohlcv_1d,macro", "only": "us, jp", "full": 1})
    assert p == {"datasets": ["equity_ohlcv_1d", "macro"], "skill": None, "only": ["us", "jp"], "full": True}
    with pytest.raises(ValueError, match="unknown dataset"):
        updater.normalize({"datasets": ["nope"]})
    with pytest.raises(ValueError, match="unknown data skill"):
        updater.normalize({"skill": "nope"})
    with pytest.raises(ValueError, match="--only"):
        updater.normalize({"only": ["us; rm -rf /"]})


def test_resolve_keeps_execution_order_and_aliases(fake):
    assert updater.resolve(updater.normalize({"datasets": ["gamma", "alpha_extra"]})) == ["alpha", "gamma"]   # JOBS order, alias expanded
    assert updater.resolve(updater.normalize({})) == ["alpha", "beta", "gamma"]


def test_run_reports_percent_jobs_and_failures(fake):
    seen_states = []
    final = updater.run({}, job_id="t1", sink=seen_states.append, echo=False, handle_signals=False)
    assert final["state"] == "done" and final["percent"] == 100.0
    assert final["failed_jobs"] == ["beta"]
    assert [j["status"] for j in final["jobs"]] == ["done", "failed", "done"]
    pcts = [s["percent"] for s in seen_states]
    assert pcts == sorted(pcts) and pcts[0] <= 1 and max(p for p in pcts[:-1]) < 100       # never goes backwards, never 100 before the end
    assert any(s["sub"] and s["sub"]["label"] == "alpha batch" for s in seen_states)
    assert any("source is down" in line for line in final["tail"])
    assert states_of("t1")["state"] == "done"
    assert not progress.LOCK_FILE.exists()                                                     # lock released


def test_run_passes_scope_to_the_jobs(fake):
    updater.run({"datasets": ["alpha"], "only": "us", "full": True}, job_id="t2", echo=False, handle_signals=False)
    assert fake == [("alpha", True, ["us"])]


def test_frames_split_a_job_into_shares(fake):
    tr = progress.Tracker("t3", {}, ["alpha"], echo=False)
    progress.begin(tr)
    try:
        tr.job_start("alpha")
        with progress.frame(0.0, 0.5):
            progress.sub(1, 2)
            assert tr.frac == pytest.approx(0.25)       # half of the first half
        assert tr.frac == pytest.approx(0.5)            # leaving a frame completes its share
        with progress.frame(0.5, 1.0):
            with progress.frame(0.0, 0.5):
                progress.sub(1, 2)
                assert tr.frac == pytest.approx(0.625)  # nested: a quarter into the second half
            assert tr.frac == pytest.approx(0.75)
        assert tr.frac == pytest.approx(1.0)
        progress.sub(0, 1)                              # never goes backwards
        assert tr.frac == pytest.approx(1.0)
    finally:
        progress.end()


def test_only_one_update_at_a_time(fake):
    assert progress.acquire("first") is None
    try:
        with pytest.raises(updater.Busy):
            updater.run({}, job_id="second", echo=False, handle_signals=False)
        assert updater.start({})["started"] is False                                          # background start returns the running job instead
    finally:
        progress.release()
    assert progress.acquire("third") is None
    progress.release()


def test_stale_lock_of_a_dead_process_is_ignored(fake):
    progress.JOBS_DIR.mkdir(parents=True)
    progress.LOCK_FILE.write_text(json.dumps({"pid": 2 ** 22 + 12345, "job": "ghost"}))
    assert progress.running() is None
    assert progress.acquire("new") is None
    progress.release()


def test_cancel_marks_the_job_and_frees_the_lock(fake, monkeypatch):
    def stopper(full, only):
        raise progress.Cancelled()

    monkeypatch.setattr(refresh, "JOBS", {"stopper": stopper, "alpha": refresh.JOBS["alpha"]})
    final = updater.run({}, job_id="t4", echo=False, handle_signals=False)
    assert final["state"] == "cancelled" and not progress.LOCK_FILE.exists()
    assert [j["status"] for j in final["jobs"]] == ["cancelled", "pending"]


def test_a_dead_process_is_reported_as_failed(fake):
    progress.JOBS_DIR.mkdir(parents=True)
    (progress.JOBS_DIR / "x.json").write_text(json.dumps({"id": "x", "state": "running", "pid": 2 ** 22 + 999, "percent": 40}))
    st = progress.read("x")
    assert st["state"] == "failed" and "ended without finishing" in st["error"]


def test_durations_are_learned_and_used_as_weights(fake):
    updater.run({"datasets": ["alpha"]}, job_id="t5", echo=False, handle_signals=False)
    t = json.loads(progress.TIMING_FILE.read_text())
    assert "alpha" in t and t["alpha"]["inc"] >= 0
    assert progress.expected_seconds("alpha") == t["alpha"]["inc"]
    assert progress.expected_seconds("nothing-known") == progress.DEFAULT_JOB_SECONDS
    assert progress.expected_seconds("equity_ohlcv_1d", full=True) > progress.expected_seconds("equity_ohlcv_1d")


def test_vendor_loops_that_only_log_counts_move_the_bar(fake):
    tr = progress.Tracker("t6", {}, ["alpha"], echo=False)
    tr.job_start("alpha")
    tr.note("    dchart 100/400")
    assert tr.sub_state["done"] == 100 and tr.frac == pytest.approx(0.25)
    tr.note("  40 symbols: incremental from 2026-01-01")
    assert tr.frac == pytest.approx(0.25)


def test_old_job_files_are_pruned(fake, monkeypatch):
    monkeypatch.setattr(progress, "KEEP_JOBS", 3)
    for i in range(6):
        updater.run({"datasets": ["gamma"]}, job_id=f"2026010{i}T000000-0000", echo=False, handle_signals=False)
    assert len(list(progress.JOBS_DIR.glob("*.json"))) == 3


# ---- command line
def ns(**kw):
    base = dict(datasets=[], tables=None, skill=None, only=None, full=False, plan=False, list=False, detach=False, follow=False, status=False, cancel=False, force=False,
                json=False, verbose=False, job_id=None)
    return argparse.Namespace(**{**base, **kw})


def test_cli_plan_and_list_and_status(fake, capsys, monkeypatch):
    monkeypatch.setattr(updater, "datasets", lambda: [{"name": j, "title": j, "domain": "", "skills": [], "feeds": [j], "last": "2026-01-01", "age_days": 3,
                                                       "expected_seconds": 5, "expected_full_seconds": 30} for j in refresh.JOBS])
    assert updater.cli(ns(plan=True, datasets=["alpha"])) == 0
    out = capsys.readouterr().out
    assert "alpha" in out and "beta" not in out and "1 jobs" in out
    assert updater.cli(ns(list=True)) == 0 and "alpha" in capsys.readouterr().out
    assert updater.cli(ns(status=True)) == 0 and "no update has run yet" in capsys.readouterr().out


def test_cli_run_exit_codes_and_json_lines(fake, capsys):
    assert updater.cli(ns(datasets=["alpha"], json=True)) == 0
    lines = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l.startswith("{")]
    assert lines and lines[-1]["state"] == "done" and lines[-1]["percent"] == 100.0
    assert updater.cli(ns()) == 1                         # beta fails -> non-zero, the others still ran
    out = capsys.readouterr().out
    assert "✓ alpha" in out and "✗ beta" in out and "failed jobs: beta" in out


def test_cli_rejects_unknown_dataset(fake, capsys):
    assert updater.cli(ns(datasets=["nope"])) == 2
    assert "unknown dataset" in capsys.readouterr().err


def test_cli_busy_exit_code(fake, capsys):
    progress.acquire("held")
    try:
        assert updater.cli(ns(datasets=["alpha"])) == 3
        assert "already running" in capsys.readouterr().err
    finally:
        progress.release()


def test_dh_update_flags_parse():
    from dth.cli import main

    with pytest.raises(SystemExit) as e:
        main(["update", "--help"])
    assert e.value.code == 0


# ---- API: the two actions are separate from the read-only endpoints
def test_actions_can_be_refused_and_errors_are_plain(fake):
    from dth import api

    r = api.call("update_start", {}, actions=False)
    assert not r["ok"] and "read-only" in r["error"]
    assert not api.call("update_cancel", {}, actions=False)["ok"]
    r = api.call("update_plan", {"datasets": ["nope"]})
    assert not r["ok"] and r["error"].startswith("unknown dataset")            # the message alone, no exception class
    assert api.call("update_status", {})["ok"]
    assert set(api.ACTIONS) == {"update_start", "update_cancel"} and not set(api.ACTIONS) & set(api.ENDPOINTS)


def test_http_actions_need_a_same_origin_post(fake, monkeypatch):
    import threading
    import urllib.error
    import urllib.request

    from dth import api

    started = []
    monkeypatch.setitem(api.ACTIONS, "update_start", lambda p: started.append(p) or {"started": True})
    srv = api.make_server("127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"

    def post(path, headers=None, data=b"{}"):
        req = urllib.request.Request(f"{base}/{path}", data=data, headers={"Content-Type": "application/json", **(headers or {})})
        try:
            return urllib.request.urlopen(req, timeout=10).status
        except urllib.error.HTTPError as e:
            return e.code

    try:
        assert post("update_start") == 200 and len(started) == 1                              # server-side caller: no Origin header
        assert post("update_start", {"Origin": f"http://127.0.0.1:{srv.server_address[1]}"}) == 200
        assert post("update_start", {"Origin": "http://evil.example"}) == 403                 # another site's page
        assert post("update_start", {"Sec-Fetch-Site": "cross-site"}) == 403
        assert len(started) == 2
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(f"{base}/update_start", timeout=10)                       # GET never starts anything
        assert e.value.code == 403
        monkeypatch.setenv("DTH_READONLY", "1")
        assert post("update_start") == 400 and len(started) == 2                              # read-only server
        assert post("update_status") == 200                                                   # reading is still fine
    finally:
        srv.shutdown()


# ---- an update says what it did not get (issue 32). The real yfinance, with made-up answers
EQUITY = "equity_ohlcv_1d"
SUNDAY = fake_yahoo.last(6)
FRIDAY = SUNDAY - timedelta(days=2)


@pytest.fixture()
def yahoo(fake, tmp_path, monkeypatch):
    """A lake with one share of Hungary, and an exchange list that names it and a new one."""
    from yfinance import cache

    monkeypatch.undo()                                      # the jobs are the real ones here
    monkeypatch.setattr(store, "DATA_DIR", tmp_path / "lake")
    monkeypatch.setattr(validate, "DATA_DIR", tmp_path / "lake")
    for name, value in {"JOBS_DIR": tmp_path / "jobs", "LOCK_FILE": tmp_path / "jobs" / "update.lock", "TIMING_FILE": tmp_path / "timing.json", "CACHE_DIR": tmp_path}.items():
        monkeypatch.setattr(progress, name, value)
    monkeypatch.setenv("DATABASE_DIR", str(tmp_path / "db"))
    monkeypatch.setattr(refresh, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(refresh.yahoo, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(refresh.yahoo.platformdirs, "user_cache_dir", lambda: str(tmp_path / "home cache"))
    monkeypatch.setattr(gaps, "PAUSE", 0)
    monkeypatch.setattr(refresh, "build_stats", lambda: None)
    monkeypatch.setattr(wikipedia, "constituents", lambda key: pl.DataFrame({c: [] for c in ("symbol", "name", "sector", "market", "index")}))
    for manager, field, value in ((cache._TzCacheManager, "_tz_cache", None), (cache._TzDBManager, "_db", None), (cache._TzDBManager, "_cache_dir", str(tmp_path / "shared"))):
        monkeypatch.setattr(manager, field, value)
    source = fake_yahoo.Yahoo(monkeypatch)
    source.bars = {"OLD.BD": [fake_yahoo.bar(FRIDAY)], "NEW.BD": [fake_yahoo.bar(FRIDAY)]}
    monkeypatch.setattr(listings, "LISTINGS", {"hu": lambda: fake_yahoo.listed("hu", "OLD.BD", "NEW.BD")})
    store.write_table("instruments", pl.DataFrame([{"asset_class": "equity", "market": "hu", "symbol": "OLD.BD", "name": "Old", "source": "exchange"}]))
    store.write_table(EQUITY, stored("hu", "OLD.BD", FRIDAY - timedelta(days=1)))
    return source


def stored(market, symbol, *days, **row):
    return pl.DataFrame([{"market": market, "symbol": symbol, "date": d, **{c: 10.0 for c in ("open", "high", "low", "close", "volume")}, **row} for d in days])


def lock_the_cache(folder: Path) -> sqlite3.Connection:
    """Another program writes into this cache of yfinance and does not let go."""
    folder.mkdir(parents=True, exist_ok=True)
    other = sqlite3.connect(folder / "tkr-tz.db", isolation_level=None)
    other.execute("PRAGMA journal_mode=wal")
    other.execute("CREATE TABLE _tz_kv (key VARCHAR(255) NOT NULL PRIMARY KEY, value VARCHAR(255)) WITHOUT ROWID")
    other.execute("BEGIN IMMEDIATE")
    return other


def in_lake(market="hu", table=EQUITY):
    return set(store.load(table, market=market).select("symbol", "date").iter_rows())


def test_a_list_that_fails_is_no_success(yahoo, monkeypatch, capsys):
    def down():
        raise RuntimeError("the exchange does not answer")

    monkeypatch.setattr(listings, "LISTINGS", {"hu": down})
    code = updater.cli(ns(datasets=[EQUITY], only="hu"))
    out = capsys.readouterr().out
    assert code != 0 and "hu" in out and "the exchange does not answer" in out


def test_a_list_that_works_at_the_second_try_is_a_success(yahoo, monkeypatch):
    answers = [RuntimeError("busy"), fake_yahoo.listed("hu", "OLD.BD", "NEW.BD")]

    def flaky():
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(listings, "LISTINGS", {"hu": flaky})
    final = fake_yahoo.update()
    assert not answers and final["jobs"][0]["status"] == "done" and final["partial_jobs"] == [] and "missing" not in final["jobs"][0]
    assert ("NEW.BD", FRIDAY) in in_lake()


def test_a_list_that_fails_leaves_the_other_markets_in_the_lake(yahoo, monkeypatch, capsys):
    def down():
        raise RuntimeError("the exchange does not answer")

    monkeypatch.setattr(listings, "LISTINGS", {"pl": down, "hu": listings.LISTINGS["hu"]})
    assert updater.cli(ns(datasets=[EQUITY], only="hu,pl", json=True, job_id="cut")) == 1
    final = json.loads([l for l in capsys.readouterr().out.splitlines() if l.startswith("{")][-1])
    assert (final["state"], final["failed_jobs"], final["partial_jobs"]) == ("done", [], [EQUITY])
    assert final["jobs"][0]["status"] == "partial"
    assert final["jobs"][0]["missing"] == [{"market": "pl", "symbols": None, "reason": "RuntimeError: the exchange does not answer"}]
    assert ("NEW.BD", FRIDAY) in in_lake()                                            # what came is kept
    assert not progress.TIMING_FILE.exists()                                          # a job that lacks data says nothing about how long it takes
    updater.cli(ns(status=True))
    assert "not complete: equity_ohlcv_1d" in (out := capsys.readouterr().out) and "pl: its list of symbols (RuntimeError: the exchange does not answer)" in out


def test_a_part_of_a_list_is_used_and_the_rest_is_missing(yahoo, monkeypatch):
    lists = [gaps.Incomplete(fake_yahoo.listed("hu", "OLD.BD"), "page 2 did not come"), gaps.Incomplete(fake_yahoo.listed("hu", "OLD.BD", "NEW.BD"), "page 3 did not come")]

    def halves():
        raise lists.pop(0)

    monkeypatch.setattr(listings, "LISTINGS", {"hu": halves})
    final = fake_yahoo.update()
    assert final["jobs"][0]["missing"] == [{"market": "hu", "symbols": None, "reason": "page 3 did not come"}]
    assert in_lake() >= {("OLD.BD", FRIDAY), ("NEW.BD", FRIDAY)} and yahoo.asked == {"OLD.BD": 1, "NEW.BD": 1}      # no symbol twice


def test_a_page_of_the_screener_that_fails_is_not_the_end_of_the_list(monkeypatch):
    import yfinance as yf

    monkeypatch.setattr("time.sleep", lambda s: None)
    page = [{"symbol": f"S{i}.BD", "quoteType": "EQUITY", "longName": "x"} for i in range(250)]

    def screen(q, size, offset, **kw):
        if offset:
            raise TimeoutError("read timed out")
        return {"quotes": page}

    monkeypatch.setattr(yf, "screen", screen)
    with pytest.raises(gaps.Incomplete, match="BUD from 250 on: TimeoutError: read timed out") as e:
        listings.screener("hu")
    assert e.value.got.height == 250
    monkeypatch.setattr(yf, "screen", lambda *a, **kw: {"quotes": []})
    with pytest.raises(RuntimeError, match="only empty answers"):
        listings.screener("hu")


def test_another_program_that_locks_the_shared_cache_costs_nothing(yahoo, tmp_path):
    (tmp_path / "home cache").mkdir()
    other = lock_the_cache(tmp_path / "home cache" / "py-yfinance")                   # where every program of this user has it by default
    try:
        final = fake_yahoo.update()
    finally:
        other.close()
    assert final["partial_jobs"] == [] and ("NEW.BD", FRIDAY) in in_lake()
    assert (tmp_path / "cache" / "yfinance" / "tkr-tz.db").exists()


def test_the_time_zones_that_are_known_come_along(yahoo, tmp_path):
    folder = tmp_path / "home cache" / "py-yfinance"
    lock = lock_the_cache(folder)
    lock.execute("INSERT INTO _tz_kv VALUES ('OLD.BD', 'Europe/Budapest')")
    lock.execute("COMMIT")
    lock.close()
    before = (folder / "tkr-tz.db").read_bytes()
    fake_yahoo.update()
    mine = sqlite3.connect(tmp_path / "cache" / "yfinance" / "tkr-tz.db")
    assert dict(mine.execute("SELECT key, value FROM _tz_kv")) == {"OLD.BD": "Europe/Budapest", "NEW.BD": "UTC"}
    mine.close()
    assert (folder / "tkr-tz.db").read_bytes() == before                              # the shared one is only read


def test_symbols_lost_to_a_locked_cache_are_counted(yahoo, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(refresh.yahoo, "use_own_cache", lambda: None)                # whatever locks it: the update has to say so
    other = lock_the_cache(tmp_path / "shared")
    try:
        code = updater.cli(ns(datasets=[EQUITY], only="hu"))
    finally:
        other.close()
    assert code == 1 and "missing  hu: 2 symbols (OperationalError: database is locked)" in capsys.readouterr().out
    assert in_lake() == {("OLD.BD", FRIDAY - timedelta(days=1))}
    assert json.loads((tmp_path / "cache" / "listing_no_data_hu.json").read_text()) == {}      # not put off for 30 days
    assert updater.cli(ns(datasets=[EQUITY], only="hu")) == 0 and in_lake() >= {("OLD.BD", FRIDAY), ("NEW.BD", FRIDAY)}


@pytest.mark.parametrize("error", [TimeoutError("read timed out"), ConnectionError("reset"), "limit"])
def test_symbols_lost_to_an_error_that_passes_come_at_the_end(yahoo, error):
    from yfinance.exceptions import YFRateLimitError

    yahoo.errors["NEW.BD"] = [YFRateLimitError() if error == "limit" else error]
    final = fake_yahoo.update()
    assert final["partial_jobs"] == [] and ("NEW.BD", FRIDAY) in in_lake()
    assert yahoo.asked == {"OLD.BD": 1, "NEW.BD": 2}
    assert store.load("instruments", symbols="NEW.BD").height == 1


def test_a_symbol_that_yahoo_does_not_know_is_no_error(yahoo, tmp_path):
    del yahoo.bars["NEW.BD"]
    final = fake_yahoo.update()
    assert final["partial_jobs"] == [] and final["jobs"][0]["status"] == "done"
    assert list(json.loads((tmp_path / "cache" / "listing_no_data_hu.json").read_text())) == ["NEW.BD"]


def test_symbols_of_vndirect_and_binance_can_get_lost_too(monkeypatch):
    from dth.sources import binance, http, vnd

    def down(*a, **kw):
        raise RuntimeError("GET failed")

    monkeypatch.setattr(http, "get", down)
    monkeypatch.setattr(http, "get_json", down)
    for bars, lost in (vnd.bars(["AAA"], log=lambda m: None), binance.klines(["AAAUSDT"], log=lambda m: None)):
        assert bars.is_empty() and list(lost.values()) == ["RuntimeError: GET failed"]
    with pytest.raises(RuntimeError, match="VNDirect sent no list"):
        vnd.stock_master(log=lambda m: None)


# ---- a row without a price or a session is no data
def test_an_empty_row_of_a_sunday_is_no_new_day(yahoo):
    yahoo.bars["OLD.BD"] = [fake_yahoo.bar(FRIDAY), fake_yahoo.zeros(SUNDAY)]
    final = fake_yahoo.update()
    assert max(day for _, day in in_lake()) == FRIDAY and "removed" not in final["jobs"][0]      # the lake did not have it
    assert [r["data_to"] for r in dates.answer([EQUITY], "hu")] == [FRIDAY.isoformat()]


def test_an_empty_row_that_is_stored_goes_with_the_next_update_of_its_market(yahoo, capsys):
    zero = {c: 0.0 for c in ("open", "high", "low", "volume")}
    store.write_table(EQUITY, pl.concat([stored("hu", "GONE.BD", FRIDAY), stored("hu", "GONE.BD", SUNDAY, **zero)]))        # Yahoo does not send this share any more
    store.write_table(EQUITY, pl.concat([stored("pl", "X.WA", FRIDAY), stored("pl", "X.WA", SUNDAY, **zero)]))
    before, other = store.load(EQUITY, market="hu"), store.lake_files(EQUITY)["prices/equity_ohlcv_1d/market=pl/part.parquet"].read_bytes()
    assert {r["market"]: r["data_to"] for r in dates.answer([EQUITY])} == {"hu": FRIDAY.isoformat(), "pl": FRIDAY.isoformat()}      # the newest real day already
    found = [i for i in validate.validate([EQUITY]) if i.check == "empty_price_rows"]
    assert [i.level for i in found] == ["WARN"] and "2 rows" in found[0].detail and "(hu 1, pl 1)" in found[0].detail

    assert updater.cli(ns(datasets=[EQUITY], only="hu")) == 0
    assert "empty rows taken out: hu 1" in capsys.readouterr().out
    after = store.load(EQUITY, market="hu")
    assert after.join(before, on=before.columns, how="anti", nulls_equal=True).select("symbol", "date").sort("symbol").rows() == [("NEW.BD", FRIDAY), ("OLD.BD", FRIDAY)]
    assert before.join(after, on=before.columns, how="anti", nulls_equal=True).select("symbol", "date").rows() == [("GONE.BD", SUNDAY)]      # and no other row
    assert store.lake_files(EQUITY)["prices/equity_ohlcv_1d/market=pl/part.parquet"].read_bytes() == other           # that market had no update

    file = store.lake_files(EQUITY)["prices/equity_ohlcv_1d/market=hu/part.parquet"]
    first, version = file.read_bytes(), dates.answer([EQUITY], "hu")[0]["version"]
    final = fake_yahoo.update(job="again")                                                                          # a second update finds nothing to do
    assert "removed" not in final["jobs"][0] and file.read_bytes() == first and dates.answer([EQUITY], "hu")[0]["version"] == version


def test_an_update_that_dies_after_it_took_rows_out_changes_nothing(yahoo, monkeypatch):
    store.write_table(EQUITY, stored("hu", "GONE.BD", SUNDAY, open=0.0, high=0.0, low=0.0, volume=0.0))
    before, take = {p: f.read_bytes() for p, f in store.lake_files(EQUITY).items()}, refresh.take_out_empty

    def dies(tables):
        assert take(tables) == {"hu": 1}
        raise RuntimeError("the power is gone")

    monkeypatch.setattr(refresh, "take_out_empty", dies)
    final = fake_yahoo.update()
    assert final["failed_jobs"] == [EQUITY] and {p: f.read_bytes() for p, f in store.lake_files(EQUITY).items()} == before


def quiet(market, table, *symbols, day=SUNDAY, last=10.0):
    """Each symbol traded on Friday, and has one price and no volume on `day`."""
    return pl.concat([stored(market, s, FRIDAY, close=last) for s in symbols] + [stored(market, s, day, volume=0.0) for s in symbols])


@pytest.mark.parametrize("table, market, rows, leaves", [
    (EQUITY, "hu", quiet("hu", EQUITY, "A", "B"), 0),                                                              # nobody traded or moved on that Sunday
    (EQUITY, "hu", pl.concat([quiet("hu", EQUITY, "A", "B"), stored("hu", "C", SUNDAY)]), 3),                      # C traded: a special session
    (EQUITY, "hu", quiet("hu", EQUITY, "A", last=9.0), 1),                                                         # a new price
    (EQUITY, "hu", stored("hu", "A", SUNDAY, volume=0.0), 1),                                                      # nothing to compare with
    (EQUITY, "sa", quiet("sa", EQUITY, "A", "B"), 2),                                                              # Sunday is a working day there
    (EQUITY, "xx", quiet("xx", EQUITY, "A"), 1),                                                                   # dth does not know that week
    ("etf_ohlcv_1d", "us", quiet("us", "etf_ohlcv_1d", "A"), 0),
    ("index_ohlcv_1d", "us", quiet("us", "index_ohlcv_1d", "A"), 1),                                               # an index has no volume on any day
    ("fx_ohlcv_1d", "global", quiet("global", "fx_ohlcv_1d", "A"), 1),
    ("future_ohlcv_1d", "global", quiet("global", "future_ohlcv_1d", "A"), 1),
    ("crypto_ohlcv_1d", "crypto", quiet("crypto", "crypto_ohlcv_1d", "A"), 1),
])
def test_which_rows_of_a_sunday_stay(lake, table, market, rows, leaves):
    with commit.unit(table):
        store.write_table(table, rows)
        refresh.take_out_empty([table])
    left = store.load(table, market=market)
    assert left.filter(pl.col("date") == SUNDAY).height == leaves
    assert left.filter(pl.col("date") == FRIDAY).height == rows.filter(pl.col("date") == FRIDAY).height


@pytest.mark.parametrize("market, day, leaves", [
    ("il", date(2025, 12, 26), 0), ("il", date(2026, 1, 9), 1),                                                    # a Friday before and after the new week of Tel Aviv
    ("il", date(2025, 12, 28), 1), ("il", date(2026, 1, 11), 0),                                                   # and a Sunday
    ("sa", date(2013, 6, 20), 0), ("sa", date(2013, 7, 4), 1), ("sa", date(2013, 7, 5), 0),                        # a Thursday, a Thursday and a Friday of Riyadh
    ("eg", date(2026, 1, 9), 0), ("eg", date(2026, 1, 11), 1), ("us", date(2026, 1, 9), 1),
])
def test_the_weekend_is_that_of_the_market_on_that_day(lake, market, day, leaves):
    with commit.unit(EQUITY):
        store.write_table(EQUITY, pl.concat([stored(market, "A", day - timedelta(days=3)), stored(market, "A", day, volume=0.0)]))
        refresh.take_out_empty([EQUITY])
    assert store.load(EQUITY, market=market).height == 1 + leaves


@pytest.mark.parametrize("table", ["equity_ohlcv_1d", "index_ohlcv_1d", "etf_ohlcv_1d", "fx_ohlcv_1d", "future_ohlcv_1d", "crypto_ohlcv_1d"])
def test_a_row_of_zeros_is_no_price_in_any_price_table(lake, table):
    zero = {c: 0.0 for c in ("open", "high", "low", "volume")}
    with commit.unit(table):
        store.write_table(table, pl.concat([stored("us", "A", FRIDAY, volume=0.0), stored("us", "B", FRIDAY, **zero), stored("us", "C", FRIDAY, **zero | {"volume": 5.0})]))
        refresh.take_out_empty([table])
    assert store.load(table)["symbol"].to_list() == ["A", "C"]
