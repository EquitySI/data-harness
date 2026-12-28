"""The files of an update before they are part of the lake: a private folder per run, its journal, and the lock that lets one writer in at a time.

    data/.staging/<run>/new/<path in the lake>.new      what the run wrote (the suffix keeps every *.parquet search away from it)
    data/.staging/<run>/journal.json                    the moves that make it part of the lake; there only from just before the commit until they are done
    data/.staging/lock                                  held with flock by the one process that writes: the system frees it when that process dies

The order of the steps is in commit.py. While a run is open, `overlay` shows its own files to its own reads.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

FOLDER = ".staging"
ID_FILE = ".lake-id"
SUFFIX = ".new"
BLOCK = 1 << 20


class LakeBusy(Exception):
    """Another process is writing to this lake."""


@dataclass(frozen=True)
class Move:
    """One file of the lake that a run replaces, or removes."""

    path: str
    gone: bool = False


@dataclass
class Unit:
    """What one run has written and which markets it asked for. All of it becomes part of the lake, or nothing."""

    id: str
    dataset: str
    folder: Path
    files: dict[str, Path | None] = field(default_factory=dict)            # path in the lake -> the staged file, None = removed
    before: dict[str, tuple | None] = field(default_factory=dict)          # path in the lake -> the live file when this run first replaced it
    collected: set[tuple[str, str | None]] = field(default_factory=set)    # (table, market)

    def staged_path(self, path: str) -> Path:
        return self.folder / "new" / (path + SUFFIX)


# ------------------------------------------------------------------------------------ the open run of this process
_OPEN: Unit | None = None


def current() -> Unit | None:
    return _OPEN


def set_current(unit: Unit | None) -> None:
    global _OPEN
    _OPEN = unit


def overlay(root: Path, directory: str) -> dict[str, Path]:
    """Every Parquet file below `directory`: path in the lake -> the file to read, with the open run's files in place of the live ones. In path order."""
    found = {p.relative_to(root).as_posix(): p for p in (root / directory).rglob("*.parquet")}
    if _OPEN:
        for path, file in _OPEN.files.items():
            if path.startswith(directory + "/"):
                found.pop(path, None)
                if file:
                    found[path] = file
    return dict(sorted(found.items()))


# ------------------------------------------------------------------------------------------------------- file helpers
def signature(path: Path) -> tuple[int, int, int] | None:
    try:
        st = path.stat()
    except FileNotFoundError:
        return None
    return st.st_size, st.st_mtime_ns, st.st_ino


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(BLOCK):
            h.update(block)
    return h.hexdigest()


def same_data(a: Path, b: Path) -> bool:
    """Do two Parquet files hold the same rows? Another compression, or another version of the writer, is no difference."""
    if a.stat().st_size == b.stat().st_size and sha256(a) == sha256(b):
        return True
    import polars as pl

    x, y = pl.read_parquet(a, hive_partitioning=False), pl.read_parquet(b, hive_partitioning=False)
    return x.schema == y.schema and x.equals(y)


def _sync(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


# ------------------------------------------------------------------------------------------------------------ the lake
class LakeFiles:
    """The files port of commit.Session, on a real lake."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.folder = self.root / FOLDER

    @property
    def read_only(self) -> bool:
        return not os.access(self.root, os.W_OK)

    @contextmanager
    def lock(self, wait: float = 0) -> Iterator[None]:
        """Be the one writer. Raises LakeBusy when another process is, still after `wait` seconds."""
        import fcntl

        self.folder.mkdir(parents=True, exist_ok=True)
        until = time.monotonic() + wait
        with open(self.folder / "lock", "ab") as f:
            while True:
                try:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= until:
                        raise LakeBusy("another dth process is writing to this lake (dth update --status)") from None
                    time.sleep(0.05)
            yield                                                          # closing the file frees the lock

    def identity(self) -> str:
        """The id of this lake, in the lake: it stays the same when the folder is moved, or mounted somewhere else in a container."""
        file = self.root / ID_FILE
        for _ in range(2):
            try:
                return str(uuid.UUID(file.read_text().strip()))
            except (FileNotFoundError, ValueError):
                pass
            if self.read_only:
                break
            tmp = file.with_name(f"{ID_FILE}.{uuid.uuid4().hex}")
            tmp.write_text(str(uuid.uuid4()) + "\n")
            try:
                if file.exists():                                          # it holds no id
                    tmp.replace(file)
                else:
                    os.link(tmp, file)                                     # the first one wins
            except FileExistsError:
                pass
            finally:
                tmp.unlink(missing_ok=True)
        return str(uuid.uuid5(uuid.NAMESPACE_URL, self.root.resolve().as_uri()))

    # --- one run
    def open(self, dataset: str) -> Unit:
        run = uuid.uuid4().hex
        unit = Unit(run, dataset, self.folder / run)
        unit.folder.mkdir(parents=True)
        return unit

    def moves(self, unit: Unit) -> list[Move]:
        """What the run really changes. Staged files that hold the same data as the live ones are dropped."""
        out = []
        for path, staged in sorted(unit.files.items()):
            live = self.root / path
            if signature(live) != unit.before[path]:
                raise RuntimeError(f"{path} was changed by another program during this update: nothing was written")
            if staged is None:
                if live.exists():
                    out.append(Move(path, gone=True))
            elif live.exists() and same_data(staged, live):
                staged.unlink()
                del unit.files[path]
            else:
                out.append(Move(path))
        return out

    def write_journal(self, run: str, moves: list[Move]) -> None:
        """After this, and the commit in the register, the moves survive a crash."""
        folder = self.folder / run
        for m in moves:
            if not m.gone:
                _sync(folder / "new" / (m.path + SUFFIX))
        tmp = folder / "journal.tmp"
        with open(tmp, "w") as f:
            json.dump([{"path": m.path, "gone": m.gone} for m in moves], f)
            f.flush()
            os.fsync(f.fileno())
        tmp.replace(folder / "journal.json")
        for d in {folder, self.folder, *(p for m in moves if not m.gone for p in (folder / "new" / m.path).parents if folder in p.parents)}:
            _sync(d)

    def move(self, run: str, m: Move) -> None:
        """Make one file part of the lake. Doing it again changes nothing."""
        live = self.root / m.path
        if m.gone:
            live.unlink(missing_ok=True)
            if live.parent.is_dir() and not any(live.parent.iterdir()):
                live.parent.rmdir()
            return
        live.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.replace(self.folder / run / "new" / (m.path + SUFFIX), live)
        except FileNotFoundError:
            if not live.exists():
                raise RuntimeError(f"{m.path} is neither staged nor in the lake") from None
            return                                                         # moved before a crash
        _sync(live.parent)

    def close(self, run: str) -> None:
        """Forget the run. The journal goes first: without it the rest means nothing."""
        (self.folder / run / "journal.json").unlink(missing_ok=True)
        shutil.rmtree(self.folder / run, ignore_errors=True)

    # --- runs that were left behind
    def left(self) -> list[str]:
        return sorted(p.name for p in self.folder.iterdir() if p.is_dir()) if self.folder.is_dir() else []

    def journal(self, run: str) -> list[Move] | None:
        try:
            return [Move(m["path"], m["gone"]) for m in json.loads((self.folder / run / "journal.json").read_text())]
        except FileNotFoundError:
            return None

    def begun(self, run: str, moves: list[Move]) -> bool:
        """Has a staged file of the journal left already? Only a committed run moves files."""
        return any(not m.gone and not (self.folder / run / "new" / (m.path + SUFFIX)).exists() for m in moves)
