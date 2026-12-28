"""`dth web`: host and port come from the command line, then DTH_HOST / DTH_PORT, then the defaults; the private API server answers."""
import json
import os
import shutil
import subprocess
import threading
import urllib.request

import pytest

from dth import api, webstack
from dth.paths import ROOT


def test_dashboard_defaults():
    assert webstack.settings(None, None, env={}) == ("127.0.0.1", 9876)


def test_environment_sets_host_and_port():
    assert webstack.settings(None, None, env={"DTH_HOST": "127.0.0.1", "DTH_PORT": "9000"}) == ("127.0.0.1", 9000)


def test_command_line_beats_environment():
    assert webstack.settings("10.0.0.5", 7000, env={"DTH_HOST": "127.0.0.1", "DTH_PORT": "9000"}) == ("10.0.0.5", 7000)


def test_api_only_keeps_loopback_defaults():
    assert webstack.settings(None, None, api_only=True, env={}) == ("127.0.0.1", 8787)


def test_empty_port_variable_is_ignored():
    assert webstack.settings(None, None, env={"DTH_PORT": ""}) == ("127.0.0.1", 9876)


@pytest.mark.parametrize("bad", ["abc", "0", "70000", "-1"])
def test_bad_port_stops_with_a_message(bad):
    with pytest.raises(SystemExit):
        webstack.settings(None, None, env={"DTH_PORT": bad})


def test_private_api_server_answers_on_a_free_loopback_port():
    srv = api.make_server("127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        port = srv.server_address[1]
        assert port > 0
        req = urllib.request.Request(f"http://127.0.0.1:{port}/health", data=b"{}", headers={"Content-Type": "application/json"})
        body = json.load(urllib.request.urlopen(req, timeout=10))
        assert body["ok"] is True
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/nope", timeout=10)
        assert e.value.code == 404
    finally:
        srv.shutdown()


def test_port_in_use_is_detected():
    srv = api.make_server("127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        assert webstack._in_use(srv.server_address[1])
    finally:
        srv.shutdown()


# ---- what `make up` mounts
def _make_up(home, target="up"):
    """`make up` with a `docker` that only writes down how it was called. -> its variables and words"""
    tools = home.parent / "tools"
    tools.mkdir(exist_ok=True)
    (tools / "docker").write_text('#!/bin/sh\nif [ "$1" = compose ]; then env > "$CALLED"; echo "WORDS=$*" >> "$CALLED"; ls -A "$HOME" > "$CALLED.home"; fi\n')
    (tools / "docker").chmod(0o755)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("DTH_", "DH_", "COMPOSE_", "MAKE", "UV_TOOL")) and k not in ("UID", "GID", "MFLAGS")}
    r = subprocess.run(["make", "-s", "-C", str(ROOT), target], env=env | {"HOME": str(home), "PATH": f"{tools}:{os.environ['PATH']}", "CALLED": str(home.parent / "called")}, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (home.parent / "called.home").read_text().split() == sorted(p.name for p in home.iterdir()), "a folder that Docker would have to make"
    return dict(line.split("=", 1) for line in (home.parent / "called").read_text().splitlines() if "=" in line)


@pytest.mark.skipif(shutil.which("make") is None, reason="make is needed")
@pytest.mark.parametrize("target", ["up", "up-traefik"])
def test_make_up_makes_the_folder_and_mounts_an_old_lake_only_when_it_is_there(tmp_path, target):
    home = tmp_path / "home"
    home.mkdir()
    called = _make_up(home, target)
    assert " up -d --build" in called["WORDS"] and (called["UID"], called["GID"], called["DTH_OLD_LAKE"]) == (str(os.getuid()), str(os.getgid()), "")
    assert sorted(str(p.relative_to(home)) for p in home.rglob("*")) == [".lazyquant", ".lazyquant/db", ".lazyquant/dth"] and (home / ".lazyquant").stat().st_uid == os.getuid()
    (home / ".cache" / "equitysi-dh").mkdir(parents=True)
    assert _make_up(home, target)["DTH_OLD_LAKE"] == str(home / ".cache" / "equitysi-dh")


@pytest.mark.skipif(shutil.which("docker") is None, reason="docker is needed to render the compose file")
def test_compose_never_lets_docker_make_a_folder_of_the_host():
    def mounts(**env):
        r = subprocess.run(["docker", "compose", "-f", "docker-compose.yml", "config", "--format", "json"], cwd=ROOT, env={"PATH": os.environ["PATH"], "HOME": "/home/somebody", **env}, capture_output=True, text=True)
        if r.returncode and "not a docker command" in r.stderr:
            pytest.skip("docker compose plugin not installed")
        assert r.returncode == 0, r.stderr
        return {v["target"]: v for v in json.loads(r.stdout)["services"]["dth"]["volumes"]}

    new, old = mounts(), mounts(DTH_OLD_LAKE="/home/somebody/.cache/equitysi-dh")
    for m in (new, old):
        for folder in ("dth", "db"):
            assert m[f"/home/dth/.lazyquant/{folder}"]["source"] == f"/home/somebody/.lazyquant/{folder}" and not m[f"/home/dth/.lazyquant/{folder}"]["bind"].get("create_host_path")
    assert new["/home/dth/.cache/equitysi-dh"]["type"] == "volume"
    assert (old["/home/dth/.cache/equitysi-dh"]["type"], old["/home/dth/.cache/equitysi-dh"]["source"]) == ("bind", "/home/somebody/.cache/equitysi-dh")


# ---- Traefik compose (dth.equitysi.local, overridable with DTH_TRAEFIK_HOST)
def test_traefik_compose_routes_the_host_to_the_dashboard_port():
    import yaml

    from dth.paths import ROOT

    doc = yaml.safe_load((ROOT / "compose.traefik.yaml").read_text())
    dth = doc["services"]["dth"]
    labels = dth["labels"]
    assert labels["traefik.enable"] == "true"
    assert labels["traefik.http.routers.dth.rule"] == "Host(`${DTH_TRAEFIK_HOST:-${DH_TRAEFIK_HOST:-dth.equitysi.local}}`)"
    assert labels["traefik.http.routers.dth.entrypoints"] == "${DTH_TRAEFIK_ENTRYPOINT:-${DH_TRAEFIK_ENTRYPOINT:-web}}"
    assert labels["traefik.docker.network"] == "${DTH_TRAEFIK_NETWORK:-${DH_TRAEFIK_NETWORK:-traefik-network}}"
    assert labels["traefik.http.services.dth.loadbalancer.server.port"] == "${DTH_PORT:-${DH_PORT:-9876}}"
    assert "traefik-network" in dth["networks"] and doc["networks"]["traefik-network"] == {"name": "${DTH_TRAEFIK_NETWORK:-${DH_TRAEFIK_NETWORK:-traefik-network}}", "external": True}
    assert "/api/healthz" in " ".join(dth["healthcheck"]["test"])


def _rendered_compose(**env):
    import os
    import shutil
    import subprocess

    import pytest

    from dth.paths import ROOT

    if not shutil.which("docker"):
        pytest.skip("docker CLI not installed")
    full = {k: v for k, v in os.environ.items() if not k.startswith(("DTH_", "DH_"))}
    full.update(env)
    cmd = ["docker", "compose", "-f", "docker-compose.yml", "-f", "compose.traefik.yaml", "config"]
    r = subprocess.run(cmd, cwd=ROOT, env=full, capture_output=True, text=True, timeout=60)
    if r.returncode != 0 and "compose" in r.stderr and "not a docker command" in r.stderr:
        pytest.skip("docker compose plugin not installed")
    assert r.returncode == 0, r.stderr
    return r.stdout


def test_traefik_compose_renders_the_default_host():
    out = _rendered_compose()
    assert "Host(`dth.equitysi.local`)" in out
    assert "traefik.http.routers.dth.entrypoints: web" in out
    assert "name: traefik-network" in out


def test_traefik_compose_host_override_by_env():
    out = _rendered_compose(DTH_TRAEFIK_HOST="dth.custom.local")
    assert "Host(`dth.custom.local`)" in out
    assert "dth.equitysi.local" not in out


def test_traefik_compose_network_and_entrypoint_override_by_env():
    out = _rendered_compose(DTH_TRAEFIK_NETWORK="edge-net", DTH_TRAEFIK_ENTRYPOINT="websecure")
    assert "name: edge-net" in out
    assert "traefik.http.routers.dth.entrypoints: websecure" in out
    assert "traefik.docker.network: edge-net" in out


def test_makefile_has_traefik_targets():
    from dth.paths import ROOT

    text = (ROOT / "Makefile").read_text()
    assert "up-traefik:" in text and "down-traefik:" in text
    assert text.count("docker-compose.yml -f compose.traefik.yaml") == 1 and "$(TRAEFIK) up -d --build" in text and "$(TRAEFIK) down" in text
