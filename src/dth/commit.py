"""One update of one dataset: all of its data and its entry in the register, or nothing (rules DAT-1 to DAT-3).

    1. the run is noted in the register; its files are staged, the lake does not change
    2. the files that hold new data are listed in the run's journal
    3. the register takes the new versions and marks the run as done, in one transaction:  THIS IS THE COMMIT
    4. the files of the journal are moved into the lake, then the journal is removed

Stopped before 3, the lake and the register are as before and `settle` records the run as failed. Stopped after 3, `settle` finishes 4. It runs before
every update, for `dth dates`, and after a forced cancel. `Session` holds the steps and knows files and database only through its ports, so the crash
tests and the model in logic/ run the code below.
"""

from __future__ import annotations

import signal
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Callable, Iterator, Protocol

from . import staging
from .staging import Move, Unit
from .versions import GONE, Content, Entry, after

DONE = "done"
STOPPED = "the update process ended without finishing (killed or crashed)"
Key = tuple[str, str | None]


class Files(Protocol):
    def open(self, dataset: str) -> Unit: ...
    def moves(self, unit: Unit) -> list[Move]: ...
    def write_journal(self, run: str, moves: list[Move]) -> None: ...
    def move(self, run: str, m: Move) -> None: ...
    def close(self, run: str) -> None: ...
    def left(self) -> list[str]: ...
    def journal(self, run: str) -> list[Move] | None: ...
    def begun(self, run: str, moves: list[Move]) -> bool: ...


class Register(Protocol):
    """Each method is one transaction."""

    def knows(self, lake: str) -> bool: ...
    def entries(self, lake: str) -> dict[Key, Entry]: ...
    def begin(self, lake: str, run: str, dataset: str, at: datetime) -> None: ...
    def finish(self, lake: str, run: str, at: datetime, changed: dict[Key, Entry], files: dict[str, tuple | None]) -> None: ...
    def fail(self, run: str, at: datetime, reason: str) -> None: ...
    def state(self, run: str) -> str | None: ...
    def running(self, lake: str) -> list[str]: ...
    def replace(self, lake: str, at: datetime, entries: dict[Key, Entry], files: dict[str, tuple]) -> None: ...


class Lake(Protocol):
    """What the files say, the open run's own included."""

    def contents(self, only: set[Key] | None = None) -> dict[Key, Content]: ...
    def written_at(self, only: set[Key]) -> dict[Key, datetime]: ...
    def touched(self, unit: Unit, known: set[Key]) -> set[Key]: ...
    def file_facts(self, paths: list[str] | None = None) -> dict[str, tuple | None]: ...


class Session:
    """The one writer of a lake. Whoever makes one holds the lake's lock."""

    def __init__(self, lake: str, files: Files, register: Register, data: Lake, clock: Callable[[], datetime]):
        self.lake, self.files, self.register, self.data, self.clock = lake, files, register, data, clock

    def ready(self) -> None:
        """Bring files and register together before anything new is written."""
        self.settle()
        if not self.register.knows(self.lake):
            self.rebuild()

    def settle(self) -> None:
        """End what a process that is gone has left behind."""
        for run in self.files.left():
            moves = self.files.journal(run)
            if moves is not None and (self.register.state(run) == DONE or self.files.begun(run, moves)):
                self._move(run, moves)
            else:
                self.files.close(run)
        for run in self.register.running(self.lake):
            self.register.fail(run, self.clock(), STOPPED)

    def begin(self, dataset: str) -> Unit:
        if self.files.left():                                              # the run before could not move all its files: they go first
            self.settle()
        unit = self.files.open(dataset)
        self.register.begin(self.lake, unit.id, dataset, self.clock())
        return unit

    def commit(self, unit: Unit) -> None:
        moves = self.files.moves(unit)
        old = self.register.entries(self.lake)
        keys = unit.collected | (self.data.touched(unit, set(old)) if moves else set())
        now, at = self.data.contents(keys), self.clock()
        new = {k: after(old.get(k), now.get(k, GONE), collected=k in unit.collected, at=at) for k in keys}
        changed = {k: e for k, e in new.items() if e is not None and e != old.get(k)}
        facts = self.data.file_facts([m.path for m in moves])
        if moves:
            self.files.write_journal(unit.id, moves)
        try:
            self.register.finish(self.lake, unit.id, at, changed, facts)
        except Exception:
            if self.register.state(unit.id) != DONE:                       # the answer to a commit can get lost: ask
                raise
        self._move(unit.id, moves)

    def abandon(self, unit: Unit, reason: str) -> None:
        """Forget a run that did not get to its commit."""
        if self.register.state(unit.id) == DONE:                           # committed, then stopped: `settle` finishes it
            return
        self.files.close(unit.id)
        self.register.fail(unit.id, self.clock(), reason)

    def rebuild(self) -> None:
        """Make the register from the files. Data that it had right keeps its version and time."""
        old, now = self.register.entries(self.lake), self.data.contents()
        at = self.data.written_at(set(now))
        new = {k: after(old.get(k), now.get(k, GONE), collected=False, at=at.get(k) or self.clock()) for k in old.keys() | now.keys()}
        self.register.replace(self.lake, self.clock(), {k: e for k, e in new.items() if e}, self.data.file_facts())

    def _move(self, run: str, moves: list[Move]) -> None:
        for m in moves:
            self.files.move(run, m)
        self.files.close(run)


# --------------------------------------------------------------------------------------------- on the real lake
class LakeData:
    """The Lake port on Parquet files."""

    def contents(self, only: set[Key] | None = None) -> dict[Key, Content]:
        from . import measure

        return measure.contents(only)

    def written_at(self, only: set[Key]) -> dict[Key, datetime]:
        from . import measure

        return measure.written_at(only)

    def touched(self, unit: Unit, known: set[Key]) -> set[Key]:
        """Every table and market that a changed file can hold."""
        from . import measure, store
        from .user_sources import tables

        keys: set[Key] = set()
        for path in unit.files:
            top, table, folder = path.split("/")[:3]
            if top == tables.FOLDER:
                table = tables.name_of(table)
            if store.spec_of(table).partition == "market":
                keys.add((table, folder.removeprefix("market=")))
            elif not any(t == table for t, _ in keys):
                keys |= {k for k in known if k[0] == table} | measure.contents_of(table).keys()
        return keys

    def file_facts(self, paths: list[str] | None = None) -> dict[str, tuple | None]:
        """path -> (size, time, digest) of the file that is, or will be, there; None = no file."""
        from . import store

        unit = staging.current()
        files = {p: store.DATA_DIR / p for p in paths} if paths is not None else {p.relative_to(store.DATA_DIR).as_posix(): p for p in store.DATA_DIR.rglob("*.parquet")}
        if unit:
            files |= {p: f for p, f in unit.files.items() if p in files}
        return {p: None if f is None else (*staging.signature(f)[:2], staging.sha256(f)) for p, f in files.items()}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def renamed(register: Register, lake: str) -> bool:
    """Has an upgrade given an added table another name, which the register does not have yet?"""
    from .user_sources import tables

    names = {c.name for c in tables.clashes().values() if c.there}
    return bool(names) and not names <= {t for t, _ in register.entries(lake)}


def _after_an_upgrade(s: Session) -> None:
    from . import catalog
    from .user_sources import tables

    s.rebuild()
    if catalog.stats():                                                    # without them the next command that needs them counts everything
        for c in tables.clashes().values():
            catalog.build_stats(only=c.table)
            catalog.build_stats(only=c.name)


_SESSION: Session | None = None


@contextmanager
def session(wait: float = 0) -> Iterator[Session]:
    """The writer of this process: takes the lake's lock, opens the register and settles what was left. Inside another one: the same one."""
    global _SESSION
    if _SESSION:
        yield _SESSION
        return
    from . import store
    from .register import SqlRegister

    files = staging.LakeFiles(store.DATA_DIR)
    with files.lock(wait):
        register = SqlRegister.open()
        register.describe_catalog()
        s = Session(files.identity(), files, register, LakeData(), utc_now)
        s.ready()
        if renamed(register, s.lake):
            _after_an_upgrade(s)
        _SESSION = s
        try:
            yield s
        finally:
            _SESSION = None


@contextmanager
def unit(dataset: str) -> Iterator[Unit]:
    """Everything written inside becomes part of the lake together at the end, or not at all when the block raises. Inside another unit: part of that one."""
    if staging.current():
        yield staging.current()
        return
    with session() as s:
        u = s.begin(dataset)
        staging.set_current(u)
        try:
            yield u
            with undisturbed():
                s.commit(u)
        except BaseException as e:
            with undisturbed():
                _abandon(s, u, e)
            raise
        finally:
            staging.set_current(None)


def _abandon(s: Session, u: Unit, error: BaseException) -> None:
    from .database import DatabaseError
    from .progress import Cancelled

    reason = "cancelled" if isinstance(error, (Cancelled, KeyboardInterrupt)) else f"{type(error).__name__}: {error}"
    try:
        s.abandon(u, reason)
    except DatabaseError:
        pass                    # the database is away: the next session settles this run. `error` says what happened


@contextmanager
def undisturbed() -> Iterator[None]:
    """Cancel and Ctrl+C wait until the block is done. (The steps are safe without this; it saves a cancelled update from being finished later.)"""
    if threading.current_thread() is not threading.main_thread():
        yield
        return
    waiting: list[int] = []
    old: dict[int, Any] = {sig: signal.signal(sig, lambda n, _: waiting.append(n)) for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT)}
    try:
        yield
    finally:
        for sig, handler in old.items():
            signal.signal(sig, handler)
        for sig in dict.fromkeys(waiting):
            signal.raise_signal(sig)
