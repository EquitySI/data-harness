"""Progress of a data update: percent, ETA and a job file that every client (CLI, TUI, web) can watch.

An update is a list of refresh jobs (one per table family, see refresh.JOBS). The percent of a run is

    (weight of the finished jobs + weight of the running job * how far it is) / total weight

where a job's weight is its duration in the previous run (cache/update_timing.json; a built-in guess the first time) and "how far it is" comes from
`sub(done, total)` calls inside the long downloads (Yahoo batches, SEC batches, exchange lists). It is an estimate: jobs without sub-steps jump when they end.

State lives in cache/jobs/<id>.json (written atomically, at most 4 times a second), the run's log in cache/jobs/<id>.log, and only one run at a time holds
cache/jobs/update.lock. Nothing here touches the lake.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .paths import CACHE_DIR

JOBS_DIR = CACHE_DIR / "jobs"
TIMING_FILE = CACHE_DIR / "update_timing.json"
LOCK_FILE = JOBS_DIR / "update.lock"
ENDED = ("done", "partial", "failed")       # partial: the job is done and stored, but a source did not give everything
TAIL_LINES = 60
KEEP_JOBS = 25
STATS_SECONDS = 15            # the final catalog/stats rebuild
FLUSH_EVERY = 0.25
# first-run guesses (seconds, incremental update); learned values replace them after a run
DEFAULT_SECONDS = {"equity_ohlcv_1d": 900, "fundamental_facts": 600, "macro_series": 300, "fundamental_snapshot": 240, "text_posts": 90, "index_ohlcv_1d": 60,
                   "etf_ohlcv_1d": 60, "foreign_flow_1d": 90, "order_flow_1d": 90, "ownership_holders": 60, "capital_events": 60, "crypto_ohlcv_1d": 45,
                   "index_weights": 90, "share_structure": 1500, "classification": 120}
DEFAULT_JOB_SECONDS = 25
MIN_SECONDS = 0.5
SUB_LINE = re.compile(r"^\s*[a-z_]+ (\d+)/(\d+)\s*$")       # vendor loops that only log "dchart 100/400"
now_iso = lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")  # noqa: E731


class Cancelled(BaseException):
    """Raised in the running update when it is cancelled (SIGTERM / Ctrl+C); BaseException so a job's `except Exception` cannot swallow it."""


# ---------------------------------------------------------------------------------------------------- timing
def _timing() -> dict:
    try:
        return json.loads(TIMING_FILE.read_text())
    except (OSError, ValueError):
        return {}


def expected_seconds(job: str, full: bool = False) -> float:
    t = _timing().get(job, {})
    return float(t.get("full" if full else "inc") or (DEFAULT_SECONDS.get(job, DEFAULT_JOB_SECONDS) * (6 if full else 1)))


def _remember(job: str, seconds: float, full: bool) -> None:
    t = _timing()
    slot = t.setdefault(job, {})
    key = "full" if full else "inc"
    seconds = max(seconds, MIN_SECONDS)                   # a zero weight would make the job invisible in the percent
    slot[key] = round(0.5 * slot[key] + 0.5 * seconds, 1) if slot.get(key) else round(seconds, 1)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    TIMING_FILE.write_text(json.dumps(t, indent=0, sort_keys=True))


# ---------------------------------------------------------------------------------------------------- tracker
class Tracker:
    """The state of one run. Thread-safe; `sink(state)` is called whenever the state is written (CLI bar, JSON lines)."""

    def __init__(self, job_id: str, params: dict, jobs: list[str], *, sink=None, echo: bool = True):
        full = bool(params.get("full"))
        self.id, self.params, self.sink, self.echo, self.full = job_id, params, sink, echo, full
        self.names = list(jobs) + ["stats"]
        self.weight = {j: expected_seconds(j, full) for j in jobs} | {"stats": STATS_SECONDS}
        self.status = {j: "pending" for j in self.names}
        self.seconds: dict[str, float] = {}
        self.why: dict[str, str] = {}                     # job -> why it failed
        self.counts: dict[str, dict] = {}                 # job -> new, changed and equal rows, where the job counts them
        self.missing: dict[str, list[dict]] = {}          # job -> what its sources did not give (gaps.Gaps.settle)
        self.removed: dict[str, dict[str, int]] = {}      # job -> market -> empty price rows taken out of the lake
        self.frac = 0.0
        self.frames: list[tuple[float, float]] = []
        self.current: str | None = None
        self.started = time.time()
        self.job_started = self.started
        self.sub_state: dict | None = None
        self.message = ""
        self.tail: list[str] = []
        self.state = "running"
        self.error: str | None = None
        self.finished_at: str | None = None
        self.created_at = now_iso()
        self._last = 0.0
        self._lock = threading.RLock()
        JOBS_DIR.mkdir(parents=True, exist_ok=True)
        self.path = JOBS_DIR / f"{job_id}.json"
        self.flush(force=True)

    # --- percent
    def percent(self) -> float:
        total = sum(self.weight.values()) or 1.0
        done = sum(self.weight[j] for j in self.names if self.status[j] in ENDED)
        part = self.weight.get(self.current, 0.0) * self.frac if self.current else 0.0
        p = 100.0 * (done + part) / total
        return 100.0 if self.state == "done" else min(p, 99.9)

    def eta(self) -> float | None:
        el = time.time() - self.started
        p = self.percent()
        if self.state != "running" or p < 1.0 or el < 3:
            return None
        total = sum(self.weight.values())
        done_w = total * p / 100.0
        speed = el / done_w if done_w else 1.0               # real seconds per weight second so far
        return max(0.0, (total - done_w) * speed)

    def snapshot(self) -> dict:
        with self._lock:
            idx = self.names.index(self.current) + 1 if self.current in self.names else 0
            return {"id": self.id, "state": self.state, "params": self.params, "created_at": self.created_at, "finished_at": self.finished_at, "pid": os.getpid(),
                    "percent": round(self.percent(), 1), "job": self.current, "job_index": idx, "jobs_total": len(self.names) - 1,
                    "jobs": [{"name": j, "status": self.status[j], "seconds": round(self.seconds.get(j, 0.0), 1), "expected": round(self.weight[j]),
                              **({"error": self.why[j]} if j in self.why else {}), **({"rows": self.counts[j]} if j in self.counts else {}),
                              **({"missing": self.missing[j]} if j in self.missing else {}), **({"removed": self.removed[j]} if j in self.removed else {})} for j in self.names if j != "stats"],
                    "sub": self.sub_state, "message": self.message, "tail": self.tail[-TAIL_LINES:], "elapsed": round(time.time() - self.started, 1),
                    "eta_seconds": None if self.eta() is None else round(self.eta()), "error": self.error,
                    "failed_jobs": [j for j in self.names if self.status[j] == "failed"], "partial_jobs": [j for j in self.names if self.status[j] == "partial"]}

    def flush(self, force: bool = False) -> None:
        with self._lock:
            t = time.time()
            if not force and t - self._last < FLUSH_EVERY:
                return
            self._last = t
            snap = self.snapshot()
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(snap))
            tmp.replace(self.path)
        if self.sink:
            self.sink(snap)

    # --- events from the running update
    def job_start(self, name: str) -> None:
        with self._lock:
            self.current, self.frac, self.frames, self.sub_state = name, 0.0, [], None
            self.status[name] = "running"
            self.job_started = time.time()
        self.flush(force=True)

    def job_end(self, name: str, ok: bool, error: str | None = None, *, missing: list[dict] | None = None, removed: dict[str, int] | None = None) -> None:
        with self._lock:
            if error:
                self.why[name] = " ".join(error.split())[:500]
                self.counts.pop(name, None)
            self.seconds[name] = time.time() - self.job_started
            if ok and missing:
                self.missing[name] = missing
            if ok and removed:
                self.removed[name] = removed
            self.status[name] = "failed" if not ok else "partial" if missing else "done"
            if self.status[name] == "done" and name != "stats":
                _remember(name, self.seconds[name], self.full)
            self.current, self.frac, self.frames, self.sub_state = None, 0.0, [], None
        self.flush(force=True)

    def sub(self, done: float, total: float, label: str = "") -> None:
        if not total or total <= 0:
            return
        f = min(1.0, max(0.0, done / total))
        with self._lock:
            self.sub_state = {"done": int(done), "total": int(total), "label": label or (self.sub_state or {}).get("label", "")}
            for lo, hi in reversed(self.frames):
                f = lo + (hi - lo) * f
            self.frac = max(self.frac, min(1.0, f))
        self.flush()

    def note(self, msg: str) -> bool:
        """Record a log line (and learn sub-progress from vendor loops that only log counts). -> True if it should also be echoed to stdout."""
        line = msg.rstrip()
        m = SUB_LINE.match(line)
        if m:
            self.sub(int(m.group(1)), int(m.group(2)))
        with self._lock:
            for part in line.split("\n"):
                if part.strip():
                    self.tail.append(part[:300])
            del self.tail[:-TAIL_LINES * 2]
            if line.strip():
                self.message = line.strip()[:200]
        self.flush()
        return self.echo

    def finish(self, state: str = "done", error: str | None = None) -> None:
        with self._lock:
            self.state, self.error, self.finished_at = state, error, now_iso()
            if self.current and self.status.get(self.current) == "running":
                self.seconds[self.current] = time.time() - self.job_started
                self.status[self.current] = "cancelled" if state == "cancelled" else "failed"
            self.current, self.sub_state = None, None
        self.flush(force=True)
        prune()


# ---------------------------------------------------------------------------------------------------- the active run (module level hooks)
_ACTIVE: Tracker | None = None


def begin(tracker: Tracker) -> None:
    global _ACTIVE
    _ACTIVE = tracker


def end() -> None:
    global _ACTIVE
    _ACTIVE = None


def active() -> Tracker | None:
    return _ACTIVE


def note(msg: str) -> bool:
    """Hook for refresh.log: True means 'print it'."""
    return _ACTIVE.note(msg) if _ACTIVE else True


def sub(done: float, total: float, label: str = "") -> None:
    if _ACTIVE:
        _ACTIVE.sub(done, total, label)


def rows(job: str, new: int, changed: int, equal: int) -> None:
    if _ACTIVE:
        _ACTIVE.counts[job] = {"new": new, "changed": changed, "equal": equal}


@contextmanager
def frame(lo: float, hi: float):
    """Inside, sub(done, total) is mapped into [lo, hi] of the running job (nest to split a stage further)."""
    t = _ACTIVE
    if t:
        with t._lock:
            t.frames.append((lo, hi))
    try:
        yield
    finally:
        if t:
            t.sub(1, 1)  # leaving a frame completes its own share (still on the stack, so it maps to this frame's upper end)
            with t._lock:
                if t.frames:
                    t.frames.pop()


# ---------------------------------------------------------------------------------------------------- job files
def _alive(pid: int | None) -> bool:
    if not pid:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def new_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + f"-{os.getpid() % 10000:04d}"


def read(job_id: str) -> dict | None:
    try:
        d = json.loads((JOBS_DIR / f"{Path(job_id).name}.json").read_text())
    except (OSError, ValueError):
        return None
    if d.get("state") in ("running", "queued") and not _alive(d.get("pid")):
        d["state"], d["error"] = "failed", d.get("error") or "the update process ended without finishing (killed or crashed)"
    return d


def latest() -> dict | None:
    files = sorted(JOBS_DIR.glob("*.json")) if JOBS_DIR.exists() else []
    return read(files[-1].stem) if files else None


def running() -> dict | None:
    """The update that holds the lock now, if any."""
    try:
        holder = json.loads(LOCK_FILE.read_text())
    except (OSError, ValueError):
        return None
    if not _alive(holder.get("pid")):
        return None
    return read(holder.get("job", "")) or {"id": holder.get("job"), "state": "running", "pid": holder.get("pid"), "percent": 0.0}


def acquire(job_id: str) -> dict | None:
    """Take the single-run lock. -> None if taken, else the job that holds it."""
    JOBS_DIR.mkdir(parents=True, exist_ok=True)
    for _ in range(2):
        try:
            fd = os.open(LOCK_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            held = running()
            if held:
                return held
            LOCK_FILE.unlink(missing_ok=True)            # stale lock of a dead process
            continue
        with os.fdopen(fd, "w") as f:
            f.write(json.dumps({"pid": os.getpid(), "job": job_id}))
        return None
    return running() or {"id": "?", "state": "running"}


def release() -> None:
    free(os.getpid())


def free(pid: int) -> None:
    """Take the lock away from this process, and from no other."""
    try:
        if json.loads(LOCK_FILE.read_text()).get("pid") == pid:
            LOCK_FILE.unlink(missing_ok=True)
    except (OSError, ValueError):
        pass


def prune() -> None:
    files = sorted(JOBS_DIR.glob("*.json"))
    for f in files[:-KEEP_JOBS]:
        f.unlink(missing_ok=True)
        f.with_suffix(".log").unlink(missing_ok=True)


# ---------------------------------------------------------------------------------------------------- text rendering (CLI, TUI)
def bar(percent: float, width: int = 30) -> str:
    n = int(round(width * max(0.0, min(100.0, percent)) / 100))
    return "█" * n + "░" * (width - n)


def duration(seconds: float | None) -> str:
    if seconds is None:
        return "?"
    s = int(seconds)
    return f"{s}s" if s < 90 else f"{s // 60}m{s % 60:02d}s" if s < 5400 else f"{s // 3600}h{(s % 3600) // 60:02d}m"


def line(state: dict, width: int = 30) -> str:
    """One status line: bar, percent, current job and its sub-step, ETA."""
    s = state.get("sub")
    part = f"  {s['done']:,}/{s['total']:,}" if s else ""
    if state.get("job") == "stats":
        where = "  finishing: rebuilding the coverage stats"
    else:
        where = f"  {state['job']} ({state['job_index']}/{state['jobs_total']}){part}" if state.get("job") else ""
    eta = f"  ETA {duration(state['eta_seconds'])}" if state.get("eta_seconds") is not None and state["state"] == "running" else ""
    return f"[{bar(state['percent'], width)}] {state['percent']:5.1f}%{where}{eta}  elapsed {duration(state['elapsed'])}"
