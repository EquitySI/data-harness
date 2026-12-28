"""The upgrade of issue 28 with the real `claude` and `codex` commands, in an empty home: `make install` of the version before DTH-01, `git pull`, `make install` again.

Only on request, because it starts programs of others and downloads the packages of dth: DTH_TEST_AGENTS=1 uv run pytest -q tests/test_install_agents.py
A second run is faster with UV_CACHE_DIR set to a folder that stays. It needs both commands, uv, make and the history of the repository. No login: the commands only manage plugins. Nothing of the real home is read or written.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
BEFORE = "b88327b1776f4f3823f85911f899e4316586dd33"      # the last commit of data-harness, before DTH-01
KEY = "dth@dth-skills"
LIMIT = 5_000_000

pytestmark = pytest.mark.skipif(os.environ.get("DTH_TEST_AGENTS") != "1", reason="starts the real claude and codex: DTH_TEST_AGENTS=1 asks for it")


def size(folder: Path) -> int:
    return sum(f.lstat().st_size for f in folder.rglob("*") if not f.is_dir())


class Computer:
    """An empty home, the two commands, and a clone of this repository."""

    def __init__(self, top: Path):
        self.home, self.repo, tools = top / "home", top / "repo", top / "tools"
        self.home.mkdir()
        tools.mkdir()
        for name in ("claude", "codex", "uv"):
            (tools / name).symlink_to(Path(shutil.which(name)).resolve())
        self.env = {"HOME": str(self.home), "PATH": f"{self.home}/.local/bin:{tools}:/usr/bin:/bin", "LANG": "C.UTF-8", "UV_CACHE_DIR": os.environ.get("UV_CACHE_DIR", str(top / "uv")),
                    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "DTH_NO_DAEMON": "1", "DH_NO_DAEMON": "1"}
        self.ok("git", "clone", "-q", "--no-checkout", "--shared", REPO, self.repo, cwd=top)
        self.ok("git", "sparse-checkout", "set", "--no-cone", "/*", "!/snapshot/")
        self.checkout(BEFORE)
        (self.repo / "snapshot").mkdir()
        (self.repo / "snapshot" / "data.bin").write_bytes(b"\0" * (4 * LIMIT))         # stands for the gigabytes of data

    def run(self, *args, cwd: Path | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([str(a) for a in args], cwd=cwd or self.repo, env=self.env, capture_output=True, text=True, timeout=600)

    def ok(self, *args, **kw) -> str:
        r = self.run(*args, **kw)
        assert r.returncode == 0, f"{args}: {r.stdout[-3000:]}\n{r.stderr[-3000:]}"
        return r.stdout

    def checkout(self, commit: str) -> None:
        self.ok("git", "checkout", "-q", "--detach", commit)

    def install(self) -> str:
        return self.ok("make", "install", "SKIP_DATA=1", "AGENT=claude,codex")

    def claude(self) -> dict[str, Path]:
        return {p["id"]: Path(p["installPath"]) for p in json.loads(self.ok("claude", "plugin", "list", "--json")) if not p["id"].endswith("@builtin")}

    def codex(self) -> set[str]:
        return {p["pluginId"] for p in json.loads(self.ok("codex", "plugin", "list", "--json"))["installed"]}

    def copies(self) -> list[Path]:
        return [p for agent in (".claude", ".codex") for p in (self.home / agent / "plugins" / "cache" / "dth-skills" / "dth").glob("*")]

    def check(self, said: str) -> None:
        assert set(self.claude()) == {KEY} and self.codex() == {KEY}, said
        assert [m["name"] for m in json.loads(self.ok("claude", "plugin", "marketplace", "list", "--json"))] == ["dth-skills"]
        assert "dh-skills" not in (self.home / ".codex" / "config.toml").read_text().replace("dth-skills", "")
        copies = self.copies()
        assert len(copies) == 2 and all((c / "skills" / "dth" / "SKILL.md").read_bytes() == (self.repo / "skills" / "dth" / "SKILL.md").read_bytes() for c in copies)
        assert all(0 < size(c) < LIMIT for c in copies), {str(c): size(c) for c in copies}
        for base in (".claude/skills", ".agents/skills"):
            assert not (self.home / base / "dth").exists(), "a copy of the skill beside the plugin"


@pytest.fixture(scope="module")
def upgraded(tmp_path_factory):
    for name in ("claude", "codex", "uv", "make", "git"):
        assert shutil.which(name), f"{name} is needed"
    computer = Computer(tmp_path_factory.mktemp("agents"))
    computer.install()
    assert set(computer.claude()) == {"dh@dh-skills"} and computer.codex() == {"dh@dh-skills"}
    old = computer.claude()["dh@dh-skills"]
    assert size(old) > LIMIT                                                         # the fault: a copy of the whole repository
    computer.checkout(computer.ok("git", "-C", REPO, "rev-parse", "HEAD").strip())
    return computer, old, computer.install()


def test_an_upgrade_leaves_one_small_plugin_in_each_agent(upgraded):
    computer, old, said = upgraded
    computer.check(said)
    assert old.is_dir() and str(old) in said and "MB" in said                        # named with its size, and not deleted
    computer.check(computer.install())                                               # again


def test_a_broken_marketplace_of_somebody_else_hides_nothing_from_codex(upgraded, tmp_path):
    computer, _, _ = upgraded
    broken = tmp_path / "other"
    (broken / ".agents" / "plugins").mkdir(parents=True)
    (broken / ".agents" / "plugins" / "marketplace.json").write_text(json.dumps({"name": "other", "plugins": []}))
    old = tmp_path / "old"
    shutil.copytree(broken, old)
    (old / ".agents" / "plugins" / "marketplace.json").write_text(json.dumps({"name": "dh-skills", "plugins": []}))
    computer.ok("codex", "plugin", "marketplace", "add", old)
    computer.ok("codex", "plugin", "marketplace", "add", broken)
    shutil.rmtree(broken)
    assert computer.run("codex", "plugin", "list").returncode != 0
    said = computer.ok("dth", "install", "--agent", "codex", "--no-data")
    left = (computer.home / ".codex" / "config.toml").read_text()
    assert "[marketplaces.dh-skills]" not in left and "[marketplaces.other]" in left, said
    computer.ok("codex", "plugin", "marketplace", "remove", "other")
    computer.check(said)


def test_an_uninstall_takes_the_plugins_and_their_folder(upgraded):
    computer, _, _ = upgraded
    folder = computer.home / ".lazyquant" / "dth-plugin"
    assert folder.is_dir()
    said = computer.ok("dth", "uninstall", "--yes", "--keep-data")
    assert computer.claude() == {} and computer.codex() == set() and not folder.exists(), said
