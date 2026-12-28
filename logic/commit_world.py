"""Runs the real commit.Session in a world where the process can die at any call. The tests and the recorder share it.

Files, register and measure are small fakes in memory: 100,000 stories need them. tests/test_register.py plays the same calls on the real ones and
compares the answers. Before every port call the world takes the next moment of a script: the call works, the process dies just before or just after
it, the call fails (an error the code can catch), or it works but its answer gets lost.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta, timezone

from dth.commit import DONE, Session
from dth.staging import Move, Unit
from dth.versions import Content

MOMENTS = ("ok", "dies_before", "dies_after", "fails", "answer_lost")
LAKE = "lake"
START = datetime(2026, 1, 1, tzinfo=timezone.utc)
FILES = ("a", "b", "c")               # each one is a table with one market


class Died(BaseException):
    """Not an Exception: a dead process runs no handler that goes on."""


class Broke(Exception):
    """The disk or the database gave an error."""


def key(path: str) -> tuple[str, str]:
    return path, "x"


class World:
    """One lake, one register, and the processes that write to them one after the other."""

    def __init__(self, script: Iterable[str] = ()):
        self.live: dict[str, int] = {}                       # path -> what it holds
        self.staged: dict[str, dict[str, int | None]] = {}   # run -> path -> content, None = removed
        self.journals: dict[str, list[Move]] = {}
        self.known = False
        self.entry: dict = {}
        self.runs: dict[str, dict] = {}                      # run -> state, reason, dataset
        self.script = iter(script)
        self.now = START
        self.count = 0
        self.unit: Unit | None = None
        self.dead = False
        self.events: list[dict] = []
        self.calls = 0
        self.at: list[int] = []                              # event -> the number of the call that made it

    # ------------------------------------------------------------------------------------------------ the moments
    def call(self, action, event: dict | None = None):
        if self.dead:                                        # whatever still runs in this process does nothing any more
            raise Died
        moment = next(self.script, "ok")
        self.calls += 1
        if moment == "dies_before":
            self.dead = True
            raise Died
        if moment == "fails":
            raise Broke("the call failed")
        answer = action()
        if event:
            self.log(event)
        if moment == "dies_after":
            self.dead = True
            raise Died
        if moment == "answer_lost":
            raise Broke("the answer was lost")
        return answer

    def log(self, event: dict) -> None:
        self.events.append(event)
        self.at.append(self.calls)

    def clock(self) -> datetime:
        self.now += timedelta(minutes=1)
        return self.now

    # -------------------------------------------------------------------------------------------------- the story
    def session(self) -> Session:
        return Session(LAKE, FakeFiles(self), FakeRegister(self), FakeData(self), self.clock)

    def update(self, new: dict[str, int | None], collected: Iterable[str] = (), stop: str = "") -> str:
        """One process: gets ready, updates once, ends. -> done, failed or died. `stop`: the source fails, or the update is cancelled."""
        self.dead, self.unit = False, None
        s = self.session()
        try:
            try:
                s.ready()
                unit = self.unit = s.begin("job")
            except Broke:
                return "failed"
            try:
                for path, content in new.items():
                    unit.before.setdefault(path, self.live.get(path))
                    unit.files[path] = content
                    self.staged[unit.id][path] = content
                unit.collected |= {key(p) for p in collected}
                if stop:
                    raise Broke(stop)
                s.commit(unit)
                return "done"
            except Broke as e:
                try:
                    s.abandon(unit, str(e))
                except Broke:
                    pass
                return "failed"
        except Died:
            self.log({"event": "crash"})
            return "died"
        finally:
            self.unit = None

    def settle(self) -> None:
        """A healthy process comes by."""
        self.script, self.dead, self.unit = iter(()), False, None
        self.session().ready()

    # ----------------------------------------------------------------------------------------- what the tests look at
    def registered(self) -> dict[str, int]:
        return {k[0]: int(e.content.digest) for k, e in self.entry.items() if e.content.digest}

    def versions(self) -> dict[str, int]:
        return {k[0]: e.version for k, e in self.entry.items()}

    def times(self) -> dict[str, datetime]:
        return {k[0]: e.collected_at for k, e in self.entry.items()}

    def state(self) -> tuple:
        return dict(self.live), dict(self.entry)


class FakeFiles:
    def __init__(self, world: World):
        self.w = world

    def open(self, dataset: str) -> Unit:
        def action() -> Unit:
            self.w.count += 1
            run = f"r{self.w.count}"
            self.w.staged[run] = {}
            return Unit(run, dataset, None)

        return self.w.call(action)

    def moves(self, unit: Unit) -> list[Move]:
        def action() -> list[Move]:
            out = []
            for path in sorted(unit.files):
                new, old = unit.files[path], self.w.live.get(path)
                if self.w.live.get(path) != unit.before[path]:
                    raise Broke("changed by another program")
                if new == old:
                    del unit.files[path], self.w.staged[unit.id][path]
                else:
                    out.append(Move(path, gone=new is None))
            return out

        return self.w.call(action)

    def write_journal(self, run: str, moves: list[Move]) -> None:
        self.w.call(lambda: self.w.journals.update({run: list(moves)}), {"event": "journal", "run": number(run), "files": [m.path for m in moves]})

    def move(self, run: str, m: Move) -> None:
        def action() -> None:
            staged = self.w.staged.get(run, {})
            if m.gone:
                self.w.live.pop(m.path, None)
            elif m.path in staged:
                self.w.live[m.path] = staged.pop(m.path)

        self.w.call(action, {"event": "move", "run": number(run), "file": m.path})

    def close(self, run: str) -> None:
        def action() -> None:
            self.w.journals.pop(run, None)
            self.w.staged.pop(run, None)

        self.w.call(action, {"event": "close", "run": number(run)})

    def left(self) -> list[str]:
        return self.w.call(lambda: sorted(self.w.staged))

    def journal(self, run: str) -> list[Move] | None:
        return self.w.call(lambda: self.w.journals.get(run))

    def begun(self, run: str, moves: list[Move]) -> bool:
        return self.w.call(lambda: any(not m.gone and m.path not in self.w.staged[run] for m in moves))


class FakeRegister:
    def __init__(self, world: World):
        self.w = world

    def knows(self, lake: str) -> bool:
        return self.w.call(lambda: self.w.known)

    def entries(self, lake: str) -> dict:
        return self.w.call(lambda: dict(self.w.entry))

    def begin(self, lake: str, run: str, dataset: str, at: datetime) -> None:
        self.w.call(lambda: self.w.runs.update({run: {"state": "running", "reason": None}}), {"event": "begin", "run": number(run)})

    def finish(self, lake: str, run: str, at: datetime, changed: dict, files: dict) -> None:
        def action() -> None:
            if self.w.runs[run]["state"] != "running":
                raise Broke("not open any more")
            self.w.runs[run] = {"state": DONE, "reason": None}
            event["new"] = sorted(k[0] for k, e in changed.items() if e.version > (self.w.entry[k].version if k in self.w.entry else 0))
            self.w.entry |= changed

        event: dict = {"event": "commit", "run": number(run), "new": []}
        self.w.call(action, event)

    def fail(self, run: str, at: datetime, reason: str) -> None:
        def action() -> None:
            if self.w.runs[run]["state"] == "running":
                self.w.runs[run] = {"state": "failed", "reason": reason}

        self.w.call(action, {"event": "fail", "run": number(run)})

    def state(self, run: str) -> str | None:
        return self.w.call(lambda: self.w.runs.get(run, {}).get("state"))

    def running(self, lake: str) -> list[str]:
        return self.w.call(lambda: [r for r, v in self.w.runs.items() if v["state"] == "running"])

    def replace(self, lake: str, at: datetime, entries: dict, files: dict) -> None:
        def action() -> None:
            self.w.known, self.w.entry = True, dict(entries)

        self.w.call(action)


class FakeData:
    def __init__(self, world: World):
        self.w = world

    def contents(self, only: set | None = None) -> dict:
        def action() -> dict:
            seen = self.w.live | (self.w.unit.files if self.w.unit else {})
            return {key(p): Content(str(v), v, None) for p, v in seen.items() if v is not None and (only is None or key(p) in only)}

        return self.w.call(action)

    def written_at(self, only: set) -> dict:
        return self.w.call(lambda: {k: START for k in only})

    def touched(self, unit: Unit, known: set) -> set:
        return self.w.call(lambda: {key(p) for p in unit.files})

    def file_facts(self, paths: list[str] | None = None) -> dict:
        return self.w.call(dict)


def number(run: str) -> int:
    return int(run[1:])
