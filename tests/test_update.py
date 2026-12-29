"""`dth update`: planning, progress (percent, jobs, lock, cancel) and the command line. Jobs are fakes: no network, no lake."""
import argparse
import json
import os
import sqlite3
from datetime import timedelta
from pathlib import Path

import fake_yahoo
import polars as pl
import pytest

from dth import dates, progress, refresh, store, updater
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
    for name, value in {"JOBS_DIR": tmp_path / "jobs", "LOCK_FILE": tmp_path / "jobs" / "update.lock", "TIMING_FILE": tmp_path / "timing.json", "CACHE_DIR": tmp_path}.items():
        monkeypatch.setattr(progress, name, value)
    monkeypatch.setenv("DATABASE_DIR", str(tmp_path / "db"))
    monkeypatch.setattr(refresh, "CACHE_DIR", tmp_path / "cache")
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


def in_lake(market="hu", table=EQUITY):
    return set(store.load(table, market=market).select("symbol", "date").iter_rows())


def test_a_list_that_fails_is_no_success(yahoo, monkeypatch, capsys):
    def down():
        raise RuntimeError("the exchange does not answer")

    monkeypatch.setattr(listings, "LISTINGS", {"hu": down})
    code = updater.cli(ns(datasets=[EQUITY], only="hu"))
    out = capsys.readouterr().out
    assert code != 0 and "hu" in out and "the exchange does not answer" in out


def test_symbols_lost_to_a_locked_cache_are_no_success(yahoo, tmp_path, capsys):
    from yfinance import cache

    folder = Path(cache._TzDBManager.get_location())
    folder.mkdir(exist_ok=True)
    other = sqlite3.connect(folder / "tkr-tz.db", isolation_level=None)       # another program that uses yfinance
    other.execute("PRAGMA journal_mode=wal")
    other.execute("CREATE TABLE _tz_kv (key VARCHAR(255) NOT NULL PRIMARY KEY, value VARCHAR(255)) WITHOUT ROWID")
    other.execute("BEGIN IMMEDIATE")
    try:
        code = updater.cli(ns(datasets=[EQUITY], only="hu"))
    finally:
        other.close()
    came = ("NEW.BD", FRIDAY) in in_lake()
    assert came or (code != 0 and "hu" in capsys.readouterr().out), "NEW.BD is missing and the update says that all is well"


def test_an_empty_row_of_a_sunday_is_no_new_day(yahoo):
    yahoo.bars["OLD.BD"] = [fake_yahoo.bar(FRIDAY), fake_yahoo.zeros(SUNDAY)]
    fake_yahoo.update()
    assert max(day for _, day in in_lake()) == FRIDAY
    assert [r["data_to"] for r in dates.answer([EQUITY], "hu")] == [FRIDAY.isoformat()]
