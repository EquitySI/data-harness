"""REN-3, REN-4 and INS-R1 to INS-R4 on the real code, with small folders: whatever stands in a skills directory or in an agent, and whatever somebody answers."""

from __future__ import annotations

import contextlib
import io
import itertools
import json
import os
import shutil
import tempfile
from pathlib import Path
from unittest import mock

import fake_agents
from dth import cli, install, paths, skills

NAMES = ("dth", "data-harness", "dh-equities", "notes")
KINDS = ("absent", "new", "old", "unmarked", "broken marker", "link", "file")
OURS = ("new", "old")
SHELVES = [(agent, dict(zip(NAMES, kinds))) for agent in ("gemini-cli", "hermes") for kinds in itertools.product(KINDS, repeat=len(NAMES))]
# Every answer of up to three of these characters, some longer ones, and none at all; --yes; --keep-data; where the databases are.
ANSWERS = [None, "yes", "yes please", "yyyy", *("".join(a) for n in range(4) for a in itertools.product("yYn \tý", repeat=n))]
UNINSTALLS = list(itertools.product(ANSWERS, (False, True), (False, True), ("beside", "inside")))


def some(cases: list) -> list:
    """About 300 of them in an ordinary run. The gate asks for more cases than there are: then all."""
    return cases[::max(1, len(cases) // int(os.environ.get("LOGIC_CASES", "300")))]


def tree(root: Path) -> dict[str, object]:
    return {p.relative_to(root).as_posix(): p.readlink().as_posix() if p.is_symlink() else (p.stat().st_mtime_ns, p.read_bytes()) if p.is_file() else "folder"
            for p in root.rglob("*")}


def put(entry: Path, kind: str) -> None:
    if kind == "absent":
        return
    if kind == "file":
        entry.write_text("mine")
        return
    if kind == "link":
        entry.symlink_to(entry.parent.parent / "elsewhere")
        return
    entry.mkdir()
    (entry / "SKILL.md").write_text("---\nname: x\n---\nold text")
    if kind != "unmarked":
        marker = install.MARKER if kind == "new" else install.OLD_MARKER
        (entry / marker).write_text(json.dumps({"skill": entry.name}) if kind in OURS else "{")


@contextlib.contextmanager
def home(agent: str, shelf: dict[str, str]):
    """A home folder whose skills directory holds `shelf`, and a repository with one small skill. -> the directory"""
    with tempfile.TemporaryDirectory(dir="/dev/shm" if Path("/dev/shm").is_dir() else None) as tmp:
        top = Path(tmp)
        (top / "repo" / "dth").mkdir(parents=True)
        (top / "repo" / "dth" / "SKILL.md").write_text("---\nname: dth\n---\n")
        with mock.patch.object(Path, "home", lambda: top), mock.patch.object(install, "SKILLS", top / "repo"), \
                mock.patch.object(shutil, "which", lambda name: None), mock.patch.object(skills, "generate", lambda: []), contextlib.redirect_stdout(io.StringIO()):
            base = install.target_dir(install.AGENTS[agent], "user", top)
            base.mkdir(parents=True)
            (base.parent / "elsewhere").mkdir()
            (base.parent / "elsewhere" / "SKILL.md").write_text("mine")
            for name, kind in shelf.items():
                put(base / name, kind)
            yield base


def test_ren_3_one_skill_and_only_ours_is_removed():
    """Every shelf that can be: two kinds of harness, four names, seven things that can stand under each."""
    for agent, shelf in some(SHELVES):
        check_shelf(agent, shelf)


def check_shelf(agent: str, shelf: dict[str, str]) -> None:
    with home(agent, shelf) as base:
        def theirs() -> dict[str, object]:
            return {k: v for k, v in tree(base.parent).items() if shelf.get(k.removeprefix(base.name + "/").split("/")[0], "absent") not in (*OURS, "absent") or k.startswith("elsewhere")}

        before = theirs()
        install.install([agent])
        assert theirs() == before, f"REN-3: {shelf}: something that dth did not install was changed"
        ours = [e.name for e in base.iterdir() if install.owner(e)]
        want = [] if shelf.get("dth", "absent") not in (*OURS, "absent") else ["dth"]
        assert ours == want, f"REN-3: {shelf}: expected {want} from dth, got {ours}"
        once = tree(base.parent)
        install.install([agent])
        assert tree(base.parent) == once, f"REN-3: {shelf}: a second run changed something"
        with mock.patch.object(install, "AGENTS", {agent: install.AGENTS[agent]}):
            install.uninstall_everywhere()
        assert theirs() == before and not (base.is_dir() and any(install.owner(e) for e in base.iterdir())), f"REN-3: {shelf}: uninstall removed too much or too little"


def test_ins_1_no_harness_is_no_error_and_an_unknown_name_is():
    """Every choice of agents, with and without --detected, in a home without a harness and in one with Hermes."""
    for words, detect, there in itertools.product(itertools.chain.from_iterable(itertools.combinations(("hermes", "claud", "gemini-cli", "", " "), n) for n in range(4)), (False, True), (False, True)):
        with home("hermes", {}) as base:
            top = base.parent.parent.parent
            if not there:
                shutil.rmtree(top / ".hermes")
            before, said = tree(top), io.StringIO()
            named = {w for w in words if w.strip()}
            with contextlib.redirect_stdout(said):
                try:
                    code = install.install([",".join(words)] if words else None, detect=detect)
                except SystemExit as e:
                    code = str(e)
            case = f"INS-R1: --agent {words}, --detected {detect}, Hermes is {'there' if there else 'not there'}"
            if "claud" in named:
                assert "claud" in str(code) and tree(top) == before, f"{case}: expected an error and no change, got {code!r}"
                continue
            want = named | ({"hermes"} if there and (detect or not named) else set())
            placed = {a for a in ("hermes", "gemini-cli") if (install.target_dir(install.AGENTS[a], "user", top) / "dth").is_dir()}
            assert code == 0 and placed == want, f"{case}: expected exit code 0 and {want}, got {code!r} and {placed}"
            assert ("dth install --no-data" in said.getvalue()) == (not want), f"{case}: {said.getvalue()}"
            assert want or tree(top) == before, f"{case}: something was changed"


def test_ren_4_nothing_goes_without_a_yes_and_never_a_database():
    for case in [(None, False, False, "beside"), ("y", False, False, "inside"), *some(UNINSTALLS)]:
        uninstall_once(*case)


def uninstall_once(answer, yes, keep, where):
    def ask(question: str) -> str:
        if answer is None:
            raise EOFError
        return answer

    with tempfile.TemporaryDirectory(dir="/dev/shm" if Path("/dev/shm").is_dir() else None) as tmp:
        top = Path(tmp)
        lake, db = top / "lake", (top / "lake" if where == "inside" else top) / "db"
        (lake / "data").mkdir(parents=True)
        (lake / "data" / "x.parquet").write_text("rows")
        db.mkdir()
        for name in ("dth.db", "hph.db", "fsh.db"):
            (db / name).write_text(name)
        words = ["uninstall"] + ["--yes"] * yes + ["--keep-data"] * keep
        with mock.patch.dict("os.environ", {"HOME": tmp, "DATABASE_DIR": str(db)}), mock.patch.object(paths, "HOME", lake), mock.patch("builtins.input", ask), \
                mock.patch.object(install, "uninstall_everywhere", lambda **kw: None), mock.patch.object(shutil, "which", lambda name: None), contextlib.redirect_stdout(io.StringIO()):
            cli.run(words)
        said_yes = yes or (answer is not None and answer.strip().lower() == "y")
        there = (lake / "data" / "x.parquet").exists()
        assert there == (keep or not said_yes), f"REN-4: {words}, answer {answer!r}: the lake is {'there' if there else 'gone'}"
        assert sorted(p.name for p in db.iterdir()) == ["dth.db", "fsh.db", "hph.db"], f"REN-4: {words}, answer {answer!r}: a database is gone"


# ------------------------------------------------------------------------------------------------ INS-R2 to INS-R4: the plugin in Claude Code and Codex
KEY, OLD_KEY = "dth@dth-skills", "dh@dh-skills"
OLD = ("none", "both", "both, before the pull", "marketplace", "plugin")      # what the version before DTH-01 left
NEW = ("none", "whole repository", "small", "chosen by hand")                 # what a version since DTH-01 left; the last is a marketplace from an address
LISTS = ("good", "blind", "broken neighbour")
FAULTS = ("none", "marketplace add", "install", "cut off")
SKILL = ("absent", "copy", "mine")                                            # what stands in the skills directory of the agent
UPGRADES = list(itertools.product(("claude", "codex"), OLD, NEW, LISTS, FAULTS, SKILL))


@contextlib.contextmanager
def computer(name: str, old: str, new: str, lists: str, skill: str):
    """A home with one agent, what earlier versions left in it and a plugin of somebody else. -> (agent, home, folder of the plugin)"""
    with tempfile.TemporaryDirectory(dir="/dev/shm" if Path("/dev/shm").is_dir() else None) as tmp:
        top = Path(tmp)
        home = top / "home"
        home.mkdir()
        agent = fake_agents.KINDS[name](home)
        repo, mine, neighbour = (top / n for n in ("repo", "mine", "neighbour"))
        put_in = agent.install if name == "claude" else agent.add
        fake_agents.write_repo(mine, "tool", "mine")
        agent.marketplace_add(str(mine))
        put_in("tool@mine")
        if old != "none":
            fake_agents.write_repo(repo, "dh", "dh-skills", "0.3.0")
            agent.marketplace_add(str(repo))
            put_in(OLD_KEY)
            if old == "marketplace":
                (agent.uninstall if name == "claude" else agent.remove)(OLD_KEY)
            if old == "plugin" and name == "codex":                           # Claude Code removes the plugins of a marketplace with it
                agent.marketplace_remove("dh-skills")
        environment = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_PLUGIN_CACHE_DIR", "CODEX_HOME")}
        with mock.patch.object(Path, "home", lambda: home), mock.patch.dict("os.environ", environment, clear=True), mock.patch.object(skills, "generate", lambda: []), \
                mock.patch.object(install, "PLUGIN_ROOT", repo), mock.patch.object(install, "SKILLS", repo / "skills"), \
                mock.patch.object(shutil, "which", lambda c: c if c == name else None), mock.patch.object(install.subprocess, "run", fake_agents.fake_run({name: agent})):
            if new != "none":
                before = fake_agents.write_repo(top / "earlier", version="0.4.0")
                if new == "small":
                    fake_agents.write_repo(repo)
                    with contextlib.redirect_stdout(io.StringIO()):
                        install.place_plugin(dry=False)
                    before = paths.plugin_folder()
                agent.marketplace_add(str(before))
                put_in(KEY)
                if new == "chosen by hand":
                    known = agent.known
                    known["dth-skills"] = {"source": "github", "at": str(before)} if name == "claude" else {"source_type": "git", "source": "https://example.org/dth.git"}
                    agent._write("known_marketplaces.json", known) if name == "claude" else agent._write(known, agent.have)
            if old != "both, before the pull":
                fake_agents.write_repo(repo)
            else:                                                             # another checkout has this version, the old folder is as it was
                shutil.copytree(repo, top / "old")
                known = agent.known
                known["dh-skills"]["at" if name == "claude" else "source"] = str(top / "old")
                agent._write("known_marketplaces.json", known) if name == "claude" else agent._write(known, agent.have)
                fake_agents.write_repo(repo)
            if lists == "broken neighbour":
                fake_agents.write_repo(neighbour, "other", "neighbour")
                agent.marketplace_add(str(neighbour))
                shutil.rmtree(neighbour)
            agent.blind = lists == "blind"
            base = install.target_dir(install.AGENTS[name], "user", top)
            if skill != "absent":
                (base / "dth").mkdir(parents=True)
                (base / "dth" / "SKILL.md").write_text("mine")
                if skill == "copy":
                    (base / "dth" / install.MARKER).write_text(json.dumps({"skill": "dth"}))
            yield agent, base / "dth", paths.plugin_folder()


def installed(name: str) -> tuple[int, str]:
    with contextlib.redirect_stdout(io.StringIO()) as said:
        code = install.install([name])
    return code, said.getvalue()


def test_ins_2_an_upgrade_leaves_one_small_plugin():
    for name, old, new, lists, fault, skill in some([u for u in UPGRADES if u[4] == "none"]):
        case = f"INS-R2: {name}, old {old}, new {new}, lists {lists}, skill {skill}"
        with computer(name, old, new, lists, skill) as (agent, copy, folder):
            others = set(agent.known) - {"dh-skills", "dth-skills"}
            chosen = agent.known.get("dth-skills") if new == "chosen by hand" else None
            code, said = installed(name)
            assert code == 0, f"{case}: {said}"
            assert set(agent.have) == {KEY, "tool@mine"} and set(agent.known) == others | {"dth-skills"}, f"{case}: {agent.have} {agent.known}\n{said}"
            source = agent.known["dth-skills"]
            blind = name == "claude" and lists == "blind"                     # it cannot tell which marketplace is there, and the add moves it
            if chosen and not blind:
                assert source == chosen, f"{case}: a marketplace that somebody chose was changed"
            else:
                assert source["at" if name == "claude" else "source"] == str(folder), f"{case}: {source}"
                current = agent.root / "plugins" / "cache" / "dth-skills" / "dth" / "0.5.0"
                assert (current / "skills" / "dth" / "SKILL.md").read_text().endswith("0.5.0") and not (current / "snapshot").exists(), f"{case}: not the small plugin"
            assert install.owner(copy) is None or (name, skill) == ("codex", "copy"), f"{case}: a copy of the skill beside the plugin"       # others read ~/.agents/skills
            assert (copy / "SKILL.md").exists() == (skill == "mine" or (name, skill) == ("codex", "copy")), case
            state = agent.known, agent.have, {k: v[1] if isinstance(v, tuple) else v for k, v in tree(agent.home).items()}
            assert installed(name)[0] == 0, case
            assert state == (agent.known, agent.have, {k: v[1] if isinstance(v, tuple) else v for k, v in tree(agent.home).items()}), f"{case}: a second run changed something"


def test_ins_3_a_plugin_that_fails_leaves_a_copy_of_the_skill():
    for name, old, new, lists, fault, skill in some([u for u in UPGRADES if u[4] != "none" and u[2] != "chosen by hand"]):
        case = f"INS-R3: {name}, old {old}, new {new}, lists {lists}, fault {fault}, skill {skill}"
        with computer(name, old, new, lists, skill) as (agent, copy, folder):
            command = {"marketplace add": "marketplace add", "install": "install" if name == "claude" else "add", "cut off": ""}[fault]
            agent.fails, agent.cut_off = {command} - {""}, fault == "cut off"
            if fault == "cut off":
                shutil.rmtree(agent.root / "plugins" / "cache" / "dth-skills", ignore_errors=True)
            blind = name == "claude" and lists == "blind"
            code, said = installed(name)
            assert "tool@mine" in agent.have and "mine" in agent.known, f"{case}: something of somebody else is gone"
            if code == 0:                                                     # allowed only when the agent has a plugin that works, or cannot tell
                there = agent.root / "plugins" / "cache" / "dth-skills" / "dth"
                assert KEY in agent.have and (blind or any(p.is_dir() for p in there.glob("*"))), f"{case}: exit code 0 without a plugin\n{said}"
                continue
            assert f"{name} plugin marketplace add {folder}" in said and KEY in said.split("by hand: ")[1], f"{case}: no command to run\n{said}"
            assert (copy / "SKILL.md").is_file() and (skill == "mine") == (install.owner(copy) is None), f"{case}: no copy of the skill"
            agent.fails, agent.cut_off = set(), False
            code, said = installed(name)
            assert code == 0 and KEY in agent.have, f"{case}: the next run: {said}"
            kept = skill == "mine" or (name, skill) == ("codex", "copy")      # the user's own, or a copy that was asked for before
            assert copy.exists() == kept, f"{case}: the copy that stood in for the plugin is {'gone' if kept else 'still there'}"


def test_ins_4_no_copy_in_the_cache_is_deleted_and_the_folder_goes_when_nobody_reads_it():
    for name, old, new, lists, fault, skill in some([u for u in UPGRADES if u[4] == "none"]):
        case = f"INS-R4: {name}, old {old}, new {new}, lists {lists}"
        with computer(name, old, new, lists, skill) as (agent, copy, folder):
            cache = agent.root / "plugins" / "cache"
            before = {p for p in cache.glob("d*h-skills/*/*")}
            deleted: set[str] = set()
            real = shutil.rmtree
            with mock.patch.object(install.shutil, "rmtree", lambda p, *a, **kw: (deleted.add(str(p)), real(p, *a, **kw))):
                _, said = installed(name)
            if name == "claude":                                              # Codex deletes the copy of a plugin that it removes
                assert not any(d.startswith(str(cache)) for d in deleted - {str(cache / "dth-skills" / "dth" / "0.5.0")}) and all(p.is_dir() for p in before), f"{case}: a copy was deleted"
            for p in (p for p in before if p.is_dir()):
                size = sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
                used = str(p) in str(agent.have) or (name == "codex" and p.parts[-3] == "dth-skills") or (name == "claude" and lists == "blind" and p.parts[-3] == "dth-skills")
                assert used or f"{size / 1e6:,.1f} MB, which nothing uses any more: {p}" in said, f"{case}: {p} is not named\n{said}"
            stuck = skill == "mine"                                           # in some cases the agent does not let the marketplace go
            agent.fails = {"marketplace remove"} if stuck else set()
            with contextlib.redirect_stdout(io.StringIO()):
                install.uninstall_everywhere()
            named = str(folder) in str(agent.known)
            assert folder.is_dir() == named, f"{case}: the folder of the plugin is {'gone, and the agent still names it' if named else 'left'}"
            assert "tool@mine" in agent.have and "mine" in agent.known, f"{case}: something of somebody else is gone"
