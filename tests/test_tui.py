"""`dth tui`: the chart renderer (no lake needed) and the terminal UI driven headless (needs the lake)."""
import asyncio

import pytest
from textual.widgets import DataTable, Static, TabbedContent

from dth import explore, tui
from dth.paths import DATA_DIR

needs_lake = pytest.mark.skipif(not (DATA_DIR / "prices").exists(), reason="no data in this checkout")


# ---- area chart (shared by `dth plot` and the TUI)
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
def test_dataset_list_search_and_tabs():
    async def go():
        from textual.widgets import Input

        app = tui.DhApp()
        async with app.run_test(size=(140, 40)) as pilot:
            await _settle(app, pilot)
            lst = app.pane("datasets")
            assert lst.query_one("#ds-table", DataTable).row_count >= 30 and "datasets" in str(lst.query_one("#ds-summary", Static).render())
            lst.query_one("#ds-search", Input).value = "share_structure"
            await _settle(app, pilot)
            assert lst.query_one("#ds-table", DataTable).row_count == 1 and lst.highlighted() == "share_structure"
            lst.query_one("#ds-search", Input).value = ""
            await pilot.press("2")
            await _settle(app, pilot)
            assert app.base.query_one(TabbedContent).active == "sql" and app.pane("sql").query_one("#sql-table", DataTable).row_count >= 5
            await pilot.press("1")
            await _settle(app, pilot)
            assert app.base.query_one(TabbedContent).active == "datasets"
    asyncio.run(go())


@needs_lake
def test_dataset_screen_filters_stats_schema_and_sql():
    async def go():
        from textual.widgets import Input

        app = tui.DhApp()
        async with app.run_test(size=(150, 45)) as pilot:
            await _settle(app, pilot)
            app.pane("datasets").query_one("#ds-search", Input).value = "index_weights"
            await _settle(app, pilot)
            app.pane("datasets").focus_main()
            await pilot.press("enter")
            await _settle(app, pilot, 1.5)
            scr = app.screen
            assert isinstance(scr, tui.DatasetScreen) and scr.tid == "index_weights"
            data = scr.pane("data")
            assert data.query_one("#d-table", DataTable).row_count == 100
            data.query_one("#f-market", Input).value = "jp"
            data.query_one("#f-where", Input).value = "index=TOPIX; index_weight>0.001; shares_held is null"
            data.query_one("#f-sort", Input).value = "-index_weight"
            data.apply()
            await _settle(app, pilot, 1)
            sql = str(data.query_one("#d-sql", Static).render())
            assert "\"market\" IN ('jp')" in sql and "\"index\" = 'TOPIX'" in sql and "IS NULL" in sql and 'ORDER BY "index_weight" DESC' in sql
            assert 0 < data.query_one("#d-table", DataTable).row_count <= 100 and "of " in str(data.query_one("#d-note", Static).render())
            data.query_one("#f-where", Input).value = "nope=1"          # a bad column is reported, not raised
            data.apply()
            await _settle(app, pilot)
            assert "not a column" in str(data.query_one("#d-note", Static).render())
            await pilot.press("2")
            await _settle(app, pilot, 1.5)
            stats = scr.pane("stats")
            assert stats.query_one("#st-cols", DataTable).row_count >= 10
            assert "distinct" in str(stats.query_one("#st-dist", Static).render())
            await pilot.press("3")
            await _settle(app, pilot)
            assert scr.pane("schema").query_one("#sc-cols", DataTable).row_count >= 10
            data.to_sql()
            await _settle(app, pilot, 1)
            assert scr.query_one("#dtabs", TabbedContent).active == "sql" and "index_weights" in scr.pane("sql").query_one("#sql-text").text
            await pilot.press("escape")
            await _settle(app, pilot)
            assert not isinstance(app.screen, tui.DatasetScreen)
    asyncio.run(go())


@needs_lake
def test_sql_pane_reports_a_rejected_statement():
    async def go():
        app = tui.DhApp()
        async with app.run_test(size=(140, 40)) as pilot:
            await _settle(app, pilot)
            await pilot.press("2")
            await _settle(app, pilot)
            from textual.widgets import TextArea
            app.pane("sql").query_one("#sql-text", TextArea).text = "drop table instruments"
            app.pane("sql").run_query()
            await _settle(app, pilot)
            assert "read-only" in str(app.pane("sql").query_one("#sql-note", Static).render())
    asyncio.run(go())


def test_helpers():
    assert tui.compact(1234567) == "1.23M" and tui.compact(None) == "" and tui.compact(950) == "950"
    assert tui.spark_line([0, 1, 8]) == " ▂█" or tui.spark_line([0, 1, 8]).endswith("█")
    assert "█" in str(tui.hbars([("a", 10), ("b", 5)], 10))


# ---- the update window (a fake job file stands in for the downloader: nothing is downloaded)
import json  # noqa: E402

from dth import progress, updater  # noqa: E402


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
            app.pane("datasets").loaded = True
            write_job(jobs, state="done", percent=100)
            await pilot.pause(1.5)
            assert "updating" not in app.sub_title
            assert app.pane("datasets").loaded is True and app.pane("sql").loaded is False   # the list reloads after the data changed, the SQL tab when shown
    asyncio.run(go())


def test_an_update_that_is_not_complete_says_what_is_missing(jobs):
    """The window alone, so it needs no lake."""
    from textual.app import App

    st = write_job(jobs, state="done", percent=100)
    st["partial_jobs"] = ["equity_ohlcv_1d"]
    st["jobs"][0] |= {"status": "partial", "missing": [{"market": "hu", "symbols": None, "reason": "timeout"}, {"market": "jp", "symbols": 14, "reason": "limit"}]}
    (jobs / f"{st['id']}.json").write_text(json.dumps(st))

    async def go():
        app = App()
        async with app.run_test(size=(140, 40)) as pilot:
            screen = tui.UpdateScreen()
            await app.push_screen(screen)
            screen.watching = st["id"]
            screen.tick()
            await pilot.pause()
            text = {k: str(screen.query_one(k, Static).render()) for k in ("#utitle", "#ujoblist")}
            assert text["#utitle"] == "Update finished, but not complete"
            assert "! equity_ohlcv_1d" in text["#ujoblist"] and "missing hu: its list of symbols (timeout)" in text["#ujoblist"] and "missing jp: 14 symbols (limit)" in text["#ujoblist"]
    asyncio.run(go())
