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
