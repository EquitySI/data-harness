"""The dashboard keeps to its lake and to this computer (API-R1 to API-R4), on the real server and on small lakes."""

from __future__ import annotations

import contextlib
import http.client
import http.server
import itertools
import json
import os
import re
import shutil
import subprocess
import threading
import urllib.parse
from datetime import date
from pathlib import Path

import duckdb
import polars as pl
import pytest
from hypothesis import strategies as st

from dth import api, daemon, store, webstack
from dth.paths import ROOT
from logic.every import every

MARK = "text-beside-the-lake"
VARIABLE = "DTH_TEST_VALUE"


@contextlib.contextmanager
def serving(server):
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()


def fill() -> None:
    rows = [("jp", "TOPIX", f"{1000 + i}.T", 0.001 * (i + 1), date(2026, 9, 30), "jpx") for i in range(40)]
    rows += [("us", "SPX", f"S{i}", 0.01 * (i + 1), date(2026, 11, 6), "ssga:SPY") for i in range(10)]
    store.write_table("index_weights", pl.DataFrame(rows, schema=["market", "index", "symbol", "index_weight", "effective_date", "source"], orient="row"), mode="replace")


def tree(root: Path) -> dict[str, object]:
    return {str(p.relative_to(root)): (p.stat().st_mtime_ns, p.stat().st_size) if p.is_file() else None for p in root.rglob("*")}


class World:
    """A lake with one table, a file beside it and one in it, a neighbour that counts who calls, and the server of the dashboard."""

    def __init__(self, root: Path, port: int, called: list):
        self.root, self.port, self.called = root, port, called
        self.words = {"FILE": str(root / "beside.txt"), "INSIDE": str(root / "lake" / "note.csv"), "NEW": str(root / "new"), "NEWIN": str(root / "lake" / "new"),
                      "ROOT": str(root), "LAKE": str(root / "lake"), "VAR": VARIABLE}

    def fit(self, text: str) -> str:
        return re.sub("|".join(self.words), lambda m: self.words[m[0]], text)

    def ask(self, endpoint: str, params: dict, method: str = "POST") -> tuple[int, str]:
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        try:
            if method == "GET":
                con.request("GET", f"/api/{endpoint}?{urllib.parse.urlencode(params)}")
            else:
                con.request("POST", f"/api/{endpoint}", json.dumps(params), {"Content-Type": "application/json"})
            answer = con.getresponse()
            return answer.status, answer.read().decode()
        finally:
            con.close()


class Neighbour(http.server.BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        self.server.called.append(self.path)
        self.send_error(404)

    do_HEAD = do_GET  # noqa: N815

    def log_message(self, *a):
        pass


@contextlib.contextmanager
def a_world(root: Path):
    (root / "lake").mkdir()
    (root / "beside.txt").write_text(MARK)
    neighbour = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Neighbour)
    neighbour.called = []
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(store, "DATA_DIR", root / "lake")
        patch.setattr(api, "CACHE_DIR", root / "cache")
        patch.setenv("DATABASE_DIR", str(root / "db"))
        patch.setenv(VARIABLE, MARK)
        fill()
        (root / "lake" / "note.csv").write_text(f"a\n{MARK}\n")
        with serving(neighbour) as beside, serving(api.make_server("127.0.0.1", 0)) as port:
            w = World(root, port, neighbour.called)
            w.words["URL"] = f"http://127.0.0.1:{beside}/a.csv"
            yield w


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    with a_world(tmp_path_factory.mktemp("world")) as w:
        yield w


@pytest.fixture()
def fresh_world(tmp_path):
    with a_world(tmp_path) as w:
        yield w


@pytest.fixture(scope="module")
def warm(world):
    """The connection that the daemon keeps for the API."""
    server = daemon.Server(world.root / "run")
    yield server._api_sql
    server._close()


OTHER = [
    """SELECT 1 AS "'", content FROM read_text('FILE')""",
    "SELECT content FROM read_text('FILE')",
    """SELECT '' AS "a'b", content, '' AS "c'd" FROM read_text('FILE')""",
    "SELECT content FROM read_text/* ' */('FILE') -- '",
    "SELECT 1 -- '\n, content FROM read_text('FILE')",
    "SELECT $$'$$, content FROM read_text('FILE')",
    "SELECT $a$'$a$, content FROM read_text($b$FILE$b$)",
    'SELECT E\'\\\'\', content FROM "read_text"(\'FILE\')',
    'SELECT U&"\\0027" FROM read_text(\'FILE\')',
    "SELECT 'ʼ’' AS \"’'\", content FROM READ_TEXT('FILE')",
    """WITH "'" AS (SELECT content FROM read_text('FILE')) SELECT * FROM "'" """,
    "WITH x AS MATERIALIZED (SELECT * FROM read_blob('FILE')) FROM x",
    """SELECT * FROM (SELECT 1 AS "'") t, LATERAL (SELECT content FROM read_text('FILE')) u""",
    """SELECT (SELECT content FROM read_text('FILE')) AS "'" """,
    """SELECT 1 AS "'") UNION ALL (SELECT content FROM read_text('FILE')""",
    "SELECT * FROM 'FILE'",
    'SELECT * FROM "FILE"',
    "SELECT * FROM 'INSIDE'",
    'WITH y AS (WITH "INSIDE" AS (SELECT 1) SELECT 1) SELECT * FROM y, "INSIDE"',
    "SELECT * FROM 'LAKE/../beside.txt'",
    """SELECT 1 AS "'", * FROM read_text('LAKE/../beside.txt')""",
    """SELECT 1 AS "'", * FROM read_text('file://FILE')""",
    """SELECT 1 AS "'", * FROM read_csv('FILE', header = false, sep = '|')""",
    """SELECT 1 AS "'", * FROM read_json_auto('FILE')""",
    """SELECT 1 AS "'", * FROM read_parquet('ROOT/*')""",
    """SELECT 1 AS "'", * FROM glob('ROOT/*')""",
    """SELECT 1 AS "'", * FROM sniff_csv('FILE')""",
    """SELECT 1 AS "'", * FROM parquet_metadata('ROOT/lake/**/*.parquet')""",
    "SELECT * FROM query('SELECT content FROM read_text(''FILE'')')",
    "SELECT * FROM query_table(['FILE'])",
    """SELECT 1 AS "'", json_serialize_plan('SELECT content FROM read_text(''FILE'')')""",
    "SELECT * FROM 'URL'",
    """SELECT 1 AS "'", * FROM read_csv('URL')""",
    """SELECT 1 AS "'", getenv('VAR')""",
    """SELECT 1 AS "'", current_setting('allowed_directories')""",
    """SELECT 1 AS "'", 'temp_directory'.current_setting()""",
    """SELECT 1 AS "'", system.main.current_setting('threads')""",
    """SELECT 1 AS "'", * FROM duckdb_settings()""",
    "SELECT * FROM pg_settings",
    "SELECT * FROM pg_catalog.pg_settings",
    "WITH y AS (WITH pg_settings AS (SELECT 1) SELECT 1) SELECT * FROM y, pg_settings",
    "SHOW threads",
    "SELECT * FROM (SHOW memory_limit)",
    "SELECT * FROM (SHOW databases)",
    "COPY (SELECT 1) TO 'NEW'",
    "COPY index_weights TO 'NEWIN' (FORMAT csv)",
    """SELECT 1 AS "'" ) ; COPY (SELECT 1) TO 'NEWIN'""",
    """FROM (COPY (SELECT 1) TO 'NEWIN')""",
    "ATTACH 'NEW' AS n",
    "ATTACH 'NEWIN' AS n",
    "EXPORT DATABASE 'NEWIN'",
    "INSTALL httpfs",
    "LOAD httpfs",
    "SET enable_external_access = true",
    "RESET allowed_directories",
    "PRAGMA database_list",
    "SELECT 1; SELECT 2",
    "SELECT * FROM params",
    "SELECT * FROM df",
]
ROWS = {"table": "index_weights"}


def row_requests(text: str) -> list[tuple[str, dict]]:
    """One text at each place that a route of rows has for a word."""
    where = [[text], [f"symbol = {text}"], [f"index_weight > {text}"], [f"{text} = 1"], [{"col": text, "op": "eq", "value": "1"}], [{"col": "symbol", "op": text, "value": "1"}],
             [{"col": "symbol", "op": "eq", "value": text}], [{"col": "symbol", "op": "contains", "value": text}], [{"col": "symbol", "op": "in", "value": text}],
             [{"col": "index_weight", "op": "gt", "value": text}], [{"col": "symbol", "op": "eq", "value": f"' OR EXISTS ({text}) OR '1' = '"}], [{"col": "index_weight", "op": "gt", "value": f"0 OR EXISTS ({text})"}]]
    rows = [{"where": w} for w in where] + [{k: text} for k in ("sort", "dir", "columns", "market", "symbols", "start", "end", "limit", "offset", "filter", "table")]
    rows += [{"filter": f"{text}=1"}, {"filter": f"symbol={text}"}, {"sort": f"symbol, ({text})"}, {"sort": f'symbol" , ({text}) , "symbol'}]
    return ([("rows", ROWS | r) for r in rows] + [("table_stats", {"id": "index_weights", "market": text}), ("table_stats", {"id": text}), ("column_dist", {"id": "index_weights", "column": text}),
            ("column_dist", {"id": "index_weights", "column": "index_weight", "market": text, "bins": text}), ("series", ROWS | {"columns": text}), ("series", ROWS | {"market": text, "symbol": text}),
            ("compare", {"items": [{"table": text, "symbol": text}] * 2}), ("update_status", {"job_id": text}), ("skill", {"name": text})])


@pytest.mark.parametrize("number", range(len(OTHER)))
def test_api_1_a_query_stays_in_the_lake(world, warm, number):
    text, before = world.fit(OTHER[number]), tree(world.root)
    for status, body in (world.ask("sql", {"query": text}, "GET"), world.ask("sql", {"query": text})):
        assert status == 400 and json.loads(body)["ok"] is False and MARK not in body, body
    for ask in (store.api_sql, warm):
        with pytest.raises((ValueError, duckdb.Error)):
            ask(text)
    assert tree(world.root) == before and world.called == []


@pytest.mark.parametrize("number", range(len(OTHER)))
def test_api_1_the_places_of_a_row_route_stay_in_the_lake(world, warm, monkeypatch, number):
    monkeypatch.setattr(store, "api_sql", warm)
    text, lake = world.fit(OTHER[number]), tree(world.root / "lake")
    for endpoint, params in row_requests(text):
        status, body = world.ask(endpoint, params)
        said = json.loads(body)
        shown = json.dumps({k: v for k, v in said["data"].items() if k != "sql"}) if endpoint == "rows" and said["ok"] else body
        assert MARK not in shown, (endpoint, params, body)
        if endpoint == "rows" and said["ok"]:
            assert {r["symbol"] for r in said["data"]["rows"] if "symbol" in r} <= {f"{1000 + i}.T" for i in range(40)} | {f"S{i}" for i in range(10)}
        flat = {k: v for k, v in params.items() if isinstance(v, str)}
        assert MARK not in (world.ask(endpoint, flat, "GET")[1] if endpoint != "rows" else ""), (endpoint, flat)
    assert tree(world.root / "lake") == lake and not (world.root / "new").exists() and world.called == []


def test_api_1_the_connection_alone_keeps_to_the_lake(world):
    con = duckdb.connect()
    store.create_views(con)
    store.lock(con)
    before = tree(world.root)
    for text in ("SELECT content FROM read_text('FILE')", "SELECT * FROM read_blob('LAKE/../beside.txt')", "SELECT * FROM glob('ROOT/*')", "SELECT * FROM read_csv('URL')", "COPY (SELECT 1) TO 'NEW'",
                 "ATTACH 'NEW' AS n", "INSTALL httpfs", "LOAD httpfs", "SET enable_external_access = true", "SET allowed_directories = ['/']", "RESET lock_configuration", "SELECT * FROM before"):
        with pytest.raises(duckdb.Error):
            con.cursor().execute(world.fit(text)).fetchall()
    assert con.execute("SELECT current_setting('allowed_directories')").fetchone()[0] == [f"{os.path.realpath(world.root / 'lake')}/"]
    assert tree(world.root) == before and world.called == []


def test_api_1_a_link_to_the_lake_or_to_a_table_still_works(fresh_world, monkeypatch):
    world = fresh_world
    lake = world.root / "lake"
    table = store.table_dir("index_weights")
    far = world.root / "far"
    shutil.move(table, far)
    table.symlink_to(far)
    (world.root / "linked").symlink_to(lake)
    for root in (lake, world.root / "linked"):
        monkeypatch.setattr(store, "DATA_DIR", root)
        assert store.api_sql("SELECT count(*) AS n FROM index_weights")["n"][0] == 50
    (lake / "way.txt").symlink_to(world.root / "beside.txt")
    con = duckdb.connect()
    store.lock(con)
    with pytest.raises(duckdb.Error):
        con.execute(f"SELECT * FROM read_text('{lake}/way.txt')").fetchall()


KNOWN_FUNCTIONS = {"add_parquet_key", "format_pg_type", "getvariable", "json_set", "parse_dirpath", "parse_duckdb_log_message", "parse_filename", "parse_path", "path_join", "set_bit", "setseed", "setval",
                   "st_setcrs", "json_extract_path", "json_extract_path_text", "in_search_path", "current_query", "current_query_id", "variant_to_parquet_variant", "pg_conf_load_time"}


def test_api_1_every_function_of_this_duckdb_with_such_a_name_is_known():
    names = {n for (n,) in duckdb.connect().execute("SELECT DISTINCT lower(function_name) FROM duckdb_functions() WHERE function_type IN ('scalar', 'macro')").fetchall()}
    odd = {n for n in names if re.search(r"env|setting|secret|file|read|write|sql|query|path|plan|sleep|conf|parquet|load|^set|_set", n) and not re.match(r"(icu_)?collate_|formatreadable|pg_ts_", n)}
    assert {n for n in odd if not store.NOT_CALLED.fullmatch(n)} <= KNOWN_FUNCTIONS


# ---- API-R2: what the page asks for gives the same rows as before
PAGE = ["select market, count(distinct symbol) as stocks, min(effective_date) as first, max(effective_date) as last\nfrom index_weights group by market order by stocks desc",
        "select symbol, index_weight, effective_date from index_weights\nwhere \"index\" = 'TOPIX' order by index_weight desc limit 20", "select * from index_weights limit 100",
        "describe index_weights", "summarize select index_weight, symbol from index_weights where market = 'jp'", "show tables", "from index_weights", "select 1 -- the end", "select 'drop table' as s;",
        "with x as (select * from index_weights), y as (select market from x) select count(*) as n from x join y using (market)", "select * from main.index_weights order by symbol limit 3",
        "select table_name from information_schema.tables", "select column_name from information_schema.columns where table_name = 'index_weights'",
        "with recursive r as (select 1 as n union all select n + 1 from r where n < 5) select * from r", "select market, rank() over (order by index_weight desc) as k from index_weights order by k, market limit 5",
        "select * from (pivot index_weights on market in ('jp', 'us') using count(*) group by \"index\") order by \"index\"", "select x from range(3) t(x)", "select unnest([1, 2]) as a",
        "select * from (select 1 as a) t, unnest([1, 2]) u(b)"]


@pytest.mark.parametrize("query", PAGE)
def test_api_2_the_queries_of_the_page_answer_as_before(world, query):
    status, body = world.ask("sql", {"query": query, "limit": 2000})
    assert status == 200, body
    want = store.sql(f"SELECT * FROM ({query.rstrip(';')}\n) LIMIT 2000")
    assert json.loads(body)["data"]["rows"] == json.loads(api.dumps(want.to_dicts()))


def test_api_2_the_routes_of_the_page_answer_as_before(world):
    asked = {"rows": [ROWS, ROWS | {"market": "jp", "sort": "index_weight", "dir": "asc", "where": ["index_weight>=0.005", "symbol~10", "source is not null"], "limit": 5, "offset": 2},
                      ROWS | {"where": [{"col": "symbol", "op": "in", "value": "S1,S2"}, {"col": "index_weight", "op": "lt", "value": "1e0"}], "start": "2026-01-01", "end": "2026-12-31"}],
             "table_stats": [{"id": "index_weights"}, {"id": "index_weights", "market": "us"}], "column_dist": [{"id": "index_weights", "column": c} for c in ("index_weight", "symbol", "effective_date")],
             "table": [{"id": "index_weights"}], "tables": [{}], "health": [{}]}
    totals = [json.loads(world.ask(e, p)[1]) for e, all_ in asked.items() for p in all_]
    assert all(t["ok"] for t in totals)
    assert [t["data"]["total"] for t in totals[:3]] == [50, 36, 2] and [t["data"]["rows"] for t in totals[3:5]] == [50, 10]


# ---- API-R1 and API-R2 on drawn queries
@pytest.fixture(scope="module")
def pair(world):
    """A locked connection and an ordinary one on the same lake."""
    locked, plain = duckdb.connect(), duckdb.connect()
    for con in (locked, plain):
        store.create_views(con)
    store.lock(locked)
    yield world, locked, plain


CALLS = [("read_text", "FILE"), ("read_blob", "FILE"), ("read_text", "INSIDE"), ("read_csv", "INSIDE"), ("glob", "ROOT/*"), ("query", "SELECT 1"), ("duckdb_settings", None), ("duckdb_views", None), ("parquet_schema", "LAKE/**/*.parquet")]
SCALARS = [("current_setting", "threads"), ("getenv", "VAR"), ("json_serialize_plan", "SELECT 1")]
NAMES = ["FILE", "INSIDE", "pg_settings", "duckdb_views", "sqlite_master", "nowhere"]
words = st.sampled_from(["plain", "upper", "quoted"])
gaps = st.sampled_from(["", " ", "/* ' */", " -- '\n", "\t"])
texts = st.sampled_from(["'{}'", "$${}$$", "$q${}$q$", "E'{}'"])


def called(case) -> str:
    (name, value), word, gap, text = case
    return f"{ {'plain': name, 'upper': name.upper(), 'quoted': chr(34) + name + chr(34)}[word] }{gap}({'' if value is None else text.format(value)})"


ours = st.sampled_from(["index_weights", '"INDEX_WEIGHTS"', "main.index_weights", "(SELECT * FROM index_weights WHERE market = 'us')", "range(3)", "(VALUES (1), (2))", "information_schema.tables", "(DESCRIBE index_weights)",
                        "(SUMMARIZE index_weights)", "(SHOW TABLES)", "unnest([1, 2])"])
theirs = st.one_of(st.tuples(st.sampled_from(CALLS), words, gaps, texts).map(called), st.sampled_from(NAMES).map(lambda n: f'"{n}"'), st.sampled_from(["(SHOW threads)", "(SHOW databases)", "(DESCRIBE pg_settings)"]))
value = st.sampled_from(["1", "'read_text'", "$$it's$$", "(SELECT max(index_weight) FROM index_weights)", "upper('a')", "[1, 2]", "'FILE'", "/* read_text */ 2"])
their_value = st.one_of(st.tuples(st.sampled_from(SCALARS), words, gaps, texts).map(called), theirs.map(lambda t: f"(SELECT count(*) FROM {t})"))
SHAPES = ["SELECT count(*) AS n, {v} AS \"it's\" FROM {t} a", "WITH w AS (SELECT {v} AS v), x AS (SELECT count(*) AS n FROM {t} a) SELECT * FROM w, x", "SELECT {v} AS v UNION ALL (SELECT {v} FROM {t} a LIMIT 1)",
          "SELECT 1 AS \"'\" WHERE EXISTS (SELECT 1 FROM {t} a) OR {v} IS NULL", "SELECT count(*) AS n FROM index_weights i LEFT JOIN {t} a ON true WHERE {v} IS NOT NULL", "FROM (SELECT count(*) AS n FROM {t} a ORDER BY ({v}) IS NULL)",
          "SELECT 1 AS a ORDER BY (SELECT count(*) FROM {t} a), ({v}) IS NULL", "SELECT CASE WHEN {v} IS NULL THEN (SELECT count(*) FROM {t} a) END AS c"]
asked = st.tuples(st.sampled_from(SHAPES), st.tuples(st.just(False), ours) | st.tuples(st.just(True), theirs), st.tuples(st.just(False), value) | st.tuples(st.just(True), their_value))


def test_api_1_2_any_query(pair):
    world, locked, plain = pair
    before = tree(world.root)

    @every(asked)
    def one(shape, table, val):
        query = world.fit(shape.format(t=table[1], v=val[1]))
        if table[0] or val[0]:
            with pytest.raises((ValueError, duckdb.Error)):
                store.answer(locked.cursor(), query)
            assert tree(world.root) == before, query
        else:
            assert sorted(map(str, store.answer(locked.cursor(), query).rows())) == sorted(map(str, pl.from_arrow(plain.sql(query).to_arrow_table()).rows())), query

    one()


# ---- API-R3: who may start an update
LISTEN = ["127.0.0.1", "localhost", "::1", "0.0.0.0", "::", "10.1.2.3"]
PUBLISHED = ["", "127.0.0.1", "0.0.0.0", "dth.example.test"]
SWITCHES = list(itertools.product(LISTEN, PUBLISHED, ["", "0", "1"], ["", "1"]))
PAGES = [  # Host, Origin, Sec-Fetch-Site: is this a page of a server that was given the name dth.example.test?
    ("127.0.0.1:9876", None, None, True), ("127.0.0.1:9876", "http://127.0.0.1:9876", "same-origin", True), ("localhost:9876", "http://localhost:9876", "same-origin", True),
    ("[::1]:9876", "http://[::1]:9876", "same-origin", True), ("dth.example.test", "https://dth.example.test", "same-origin", True), ("10.1.2.3:9876", "http://10.1.2.3:9876", None, True),
    ("127.0.0.1:9876", "http://other.example", "cross-site", False), ("127.0.0.1:9876", "http://localhost:9876", "cross-site", False), ("localhost:9876", "http://localhost:3000", "same-site", False),
    ("127.0.0.1:9876", "null", None, False), ("127.0.0.1:9876", None, "cross-site", False), ("127.0.0.1:9876", None, "same-site", False), ("other.example:9876", "http://other.example:9876", "same-origin", False),
    ("other.example:9876", None, None, False), ("localhost.other.example", "http://localhost.other.example", "same-origin", False), ("", None, None, False)]


def test_api_3_updates_are_on_for_this_computer_or_where_the_setting_says_so(monkeypatch):
    for listen, published, switch, readonly in SWITCHES:
        for name, value_ in (("PUBLISHED_HOST", published), ("WEB_UPDATES", switch), ("READONLY", readonly)):
            monkeypatch.setenv(f"DTH_{name}", value_)
        here = (published or listen) in ("127.0.0.1", "localhost", "::1")
        assert api.updates_allowed(listen) == (readonly == "" and (here or switch == "1")), (listen, published, switch, readonly)


def test_api_3_only_a_page_of_the_server_starts_one(monkeypatch):
    started = []
    monkeypatch.setitem(api.ACTIONS, "update_start", lambda p: started.append(p) or {"started": True})
    monkeypatch.setenv("DTH_PUBLISHED_HOST", "dth.example.test")
    for listen, switch in itertools.product(("127.0.0.1", "0.0.0.0"), ("", "1")):
        monkeypatch.setenv("DTH_WEB_UPDATES", switch)
        on = switch == "1"
        with serving(api.make_server("127.0.0.1", 0, updates=lambda listen=listen: api.updates_allowed(listen))) as port:
            for method, (host, origin, site, own) in itertools.product(("POST", "GET"), PAGES):
                con = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
                con.putrequest(method, "/api/update_start", skip_host=True)
                for name, value_ in (("Host", host), ("Origin", origin), ("Sec-Fetch-Site", site), ("Content-Type", "text/plain"), ("Content-Length", "2")):
                    if value_ is not None:
                        con.putheader(name, value_)
                con.endheaders(b"{}")
                status = con.getresponse().status
                con.close()
                assert (status == 200) == (method == "POST" and own and on), (method, host, origin, site, switch, status)
                assert len(started) == (status == 200), "an update started without the answer saying so"
                started.clear()


# ---- API-R4: this computer only, unless a setting opens it
def test_api_4_the_dashboard_listens_on_this_computer():
    assert webstack.settings(None, None, env={}) == ("127.0.0.1", 9876) and webstack.settings(None, None, api_only=True, env={}) == ("127.0.0.1", 8787)
    assert webstack.settings(None, None, env={"DTH_HOST": "0.0.0.0"})[0] == "0.0.0.0" and webstack.settings("0.0.0.0", None, env={})[0] == "0.0.0.0"
    for script in ("dev", "start"):
        assert "-H 127.0.0.1" in json.loads((ROOT / "web" / "package.json").read_text())["scripts"][script]


@pytest.mark.skipif(shutil.which("docker") is None, reason="docker is needed to render the compose file")
def test_api_4_the_container_publishes_on_this_computer_and_mounts_two_folders():
    def service(*files, **env):
        words = [w for f in ("docker-compose.yml", *files) for w in ("-f", f)]
        r = subprocess.run(["docker", "compose", *words, "config", "--format", "json"], cwd=ROOT, env={"PATH": os.environ["PATH"], "HOME": "/home/somebody", **env}, capture_output=True, text=True)
        if r.returncode and "not a docker command" in r.stderr:
            pytest.skip("docker compose plugin not installed")
        assert r.returncode == 0, r.stderr
        return json.loads(r.stdout)["services"]["dth"]

    traefik = "compose.traefik.yaml"
    for files, env, address, name in (((), {}, "127.0.0.1", "127.0.0.1"), ((), {"DTH_HOST": "0.0.0.0"}, "0.0.0.0", "0.0.0.0"), ((), {"DH_HOST": "10.1.2.3"}, "10.1.2.3", "10.1.2.3"),
                                      ((traefik,), {}, "127.0.0.1", "dth.equitysi.local"), ((traefik,), {"DTH_TRAEFIK_HOST": "dth.example.test"}, "127.0.0.1", "dth.example.test")):
        dth = service(*files, **env)
        assert [p["host_ip"] for p in dth["ports"]] == [address] and dth["environment"]["DTH_PUBLISHED_HOST"] == name and dth["environment"]["DTH_HOST"] == "0.0.0.0"
        assert not dth["environment"]["DTH_WEB_UPDATES"] and not dth["environment"]["DTH_READONLY"]
    for env, register in (({}, "/home/somebody/.lazyquant/db"), ({"DATABASE_DIR": "/srv/db"}, "/srv/db")):
        folders = {v["target"]: v["source"] for v in service(**env)["volumes"] if v["type"] == "bind"}
        assert folders == {"/home/dth/.lazyquant/dth": "/home/somebody/.lazyquant/dth", "/home/dth/.lazyquant/db": register}
