"""`dth update`: download the latest data, with a plan, progress, status and cancel. One implementation behind the CLI, the terminal UI and the web dashboard.

    dth update                              everything (incremental; new data is merged, existing partitions are replaced where the source has newer values)
    dth update commodities macro            domain groups and / or tables: dth update future_ohlcv_1d equity_ohlcv_1d
    dth update --domain commodities         one domain group (alias --skill commodities; the groups of skills/dth/references/domains/)
    dth update --only us,jp --full          restrict to markets / sources; re-download the full history
    dth update --plan | --list              what would run (with estimated times; --dry-run is the same) | every dataset with its last data date
    dth update --detach                     start in the background and return at once;  --status / --follow / --cancel then show, attach to or stop it
    dth update --json                       newline-delimited JSON progress for scripts

Only one update runs at a time (cache/jobs/update.lock). Progress, percent and ETA: see progress.py.
"""

from __future__ import annotations

import json
import re
import signal
import subprocess
import sys
import time
from datetime import date

from . import gaps, progress
from .database import DatabaseError
from .paths import ROOT
from .staging import LakeBusy

KILL_WAIT = 10                    # seconds a killed update may take to be gone
NAME = re.compile(r"^[A-Za-z0-9_.\-]+$")


class Busy(Exception):
    """Another update is already running: .job is its state."""

    def __init__(self, job: dict):
        super().__init__(f"an update is already running (job {job.get('id')}, {job.get('percent', 0)}%)")
        self.job = job


# ---------------------------------------------------------------------------------------------------- what can be updated
def _split(v) -> list[str]:
    if not v:
        return []
    items = v.split(",") if isinstance(v, str) else list(v)
    return [str(i).strip() for i in items if str(i).strip()]


def known_names() -> dict[str, list[str]]:
    from .refresh import ALIASES, SNAPSHOT_ONLY, jobs
    from .skills import DATA_SKILLS

    return {"jobs": list(jobs()), "tables": sorted(set(ALIASES) | set(SNAPSHOT_ONLY)), "skills": list(DATA_SKILLS)}


def normalize(params: dict | None) -> dict:
    """Validate request parameters -> {"datasets": [...], "skill": str | None, "only": [...], "full": bool}. Raises ValueError with a message for the user."""
    p = params or {}
    names = known_names()
    skill = p.get("skill") or None
    if skill and skill not in names["skills"]:
        raise ValueError(f"unknown data skill / domain group '{skill}'. Domain groups: {', '.join(names['skills'])}")
    datasets = _split(p.get("datasets"))
    from .user_sources.tables import clashes

    for c in clashes().values():
        if c.name in datasets:
            raise ValueError(c.note)
    valid = set(names["jobs"]) | set(names["tables"]) | set(names["skills"])
    for d in datasets:
        if d not in valid:
            raise ValueError(f"unknown dataset '{d}'. Use `dth update --list` (jobs: {', '.join(names['jobs'])}; domain groups: {', '.join(names['skills'])})")
    only = _split(p.get("only"))
    bad = [o for o in only if not NAME.match(o)]
    if bad:
        raise ValueError(f"--only takes market codes or source ids (letters, digits, _ . -); got {bad[0]!r}")
    return {"datasets": datasets, "skill": skill, "only": only, "full": bool(p.get("full"))}


def resolve(p: dict) -> list[str]:
    """The refresh jobs a normalized request runs, in execution order."""
    from .refresh import resolve_jobs
    from .skills import DATA_SKILLS, update_tables
    from .user_sources.tables import updated_with

    tables: list[str] = []
    if p.get("skill"):
        tables += update_tables(p["skill"]) + updated_with(p["skill"])
    for d in p.get("datasets", []):
        tables += update_tables(d) + updated_with(d) if d in DATA_SKILLS else [d]
    return resolve_jobs(tables, all_=not tables)


def datasets() -> list[dict]:
    """Every refresh job with what it feeds, its last data date and its expected duration (for `dth update --list`, the dashboard and the TUI)."""
    from . import catalog, store
    from .refresh import ALIASES, jobs

    st = catalog.stats().get("tables", {})
    out = []
    for j in jobs():
        feeds = list(dict.fromkeys([j] + [t for t, js in ALIASES.items() if j in js]))
        try:
            spec = store.spec_of(j)
            title, domain, skills = spec.title, spec.domain, spec.skills
        except Exception:
            title, domain, skills = j, "", []
        parts = (st.get(j) or {}).get("partitions", {})
        last = max((str(p["max"])[:10] for p in parts.values() if p.get("max")), default=None)
        age = None
        if last:
            try:
                age = (date.today() - date.fromisoformat(last)).days
            except ValueError:
                pass
        out.append({"name": j, "title": title, "domain": domain, "skills": skills, "feeds": feeds, "last": last, "age_days": age,
                    "expected_seconds": round(progress.expected_seconds(j)), "expected_full_seconds": round(progress.expected_seconds(j, True))})
    return out


def plan(params: dict | None) -> dict:
    p = normalize(params)
    jobs = resolve(p)
    by = {d["name"]: d for d in datasets()}
    rows = [{"name": j, "title": by[j]["title"], "expected_seconds": round(progress.expected_seconds(j, p["full"])), "last": by[j]["last"]} for j in jobs]
    return {"params": p, "jobs": rows, "expected_seconds": sum(r["expected_seconds"] for r in rows) + progress.STATS_SECONDS, "running": progress.running()}


# ---------------------------------------------------------------------------------------------------- run in this process
def run(params: dict | None, *, job_id: str | None = None, sink=None, echo: bool = True, handle_signals: bool = True) -> dict:
    """Run an update here and now. -> the final state (see progress.Tracker.snapshot). Raises Busy if another update holds the lock."""
    p = normalize(params)
    jobs = resolve(p)
    job_id = job_id or progress.new_id()
    held = progress.acquire(job_id)
    if held:
        raise Busy(held)
    tr = progress.Tracker(job_id, p, jobs, sink=sink, echo=echo)
    progress.begin(tr)
    old = {}
    if handle_signals:
        def cancel(signum, frame):
            raise progress.Cancelled()

        for sig in (signal.SIGTERM, signal.SIGHUP):
            old[sig] = signal.signal(sig, cancel)
    from .refresh import run_jobs

    try:
        run_jobs(jobs, only=p["only"] or None, full=p["full"])
        tr.finish("done")
    except (progress.Cancelled, KeyboardInterrupt):
        tr.finish("cancelled", "cancelled")
    except BaseException as e:  # noqa: BLE001 - recorded in the job file, then re-raised
        tr.finish("failed", f"{type(e).__name__}: {e}")
        raise
    finally:
        progress.end()
        progress.release()
        for sig, h in old.items():
            signal.signal(sig, h)
    return tr.snapshot()


# ---------------------------------------------------------------------------------------------------- run in the background
def _cli_args(p: dict) -> list[str]:
    a = list(p["datasets"])
    if p["skill"]:
        a += ["--skill", p["skill"]]
    if p["only"]:
        a += ["--only", ",".join(p["only"])]
    if p["full"]:
        a.append("--full")
    return a


def start(params: dict | None) -> dict:
    """Start an update in a separate process and return at once: {"started": bool, "job": state}. If one is running, that one is returned."""
    p = normalize(params)
    jobs = resolve(p)
    held = progress.running()
    if held:
        return {"started": False, "job": held}
    job_id = progress.new_id()
    progress.JOBS_DIR.mkdir(parents=True, exist_ok=True)
    log = open(progress.JOBS_DIR / f"{job_id}.log", "ab")
    code = "import sys; from dth.cli import main; sys.exit(main(sys.argv[1:]))"
    proc = subprocess.Popen([sys.executable, "-c", code, "update", *_cli_args(p), "--job-id", job_id], cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                            start_new_session=True)
    log.close()
    state = {"id": job_id, "state": "queued", "params": p, "created_at": progress.now_iso(), "pid": proc.pid, "percent": 0.0, "job": None, "job_index": 0, "jobs_total": len(jobs),
             "jobs": [{"name": j, "status": "pending", "seconds": 0, "expected": round(progress.expected_seconds(j, p["full"]))} for j in jobs], "sub": None,
             "message": "starting", "tail": [], "elapsed": 0, "eta_seconds": None, "error": None, "failed_jobs": [], "partial_jobs": []}
    tmp = progress.JOBS_DIR / f"{job_id}.tmp"
    path = progress.JOBS_DIR / f"{job_id}.json"
    if not path.exists():                      # the child may already have written its own, newer state
        tmp.write_text(json.dumps(state))
        tmp.replace(path)
    return {"started": True, "job": progress.read(job_id) or state}


def status(job_id: str | None = None) -> dict | None:
    return progress.read(job_id) if job_id else (progress.running() or progress.latest())


def cancel(job_id: str | None = None, force: bool = False) -> dict:
    """Ask the running update to stop (SIGTERM; `force` = SIGKILL). Stopping is safe: finished datasets stay updated, the running one stays as it was."""
    import os

    job = progress.read(job_id) if job_id else progress.running()
    if not job or job.get("state") not in ("running", "queued"):
        return {"cancelled": False, "job": job, "message": "no update is running"}
    try:
        os.kill(int(job["pid"]), signal.SIGKILL if force else signal.SIGTERM)
    except (ProcessLookupError, TypeError, ValueError):
        pass
    if force:
        _settle()
        path = progress.JOBS_DIR / f"{job['id']}.json"
        job.update(state="cancelled", error="killed", finished_at=progress.now_iso())
        path.write_text(json.dumps(job))
        progress.free(job["pid"])
    return {"cancelled": True, "job": progress.read(job["id"]) or job, "message": "stopping" if not force else "killed"}


def _settle() -> None:
    """Wait until the killed process has let go of the lake, then record its run as failed."""
    from . import commit

    try:
        with commit.session(wait=KILL_WAIT):
            pass
    except (DatabaseError, LakeBusy, OSError):
        pass                    # the next update or `dth dates` does it


# ---------------------------------------------------------------------------------------------------- command line
MARKS = {"done": "✓", "partial": "!", "failed": "✗", "running": "…", "pending": " ", "cancelled": "■"}


def _outcome(job: dict) -> str:
    """What a job says about itself: its rows, or why it failed."""
    if job.get("error"):
        return f"   {job['error']}"
    n, out = job.get("rows"), ""
    if n:
        out = f"   rows: {n['new']:,} new, {n['changed']:,} changed, {n['equal']:,} equal"
    if job.get("removed"):
        out += "   empty rows taken out: " + ", ".join(f"{m} {rows:,}" for m, rows in job["removed"].items())
    return out + "".join(f"\n    missing  {gaps.line(m)}" for m in job.get("missing", []))


def _code(st: dict) -> int:
    """0 only when nothing is missing."""
    if st["state"] == "cancelled":
        return 130
    return 1 if st["state"] == "failed" or st.get("failed_jobs") or st.get("partial_jobs") else 0


class _Console:
    """Renders progress for a terminal ('bar': one redrawn line), plain output ('lines') or machines ('json')."""

    def __init__(self, mode: str):
        self.mode, self.reported, self.drawn = mode, set(), False

    def __call__(self, st: dict) -> None:
        if self.mode == "json":
            print(json.dumps(st), flush=True)
            return
        done_now = [j for j in st["jobs"] if j["status"] in progress.ENDED and j["name"] not in self.reported]
        for j in done_now:
            self.reported.add(j["name"])
            mark = MARKS[j["status"]]
            text = f"{mark} {j['name']:<28} {progress.duration(j['seconds'])}{_outcome(j)}"
            if self.mode == "bar":
                print("\r\033[K" + text, flush=True)
            else:
                print(f"[{st['percent']:5.1f}%] {text}", flush=True)
        if self.mode == "bar" and st["state"] == "running":
            cols = max(60, __import__("shutil").get_terminal_size((100, 20)).columns)
            text = progress.line(st, 24)
            print("\r\033[K" + text[:cols - 1], end="", flush=True)
            self.drawn = True

    def clear(self) -> None:
        if self.mode == "bar" and self.drawn:
            print("\r\033[K", end="", flush=True)


def _print_plan(pl: dict, as_json: bool) -> None:
    if as_json:
        print(json.dumps(pl))
        return
    p = pl["params"]
    scope = ", ".join(p["datasets"] + ([f"domain {p['skill']}"] if p["skill"] else [])) or "everything"
    print(f"update plan: {scope}  ({'full history' if p['full'] else 'incremental'}" + (f"; only {','.join(p['only'])}" if p["only"] else "") + ")")
    for r in pl["jobs"]:
        print(f"  {r['name']:<28} ~{progress.duration(r['expected_seconds']):>7}   last data {r['last'] or '-'}   {r['title']}")
    print(f"  {len(pl['jobs'])} jobs, about {progress.duration(pl['expected_seconds'])} (estimate from earlier runs; the first run uses guesses)")
    if pl["running"]:
        print(f"  note: an update is already running (job {pl['running'].get('id')}); starting another one is refused")


def _print_list(as_json: bool) -> None:
    rows = datasets()
    if as_json:
        print(json.dumps(rows))
        return
    print(f"{'dataset':<28} {'last data':<11} {'age':>5} {'~incr':>7} {'~full':>7}  feeds")
    for r in rows:
        age = "" if r["age_days"] is None else f"{r['age_days']}d"
        print(f"{r['name']:<28} {r['last'] or '-':<11} {age:>5} {progress.duration(r['expected_seconds']):>7} {progress.duration(r['expected_full_seconds']):>7}  {', '.join(r['feeds'])}")
    print("\nUpdate some: dth update <dataset|domain> ... or dth update --domain <group>   Everything: dth update   Domain groups: " + ", ".join(known_names()["skills"]))


def _print_status(st: dict | None, as_json: bool) -> int:
    if as_json:
        print(json.dumps(st))
        return 0
    if not st:
        print("no update has run yet (dth update)")
        return 0
    print(progress.line(st, 30) if st["state"] == "running" else f"{st['state']}  {st['percent']:.0f}%  elapsed {progress.duration(st['elapsed'])}")
    print(f"job {st['id']}  state {st['state']}" + (f"  error: {st['error']}" if st.get("error") else "") + (f"  failed jobs: {', '.join(st['failed_jobs'])}" if st.get("failed_jobs") else "")
          + (f"  not complete: {', '.join(st['partial_jobs'])}" if st.get("partial_jobs") else ""))
    for j in st["jobs"]:
        mark = MARKS.get(j["status"], " ")
        print(f"  {mark} {j['name']:<28} {progress.duration(j['seconds']) if j['status'] in progress.ENDED else ''}{_outcome(j)}")
    return 0


def _follow(job: dict, mode: str) -> int:
    con = _Console(mode)
    try:
        while True:
            st = progress.read(job["id"]) or job
            con(st)
            if st["state"] not in ("running", "queued"):
                break
            time.sleep(0.5)
    except KeyboardInterrupt:
        con.clear()
        print("stopped watching (the update keeps running; dth update --status, --cancel)")
        return 0
    con.clear()
    return _final(st)


def _final(st: dict) -> int:
    failed, partial = st.get("failed_jobs"), st.get("partial_jobs")
    msg = "partial" if st["state"] == "done" and partial else st["state"]
    extra = f" - failed jobs: {', '.join(failed)} (see the log: {progress.JOBS_DIR / (st['id'] + '.log')} or run with -v)" if failed else ""
    if partial:
        extra += f" - not complete: {', '.join(partial)}. What came is stored; the next dth update asks for the rest"
    print(f"update {msg} in {progress.duration(st['elapsed'])} ({st['percent']:.0f}%){extra}" + ("" if st["state"] != "done" or failed or partial else ". Next: dth validate"))
    if partial:
        for m in [m for j in st["jobs"] for m in j.get("missing", [])]:
            print(f"  missing  {gaps.line(m)}")
    return _code(st)


def cli(args) -> int:
    """Handler of `dth update` / `dth refresh` (the argparse namespace is built in cli.py)."""
    as_json = bool(args.json)
    try:
        params = {"datasets": getattr(args, "datasets", None) or getattr(args, "tables", None), "skill": getattr(args, "skill", None), "only": args.only, "full": args.full}
        if args.list:
            _print_list(as_json)
            return 0
        if args.status:
            return _print_status(status(args.job_id), as_json)
        if args.cancel:
            r = cancel(None, force=args.force)
            print(json.dumps(r) if as_json else r["message"] + (f" (job {r['job']['id']})" if r.get("job") else ""))
            return 0 if r["cancelled"] else 1
        if args.follow:
            job = progress.running() or progress.latest()
            if not job:
                print("no update has run yet (dth update)")
                return 0
            return _follow(job, "json" if as_json else "bar" if sys.stdout.isatty() else "lines")
        if args.plan:
            _print_plan(plan(params), as_json)
            return 0
        if args.detach:
            r = start(params)
            if as_json:
                print(json.dumps(r))
            elif r["started"]:
                print(f"update started in the background: job {r['job']['id']}  (dth update --follow | --status | --cancel; log {progress.JOBS_DIR / (r['job']['id'] + '.log')})")
            else:
                print(f"an update is already running (job {r['job']['id']}, {r['job'].get('percent', 0)}%): dth update --follow")
            return 0
        mode = "json" if as_json else "bar" if sys.stdout.isatty() and not args.verbose else "lines"
        con = _Console(mode)
        try:
            st = run(params, job_id=args.job_id, sink=con, echo=mode == "lines")
        except Busy as b:
            if args.job_id:   # started by --detach: leave a trace for whoever is watching that job
                (progress.JOBS_DIR / f"{args.job_id}.json").write_text(json.dumps({"id": args.job_id, "state": "failed", "error": str(b), "pid": None, "percent": 0.0, "jobs": [],
                                                                                    "tail": [], "elapsed": 0, "failed_jobs": [], "partial_jobs": [], "job": None, "job_index": 0, "jobs_total": 0}))
            print(f"{b}. Watch it with: dth update --follow   (stop it: dth update --cancel)", file=sys.stderr)
            return 3
        con.clear()
        if mode != "json":
            return _final(st)
        return _code(st)
    except ValueError as e:
        print(f"dth update: {e}", file=sys.stderr)
        return 2
    except (DatabaseError, LakeBusy) as e:
        print(f"dth update: {e}", file=sys.stderr)
        return 1
