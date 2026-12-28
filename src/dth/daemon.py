"""`dth daemon`: a warm local process that answers the read-only `dth` commands in tens of milliseconds.

    dth daemon start | stop | status | run        `run` = foreground (what `start` and the auto-start launch)

A cold `dth list` pays for importing polars, duckdb, pyarrow and yaml and for creating ~50 DuckDB views: about a second or more. The daemon pays that once.
`dth` itself is a thin client that uses the standard library only: it sends {argv, cwd} to the daemon over a Unix socket and prints what comes back.

    ~/.lazyquant/dth/run/dth.sock   0600 socket in a 0700 directory (peer uid is checked too)      dth.pid  pid, locked while the daemon lives      dth.log
    one JSON object per line, request -> response:  {"op": "run", "argv": [...], "cwd": ..., "env": {...}, "tty": bool} -> {"code": 0, "stdout": "...", "stderr": "..."}

Rules: only the commands in READ_COMMANDS go through it; every other command (tui, web, update, install, pdf-prep, ...) runs in-process. `DTH_NO_DAEMON=1` turns it off.
If the socket is missing, the daemon is not answering or anything goes wrong, the client runs the command itself (the "cold" path), so CI, Docker and tests never depend on it.
The daemon starts itself after the first read command (that command runs cold; the next ones are warm) and exits after `DTH_DAEMON_IDLE_SECS` (default 1800) without requests.
It reloads its caches when the catalog or the lake changes (stats.json, table folders, catalog/*.yaml) and exits when the code of dth changes.

This module imports the standard library only at the top; polars and duckdb are imported inside `Server.warm`.
"""

from __future__ import annotations

import json
import os
import signal
import socket
import stat
import sys
import time
from pathlib import Path

from . import env as names
from . import paths

# Commands the daemon may run. Everything else is refused by the server and never offered to it by the client.
READ_COMMANDS = frozenset({
    "list", "describe", "find", "sample", "get", "profile", "sql", "watch", "markets", "instruments", "macro", "api", "stats",
    "overview", "plot",
})
# `dth api` endpoints that start or stop a process: run in-process like `dth update`.
API_ACTIONS = frozenset({"update_start", "update_cancel"})
# Long-running, interactive or writing commands: always in-process (documented list; anything not in READ_COMMANDS behaves this way).
BYPASS_COMMANDS = ("tui", "web", "update", "refresh", "restore", "snapshot", "install", "uninstall", "pdf-prep", "pdf-check", "ingest-staged", "daemon", "doctor", "status", "dates", "source")

DEFAULT_IDLE_SECS = 1800
SPAWN_BACKOFF_SECS = 30           # after starting a daemon, do not start another for this long (it may still be warming up, or may have failed)
MAX_LINE = 8 * 1024 * 1024
ENV_PREFIXES = (*names.PREFIXES, "LC_")
KEY_PREFIX = "DTH_KEY_"            # the key of a source (`dth source`): no read command needs it, so it is not sent
ENV_NAMES = ("PATH", "COLUMNS", "LINES", "NO_COLOR", "FORCE_COLOR", "TERM", "TZ", "LANG")


# ------------------------------------------------------------------------------------------------ paths and switches
class RunPaths:
    """Where the socket, pid file and log live. Tests pass a temporary directory."""

    def __init__(self, run_dir: Path | str | None = None):
        self.dir = Path(run_dir) if run_dir is not None else paths.RUN_DIR
        self.sock = self.dir / paths.SOCKET_FILE.name
        self.pid = self.dir / paths.PID_FILE.name
        self.log = self.dir / "dth.log"
        self.spawned = self.dir / "dth.spawn"


def disabled(env=None) -> bool:
    v = names.get("NO_DAEMON", env=env)
    return v.strip().lower() not in ("", "0", "false", "no", "off")


def idle_secs(env=None) -> int:
    raw = names.get("DAEMON_IDLE_SECS", env=env)
    try:
        n = int(raw)
    except ValueError:
        return DEFAULT_IDLE_SECS
    return n if n > 0 else DEFAULT_IDLE_SECS


def eligible(argv: list[str]) -> bool:
    """Would the daemon run this command line? Bare `dth` is the overview; help flags stay in-process (argparse prints them in milliseconds)."""
    if any(a in ("-h", "--help", "--version") for a in argv):
        return False
    cmd = argv[0] if argv else "overview"
    if cmd not in READ_COMMANDS:
        return False
    return not (cmd == "api" and len(argv) > 1 and argv[1] in API_ACTIONS)


def _sock_call(run: RunPaths, fn):
    """fn(address) for the socket. AF_UNIX addresses are limited to ~104 bytes: a long path is reached through a relative name from inside its directory."""
    path = str(run.sock)
    if len(path.encode()) < 100:
        return fn(path)
    old = os.getcwd()
    os.chdir(run.dir)
    try:
        return fn(run.sock.name)
    finally:
        os.chdir(old)


def _private_dir(path: Path, create: bool = False) -> bool:
    """The run directory must be ours and closed to others (0700)."""
    try:
        if create:
            path.mkdir(mode=0o700, parents=True, exist_ok=True)
        st = os.lstat(path)
    except OSError:
        return False
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid():
        return False
    if st.st_mode & 0o077:
        try:
            os.chmod(path, 0o700)
        except OSError:
            return False
    return True


# ------------------------------------------------------------------------------------------------ client (standard library only)
def _client_env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if k in ENV_NAMES or (k.startswith(ENV_PREFIXES) and not k.startswith(KEY_PREFIX))}


def _talk(run: RunPaths, request: dict, timeout: float | None = None) -> dict | None:
    """One request, one response. None = no usable daemon (missing, foreign, broken)."""
    if not hasattr(socket, "AF_UNIX"):
        return None
    try:
        st = os.lstat(run.sock)
        if not stat.S_ISSOCK(st.st_mode) or st.st_uid != os.getuid() or not _private_dir(run.dir):
            return None
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    except OSError:
        return None
    try:
        s.settimeout(1.0)
        _sock_call(run, s.connect)
        s.settimeout(timeout)
        s.sendall(json.dumps(request).encode() + b"\n")
        buf = bytearray()
        while not buf.endswith(b"\n"):
            chunk = s.recv(1 << 20)
            if not chunk:
                return None
            buf += chunk
        resp = json.loads(buf)
        return resp if isinstance(resp, dict) else None
    except (OSError, ValueError):
        return None
    finally:
        s.close()


def ping(run: RunPaths) -> dict | None:
    resp = _talk(run, {"op": "status"}, timeout=3)
    return resp if resp and resp.get("ok") else None


def spawn(run: RunPaths) -> bool:
    """Start `dth daemon run` detached from this process. Returns at once; the daemon needs a moment to warm up."""
    import subprocess

    if not _private_dir(run.dir, create=True):
        return False
    try:
        if run.log.exists() and run.log.stat().st_size > 1_000_000:
            run.log.write_text("")
        log = open(run.log, "ab")
    except OSError:
        return False
    try:
        run.spawned.touch()
        subprocess.Popen([sys.executable, "-c", "import sys; from dth.daemon import main; sys.exit(main(['run'], sys.argv[1]))", str(run.dir)], stdin=subprocess.DEVNULL,
                         stdout=log, stderr=log, start_new_session=True, close_fds=True)
        return True
    except OSError:
        return False
    finally:
        log.close()


def _spawn_allowed(run: RunPaths) -> bool:
    try:
        return time.time() - run.spawned.stat().st_mtime > SPAWN_BACKOFF_SECS
    except OSError:
        return True


def try_client(argv: list[str], run_dir: Path | str | None = None) -> int | None:
    """Run `dth <argv>` through the daemon. Returns the exit code, or None when the caller must run the command itself.

    No daemon yet: start one in the background and return None, so this call is not slower than before and the next ones are warm.
    """
    if disabled() or not eligible(argv):
        return None
    from .cli import program

    run = RunPaths(run_dir)
    if not run.sock.exists():
        if _spawn_allowed(run):
            spawn(run)
        return None
    tty = sys.stdout.isatty()
    env = _client_env()
    if tty and "COLUMNS" not in env:
        import shutil

        env["COLUMNS"] = str(shutil.get_terminal_size((100, 20)).columns)
    resp = _talk(run, {"op": "run", "argv": argv, "cwd": os.getcwd(), "env": env, "tty": tty, "prog": program()})
    if not resp or not resp.get("ok") or resp.get("bypass") or resp.get("stale"):
        return None
    try:
        sys.stdout.write(resp.get("stdout", ""))
        sys.stdout.flush()
        sys.stderr.write(resp.get("stderr", ""))
        sys.stderr.flush()
    except BrokenPipeError:   # `dth list | head`
        try:
            sys.stdout = open(os.devnull, "w")
        except OSError:
            pass
    return int(resp.get("code", 0))


# ------------------------------------------------------------------------------------------------ server
class _Capture:
    """The stdout / stderr of one request. `isatty` answers like the client's terminal so colours and widths match a cold run."""

    def __init__(self, tty: bool):
        import io

        self._buf = io.StringIO()
        self._tty = tty

    def write(self, s: str) -> int:
        return self._buf.write(s)

    def flush(self) -> None:
        pass

    def isatty(self) -> bool:
        return self._tty

    @property
    def encoding(self) -> str:
        return "utf-8"

    def getvalue(self) -> str:
        return self._buf.getvalue()


def _code_fingerprint() -> tuple:
    pkg = Path(__file__).resolve().parent
    out = []
    for f in sorted(pkg.rglob("*.py")):
        try:
            st = f.stat()
        except OSError:
            continue
        out.append((str(f), st.st_mtime_ns, st.st_size))
    return tuple(out)


def _data_fingerprint() -> tuple:
    """stats.json, the catalog files and the table folders: what the warm caches are built from."""
    out = []
    for f in (paths.STATS_FILE,):
        try:
            st = f.stat()
            out.append((str(f), st.st_mtime_ns, st.st_size))
        except OSError:
            out.append((str(f), 0, 0))
    for f in sorted(paths.CATALOG_DIR.rglob("*.yaml")):
        try:
            st = f.stat()
        except OSError:
            continue
        out.append((str(f), st.st_mtime_ns, st.st_size))
    try:
        for dom in os.scandir(paths.DATA_DIR):
            if dom.is_dir() and not dom.name.startswith("."):
                out.append((dom.path, dom.stat().st_mtime_ns, 0))
                for tbl in os.scandir(dom.path):
                    if tbl.is_dir():
                        out.append((tbl.path, tbl.stat().st_mtime_ns, 0))
    except OSError:
        pass
    for f in sorted((paths.DATA_DIR / ".sources").glob("*/source.parquet")):             # tables that were added with `dth source add`
        try:
            st = f.stat()
        except OSError:
            continue
        out.append((str(f), st.st_mtime_ns, st.st_ino))
    return tuple(out)


class Server:
    def __init__(self, run_dir: Path | str | None = None, idle: int | None = None):
        self.run = RunPaths(run_dir)
        self.idle = idle if idle is not None else idle_secs()
        self.started = time.time()
        self.last = time.monotonic()
        self.requests = 0
        self.stop_flag = False
        self._con = None
        self._api_con = None
        self._nviews = 0
        self._orig_sql = None
        self._orig_api_sql = None
        self._data_fp: tuple = ()
        self._code_fp: tuple = ()

    # ---- warm state
    def warm(self) -> None:
        """Import the heavy modules, parse the catalog and open the DuckDB connection once."""
        import duckdb  # noqa: F401
        import polars  # noqa: F401
        import pyarrow  # noqa: F401
        import yaml  # noqa: F401

        from . import api, catalog, cli, explore, install, schema, store  # noqa: F401

        self._code_fp = _code_fingerprint()
        self._data_fp = _data_fingerprint()
        schema.all_specs()
        self._orig_sql, self._orig_api_sql = store.sql, store.api_sql
        store.sql, store.api_sql = self._sql, self._api_sql
        self._connection()

    def _connection(self):
        """One DuckDB connection with every table id registered as a view (the same views as store.sql)."""
        if self._con is None:
            import duckdb

            from . import store

            con = duckdb.connect()
            self._nviews = store.create_views(con)
            self._con = con
        return self._con

    def _sql(self, query: str, *, tables=None):
        """Replacement for store.sql while the daemon runs: same result, no new connection and no views to create."""
        if tables is not None:
            return self._orig_sql(query, tables=tables)
        import polars as pl

        cur = self._connection().cursor()
        try:
            return pl.from_arrow(cur.sql(query).to_arrow_table())
        finally:
            cur.close()

    def _api_sql(self, query: str):
        """Replacement for store.api_sql while the daemon runs: a second connection, locked like the one of a cold run."""
        from . import store

        if self._api_con is None:
            import duckdb

            con = duckdb.connect()
            store.create_views(con)
            store.lock(con)
            self._api_con = con
        cur = self._api_con.cursor()
        try:
            return store.answer(cur, query)
        finally:
            cur.close()

    def _close(self) -> None:
        for con in (self._con, self._api_con):
            try:
                if con is not None:
                    con.close()
            except Exception:
                pass
        self._con = self._api_con = None

    def _reset_caches(self) -> None:
        """The catalog or the lake changed: forget every parsed spec, cached file and the DuckDB views."""
        self._close()
        for name, mod in list(sys.modules.items()):
            if not (name == "dth" or name.startswith("dth.")):
                continue
            for obj in list(vars(mod).values()):
                clear = getattr(obj, "cache_clear", None)
                if callable(clear):
                    try:
                        clear()
                    except Exception:
                        pass
        api = sys.modules.get("dth.api")
        if api is not None and hasattr(api, "_NAMES"):
            api._NAMES = None

    # ---- requests
    def _execute(self, req: dict) -> dict:
        import contextlib

        argv, cwd = req.get("argv"), req.get("cwd")
        if not isinstance(argv, list) or not all(isinstance(a, str) for a in argv) or not isinstance(cwd, str):
            return {"ok": False, "error": "bad request"}
        if not eligible(argv):
            return {"ok": True, "bypass": True}
        if _code_fingerprint() != self._code_fp:     # the code was edited or upgraded: this process is out of date, the client runs cold and a new daemon starts
            self.stop_flag = True
            return {"ok": True, "stale": True}
        fp = _data_fingerprint()
        if fp != self._data_fp:
            self._reset_caches()
            self._data_fp = fp
        from . import cli

        out, err = _Capture(bool(req.get("tty"))), _Capture(bool(req.get("tty")))
        env = {k: v for k, v in (req.get("env") or {}).items() if isinstance(k, str) and isinstance(v, str)}
        saved_env, saved_cwd = dict(os.environ), os.getcwd()
        try:
            for k in [k for k in os.environ if k in ENV_NAMES or k.startswith(ENV_PREFIXES)]:
                del os.environ[k]
            os.environ.update({k: v for k, v in env.items() if k in ENV_NAMES or k.startswith(ENV_PREFIXES)})
            try:
                os.chdir(cwd)
            except OSError:
                pass
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                try:
                    code = cli.run(argv, prog="dh" if req.get("prog") == "dh" else "dth")
                except SystemExit as e:
                    if isinstance(e.code, str):
                        print(e.code, file=sys.stderr)
                        code = 1
                    else:
                        code = e.code or 0
                except KeyboardInterrupt:
                    code = 130
                except BaseException:
                    import traceback

                    traceback.print_exc()
                    code = 1
        finally:
            os.chdir(saved_cwd)
            os.environ.clear()
            os.environ.update(saved_env)
        return {"ok": True, "code": int(code or 0), "stdout": out.getvalue(), "stderr": err.getvalue()}

    def _status(self) -> dict:
        left = max(0, round(self.idle - (time.monotonic() - self.last)))
        return {"ok": True, "pid": os.getpid(), "started": self.started, "uptime": round(time.time() - self.started, 1), "requests": self.requests,
                "idle_secs": self.idle, "idle_left": left, "socket": str(self.run.sock), "python": sys.version.split()[0],
                "tables_with_data": self._nviews}

    def _handle(self, conn: socket.socket) -> None:
        conn.settimeout(10)
        if hasattr(socket, "SO_PEERCRED"):
            import struct

            cred = conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
            if struct.unpack("3i", cred)[1] != os.getuid():
                return
        buf = bytearray()
        while not buf.endswith(b"\n") and len(buf) <= MAX_LINE:
            chunk = conn.recv(1 << 20)
            if not chunk:
                return
            buf += chunk
        try:
            req = json.loads(buf)
            op = req.get("op") if isinstance(req, dict) else None
        except ValueError:
            op = None
            req = {}
        if op == "status":
            resp = self._status()
        elif op == "stop":
            self.stop_flag = True
            resp = {"ok": True}
        elif op == "run":
            self.requests += 1
            resp = self._execute(req)
        else:
            resp = {"ok": False, "error": "unknown op"}
        conn.settimeout(120)
        conn.sendall(json.dumps(resp).encode() + b"\n")

    # ---- lifecycle
    def serve(self) -> int:
        import fcntl

        if not _private_dir(self.run.dir, create=True):
            print(f"dth daemon: {self.run.dir} is not a private directory of this user", file=sys.stderr)
            return 1
        lock = open(self.run.pid, "a+")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print(f"dth daemon: already running ({self.run.sock})")
            return 0
        lock.seek(0)
        lock.truncate()
        lock.write(f"{os.getpid()}\n")
        lock.flush()
        os.chmod(self.run.pid, 0o600)
        srv = None
        try:
            if self.run.sock.exists() or self.run.sock.is_symlink():
                self.run.sock.unlink()           # we hold the lock: whatever is there is a dead daemon's
            self.warm()
            srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            old = os.umask(0o177)
            try:
                _sock_call(self.run, srv.bind)
            finally:
                os.umask(old)
            os.chmod(self.run.sock, 0o600)
            srv.listen(16)
            srv.settimeout(0.5)
            if sys.platform != "win32" and _in_main_thread():
                for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
                    signal.signal(sig, lambda *_: setattr(self, "stop_flag", True))
            print(f"dth daemon: pid {os.getpid()} listening on {self.run.sock} (idle exit after {self.idle}s)", flush=True)
            self.last = time.monotonic()
            while not self.stop_flag and time.monotonic() - self.last < self.idle:
                try:
                    conn, _ = srv.accept()
                except socket.timeout:
                    continue
                except OSError:
                    break
                try:
                    self._handle(conn)
                except (OSError, ValueError):
                    pass
                finally:
                    conn.close()
                    self.last = time.monotonic()
            return 0
        finally:
            if srv is not None:
                srv.close()
                try:
                    self.run.sock.unlink()
                except OSError:
                    pass
            if self._orig_sql is not None:
                from . import store

                store.sql, store.api_sql = self._orig_sql, self._orig_api_sql
            self._close()
            try:
                self.run.pid.unlink()
            except OSError:
                pass
            lock.close()


def _in_main_thread() -> bool:
    import threading

    return threading.current_thread() is threading.main_thread()


# ------------------------------------------------------------------------------------------------ `dth daemon ...`
def _wait(pred, seconds: float) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if pred():
            return True
        time.sleep(0.05)
    return pred()


def status(run: RunPaths) -> int:
    st = ping(run)
    if not st:
        print(f"dth daemon: not running ({run.sock})")
        return 1
    print(f"dth daemon: running, pid {st['pid']}, up {st['uptime']:.0f}s, {st['requests']} request(s), exits after {st['idle_secs']}s idle ({st['idle_left']}s left)")
    print(f"socket   : {st['socket']}   python {st['python']}   {st['tables_with_data']} table views warm")
    return 0


def stop(run: RunPaths) -> int:
    st = ping(run)
    if not st:
        print("dth daemon: not running")
        return 0
    _talk(run, {"op": "stop"}, timeout=3)
    if not _wait(lambda: not run.sock.exists(), 10):
        try:
            os.kill(int(st["pid"]), signal.SIGTERM)
        except (OSError, ValueError, KeyError):
            pass
        _wait(lambda: not run.sock.exists(), 5)
    print("dth daemon: stopped" if not run.sock.exists() else "dth daemon: did not stop")
    return 0 if not run.sock.exists() else 1


def start(run: RunPaths) -> int:
    if ping(run):
        return status(run)
    if not spawn(run):
        print(f"dth daemon: cannot start (is {run.dir} a private directory of this user?)", file=sys.stderr)
        return 1
    if not _wait(lambda: ping(run) is not None, 60):
        print(f"dth daemon: did not come up in 60 s, see {run.log}", file=sys.stderr)
        return 1
    return status(run)


def cli(action: str, run_dir: Path | str | None = None) -> int:
    run = RunPaths(run_dir)
    if action == "run":
        return Server(run_dir).serve()
    return {"start": start, "stop": stop, "status": status}[action](run)


def main(argv: list[str] | None = None, run_dir: Path | str | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    action = argv[0] if argv else "run"
    if action not in ("start", "stop", "status", "run"):
        print("usage: dth daemon start|stop|status|run", file=sys.stderr)
        return 2
    return cli(action, run_dir)


if __name__ == "__main__":
    sys.exit(main())
