"""What a restore may do with a lake (RST-R1 to RST-R4 of logic.json): the rule alone, the real code stopped at every step, and the real command, killed.

Each story is a small lake: two markets of one table of dth, a second table, and what a user put there.
"""

from __future__ import annotations

import contextlib
import json
import os
import random
import shutil
import signal
import subprocess
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone
from itertools import product
from pathlib import Path
from unittest import mock

import polars as pl
import pytest
from hypothesis import strategies as st

import dth.store as store
from conftest import DATABASE
from dth import commit, dates, measure, snapshot, staging
from dth.register import SqlRegister
from dth.user_sources import tables
from dth.user_sources.description import Column, Description, Reading
from logic.every import CASES, every
from test_source_cli import ROWS, Web, as_csv

US, JP, META = "macro/yield_curve_1d/market=us/part.parquet", "macro/yield_curve_1d/market=jp/part.parquet", "macro/macro_series_meta/part.parquet"
MORE = "macro/yield_curve_1d/market=gb/part.parquet"                       # a market that the snapshot does not have
SNAPSHOT = (META, JP, US)
QUIET = {"log": lambda *_: None, "rebuild_stats": False}


# ------------------------------------------------------------------------------------------------------ the rule alone
PATHS = [f"{table}{part}/part.parquet" for table in ("a/one", "a/two", "b/three", "b/one", ".sources/one", "x/notes") for part in ("/market=us", "/market=jp", "")]
NAMES = ["one", "two", "three", "notes"]


def some_of(names: list[str]) -> st.SearchStrategy[int]:
    """A choice of names as one number, bit by bit: 100,000 cases of four sets take gigabytes."""
    return st.integers(0, 2 ** len(names) - 1)


def chosen(names: list[str], number: int) -> set[str]:
    return {n for i, n in enumerate(names) if number >> i & 1}


@every(st.tuples(some_of(PATHS), some_of(PATHS), some_of(NAMES), some_of(PATHS)), (0b100, 1 << 17, 0b1000, 0), (0b100, 0b100, 0b1, 0))
def test_rst_the_rule_alone(*numbers):
    shipped, lake, added, right = (chosen(names, n) for names, n in zip((PATHS, PATHS, NAMES, PATHS), numbers))
    folders = {"a/one", "a/two", "b/three"}
    got = snapshot.choose(shipped, lake, folders, added, right.__contains__)
    for path in shipped | lake:
        folder, table = "/".join(path.split("/")[:2]), path.split("/")[1]
        users = table in added or folder not in folders
        same = path in lake and path in shipped and path in right
        assert (path in got.write) == (path in shipped and not users and not same), f"RST-R2, RST-R3: {path}: {got}"
        assert (path in got.right) == (path in shipped and not users and same), f"RST-R3: {path}: {got}"
        assert (path in got.other) == (path in lake and not users and not same), f"RST-R1, RST-R4: {path}: {got}"
    assert set(got.kept) == {p.split("/")[1] for p in shipped} & added


# ------------------------------------------------------------------------------------------------------ a small world
def curve(market: str, value: float) -> pl.DataFrame:
    return pl.DataFrame({"market": [market] * 3, "curve": ["nominal"] * 3, "tenor": ["1Y", "2Y", "3Y"], "date": [date(2026, 1, 2)] * 3, "yield_pct": [value] * 3})


def meta(name: str) -> pl.DataFrame:
    return store.conform(pl.DataFrame({"series_id": ["x"], "market": ["us"], "name": [name]}), store.spec_of("macro_series_meta"))


def put(root: Path, path: str, frame: pl.DataFrame) -> None:
    table = path.split("/")[1]
    (root / path).parent.mkdir(parents=True, exist_ok=True)
    spec = store.spec_of(table)
    store.conform(frame, spec).select([c.name for c in spec.stored_columns]).write_parquet(root / path)


def described(table: str) -> Description:
    return Description(table=table, title="Mine", address="http://a.example/t", category="macro", every="1d", key=("date", "country"), date="date",
                       columns=(Column("date", "date", "date"), Column("country", "country"), Column("rate", "rate", "f64")), reading=Reading("csv"))


def add(root: Path, table: str, category: str = "macro", rows: pl.DataFrame | None = None) -> None:
    """A table as `dth source add` leaves it."""
    for path, frame in ((f".sources/{table}/source.parquet", pl.DataFrame({"description": [described(table).to_json()]})),
                        (f"{category}/{table}/part.parquet", pl.DataFrame({"date": [date(2026, 1, 1)], "country": ["de"], "rate": [3.5]}) if rows is None else rows)):
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        frame.write_parquet(root / path)


@contextlib.contextmanager
def places(data: Path, snap: Path):
    with mock.patch.object(snapshot, "DATA_DIR", data), mock.patch.object(store, "DATA_DIR", data), mock.patch.object(snapshot, "SNAP_DIR", snap), \
            mock.patch.object(snapshot, "MANIFEST", snap / "MANIFEST.json"):
        yield


def pack(top: Path) -> Path:
    """A snapshot of three files, taken in 2026. -> its folder"""
    data, snap = top / "origin", top / "snapshot"
    put(data, US, curve("us", 4.0)); put(data, JP, curve("jp", 1.0)); put(data, META, meta("as shipped"))
    with places(data, snap), mock.patch("dth.catalog.stats", lambda: {}), mock.patch.object(snapshot, "CHUNK_BYTES", 700):
        snapshot.create(log=lambda *_: None)
    manifest = json.loads((snap / "MANIFEST.json").read_text())
    assert set(manifest["files"]) == set(SNAPSHOT) and any(len(f["parts"]) > 1 for f in manifest["files"].values())
    (snap / "MANIFEST.json").write_text(json.dumps(manifest | {"created_at": TAKEN.isoformat()}))
    return snap


TAKEN = datetime(2026, 2, 3, 4, 5, 6, tzinfo=timezone.utc)


@pytest.fixture(scope="module")
def shipped(tmp_path_factory) -> Path:
    return pack(tmp_path_factory.mktemp("shipped"))


def tree(root: Path) -> dict[str, tuple[int, bytes]]:
    return {p.relative_to(root).as_posix(): (p.stat().st_mtime_ns, p.read_bytes()) for p in sorted(root.rglob("*.parquet"))}


# ------------------------------------------------------------------------------------- the real code, stopped at a step
class Died(BaseException):
    """Not an Exception: a dead process runs no handler that goes on."""


class Death:
    """The process dies just before or just after the call number `at` // 2 of those that change something."""

    def __init__(self, at: int | None):
        self.at, self.count = at, 0

    @property
    def dead(self) -> bool:
        return self.at is not None and self.count > self.at

    def moment(self) -> None:
        self.count += 1
        if self.dead:
            raise Died

    def around(self, call):
        def stopped(*args, **kw):
            self.moment()
            answer = call(*args, **kw)
            self.moment()
            return answer
        return stopped

    @contextlib.contextmanager
    def world(self):
        steps = [(snapshot, "_unpack"), *((staging.LakeFiles, n) for n in ("write_journal", "move", "close")), *((SqlRegister, n) for n in ("begin", "finish"))]
        abandon, differences = commit._abandon, dates.differences
        with contextlib.ExitStack() as stack:
            for owner, name in steps:
                stack.enter_context(mock.patch.object(owner, name, self.around(getattr(owner, name))))
            stack.enter_context(mock.patch.object(commit, "_abandon", lambda *a: None if self.dead else abandon(*a)))
            stack.enter_context(mock.patch.object(dates, "differences", lambda *a: [] if self.dead else differences(*a)))
            yield


FILE = ("absent", "right", "other")
# the third and the fourth: an upgrade of dth brought a table with the name that the user had chosen, in the same category or in another one
USER = ("nothing", "a source", "a source in the folder of a table of dth", "a source with the name of a table of dth", "a folder")
STORIES = list(product(product(FILE, repeat=3), (False, True), USER, (False, True), (None, *range(28))))
random.Random(24).shuffle(STORIES)
PARTS = 4
# each story makes a lake on the disk: a sample in an ordinary run, 1,600 of the 15,660 when the gate asks
STORIES = STORIES[:1600 if CASES >= 100_000 else 160]


@pytest.mark.parametrize("part", range(PARTS))
def test_rst_a_restore_of_any_lake_stopped_anywhere(shipped, part):
    for story in STORIES[part::PARTS]:
        with tempfile.TemporaryDirectory(dir="/dev/shm" if Path("/dev/shm").is_dir() else None) as tmp, places(Path(tmp) / "data", shipped):
            tell(Path(tmp) / "data", shipped, *story)


def tell(data: Path, snap: Path, states, more: bool, user: str, force: bool, stop: int | None) -> None:
    origin = tree(snap.parent / "origin")
    for path, state in zip(SNAPSHOT, states):
        if state == "right":
            (data / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(snap.parent / "origin" / path, data / path)
        elif state == "other":
            put(data, path, meta("newer") if path == META else curve(path.split("market=")[1][:2], 9.0))
    if more:
        put(data, MORE, curve("gb", 5.0))
    kept = "macro_series_meta" if user in USER[2:4] else ""
    if user == USER[1]:
        add(data, "jobless")
    elif user == USER[2]:
        add(data, kept, rows=meta("mine"))
    elif user == USER[3]:
        add(data, kept, "reference")
    elif user == USER[4]:
        (data / "macro" / "notes").mkdir(parents=True)
        pl.DataFrame({"x": [1]}).write_parquet(data / "macro" / "notes" / "mine.parquet")
    what = f"{dict(zip(SNAPSHOT, states))}, another market: {more}, the user has {user}, force: {force}, stopped at {stop}"

    before = tree(data)
    ours = [p for p in SNAPSHOT if p.split("/")[1] != kept]
    refused = not force and (more or any(p in before and before[p][1] != origin[p][1] for p in ours))
    missing = [p for p in ours if p not in before or before[p][1] != origin[p][1]]

    def whole(now: dict) -> list[str]:
        """Nothing but the files of `ours` changed, each is as it was or as shipped, and each table is all the one or all the other. -> the shipped ones"""
        done = [p for p in ours if p in now and now[p][1] == origin[p][1]]
        assert {p: f for p, f in now.items() if p not in missing} == {p: f for p, f in before.items() if p not in missing}, f"RST-R2, RST-R3: {what}: a file was changed that had to stay"
        for table in {p.split("/")[1] for p in missing}:
            mine = [p for p in missing if p.split("/")[1] == table]
            assert all(p in done for p in mine) or all(now.get(p) == before.get(p) for p in mine), f"RST-R4: {what}: {table} is half done"
        return done

    def listed() -> None:
        """The register knows what is in the lake, without --rebuild."""
        got = {(r["table"], r["market"]) for r in dates.answer()}
        assert got == set(measure.contents()) and not dates.differences(*dates._open()), f"RST-R4: {what}: `dth dates` does not follow the lake"

    death = Death(stop)
    try:
        with death.world():
            written = snapshot.restore(force=force, **QUIET)
    except SystemExit:
        assert refused and tree(data) == before, f"RST-R1: {what}: refused"
        return
    except Died:
        pass
    assert not refused, f"RST-R1: {what}: expected a refusal, and nothing changed"
    if not death.dead:
        assert written == len(missing) and whole(tree(data)) == ours, f"RST-R3: {what}: wrote {written} files, expected {len(missing)}"
        listed()
        return
    data.mkdir(exist_ok=True)
    listed()                                                                # settles what the dead process left, as every command does
    done = whole(tree(data))
    middle = tree(data)
    assert snapshot.restore(force=force, **QUIET) == len(ours) - len(done), f"RST-R3: {what}: the second restore did not go on where the first one was"
    assert whole(tree(data)) == ours and all(tree(data)[p] == middle[p] for p in done), f"RST-R3: {what}: a file that was right was written again"
    listed()
    assert not any((data / staging.FOLDER).glob("*/")), f"{what}: something is left in the staging folder"


# ------------------------------------------------------------------------------------------------- single things
@pytest.fixture()
def small(tmp_path, shipped):
    data = tmp_path / "data"
    with places(data, shipped):
        yield data


def test_the_data_was_collected_when_the_snapshot_was_taken(small):
    snapshot.restore(**QUIET)
    rows = dates.answer()
    assert {r["collected_at"] for r in rows} == {"2026-02-03T04:05:06Z"} and {r["version"] for r in rows} == {1}
    with commit.session() as s:
        run = s.register.last_runs(s.lake, 1)[0]
        assert run["state"] == "done" and run["finished_at"] - run["started_at"] < timedelta(hours=1) and run["finished_at"] > TAKEN
        s.rebuild()                                                         # a register that is made again says the same
    assert dates.answer() == rows


@pytest.mark.parametrize("damage", ["cut", "garbage", "one byte"])
def test_force_repairs_a_damaged_file(small, damage):
    snapshot.restore(**QUIET)
    good, body = tree(small), bytearray((small / US).read_bytes())
    body[8 if damage == "one byte" else 0] ^= 0xFF
    (small / US).write_bytes({"cut": bytes(body[:100]), "garbage": b"no parquet", "one byte": bytes(body)}[damage])
    with pytest.raises(SystemExit, match="market=us"):
        snapshot.restore(**QUIET)
    assert snapshot.restore(force=True, **QUIET) == 1 and tree(small) == good and not dates.differences(*dates._open())


def test_the_same_rows_in_another_file_are_no_new_version(small):
    snapshot.restore(**QUIET)
    pl.read_parquet(small / US).write_parquet(small / US, compression="uncompressed")
    dates.rebuild()
    before = dates.answer()
    snapshot.restore(force=True, **QUIET)
    assert dates.answer() == before


def test_a_damaged_chunk_stops_it_and_the_tables_before_it_stay(tmp_path):
    snap = pack(tmp_path)
    chunk = sorted((snap / US).parent.glob("*.gz.*"))[0]
    good = chunk.read_bytes()
    chunk.write_bytes(good[:-1] + bytes([good[-1] ^ 0xFF]))
    with places(tmp_path / "data", snap):
        with pytest.raises((ValueError, OSError, EOFError)):
            snapshot.restore(**QUIET)
        assert list(tree(tmp_path / "data")) == [META] and [r["table"] for r in dates.answer()] == ["macro_series_meta"]
        chunk.write_bytes(good)
        assert snapshot.restore(**QUIET) == 2


def test_files_that_an_earlier_version_left_are_taken_over(small, shipped):
    """It moved each file into the lake at once and told the register at the end: killed, the register knew none of them."""
    with commit.session():
        pass
    (small / US).parent.mkdir(parents=True)
    shutil.copy(shipped.parent / "origin" / US, small / US)
    assert dates.differences(*dates._open()) == [US]
    assert snapshot.restore(**QUIET) == 2 and not dates.differences(*dates._open()) and len(dates.answer()) == 3


# ---------------------------------------------------------------------------------------------------- the real command
# only the place of the snapshot is the test's; TEST_KILL_AT: the process is killed at this file
DTH = """
import os, signal, sys
from pathlib import Path
from dth import snapshot
snapshot.SNAP_DIR = Path(os.environ["TEST_SNAPSHOT"])
snapshot.MANIFEST = snapshot.SNAP_DIR / "MANIFEST.json"
left, unpack = [int(os.environ.get("TEST_KILL_AT", 99))], snapshot._unpack
def until_killed(*a):
    left[0] -= 1
    if not left[0]:
        os.kill(os.getpid(), signal.SIGKILL)
    unpack(*a)
snapshot._unpack = until_killed
from dth.cli import main
sys.exit(main(sys.argv[1:]))
"""


@pytest.fixture()
def command(tmp_path, shipped):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("DTH_", "DH_", "XDG_", "POSTGRES_")) and k not in (*DATABASE, "DATABASE_BACKEND", "CLAUDE_CONFIG_DIR", "CODEX_HOME")}
    env |= {"HOME": str(tmp_path / "home"), "DTH_NO_DAEMON": "1", "TEST_SNAPSHOT": str(shipped), "COLUMNS": "200"}
    (tmp_path / "home").mkdir()

    def run(*words, code: int = 0, **more) -> str:
        p = subprocess.run([sys.executable, "-c", DTH, *words], env=env | more, capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL, cwd=tmp_path)
        assert p.returncode == code, f"dth {' '.join(words)}: expected exit code {code}, got {p.returncode}\n{p.stdout}\n{p.stderr}"
        return p.stdout + ("" if "--json" in words else p.stderr)

    run.data = tmp_path / "home" / ".lazyquant" / "dth" / "data"
    return run


@pytest.fixture()
def jobless(command):
    """A lake with only a table that the user added, by the command. -> its files"""
    web = Web()
    web.pages["/jobs.csv"] = as_csv(ROWS)
    command("source", "add", f"{web.url}/jobs.csv", "--table", "jobless", "--category", "macro", DTH_TEST_SOURCE_HOSTS=web.place)
    web.server.shutdown()
    files = tree(command.data)
    assert sorted(files) == [".sources/jobless/source.parquet", "macro/jobless/part.parquet"]
    return files


def theirs(command) -> dict:
    return {p: f for p, f in tree(command.data).items() if "/jobless/" in p}


def test_a_lake_with_only_an_added_table(command, jobless):
    assert "3 files of the snapshot are not unpacked yet" in command("doctor")
    command("restore")
    assert set(tree(command.data)) == {*SNAPSHOT, *jobless} and theirs(command) == jobless
    assert {r["table"]: r["version"] for r in json.loads(command("dates", "--json"))} == {"jobless": 1, "macro_series_meta": 1, "yield_curve_1d": 1}
    assert "not unpacked" not in command("doctor") and json.loads(command("get", "jobless", "--json")) == ROWS


def test_force_keeps_the_added_table(command, jobless):
    command("restore")
    right = tree(command.data)
    put(command.data, US, curve("us", 9.0))
    changed = tree(command.data)
    assert "yield_curve_1d/market=us" in command("restore", code=1) and tree(command.data) == changed
    command("restore", "--force")
    assert {p: f[1] for p, f in tree(command.data).items()} == {p: f[1] for p, f in right.items()} and theirs(command) == jobless


def test_a_killed_restore_goes_on(command, jobless):
    command("restore", code=-signal.SIGKILL, TEST_KILL_AT="3")              # the second file of the second table
    assert set(tree(command.data)) == {META, *jobless}
    said = command("dates")
    assert "macro_series_meta" in said and "--rebuild" not in said and "yield_curve_1d" not in said
    first = tree(command.data)
    assert "1 of 3 files are in the lake already" in command("restore")
    now = tree(command.data)
    assert set(now) == {*SNAPSHOT, *jobless} and {p: now[p] for p in first} == first
    assert "3 of 3 files are in the lake already" in command("restore") and tree(command.data) == now


def test_install_unpacks_what_is_missing_and_replaces_nothing(command, jobless):
    install = ("install", "--agent", "gemini-cli", "--no-plugin")
    assert "3 files of the snapshot" in command(*install) and theirs(command) == jobless
    assert "already populated" in command(*install)
    put(command.data, US, curve("us", 9.0))
    (command.data / JP).unlink()                                            # a lake with other data stays as it is, also when it lacks something
    before = tree(command.data)
    assert "already populated" in command(*install) and tree(command.data) == before
