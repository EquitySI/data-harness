"""`dh tui`: the chart renderer (no lake needed) and the terminal UI driven headless (needs the lake)."""
import asyncio

import pytest
from textual.widgets import DataTable, Static, TabbedContent

from data_harness import explore, tui
from data_harness.paths import DATA_DIR

needs_lake = pytest.mark.skipif(not (DATA_DIR / "prices").exists(), reason="no data in this checkout")


# ---- area chart (shared by `dh plot` and the TUI)
def test_area_rows_shape():
    rows = explore.area_rows([1, 2, 3, 4, 5], width=10, height=4)
    assert len(rows) == 4 and all(len(r) == 5 for r in rows)      # narrower than the width: one column per value


def test_area_rows_resamples_long_series():
    rows = explore.area_rows(list(range(1000)), width=50, height=6)
    assert len(rows) == 6 and all(len(r) == 50 for r in rows)


def test_area_rows_rising_series_fills_more_to_the_right():
    rows = explore.area_rows([1, 2, 3, 4, 5, 6, 7, 8], width=8, height=5)
    filled = [sum(r[i] != " " for r in rows) for i in range(8)]
    assert filled == sorted(filled) and filled[0] >= 1 and filled[-1] == 5   # the lowest value keeps a sliver, the highest reaches the top


def test_area_rows_constant_series_does_not_divide_by_zero():
    assert explore.area_rows([3.0] * 20, width=20, height=4)


def test_tui_needs_a_terminal(capsys):
    with pytest.raises(SystemExit) as e:
        tui.run()
    assert "interactive terminal" in str(e.value)


# ---- the UI itself, headless
async def _settle(app, pilot, wait=0.4):
    await pilot.pause()
    await app.workers.wait_for_complete()
    await pilot.pause(wait)
    await app.workers.wait_for_complete()


@needs_lake
def test_every_tab_loads_and_keys_switch_tabs():
    async def go():
        app = tui.DhApp()
        async with app.run_test(size=(140, 40)) as pilot:
            await _settle(app, pilot)
            assert app.pane("overview").query_one("#ov-domains", DataTable).row_count >= 5
            for key, tid, table, minimum in [("2", "watch", "#watch-table", 10), ("3", "markets", "#mk-table", 100), ("4", "find", "#instruments-table", 50),
                                             ("5", "macro", "#macro-table", 50), ("6", "catalog", "#cat-table", 30), ("7", "sql", "#sql-table", 5)]:
                await pilot.press(key)
                await _settle(app, pilot)
                assert app.base.query_one(TabbedContent).active == tid
                assert app.pane(tid).query_one(table, DataTable).row_count >= minimum, tid
            await pilot.press("1")
            await _settle(app, pilot)
            assert app.base.query_one(TabbedContent).active == "overview"
    asyncio.run(go())


@needs_lake
def test_chart_opens_ranges_log_and_ignores_tab_keys():
    async def go():
        app = tui.DhApp()
        async with app.run_test(size=(140, 40)) as pilot:
            await _settle(app, pilot)
            await pilot.press("2")
            await _settle(app, pilot)
            await pilot.press("down", "enter")                      # first item under the first group header
            await _settle(app, pilot, 0.8)
            chart = app.screen
            assert isinstance(chart, tui.ChartScreen) and chart.dates and not chart.error
            first = chart.query_one("#chart", Static).render()
            assert "│" in str(first)
            await pilot.press("l")
            await _settle(app, pilot)
            assert chart.logscale
            await pilot.press("6")                                  # Max range
            await _settle(app, pilot, 0.8)
            assert chart.range_i == 5 and chart.dates
            await pilot.press("7", "r", "slash")                    # app-level keys must do nothing under a chart
            await _settle(app, pilot)
            assert isinstance(app.screen, tui.ChartScreen)
            await pilot.press("escape")
            await _settle(app, pilot)
            assert not isinstance(app.screen, tui.ChartScreen) and app.base.query_one(TabbedContent).active == "watch"
    asyncio.run(go())


@needs_lake
def test_market_enter_opens_find_filtered_and_sql_runs():
    async def go():
        app = tui.DhApp()
        async with app.run_test(size=(140, 40)) as pilot:
            await _settle(app, pilot)
            await pilot.press("3")
            await _settle(app, pilot)
            tb = app.pane("markets").query_one("#mk-table", DataTable)
            code = app.pane("markets").shown[0]["market"]
            await pilot.press("enter")
            await _settle(app, pilot, 0.8)
            assert app.base.query_one(TabbedContent).active == "find"
            rows = app.pane("find").results
            assert rows and {r["market"] for r in rows} == {code} and tb.row_count > 0
            await pilot.press("7")
            await _settle(app, pilot, 0.8)
            note = str(app.pane("sql").query_one("#sql-note", Static).render())
            assert "rows" in note
    asyncio.run(go())


@needs_lake
def test_sql_pane_reports_a_rejected_statement():
    async def go():
        app = tui.DhApp()
        async with app.run_test(size=(140, 40)) as pilot:
            await _settle(app, pilot)
            await pilot.press("7")
            await _settle(app, pilot)
            from textual.widgets import TextArea
            app.pane("sql").query_one("#sql-text", TextArea).text = "drop table instruments"
            app.pane("sql").run_query()
            await _settle(app, pilot)
            assert "read-only" in str(app.pane("sql").query_one("#sql-note", Static).render())
    asyncio.run(go())


# ---- the update window (a fake job file stands in for the downloader: nothing is downloaded)
import json  # noqa: E402

from data_harness import progress, updater  # noqa: E402


@pytest.fixture()
def jobs(tmp_path, monkeypatch):
    d = tmp_path / "jobs"
    d.mkdir()
    monkeypatch.setattr(progress, "JOBS_DIR", d)
    monkeypatch.setattr(progress, "LOCK_FILE", d / "update.lock")
    return d


def write_job(jobs_dir, state="running", percent=41.5, job="index_ohlcv_1d"):
    d = {"id": "20261110T100000-0001", "state": state, "params": {"datasets": [], "skill": None, "only": [], "full": False}, "pid": __import__("os").getpid(), "percent": percent,
         "job": job if state == "running" else None, "job_index": 2, "jobs_total": 3, "sub": {"done": 80, "total": 120, "label": "yahoo"} if state == "running" else None,
         "jobs": [{"name": "equity_ohlcv_1d", "status": "done", "seconds": 12.0, "expected": 60}, {"name": "index_ohlcv_1d", "status": "running" if state == "running" else "done", "seconds": 0, "expected": 60},
                  {"name": "fx_ohlcv_1d", "status": "pending", "seconds": 0, "expected": 30}], "message": "x", "tail": ["yahoo 80/120: 40/40 symbols ok"], "elapsed": 95.0,
         "eta_seconds": 210, "error": None, "failed_jobs": [], "finished_at": None}
    (jobs_dir / f"{d['id']}.json").write_text(json.dumps(d))
    if state == "running":
        progress.LOCK_FILE.write_text(json.dumps({"pid": d["pid"], "job": d["id"]}))
    else:
        progress.LOCK_FILE.unlink(missing_ok=True)
    return d


@needs_lake
def test_u_opens_the_update_window_and_shows_a_plan(jobs):
    async def go():
        app = tui.DhApp()
        async with app.run_test(size=(140, 40)) as pilot:
            await _settle(app, pilot)
            await pilot.press("u")
            await _settle(app, pilot)
            scr = app.screen
            assert isinstance(scr, tui.UpdateScreen)
            assert "dataset(s)" in str(scr.query_one("#uplan", Static).render())
            assert scr.query_one("#upick").display and not scr.query_one("#urun").display
            assert not scr.query_one("#ustart").disabled
            await pilot.press("escape")
            await _settle(app, pilot)
            assert not isinstance(app.screen, tui.UpdateScreen)
    asyncio.run(go())


@needs_lake
def test_choosing_datasets_needs_a_selection_and_start_goes_to_the_run_view(jobs, monkeypatch):
    started = []

    def fake_start(params):
        started.append(params)
        return {"started": True, "job": write_job(jobs)}

    monkeypatch.setattr(updater, "start", fake_start)

    async def go():
        from textual.widgets import RadioButton, SelectionList

        app = tui.DhApp()
        async with app.run_test(size=(140, 40)) as pilot:
            await _settle(app, pilot)
            await pilot.press("u")
            await _settle(app, pilot)
            scr = app.screen
            scr.query_one("#scope-pick", RadioButton).value = True
            await _settle(app, pilot)
            assert scr.query_one("#udatasets").display and scr.query_one("#ustart").disabled       # nothing ticked yet
            scr.query_one("#udatasets", SelectionList).select("fx_ohlcv_1d")
            await _settle(app, pilot)
            assert not scr.query_one("#ustart").disabled
            scr.start()
            await _settle(app, pilot, 0.8)
            assert started == [{"datasets": ["fx_ohlcv_1d"], "only": "", "full": False}]
            assert scr.query_one("#urun").display and scr.query_one("#ustop").display and not scr.query_one("#ustart").display
            assert scr.query_one("#ubar").progress == pytest.approx(41.5)
            assert "index_ohlcv_1d (2/3)" in str(scr.query_one("#udetail", Static).render())
    asyncio.run(go())


@needs_lake
def test_an_update_started_elsewhere_shows_in_the_header_and_reloads_when_done(jobs):
    async def go():
        app = tui.DhApp()
        async with app.run_test(size=(140, 40)) as pilot:
            await _settle(app, pilot)
            write_job(jobs)
            await pilot.pause(1.3)
            assert "updating data 42%" in app.sub_title
            await pilot.press("u")                                  # opens straight on the running job
            await _settle(app, pilot)
            assert app.screen.query_one("#urun").display
            await pilot.press("escape")
            app.pane("watch").loaded = True
            write_job(jobs, state="done", percent=100)
            await pilot.pause(1.5)
            assert "updating" not in app.sub_title
            assert app.pane("watch").loaded is False                # tabs reload after the data changed
    asyncio.run(go())
