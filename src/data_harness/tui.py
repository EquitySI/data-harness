"""`dh tui`: the data lake in a terminal window. Keyboard and mouse; nothing to configure.

    1 Overview   2 Watch   3 Markets   4 Find   5 Macro   6 Catalog   7 SQL        q quit   r reload   / search   Esc back to the list
    Enter on a price, a market or a series opens a chart (1-6 range, l log scale); Enter on a market lists its instruments.

It reads through the same read-only JSON layer as `dh api`, the dashboard and the CLI views (data_harness.api), in this process.
"""

from __future__ import annotations

import math
import re
import time
from datetime import date, timedelta

from rich.text import Text
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.css.query import NoMatches
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, DataTable, Footer, Header, Input, ProgressBar, RadioButton, RadioSet, SelectionList, Static, TabbedContent, TabPane, TextArea
from textual.widgets.selection_list import Selection

from . import api, progress, updater
from .explore import _fmt, area_rows, spark

RANGES = [("1M", 31), ("6M", 183), ("1Y", 366), ("5Y", 1830), ("10Y", 3660), ("Max", 0)]
UP, DOWN, DIM = "green", "red", "grey50"


def fetch(endpoint: str, params: dict | None = None):
    r = api.call(endpoint, params or {})
    if not r["ok"]:
        raise RuntimeError(r["error"])
    return r["data"]


def pct_text(x: float | None) -> Text:
    if x is None:
        return Text("-", style=DIM, justify="right")
    return Text(f"{x:+.2f}%", style=UP if x > 0 else DOWN if x < 0 else DIM, justify="right")


def num_text(x, style: str = "") -> Text:
    return Text("" if x is None else (f"{x:,}" if isinstance(x, int) else _fmt(x)), style=style, justify="right")


def fill(table: DataTable, columns: list[str], rows: list[list], right: set[str] = frozenset()) -> None:
    """Replace the content of a DataTable. Cells may be str or Text; columns named in `right` are right-aligned."""
    table.clear(columns=True)
    table.add_columns(*[Text(c, justify="right") if c in right else c for c in columns])
    for i, r in enumerate(rows):
        table.add_row(*[("" if c is None else Text(str(c), justify="right") if columns[j] in right and not isinstance(c, Text) else c) for j, c in enumerate(r)], key=str(i))


class ChartScreen(ModalScreen):
    """A price or macro series as an area chart in the terminal."""

    BINDINGS = [Binding("escape", "dismiss", "Close"), Binding("q", "dismiss", "Close"), Binding("l", "toggle_log", "Log scale")] + [
        Binding(str(i + 1), f"set_range({i})", r[0]) for i, r in enumerate(RANGES)]
    DEFAULT_CSS = """
    ChartScreen { align: center middle; }
    #box { width: 96%; height: 92%; border: round $primary; background: $surface; padding: 0 1; }
    #title { text-style: bold; }
    #chart { height: 1fr; }
    """

    def __init__(self, spec: dict, title: str):
        super().__init__()
        self.spec, self.title_text, self.range_i, self.logscale = spec, title, 3, False
        self.dates: list[str] = []
        self.vals: list[float | None] = []
        self.error: str | None = None

    def compose(self) -> ComposeResult:
        with Vertical(id="box"):
            yield Static(self.title_text, id="title")
            yield Static("loading ...", id="stats")
            yield Static("", id="chart")
            yield Static("", id="hint")

    def on_mount(self) -> None:
        self.load()

    def _start(self) -> str | None:
        days = RANGES[self.range_i][1]
        return (date.today() - timedelta(days=days)).isoformat() if days else None

    @work(thread=True, exclusive=True)
    def load(self) -> None:
        try:
            if self.spec.get("series_id"):
                d = fetch("macro", {"series_id": self.spec["series_id"], "start": self._start()})
                dates, vals = d["series"]["dates"], d["series"]["value"]
            else:
                s = fetch("series", {"table": self.spec["table"], "market": self.spec["market"], "symbol": self.spec["symbol"], "columns": "close",
                                     "start": self._start(), "max_points": 3000})
                dates, vals = s["dates"], s["close"]
        except Exception as e:  # shown in the window
            self.app.call_from_thread(self._set, [], [], str(e))
            return
        self.app.call_from_thread(self._set, dates, vals, None)

    def _set(self, dates, vals, error) -> None:
        self.dates, self.vals, self.error = dates, vals, error
        self.draw()

    def on_resize(self) -> None:
        if self.dates:
            self.draw()

    def draw(self) -> None:
        chart, stats, hint = self.query_one("#chart", Static), self.query_one("#stats", Static), self.query_one("#hint", Static)
        hint.update(Text("  ".join(f"{i + 1} {r[0]}" + ("*" if i == self.range_i else "") for i, r in enumerate(RANGES)) + "    l log scale" + ("*" if self.logscale else "") +
                         "    Esc close", style=DIM))
        if self.error:
            stats.update(Text(self.error, style=DOWN))
            chart.update("")
            return
        pts = [(d, v) for d, v in zip(self.dates, self.vals) if v is not None and (not self.logscale or v > 0)]
        if not pts:
            stats.update(Text("no data in this range", style=DIM))
            chart.update("")
            return
        vals = [v for _, v in pts]
        t = [math.log(v) for v in vals] if self.logscale else vals
        width = max(20, chart.size.width - 14)
        height = max(5, chart.size.height - 3)
        rows = area_rows(t, width, height)
        lo, hi = min(vals), max(vals)
        color = UP if vals[-1] >= vals[0] else DOWN
        out = Text()
        for i, row in enumerate(rows):
            lab = _fmt(hi) if i == 0 else _fmt(lo) if i == height - 1 else _fmt(math.exp((math.log(lo) + math.log(hi)) / 2) if self.logscale else (lo + hi) / 2) if i == height // 2 else ""
            out.append(f"{lab:>12} │", style=DIM)
            out.append(row, style=color)
            out.append("\n")
        n = len(rows[0])
        out.append(f"{'':>12} └{'─' * n}\n", style=DIM)
        out.append(f"{'':>13}{pts[0][0][:10]}{pts[-1][0][:10]:>{max(1, n - 10)}}", style=DIM)
        chart.update(out)
        chg = (vals[-1] / vals[0] - 1) * 100 if vals[0] else None
        s = Text(f"{len(pts):,} points   last {_fmt(vals[-1])}   min {_fmt(lo)}   max {_fmt(hi)}   change ")
        s.append_text(pct_text(chg))
        stats.update(s)

    def action_set_range(self, i: int) -> None:
        self.range_i = i
        self.query_one("#stats", Static).update("loading ...")
        self.load()

    def action_toggle_log(self) -> None:
        self.logscale = not self.logscale
        self.draw()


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


class OverviewPane(Pane):
    def compose(self) -> ComposeResult:
        with VerticalScroll():
            yield Static("reading the lake ...", id="ov-text")
            yield DataTable(id="ov-domains", cursor_type="row", zebra_stripes=True)

    @work(thread=True, exclusive=True)
    def load(self) -> None:
        try:
            o, q = fetch("overview"), fetch("quality")
        except Exception as e:
            self.app.call_from_thread(self.fail, e)
            return
        self.app.call_from_thread(self.show, o, q)

    def show(self, o: dict, q: dict) -> None:
        c = o["counts"]
        t = Text()
        t.append("data-harness  ", style="bold")
        t.append(f"{o['tables_with_data']}/{o['tables']} tables   {o['rows']:,} rows   {o['mb']:,.0f} MB   {o['markets']} markets   {o['data_home']}\n")
        t.append(f"  stocks {c['equities']:,}   indices {c['indices']:,}   ETFs {c['etfs']:,}   FX {c['fx_pairs']:,}   futures {c['futures']:,}   crypto {c['crypto']:,}   "
                 f"macro series {c['macro_series']:,}\n")
        t.append("  sources by trust: " + ", ".join(f"{k} {v}" for k, v in sorted(o["trust"].items(), key=lambda kv: -kv[1])) + "\n")
        stale = [f for f in q["freshness"] if f["stale"]]
        if stale:
            t.append(f"\n  {len(stale)} stale table(s): " + ", ".join(f"{f['table']} ({f['age_days']}d)" for f in stale) + "   -> dh update\n", style=DOWN)
        else:
            t.append("\n  every table is within its expected cadence\n", style=UP)
        v = q.get("validate")
        if v:
            t.append(f"  last dh validate: {v['errors']} errors, {v['warnings']} warnings ({v['generated_at'][:16].replace('T', ' ')} UTC)\n", style=DIM)
        t.append("\n  keys: 2 watch   3 markets   4 find a ticker   5 macro series   6 catalog   7 SQL   q quit\n", style=DIM)
        self.query_one("#ov-text", Static).update(t)
        fill(self.query_one("#ov-domains", DataTable), ["domain", "tables", "rows", "MB"], [[d["domain"], d["tables"], f"{d['rows']:,}", f"{d['mb']:,.1f}"] for d in o["domains"]],
             right={"tables", "rows", "MB"})


class WatchPane(Pane):
    items: dict[str, dict]

    def compose(self) -> ComposeResult:
        yield DataTable(id="watch-table", cursor_type="row", zebra_stripes=True)
        yield Static(Text("Enter: chart    r: reload", style=DIM))

    @work(thread=True, exclusive=True)
    def load(self) -> None:
        try:
            w = fetch("watch")
        except Exception as e:
            self.app.call_from_thread(self.fail, e)
            return
        self.app.call_from_thread(self.show, w)

    def show(self, groups: list[dict]) -> None:
        tb = self.query_one("#watch-table", DataTable)
        tb.clear(columns=True)
        tb.add_columns("", "last", *[Text(c, justify="right") for c in ("1d", "1w", "1m", "ytd", "1y")], "date", "trend")
        self.items = {}
        for gi, g in enumerate(groups):
            tb.add_row(Text(g["group"], style="bold underline"), key=f"h{gi}")
            for ii, it in enumerate(g["items"]):
                key = f"i{gi}.{ii}"
                self.items[key] = it
                tb.add_row("  " + it["label"], num_text(it["last"]), pct_text(it["d1"]), pct_text(it["w1"]), pct_text(it["m1"]), pct_text(it["ytd"]), pct_text(it["y1"]),
                           str(it["date"])[:10], Text(spark(it["spark"], 18), style=UP if it["spark"][-1] >= it["spark"][0] else DOWN), key=key)

    @on(DataTable.RowSelected, "#watch-table")
    def chosen(self, ev: DataTable.RowSelected) -> None:
        it = getattr(self, "items", {}).get(ev.row_key.value)
        if it:
            self.app.push_screen(ChartScreen({"table": it["table"], "market": it["market"], "symbol": it["symbol"]}, f"{it['label']}  ({it['symbol']}, {it['table']})"))


class MarketsPane(Pane):
    rows: list[dict] = []

    def compose(self) -> ComposeResult:
        yield Input(placeholder="filter by country or code ...  (Enter on a row lists its instruments)", id="mk-q")
        yield DataTable(id="mk-table", cursor_type="row", zebra_stripes=True)

    @work(thread=True, exclusive=True)
    def load(self) -> None:
        try:
            m = fetch("markets")
        except Exception as e:
            self.app.call_from_thread(self.fail, e)
            return
        self.rows = m
        self.app.call_from_thread(self.show)

    @on(Input.Changed, "#mk-q")
    def show(self, *_) -> None:
        q = self.query_one("#mk-q", Input).value.strip().lower()
        self.shown = [m for m in self.rows if not q or q in (m["name"] + " " + m["market"]).lower()]
        cols = ["market", "name", "stocks", "indices", "ETFs", "fundamentals", "macro", "first", "last"]
        fill(self.query_one("#mk-table", DataTable), cols, [[m["market"], m["name"], m.get("equities") or "", m.get("indices") or "", m.get("etfs") or "",
                                                              m.get("fundamentals") or "", m.get("macro_series") or "", str(m["first"] or "")[:10], str(m["last"] or "")[:10]]
                                                             for m in self.shown], right={"stocks", "indices", "ETFs", "fundamentals", "macro"})

    @on(DataTable.RowSelected, "#mk-table")
    def chosen(self, ev: DataTable.RowSelected) -> None:
        m = self.shown[int(ev.row_key.value)]
        self.app.find(market=m["market"])


class SearchPane(Pane):
    """Shared by Find (instruments) and Macro (series): a query box, a market box and a result table."""

    kind = "instruments"
    hint = ""

    def compose(self) -> ComposeResult:
        with Horizontal(classes="bar"):
            yield Input(placeholder=self.hint, id=f"{self.kind}-q")
            yield Input(placeholder="market, e.g. us", id=f"{self.kind}-m", classes="narrow")
        yield DataTable(id=f"{self.kind}-table", cursor_type="row", zebra_stripes=True)
        yield Static("", id=f"{self.kind}-note")

    def load(self) -> None:
        self.search()

    @on(Input.Changed)
    def changed(self, ev: Input.Changed) -> None:
        if ev.input.id in (f"{self.kind}-q", f"{self.kind}-m"):
            if getattr(self, "_t", None):
                self._t.stop()
            self._t = self.set_timer(0.3, self.search)

    @on(Input.Submitted)
    def submitted(self, ev: Input.Submitted) -> None:
        self.search()
        self.focus_main()

    def params(self) -> dict:
        return {"q": self.query_one(f"#{self.kind}-q", Input).value.strip(), "market": self.query_one(f"#{self.kind}-m", Input).value.strip().lower() or None}

    def set_market(self, market: str, q: str = "") -> None:
        self.query_one(f"#{self.kind}-m", Input).value = market
        self.query_one(f"#{self.kind}-q", Input).value = q
        self.loaded = True
        self.search()

    @work(thread=True, exclusive=True)
    def search(self) -> None:
        p = self.params()
        try:
            r = fetch("instruments", {**p, "limit": 300}) if self.kind == "instruments" else fetch("macro_list", {**p, "limit": 300})
        except Exception as e:
            self.app.call_from_thread(self.fail, e)
            return
        self.app.call_from_thread(self.show, r)

    def show(self, r) -> None:
        tb = self.query_one(f"#{self.kind}-table", DataTable)
        if self.kind == "instruments":
            self.results = r
            fill(tb, ["class", "market", "symbol", "name", "exchange", "currency", "prices"], [[i["asset_class"], i["market"], i["symbol"], i["name"] or "", i["exchange"] or "",
                                                                                              i["currency"] or "", "yes" if i["table"] else "-"] for i in r])
            note = f"{len(r)} instruments (up to 300 shown)  -  Enter: chart"
        else:
            self.results = r["series"]
            fill(tb, ["series_id", "name", "freq", "unit", "source"], [[s["series_id"], s["name"], s["frequency"], s["unit"] or "", s["source"]] for s in r["series"]])
            note = f"{r['total']:,} series match" + (" (300 shown, narrow the search)" if r["total"] > 300 else "") + "  -  Enter: chart"
        self.query_one(f"#{self.kind}-note", Static).update(Text(note, style=DIM))

    @on(DataTable.RowSelected)
    def chosen(self, ev: DataTable.RowSelected) -> None:
        if ev.data_table.id != f"{self.kind}-table":
            return
        r = self.results[int(ev.row_key.value)]
        if self.kind == "instruments":
            if not r["table"]:
                self.app.notify(f"{r['symbol']} has no price series in the lake", severity="warning")
                return
            self.app.push_screen(ChartScreen({"table": r["table"], "market": r["market"], "symbol": r["symbol"]}, f"{r['symbol']}  {r['name'] or ''}  ({r['table']}, {r['market']})"))
        else:
            self.app.push_screen(ChartScreen({"series_id": r["series_id"]}, f"{r['series_id']}  {r['name']}  [{r['unit'] or ''}]"))


class FindPane(SearchPane):
    kind, hint = "instruments", "search a ticker, name, sector ...  (stocks, indices, ETFs, FX, futures, crypto)"


class MacroPane(SearchPane):
    kind, hint = "macro", "search series: unemployment, brent, policy rate ..."


class CatalogPane(Pane):
    tables: list[dict] = []

    def compose(self) -> ComposeResult:
        yield Input(placeholder="filter tables ...", id="cat-q")
        with Horizontal():
            yield DataTable(id="cat-table", cursor_type="row", zebra_stripes=True)
            with VerticalScroll(id="cat-side"):
                yield Static("highlight a table to read its description, key, caveats and columns", id="cat-detail")

    @work(thread=True, exclusive=True)
    def load(self) -> None:
        try:
            t = fetch("tables")
        except Exception as e:
            self.app.call_from_thread(self.fail, e)
            return
        self.tables = t
        self.app.call_from_thread(self.show)

    @on(Input.Changed, "#cat-q")
    def show(self, *_) -> None:
        q = self.query_one("#cat-q", Input).value.strip().lower()
        self.shown = [t for t in self.tables if not q or q in f"{t['id']} {t['title']} {t['domain']} {' '.join(t['tags'])}".lower()]
        fill(self.query_one("#cat-table", DataTable), ["table", "domain", "rows", "from", "to"],
             [[t["id"], t["domain"], f"{t['rows']:,}", str(t["from"] or "")[:10], str(t["to"] or "")[:10]] for t in self.shown], right={"rows"})

    @on(DataTable.RowHighlighted, "#cat-table")
    def highlighted(self, ev: DataTable.RowHighlighted) -> None:
        if ev.row_key is not None and ev.row_key.value is not None and int(ev.row_key.value) < len(self.shown):
            self.detail(self.shown[int(ev.row_key.value)]["id"])

    @work(thread=True, exclusive=True, group="detail")
    def detail(self, tid: str) -> None:
        time.sleep(0.15)  # skip rows the cursor only passes over
        try:
            d = fetch("table", {"id": tid})
        except Exception as e:
            self.app.call_from_thread(self.fail, e)
            return
        self.app.call_from_thread(self.render_detail, d)

    def render_detail(self, d: dict) -> None:
        t = Text()
        t.append(f"{d['id']}\n", style="bold")
        t.append(re.sub(r"\n(?!\n)", " ", d["description"]).strip() + "\n\n")
        t.append("key        ", style=DIM)
        t.append(", ".join(d["grain"]) + "\n")
        t.append("time       ", style=DIM)
        t.append(f"{d['time'].get('column') or 'none'} ({d['time'].get('kind')})\n")
        t.append("stored     ", style=DIM)
        t.append(f"{d['path']}   {d['rows']:,} rows, {d['mb']} MB\n")
        t.append("sources    ", style=DIM)
        for s in d["sources"]:
            t.append(f"{s['id']} ", style="")
            t.append(f"[{s['trust']}]  ", style=UP if s["trust"] == "official" else "yellow" if s["trust"] == "aggregator" else DIM)
        t.append("\n")
        if d["caveats"]:
            t.append("\ncaveats\n", style="bold")
            for c in d["caveats"]:
                t.append(f"  - {c}\n")
        t.append("\ncolumns\n", style="bold")
        for c in d["columns"]:
            t.append(f"  {c['name']:<24}", style="cyan" if c["key"] else "")
            t.append(f"{c['type']:<10}", style=DIM)
            t.append(f"{re.sub(chr(10), ' ', c['desc'] or '')[:60]}\n")
        t.append(f"\ndh describe {d['id']}   dh sample {d['id']} -n 5\n", style=DIM)
        self.query_one("#cat-detail", Static).update(t)


class SqlPane(Pane):
    def compose(self) -> ComposeResult:
        yield TextArea("select market, count(distinct symbol) as stocks\nfrom equity_ohlcv_1d group by 1 order by 2 desc", id="sql-text", language="sql")
        with Horizontal(classes="bar"):
            yield Button("Run (F5)", id="sql-run", variant="primary")
            yield Static("", id="sql-note")
        yield DataTable(id="sql-table", cursor_type="row", zebra_stripes=True)

    def load(self) -> None:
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
        numeric = {c["name"] for c in r["columns"] if re.search(r"int|float|double|decimal", c["type"], re.I)}
        fill(self.query_one("#sql-table", DataTable), cols, [[v if isinstance(v, str) or v is None else (f"{v:,}" if isinstance(v, int) else _fmt(v) if isinstance(v, float) else str(v))
                                                              for v in (row[c] for c in cols)] for row in r["rows"]], right=numeric)
        self.query_one("#sql-note", Static).update(Text(f"{r['returned']:,} rows" + (" (first 1000)" if r["truncated"] else "") + f"  {secs * 1000:.0f} ms   read-only: one SELECT / WITH / DESCRIBE ...", style=DIM))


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

    def __init__(self):
        super().__init__()
        self.watching: str | None = None
        self.all_jobs: list[dict] = []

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
        self.query_one("#udatasets", SelectionList).add_options([Selection(f"{r['name']:<26} data to {r['last'] or '-':<10}  ~{progress.duration(r['expected_seconds'])}  {r['title']}", r["name"]) for r in rows])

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
                        + f"      same as: dh update {' '.join(p['datasets'])}{' --full' if p['full'] else ''}".rstrip(), style=DIM))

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
        if st["state"] == "done" and st["failed_jobs"]:
            head = "Update finished with errors"
        color = "bold " + (UP if st["state"] == "done" and not st["failed_jobs"] else DOWN if st["state"] in ("failed", "cancelled") or st["failed_jobs"] else "")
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
        icons = {"done": ("✓", UP), "failed": ("✗", DOWN), "running": ("…", "cyan"), "pending": ("·", DIM), "cancelled": ("■", DOWN)}
        t = Text()
        for j in st["jobs"]:
            ic, col = icons.get(j["status"], ("·", DIM))
            t.append(f"{ic} ", style=col)
            t.append(f"{j['name']:<28}", style="bold" if j["status"] == "running" else "")
            t.append((progress.duration(j["seconds"]) if j["status"] in ("done", "failed") else f"~{progress.duration(j['expected'])}" if j["status"] == "pending" else "") + "\n", style=DIM)
        self.query_one("#ujoblist", Static).update(t)
        self.query_one("#ulog", Static).update(Text("\n".join(l[:160] for l in st["tail"][-4:]), style=DIM))


TABS = [("overview", "1 Overview", OverviewPane), ("watch", "2 Watch", WatchPane), ("markets", "3 Markets", MarketsPane), ("find", "4 Find", FindPane),
        ("macro", "5 Macro", MacroPane), ("catalog", "6 Catalog", CatalogPane), ("sql", "7 SQL", SqlPane)]


class DhApp(App):
    TITLE = "data-harness"
    CSS = """
    Pane { height: 1fr; }
    DataTable { height: 1fr; }
    .bar { height: auto; }
    .bar Input { width: 1fr; }
    .bar Input.narrow { width: 24; }
    #cat-table { width: 56%; }
    #cat-side { width: 1fr; padding: 0 1; border-left: tall $primary 30%; }
    #sql-text { height: 8; }
    #sql-note { padding: 1 2; }
    #ov-domains { height: auto; max-height: 14; }
    """
    BINDINGS = [Binding("q", "quit", "Quit"), Binding("r", "reload", "Reload"), Binding("u", "update", "Update data"), Binding("slash", "search", "Search", key_display="/"), Binding("escape", "back", "List", show=False),
                Binding("f5", "run_sql", "Run SQL", show=False), Binding("ctrl+r", "run_sql", "Run SQL", show=False)] + [
        Binding(str(i + 1), f"tab('{t[0]}')", t[1][2:], show=False) for i, t in enumerate(TABS)]

    def compose(self) -> ComposeResult:
        yield Header()
        with TabbedContent(initial="overview"):
            for tid, title, cls in TABS:
                with TabPane(title, id=tid):
                    yield cls()
        yield Footer()

    def on_mount(self) -> None:
        self.pane("overview").ensure_loaded()
        self.focus_pane("overview")
        self._updating: str | None = None
        self.set_interval(1.0, self.poll_update)
        self.poll_update()

    def poll_update(self) -> None:
        """Show a running update (started here, in the dashboard or in another terminal) in the header; when it ends, tell the user and reload the tabs."""
        running = progress.running()
        base = self.sub_title.split("   ")[0] if self.sub_title else ""
        if running:
            self._updating = running["id"]
            self.sub_title = f"{base}   updating data {running.get('percent', 0):.0f}%  (u)"
        elif self._updating:
            job, self._updating = progress.read(self._updating), None
            self.sub_title = base
            if job and job["state"] == "done":
                self.notify("Data update finished" + (f" with {len(job['failed_jobs'])} failed: {', '.join(job['failed_jobs'])}" if job["failed_jobs"] else ""),
                            severity="warning" if job["failed_jobs"] else "information")
                self.reload_all()
            elif job:
                self.notify(f"Data update {job['state']}", severity="warning")

    def reload_all(self) -> None:
        """The data changed: every tab reloads the next time it is shown (the current one now)."""
        for tid, _, _ in TABS:
            self.pane(tid).loaded = False
        self.current().ensure_loaded()

    def action_update(self) -> None:
        if self.idle:
            self.push_screen(UpdateScreen())

    @property
    def base(self):
        """The screen the tabs live on (a chart window may be on top of it)."""
        return self.screen_stack[0]

    @property
    def idle(self) -> bool:
        """True when no chart window covers the tabs: the app-level keys (tabs, reload, search) only act then."""
        return len(self.screen_stack) == 1

    def pane(self, tid: str) -> Pane:
        return self.base.query_one(f"#{tid}", TabPane).query_one(Pane)

    def current(self) -> Pane:
        return self.pane(self.base.query_one(TabbedContent).active)

    @on(TabbedContent.TabActivated)
    def activated(self, ev: TabbedContent.TabActivated) -> None:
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

    def find(self, market: str = "", q: str = "") -> None:
        """Open the Find tab on a market (used by the Markets tab)."""
        self.action_tab("find")
        self.pane("find").set_market(market, q)


def run() -> int:
    import sys

    if not sys.stdout.isatty() or not sys.stdin.isatty():
        raise SystemExit("dh tui needs an interactive terminal (for scripts use: dh api, dh sql, dh get)")
    DhApp().run()
    return 0
