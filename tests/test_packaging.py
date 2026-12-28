"""Packaging: a real wheel installed in a fresh venv outside the checkout finds its catalog and honors DTH_HOME."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
UV = shutil.which("uv")

pytestmark = pytest.mark.skipif(UV is None, reason="uv is needed to build the wheel and the venv")


def _run(cmd, **kw):
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, check=False, **kw)


def _ok(cmd, **kw):
    r = _run(cmd, **kw)
    assert r.returncode == 0, f"{cmd} failed:\n{r.stdout}\n{r.stderr}"
    return r


@pytest.fixture(scope="module")
def dist(tmp_path_factory):
    out = tmp_path_factory.mktemp("dist")
    _ok([UV, "build", "--out-dir", out, REPO])
    return {"wheel": next(out.glob("*.whl")), "sdist": next(out.glob("*.tar.gz"))}


@pytest.fixture(scope="module")
def venv(dist, tmp_path_factory):
    root = tmp_path_factory.mktemp("venv")
    _ok([UV, "venv", "--python", sys.executable, root / "v"])
    py = root / "v" / "bin" / "python"
    _ok([UV, "pip", "install", "--python", py, dist["wheel"]])
    return py


@pytest.fixture(scope="module")
def outside(tmp_path_factory):
    return tmp_path_factory.mktemp("outside")


def _env(home: Path | None, tmp: Path) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("DTH_", "DH_")) and k not in ("PYTHONPATH", "VIRTUAL_ENV")}
    env["DTH_NO_DAEMON"] = "1"
    env["HOME"] = str(tmp / "userhome")
    if home is not None:
        env["DTH_HOME"] = str(home)
    return env


def test_wheel_and_sdist_contents(dist):
    with zipfile.ZipFile(dist["wheel"]) as z:
        names = z.namelist()
    assert "dth/_catalog/columns.yaml" in names
    assert "dth/_catalog/normalization.yaml" in names
    assert any(n.startswith("dth/_catalog/tables/") and n.endswith(".yaml") for n in names)
    assert not any(n.startswith("snapshot/") or "/snapshot/" in n for n in names)
    assert "dth/_plugin/.agents/plugins/marketplace.json" in names
    assert {n.split("/skills/")[1].split("/")[0] for n in names if "/skills/" in n} == {"dth"}          # SKL-3: no development skill
    with tarfile.open(dist["sdist"]) as t:
        snames = t.getnames()
    assert any(n.endswith("/catalog/columns.yaml") for n in snames)
    assert any("/catalog/tables/" in n and n.endswith(".yaml") for n in snames)
    assert not any("/snapshot/" in n for n in snames)
    assert not any("/.agents/skills" in n for n in snames)


def test_installed_wheel_finds_catalog(venv, outside):
    code = (
        "import dth.paths as p, dth.catalog as c\n"
        "assert p.COLUMNS_FILE.is_file(), p.COLUMNS_FILE\n"
        "assert p.CATALOG_DIR.name == '_catalog', p.CATALOG_DIR\n"
        "assert 'site-packages' in str(p.CATALOG_DIR), p.CATALOG_DIR\n"
        "n = len(c.list_tables())\n"
        "assert n >= 51, n\n"
    )
    _ok([venv, "-I", "-c", code], cwd=outside, env=_env(outside / "lake", outside))


def test_dh_home_env(venv, outside):
    home = outside / "dhhome"
    code = (
        "import dth.paths as p\n"
        "print(p.HOME); print(p.DATA_DIR); print(p.SOCKET_FILE)\n"
    )
    r = _ok([venv, "-I", "-c", code], cwd=outside, env=_env(home, outside))
    lines = r.stdout.split()
    assert lines[0] == str(home)
    assert lines[1] == str(home / "data")
    assert lines[2] == str(home / "run" / "dth.sock")


def test_dh_home_unset_or_empty_uses_default(venv, outside):
    default = outside / "userhome" / ".lazyquant" / "dth"
    for value in (None, ""):
        env = _env(None, outside)
        if value is not None:
            env["DTH_HOME"] = value
        r = _ok([venv, "-I", "-c", "import dth.paths as p; print(p.HOME)"], cwd=outside, env=env)
        assert r.stdout.strip() == str(default)


def test_dh_list_in_installed_venv(venv, outside):
    dth = venv.parent / "dth"
    home = outside / "dhhome-list"
    r = _run([dth, "list"], cwd=outside, env=_env(home, outside))
    assert r.returncode == 0, f"{r.stdout}\n{r.stderr}"
    assert not (outside / "userhome" / ".lazyquant" / "dth").exists()


@pytest.fixture(scope="module")
def archive(tmp_path_factory):
    """The source archive of the commit, unpacked, as GitHub gives it to another tool."""
    top = tmp_path_factory.mktemp("archive")
    if _run(["git", "-C", REPO, "rev-parse", "HEAD"]).returncode:
        pytest.skip("not a git checkout")
    _ok(["git", "-C", REPO, "archive", "--prefix=dth/", "-o", top / "dth.tar", "HEAD"])
    with tarfile.open(top / "dth.tar") as t:
        t.extractall(top, filter="data")
    return top


def test_the_source_archive_has_no_data(archive):
    assert (archive / "dth.tar").stat().st_size < 20_000_000
    there = {p.name for p in (archive / "dth").iterdir()}
    assert {"src", "catalog", "skills", "pyproject.toml", "uv.lock"} <= there and "snapshot" not in there


def test_the_source_archive_installs_in_an_empty_home(archive):
    home = archive / "home"
    home.mkdir()
    cache = _ok([UV, "cache", "dir"]).stdout.strip()
    env = {k: v for k, v in os.environ.items() if k in ("LANG", "TERM") or k.startswith("UV_")}
    env |= {"HOME": str(home), "PATH": f"{home}/.local/bin:/usr/bin:/bin", "UV_CACHE_DIR": cache, "UV_TOOL_DIR": str(home / "tools"), "UV_TOOL_BIN_DIR": str(home / ".local" / "bin"), "DTH_NO_DAEMON": "1"}
    env.pop("UV_LOCKED", None)
    _ok([UV, "tool", "install", "--python", sys.executable, archive / "dth"], cwd=home, env=env)
    shutil.rmtree(archive / "dth")                                    # nothing may be needed from it any more
    doctor = _run(["dth", "doctor"], cwd=home, env=env)
    assert doctor.returncode == 1 and "EMPTY" in doctor.stdout and "run `dth update`" in doctor.stdout and not doctor.stderr, doctor.stdout + doctor.stderr       # 1: there is no data yet
    listed = _ok(["dth", "list"], cwd=home, env=env)
    assert "equity_ohlcv_1d" in listed.stdout and "macro_series" in listed.stdout
    code = "import dth, dth.catalog as c; assert 'site-packages' in dth.__file__; print(c.list_tables().height)"
    assert int(_ok([home / "tools" / "dth" / "bin" / "python", "-I", "-c", code], cwd=home, env=env).stdout) >= 51


def test_make_install_in_a_home_without_a_coding_agent(tmp_path):
    """The command is there, the skill waits for an agent, and nothing of it is an error. A wrong name of an agent is one."""
    tracked = _run(["git", "-C", REPO, "ls-files", "-z", "--", ".", ":!snapshot"])
    if tracked.returncode or not shutil.which("make"):
        pytest.skip("needs a git checkout and make")
    repo, home, tools = tmp_path / "dth", tmp_path / "home", tmp_path / "bin"
    for name in filter(None, tracked.stdout.split("\0")):
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO / name, repo / name)
    home.mkdir()
    tools.mkdir()
    for name in ("bash", "sh", "make", "grep", "id", "uv", "env"):         # no harness of this computer is found
        (tools / name).symlink_to(shutil.which(name))
    env = {k: v for k, v in os.environ.items() if k in ("LANG", "TERM")}
    env |= {"HOME": str(home), "PATH": f"{home}/.local/bin:{tools}", "UV_CACHE_DIR": _ok([UV, "cache", "dir"]).stdout.strip(), "UV_PYTHON": sys.executable, "UV_TOOL_DIR": str(home / "tools"),
            "UV_TOOL_BIN_DIR": str(home / ".local" / "bin"), "DTH_NO_DAEMON": "1"}
    done = _ok(["make", "install", "SKIP_DATA=1"], cwd=repo, env=env)
    assert "no coding agent was found" in done.stdout and "dth install --no-data" in done.stdout and "installed." in done.stdout
    doctor = _run(["dth", "doctor"], cwd=home, env=env)
    assert doctor.returncode == 1 and str(home / ".lazyquant") in doctor.stdout and "EMPTY" in doctor.stdout and not doctor.stderr, doctor.stdout + doctor.stderr       # 1: there is no data yet
    wrong = _run(["make", "install", "SKIP_DATA=1", "AGENT=claud"], cwd=repo, env=env)
    assert wrong.returncode and "unknown agent(s): claud" in wrong.stderr
    (home / ".hermes").mkdir()
    _ok(["dth", "install", "--no-data"], cwd=home, env=env)
    assert (home / ".hermes" / "skills" / "dth" / "dth" / "SKILL.md").is_file()


def test_checkout_keeps_repo_catalog():
    from dth import paths

    assert (paths.ROOT / "catalog" / "columns.yaml").is_file()
    assert paths.CATALOG_DIR == paths.ROOT / "catalog"
    assert paths.TABLES_DIR == paths.CATALOG_DIR / "tables"
    assert paths.NORMALIZATION_FILE == paths.CATALOG_DIR / "normalization.yaml"
