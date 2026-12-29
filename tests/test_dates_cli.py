"""The commands as another program uses them: `dth update` loads a small lake from a web server on this computer, and `dth dates --json` is compared before
and after, also when the update is killed. On SQLite, or with DATABASE_BACKEND=postgres on the throwaway server that the POSTGRES_* variables name."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import threading
import time
from datetime import date, datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import fake_yahoo
from conftest import DATABASE, WITH_POSTGRES

# the real command; only the address of every source is the test's server
DTH = """
import os, sys
from dth.sources import http
get = http._session.get
http._session.get = lambda url, **kw: get(os.environ["TEST_SERVER"] + "/" + url, **kw)
from dth.cli import main
sys.exit(main(sys.argv[1:]))
"""
FIELDS = ["table", "market", "data_to", "collected_at", "version", "rows", "source"]
YEAR = date.today().year


class Source:
    """Stands in for the Treasury: one CSV per year. `mode`: ok, broken (a file that cannot be read), slow (does not answer)."""

    def __init__(self):
        self.rows, self.mode, self.asked = [f"01/02/{YEAR},4.00"], "ok", threading.Event()
        source = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if source.mode == "slow":
                    source.asked.set()
                    time.sleep(60)
                    return
                body = "Date,10 Yr\n" + "\n".join(["31/31/2026,x"] if source.mode == "broken" else source.rows if f"/{YEAR}/" in self.path and "real" not in self.path else [])
                self.send_response(200)
                self.end_headers()
                self.wfile.write(body.encode())

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.server.block_on_close = False
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture()
def world(tmp_path):
    source = Source()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("DTH_", "DH_")) and (WITH_POSTGRES or k not in DATABASE)}
    env |= {"HOME": str(tmp_path), "DTH_NO_DAEMON": "1", "TEST_SERVER": f"http://127.0.0.1:{source.server.server_port}"}

    def start(*words) -> subprocess.Popen:
        return subprocess.Popen([sys.executable, "-c", DTH, *words], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def dth(*words, code: int = 0) -> str:
        p = start(*words)
        out, err = p.communicate(timeout=120)
        assert p.returncode == code, out + err
        return out

    yield source, start, dth, tmp_path
    source.server.shutdown()


def update(dth, code: int = 0) -> None:
    dth("update", "yield_curve_1d", "--only", "us", code=code)


def now_dates(dth, *words) -> list[dict]:
    return json.loads(dth("dates", *words, "--json"))


def test_the_dates_before_and_after_an_update(world):
    source, _, dth, home = world
    assert now_dates(dth) == []
    before = datetime.now(timezone.utc).replace(microsecond=0)
    update(dth)
    first = now_dates(dth)
    assert [list(r) for r in first] == [FIELDS]
    assert first[0] | {"collected_at": None} == {"table": "yield_curve_1d", "market": "us", "data_to": f"{YEAR}-01-02", "collected_at": None, "version": 1, "rows": 1,
                                                 "source": "treasury,mof_jgb,ecb,boe,boc"}
    at = datetime.strptime(first[0]["collected_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    assert before <= at <= datetime.now(timezone.utc)
    time.sleep(1.1)                                                              # times are whole seconds
    update(dth)                                                                  # nothing new: the time only
    second = now_dates(dth)
    assert second[0]["collected_at"] > first[0]["collected_at"] and second[0] | {"collected_at": 0} == first[0] | {"collected_at": 0}
    source.rows.append(f"01/03/{YEAR},4.10")
    update(dth)
    third = now_dates(dth, "yield_curve_1d", "--market", "us")
    assert (third[0]["version"], third[0]["data_to"], third[0]["rows"]) == (2, f"{YEAR}-01-03", 2)
    assert now_dates(dth, "--market", "vn") == [] and now_dates(dth, "equity_ohlcv_1d") == []
    assert dth("dates", "no_such_table", "--json", code=2) == ""
    if not WITH_POSTGRES:
        assert (home / ".lazyquant" / "db" / "dth.db").is_file()


def test_an_update_that_fails_or_is_stopped_changes_no_date(world):
    source, start, dth, home = world
    update(dth)
    good, files = now_dates(dth), lake(home)
    source.mode, source.rows = "broken", [*source.rows, f"01/03/{YEAR},4.10"]
    update(dth, code=1)
    assert now_dates(dth) == good and lake(home) == files
    source.mode = "slow"
    for stop in (signal.SIGKILL, signal.SIGTERM, "--force"):
        source.asked.clear()
        p = start("update", "yield_curve_1d", "--only", "us")
        assert source.asked.wait(60)
        assert now_dates(dth) == good                                            # also while it runs
        if stop == "--force":
            dth("update", "--cancel", "--force")
        else:
            p.send_signal(stop)
        p.communicate(timeout=30)
        assert lake(home) == files
        assert now_dates(dth) == good and lake(home) == files
    report = dth("doctor")
    assert "failed: cancelled" in report and "killed or crashed" in report and "DIFFERS" not in report
    source.mode = "ok"
    update(dth)                                                                  # and the next one works
    assert now_dates(dth)[0]["version"] == 2


def lake(home) -> dict[str, bytes]:
    return {p.name + p.parent.name: p.read_bytes() for p in (home / ".lazyquant" / "dth" / "data").rglob("*.parquet")}


def test_doctor_and_rebuild(world):
    source, _, dth, home = world
    update(dth)
    good = now_dates(dth)
    assert "DIFFERS" not in dth("doctor")
    file = next((home / ".lazyquant" / "dth" / "data").rglob("*.parquet"))
    data = file.read_bytes()
    file.unlink()
    report = dth("doctor", code=1)
    assert "DIFFERS from the lake in 1 file(s): macro/yield_curve_1d/market=us/part.parquet -> dth dates --rebuild" in report
    source.server.shutdown()                                                     # a rebuild loads nothing
    source.server.server_close()
    assert json.loads(dth("dates", "--rebuild", "--json"))[0] | {"collected_at": 0} == good[0] | {"collected_at": 0, "rows": 0, "version": 2, "data_to": None}
    file.parent.mkdir(exist_ok=True)
    file.write_bytes(data)
    assert json.loads(dth("dates", "--rebuild", "--json"))[0]["version"] == 3 and "DIFFERS" not in dth("doctor")


# ---- an update with a source that is cut off (issue 32): the real command, the real yfinance, the list of Taiwan and its bars from a server of the test
SHARES = """
import os, sys, types
from dth import gaps
from dth.sources import http, wikipedia
from yfinance.data import YfData
get, server = http._session.get, os.environ["TEST_SERVER"] + "/"
http._session.get = lambda url, **kw: get(server + url, **kw)
http.time = types.SimpleNamespace(sleep=lambda s: None)                          # no waiting between the tries
gaps.PAUSE = 0
wikipedia.constituents = lambda key: (_ for _ in ()).throw(RuntimeError("not part of this test"))
YfData.get = YfData.cache_get = lambda self, url, params=None, timeout=30: get(server + url, params=params, timeout=timeout)
from dth.cli import main
sys.exit(main(sys.argv[1:]))
"""


class Exchange:
    """`cut`: a part of the address of what does not answer. `bars`: Yahoo's symbol -> its rows."""

    def __init__(self):
        self.bars: dict[str, list] = {}
        self.cut = ""
        source = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                path = self.path.partition("?")[0]
                if source.cut and source.cut in path:
                    self.connection.close()                                      # the line is dead: no answer, not an error page
                    return
                symbol = path.rsplit("/", 1)[1]
                if "t187ap03_L" in path:
                    body = [{"公司代號": s[:4], "公司簡稱": s} for s in ("1111.TW", "2222.TW")]
                elif "/chart/" in path:
                    body = fake_yahoo.chart(symbol, source.bars.get(symbol))
                else:
                    body = []
                self.send_response(404 if "yahoo" in path and "/chart/" not in path else 200)       # yfinance asks elsewhere too for a symbol without bars
                self.end_headers()
                self.wfile.write(json.dumps(body).encode())

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture()
def exchange(tmp_path):
    source = Exchange()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("DTH_", "DH_", "XDG_")) and (WITH_POSTGRES or k not in DATABASE)}
    env |= {"HOME": str(tmp_path), "DTH_NO_DAEMON": "1", "TEST_SERVER": f"http://127.0.0.1:{source.server.server_port}"}

    def dth(*words, code: int = 0) -> str:
        p = subprocess.run([sys.executable, "-c", SHARES, *words], env=env, capture_output=True, text=True, timeout=120)
        assert p.returncode == code, p.stdout + p.stderr
        return p.stdout

    yield source, dth
    source.server.shutdown()


@pytest.mark.parametrize("cut, missing, came", [
    ("t187ap03_L", {"market": "tw", "symbols": None}, set()),                     # the list of the exchange: no new day at all
    ("/chart/2222.TW", {"market": "tw", "symbols": 1}, {"1111.TW"}),              # one symbol: the other one is stored
])
def test_a_source_that_is_cut_off_is_named_and_filled_by_the_next_update(exchange, cut, missing, came):
    source, dth = exchange
    words = ("update", "equity_ohlcv_1d", "--only", "tw")
    new, old = fake_yahoo.last(4), fake_yahoo.last(3, before=fake_yahoo.last(4))
    source.bars = {s: [fake_yahoo.bar(old)] for s in ("1111.TW", "2222.TW")}
    assert "Next: dth validate" in dth(*words)                                   # the small lake
    assert now_dates(dth, "equity_ohlcv_1d")[0]["data_to"] == old.isoformat()

    for rows in source.bars.values():
        rows.append(fake_yahoo.bar(new, 11.0))
    source.cut = cut
    text = dth(*words, code=1)
    assert "update partial" in text and "not complete: equity_ohlcv_1d" in text and "missing  tw: " in text, text
    for state in (json.loads(dth(*words, "--json", code=1).splitlines()[-1]), json.loads(dth("update", "--status", "--json"))):
        assert (state["state"], state["failed_jobs"], state["partial_jobs"]) == ("done", [], ["equity_ohlcv_1d"])
        [found] = state["jobs"][0]["missing"]
        assert found | {"reason": None} == missing | {"reason": None} and "onnection" in found["reason"]
    assert newest(dth, new) == came

    source.cut = ""
    assert "Next: dth validate" in dth(*words)
    assert newest(dth, new) == {"1111.TW", "2222.TW"} and now_dates(dth, "equity_ohlcv_1d")[0]["data_to"] == new.isoformat()


def newest(dth, day: date) -> set[str]:
    out = dth("sql", f"select symbol from equity_ohlcv_1d where date = date '{day}'")
    return {s for s in ("1111.TW", "2222.TW") if s in out}
