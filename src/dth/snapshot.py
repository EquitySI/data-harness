"""A versioned snapshot of the data lake that travels with the repository.

    dth snapshot            pack ~/.lazyquant/dth/data into snapshot/ (gzip, chunks < 90 MB, MANIFEST.json with checksums)
    dth restore [--force]   unpack snapshot/ into ~/.lazyquant/dth/data (what `make install` does when nothing there would be replaced)

The lake itself stays plain Parquet in the cache. Only the snapshot is chunked, because git hosts reject files over 100 MB.
Each Parquet file is compressed on its own and deterministically (fixed gzip header), so an update that changes some partitions
changes only their chunks: git stores the unchanged ones once.

A restore changes the lake as every other command does, one table at a time through commit.py: stopped at any point, each table is as it was or as in
the snapshot, and the register says so. `choose` holds the rules of what it may write (RST-R1 to RST-R4 in logic.json).
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
import shutil
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from itertools import groupby
from pathlib import Path
from typing import Callable, Iterable

from . import staging
from .paths import DATA_DIR, ROOT

SNAP_DIR = ROOT / "snapshot"
MANIFEST = SNAP_DIR / "MANIFEST.json"
CHUNK_BYTES = 90_000_000          # GitHub rejects files over 100 MiB; stay clearly below
FORMAT = 1
IO_BLOCK = 1 << 20


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(IO_BLOCK):
            h.update(block)
    return h.hexdigest()


class _ChunkWriter(io.RawIOBase):
    """Write-only file object that spreads its bytes over `<base>.000`, `<base>.001` ... each at most CHUNK_BYTES."""

    def __init__(self, base: Path):
        self.base, self.index, self.in_chunk, self.parts = base, 0, 0, []
        self._f = None
        self._h = None

    def writable(self) -> bool:
        return True

    def _open_next(self) -> None:
        self._close_current()
        name = f"{self.base.name}.{self.index:03d}"
        self.base.parent.mkdir(parents=True, exist_ok=True)
        self._f = open(self.base.parent / name, "wb")
        self._h, self.in_chunk, self._name = hashlib.sha256(), 0, name
        self.index += 1

    def _close_current(self) -> None:
        if self._f:
            self._f.close()
            self.parts.append({"name": self._name, "bytes": self.in_chunk, "sha256": self._h.hexdigest()})
            self._f = None

    def write(self, data) -> int:
        view = memoryview(data)
        done = 0
        while done < len(view):
            if self._f is None or self.in_chunk >= CHUNK_BYTES:
                self._open_next()
            take = min(len(view) - done, CHUNK_BYTES - self.in_chunk)
            piece = view[done:done + take]
            self._f.write(piece)
            self._h.update(piece)
            self.in_chunk += take
            done += take
        return done

    def close(self) -> None:
        self._close_current()
        super().close()


class _ChainReader(io.RawIOBase):
    """Read the concatenation of several part files, verifying each part's checksum as it is consumed."""

    def __init__(self, paths: list[Path], sums: list[str]):
        self.paths, self.sums, self.i, self._f, self._h = paths, sums, 0, None, None

    def readable(self) -> bool:
        return True

    def readinto(self, b) -> int:
        while True:
            if self._f is None:
                if self.i >= len(self.paths):
                    return 0
                self._f, self._h = open(self.paths[self.i], "rb"), hashlib.sha256()
            n = self._f.readinto(b)
            if n:
                self._h.update(memoryview(b)[:n])
                return n
            self._f.close()
            if self._h.hexdigest() != self.sums[self.i]:
                raise ValueError(f"checksum mismatch in {self.paths[self.i]} (corrupt or partial download)")
            self._f, self.i = None, self.i + 1


def _manifest() -> dict | None:
    try:
        return json.loads(MANIFEST.read_text())
    except (OSError, ValueError):
        return None


def info() -> dict | None:
    """Summary of the snapshot in this repository, or None if there is none."""
    m = _manifest()
    if not m:
        return None
    parts = sum(len(f["parts"]) for f in m["files"].values())
    return {"created_at": m["created_at"], "files": len(m["files"]), "parts": parts, "bytes": sum(p["bytes"] for f in m["files"].values() for p in f["parts"]),
            "raw_bytes": sum(f["bytes"] for f in m["files"].values()), "rows": m.get("rows"), "last_data_date": m.get("last_data_date")}


def create(log=print) -> dict:
    """Write snapshot/ from the current lake. Files whose content did not change keep their existing chunks. What was added with `dth source add` stays out."""
    from . import store
    from .user_sources import tables

    own = {(DATA_DIR / s.dir_name) for s in tables.specs().values()} | {DATA_DIR / tables.FOLDER}
    shared = {DATA_DIR / p for t in tables.clashes() for p in store.lake_files(t)}                 # a table of dth in the folder of an added one
    files = sorted(f for f in DATA_DIR.rglob("*.parquet") if f in shared or not own & set(f.parents))
    if not files:
        raise SystemExit(f"nothing to snapshot: {DATA_DIR} has no data (run `dth update` first)")
    old = (_manifest() or {}).get("files", {})
    new: dict[str, dict] = {}
    kept = rewritten = 0
    for f in files:
        rel = f.relative_to(DATA_DIR).as_posix()
        sha = _sha256(f)
        prev = old.get(rel)
        base = SNAP_DIR / (rel + ".gz")
        if prev and prev["sha256"] == sha and all((base.parent / p["name"]).exists() for p in prev["parts"]):
            new[rel] = prev
            kept += 1
            continue
        for p in (prev or {}).get("parts", []):
            (base.parent / p["name"]).unlink(missing_ok=True)
        w = _ChunkWriter(base)
        with gzip.GzipFile(filename="", mode="wb", fileobj=w, compresslevel=6, mtime=0) as gz, open(f, "rb") as src:
            shutil.copyfileobj(src, gz, IO_BLOCK)
        w.close()
        new[rel] = {"sha256": sha, "bytes": f.stat().st_size, "parts": w.parts}
        rewritten += 1
        log(f"  {rel}: {f.stat().st_size / 1e6:,.1f} MB -> {sum(p['bytes'] for p in w.parts) / 1e6:,.1f} MB in {len(w.parts)} chunk(s)")
    for rel, prev in old.items():  # files that left the lake
        if rel not in new:
            for p in prev["parts"]:
                (SNAP_DIR / Path(rel).parent / p["name"]).unlink(missing_ok=True)
    for d in sorted((p for p in SNAP_DIR.rglob("*") if p.is_dir()), reverse=True):
        if not any(d.iterdir()):
            d.rmdir()
    from . import catalog

    st = {t: v for t, v in catalog.stats().get("tables", {}).items() if t not in tables.specs()}
    dates = [p["max"] for t in st.values() for p in t.get("partitions", {}).values() if p.get("max") and str(p["max"])[:4] <= str(datetime.now().year)]
    manifest = {"format": FORMAT, "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "chunk_bytes": CHUNK_BYTES,
                "rows": sum(t.get("rows", 0) for t in st.values()), "last_data_date": max(dates)[:10] if dates else None, "files": new}
    SNAP_DIR.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(manifest, indent=0, sort_keys=True))
    i = info()
    log(f"snapshot: {len(new)} files ({kept} unchanged, {rewritten} rewritten), {i['parts']} chunks, {i['bytes'] / 1e6:,.0f} MB (raw {i['raw_bytes'] / 1e6:,.0f} MB) -> {SNAP_DIR}")
    return manifest


# ----------------------------------------------------------------------------------------------------------- restore
@dataclass(frozen=True)
class Plan:
    """What a restore may do with a lake. Paths are those in the lake."""

    write: tuple[str, ...]        # files of the snapshot that the lake does not have, or has with another content
    right: tuple[str, ...]        # files of the snapshot that the lake has already
    other: tuple[str, ...]        # files of dth's tables that are not as in the snapshot: without --force nothing is written
    kept: tuple[str, ...]         # tables that a user added under a name that the snapshot has too: they stay


def _folder(path: str) -> str:
    return "/".join(path.split("/")[:2])


def _table(path: str) -> str:
    return path.split("/")[1]


def choose(snapshot: Iterable[str], lake: set[str], folders: set[str], added: set[str], right: Callable[[str], bool]) -> Plan:
    """`folders`: <domain>/<table> of every table of the catalog. `added`: the tables that a user added. `right`: does the lake's file have the checksum of the snapshot?

    Only files in `folders` count, and never those of a table in `added`: whatever else is in the lake belongs to the user, and nothing can read
    a table of the snapshot that the catalog does not have.
    """
    def ours(path: str) -> bool:
        return _folder(path) in folders and _table(path) not in added

    files = {p for p in snapshot if ours(p)}
    write = {p for p in files if p not in lake or not right(p)}
    return Plan(tuple(sorted(write)), tuple(sorted(files - write)), tuple(sorted(p for p in lake if ours(p) and (p in write or p not in files))),
                tuple(sorted({_table(p) for p in snapshot} & added)))


def plan(manifest: dict) -> Plan:
    """`choose` for the lake as it is now."""
    from .schema import catalog_specs
    from .user_sources import tables

    files = manifest["files"]
    lake = {p.relative_to(DATA_DIR).as_posix() for p in DATA_DIR.rglob("*.parquet")}
    return choose(files, lake, {spec.dir_name for spec in catalog_specs().values()}, set(tables.descriptions()),
                  lambda p: (DATA_DIR / p).stat().st_size == files[p]["bytes"] and _sha256(DATA_DIR / p) == files[p]["sha256"])


def addable() -> int:
    """How many files `dth restore` would add without --force. 0 too when the lake has other data, and when there is no snapshot."""
    m = _manifest()
    if not m or all((DATA_DIR / p).exists() for p in m["files"]):          # a lake that has them all is not read
        return 0
    p = plan(m)
    return 0 if p.other else len(p.write)


def _unpack(path: str, meta: dict, target: Path) -> None:
    """One file of the snapshot, with every chunk and the whole checked."""
    folder = (SNAP_DIR / path).parent
    chain = _ChainReader([folder / p["name"] for p in meta["parts"]], [p["sha256"] for p in meta["parts"]])
    h = hashlib.sha256()
    target.parent.mkdir(parents=True, exist_ok=True)
    with gzip.GzipFile(fileobj=io.BufferedReader(chain, IO_BLOCK), mode="rb") as gz, open(target, "wb") as out:
        while block := gz.read(IO_BLOCK):
            h.update(block)
            out.write(block)
    if h.hexdigest() != meta["sha256"]:
        raise ValueError(f"{path}: restored content does not match the manifest")


class _Files(staging.LakeFiles):
    def moves(self, unit: staging.Unit) -> list[staging.Move]:
        """A damaged file of the lake cannot be compared with the one that repairs it: then it is replaced."""
        broken = {p: f for p, f in unit.files.items() if unit.before[p] and staging.signature(self.root / p) == unit.before[p] and not _readable(self.root / p)}
        for p in broken:
            del unit.files[p]
        out = super().moves(unit)
        unit.files |= broken
        return sorted([*out, *map(staging.Move, broken)], key=lambda m: m.path)


class _Register:
    """The register of a session, told that this data was collected when the snapshot was taken, not now."""

    def __init__(self, real, taken: datetime):
        self.real, self.taken = real, taken

    def __getattr__(self, name: str):
        return getattr(self.real, name)

    def finish(self, lake, run, at, changed, files) -> None:
        self.real.finish(lake, run, at, {k: replace(e, collected_at=self.taken) for k, e in changed.items()}, files)


def _readable(path: Path) -> bool:
    import polars as pl

    try:
        pl.scan_parquet(path, hive_partitioning=False).select(pl.all().null_count()).collect()
        return True
    except (Exception, pl.exceptions.PanicException):                      # a panic of polars is no Exception
        return False


def restore(force: bool = False, log=print, rebuild_stats: bool = True) -> int:
    """Unpack snapshot/ into the lake, one table after the other. Returns the number of files written.

    What the lake has already is not written again, so a restore that was stopped goes on where it was. A table that a user added is never touched.
    """
    m = _manifest()
    if not m:
        raise SystemExit(f"no snapshot in {SNAP_DIR} (run `dth update` to download the data instead)")
    from . import commit, dates

    def allowed() -> Plan:
        p = plan(m)
        if p.other and not force:
            raise SystemExit(f"{DATA_DIR} already has other data than the snapshot of {m['created_at']} ({dates._some(p.other)}): nothing was changed. "
                             "`dth restore --force` replaces it with the snapshot; tables that you added stay")
        return p

    allowed()                                              # before anything is made
    taken = datetime.fromisoformat(m["created_at"])
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with commit.session() as s:
        p = allowed()                                      # again: now no other process writes
        for table in p.kept:
            log(f"  {table}: left as you added it; the snapshot has a table of this name too")
        if p.right:
            log(f"  {len(p.right)} of {len(m['files'])} files are in the lake already")
        s.files, s.register = _Files(s.files.root), _Register(s.register, taken)
        written = 0
        try:
            for table, paths in groupby(p.write, key=_table):
                with commit.unit(table) as unit:
                    for path in paths:
                        unit.before[path] = staging.signature(DATA_DIR / path)
                        _unpack(path, m["files"][path], unit.staged_path(path))
                        os.utime(unit.staged_path(path), (taken.timestamp(),) * 2)       # also for a register that is made again later
                        unit.files[path] = unit.staged_path(path)
                        written += 1
                        if written % 50 == 0 or written == len(p.write):
                            log(f"  unpacked {written}/{len(p.write)} files")
        finally:
            if dates.differences(s.register, s.lake):      # such as files that an earlier version unpacked before it was stopped
                s.rebuild()
    if rebuild_stats:
        from . import catalog

        catalog.build_stats()
    log(f"the snapshot of {m['created_at']} (data up to {m.get('last_data_date')}) is in {DATA_DIR}; `dth update` brings it to today")
    return written
