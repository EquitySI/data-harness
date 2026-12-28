"""The project was called data-harness (command `dh`, package `data_harness`, variables `DH_*`). Its four rules, first on the code, then on a built wheel in an empty home.

REN-1  the old command, package and variables go on working with the same result; a DTH_* variable wins over its DH_* twin; nothing extra on stdout
REN-2  a data lake in ~/.cache/equitysi-dh is used where it is; without one a new lake goes to ~/.lazyquant/dth
REN-3  `dth install` replaces the skill and plugin of the old name, removes only what an older version installed, and a second run changes nothing
REN-4  `dth uninstall` deletes no lake and no database without its confirmation
"""

from __future__ import annotations

import importlib
import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from dth import cli, env, install, paths, skills, webstack

REPO = Path(__file__).resolve().parents[1]
UV = shutil.which("uv")

# A stand-in for the `claude` and `codex` commands: keeps marketplaces and plugins in one JSON file per harness, refuses what the real ones refuse.
HARNESS = '''#!{python}
import json, os, pathlib, sys
state_file = pathlib.Path(os.environ["HARNESS_STATE"]) / (pathlib.Path(sys.argv[0]).name + ".json")
state = json.loads(state_file.read_text()) if state_file.exists() else {{"marketplaces": {{}}, "plugins": []}}
args = sys.argv[2:]
def done(text): state_file.write_text(json.dumps(state)); print(text); sys.exit(0)
def fail(text): print(text, file=sys.stderr); sys.exit(1)
if args[:2] == ["marketplace", "list"]: done("\\n".join(state["marketplaces"]))
if args[:1] == ["list"]: done("\\n".join(state["plugins"]))
if os.environ.get("HARNESS_BROKEN"): fail("network down")
if args[:2] == ["marketplace", "add"]:
    root = pathlib.Path(args[2])
    name = json.loads((root / ".claude-plugin" / "marketplace.json").read_text())["name"]
    assert (root / "skills" / "dth" / "SKILL.md").is_file()
    state["marketplaces"][name] = str(root); done("added")
if args[:2] == ["marketplace", "remove"]:
    if state["marketplaces"].pop(args[2], None) is None: fail("no such marketplace")
    done("removed")
if args[0] == "marketplace": done("refreshed")
if args[0] in ("install", "add"):
    if args[1].split("@")[1] not in state["marketplaces"]: fail("no such marketplace")
    if args[1] not in state["plugins"]: state["plugins"].append(args[1])
    done("installed")
if args[0] in ("uninstall", "remove"):
    if args[1] not in state["plugins"]: fail("not installed")
    state["plugins"].remove(args[1]); done("removed")
done("ok")
'''


def write_harnesses(bin_dir: Path, state: Path, python: str = sys.executable) -> None:
    bin_dir.mkdir(parents=True, exist_ok=True)
    state.mkdir(parents=True, exist_ok=True)
    for name in ("claude", "codex"):
        (bin_dir / name).write_text(HARNESS.format(python=python))
        (bin_dir / name).chmod(0o755)


def old_install(home: Path, state: Path) -> None:
    """What version 0.3 of data-harness leaves behind, and what the user has beside it."""
    for name in ("claude", "codex"):
        (state / f"{name}.json").write_text(json.dumps({"marketplaces": {"dh-skills": "/old/checkout", "mine": "/m"}, "plugins": ["dh@dh-skills", "tool@mine"]}))
    for base in (home / ".claude" / "skills", home / ".agents" / "skills"):
        old_skill(base / "data-harness", "data-harness")
        old_skill(base / "dh-equities", "equities")
        for mine in ("data-harness-notes", "dh-mine"):                         # the user's own: no marker
            (base / mine).mkdir(parents=True)
            (base / mine / "SKILL.md").write_text("mine")


def old_skill(folder: Path, skill: str) -> None:
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text(f"---\nname: {folder.name}\n---\nold")
    (folder / ".dh-install").write_text(json.dumps({"source": "/old/checkout", "skill": skill}) + "\n")


def tree(root: Path) -> dict[str, tuple[int, bytes]]:
    return {p.relative_to(root).as_posix(): (p.stat().st_mtime_ns, p.read_bytes()) for p in sorted(root.rglob("*")) if p.is_file()}


@pytest.fixture()
def harnesses(tmp_path, monkeypatch):
    """An empty home with a claude and a codex command. -> (home, state folder)"""
    home, state = tmp_path / "home", tmp_path / "state"
    home.mkdir()
    write_harnesses(tmp_path / "bin", state)
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}{os.pathsep}/usr/bin{os.pathsep}/bin")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("HARNESS_STATE", str(state))
    for variable in ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_PLUGIN_CACHE_DIR", "CODEX_HOME"):
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setattr(skills, "generate", lambda: [])                          # never rewrite the repository's files from a test
    return home, state


# ------------------------------------------------------------------------------------------------ REN-1
def test_ren1_the_old_package_is_the_same_package():
    import data_harness
    import dth

    assert data_harness is dth and data_harness.load is dth.load
    for name in ("store", "catalog", "cli", "daemon", "paths", "sources", "sources.sec", "build.network"):
        assert importlib.import_module(f"data_harness.{name}") is importlib.import_module(f"dth.{name}"), name
    assert sys.modules["dth.store"].__name__ == "dth.store" == sys.modules["dth.store"].__spec__.name      # the old name leaves no trace in it
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("data_harness.no_such_module")


def test_ren1_every_module_has_its_old_name():
    names = [p.relative_to(REPO / "src" / "dth").with_suffix("").as_posix().replace("/", ".") for p in (REPO / "src" / "dth").rglob("*.py")]
    code = ("import importlib, sys\n"
            f"for n in {[n for n in names if not n.endswith('__init__')]!r}:\n"
            "    assert importlib.import_module('data_harness.' + n) is importlib.import_module('dth.' + n), n\n")
    r = subprocess.run([sys.executable, "-W", "error::DeprecationWarning:data_harness", "-c", code], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0 and r.stdout == "", r.stderr


@pytest.mark.parametrize("name", ["HOME", "HOST", "PORT", "READONLY", "NO_DAEMON", "DAEMON_IDLE_SECS", "FRED_API_KEY", "SEC_CONTACT"])
def test_ren1_a_new_variable_wins_over_its_old_twin(name):
    assert env.get(name, env={}) == ""
    assert env.get(name, env={f"DH_{name}": "old"}) == "old"
    assert env.get(name, env={f"DH_{name}": "old", f"DTH_{name}": "new"}) == "new"
    assert env.get(name, env={f"DH_{name}": "old", f"DTH_{name}": ""}) == "old"          # Compose passes empty values for variables nobody set


def test_ren1_no_module_reads_a_variable_past_the_one_reader():
    for f in (REPO / "src" / "dth").rglob("*.py"):
        for line in f.read_text().splitlines() if f.name != "env.py" else ():
            assert not (("os.environ" in line or "getenv" in line) and ("DTH_" in line or "DH_" in line) and "DTH_SERVE_URL" not in line), f"{f.name}: {line.strip()}"


def test_ren1_old_variables_reach_the_settings():
    assert webstack.settings(None, None, env={"DH_HOST": "127.0.0.1", "DH_PORT": "9000"}) == ("127.0.0.1", 9000)
    assert webstack.settings(None, None, env={"DH_PORT": "9000", "DTH_PORT": "9001"}) == ("127.0.0.1", 9001)


# ------------------------------------------------------------------------------------------------ REN-2
def test_ren2_where_the_lake_is(tmp_path, monkeypatch):
    for v in ("DTH_HOME", "DH_HOME"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    old, new = tmp_path / ".cache" / "equitysi-dh", tmp_path / ".lazyquant" / "dth"
    assert paths.find_home() == new
    (old / "run").mkdir(parents=True)
    (old / "data").mkdir()
    assert paths.find_home() == new                                              # a leftover folder is not a lake
    (old / "data" / "prices").mkdir()
    assert paths.find_home() == old
    (new / "data" / "prices").mkdir(parents=True)
    assert paths.find_home() == old                                              # it stays the one in use, whatever else exists
    monkeypatch.setenv("DH_HOME", str(tmp_path / "a"))
    assert paths.find_home() == tmp_path / "a"
    monkeypatch.setenv("DTH_HOME", str(tmp_path / "b"))
    assert paths.find_home() == tmp_path / "b"


# ------------------------------------------------------------------------------------------------ REN-3
def test_ren3_install_replaces_the_old_skill_and_plugin(harnesses, capsys):
    home, state = harnesses
    old_install(home, state)
    assert install.install(["claude", "codex"]) == 0
    for name in ("claude", "codex"):
        got = json.loads((state / f"{name}.json").read_text())
        assert sorted(got["plugins"]) == ["dth@dth-skills", "tool@mine"] and sorted(got["marketplaces"]) == ["dth-skills", "mine"]
    for base in (home / ".claude" / "skills", home / ".agents" / "skills"):
        assert sorted(p.name for p in base.iterdir()) == ["data-harness-notes", "dh-mine"]
    before = tree(home) | tree(state)
    assert install.install(["claude", "codex"]) == 0
    after = tree(home) | tree(state)
    assert {k: v[1] for k, v in after.items()} == {k: v[1] for k, v in before.items()}


def test_ren3_a_failed_install_leaves_a_working_skill(harnesses, monkeypatch, capsys):
    """Issue 28: the old names go first. When the new plugin does not come, the skill is a plain copy, and the message has the command."""
    home, state = harnesses
    old_install(home, state)
    before = tree(state)
    monkeypatch.setenv("HARNESS_BROKEN", "1")
    assert install.install(["claude", "codex"]) == 1
    assert {k: v[1] for k, v in tree(state).items()} == {k: v[1] for k, v in before.items()}
    for base in (home / ".claude" / "skills", home / ".agents" / "skills"):
        assert sorted(p.name for p in base.iterdir()) == ["data-harness-notes", "dh-mine", "dth"] and (base / "dth" / "SKILL.md").is_file()
    said = capsys.readouterr().out
    assert "claude plugin install dth@dth-skills" in said and "codex plugin add dth@dth-skills" in said
    monkeypatch.delenv("HARNESS_BROKEN")
    assert install.install(["claude", "codex"]) == 0                             # the plugin is there now: its stand-in goes
    for base in (home / ".claude" / "skills", home / ".agents" / "skills"):
        assert sorted(p.name for p in base.iterdir()) == ["data-harness-notes", "dh-mine"]


def test_ren3_copied_skills_are_replaced_and_a_second_run_writes_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(skills, "generate", lambda: [])
    monkeypatch.setattr(install.shutil, "which", lambda name: None)
    hermes, gemini = tmp_path / ".hermes" / "skills", tmp_path / ".gemini" / "skills"
    old_skill(hermes / "dh" / "data-harness", "data-harness")                    # the category folder had the old name too
    old_skill(gemini / "data-harness", "data-harness")
    assert install.install(["hermes", "gemini-cli"]) == 0
    assert [p.name for p in hermes.iterdir()] == ["dth"] and [p.name for p in (hermes / "dth").iterdir()] == ["dth"]
    assert [p.name for p in gemini.iterdir()] == ["dth"]
    before = tree(tmp_path)
    assert install.install(["hermes", "gemini-cli"]) == 0
    assert tree(tmp_path) == before and "up to date" in capsys.readouterr().out          # not even a time stamp


@pytest.mark.parametrize("marker", ["", "{}", "[]", "not json", '{"skill": ""}', '{"skill": 7}'])
def test_ren3_a_directory_that_we_did_not_write_is_never_touched(tmp_path, monkeypatch, marker):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(skills, "generate", lambda: [])
    monkeypatch.setattr(install.shutil, "which", lambda name: None)
    base = tmp_path / ".gemini" / "skills"
    for name in ("dth", "data-harness", "dh-equities"):
        (base / name).mkdir(parents=True)
        (base / name / "SKILL.md").write_text("mine")
        (base / name / ".dh-install").write_text(marker)
    before = tree(base)
    install.install(["gemini-cli"])
    install.uninstall_everywhere()
    assert tree(base) == before


def test_ren3_the_plugin_and_a_copy_of_the_skill_do_not_stand_side_by_side(harnesses, monkeypatch):
    home, state = harnesses
    assert install.install(["claude"], plugin=False) == 0
    assert (home / ".claude" / "skills" / "dth").is_dir()
    assert install.install(["claude"]) == 0
    assert not (home / ".claude" / "skills" / "dth").exists()


# ------------------------------------------------------------------------------------------------ REN-4
@pytest.fixture()
def lake_home(tmp_path, monkeypatch):
    lake, db = tmp_path / "lake", tmp_path / "db"
    (lake / "data" / "prices").mkdir(parents=True)
    (lake / "data" / "prices" / "x.parquet").write_text("rows")
    db.mkdir()
    for name in ("dth.db", "hph.db", "fsh.db"):
        (db / name).write_text(name)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("DATABASE_DIR", str(db))
    monkeypatch.setattr(paths, "HOME", lake)
    monkeypatch.setattr(install, "uninstall_everywhere", lambda **kw: None)
    monkeypatch.setattr(shutil, "which", lambda name: None)                      # never the uv of this computer
    return lake, db


@pytest.mark.parametrize("answer", ["", "n", "no", "yes please", None])
def test_ren4_nothing_is_deleted_without_a_yes(lake_home, monkeypatch, answer):
    lake, db = lake_home

    def ask(question):
        if answer is None:
            raise EOFError                                                       # no terminal
        return answer

    monkeypatch.setattr("builtins.input", ask)
    before = tree(lake) | tree(db)
    assert cli.run(["uninstall"]) == 1
    assert tree(lake) | tree(db) == before


def test_ren4_a_database_inside_the_lake_folder_stays(lake_home, monkeypatch):
    lake, db = lake_home
    db.rename(lake / "db")
    monkeypatch.setenv("DATABASE_DIR", str(lake / "db"))
    monkeypatch.setenv("DATABASE_DSN", f"sqlite:///{lake / 'cache' / 'mine.sqlite'}")
    (lake / "cache").mkdir()
    for name in ("mine.sqlite", "mine.sqlite-journal", "page.html"):
        (lake / "cache" / name).write_text("x")
    assert cli.run(["uninstall", "--yes"]) == 0
    assert sorted(tree(lake)) == ["cache/mine.sqlite", "cache/mine.sqlite-journal", "db/dth.db", "db/fsh.db", "db/hph.db"]


def test_ren4_a_confirmed_uninstall_removes_the_lake_and_never_a_database(lake_home, monkeypatch):
    lake, db = lake_home
    before = tree(db)
    assert cli.run(["uninstall", "--yes", "--keep-data"]) == 0 and lake.exists()
    monkeypatch.setattr("builtins.input", lambda q: "y")
    assert cli.run(["uninstall"]) == 0
    assert not lake.exists() and tree(db) == before


# ------------------------------------------------------------------------------------------------ the built wheel in an empty home
@pytest.fixture(scope="module")
def wheel_home(tmp_path_factory):
    if UV is None:
        pytest.skip("uv is needed to build and install the wheel")
    top = tmp_path_factory.mktemp("wheel")
    home, state = top / "home", top / "state"
    home.mkdir()
    keep = {k: v for k, v in os.environ.items() if k in ("LANG", "TERM") or k.startswith("UV_")}
    keep.setdefault("UV_CACHE_DIR", subprocess.run([UV, "cache", "dir"], capture_output=True, text=True).stdout.strip())
    write_harnesses(home / ".local" / "bin", state)
    e = {**keep, "HOME": str(home), "PATH": f"{home / '.local' / 'bin'}:/usr/bin:/bin", "UV_TOOL_DIR": str(top / "tools"), "UV_TOOL_BIN_DIR": str(home / ".local" / "bin"),
         "HARNESS_STATE": str(state), "DTH_NO_DAEMON": "1"}
    for cmd in ([UV, "build", "--wheel", "--out-dir", top / "dist", REPO], [UV, "tool", "install", "--python", sys.executable, "WHEEL"]):
        cmd = [str(next((top / "dist").glob("*.whl")) if c == "WHEEL" else c) for c in cmd]
        r = subprocess.run(cmd, env=e, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr

    def call(*args, **extra):
        return subprocess.run([str(a) for a in args], env={**e, **{k: str(v) for k, v in extra.items()}}, cwd=top, capture_output=True, text=True, timeout=120)

    return home, state, top / "tools" / "dth" / "bin" / "python", call


def test_wheel_both_commands_give_the_same_result(wheel_home):
    home, _, _, call = wheel_home
    for args in (["list"], ["describe", "free_float"], ["api", "healthz"], ["api", "tables"], ["update", "--list", "--json"], ["agents"]):
        with ThreadPoolExecutor(2) as pool:
            new, old = pool.map(lambda command: call(command, *args), ("dth", "dh"))
        assert new.returncode == old.returncode == 0, new.stderr
        assert new.stdout == old.stdout and new.stderr == old.stderr == ""
    json.loads(call("dh", "api", "tables").stdout)                               # a program reads this
    assert call("dth", "--version").stdout.startswith("dth ") and call("dh", "--version").stdout.startswith("dh ")
    assert not (home / ".cache" / "equitysi-dh").exists()


def test_wheel_both_packages_import(wheel_home):
    home, _, python, call = wheel_home
    r = call(python, "-I", "-c", "import data_harness.store as a, dth.store as b, data_harness, dth; print(a is b, data_harness is dth, dth.paths.HOME)")
    assert r.returncode == 0 and r.stdout.split() == ["True", "True", str(home / ".lazyquant" / "dth")] and r.stderr == ""
    r = call(python, "-m", "data_harness.cli", "api", "health", DH_HOME=home / "x", DTH_HOME=home / "y")
    assert r.returncode == 0 and str(home / "y") in r.stdout


def test_wheel_installs_the_skill_over_an_old_install(wheel_home):
    home, state, _, call = wheel_home
    old_install(home, state)
    first = call("dth", "install", "--agent", "claude,codex,gemini-cli", "--no-data")
    assert first.returncode == 0, first.stdout + first.stderr
    for name in ("claude", "codex"):
        got = json.loads((state / f"{name}.json").read_text())
        assert sorted(got["plugins"]) == ["dth@dth-skills", "tool@mine"] and sorted(got["marketplaces"]) == ["dth-skills", "mine"]
        assert (Path(got["marketplaces"]["dth-skills"]) / "skills" / "dth" / "references" / "sources.md").is_file()
    for base in (home / ".claude" / "skills", home / ".agents" / "skills"):
        assert sorted(p.name for p in base.iterdir()) == ["data-harness-notes", "dh-mine"]
    assert (home / ".gemini" / "skills" / "dth" / "SKILL.md").read_text().startswith("---\nname: dth\n")
    before = tree(home)
    assert call("dth", "install", "--agent", "claude,codex,gemini-cli", "--no-data").returncode == 0
    assert tree(home) == before


def test_wheel_uninstall_asks_first(wheel_home):
    home, _, _, call = wheel_home
    lake = home / ".cache" / "equitysi-dh" / "data" / "prices"
    lake.mkdir(parents=True)
    (lake / "keep.txt").write_text("rows")
    r = call("dth", "uninstall")                                                 # stdin is empty: nobody says yes
    assert r.returncode == 1 and "aborted" in r.stdout and (lake / "keep.txt").exists()
    assert str(home / ".cache" / "equitysi-dh") in r.stdout                      # REN-2: the old lake is the one in use
