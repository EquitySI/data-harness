"""The lazy `dh` client and the warm daemon: no heavy imports on the thin path, warm round trips equal cold runs, every failure falls back to a cold run.

Every daemon here lives in a temporary run directory and is stopped in a `finally`; nothing touches ~/.cache/equitysi-dh/run.
"""
import contextlib
import io
import json
import os
import socket
import stat
import subprocess
import sys
import threading
import time

import pytest

from data_harness import cli, daemon, schema, store

HEAVY = ("polars", "duckdb", "pyarrow", "yaml", "rich", "textual", "pandas")


@pytest.fixture(autouse=True)
def _daemon_enabled(monkeypatch):
    monkeypatch.delenv("DH_NO_DAEMON", raising=False)


def _py(code: str, env=None, **kw):
    return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, timeout=120, **kw)


# ---------------------------------------------------------------------------------------------- layer 1: lazy imports
def test_help_version_and_client_import_no_heavy_module(tmp_path):
    code = ("import sys, json\n"
            "from data_harness import cli, daemon\n"
            "for argv in (['--help'], ['--version'], ['list', '--help']):\n"
            "    try:\n        cli.run(argv)\n    except SystemExit:\n        pass\n"
            "daemon.try_client(['api', 'healthz'], run_dir=sys.argv[1])\n"
            f"print(json.dumps([m for m in {HEAVY!r} if m in sys.modules]))\n")
    out = subprocess.run([sys.executable, "-c", code, str(tmp_path / "run")], capture_output=True, text=True, env={**os.environ, "DH_NO_DAEMON": "1"}, timeout=120)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout.strip().splitlines()[-1]) == []


def test_package_attributes_load_lazily_and_keep_working():
    code = ("import sys, data_harness as dh\n"
            "assert 'polars' not in sys.modules\n"
            "assert callable(dh.load) and callable(dh.find) and dh.store.sql\n"
            "print('polars' in sys.modules)\n")
    out = _py(code)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "True"
    import data_harness

    assert set(data_harness.__all__) >= {"load", "scan", "sql", "describe", "asof_join", "preprocess_pdf"}
    with pytest.raises(AttributeError):
        data_harness.no_such_name


def test_help_is_fast(tmp_path):
    env = {**os.environ, "DH_NO_DAEMON": "1"}
    code = "import sys; from data_harness.cli import main; sys.exit(main())"
    t0 = time.perf_counter()
    out = subprocess.run([sys.executable, "-c", code, "--help"], capture_output=True, text=True, env=env, timeout=60)
    took = time.perf_counter() - t0
    assert out.returncode == 0 and "dh daemon" in out.stdout
    assert took < 1.0, f"dh --help took {took:.2f}s (was 2.1s before lazy imports)"


# ---------------------------------------------------------------------------------------------- routing
def test_only_read_commands_are_offered_to_the_daemon():
    for cmd in ("list", "describe", "find", "sample", "get", "profile", "sql", "watch", "markets", "instruments", "macro", "api", "doctor", "stats"):
        assert daemon.eligible([cmd, "x"]), cmd
    assert daemon.eligible([])                          # bare `dh` = overview
    for cmd in daemon.BYPASS_COMMANDS:
        assert not daemon.eligible([cmd]), cmd
    for cmd in ("validate", "coverage", "skills", "agents"):
        assert not daemon.eligible([cmd]), cmd
    assert not daemon.eligible(["api", "update_start"]) and not daemon.eligible(["api", "update_cancel"])
    assert daemon.eligible(["api", "update_status"])
    assert not daemon.eligible(["list", "--help"]) and not daemon.eligible(["--version"])


def test_switches(monkeypatch):
    assert not daemon.disabled({}) and not daemon.disabled({"DH_NO_DAEMON": "0"}) and daemon.disabled({"DH_NO_DAEMON": "1"})
    assert daemon.idle_secs({}) == 1800 and daemon.idle_secs({"DH_DAEMON_IDLE_SECS": "45"}) == 45
    assert daemon.idle_secs({"DH_DAEMON_IDLE_SECS": "abc"}) == 1800 and daemon.idle_secs({"DH_DAEMON_IDLE_SECS": "0"}) == 1800


def test_no_daemon_variable_skips_everything(tmp_path, monkeypatch):
    spawned = []
    monkeypatch.setattr(daemon, "spawn", lambda run: spawned.append(run) or True)
    monkeypatch.setenv("DH_NO_DAEMON", "1")
    assert daemon.try_client(["api", "healthz"], run_dir=tmp_path / "run") is None
    assert spawned == [] and not (tmp_path / "run").exists()


def test_main_with_explicit_argv_never_uses_the_daemon(monkeypatch, capsys):
    monkeypatch.setattr(daemon, "try_client", lambda argv: pytest.fail("programmatic calls run in-process"))
    assert cli.main(["api", "healthz"]) == 0
    assert '"status":"ok"' in capsys.readouterr().out


# ---------------------------------------------------------------------------------------------- the server
@pytest.fixture()
def server(tmp_path_factory):
    """An in-process daemon on a temporary socket; always stopped."""
    run_dir = tmp_path_factory.mktemp("run") / "r"
    srv = daemon.Server(run_dir, idle=60)
    t = threading.Thread(target=srv.serve, daemon=True)
    t.start()
    try:
        assert _wait(lambda: daemon.ping(srv.run), 90), "daemon did not come up"
        yield srv
    finally:
        srv.stop_flag = True
        t.join(15)
        assert not t.is_alive()
        assert not srv.run.sock.exists()


def _wait(pred, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        v = pred()
        if v:
            return v
        time.sleep(0.05)
    return None


def _cold(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cli.run(argv)
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else 1
        except Exception:                               # uncaught in a cold `dh`: traceback on stderr, exit code 1
            code = 1
    return code, out.getvalue(), err.getvalue()


def _warm(srv, argv, **extra):
    # the PATH of the cold call: the doctor page (shown when there is no data) prints where `dh` is
    return daemon._talk(srv.run, {"op": "run", "argv": argv, "cwd": os.getcwd(), "env": {"PATH": os.environ["PATH"]}, "tty": False, **extra})


@pytest.mark.parametrize("argv", [
    ["list"], ["list", "--domain", "prices"], ["describe", "free_float"], ["api", "healthz"], ["api", "nosuch_endpoint"], ["sql", "select 41 + 1 as answer"],
    ["sql", "select * from table_that_does_not_exist"], ["find", "brent", "crude"], ["markets"], [],
])
def test_warm_answer_equals_cold_answer(server, argv):
    resp = _warm(server, argv)
    code, out, err = _cold(argv)
    assert resp["ok"] and resp["code"] == code
    if argv[:2] == ["sql", "select * from table_that_does_not_exist"]:      # an uncaught error: same exit code, the traceback names different frames
        assert code == 1 and resp["stderr"]
        return
    assert resp["stdout"] == out and resp["stderr"] == err


def test_status_counts_requests_and_reports_warm_views(server):
    assert _warm(server, ["api", "healthz"])["code"] == 0
    st = daemon.ping(server.run)
    assert st["pid"] == os.getpid() and st["requests"] == 1 and st["idle_secs"] == 60 and st["python"]
    assert isinstance(st["tables_with_data"], int) and st["tables_with_data"] <= len(schema.all_specs())


def test_client_prints_what_the_daemon_returns(server, capsys):
    assert daemon.try_client(["sql", "select 7 as seven"], run_dir=server.run.dir) == 0
    assert "seven" in capsys.readouterr().out
    assert daemon.try_client(["api", "nosuch_endpoint"], run_dir=server.run.dir) == 1
    assert "unknown endpoint" in capsys.readouterr().out


def test_relative_output_path_uses_the_clients_directory(server, tmp_path):
    resp = _warm(server, ["sql", "select 1 as a"], cwd=str(tmp_path))
    assert resp["code"] == 0
    assert os.getcwd() != str(tmp_path)                 # the server moved back


def test_socket_and_directory_are_private(server):
    assert stat.S_IMODE(os.stat(server.run.dir).st_mode) == 0o700
    assert stat.S_IMODE(os.stat(server.run.sock).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(server.run.pid).st_mode) == 0o600
    assert int(server.run.pid.read_text()) == os.getpid()


def test_server_refuses_commands_that_must_run_in_process(server):
    for argv in (["update"], ["install"], ["web"], ["daemon", "stop"], ["api", "update_start"], ["pdf-prep", "x.pdf"]):
        resp = _warm(server, argv)
        assert resp == {"ok": True, "bypass": True}, argv
    assert daemon.ping(server.run)["requests"] == 6


def test_garbage_and_unknown_ops_get_an_error_and_do_not_kill_the_daemon(server):
    s = socket.socket(socket.AF_UNIX)
    daemon._sock_call(server.run, s.connect)
    s.sendall(b"not json\n")
    assert json.loads(s.makefile().readline())["ok"] is False
    s.close()
    assert daemon._talk(server.run, {"op": "format-disk"})["ok"] is False
    assert _warm(server, ["run", None]) is not None
    assert daemon.ping(server.run)


def test_second_daemon_on_the_same_directory_exits_quietly(server, capsys):
    assert daemon.Server(server.run.dir, idle=5).serve() == 0
    assert "already running" in capsys.readouterr().out
    assert daemon.ping(server.run)


def test_catalog_or_lake_change_reloads_the_caches(server, monkeypatch):
    schema.all_specs()
    assert schema.all_specs.cache_info().currsize == 1
    seen = []
    real = server._reset_caches
    monkeypatch.setattr(server, "_reset_caches", lambda: seen.append(1) or real())
    assert _warm(server, ["api", "healthz"])["code"] == 0
    assert seen == []                                    # nothing changed: nothing reloaded
    monkeypatch.setattr(daemon, "_data_fingerprint", lambda: (("stats.json", time.time_ns(), 1),))
    assert _warm(server, ["api", "healthz"])["code"] == 0
    assert seen == [1]
    assert _warm(server, ["describe", "free_float"])["code"] == 0   # specs are parsed again after the reset
    assert schema.all_specs.cache_info().currsize == 1


def test_changed_code_makes_the_daemon_hand_over_and_exit(server, monkeypatch):
    monkeypatch.setattr(daemon, "spawn", lambda run: True)
    monkeypatch.setattr(daemon, "_code_fingerprint", lambda: (("daemon.py", 1, 1),))
    resp = _warm(server, ["api", "healthz"])
    assert resp == {"ok": True, "stale": True}
    assert _wait(lambda: not server.run.sock.exists(), 10)
    assert daemon.try_client(["api", "healthz"], run_dir=server.run.dir) is None


def test_idle_daemon_exits_by_itself(tmp_path_factory):
    srv = daemon.Server(tmp_path_factory.mktemp("run") / "r", idle=1)
    t = threading.Thread(target=srv.serve, daemon=True)
    t.start()
    try:
        assert _wait(lambda: daemon.ping(srv.run), 90)
        assert _wait(lambda: not t.is_alive(), 10), "the daemon did not leave after its idle time"
        assert not srv.run.sock.exists() and not srv.run.pid.exists()
    finally:
        srv.stop_flag = True
        t.join(10)


def test_store_sql_is_restored_after_the_daemon_stops(tmp_path_factory):
    before = store.sql
    srv = daemon.Server(tmp_path_factory.mktemp("run") / "r", idle=60)
    t = threading.Thread(target=srv.serve, daemon=True)
    t.start()
    try:
        assert _wait(lambda: daemon.ping(srv.run), 90)
        assert store.sql != before                       # warm connection while it runs
    finally:
        srv.stop_flag = True
        t.join(15)
    assert store.sql is before


# ---------------------------------------------------------------------------------------------- fallback: the daemon is missing or broken
def test_no_socket_starts_a_daemon_and_runs_cold(tmp_path, monkeypatch):
    spawned = []
    monkeypatch.setattr(daemon, "spawn", lambda run: spawned.append(run.dir) or True)
    run = tmp_path / "run"
    assert daemon.try_client(["api", "healthz"], run_dir=run) is None
    assert spawned == [run]


def test_spawn_is_throttled_and_targets_the_given_directory(tmp_path, monkeypatch):
    spawned = []
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: spawned.append(a) or None)
    run = daemon.RunPaths(tmp_path / "run")
    assert daemon.spawn(run) and len(spawned) == 1
    assert spawned[0][0][-1] == str(run.dir)             # the daemon is told where to live, never the default directory
    assert not daemon._spawn_allowed(run)
    os.utime(run.spawned, (0, 0))
    assert daemon._spawn_allowed(run)


def test_dead_socket_file_falls_back(tmp_path, monkeypatch):
    monkeypatch.setattr(daemon, "spawn", lambda run: True)
    run_dir = tmp_path / "run"
    run_dir.mkdir(mode=0o700)
    s = socket.socket(socket.AF_UNIX)
    s.bind(str(run_dir / "dh.sock"))                      # bound, never listening: connect is refused
    s.close()
    assert daemon.try_client(["api", "healthz"], run_dir=run_dir) is None
    (run_dir / "dh.sock").unlink()
    (run_dir / "dh.sock").write_text("not a socket")
    assert daemon.try_client(["api", "healthz"], run_dir=run_dir) is None


def test_daemon_that_hangs_up_falls_back(tmp_path, monkeypatch):
    monkeypatch.setattr(daemon, "spawn", lambda run: True)
    run_dir = tmp_path / "run"
    run_dir.mkdir(mode=0o700)
    srv = socket.socket(socket.AF_UNIX)
    srv.bind(str(run_dir / "dh.sock"))
    srv.listen(1)

    def hang_up():
        c, _ = srv.accept()
        c.recv(100)
        c.close()

    t = threading.Thread(target=hang_up, daemon=True)
    t.start()
    try:
        assert daemon.try_client(["api", "healthz"], run_dir=run_dir) is None
    finally:
        t.join(5)
        srv.close()


def test_directory_open_to_others_is_not_trusted(tmp_path, monkeypatch):
    monkeypatch.setattr(daemon, "spawn", lambda run: True)
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    s = socket.socket(socket.AF_UNIX)
    s.bind(str(run_dir / "dh.sock"))
    s.listen(1)
    try:
        os.chmod(run_dir, 0o777)
        # the client tightens the directory (it is ours), but never talks to a socket it did not find private
        assert daemon._talk(daemon.RunPaths(run_dir), {"op": "status"}, timeout=0.2) is None
        assert stat.S_IMODE(os.stat(run_dir).st_mode) == 0o700
    finally:
        s.close()


# ---------------------------------------------------------------------------------------------- end to end: the real command line
def test_command_line_starts_a_daemon_and_the_next_call_uses_it(tmp_path):
    home = tmp_path / "h"
    home.mkdir()
    env = {**os.environ, "HOME": str(home), "DH_DAEMON_IDLE_SECS": "120"}
    env.pop("DH_NO_DAEMON", None)
    code = "import sys; from data_harness.cli import main; sys.exit(main())"

    def dh(*args, **extra):
        return subprocess.run([sys.executable, "-c", code, *args], capture_output=True, text=True, env={**env, **extra}, timeout=120)

    try:
        assert dh("daemon", "status").returncode == 1                                   # nothing running yet
        first = dh("api", "healthz")                                                    # cold, and it starts the daemon in the background
        assert first.returncode == 0 and '"status":"ok"' in first.stdout
        assert _wait(lambda: dh("daemon", "status").returncode == 0, 120), "the daemon did not start"
        second = dh("api", "healthz")
        assert second.stdout == first.stdout and second.returncode == 0
        assert "1 request(s)" in dh("daemon", "status").stdout                          # the second call went through the daemon
        off = dh("api", "healthz", DH_NO_DAEMON="1")
        assert off.stdout == first.stdout
        assert "1 request(s)" in dh("daemon", "status").stdout                          # DH_NO_DAEMON=1 did not
    finally:
        run_dir = home / ".cache" / "equitysi-dh" / "run"
        if (run_dir / "dh.spawn").exists():                                             # a daemon was launched: wait until it listens, then stop it
            _wait(lambda: (run_dir / "dh.sock").exists(), 120)
        stopped = dh("daemon", "stop")
        assert stopped.returncode == 0
        assert _wait(lambda: not (run_dir / "dh.sock").exists(), 20)
        assert _wait(lambda: not (run_dir / "dh.pid").exists(), 20)
    assert dh("daemon", "status").returncode == 1
