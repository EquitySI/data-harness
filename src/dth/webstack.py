"""`dth web`: the whole dashboard stack in one command.

    dth web                       dashboard on DTH_HOST:DTH_PORT (defaults 127.0.0.1:9876: this computer only)
    DTH_PORT=9000 DTH_HOST=0.0.0.0 dth web      open to the network, no login (docs/DASHBOARD.md)
    dth web --api                 only the JSON API (127.0.0.1:8787)
    dth web --dev                 Next.js dev server with hot reload (source checkout)

Two parts run together: the JSON API (dth.api, in this process, on a private loopback port) and the Next.js dashboard (a Node child process)
that talks to it. In the Docker image the dashboard is the prebuilt standalone server; in a source checkout `web/` is installed and built on first use.
"""

from __future__ import annotations

import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
from pathlib import Path

from . import env as names
from .paths import ROOT

WEB_DIR = ROOT / "web"
DEFAULT_HOST, DEFAULT_PORT = "127.0.0.1", 9876
API_DEFAULT_HOST, API_DEFAULT_PORT = "127.0.0.1", 8787


def settings(host: str | None, port: int | None, api_only: bool = False, env: dict | None = None) -> tuple[str, int]:
    """Resolve host and port: command line, then DTH_HOST / DTH_PORT, then the default (dashboard 127.0.0.1:9876, API only 127.0.0.1:8787)."""
    env = os.environ if env is None else env
    host = host or names.get("HOST", env=env) or (API_DEFAULT_HOST if api_only else DEFAULT_HOST)
    raw = port if port is not None else names.get("PORT", env=env)
    try:
        port = int(raw) if raw not in (None, "") else (API_DEFAULT_PORT if api_only else DEFAULT_PORT)
    except ValueError:
        raise SystemExit(f"DTH_PORT must be a number, got {raw!r}") from None
    if not 0 < port < 65536:
        raise SystemExit(f"port {port} is out of range")
    return host, port


def _newest(path: Path, skip: tuple[str, ...]) -> float:
    latest = 0.0
    for dirpath, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if d not in skip]
        for f in files:
            latest = max(latest, os.stat(os.path.join(dirpath, f)).st_mtime)
    return latest


def _node_command(host: str, port: int, dev: bool, log) -> tuple[list[str], Path]:
    """The command that starts the dashboard, building it first when needed."""
    node = ["node", "--import", (WEB_DIR / "address.mjs").as_uri()]      # the address rules stand before every answer of Next.js
    standalone = WEB_DIR / "server.js"          # Docker image: prebuilt Next.js standalone server
    if standalone.exists() and not dev:
        return [*node, str(standalone)], WEB_DIR
    if not (WEB_DIR / "package.json").exists():
        raise SystemExit(f"the dashboard sources are not here ({WEB_DIR}); run dth web from a dth checkout, or `dth web --api` for the JSON API only")
    npm = shutil.which("npm") or sys.exit("npm is needed to build the dashboard (https://nodejs.org). No Node? Use Docker: make up. Only the JSON API: dth web --api")
    if not (WEB_DIR / "node_modules" / "next").exists():
        log("dth web: installing the dashboard's dependencies (first run only) ...")
        subprocess.run([npm, "install", "--no-audit", "--no-fund"], cwd=WEB_DIR, check=True)
    node.append(str(WEB_DIR / "node_modules" / "next" / "dist" / "bin" / "next"))
    if dev:
        return [*node, "dev", "-H", host, "-p", str(port)], WEB_DIR
    build_id = WEB_DIR / ".next" / "BUILD_ID"
    if not build_id.exists() or _newest(WEB_DIR / "src", ()) > build_id.stat().st_mtime or max((WEB_DIR / n).stat().st_mtime for n in ("package.json", "next.config.mjs")) > build_id.stat().st_mtime:
        log("dth web: building the dashboard (first run, or the sources changed) ...")
        subprocess.run([npm, "run", "build"], cwd=WEB_DIR, check=True)
    return [*node, "start", "-H", host, "-p", str(port)], WEB_DIR


def _private_api(host: str) -> tuple[object, int]:
    """The JSON API of a dashboard on `host`: on a free loopback port, in a background thread of this process."""
    from . import api

    srv = api.make_server("127.0.0.1", 0, updates=lambda: api.updates_allowed(host))
    threading.Thread(target=srv.serve_forever, daemon=True, name="dth-api").start()
    return srv, srv.server_address[1]


def _in_use(port: int) -> bool:
    with socket.socket() as sock:
        sock.settimeout(1)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def _shown(host: str) -> str:
    return "localhost" if host in ("0.0.0.0", "::", "") else host


def run(host: str | None, port: int | None, dev: bool = False, api_only: bool = False, log=lambda m: print(m, flush=True)) -> int:
    host, port = settings(host, port, api_only)
    if api_only:
        from . import api

        api.serve(host, port)
        return 0
    if not shutil.which("node") and not (WEB_DIR / "server.js").exists():
        raise SystemExit("node >= 22 is needed for the dashboard (https://nodejs.org). No Node? Use Docker: make up. Only the JSON API: dth web --api")
    cmd, cwd = _node_command(host, port, dev, log)
    if _in_use(port):
        raise SystemExit(f"port {port} is already in use: choose another with DTH_PORT=<port> dth web")
    from . import api

    srv, api_port = _private_api(host)
    updates = api.updates_allowed(host)
    env = {**os.environ, "DTH_SERVE_URL": f"http://127.0.0.1:{api_port}", "PORT": str(port), "HOSTNAME": host, "DTH_HOST": host, "DTH_READONLY": "" if updates else "1",
           "NODE_ENV": "development" if dev else "production"}
    child = subprocess.Popen(cmd, cwd=cwd, env=env)
    log(f"dth web: dashboard on http://{_shown(host)}:{port}"
        + ("" if api.is_local(api.reached_at(host)) else f"  (open to the network, no login: keep it on a trusted one; starting updates from the page is {'on' if updates else 'off'})")
        + f"   [api 127.0.0.1:{api_port}]   Ctrl+C to stop")
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, lambda *_: child.terminate())
    try:
        return child.wait()
    except KeyboardInterrupt:
        child.terminate()
        try:
            child.wait(10)
        except subprocess.TimeoutExpired:
            child.kill()
        return 0
    finally:
        srv.shutdown()
