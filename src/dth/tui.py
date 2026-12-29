"""`dth tui`: the same three things as the web dashboard, in a terminal window. Keyboard and mouse; nothing to configure.

    Datasets   every dataset with size, coverage and freshness       Enter opens one      u update data      U update the highlighted dataset
    Dataset    Data (filters, sort, paging, the SQL that ran)   Statistics (columns, distributions)   Schema   SQL      1-4 tabs   Esc back
    SQL        read-only DuckDB over every dataset

It reads through the same read-only JSON layer as `dth api` and the dashboard (dth.api), in this process.
"""

from __future__ import annotations

import re
import time

from rich.text import Text
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.css.query import NoMatches
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen, Screen
from textual.widgets import Button, Checkbox, DataTable, Footer, Header, Input, ProgressBar, RadioButton, RadioSet, SelectionList, Static, TabbedContent, TabPane, TextArea
from textual.widgets.selection_list import Selection

from . import api, gaps, progress, updater
from .explore import _fmt

UP, DOWN, DIM, WARN = "green", "red", "grey50", "yellow"
BLOCKS = "▁▂▃▄▅▆▇█"
NUMERIC_TYPE = re.compile(r"int|float|double|decimal|f64|i64|i32", re.I)


def fetch(endpoint: str, params: dict | None = None):
    r = api.call(endpoint, params or {})
    if not r["ok"]:
        raise RuntimeError(r["error"])
    return r["data"]


def compact(x) -> str:
    if x is None:
        return ""
    a = abs(x)
    for lim, suf in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e4, "k")):
        if a >= lim:
            return f"{x / lim:.2f}".rstrip("0").rstrip(".") + suf
    return f"{x:,}" if isinstance(x, int) else _fmt(x)


def cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return f"{v:,}"
    if isinstance(v, float):
        return _fmt(v)
    return str(v)


def spark_line(values: list[float]) -> str:
    """One line of block characters scaled to the largest value (a bar chart of counts in a terminal)."""
    top = max(values, default=0)
    return "".join(BLOCKS[min(7, int(v / top * 7.999))] if top and v else " " for v in values)


def hbars(items: list[tuple[str, float]], width: int = 40, fmt=compact) -> Text:
    """Horizontal bars, one row per (label, value)."""
    top = max((v for _, v in items), default=0) or 1
    w = max((len(str(l)) for l, _ in items), default=1)
    t = Text()
    for label, v in items:
        t.append(f"{str(label):<{w}} ", style=DIM)
        t.append("█" * max(1 if v else 0, round(v / top * width)), style="cyan")
        t.append(f" {fmt(v)}\n", style=DIM)
    return t


def fill(table: DataTable, columns: list[str], rows: list[list], right: set[str] = frozenset()) -> None:
    """Replace the content of a DataTable. Cells may be str or Text; columns named in `right` are right-aligned."""
    table.clear(columns=True)
    table.add_columns(*[Text(c, justify="right") if c in right else c for c in columns])
    for i, r in enumerate(rows):
        table.add_row(*[("" if c is None else Text(str(c), justify="right") if columns[j] in right and not isinstance(c, Text) else c) for j, c in enumerate(r)], key=str(i))


class Pane(Vertical):
    """One tab. `load()` runs the first time the tab is shown (and on `r`)."""

    loaded = False

    def ensure_loaded(self) -> None:
        if not self.loaded:
            self.loaded = True
            self.load()

    def load(self) -> None:  # pragma: no cover - overridden
        pass

    def focus_main(self) -> None:
        for w in self.query(DataTable):
            w.focus()
            return

    def focus_search(self) -> None:
        for w in self.query(Input):
            w.focus()
            return

    def fail(self, e: Exception | str) -> None:
        self.app.notify(str(e)[:300], title="Could not load", severity="error")


# ------------------------------------------------------------------------------------------------ SQL
class SqlView(Pane):
    """Read-only SQL editor and result table (used as a tab of the app and inside a dataset)."""

    def __init__(self, query: str = "select market, count(distinct symbol) as stocks\nfrom equity_ohlcv_1d group by 1 order by 2 desc", **kw):
        super().__init__(**kw)
        self.initial = query

    def compose(self) -> ComposeResult:
        yield TextArea(self.initial, id="sql-text", language="sql")
        with Horizontal(classes="bar"):
            yield Button("Run (F5)", id="sql-run", variant="primary")
            yield Static("", id="sql-note")
        yield DataTable(id="sql-table", cursor_type="row", zebra_stripes=True)

    def load(self) -> None:
        self.run_query()

    def set_query(self, q: str, run: bool = True) -> None:
        self.query_one("#sql-text", TextArea).text = q
        if run:
            self.run_query()

    def focus_search(self) -> None:
        self.query_one("#sql-text", TextArea).focus()

    @on(Button.Pressed, "#sql-run")
    def pressed(self, *_) -> None:
        self.run_query()

    @work(thread=True, exclusive=True)
    def run_query(self) -> None:
        q = self.query_one("#sql-text", TextArea).text
        t0 = time.perf_counter()
        try:
            r = fetch("sql", {"query": q, "limit": 1000})
        except Exception as e:
            self.app.call_from_thread(self.show_error, str(e))
            return
        self.app.call_from_thread(self.show, r, time.perf_counter() - t0)

    def show_error(self, msg: str) -> None:
        self.query_one("#sql-note", Static).update(Text(msg, style=DOWN))

    def show(self, r: dict, secs: float) -> None:
        cols = [c["name"] for c in r["columns"]]
        numeric = {c["name"] for c in r["columns"] if NUMERIC_TYPE.search(c["type"])}
        fill(self.query_one("#sql-table", DataTable), cols, [[cell(row[c]) for c in cols] for row in r["rows"]], right=numeric)
        self.query_one("#sql-note", Static).update(Text(f"{r['returned']:,} rows" + (" (first 1000)" if r["truncated"] else "") + f"  {secs * 1000:.0f} ms   read-only: one SELECT / WITH / DESCRIBE / SUMMARIZE", style=DIM))


# ------------------------------------------------------------------------------------------------ the dataset list
class DatasetsPane(Pane):
    """Every dataset: rows, symbols, coverage, freshness, size. Enter opens one."""

    def compose(self) -> ComposeResult:
        yield Static("", id="ds-summary")
        with Horizontal(classes="bar"):
            yield Input(placeholder="search datasets: oil, free float, funding ...   (/)", id="ds-search")
            yield Checkbox("out of date only", id="ds-stale")
        yield DataTable(id="ds-table", cursor_type="row", zebra_stripes=True)
        yield Static("", id="ds-domains")

    def load(self) -> None:
        self.fetch()

    @work(thread=True, exclusive=True)
    def fetch(self) -> None:
        try:
            rows = fetch("tables")
        except Exception as e:
            self.app.call_from_thread(self.fail, e)
            return
        self.app.call_from_thread(self.set_rows, rows)

    def set_rows(self, rows: list[dict]) -> None:
        self.all = rows
        total = sum(r["rows"] for r in rows)
        stale = sum(1 for r in rows if r["stale"])
        trust: dict[str, int] = {}
        for r in rows:
            for s in r["sources"]:
                trust[s["trust"]] = trust.get(s["trust"], 0) + 1
        self.query_one("#ds-summary", Static).update(Text(f"{len(rows)} datasets   {compact(total)} rows   {sum(r['mb'] for r in rows) / 1000:.1f} GB   "
                                                          f"{stale} out of date   sources: " + ", ".join(f"{v} {k}" for k, v in trust.items()), style="bold"))
        doms: dict[str, int] = {}
        for r in rows:
            doms[r["domain"]] = doms.get(r["domain"], 0) + r["rows"]
        self.query_one("#ds-domains", Static).update(Text("rows per domain\n") + hbars(sorted(doms.items(), key=lambda kv: -kv[1]), 40))
        self.show()

    def show(self, *_) -> None:
        q = self.query_one("#ds-search", Input).value.lower().split()
        only_stale = self.query_one("#ds-stale", Checkbox).value
        self.view = [r for r in getattr(self, "all", []) if (not only_stale or r["stale"]) and all(w in f"{r['id']} {r['title']} {' '.join(r['tags'])} {r['domain']}".lower() for w in q)]
        t = self.query_one("#ds-table", DataTable)
        fill(t, ["dataset", "domain", "rows", "symbols", "coverage", "age", "freq", "MB", "title"],
             [[r["id"], r["domain"], compact(r["rows"]), compact(r["symbols"]) if r["symbols"] else "",
               f"{str(r['from'])[:10]} - {str(r['to'])[:10]}" if r["from"] else "",
               Text(f"{r['age_days']}d", style=WARN if r["stale"] else UP) if r["age_days"] is not None else "", r["freq"] or "", f"{r['mb']:,.0f}", r["title"]] for r in self.view],
             right={"rows", "symbols", "age", "MB"})

    @on(Input.Changed, "#ds-search")
    def changed(self, *_) -> None:
        self.show()

    @on(Checkbox.Changed, "#ds-stale")
    def stale_changed(self, *_) -> None:
        self.show()

    @on(Input.Submitted, "#ds-search")
    def submitted(self, *_) -> None:
        self.focus_main()

    def highlighted(self) -> str | None:
        t = self.query_one("#ds-table", DataTable)
        return self.view[t.cursor_row]["id"] if getattr(self, "view", None) and 0 <= t.cursor_row < len(self.view) else None

    @on(DataTable.RowSelected, "#ds-table")
    def chosen(self, ev: DataTable.RowSelected) -> None:
        tid = self.highlighted()
        if tid and self.app.idle:
            self.app.push_screen(DatasetScreen(tid))


# ------------------------------------------------------------------------------------------------ one dataset
class DataTab(Pane):
    """Rows with filters: market, symbols, dates, conditions, sort; paging; the SQL that ran."""

    page = 100

    def __init__(self, tid: str, detail: dict, **kw):
        super().__init__(**kw)
        self.tid, self.detail, self.skip = tid, detail, 0
        self.sql_text = f"select * from {tid} limit 100"

    def compose(self) -> ComposeResult:
        d = self.detail
        with Horizontal(classes="bar"):
            if d["partition"] == "market":
                yield Input(placeholder="market: us,jp", id="f-market", classes="narrow")
            if any(c["name"] == "symbol" for c in d["columns"]):
                yield Input(placeholder="symbols: AAPL,MSFT", id="f-symbols", classes="narrow")
            if d["time"].get("column"):
                yield Input(placeholder="from yyyy-mm-dd", id="f-start", classes="narrow")
                yield Input(placeholder="to yyyy-mm-dd", id="f-end", classes="narrow")
            yield Input(placeholder="sort: column, or -column for descending", id="f-sort")
        with Horizontal(classes="bar"):
            yield Input(placeholder="where: close>=100; volume>1e6; sector is null; name~bank; symbol in A,B   (; between conditions)", id="f-where")
            yield Button("Apply", id="f-apply", variant="primary")
            yield Button("◀", id="f-prev")
            yield Button("▶", id="f-next")
            yield Button("Open in SQL", id="f-sql")
        yield Static("", id="d-sql")
        yield DataTable(id="d-table", cursor_type="row", zebra_stripes=True)
        yield Static("", id="d-note")

    def load(self) -> None:
        self.run()

    def params(self) -> dict:
        def val(i: str) -> str:
            try:
                return self.query_one(f"#{i}", Input).value.strip()
            except NoMatches:
                return ""
        sort = val("f-sort")
        where = [api.parse_condition(c) for c in val("f-where").split(";") if c.strip()]
        p = {"table": self.tid, "market": val("f-market"), "symbols": val("f-symbols"), "start": val("f-start"), "end": val("f-end"), "where": where,
             "limit": self.page, "offset": self.skip}
        if sort:
            p.update(sort=sort.lstrip("-+ "), dir="desc" if sort.startswith("-") else "asc")
        return p

    @work(thread=True, exclusive=True)
    def run(self) -> None:
        try:
            p = self.params()
            r = fetch("rows", p)
        except Exception as e:
            self.app.call_from_thread(self.error, str(e))
            return
        self.app.call_from_thread(self.show, r)

    def error(self, msg: str) -> None:
        self.query_one("#d-note", Static).update(Text(msg, style=DOWN))

    def show(self, r: dict) -> None:
        self.sql_text = re.sub(r" LIMIT \d+( OFFSET \d+)?$", "", r["sql"]) + f" LIMIT {self.page}"
        self.query_one("#d-sql", Static).update(Text(r["sql"], style=DIM))
        cols = [c["name"] for c in r["columns"]]
        numeric = {c["name"] for c in r["columns"] if NUMERIC_TYPE.search(c["type"])}
        fill(self.query_one("#d-table", DataTable), cols, [[cell(row[c]) for c in cols] for row in r["rows"]], right=numeric)
        lo = self.skip + 1 if r["total"] else 0
        self.query_one("#d-note", Static).update(Text(f"rows {lo:,}-{self.skip + r['returned']:,} of {r['total']:,}    ◀ ▶ or n / p page    Open in SQL edits this query", style=DIM))
        self.total = r["total"]

    @on(Input.Submitted)
    def submitted(self, *_) -> None:
        self.skip = 0
        self.run()

    @on(Button.Pressed, "#f-apply")
    def apply(self, *_) -> None:
        self.skip = 0
        self.run()

    @on(Button.Pressed, "#f-next")
    def next_page(self, *_) -> None:
        if self.skip + self.page < getattr(self, "total", 0):
            self.skip += self.page
            self.run()

    @on(Button.Pressed, "#f-prev")
    def prev_page(self, *_) -> None:
        if self.skip:
            self.skip = max(0, self.skip - self.page)
            self.run()

    @on(Button.Pressed, "#f-sql")
    def to_sql(self, *_) -> None:
        self.screen.open_sql(self.sql_text)


class StatsTab(Pane):
    """Profile of every column and the distribution of the highlighted one."""

    def __init__(self, tid: str, detail: dict, **kw):
        super().__init__(**kw)
        self.tid, self.detail = tid, detail

    def compose(self) -> ComposeResult:
        with Horizontal(classes="bar"):
            if self.detail["partition"] == "market":
                yield Input(placeholder="market (empty = all): us", id="st-market", classes="narrow")
            yield Static("", id="st-note")
        yield Static("", id="st-top")
        yield DataTable(id="st-cols", cursor_type="row", zebra_stripes=True)
        yield Static("", id="st-dist")

    def load(self) -> None:
        self.query_one("#st-note", Static).update(Text("profiling every column - a table with tens of millions of rows takes up to a minute the first time, then it is cached", style=DIM))
        self.fetch()

    @work(thread=True, exclusive=True, group="stats")
    def fetch(self) -> None:
        try:
            m = self.query_one("#st-market", Input).value.strip() if self.detail["partition"] == "market" else ""
            r = fetch("table_stats", {"id": self.tid, "market": m})
        except Exception as e:
            self.app.call_from_thread(self.fail, e)
            return
        self.app.call_from_thread(self.show, r)

    def show(self, r: dict) -> None:
        self.cols = r["columns"]
        self.query_one("#st-note", Static).update(Text(f"{r['rows']:,} rows   Enter or move the cursor on a column to see its distribution", style=DIM))
        top = Text()
        if r["by_year"]:
            top.append(f"rows per year {r['by_year'][0]['year']} - {r['by_year'][-1]['year']}  ", style=DIM)
            top.append(spark_line([y["rows"] for y in r["by_year"]]), style="cyan")
            top.append("\n")
        market = self.query_one("#st-market", Input).value.strip() if self.detail["partition"] == "market" else ""
        if len(r["by_partition"]) > 1 and not market:
            top.append(hbars([(p["partition"], p["rows"]) for p in r["by_partition"][:6]], 30))
        self.query_one("#st-top", Static).update(top)
        fill(self.query_one("#st-cols", DataTable), ["column", "type", "null%", "", "distinct", "min", "max", "mean", "p50"],
             [[("* " if c["key"] else "") + c["name"], c["type"], "" if c["null_pct"] is None else f"{c['null_pct']:.1f}", Text("█" * round((c["null_pct"] or 0) / 10), style=WARN),
               compact(c["distinct"]), (c["min"] or "")[:19], (c["max"] or "")[:19], compact(c.get("mean")), compact(c.get("p50"))] for c in self.cols],
             right={"null%", "distinct", "mean", "p50"})

    @on(Input.Submitted, "#st-market")
    def market_changed(self, *_) -> None:
        self.fetch()

    @on(DataTable.RowHighlighted, "#st-cols")
    def highlighted(self, ev: DataTable.RowHighlighted) -> None:
        if getattr(self, "cols", None) and 0 <= ev.cursor_row < len(self.cols):
            self.dist(self.cols[ev.cursor_row]["name"])

    @work(thread=True, exclusive=True, group="dist")
    def dist(self, col: str) -> None:
        try:
            m = self.query_one("#st-market", Input).value.strip() if self.detail["partition"] == "market" else ""
            d = fetch("column_dist", {"id": self.tid, "column": col, "market": m})
        except Exception as e:
            self.app.call_from_thread(self.query_one("#st-dist", Static).update, Text(str(e), style=DOWN))
            return
        t = Text(f"{col}: {d['total']:,} rows, {d['nulls']:,} empty, about {d['distinct']:,} distinct\n", style="bold")
        if d["kind"] == "numeric" and d.get("bins"):
            t.append(spark_line([b["n"] for b in d["bins"]]) + "\n", style="cyan")
            t.append(f"{_fmt(d['bins'][0]['lo'])} ... {_fmt(d['bins'][-1]['hi'])}   (1st-99th percentile; {compact((d.get('below') or 0) + (d.get('above') or 0))} values outside)", style=DIM)
        elif d["kind"] == "years":
            t.append(spark_line([v["n"] for v in d["values"]]) + "\n", style="cyan")
            t.append(f"{d['values'][0]['value']} ... {d['values'][-1]['value']}  rows per year" if d["values"] else "", style=DIM)
        else:
            t.append(hbars([(v["value"][:30], v["n"]) for v in d["values"][:8]], 30))
        self.app.call_from_thread(self.query_one("#st-dist", Static).update, t)


class SchemaTab(Pane):
    def __init__(self, detail: dict, **kw):
        super().__init__(**kw)
        self.detail = detail

    def compose(self) -> ComposeResult:
        yield Static("", id="sc-info")
        yield DataTable(id="sc-cols", cursor_type="row", zebra_stripes=True)

    def load(self) -> None:
        d = self.detail
        t = Text(d["description"].replace("\n", " ") + "\n\n")
        for k, v in (("key", ", ".join(d["grain"])), ("time", f"{d['time'].get('column')} ({d['time'].get('kind')})" + (f"; available {d['time']['available']}" if d["time"].get("available") else "")),
                     ("stored at", d["path"]), ("refresh", f"{d['refresh'].get('command', '-')} ({d['refresh'].get('mode')})"),
                     ("sources", ", ".join(f"{s['id']} [{s['trust']}]" for s in d["sources"]))):
            t.append(f"{k:<10}", style=DIM)
            t.append(f"{v}\n")
        if d["caveats"]:
            t.append("\ncaveats\n", style="bold")
            for c in d["caveats"]:
                t.append(f"  - {c}\n")
        self.query_one("#sc-info", Static).update(t)
        fill(self.query_one("#sc-cols", DataTable), ["column", "type", "unit", "key", "meaning"],
             [[c["name"], c["type"], c["unit"] or "", "key" if c["key"] else "", (c["note"] or c["desc"] or "")[:160]] for c in d["columns"]])


class DatasetScreen(Screen):
    """One dataset: Data / Statistics / Schema / SQL."""

    BINDINGS = [Binding("escape", "back", "Datasets"), Binding("q", "back", "Back", show=False), Binding("u", "update", "Update this dataset"),
                Binding("1", "tab('data')", "Data"), Binding("2", "tab('stats')", "Statistics"), Binding("3", "tab('schema')", "Schema"), Binding("4", "tab('sql')", "SQL"),
                Binding("n", "page(1)", "Next page", show=False), Binding("p", "page(-1)", "Previous page", show=False), Binding("slash", "filter", "Filter", key_display="/"),
                Binding("f5", "run_sql", "Run SQL", show=False), Binding("ctrl+r", "run_sql", "Run SQL", show=False)]

    def __init__(self, tid: str):
        super().__init__()
        self.tid = tid
        self.detail: dict | None = None

    def compose(self) -> ComposeResult:
        yield Header()
        yield Static("loading ...", id="ds-head")
        yield Footer()

    def on_mount(self) -> None:
        self.sub_title = self.tid
        self.load()

    @work(thread=True, exclusive=True)
    def load(self) -> None:
        try:
            d = fetch("table", {"id": self.tid})
        except Exception as e:
            self.app.call_from_thread(self.app.notify, str(e)[:300], severity="error")
            return
        self.app.call_from_thread(self.build, d)

    async def build(self, d: dict) -> None:
        self.detail = d
        head = Text(f"{d['id']}", style="bold") + Text(f"  {d['title']}\n", style="") + Text(
            f"{d['rows']:,} rows   {d['partitions']} partition(s)   {d['mb']} MB   " + (f"{str(d['from'])[:10]} - {str(d['to'])[:10]}   " if d["from"] else "") + f"freq {d['freq']}   key {', '.join(d['grain'])}", style=DIM)
        self.query_one("#ds-head", Static).update(head)
        panes = [TabPane(title, pane, id=tid) for tid, title, pane in (("data", "1 Data", DataTab(self.tid, d)), ("stats", "2 Statistics", StatsTab(self.tid, d)),
                                                                            ("schema", "3 Schema", SchemaTab(d)), ("sql", "4 SQL", SqlView(f"select * from {self.tid} limit 100")))]
        tabs = TabbedContent(id="dtabs")
        await self.mount(tabs, before=self.query_one(Footer))
        for p in panes:
            await tabs.add_pane(p)

    def pane(self, tid: str) -> Pane:
        return self.query_one(f"#{tid}", TabPane).query_one(Pane)

    @on(TabbedContent.TabActivated)
    def activated(self, ev: TabbedContent.TabActivated) -> None:
        try:
            p = self.pane(ev.pane.id)
        except (NoMatches, IndexError):
            return
        p.ensure_loaded()
        self.call_after_refresh(lambda: p.focus_main() if self.query_one("#dtabs", TabbedContent).active == ev.pane.id and ev.pane.id != "sql" else None)

    def action_tab(self, tid: str) -> None:
        if self.detail and self.app.screen is self:
            self.query_one("#dtabs", TabbedContent).active = tid

    def action_back(self) -> None:
        if self.app.screen is self:
            self.app.pop_screen()

    def action_update(self) -> None:
        if self.app.screen is self:
            self.app.push_screen(UpdateScreen([self.tid]))

    def action_page(self, step: int) -> None:
        if self.detail and self.app.screen is self and self.query_one("#dtabs", TabbedContent).active == "data" and not isinstance(self.focused, (Input, TextArea)):
            p = self.pane("data")
            p.next_page() if step > 0 else p.prev_page()

    def action_filter(self) -> None:
        if self.detail:
            self.pane(self.query_one("#dtabs", TabbedContent).active).focus_search()

    def action_run_sql(self) -> None:
        if self.detail and self.query_one("#dtabs", TabbedContent).active == "sql":
            self.pane("sql").run_query()

    def open_sql(self, q: str) -> None:
        self.query_one("#dtabs", TabbedContent).active = "sql"
        self.pane("sql").loaded = True
        self.pane("sql").set_query(q)


class UpdateScreen(ModalScreen):
    """Download the latest data: choose what, start, watch the progress bar, stop. The update runs in its own process, so closing this window keeps it going."""

    BINDINGS = [Binding("escape", "close", "Close"), Binding("q", "close", "Close", show=False)]
    DEFAULT_CSS = """
    UpdateScreen { align: center middle; }
    #ubox { width: 92%; height: 92%; border: round $primary; background: $surface; padding: 0 1; }
    #utitle { text-style: bold; }
    #udatasets { height: 1fr; min-height: 6; }
    #ujobs { height: auto; max-height: 12; margin: 1 0; }
    #ubar { margin: 1 0 0 0; width: 100%; }
    #ubar Bar { width: 1fr; }
    #ubuttons { height: auto; }
    #ubuttons Button { margin-right: 1; }
    """

    def __init__(self, preset: list[str] | None = None):
        super().__init__()
        self.watching: str | None = None
        self.all_jobs: list[dict] = []
        self.preset = preset or []

    def compose(self) -> ComposeResult:
        with Vertical(id="ubox"):
            yield Static("Update data", id="utitle")
            with Vertical(id="upick"):
                yield Static(Text("Downloads the latest data from the sources again and merges it into the lake: new rows are added, rows the source now reports differently are replaced. "
                                  "It runs in the background; you can close this window.", style=DIM))
                with RadioSet(id="uscope"):
                    yield RadioButton("Everything", value=True, id="scope-all")
                    yield RadioButton("Choose datasets", id="scope-pick")
                yield SelectionList(id="udatasets")
                yield Checkbox("Re-download the full history (slower; replaces what is stored)", id="ufull")
                yield Input(placeholder="only markets / sources, e.g. us,jp  (optional)", id="uonly")
                yield Static("", id="uplan")
            with Vertical(id="urun"):
                yield Static("", id="uhead")
                yield ProgressBar(total=100, show_eta=False, id="ubar")
                yield Static("", id="udetail")
                with VerticalScroll(id="ujobs"):
                    yield Static("", id="ujoblist")
                yield Static("", id="ulog")
            with Horizontal(id="ubuttons"):
                yield Button("Start update", id="ustart", variant="primary")
                yield Button("Stop the update", id="ustop", variant="error")
                yield Button("New update", id="unew")
                yield Button("Close", id="uclose")

    def on_mount(self) -> None:
        self.query_one("#udatasets").display = False
        self.load_datasets()
        self.set_interval(0.5, self.tick)
        self.tick()
        self.refresh_plan()

    @work(thread=True, exclusive=True, group="ud")
    def load_datasets(self) -> None:
        try:
            rows = updater.datasets()
        except Exception as e:
            self.app.call_from_thread(self.app.notify, str(e)[:200], severity="error")
            return
        self.app.call_from_thread(self.fill_datasets, rows)

    def fill_datasets(self, rows: list[dict]) -> None:
        self.all_jobs = rows
        self.query_one("#udatasets", SelectionList).add_options([Selection(f"{r['name']:<26} data to {r['last'] or '-':<10}  ~{progress.duration(r['expected_seconds'])}  {r['title']}", r["name"],
                                                                           initial_state=r["name"] in self.preset) for r in rows])
        if self.preset:
            self.query_one("#scope-pick", RadioButton).value = True
        self.refresh_plan()

    # --- the request
    def params(self) -> dict:
        pick = self.query_one("#scope-pick", RadioButton).value
        return {"datasets": list(self.query_one("#udatasets", SelectionList).selected) if pick else [], "only": self.query_one("#uonly", Input).value,
                "full": self.query_one("#ufull", Checkbox).value}

    def refresh_plan(self) -> None:
        box, p = self.query_one("#uplan", Static), self.params()
        start = self.query_one("#ustart", Button)
        if self.query_one("#scope-pick", RadioButton).value and not p["datasets"]:
            box.update(Text("Select at least one dataset (Space ticks, arrows move).", style=DIM))
            start.disabled = True
            return
        try:
            pl = updater.plan(p)
        except ValueError as e:
            box.update(Text(str(e), style=DOWN))
            start.disabled = True
            return
        start.disabled = False
        box.update(Text(f"{len(pl['jobs'])} dataset(s), about {progress.duration(pl['expected_seconds'])} (estimated from earlier runs)" + ("; an update is already running" if pl["running"] else "")
                        + f"      same as: dth update {' '.join(p['datasets'])}{' --full' if p['full'] else ''}".rstrip(), style=DIM))

    @on(RadioSet.Changed, "#uscope")
    def scope_changed(self, ev: RadioSet.Changed) -> None:
        self.query_one("#udatasets").display = self.query_one("#scope-pick", RadioButton).value
        self.refresh_plan()

    @on(SelectionList.SelectedChanged)
    def selection_changed(self, *_) -> None:
        self.refresh_plan()

    @on(Checkbox.Changed, "#ufull")
    def full_changed(self, *_) -> None:
        self.refresh_plan()

    @on(Input.Changed, "#uonly")
    def only_changed(self, *_) -> None:
        self.refresh_plan()

    # --- buttons
    @on(Button.Pressed, "#ustart")
    def start(self, *_) -> None:
        try:
            r = updater.start(self.params())
        except ValueError as e:
            self.app.notify(str(e), severity="error")
            return
        self.watching = r["job"]["id"]
        self.tick()

    @on(Button.Pressed, "#ustop")
    def stop(self, *_) -> None:
        r = updater.cancel(self.watching)
        self.app.notify(r["message"], severity="warning")

    @on(Button.Pressed, "#unew")
    def new(self, *_) -> None:
        self.watching = None
        self.tick()

    @on(Button.Pressed, "#uclose")
    def close_pressed(self, *_) -> None:
        self.action_close()

    def action_close(self) -> None:
        self.dismiss(self.watching)

    # --- progress
    def tick(self) -> None:
        running = progress.running()
        if running and not self.watching:
            self.watching = running["id"]
        st = progress.read(self.watching) if self.watching else None
        pick, run = self.query_one("#upick"), self.query_one("#urun")
        pick.display, run.display = st is None, st is not None
        is_active = bool(st) and st["state"] in ("running", "queued")
        self.query_one("#ustart").display = st is None
        self.query_one("#ustop").display = is_active
        self.query_one("#unew").display = st is not None and not is_active
        if st is None:
            self.query_one("#utitle", Static).update("Update data")
            return
        head = {"queued": "Starting ...", "running": "Updating data", "cancelled": "Update stopped", "failed": "Update failed"}.get(st["state"], "Update finished")
        failed, partial = st["failed_jobs"], st.get("partial_jobs", [])
        if st["state"] == "done" and (failed or partial):
            head = "Update finished with errors" if failed else "Update finished, but not complete"
        color = "bold " + (UP if st["state"] == "done" and not failed and not partial else DOWN if st["state"] in ("failed", "cancelled") or failed or partial else "")
        self.query_one("#utitle", Static).update(Text(head, style=color.strip()))
        self.query_one("#uhead", Static).update(Text(f"job {st['id']}   {'full history' if st['params'].get('full') else 'incremental'}"
                                                     + (f"   only {','.join(st['params']['only'])}" if st["params"].get("only") else ""), style=DIM))
        self.query_one("#ubar", ProgressBar).update(total=100, progress=st["percent"])
        sub = st.get("sub")
        where = "finishing: rebuilding the coverage stats" if st.get("job") == "stats" else (f"{st['job']} ({st['job_index']}/{st['jobs_total']})" if st.get("job") else "")
        d = Text(f"{st['percent']:.1f}%   {where}" + (f"   {sub['label'] + ' ' if sub['label'] else ''}{sub['done']:,}/{sub['total']:,}" if sub and st.get("job") != "stats" else "")
                 + f"   elapsed {progress.duration(st['elapsed'])}" + (f"   about {progress.duration(st['eta_seconds'])} left" if is_active and st.get("eta_seconds") is not None else ""))
        if st.get("error") and st["state"] == "failed":
            d.append(f"\n{st['error']}", style=DOWN)
        self.query_one("#udetail", Static).update(d)
        icons = {"done": ("✓", UP), "partial": ("!", DOWN), "failed": ("✗", DOWN), "running": ("…", "cyan"), "pending": ("·", DIM), "cancelled": ("■", DOWN)}
        t = Text()
        for j in st["jobs"]:
            ic, col = icons.get(j["status"], ("·", DIM))
            t.append(f"{ic} ", style=col)
            t.append(f"{j['name']:<28}", style="bold" if j["status"] == "running" else "")
            t.append((progress.duration(j["seconds"]) if j["status"] in progress.ENDED else f"~{progress.duration(j['expected'])}" if j["status"] == "pending" else "") + "\n", style=DIM)
            for m in j.get("missing", []):
                t.append(f"    missing {gaps.line(m)}\n", style=DOWN)
        self.query_one("#ujoblist", Static).update(t)
        self.query_one("#ulog", Static).update(Text("\n".join(l[:160] for l in st["tail"][-4:]), style=DIM))


TABS = [("datasets", "1 Datasets", DatasetsPane), ("sql", "2 SQL", SqlView)]


class DhApp(App):
    TITLE = "dth"
    CSS = """
    Pane { height: 1fr; }
    DataTable { height: 1fr; }
    #st-cols { height: 14; }
    #d-sql, #st-top, #ds-summary { height: auto; padding: 0 1; }
    #st-dist { height: auto; min-height: 4; padding: 0 1; }
    #sc-info { height: auto; max-height: 16; padding: 0 1; }
    #ds-domains { height: auto; padding: 0 1; }
    #ds-head { height: auto; padding: 0 1; }
    #dtabs { height: 1fr; }
    #ds-table { height: 1fr; }
    .bar { height: auto; }
    .bar Input { width: 1fr; }
    .bar Input.narrow { width: 24; }
    #sql-text { height: 8; }
    #sql-note, #st-note { padding: 1 2; }
    #d-note { padding: 0 1; }
    """
    BINDINGS = [Binding("q", "quit", "Quit"), Binding("r", "reload", "Reload"), Binding("u", "update", "Update data"), Binding("U", "update_one", "Update highlighted", show=False),
                Binding("slash", "search", "Search", key_display="/"), Binding("escape", "back", "List", show=False),
                Binding("f5", "run_sql", "Run SQL", show=False), Binding("ctrl+r", "run_sql", "Run SQL", show=False)] + [
        Binding(str(i + 1), f"tab('{t[0]}')", t[1][2:], show=False) for i, t in enumerate(TABS)]

    def compose(self) -> ComposeResult:
        yield Header()
        with TabbedContent(initial="datasets"):
            for tid, title, cls in TABS:
                with TabPane(title, id=tid):
                    yield cls()
        yield Footer()

    def on_mount(self) -> None:
        self.pane("datasets").ensure_loaded()
        self.focus_pane("datasets")
        self._updating: str | None = None
        self.set_interval(1.0, self.poll_update)
        self.poll_update()

    def poll_update(self) -> None:
        """Show a running update (started here, in the dashboard or in another terminal) in the header; when it ends, tell the user and reload."""
        running = progress.running()
        base = self.sub_title.split("   ")[0] if self.sub_title else ""
        if running:
            self._updating = running["id"]
            self.sub_title = f"{base}   updating data {running.get('percent', 0):.0f}%  (u)"
        elif self._updating:
            job, self._updating = progress.read(self._updating), None
            self.sub_title = base
            if job and job["state"] == "done":
                partial = job.get("partial_jobs", [])
                self.notify("Data update finished" + (f" with {len(job['failed_jobs'])} failed: {', '.join(job['failed_jobs'])}" if job["failed_jobs"] else "")
                            + (f", not complete: {', '.join(partial)}" if partial else ""), severity="warning" if job["failed_jobs"] or partial else "information")
                self.reload_all()
            elif job:
                self.notify(f"Data update {job['state']}", severity="warning")

    def reload_all(self) -> None:
        """The data changed: the dataset list reloads now, the SQL result the next time it is shown."""
        for tid, _, _ in TABS:
            self.pane(tid).loaded = False
        self.current().ensure_loaded()

    def action_update(self) -> None:
        if self.idle:
            self.push_screen(UpdateScreen())

    def action_update_one(self) -> None:
        if self.idle and self.base.query_one(TabbedContent).active == "datasets":
            tid = self.pane("datasets").highlighted()
            self.push_screen(UpdateScreen([tid] if tid else None))

    @property
    def base(self):
        """The screen the tabs live on (a dataset or the update window may be on top of it)."""
        return self.screen_stack[0]

    @property
    def idle(self) -> bool:
        """True when nothing covers the tabs: the app-level keys (tabs, reload, search) only act then."""
        return len(self.screen_stack) == 1

    def pane(self, tid: str) -> Pane:
        return self.base.query_one(f"#{tid}", TabPane).query_one(Pane)

    def current(self) -> Pane:
        return self.pane(self.base.query_one(TabbedContent).active)

    @on(TabbedContent.TabActivated)
    def activated(self, ev: TabbedContent.TabActivated) -> None:
        if ev.tabbed_content.id == "dtabs":
            return
        self.sub_title = ev.tab.label.plain[2:] if hasattr(ev.tab.label, "plain") else ""
        try:
            p = self.pane(ev.pane.id)
        except (NoMatches, IndexError):  # the tabs are being built or torn down
            return
        p.ensure_loaded()
        self.call_after_refresh(self.focus_pane, ev.pane.id)

    def focus_pane(self, tid: str) -> None:
        """Focus the list of a tab, but only while it is still the shown one (focusing a hidden tab's widget would switch back to it)."""
        if self.idle and self.base.query_one(TabbedContent).active == tid:
            self.pane(tid).focus_main()

    def action_tab(self, tid: str) -> None:
        if self.idle:
            self.base.query_one(TabbedContent).active = tid

    def action_reload(self) -> None:
        if self.idle:
            self.current().load()

    def action_search(self) -> None:
        if self.idle:
            self.current().focus_search()

    def action_back(self) -> None:
        if self.idle:
            self.current().focus_main()

    def action_run_sql(self) -> None:
        if self.idle and self.base.query_one(TabbedContent).active == "sql":
            self.pane("sql").run_query()


def run() -> int:
    import sys

    if not sys.stdout.isatty() or not sys.stdin.isatty():
        raise SystemExit("dth tui needs an interactive terminal (for scripts use: dth api, dth sql, dth get)")
    DhApp().run()
    return 0
