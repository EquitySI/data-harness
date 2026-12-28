"""Two folders of skills: `skills/` for the users of dth, `.agents/skills/` for work on this repository. And INSTALL.md says what is true.

One test per rule: SKL-1 to SKL-4. What the wheel holds is in test_packaging.py.
"""

from __future__ import annotations

import argparse
import re
import shlex
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest
import yaml

from dth import cli, install
from dth.paths import ROOT

USER, DEVELOPER = ROOT / "skills", ROOT / ".agents" / "skills"
DEVELOPMENT = {"dth-architecture", "dth-coding", "dth-testing", "dth-contributing"}
AGENTS = (ROOT / "AGENTS.md").read_text()
INSTALL = (ROOT / "INSTALL.md").read_text()
URL = "https://github.com/lazyquant-org/dth"


def _skills(folder: Path) -> set[str]:
    return {p.name for p in folder.iterdir() if not p.name.startswith("__")}


def _front(skill: Path) -> dict:
    opening, front, body = (skill / "SKILL.md").read_text().split("---\n", 2)
    assert opening == "" and body.strip()
    return yaml.safe_load(front)


def test_skl_1_a_skill_is_for_users_or_for_developers_never_both():
    assert _skills(USER) == {"dth"}
    assert _skills(DEVELOPER) == DEVELOPMENT
    for path in (USER, DEVELOPER, *USER.rglob("*"), *DEVELOPER.rglob("*")):
        assert not path.is_symlink(), path
    mine = {p.read_bytes() for p in DEVELOPER.rglob("*") if p.is_file()}
    assert not mine & {p.read_bytes() for p in USER.rglob("*") if p.is_file()}


def test_skl_2_agents_md_says_when_to_open_which_skill():
    table = dict(re.findall(r"^\| \[`([a-z-]+)`\]\(\.agents/skills/\1/SKILL\.md\) \| (.+) \|$", AGENTS, re.M))
    assert table.keys() == DEVELOPMENT and all(table.values())
    for name in DEVELOPMENT:
        front = _front(DEVELOPER / name)
        assert front.keys() == {"name", "description"} and front["name"] == name
        assert "Open it" in front["description"] and len(front["description"]) <= 1024
    assert re.search(r"\[`skills/`\]\(skills\) is for \*\*users\*\*", AGENTS)
    rules = AGENTS.split("## Non-negotiables")[1].split("\n## ")[0]
    assert len(re.findall(r"^\d+\. \*\*", rules, re.M)) >= 9                                             # the rules that always apply stay here


def test_skl_3_a_development_skill_never_reaches_a_users_agent(tmp_path, monkeypatch):
    assert install.SKILLS == USER and set(install.skill_names()) == {"dth"}
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    for key, agent in install.AGENTS.items():
        for scope in ("user", "project"):
            install.install_skills(agent, scope, tmp_path / key, install.skill_names(), dry=False)
    found = list(tmp_path.rglob("SKILL.md"))
    assert len(found) >= len(install.AGENTS)
    assert {_front(p.parent)["name"] for p in found} == {"dth"}

    build = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["hatch"]["build"]["targets"]
    taken = [*build["wheel"]["force-include"], *(p.lstrip("/") for p in build["sdist"]["include"]), *re.findall(r"^COPY (\S+)", (ROOT / "Dockerfile").read_text(), re.M)]
    for path in taken:
        assert not (DEVELOPER / "x").is_relative_to((ROOT / path).resolve()), f"{path} would take the development skills"


# ---------------------------------------------------------------------------------------------- SKL-4: INSTALL.md
def _commands() -> list[str]:
    """Every command of the page: the lines of its bash blocks and what stands in backticks."""
    blocks = [line for block in re.findall(r"```bash\n(.*?)```", INSTALL, re.S) for line in block.splitlines()]
    return [c.strip() for c in blocks + re.findall(r"`([^`\n]+)`", re.sub(r"```.*?```", "", INSTALL, flags=re.S)) if c.strip()]


def _parser(monkeypatch) -> argparse.ArgumentParser:
    """The real parser of the command line; nothing runs."""
    class Found(Exception):
        pass

    def grab(self, args=None, namespace=None):
        raise Found(self)

    with monkeypatch.context() as m:
        m.setattr(argparse.ArgumentParser, "parse_args", grab)
        with pytest.raises(Found) as e:
            cli.run(["list"])
    return e.value.args[0]


def test_skl_4_the_commands_of_install_md_are_the_real_ones(monkeypatch):
    makefile, parser = (ROOT / "Makefile").read_text(), _parser(monkeypatch)
    seen = {"dth": set(), "make": set()}
    for command in _commands():
        tool, *words = shlex.split(command)
        if tool == "dth" and words:
            if words != ["--version"]:
                parser.parse_args(words)                                     # exits for an unknown command or option
            seen["dth"].add(words[0])
        elif tool == "make" and words:
            assert re.search(rf"^{re.escape(words[0])}:", makefile, re.M), command
            for name in (w.split("=")[0] for w in words[1:]):
                assert f"$({name})" in makefile, command
            seen["make"].add(words[0])
        elif tool == "git" and words and words[0] in ("clone", "remote"):
            assert words[-1] == URL, command
    assert seen["dth"] >= {"--version", "doctor", "dates", "update", "install", "uninstall"} and seen["make"] >= {"install", "uninstall"}

    for part in ("Install", "Check", "Upgrade", "Remove"):                   # and every link inside the page leads to a part of it
        assert f"\n## {part}\n" in INSTALL
    anchors = {re.sub(r"[^a-z0-9 -]", "", h.lower()).replace(" ", "-") for h in re.findall(r"^#+ (.+)$", INSTALL, re.M)}
    assert set(re.findall(r"\]\(#([^)]+)\)", INSTALL)) <= anchors


def test_skl_4_there_is_a_text_for_an_agent_and_it_leads_here():
    (text,) = re.findall(r"```text\n(.*?)```", INSTALL, re.S)
    assert f"{URL}/blob/main/INSTALL.md" in text
    assert set(re.findall(r"https?://[^\s]+", text)) == {f"{URL}/blob/main/INSTALL.md", f"{URL}."}       # from nowhere else
    assert "upgrade" in text and "Never delete or move a data lake or a database" in text
    assert "[INSTALL.md](INSTALL.md)" in (ROOT / "README.md").read_text() and "[INSTALL.md](INSTALL.md)" in AGENTS


@pytest.mark.skipif(shutil.which("make") is None, reason="needs make")
def test_skl_4_make_install_runs_what_the_page_says(tmp_path):
    """`make -n` prints the commands and runs none of them."""
    def printed(*words: str) -> str:
        env = {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"}
        return subprocess.run(["make", "-n", *words], cwd=ROOT, env=env, capture_output=True, text=True, check=True).stdout

    assert re.search(r"/dth install --detected\s*$", printed("install"), re.M)
    assert re.search(r"/dth install --detected --no-data", printed("install", "SKIP_DATA=1"))
    assert re.search(r"/dth install --agent claude,codex", printed("install", "AGENT=claude,codex"))
    assert re.search(r"/dth uninstall --yes", printed("uninstall"))
