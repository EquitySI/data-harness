"""Chunked, checksummed snapshot of the lake: round trip, determinism, partial updates, corruption."""
import gzip
import hashlib
import os
from datetime import date

import polars as pl
import pytest

from dth import snapshot, store

TABLE = "index_ohlcv_1d"             # a restore writes tables of the catalog only


@pytest.fixture()
def lake(tmp_path, monkeypatch):
    data, snap = tmp_path / "data", tmp_path / "snapshot"
    monkeypatch.setattr(snapshot, "DATA_DIR", data)
    monkeypatch.setattr(store, "DATA_DIR", data)          # else a restore takes the lock of the real lake
    monkeypatch.setattr(snapshot, "SNAP_DIR", snap)
    monkeypatch.setattr(snapshot, "MANIFEST", snap / "MANIFEST.json")
    monkeypatch.setattr(snapshot, "CHUNK_BYTES", 40_000)  # force several chunks from small files
    monkeypatch.setattr("dth.catalog.stats", lambda: {"tables": {"t": {"rows": 3, "partitions": {"a": {"max": "2026-11-06"}}}}})
    for m, n in (("us", 20_000), ("vn", 50)):
        d = data / "prices" / TABLE / f"market={m}"
        d.mkdir(parents=True)
        # incompressible-ish values so the compressed file is bigger than one chunk
        pl.DataFrame({"date": [date(2026, 11, 6)] * n, "x": [int(hashlib.sha256(str(i).encode()).hexdigest()[:12], 16) for i in range(n)]}).write_parquet(d / "part.parquet", compression="uncompressed")
    return data, snap


def tree(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.rglob("*.parquet"))}


def test_round_trip_chunks_and_checksums(lake):
    data, snap = lake
    snapshot.create(log=lambda *_: None)
    parts = sorted(snap.rglob("*.gz.*"))
    assert len(parts) >= 3 and all(p.stat().st_size <= snapshot.CHUNK_BYTES for p in parts)
    before = tree(data)
    for p in data.rglob("*.parquet"):
        p.unlink()
    n = snapshot.restore(log=lambda *_: None, rebuild_stats=False)
    assert n == 2 and tree(data) == before


def test_restore_refuses_to_overwrite_without_force(lake):
    data, _ = lake
    snapshot.create(log=lambda *_: None)
    for p in data.rglob("*.parquet"):
        pl.DataFrame({"date": [date(2026, 12, 1)], "x": [1]}).write_parquet(p)
    with pytest.raises(SystemExit):
        snapshot.restore(log=lambda *_: None, rebuild_stats=False)
    assert snapshot.restore(force=True, log=lambda *_: None, rebuild_stats=False) == 2


def test_unchanged_files_keep_their_chunks_byte_for_byte(lake):
    data, snap = lake
    snapshot.create(log=lambda *_: None)
    first = {p.name + str(p.parent): (p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).hexdigest()) for p in snap.rglob("*.gz.*")}
    # change only the small partition
    d = data / "prices" / TABLE / "market=vn"
    pl.DataFrame({"x": list(range(7))}).write_parquet(d / "part.parquet")
    snapshot.create(log=lambda *_: None)
    second = {p.name + str(p.parent): hashlib.sha256(p.read_bytes()).hexdigest() for p in snap.rglob("*.gz.*")}
    us = [k for k in first if "market=us" in k]
    assert us and all(first[k][1] == second[k] for k in us)           # untouched partition: identical chunks
    assert any(first[k][1] != second[k] for k in first if "market=vn" in k)


def test_compression_is_deterministic(lake):
    data, snap = lake
    snapshot.create(log=lambda *_: None)
    a = {p.name + str(p.parent): p.read_bytes() for p in snap.rglob("*.gz.*")}
    for p in snap.rglob("*.gz.*"):
        p.unlink()
    (snap / "MANIFEST.json").unlink()
    snapshot.create(log=lambda *_: None)
    assert a == {p.name + str(p.parent): p.read_bytes() for p in snap.rglob("*.gz.*")}


def test_corrupt_chunk_is_detected_and_leaves_no_partial_file(lake):
    data, snap = lake
    snapshot.create(log=lambda *_: None)
    victim = sorted(snap.rglob("*.gz.*"))[0]
    raw = bytearray(victim.read_bytes())
    raw[len(raw) // 2] ^= 0xFF
    victim.write_bytes(bytes(raw))
    for p in data.rglob("*.parquet"):
        p.unlink()
    with pytest.raises((ValueError, OSError, EOFError, gzip.BadGzipFile)):
        snapshot.restore(log=lambda *_: None, rebuild_stats=False)
    assert not list(data.rglob("*.restoring"))
    assert os.path.exists(snap / "MANIFEST.json")


def test_info(lake):
    assert snapshot.info() is None
    snapshot.create(log=lambda *_: None)
    i = snapshot.info()
    assert i["files"] == 2 and i["parts"] >= 3 and i["last_data_date"] == "2026-11-06"
