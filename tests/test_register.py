"""DAT-1 to DAT-3 on real files and a real database. The rules themselves, with a crash at any step, are in test_commit_rules.py on small fakes; the first
test here plays the same stories on the real thing and compares, so that the fakes stay honest."""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import date, datetime, timezone

import polars as pl
import pytest

import dth.store as store
from dth import commit, dates, measure, staging
from dth.commit import LakeData, Session
from dth.database import settings
from dth.register import SqlRegister
from dth.staging import LakeFiles
from logic.commit_world import FILES, MOMENTS, Broke, Died, World

TABLE = "yield_curve_1d"


def rows(market: str, value: float, day: str = "2026-01-02", table_rows: int = 1) -> pl.DataFrame:
    return pl.DataFrame([{"market": market, "date": date.fromisoformat(day), "tenor": f"{n + 1}Y", "yield_pct": value} for n in range(table_rows)])


def path_of(market: str) -> str:
    return f"{store.spec_of(TABLE).dir_name}/market={market}/part.parquet"


def by_market(rows_: list[dict] | None = None) -> dict:
    return {r["market"]: r for r in (dates.answer([TABLE]) if rows_ is None else rows_)}


# ------------------------------------------------------------------------------- the real ports behave like the fakes
class Port:
    """A real port behind the same script of moments as the fakes."""

    def __init__(self, real, world: RealWorld):
        self.real, self.world = real, world

    def __getattr__(self, name):
        call = getattr(self.real, name)

        def port(*args, **kw):
            w = self.world
            if w.dead:
                raise Died
            moment = next(w.script, "ok")
            if moment == "dies_before":
                w.dead = True
                raise Died
            if moment == "fails":
                raise Broke("the call failed")
            answer = call(*args, **kw)
            if moment == "dies_after":
                w.dead = True
                raise Died
            if moment == "answer_lost":
                raise Broke("the answer was lost")
            return answer

        return port


class RealWorld:
    def __init__(self, live: dict[str, int]):
        self.script, self.dead = iter(()), False
        for name, value in live.items():
            file = store.DATA_DIR / path_of(name)
            file.parent.mkdir(parents=True, exist_ok=True)
            self.frame(name, value).write_parquet(file)
        self.files, self.register = LakeFiles(store.DATA_DIR), SqlRegister.open()
        self.lake = self.files.identity()

    @staticmethod
    def frame(name: str, value: int) -> pl.DataFrame:
        spec = store.spec_of(TABLE)
        return store.conform(rows(name, float(value)), spec).select([c.name for c in spec.stored_columns])

    def session(self) -> Session:
        return Session(self.lake, Port(self.files, self), Port(self.register, self), Port(LakeData(), self), commit.utc_now)

    def update(self, new: dict[str, int | None], collected) -> str:
        self.dead = False
        s = self.session()
        try:
            try:
                s.ready()
                unit = s.begin("job")
            except Broke:
                return "failed"
            staging.set_current(unit)
            try:
                for name, value in new.items():
                    store.stage(path_of(name), None if value is None else self.frame(name, value))
                unit.collected |= {(TABLE, n) for n in collected}
                s.commit(unit)
                return "done"
            except Broke as e:
                try:
                    s.abandon(unit, str(e))
                except Broke:
                    pass
                return "failed"
        except Died:
            return "died"
        finally:
            staging.set_current(None)

    def settle(self) -> None:
        self.script, self.dead = iter(()), False
        self.session().ready()

    def live(self) -> dict[str, int]:
        return {f.parent.name.removeprefix("market="): int(pl.read_parquet(f, hive_partitioning=False)["yield_pct"][0]) for f in store.partition_files(TABLE)}

    def state(self) -> tuple:
        entries = {m: (e.version, e.content.rows) for (_, m), e in self.register.entries(self.lake).items()}
        return self.live(), entries, sorted(r["state"] for r in self.register.last_runs(self.lake))


@pytest.mark.parametrize("at", range(0, 34, 3))
@pytest.mark.parametrize("moment", MOMENTS[1:])
def test_the_real_ports_answer_like_the_fakes(lake, at, moment):
    updates = [({"a": 2, "b": None, "c": 5}, "abc"), ({"a": 2, "c": 6}, "ac")]
    script = ["ok"] * (at + ("dies_before", "dies_after", "fails", "answer_lost").index(moment) % 3) + [moment]
    fake, real = World(), RealWorld({"a": 1, "b": 1})
    fake.live = {"a": 1, "b": 1}
    fake.settle(), real.settle()
    fake.script, real.script = iter(script), iter(script)
    for new, collected in updates:
        assert real.update(new, collected) == fake.update(new, collected)
    fake.settle(), real.settle()
    states = sorted(r["state"] for r in fake.runs.values())
    versions = {k[0]: (e.version, int(bool(e.content.rows))) for k, e in fake.entry.items()}
    assert real.state() == (fake.live, versions, states)
    assert not real.files.left() and FILES == ("a", "b", "c")


# ------------------------------------------------------------------------------------------------ DAT-1
def test_dat_1_a_new_version_only_with_new_data(lake):
    store.write_table(TABLE, pl.concat([rows("us", 4.0), rows("jp", 1.0)]))
    first = by_market()
    assert first["us"] == {"table": TABLE, "market": "us", "data_to": "2026-01-02", "collected_at": first["us"]["collected_at"], "version": 1, "rows": 1,
                           "source": ",".join(store.spec_of(TABLE).sources)}
    file = store.DATA_DIR / path_of("us")
    inode = file.stat().st_ino
    back(TABLE)
    store.write_table(TABLE, rows("us", 4.0))                                   # the same again
    second = by_market()
    assert second["us"]["version"] == 1 and not second["us"]["collected_at"].startswith("2020-")
    assert file.stat().st_ino == inode                                          # the file was not even replaced
    assert second["jp"]["collected_at"].startswith("2020-")                     # nobody asked for jp
    store.write_table(TABLE, rows("us", 4.1, "2026-01-05"))
    third = by_market()
    assert (third["us"]["version"], third["us"]["data_to"], third["us"]["rows"]) == (2, "2026-01-05", 2) and third["jp"] == second["jp"]


def back(table: str) -> None:
    """Set every time of collection to 2020: the clock of a test does not move."""
    import sqlalchemy as sa

    from dth.register import data_date

    with SqlRegister.open()._transaction() as c:
        mine = LakeFiles(store.DATA_DIR).identity()
        c.execute(sa.update(data_date).where(data_date.c.lake == mine, data_date.c.dataset == table).values(collected_at=datetime(2020, 1, 1, tzinfo=timezone.utc)))


def test_dat_1_markets_that_share_a_file(lake):
    def instruments(**names) -> pl.DataFrame:
        return pl.DataFrame([{"asset_class": "equity", "market": m, "symbol": "A", "name": n} for m, n in names.items()])

    store.write_table("instruments", instruments(us="One", jp="Two"), mode="replace")
    store.write_table("instruments", instruments(us="One", jp="Three"), mode="replace", markets=["jp"])
    got = {r["market"]: r["version"] for r in dates.answer(["instruments"])}
    assert got == {"us": 1, "jp": 2}
    store.write_table("instruments", instruments(us="One"), mode="replace")     # jp leaves the table
    got = {r["market"]: (r["version"], r["rows"]) for r in dates.answer(["instruments"])}
    assert got == {"us": (1, 1), "jp": (3, 0)}


def test_dat_1_a_null_is_not_a_text(lake):
    df = pl.DataFrame([{"asset_class": "equity", "market": "us", "symbol": "A", "name": "\\N"}])
    store.write_table("instruments", df)
    one = measure.contents({("instruments", "us")})
    store.write_table("instruments", df.with_columns(pl.lit(None, dtype=pl.String).alias("name")), mode="replace")
    assert measure.contents({("instruments", "us")}) != one
    assert dates.answer(["instruments"])[0]["version"] == 2 and dates.answer(["instruments"])[0]["data_to"] is None


def test_dat_1_a_table_without_a_market(lake):
    store.write_table("text_posts", pl.DataFrame([{"source": "s", "post_id": "1", "date": date(2026, 1, 2)}]))
    assert [(r["market"], r["data_to"]) for r in dates.answer(["text_posts"])] == [(None, "2026-01-02")]


# ------------------------------------------------------------------------------------------------ DAT-2
@pytest.mark.parametrize("error, reason", [(RuntimeError("source is down"), "RuntimeError: source is down"), (KeyboardInterrupt(), "cancelled")])
def test_dat_2_a_failed_update_changes_nothing(lake, error, reason):
    store.write_table(TABLE, rows("us", 4.0))
    before, bytes_ = dates.answer(), (store.DATA_DIR / path_of("us")).read_bytes()
    with pytest.raises(type(error)):
        with commit.unit("yield_curve_1d"):
            store.write_table(TABLE, pl.concat([rows("us", 9.0), rows("gb", 9.0)]))
            assert store.load(TABLE)["yield_pct"].to_list() == [9.0, 9.0] and store.partitions(TABLE) == ["gb", "us"]      # it sees its own writes
            assert store.sql(f"select count(*) n from {TABLE}")["n"][0] == 2
            raise error
    assert dates.answer() == before and (store.DATA_DIR / path_of("us")).read_bytes() == bytes_ and store.partitions(TABLE) == ["us"]
    files = LakeFiles(store.DATA_DIR)
    assert ("failed", reason) in {(r["state"], r["reason"]) for r in SqlRegister.open().last_runs(files.identity())} and not files.left()


def test_dat_2_runs_of_the_same_second_keep_their_order(lake):
    for n in range(8):
        with commit.unit(f"job{n}"):
            pass
    last = SqlRegister.open().last_runs(LakeFiles(lake).identity(), 8)
    assert [r["dataset"] for r in last] == [f"job{n}" for n in reversed(range(8))]


KILLED = """
import os, signal, sys
import polars as pl
from pathlib import Path
from dth import store, commit, staging
from dth.register import SqlRegister
store.DATA_DIR = Path(sys.argv[1])
def die(*a, **k): os.kill(os.getpid(), signal.SIGKILL)
where = sys.argv[2]
if where == "before the commit": SqlRegister.finish = die
if where == "between the commit and the move": staging.LakeFiles.move = die
with commit.unit("yield_curve_1d"):
    store.write_table("yield_curve_1d", pl.read_parquet(sys.argv[3]))
    if where == "while it loads": die()
"""


@pytest.mark.parametrize("where, state", [("while it loads", "failed"), ("before the commit", "failed"), ("between the commit and the move", "done")])
def test_dat_2_a_killed_process(lake, tmp_path, where, state):
    store.write_table(TABLE, rows("us", 4.0))
    before = by_market()["us"]
    rows("us", 9.0).write_parquet(tmp_path / "new.parquet")
    r = subprocess.run([sys.executable, "-c", KILLED, str(lake), where, str(tmp_path / "new.parquet")], env=os.environ.copy(), capture_output=True, text=True)
    assert r.returncode == -9, r.stderr
    assert store.load(TABLE)["yield_pct"].to_list() == [4.0]                     # the kill itself never leaves half an update
    lines, well = dates.report()
    assert not well and any("stopped before it was complete" in line for line in lines), lines
    after = by_market()["us"]                                                    # `dth dates` settles it
    run = SqlRegister.open().last_runs(LakeFiles(lake).identity(), 1)[0]
    if state == "failed":
        assert after == before and store.load(TABLE)["yield_pct"].to_list() == [4.0] and "killed" in run["reason"]
    else:
        assert after["version"] == 2 and store.load(TABLE)["yield_pct"].to_list() == [9.0]
    assert run["state"] == state and dates.report()[1]


def test_dat_2_one_writer_at_a_time(lake, tmp_path):
    with LakeFiles(lake).lock():
        with pytest.raises(staging.LakeBusy):
            store.write_table(TABLE, rows("us", 4.0))
    store.write_table(TABLE, rows("us", 4.0))


def test_dat_2_a_file_that_somebody_else_changes_meanwhile_is_not_overwritten(lake):
    store.write_table(TABLE, rows("us", 4.0))
    file = store.DATA_DIR / path_of("us")
    with pytest.raises(RuntimeError, match="another program"):
        with commit.unit(TABLE):
            store.write_table(TABLE, rows("us", 9.0))
            RealWorld.frame("us", 7).write_parquet(file)
    assert store.load(TABLE)["yield_pct"].to_list() == [7.0]


# ------------------------------------------------------------------------------------------------ DAT-3
def test_dat_3_an_older_lake_gets_its_register_on_first_use(lake):
    file = store.DATA_DIR / path_of("us")
    file.parent.mkdir(parents=True)
    RealWorld.frame("us", 4).write_parquet(file)
    os.utime(file, (1_700_000_000, 1_700_000_000))
    lines, well = dates.report()
    assert well and any("not in it yet" in line or "first needed" in line for line in lines)
    assert not (lake / staging.ID_FILE).exists()                                 # doctor makes nothing
    assert by_market()["us"]["collected_at"] == "2023-11-14T22:13:20Z" and by_market()["us"]["version"] == 1
    assert file.stat().st_mtime == 1_700_000_000


def test_dat_3_doctor_sees_a_difference_and_rebuild_ends_it(lake, capsys):
    store.write_table(TABLE, pl.concat([rows("us", 4.0), rows("jp", 1.0), rows("gb", 2.0)]))
    before = by_market()
    file = store.DATA_DIR / path_of("us")
    os.utime(file)
    assert dates.report()[1]                                                     # another time is no other content
    RealWorld.frame("us", 7).write_parquet(file)
    (store.DATA_DIR / path_of("jp")).unlink()
    lines, well = dates.report()
    assert not well and any("DIFFERS from the lake in 2 file(s)" in line and "dth dates --rebuild" in line for line in lines)
    assert by_market() == before                                                 # asking changes nothing
    dates.rebuild()
    after = by_market()
    assert (after["us"]["version"], after["jp"]["version"], after["jp"]["rows"]) == (2, 2, 0) and after["gb"] == before["gb"]
    assert dates.report()[1]
    dates.rebuild()
    assert by_market() == after


def test_dat_3_two_lakes_in_one_database(lake, tmp_path, monkeypatch):
    store.write_table(TABLE, rows("us", 4.0))
    one = dates.answer()
    monkeypatch.setattr(store, "DATA_DIR", tmp_path / "second")
    (tmp_path / "second").mkdir()
    assert dates.answer() == []
    store.write_table(TABLE, rows("jp", 4.0))
    assert list(by_market()) == ["jp"]
    monkeypatch.setattr(store, "DATA_DIR", lake)
    assert dates.answer() == one
    lake.rename(tmp_path / "moved")
    monkeypatch.setattr(store, "DATA_DIR", tmp_path / "moved")
    assert dates.answer() == one                                                 # the id is in the lake, not in its address


def test_the_catalog_is_in_the_register():
    import sqlalchemy as sa

    from dth import register as r

    reg = SqlRegister.open()
    reg.describe_catalog(), reg.describe_catalog()
    with reg._transaction(writes=False) as c:
        assert set(c.scalars(sa.select(r.dataset.c.id))) == set(store.all_specs())
        got = list(c.scalars(sa.select(r.dataset_source.c.source).where(r.dataset_source.c.dataset == TABLE).order_by(r.dataset_source.c.position)))
        assert got == store.spec_of(TABLE).sources
        assert "macro" in set(c.scalars(sa.select(r.category.c.id))) and c.scalar(sa.select(r.source.c.trust).where(r.source.c.id == "treasury")) == "official"
    assert reg.settings == settings()
