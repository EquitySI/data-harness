"""REN-3 and REN-4 on the real code, with small folders: whatever stands in a skills directory, and whatever somebody answers."""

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
