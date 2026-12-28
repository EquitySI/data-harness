"""`dth dates`: up to which day each table and market is covered, and whether its data changed. And what `dth doctor` says about the register.

`--json` answers a list of {"table", "market", "data_to", "collected_at", "version", "rows", "source"}. Another program reads it: do not rename, drop or
reuse a field. Both commands run in the caller's own process, never in the daemon, so the address of a database is not sent anywhere.
"""

from __future__ import annotations

import json
import sys
import time
from contextlib import nullcontext

from . import commit, staging, store
from .database import DatabaseError, settings
from .register import SqlRegister
from .versions import Entry

BUILD_WAIT = 120                  # seconds: another process makes the register of an older lake
FINISH_WAIT = 10                  # another process has committed and moves its last files
Key = tuple[str, str | None]


class Unsettled(DatabaseError):
    """The register is ahead of the lake and this process cannot help it."""


def _files() -> staging.LakeFiles:
    return staging.LakeFiles(store.DATA_DIR)


def _open() -> tuple[SqlRegister, str]:
    """The register and the id of this lake. A lake without entries gets them from its files; what a killed update left behind is settled."""
    files, register = _files(), SqlRegister.open()
    lake = files.identity()
    until, ready = time.monotonic() + BUILD_WAIT, False
    while True:
        known = register.knows(lake) and (ready or not commit.renamed(register, lake))
        if known and not files.left() and not register.running(lake):
            return register, lake
        if files.read_only:
            if not known:
                commit.Session(lake, files, register, commit.LakeData(), commit.utc_now).rebuild()
            return register, lake
        try:
            with commit.session():
                ready = True
        except staging.LakeBusy:                          # that process does the same
            if known:
                return register, lake
            if time.monotonic() > until:
                raise
            time.sleep(0.1)


def entries() -> dict[Key, Entry]:
    """What the register says, once every file it speaks of is in the lake."""
    register, lake = _open()
    files, until = _files(), time.monotonic() + FINISH_WAIT
    while True:
        out = register.entries(lake)
        if not any(files.journal(run) is not None and register.state(run) == commit.DONE for run in files.left()):
            return out
        if files.read_only or time.monotonic() > until:
            raise Unsettled("an update is not complete in the lake: run `dth dates` where the lake can be written")
        try:
            with commit.session():
                pass
        except staging.LakeBusy:
            time.sleep(0.05)


def answer(tables: list[str] | None = None, market: str | None = None) -> list[dict]:
    settings()                                            # a wrong variable is an error, also without a lake
    if not store.DATA_DIR.is_dir():
        return []
    specs = store.all_specs()
    out = []
    for (table, m), e in sorted(entries().items(), key=lambda x: (x[0][0], x[0][1] or "")):
        if (tables and table not in tables) or (market and m != market):
            continue
        out.append({"table": table, "market": m, "data_to": e.content.data_to.isoformat() if e.content.data_to else None,
                    "collected_at": e.collected_at.strftime("%Y-%m-%dT%H:%M:%SZ"), "version": e.version, "rows": e.content.rows,
                    "source": ",".join(specs[table].sources) if table in specs else ""})
    return out


def rebuild() -> int:
    """Make the register of this lake again from its files. -> how many tables and markets it has."""
    with commit.session() as s:
        s.rebuild()
        return len(s.register.entries(s.lake))


def differences(register: SqlRegister, lake: str) -> list[str]:
    """Files of the lake that are not as the register knows them. Only a file with another size or time is read."""
    then = register.files(lake)
    now = {p.relative_to(store.DATA_DIR).as_posix(): p for p in store.DATA_DIR.rglob("*.parquet")}
    out = sorted(then.keys() ^ now.keys())
    for path in then.keys() & now.keys():
        size, written, digest = then[path]
        if staging.signature(now[path])[:2] != (size, written) and staging.sha256(now[path]) != digest:
            out.append(path)
    return sorted(out)


def _some(paths: list[str]) -> str:
    return ", ".join(paths[:3]) + (f" and {len(paths) - 3} more" if len(paths) > 3 else "")


def report() -> tuple[list[str], bool]:
    """The lines of `dth doctor` about the database and the register, and whether all is well. Makes and changes nothing."""
    try:
        chosen = settings()
        register = SqlRegister.look(chosen)
        lines = [f"database  : {chosen.label}" + ("" if register else "  (made when it is first needed)")] + [f"            {n}" for n in chosen.notes]
        if not register or not store.DATA_DIR.is_dir():
            return lines, True
        files = _files()
        lake = files.identity() if (store.DATA_DIR / staging.ID_FILE).exists() or files.read_only else ""
        if not register.knows(lake):
            return [*lines, "register  : this lake is not in it yet: `dth dates` or the next update adds it"], True
        found = register.entries(lake)
        last = max((e.collected_at for e in found.values()), default=None)
        lines.append(f"register  : {len({t for t, _ in found})} tables, {len(found)} entries" + (f", last collected {last:%Y-%m-%d %H:%M} UTC" if last else ""))
        failed = [r for r in register.last_runs(lake, 5) if r["state"] == "failed"]
        lines += [f"            update of {r['dataset']} at {r['started_at']:%Y-%m-%d %H:%M} UTC failed: {r['reason']}" for r in failed[:3]]
        try:
            with files.lock() if not files.read_only else nullcontext():
                left, wrong = files.left() or register.running(lake), differences(register, lake)
        except staging.LakeBusy:
            return [*lines, "            an update is running: not compared with the lake"], True
        if left:
            lines.append("            an update was stopped before it was complete: `dth dates` or the next update settles it")
        if wrong:
            lines.append(f"            DIFFERS from the lake in {len(wrong)} file(s): {_some(wrong)} -> dth dates --rebuild")
        return lines, not (left or wrong)
    except DatabaseError as e:
        return [f"database  : {e}"], False


def cli(args) -> int:
    unknown = [t for t in args.tables if t not in store.all_specs()]
    if unknown:
        print(f"dth dates: unknown table '{unknown[0]}'. Try: dth list", file=sys.stderr)
        return 2
    if args.rebuild:
        n = rebuild() if store.DATA_DIR.is_dir() else 0
        print(f"register made again from the lake: {n} entries", file=sys.stderr)
    rows = answer(args.tables, args.market)
    if store.DATA_DIR.is_dir() and not args.rebuild:
        wrong = differences(*_open())
        if wrong:
            print(f"dth dates: the lake was changed by something else ({_some(wrong)}): dth dates --rebuild", file=sys.stderr)
    from .user_sources.tables import notes

    for note in notes() if not args.tables else [n for t in args.tables for n in notes(t)]:
        print(f"dth dates: {note}", file=sys.stderr)
    if args.json:
        print(json.dumps(rows))
        return 0
    if not rows:
        print("no data (dth doctor)")
        return 0
    print(f"{'table':<26} {'market':<8} {'data to':<11} {'collected (UTC)':<21} {'version':>7} {'rows':>12}  source")
    for r in rows:
        print(f"{r['table']:<26} {r['market'] or '-':<8} {r['data_to'] or '-':<11} {r['collected_at']:<21} {r['version']:>7} {r['rows']:>12,}  {r['source']}")
    return 0
