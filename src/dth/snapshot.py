"""A versioned snapshot of the data lake that travels with the repository.

    dth snapshot            pack ~/.lazyquant/dth/data into snapshot/ (gzip, chunks < 90 MB, MANIFEST.json with checksums)
    dth restore [--force]   unpack snapshot/ into ~/.lazyquant/dth/data (what `make install` does when the lake is empty)

The lake itself stays plain Parquet in the cache. Only the snapshot is chunked, because git hosts reject files over 100 MB.
Each Parquet file is compressed on its own and deterministically (fixed gzip header), so an update that changes some partitions
changes only their chunks: git stores the unchanged ones once.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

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
    from .user_sources import tables

    own = {(DATA_DIR / s.dir_name) for s in tables.specs().values()} | {DATA_DIR / tables.FOLDER}
    files = sorted(f for f in DATA_DIR.rglob("*.parquet") if not own & set(f.parents))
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


def restore(force: bool = False, log=print, rebuild_stats: bool = True) -> int:
    """Unpack snapshot/ into the data directory, verifying every chunk and every restored file. Returns the number of files written."""
    m = _manifest()
    if not m:
        raise SystemExit(f"no snapshot in {SNAP_DIR} (run `dth update` to download the data instead)")
    if any(DATA_DIR.rglob("*.parquet")) and not force:
        raise SystemExit(f"{DATA_DIR} already has data; use `dth restore --force` to overwrite it with the snapshot of {m['created_at']}")
    from . import commit

    taken = datetime.fromisoformat(m["created_at"]).timestamp()
    written = 0
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with commit.session() as s:
        try:
            for n, (rel, meta) in enumerate(sorted(m["files"].items()), 1):
                base = (SNAP_DIR / rel).parent
                chain = _ChainReader([base / p["name"] for p in meta["parts"]], [p["sha256"] for p in meta["parts"]])
                dest = DATA_DIR / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                tmp = dest.with_name(dest.name + ".restoring")
                h = hashlib.sha256()
                try:
                    with gzip.GzipFile(fileobj=io.BufferedReader(chain, IO_BLOCK), mode="rb") as gz, open(tmp, "wb") as out:
                        while block := gz.read(IO_BLOCK):
                            h.update(block)
                            out.write(block)
                    if h.hexdigest() != meta["sha256"]:
                        raise ValueError(f"{rel}: restored content does not match the manifest")
                    os.utime(tmp, (taken, taken))                  # the register then says when this data was collected
                    os.replace(tmp, dest)
                finally:
                    tmp.unlink(missing_ok=True)
                written += 1
                if n % 50 == 0 or n == len(m["files"]):
                    log(f"  restored {n}/{len(m['files'])} files")
        finally:
            s.rebuild()                                    # also after a chunk that is damaged: the register follows the lake
    if rebuild_stats:
        from . import catalog

        catalog.build_stats()
    log(f"restored the snapshot of {m['created_at']} (data up to {m.get('last_data_date')}) into {DATA_DIR}; `dth update` brings it to today")
    return written
