"""`dh` - command line for agents and humans.

    dh doctor | status              is it installed? where is the data? which skills are installed in which agent?
    dh list [--domain D]            tables and their coverage
    dh describe TABLE               columns, keys, time semantics, caveats
    dh find WORDS...                search tables, macro series, instruments, sectors
    dh sample TABLE [-n 5] [--market vn] [--symbols A,B]
    dh get TABLE [--market M] [--symbols A,B] [--start D] [--end D] [--filter col=v1,v2] [--limit N] [--out f.csv|f.parquet]
    dh sql "select ..."             DuckDB over every table (views = table ids)
    dh update [--skill S] [--full]  download the latest data (everything, or one data skill's tables); incremental by default
    dh refresh TABLE... [--only ..] [--full]   same, per table
    dh validate [TABLE...]          does the data match the catalog?
    dh stats | coverage [--write]   row counts / coverage report
    dh skills generate|list         regenerate skill scripts and references from the catalog
    dh install [--agent a,b|--detected|--all] [--no-data] [--no-plugin]    skills into every agent harness (+ data bootstrap)
    dh uninstall [--yes] [--keep-data]      remove skills, plugins, data and the command
    dh agents                       supported agent harnesses (detected ones marked)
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


def _get(args) -> None:
    from . import store

    filters = {}
    for f in args.filter or []:
        k, _, v = f.partition("=")
        filters[k] = v.split(",")
    lf = store.scan(args.table, market=args.market.split(",") if args.market else None, symbols=args.symbols.split(",") if args.symbols else None,
                    start=args.start, end=args.end, **filters)
    df = lf.head(args.limit).collect() if args.limit else lf.collect()
    if args.out:
        if args.out.endswith(".parquet"):
            df.write_parquet(args.out)
        elif args.out.endswith(".json"):
            df.write_json(args.out)
        else:
            df.write_csv(args.out)
        print(f"{df.height:,} rows -> {args.out}")
    else:
        _show(df, args.limit or 30)


def _data_missing() -> bool:
    from .paths import DATA_DIR

    return not DATA_DIR.exists() or not any(DATA_DIR.rglob("*.parquet"))


def _doctor() -> int:
    from . import install
    from .paths import DATA_DIR, HOME

    install.status()
    if _data_missing():
        print(f"data      : EMPTY ({DATA_DIR}) -> run `dh update` (downloads everything, takes a while)")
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
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor"); sub.add_parser("status"); sub.add_parser("agents")
    a = sub.add_parser("list"); a.add_argument("--domain")
    a = sub.add_parser("describe"); a.add_argument("table")
    a = sub.add_parser("find"); a.add_argument("words", nargs="+"); a.add_argument("--limit", type=int, default=25)
    a = sub.add_parser("sample"); a.add_argument("table"); a.add_argument("-n", type=int, default=5)
    a.add_argument("--market"); a.add_argument("--symbols"); a.add_argument("--start"); a.add_argument("--end")
    a = sub.add_parser("get"); a.add_argument("table"); a.add_argument("--market"); a.add_argument("--symbols"); a.add_argument("--start")
    a.add_argument("--end"); a.add_argument("--filter", action="append", help="col=v1,v2 (repeatable)"); a.add_argument("--limit", type=int)
    a.add_argument("--out", help=".csv, .parquet or .json")
    a = sub.add_parser("sql"); a.add_argument("query")
    a = sub.add_parser("validate"); a.add_argument("tables", nargs="*"); a.add_argument("--strict", action="store_true")
    sub.add_parser("stats")
    a = sub.add_parser("update"); a.add_argument("--skill"); a.add_argument("--full", action="store_true"); a.add_argument("--only")
    a = sub.add_parser("refresh"); a.add_argument("tables", nargs="*"); a.add_argument("--all", action="store_true")
    a.add_argument("--only", help="comma list of markets/sources to refresh"); a.add_argument("--full", action="store_true")
    a = sub.add_parser("coverage"); a.add_argument("--write", action="store_true")
    a = sub.add_parser("skills"); a.add_argument("action", choices=["generate", "list"])
    a = sub.add_parser("install"); a.add_argument("--agent", action="append"); a.add_argument("--detected", action="store_true")
    a.add_argument("--all", action="store_true"); a.add_argument("--scope", choices=["user", "project"], default="user"); a.add_argument("--project-dir", default=".")
    a.add_argument("--no-data", action="store_true", help="skip the data download"); a.add_argument("--no-plugin", action="store_true")
    a.add_argument("--skill", action="append"); a.add_argument("--dry-run", action="store_true")
    a = sub.add_parser("uninstall"); a.add_argument("--yes", action="store_true"); a.add_argument("--keep-data", action="store_true"); a.add_argument("--no-plugin", action="store_true")
    args = p.parse_args(argv)

    from . import catalog, store

    if args.cmd in ("doctor", "status"):
        return _doctor()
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
    elif args.cmd == "sql":
        _show(store.sql(args.query), 100)
    elif args.cmd == "validate":
        from .validate import report, validate

        issues = validate(args.tables or None)
        print(report(issues))
        errs = [i for i in issues if i.level == "ERROR"]
        return 1 if errs or (args.strict and issues) else 0
    elif args.cmd == "stats":
        catalog.build_stats()
        print("stats written")
    elif args.cmd in ("update", "refresh"):
        from .refresh import refresh

        only = args.only.split(",") if args.only else None
        if args.cmd == "update":
            from .skills import DATA_SKILLS, update_tables

            if args.skill and args.skill not in DATA_SKILLS:
                sys.exit(f"unknown data skill '{args.skill}': {', '.join(DATA_SKILLS)}")
            refresh(update_tables(args.skill) if args.skill else [], all_=not args.skill, only=only, full=args.full)
        else:
            refresh(args.tables, all_=args.all, only=only, full=args.full)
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
                print(f"\ndata: {DATA_DIR} is empty -> downloading everything (hours; resumable: re-run `dh update`; skip with --no-data)")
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
