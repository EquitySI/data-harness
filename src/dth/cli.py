"""`dth` - command line for agents and humans.

    dth doctor | status              is it installed? where is the data? which skills are installed in which agent?
    dth                              overview: what is in the lake, how fresh, where to go next
    dth overview | markets | watch   headline numbers | coverage by market | latest levels and changes of key series
    dth instruments WORDS [--market M] [--class C]   find tickers (stocks, indices, ETFs, FX, futures, crypto)
    dth macro WORDS [--market M]     find macro series;  dth plot SYMBOL | --series ID   chart in the terminal
    dth list [--domain D]            tables and their coverage
    dth describe TABLE               columns, keys, time semantics, caveats
    dth find WORDS...                search tables, macro series, instruments, sectors
    dth sample TABLE [-n 5] [--market vn] [--symbols A,B]
    dth get TABLE [--market M] [--symbols A,B] [--start D] [--end D] [--filter col=v1,v2] [--limit N] [--out f.csv|f.parquet]
    dth sql "select ..."             DuckDB over every table (views = table ids)
    dth update [DATASET|DOMAIN ...] [--domain G] [--only us,jp] [--full]   download the latest data with a progress bar (percent, ETA): everything, or some datasets / domain groups
    dth update --plan (--dry-run) | --list | --detach | --follow | --status | --cancel | --json      what would run | datasets | background | watch | state | stop | machine output
    dth refresh ...                  the same command (older name)
    dth source find WORDS | look URL | add URL --table NAME | list | show NAME | remove NAME [--data]      add open data that dth does not have: a CSV, JSON, JSON lines, Parquet or XLSX
                                    file or address becomes a table like the others; dth update NAME updates it
    dth dates [TABLE ...] [--market M] [--json]   up to which day each table and market is covered, when it was collected, and a version that grows when its data changes
    dth dates --rebuild              make that register again from the files of the lake (dth doctor says when it is needed)
    dth validate [TABLE...]          does the data match the catalog?
    dth stats | coverage [--write]   row counts / coverage report
    dth skills generate|list         regenerate the dth skill's references and scripts from the catalog | list the skill and its references
    dth snapshot [--info]            pack the lake into snapshot/ (gzip, chunks < 90 MB, checksums) to commit with the repository
    dth restore [--force]            unpack snapshot/ into the lake; goes on after a stop, and keeps the tables you added (make install does this too)
    dth install [--agent a,b|--detected|--all] [--no-data] [--no-plugin]    skills into every agent harness (+ data: snapshot, else download)
    dth uninstall [--yes] [--keep-data]      remove skills, plugins, data and the command
    dth daemon start|stop|status|run warm local daemon for the read commands (list, describe, find, sql, api, ...): ~20x faster; auto-starts, DTH_NO_DAEMON=1 turns it off
    dth agents                       supported agent harnesses (detected ones marked)
    dth api ENDPOINT ['{"k":"v"}']   the same data as JSON (what the web dashboard reads);  dth web  = the dashboard (Next.js + the API it calls) on $DTH_HOST:$DTH_PORT, default 127.0.0.1:9876;  dth web --api = JSON only
    dth tui                          terminal UI: overview, watch, markets, find, macro, catalog, SQL, charts (keyboard and mouse)
    dth pdf-prep FILE.pdf [--dpi 300] [--pages 1-12] [--retry 3,5 --retry-dpi 400] [--out DIR] [--no-markdown]
                                    Tesseract OSD rotation + DPI normalization, then anymd Markdown (skill pdf-understand)
    dth pdf-check MARKDOWN.jsonl VISION.jsonl [--key row,column] [--tolerance value=0.05]   Markdown-vs-Vision cross-check
"""

from __future__ import annotations

import argparse
import os
import sys

# Standard library only at import time: `dth --help`, `dth --version` and the daemon client must not pay for polars / duckdb / pyarrow / yaml.
# Everything heavy is imported inside the command that needs it (see docs/CLI_AND_DAEMON.md).


def _show(df, rows: int = 50) -> None:
    import polars as pl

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
    """Rows of a dataset: the same filters, sorting and SQL as the dataset page of `dth web` / `dth tui`."""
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


def _mark_source_text(args) -> None:
    """Rows of an added source hold text that nobody has checked: say so beside them."""
    from .user_sources import tables
    from .user_sources.text import ROWS_NOTE

    text = args.query if args.cmd == "sql" else args.table
    if tables.named_in(text):
        print(f"-- {ROWS_NOTE}", file=sys.stderr)
    for note in tables.notes(text):
        print(f"-- {note}", file=sys.stderr)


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


def _doctor(register: bool = False) -> int:
    from . import install
    from .paths import DATA_DIR, HOME

    from . import snapshot

    install.status()
    ok = True
    if register:
        from . import dates

        lines, ok = dates.report()
        print("\n".join(lines))
    snap = snapshot.info()
    if snap:
        print(f"snapshot  : {snap['files']} files in {snap['parts']} chunks, {snap['bytes'] / 1e6:,.0f} MB, taken {snap['created_at'][:10]}, data up to {snap['last_data_date']}")
    if _data_missing():
        print(f"data      : EMPTY ({DATA_DIR}) -> " + ("run `dth restore` (unpacks the snapshot of this repository), then `dth update`" if snap else "run `dth update` (downloads everything, takes a while)"))
        return 1
    from . import catalog

    import polars as pl

    from .user_sources.tables import notes

    for note in notes():
        print(f"two tables: {note}")
    t = catalog.list_tables()
    print(f"data      : {DATA_DIR}  {t['rows'].sum():,} rows in {t.filter(pl.col('rows') > 0).height}/{t.height} tables, "
          f"{sum(f.stat().st_size for f in DATA_DIR.rglob('*.parquet')) / 1e6:,.0f} MB")
    if n := snapshot.addable():
        print(f"            {n} files of the snapshot are not unpacked yet -> run `dth restore` (changes nothing that is there)")
    return 0 if ok else 1


def _pdf_prep(args) -> int:
    import json

    from . import pdf_preprocess as pp

    try:
        prep = pp.preprocess_pdf(args.pdf, args.out, dpi=args.dpi, pages=args.pages, min_confidence=args.min_confidence,
                                 log=None if args.json else print)
        retried = pp.rerender(prep, pp.parse_pages(args.retry, len(prep.pages)), args.retry_dpi) if args.retry else {}
        md_path = rec_path = None
        if not args.no_markdown:
            md_path = prep.out_dir / "upright.md"
            md = pp.convert_pdf_to_markdown(prep.upright_pdf, ocr=args.ocr, images=args.images, out_path=md_path)
            rec_path = prep.out_dir / "markdown_records.jsonl"
            rec_path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in pp.table_records(md)))
    except (pp.PrepError, ValueError) as e:
        print(f"pdf-prep failed: {e}", file=sys.stderr)
        return 1
    out = {"out_dir": str(prep.out_dir), "manifest": str(prep.manifest_path), "upright_pdf": str(prep.upright_pdf), "doc_hash": prep.doc_hash,
           "dpi": prep.dpi, "pages": len(prep.pages), "rotated_pages": prep.rotated_pages(), "markdown": str(md_path) if md_path else None,
           "markdown_records": str(rec_path) if rec_path else None, "retry": {str(k): str(v) for k, v in retried.items()}}
    if args.json:
        print(json.dumps(out, indent=2))
    else:
        for k, v in out.items():
            print(f"{k:17} {v}")
    return 0


def _read_records(path: str) -> list[dict]:
    import json

    text = open(path, encoding="utf-8").read().strip()
    if text.startswith("["):
        return json.loads(text)
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def _pdf_check(args) -> int:
    import json

    from . import pdf_preprocess as pp

    tol = {}
    for item in args.tolerance or []:
        k, sep, v = item.partition("=")
        if not sep:
            sys.exit(f"--tolerance must be field=number, got {item!r}")
        tol[k.strip()] = float(v)
    rep = pp.compare_extractions(_read_records(args.markdown), _read_records(args.vision), key=tuple(args.key.split(",")), tolerances=tol)
    print(json.dumps(rep.to_dict(), indent=2, ensure_ascii=False, default=str) if args.json else rep.summary())
    return 0 if rep.matched else 1


def _confirmed(question: str) -> bool:
    try:
        return input(question).strip().lower() == "y"
    except EOFError:                                  # nobody there to answer: that is a no
        print()
        return False


def _remove_except(folder, keep: set) -> bool:
    """Delete a folder but for the files in `keep` (resolved paths). -> is it gone?"""
    import shutil

    if not any(folder.resolve() in k.parents for k in keep):
        shutil.rmtree(folder)
        return True
    for entry in folder.iterdir():
        if entry.is_dir() and not entry.is_symlink():
            _remove_except(entry, keep)
        elif entry.resolve() not in keep:
            entry.unlink()
    return False


def _uninstall(args) -> int:
    import shutil
    import subprocess

    from . import database, install
    from .paths import HOME, ROOT

    print("This removes: skills and plugins from every agent harness, the `dth` command, and the data lake:")
    print(f"  data lake : {HOME}" + (" (kept: --keep-data)" if args.keep_data else ""))
    print("  databases : kept, all of them (dth doctor names the one in use)")
    print(f"  repository: {ROOT} (kept - delete the folder yourself if you want it gone)")
    if not args.yes and not _confirmed("Continue? [y/N] "):
        print("aborted")
        return 1
    install.uninstall_everywhere(scope="user", plugin=not args.no_plugin)
    if not args.keep_data and HOME.exists():
        gone = _remove_except(HOME, {p.resolve() for p in database.files()})
        print(f"removed {HOME}" + ("" if gone else " but for the databases in it"))
    if shutil.which("uv"):
        for name in ("dth", "data-harness"):          # the second is the name of earlier versions
            subprocess.run(["uv", "tool", "uninstall", name], capture_output=True)
    print("uninstalled. (If `dth` or `dh` is still on PATH, remove it from ~/.local/bin.)")
    return 0


def main(argv: list[str] | None = None) -> int:
    """The `dth` entry point. Called without arguments (the command line) a read command goes to the warm daemon when there is one; see dth.daemon."""
    if argv is None:
        from . import daemon

        code = daemon.try_client(sys.argv[1:])
        if code is not None:
            return code
    return run(argv)


def program() -> str:
    """The name this was started under: `dth`, or `dh` for whoever still uses the old command."""
    return "dh" if os.path.basename(sys.argv[0]) in ("dh", "dh.exe") else "dth"


def run(argv: list[str] | None = None, prog: str | None = None) -> int:
    """Run one command in this process (what the daemon calls, and the cold path)."""
    try:
        return _run(argv, prog)
    except Exception as e:
        from .database import DatabaseError
        from .staging import LakeBusy

        if not isinstance(e, (DatabaseError, LakeBusy)):
            raise
        print(f"{prog or program()}: {e}", file=sys.stderr)
        return 1


def _source_arguments(sub) -> None:
    """`dth source ...`; see user_sources/command.py."""
    actions = sub.add_parser("source", help="find open data, look at an address, add it as a table that dth updates").add_subparsers(dest="action", required=True)
    a = actions.add_parser("find", help="search open data catalogues and the tables dth has")
    a.add_argument("words", nargs="+"); a.add_argument("--in", dest="where", metavar="A,B", help="only these: dth, worldbank, eurostat, canada"); a.add_argument("--limit", type=int, default=5)
    a.add_argument("--json", action="store_true")
    for name, text in (("look", "what is at this address: format, columns, types, dates, and the key and category dth proposes; stores nothing"), ("add", "store the description and load the rows")):
        a = actions.add_parser(name, help=text)
        a.add_argument("url", help="http or https; {start} and {end}, or {start:%%Y%%m%%d}, stand for the days an update asks for")
        if name == "add":
            a.add_argument("--table", required=True, metavar="NAME", help="the name of the new table: small letters, digits, _")
        a.add_argument("--title"); a.add_argument("--category", choices=("prices", "macro", "fundamentals", "reference", "structure", "flows", "events", "text"))
        a.add_argument("--key", metavar="A,B", help="the columns that name a row"); a.add_argument("--date", metavar="COLUMN", help="the column that says what day a row is about")
        a.add_argument("--every", choices=("1d", "1w", "1m", "1q", "1y", "event"), help="how often the source has something new")
        a.add_argument("--column", action="append", metavar="SOURCE=name[:type]", help="name a column, and set its type: str, f64, i64, bool, date, datetime (repeatable)")
        a.add_argument("--drop", action="append", metavar="COLUMN", help="leave a column out (repeatable)")
        a.add_argument("--date-format", action="append", metavar="COLUMN=FORMAT", help="%%d/%%m/%%Y and the like, or month, quarter, year (repeatable)")
        a.add_argument("--decimal-comma", action="store_true", help="1,5 is one and a half"); a.add_argument("--start", metavar="YYYY-MM-DD", help="the first day, for an address with {start}")
        a.add_argument("--format", choices=("csv", "json", "jsonl", "parquet", "xlsx")); a.add_argument("--member", help="the file in a ZIP"); a.add_argument("--sheet", help="the sheet of an XLSX")
        a.add_argument("--records", metavar="PATH", help="where the rows are in a JSON, such as data.items"); a.add_argument("--skip-rows", type=int, metavar="N", help="rows above the header")
        a.add_argument("--delimiter"); a.add_argument("--encoding"); a.add_argument("--licence"); a.add_argument("--trust", choices=("official", "institutional", "aggregator", "community"), default="community")
        a.add_argument("--key-env", metavar="DTH_KEY_NAME", help="the environment variable that holds the key of the source; never the key itself")
        a.add_argument("--key-header", metavar="NAME", help="send the key as this header"); a.add_argument("--key-param", metavar="NAME", help="send the key as this parameter of the address")
        a.add_argument("--json", action="store_true")
    a = actions.add_parser("list", help="the sources that were added"); a.add_argument("--json", action="store_true")
    a = actions.add_parser("show", help="the description of one"); a.add_argument("table"); a.add_argument("--json", action="store_true")
    a = actions.add_parser("rename", help="give an added table another name, with its rows"); a.add_argument("table"); a.add_argument("new", metavar="NEW_NAME"); a.add_argument("--json", action="store_true")
    a = actions.add_parser("remove", help="take a source out; its rows stay unless --data"); a.add_argument("table"); a.add_argument("--data", action="store_true", help="delete its rows too, after a question")
    a.add_argument("--yes", action="store_true", help="do not ask"); a.add_argument("--json", action="store_true")


def _run(argv: list[str] | None, prog: str | None) -> int:
    from . import __version__

    prog = prog or program()
    p = argparse.ArgumentParser(prog=prog, description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version=f"{prog} {__version__}")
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
    a = sub.add_parser("web"); a.add_argument("--host", help="default: $DTH_HOST or 127.0.0.1, this computer only; 0.0.0.0 = the network"); a.add_argument("--port", type=int, help="default: $DTH_PORT or 9876")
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
    a.add_argument("--no-validate", action="store_true", help="skip post-write `dth validate <table>` check")
    a = sub.add_parser("pdf-prep", help="rotate pages upright (Tesseract OSD), render at a fixed DPI, convert to Markdown with anymd")
    a.add_argument("pdf"); a.add_argument("--out", help="work folder (default <data home>/cache/pdf_prep/<doc_hash>)")
    a.add_argument("--dpi", type=int, default=300, help="target DPI of the page PNGs (default 300)")
    a.add_argument("--pages", help="pages to process, e.g. 1-12,15 (default all)")
    a.add_argument("--retry", help="upright pages to render again at --retry-dpi, e.g. 3,5 (cross-check retry)")
    a.add_argument("--retry-dpi", type=int, default=400, help="DPI of --retry renders (default 400)")
    a.add_argument("--min-confidence", type=float, default=1.0, help="minimum Tesseract OSD confidence to rotate a page")
    a.add_argument("--ocr", choices=["auto", "tesseract", "vlm", "none"], default="auto", help="anymd OCR mode (default auto)")
    a.add_argument("--images", choices=["refs", "none"], default="refs", help="anymd embedded images (default refs)")
    a.add_argument("--no-markdown", action="store_true", help="only preprocess, skip anymd")
    a.add_argument("--json", action="store_true", help="print the result as JSON")
    a = sub.add_parser("pdf-check", help="compare records extracted from Markdown with records read by a vision model")
    a.add_argument("markdown", help="JSONL or JSON list of records from the Markdown"); a.add_argument("vision", help="JSONL or JSON list from the vision pass")
    a.add_argument("--key", default="row,column", help="fields that identify a cell (default row,column; add page for multi-page tables)")
    a.add_argument("--tolerance", action="append", help="field=absolute tolerance, e.g. value=0.05 (repeatable)")
    a.add_argument("--json", action="store_true", help="print the report as JSON")
    sub.add_parser("stats")
    a = sub.add_parser("dates", help="up to which day each table and market is covered, and a version that grows when its data changes")
    a.add_argument("tables", nargs="*", metavar="TABLE"); a.add_argument("--market"); a.add_argument("--json", action="store_true", help="a JSON list, for programs")
    a.add_argument("--rebuild", action="store_true", help="first make the register again from the files of the lake")
    _source_arguments(sub)
    for name, pos in (("update", "datasets"), ("refresh", "tables")):
        a = sub.add_parser(name, help="download the latest data: all, some datasets / domain groups, with progress")
        a.add_argument(pos, nargs="*", help="dataset (table or job name) or domain group; none = everything")
        a.add_argument("--domain", "--skill", dest="skill", metavar="GROUP", help="one domain group's tables (equities, commodities, macro, ...)")
        a.add_argument("--all", action="store_true", help="everything (the default without datasets)")
        a.add_argument("--only", help="comma list of markets / sources, e.g. us,jp or worldbank,bis"); a.add_argument("--full", action="store_true", help="re-download the full history")
        a.add_argument("--plan", "--dry-run", dest="plan", action="store_true", help="show what would run, with estimated times; runs nothing"); a.add_argument("--list", action="store_true", help="every dataset with its last data date")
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
    a = sub.add_parser("daemon", help="warm local daemon for the read commands"); a.add_argument("action", choices=["start", "stop", "status", "run"])
    a = sub.add_parser("snapshot"); a.add_argument("--info", action="store_true")
    a = sub.add_parser("restore"); a.add_argument("--force", action="store_true", help="replace other data in the tables of dth; tables that you added stay")
    a = sub.add_parser("uninstall"); a.add_argument("--yes", action="store_true"); a.add_argument("--keep-data", action="store_true"); a.add_argument("--no-plugin", action="store_true")
    args = p.parse_args(argv)

    if args.cmd == "daemon":
        from . import daemon

        return daemon.cli(args.action)
    if args.cmd is None:
        from . import explore

        if _data_missing():
            return _doctor()
        explore.overview()
        return 0
    if args.cmd in ("doctor", "status"):
        return _doctor(register=True)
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
                sys.exit("dth plot SYMBOL   or   dth plot --series SERIES_ID   (find them with dth instruments / dth macro)")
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
    if args.cmd == "dates":
        from . import dates

        return dates.cli(args)
    if args.cmd == "source":
        from .user_sources import command

        return command.run(args)
    if args.cmd in ("get", "sample", "sql", "describe"):
        _mark_source_text(args)
    if args.cmd in ("list", "describe", "find", "sample", "sql", "stats", "coverage"):
        from . import catalog, store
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
    elif args.cmd == "pdf-prep":
        return _pdf_prep(args)
    elif args.cmd == "pdf-check":
        return _pdf_check(args)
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
            for name in skill_names():
                print(name)
            print("  guides : " + " ".join(f"references/{g}.md" for g in skills.GUIDES) + " references/sources.md")
            print("  domains: " + " ".join(f"references/domains/{g}.md" for g in skills.REFERENCE_GROUPS))
            print("  scripts: " + " ".join(f"scripts/{s}.py" for s in skills.SCRIPTS))
            print("  update one domain group: dth update --domain <" + "|".join(skills.DOMAIN_GROUPS) + ">")
    elif args.cmd == "install":
        from . import install

        code = install.install(args.agent, all_=args.all, detect=args.detected, scope=args.scope, project_dir=args.project_dir,
                               plugin=not args.no_plugin, only=args.skill, dry=args.dry_run)
        if not args.no_data and not args.dry_run:
            from .paths import CACHE_DIR, DATA_DIR

            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            from . import snapshot

            if n := snapshot.addable():
                print(f"\ndata: {DATA_DIR} does not have {n} files of the snapshot that ships with this repository -> unpacking them")
                snapshot.restore()
                print("data: restored. `dth update` brings it to today (incremental, minutes instead of hours).")
            elif _data_missing():
                print(f"\ndata: {DATA_DIR} is empty and the repository has no snapshot -> downloading everything (hours; finished datasets stay: re-run `dth update`; skip with --no-data)")
                from .refresh import refresh

                refresh([], all_=True)
            else:
                print(f"\ndata: {DATA_DIR} already populated (`dth update` refreshes it)")
        if not args.dry_run:
            from .user_sources.tables import notes

            for note in notes():
                print(f"\ntwo tables: {note}")
        return code
    elif args.cmd == "uninstall":
        return _uninstall(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
