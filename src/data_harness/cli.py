"""`dh` - command line for agents and humans.

    dh doctor | status              is it installed? where is the data? which skills are installed in which agent?
    dh                              overview: what is in the lake, how fresh, where to go next
    dh overview | markets | watch   headline numbers | coverage by market | latest levels and changes of key series
    dh instruments WORDS [--market M] [--class C]   find tickers (stocks, indices, ETFs, FX, futures, crypto)
    dh macro WORDS [--market M]     find macro series;  dh plot SYMBOL | --series ID   chart in the terminal
    dh list [--domain D]            tables and their coverage
    dh describe TABLE               columns, keys, time semantics, caveats
    dh find WORDS...                search tables, macro series, instruments, sectors
    dh sample TABLE [-n 5] [--market vn] [--symbols A,B]
    dh get TABLE [--market M] [--symbols A,B] [--start D] [--end D] [--filter col=v1,v2] [--limit N] [--out f.csv|f.parquet]
    dh sql "select ..."             DuckDB over every table (views = table ids)
    dh update [DATASET|SKILL ...] [--only us,jp] [--full]   download the latest data with a progress bar (percent, ETA): everything, or some datasets / skills
    dh update --plan | --list | --detach | --follow | --status | --cancel | --json      what would run | datasets | background | watch | state | stop | machine output
    dh refresh ...                  the same command (older name)
    dh validate [TABLE...]          does the data match the catalog?
    dh stats | coverage [--write]   row counts / coverage report
    dh skills generate|list         regenerate skill scripts and references from the catalog
    dh snapshot [--info]            pack the lake into snapshot/ (gzip, chunks < 90 MB, checksums) to commit with the repository
    dh restore [--force]            unpack snapshot/ into the lake (make install does this when the lake is empty)
    dh install [--agent a,b|--detected|--all] [--no-data] [--no-plugin]    skills into every agent harness (+ data: snapshot, else download)
    dh uninstall [--yes] [--keep-data]      remove skills, plugins, data and the command
    dh agents                       supported agent harnesses (detected ones marked)
    dh api ENDPOINT ['{"k":"v"}']   the same data as JSON (what the web dashboard reads);  dh web  = the dashboard (Next.js + the API it calls) on $DH_HOST:$DH_PORT, default 0.0.0.0:9876;  dh web --api = JSON only
    dh tui                          terminal UI: overview, watch, markets, find, macro, catalog, SQL, charts (keyboard and mouse)
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys

import polars as pl


def _show(df: pl.DataFrame, rows: int = 50) -> None:
    with pl.Config(tbl_rows=rows, tbl_cols=40, tbl_width_chars=220, fmt_str_lengths=60):
        print(df)


def _profile(args) -> None:
    from . import api

    if args.column:
        r = api.call("column_dist", {"id": args.table, "column": args.column, "market": args.market})
        if not r["ok"]:
            raise SystemExit(r["error"])
        d = r["data"]
        print(f"{d['column']} ({d['type']}): {d['total']:,} rows, {d['nulls']:,} empty, about {d['distinct']:,} distinct")
        if d["kind"] == "numeric":
            top = max((b["n"] for b in d["bins"]), default=1) or 1
            for b in d["bins"]:
                print(f"{b['lo']:>16,.4g} .. {b['hi']:<16,.4g} {'#' * round(b['n'] / top * 40):<40} {b['n']:,}")
            print(f"(1st-99th percentile; {(d.get('below') or 0) + (d.get('above') or 0):,} values outside)")
        else:
            top = max((v["n"] for v in d["values"]), default=1) or 1
            for v in d["values"]:
                print(f"{v['value'][:40]:<40} {'#' * round(v['n'] / top * 40):<40} {v['n']:,}")
        return
    r = api.call("table_stats", {"id": args.table, "market": args.market})
    if not r["ok"]:
        raise SystemExit(r["error"])
    d = r["data"]
    print(f"{d['id']}: {d['rows']:,} rows" + (f" in market {d['market']}" if d["market"] else ""))
    if d["by_year"]:
        print("rows per year: " + "  ".join(f"{y['year']}:{y['rows']:,}" for y in d["by_year"][-8:]))
    import polars as pl

    _show(pl.DataFrame([{k: (round(v, 4) if isinstance(v, float) else v) for k, v in c.items() if k not in ("non_null", "type") or k == "type"} for c in d["columns"]]), 200)


def _get(args) -> None:
    """Rows of a dataset: the same filters, sorting and SQL as the dataset page of `dh web` / `dh tui`."""
    import sys

    from . import api, store

    spec = store.spec_of(args.table)
    where = [api.parse_condition(w) for w in args.where or []]
    for f in args.filter or []:
        k, _, v = f.partition("=")
        where.append({"col": k, "op": "in", "value": v})
    clauses = api.where_clauses(spec, {"market": args.market, "symbols": args.symbols, "start": args.start, "end": args.end, "where": where})
    order = ""
    if args.sort:
        col = args.sort.lstrip("-+ ")
        if col not in spec.names:
            raise SystemExit(f"cannot sort by '{col}': not a column of {args.table}")
        order = f" ORDER BY {api._ident(col)} {'DESC' if args.desc or args.sort.startswith('-') else 'ASC'} NULLS LAST"
    query = f"SELECT * FROM {args.table}{api._where_sql(clauses)}{order}" + (f" LIMIT {args.limit}" if args.limit else "")
    if not args.json:
        print(f"-- {query}", file=sys.stderr)
    df = store.sql(query).select(spec.names)
    if args.json:
        from . import api

        print(api.dumps(api._rows(df)))
    elif args.out:
        if args.out.endswith(".parquet"):
            df.write_parquet(args.out)
        elif args.out.endswith(".json"):
            df.write_json(args.out)
        else:
            df.write_csv(args.out)
        print(f"{df.height:,} rows -> {args.out}")
    else:
        _show(df, args.limit or 30)


def _save_validation(issues, partial: bool) -> None:
    """The dashboard's Quality page reads this file; a partial run (some tables) does not replace a full report."""
    import json
    from datetime import datetime, timezone

    from .paths import HOME

    if partial:
        return
    HOME.mkdir(parents=True, exist_ok=True)
    (HOME / "validate.json").write_text(json.dumps({
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "errors": sum(i.level == "ERROR" for i in issues), "warnings": sum(i.level == "WARN" for i in issues),
        "issues": [{"table": i.table, "level": i.level, "check": i.check, "detail": i.detail} for i in issues]}))


def _data_missing() -> bool:
    from .paths import DATA_DIR

    return not DATA_DIR.exists() or not any(DATA_DIR.rglob("*.parquet"))


def _doctor() -> int:
    from . import install
    from .paths import DATA_DIR, HOME

    from . import snapshot

    install.status()
    snap = snapshot.info()
    if snap:
        print(f"snapshot  : {snap['files']} files in {snap['parts']} chunks, {snap['bytes'] / 1e6:,.0f} MB, taken {snap['created_at'][:10]}, data up to {snap['last_data_date']}")
    if _data_missing():
        print(f"data      : EMPTY ({DATA_DIR}) -> " + ("run `dh restore` (unpacks the snapshot of this repository), then `dh update`" if snap else "run `dh update` (downloads everything, takes a while)"))
        return 1
    from . import catalog

    t = catalog.list_tables()
    print(f"data      : {DATA_DIR}  {t['rows'].sum():,} rows in {t.filter(pl.col('rows') > 0).height}/{t.height} tables, "
          f"{sum(f.stat().st_size for f in DATA_DIR.rglob('*.parquet')) / 1e6:,.0f} MB")
    return 0


def _uninstall(args) -> int:
    from . import install
    from .paths import HOME, ROOT

    print("This removes: skills and plugins from every agent harness, the `dh` command, and the data lake:")
    print(f"  data lake : {HOME}")
    print(f"  repository: {ROOT} (kept - delete the folder yourself if you want it gone)")
    if not args.yes and input("Continue? [y/N] ").strip().lower() != "y":
        print("aborted")
        return 1
    install.uninstall_everywhere(scope="user", plugin=not args.no_plugin)
    if not args.keep_data and HOME.exists():
        shutil.rmtree(HOME)
        print(f"removed {HOME}")
    if shutil.which("uv"):
        subprocess.run(["uv", "tool", "uninstall", "data-harness"], capture_output=True)
    print("uninstalled. (If `dh` is still on PATH, remove ~/.local/bin/dh.)")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="dh", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("doctor"); sub.add_parser("status"); sub.add_parser("agents")
    sub.add_parser("overview")
    a = sub.add_parser("markets"); a.add_argument("query", nargs="?"); a.add_argument("--limit", type=int, default=60)
    sub.add_parser("watch")
    a = sub.add_parser("instruments"); a.add_argument("words", nargs="+"); a.add_argument("--market"); a.add_argument("--class", dest="asset_class")
    a.add_argument("--limit", type=int, default=30)
    a = sub.add_parser("macro"); a.add_argument("words", nargs="*"); a.add_argument("--market"); a.add_argument("--topic"); a.add_argument("--limit", type=int, default=40)
    a = sub.add_parser("plot"); a.add_argument("symbol", nargs="?"); a.add_argument("--series"); a.add_argument("--table"); a.add_argument("--market")
    a.add_argument("--column"); a.add_argument("--start", help="YYYY-MM-DD, default full history"); a.add_argument("--height", type=int, default=12)
    a = sub.add_parser("api"); a.add_argument("endpoint"); a.add_argument("params", nargs="?", default="{}", help="JSON object")
    a = sub.add_parser("web"); a.add_argument("--host", help="default: $DH_HOST or 0.0.0.0"); a.add_argument("--port", type=int, help="default: $DH_PORT or 9876")
    a.add_argument("--api", action="store_true", help="only the JSON API (127.0.0.1:8787)"); a.add_argument("--dev", action="store_true", help="Next.js dev server (hot reload)")
    a = sub.add_parser("tui")
    a = sub.add_parser("list"); a.add_argument("--domain")
    a = sub.add_parser("describe"); a.add_argument("table")
    a = sub.add_parser("find"); a.add_argument("words", nargs="+"); a.add_argument("--limit", type=int, default=25)
    a = sub.add_parser("sample"); a.add_argument("table"); a.add_argument("-n", type=int, default=5)
    a.add_argument("--market"); a.add_argument("--symbols"); a.add_argument("--start"); a.add_argument("--end")
    a = sub.add_parser("get"); a.add_argument("table"); a.add_argument("--market"); a.add_argument("--symbols"); a.add_argument("--start")
    a.add_argument("--end"); a.add_argument("--filter", action="append", help="col=v1,v2 (repeatable)"); a.add_argument("--limit", type=int)
    a.add_argument("--where", action="append", help="condition: 'close>=100', 'name~bank', 'sector is null', 'symbol in A,B' (repeatable)")
    a.add_argument("--sort", help="column to sort by (write --sort=-column, or add --desc, for descending)"); a.add_argument("--desc", action="store_true")
    a.add_argument("--out", help=".csv, .parquet or .json"); a.add_argument("--json", action="store_true", help="print JSON instead of a table")
    a = sub.add_parser("profile", help="statistics of a dataset: per column nulls, distinct, min, max, quartiles; distribution of one column")
    a.add_argument("table"); a.add_argument("--market"); a.add_argument("--column", help="show the distribution of this column")
    a = sub.add_parser("sql"); a.add_argument("query")
    a = sub.add_parser("validate"); a.add_argument("tables", nargs="*"); a.add_argument("--strict", action="store_true")
    a = sub.add_parser("ingest-staged", help="normalize and ingest a staged JSONL/CSV/Parquet file through the schema gate")
    a.add_argument("table"); a.add_argument("input_path")
    a.add_argument("--mode", choices=["upsert", "replace"], default="upsert")
    a.add_argument("--raw-unit", help="source scale/unit before normalization (e.g. million, ty_vnd, percent)")
    a.add_argument("--unit-col", action="append", help="per-column raw unit override as col=unit (repeatable)")
    a.add_argument("--tz", help="IANA timezone for naive datetimes (e.g. Asia/Ho_Chi_Minh, America/New_York)")
    a.add_argument("--dayfirst", action="store_true", help="interpret ambiguous dd/mm/yyyy dates as day-first")
    a.add_argument("--dry-run", action="store_true", help="normalize and check without writing")
    a.add_argument("--no-validate", action="store_true", help="skip post-write `dh validate <table>` check")
    sub.add_parser("stats")
    for name, pos in (("update", "datasets"), ("refresh", "tables")):
        a = sub.add_parser(name, help="download the latest data: all, some datasets / skills, with progress")
        a.add_argument(pos, nargs="*", help="dataset (table or job name) or data skill; none = everything")
        a.add_argument("--skill", help="one data skill's tables"); a.add_argument("--all", action="store_true", help="everything (the default without datasets)")
        a.add_argument("--only", help="comma list of markets / sources, e.g. us,jp or worldbank,bis"); a.add_argument("--full", action="store_true", help="re-download the full history")
        a.add_argument("--plan", action="store_true", help="show what would run, with estimated times"); a.add_argument("--list", action="store_true", help="every dataset with its last data date")
        a.add_argument("--detach", action="store_true", help="run in the background and return at once"); a.add_argument("--follow", action="store_true", help="watch the running update")
        a.add_argument("--status", action="store_true", help="state of the running or last update"); a.add_argument("--cancel", action="store_true", help="stop the running update")
        a.add_argument("--force", action="store_true", help="with --cancel: kill instead of asking it to stop"); a.add_argument("--json", action="store_true", help="newline-delimited JSON")
        a.add_argument("-v", "--verbose", action="store_true", help="print every log line instead of a progress bar"); a.add_argument("--job-id", help=argparse.SUPPRESS)
    a = sub.add_parser("coverage"); a.add_argument("--write", action="store_true")
    a = sub.add_parser("skills"); a.add_argument("action", choices=["generate", "list"])
    a = sub.add_parser("install"); a.add_argument("--agent", action="append"); a.add_argument("--detected", action="store_true")
    a.add_argument("--all", action="store_true"); a.add_argument("--scope", choices=["user", "project"], default="user"); a.add_argument("--project-dir", default=".")
    a.add_argument("--no-data", action="store_true", help="skip the data download"); a.add_argument("--no-plugin", action="store_true")
    a.add_argument("--skill", action="append"); a.add_argument("--dry-run", action="store_true")
    a = sub.add_parser("snapshot"); a.add_argument("--info", action="store_true")
    a = sub.add_parser("restore"); a.add_argument("--force", action="store_true")
    a = sub.add_parser("uninstall"); a.add_argument("--yes", action="store_true"); a.add_argument("--keep-data", action="store_true"); a.add_argument("--no-plugin", action="store_true")
    args = p.parse_args(argv)

    from . import catalog, store

    if args.cmd is None:
        from . import explore

        if _data_missing():
            return _doctor()
        explore.overview()
        return 0
    if args.cmd in ("doctor", "status"):
        return _doctor()
    if args.cmd in ("overview", "markets", "watch", "instruments", "macro", "plot"):
        from . import explore

        if _data_missing():
            return _doctor()
        if args.cmd == "overview":
            explore.overview()
        elif args.cmd == "markets":
            explore.markets(args.limit, args.query)
        elif args.cmd == "watch":
            explore.watch()
        elif args.cmd == "instruments":
            explore.instruments(" ".join(args.words), args.market, args.asset_class, args.limit)
        elif args.cmd == "macro":
            explore.macro(" ".join(args.words), args.market, args.topic, args.limit)
        else:
            if not (args.symbol or args.series):
                sys.exit("dh plot SYMBOL   or   dh plot --series SERIES_ID   (find them with dh instruments / dh macro)")
            explore.plot(args.symbol, args.series, args.table, args.market, args.column, args.start, args.height)
        return 0
    if args.cmd == "snapshot":
        from . import snapshot

        if args.info:
            i = snapshot.info()
            print("no snapshot in the repository (make snapshot creates one)" if not i else
                  f"snapshot of {i['created_at']}: {i['files']} files in {i['parts']} chunks, {i['bytes'] / 1e6:,.0f} MB (raw {i['raw_bytes'] / 1e6:,.0f} MB), "
                  f"{(i['rows'] or 0):,} rows, data up to {i['last_data_date']}")
        else:
            snapshot.create()
        return 0
    if args.cmd == "restore":
        from . import snapshot

        snapshot.restore(force=args.force)
        return 0
    if args.cmd == "api":
        import json as _json

        from . import api

        try:
            params = _json.loads(args.params)
        except ValueError:
            sys.exit("params must be a JSON object, e.g. '{\"table\": \"future_ohlcv_1d\"}'")
        res = api.call(args.endpoint, params)
        print(api.dumps(res))
        return 0 if res["ok"] else 1
    if args.cmd == "tui":
        from . import tui

        return tui.run()
    if args.cmd == "web":
        from . import webstack

        return webstack.run(args.host, args.port, dev=args.dev, api_only=args.api)
    if args.cmd == "agents":
        from .install import AGENTS, detected
        for k, ag in AGENTS.items():
            print(f"{k:15} {'detected' if detected(ag) else '        '}  {ag.user}  {ag.label}")
    elif args.cmd == "list":
        _show(catalog.list_tables(args.domain), 200)
    elif args.cmd == "describe":
        print(catalog.describe(args.table))
    elif args.cmd == "find":
        _show(catalog.find(" ".join(args.words), args.limit), args.limit * 3)
    elif args.cmd == "sample":
        syms = args.symbols.split(",") if args.symbols else None
        _show(store.scan(args.table, market=args.market, symbols=syms, start=args.start, end=args.end).head(args.n).collect())
    elif args.cmd == "get":
        _get(args)
    elif args.cmd == "profile":
        _profile(args)
    elif args.cmd == "sql":
        _show(store.sql(args.query), 100)
    elif args.cmd == "validate":
        from .validate import report, validate

        issues = validate(args.tables or None)
        print(report(issues))
        _save_validation(issues, bool(args.tables))
        errs = [i for i in issues if i.level == "ERROR"]
        return 1 if errs or (args.strict and issues) else 0
    elif args.cmd == "ingest-staged":
        from .normalize import ingest_staged

        ucols = {}
        for item in args.unit_col or []:
            k, sep, v = item.partition("=")
            if not sep or not k or not v:
                sys.exit(f"--unit-col must be col=unit, got {item!r}")
            ucols[k.strip()] = v.strip()
        try:
            res = ingest_staged(
                args.table,
                args.input_path,
                mode=args.mode,
                raw_unit=args.raw_unit,
                unit_columns=ucols or None,
                tz=args.tz,
                dayfirst=args.dayfirst,
                validate_after=not args.no_validate,
                dry_run=args.dry_run,
            )
        except Exception as e:
            print(f"ingest-staged failed: {e}", file=sys.stderr)
            return 1
        tag = " (dry-run)" if res["dry_run"] else ""
        print(f"ingest-staged {res['table']}{tag}: {res['rows_in']:,} rows in -> {res['rows_written']:,} rows written across {len(res['partitions'])} partition(s)")
        for w in res["warnings"]:
            print(f"  {w}")
        return 0
    elif args.cmd == "stats":
        catalog.build_stats()
        print("stats written")
    elif args.cmd in ("update", "refresh"):
        from . import updater

        return updater.cli(args)
    elif args.cmd == "coverage":
        md = catalog.coverage_markdown()
        if args.write:
            from .paths import ROOT

            (ROOT / "docs").mkdir(exist_ok=True)
            (ROOT / "docs" / "COVERAGE.md").write_text(md)
            print("docs/COVERAGE.md written")
        else:
            print(md)
    elif args.cmd == "skills":
        from . import skills

        if args.action == "generate":
            print("\n".join(skills.generate()) or "up to date")
        else:
            from .install import skill_names
            print("\n".join(skill_names()))
    elif args.cmd == "install":
        from . import install

        code = install.install(args.agent, all_=args.all, detect=args.detected, scope=args.scope, project_dir=args.project_dir,
                               plugin=not args.no_plugin, only=args.skill, dry=args.dry_run)
        if not args.no_data and not args.dry_run:
            from .paths import CACHE_DIR, DATA_DIR

            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            if _data_missing():
                from . import snapshot

                if snapshot.info():
                    print(f"\ndata: {DATA_DIR} is empty -> restoring the snapshot that ships with this repository")
                    snapshot.restore()
                    print("data: restored. `dh update` brings it to today (incremental, minutes instead of hours).")
                else:
                    print(f"\ndata: {DATA_DIR} is empty and the repository has no snapshot -> downloading everything (hours; resumable: re-run `dh update`; skip with --no-data)")
                    from .refresh import refresh

                    refresh([], all_=True)
            else:
                print(f"\ndata: {DATA_DIR} already populated (`dh update` refreshes it)")
        return code
    elif args.cmd == "uninstall":
        return _uninstall(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
