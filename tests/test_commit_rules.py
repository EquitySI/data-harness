"""DAT-1 to DAT-3 on the real commit protocol, with a crash, an error or a lost answer at any step (logic/commit_world.py)."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from itertools import product

from hypothesis import strategies as st

from dth.versions import GONE, Content, Entry, after
from logic import saved
from logic.commit_record import record
from logic.commit_world import FILES, MOMENTS, World
from logic.every import every

# Hypothesis remembers every value it draws: with a value per file and per step, the 100,000 stories of the gate need gigabytes. So one value is a whole update,
# and one is a whole script.
WRITES = [{f: v for f, v in zip(FILES, values) if v != "-"} for values in product((1, 2, 3, None, "-"), repeat=len(FILES))]      # None: the file goes
ASKED = [{f for f, yes in zip(FILES, chosen) if yes} for chosen in product((False, True), repeat=len(FILES))]
UPDATES = st.lists(st.sampled_from(list(product(WRITES, ASKED, ("", "", "", "cancelled")))), min_size=1, max_size=4)
SCRIPTS = (st.binary(max_size=60) | st.binary(min_size=10, max_size=60)).map(lambda steps: [(("ok",) * 12 + MOMENTS[1:])[b % 16] for b in steps])
STORIES = st.tuples(st.sampled_from([w for w in WRITES if None not in w.values()]), UPDATES, SCRIPTS)
ONE = [({"a": 2, "b": 2}, {"a", "b"}, "")]
AT = datetime(2026, 1, 5, tzinfo=timezone.utc)


def start(lake: dict[str, int], script: list[str]) -> World:
    world = World()
    world.live = dict(lake)
    world.settle()                     # an older lake gets its register
    world.script = iter(script)
    return world


def view(world: World) -> tuple[dict, dict]:
    """What a reader sees after a healthy process came by."""
    script, world.script = world.script, iter(())
    world.settle()
    world.script = script
    return dict(world.live), dict(world.entry)


def dies_at(n: int, moment: str = "dies_after") -> list[str]:
    return ["ok"] * n + [moment]


@every(STORIES, *(({"a": 1}, ONE, dies_at(n, m)) for n in range(5, 24) for m in MOMENTS[1:]))
def test_dat_1_the_version_grows_exactly_with_the_data(lake, updates, script):
    world = start(lake, script)
    for new, collected, stop in updates:
        live, entry = view(world)
        world.update(new, collected, stop)
        live2, entry2 = view(world)
        for path in FILES:
            old, now = entry.get((path, "x")), entry2.get((path, "x"))
            changed = live.get(path) != live2.get(path)
            step = (now.version if now else 0) - (old.version if old else 0)
            assert step == int(changed), f"DAT-1: {path} {live.get(path)} -> {live2.get(path)}, expected {int(changed)} version more, got {step}"
            if not changed and now != old:
                assert path in collected and now.content == old.content and now.collected_at > old.collected_at, f"DAT-1: {path} brought nothing new: only its time may change"


@every(STORIES, *(({"a": 1}, ONE, dies_at(n, m)) for n in range(5, 24) for m in MOMENTS[1:]), ({"a": 1}, [({"a": 2}, {"a"}, "cancelled")], []))
def test_dat_2_an_update_that_failed_changed_nothing(lake, updates, script):
    world = start(lake, script)
    for new, collected, stop in updates:
        before, runs = view(world), set(world.runs)
        world.update(new, collected, stop)
        after_ = view(world)
        for run in set(world.runs) - runs:
            state, reason = world.runs[run]["state"], world.runs[run]["reason"]
            assert state in ("done", "failed"), f"DAT-2: expected the run to be closed, got {state}"
            if state == "failed":
                assert reason, "DAT-2: a failed run has no reason"
                assert after_ == before, f"DAT-2: a failed update changed {before} to {after_}"
            else:
                want = {k: v for k, v in (before[0] | new).items() if v is not None}
                assert not stop and after_[0] == want, f"DAT-2: a finished update left {after_[0]}, expected {want}"
        if not set(world.runs) - runs:
            assert after_ == before, "DAT-2: an update without a run changed something"


def test_dat_2_a_commit_whose_answer_got_lost_is_no_failure():
    """An update that is reported as failed changed nothing. So one that did change the data must not be reported as failed."""
    new, collected, _ = ONE[0]
    calm = start({"a": 1}, [])
    first = calm.calls
    assert calm.update(new, collected) == "done"
    commit = next(call for call, e in zip(calm.at, calm.events) if e["event"] == "commit" and call > first) - first
    world = start({"a": 1}, dies_at(commit - 1, "answer_lost"))
    said = world.update(new, collected)
    assert world.runs["r1"]["state"] == "done" and next(world.script, None) is None, "DAT-2: the test did not lose the answer of the commit"
    assert (said, world.live) == ("done", {"a": 2, "b": 2}), f"DAT-2: the update is committed, expected done, got {said} and {world.live}"


@every(STORIES, *(({"a": 1}, ONE, dies_at(n, m)) for n in range(5, 24) for m in MOMENTS[1:]))
def test_dat_3_the_register_follows_the_lake(lake, updates, script):
    world = start(lake, script)
    for new, collected, stop in updates:
        world.update(new, collected, stop)
    view(world)
    assert world.registered() == world.live, f"DAT-3: the lake holds {world.live}, the register says {world.registered()}"
    assert not world.staged and not world.journals, "DAT-3: something was left behind"
    world.live["a"] = 99                                   # somebody else changed the lake, or it is an older one
    versions = world.versions()
    world.script = iter(())
    world.session().rebuild()
    assert world.registered() == world.live, f"DAT-3: rebuilt from {world.live}, got {world.registered()}"
    grown = {k: v - versions.get(k, 0) for k, v in world.versions().items()}
    assert grown == {k: int(k == "a") for k in grown}, f"DAT-3: a rebuild must keep the version of data that did not change, got {grown}"


CONTENTS = st.one_of(st.just(GONE), st.builds(Content, st.sampled_from(["x", "y"]), st.integers(1, 9), st.none() | st.dates(date(2020, 1, 1), date(2026, 1, 1))))
ENTRIES = st.none() | st.builds(Entry, CONTENTS, st.integers(1, 10**6), st.just(AT))


@every(st.tuples(ENTRIES, CONTENTS, st.booleans()))
def test_dat_1_the_rule_alone(old, now, collected):
    at = AT + timedelta(days=1)
    new = after(old, now, collected=collected, at=at)
    if old is None:
        assert new == (None if now == GONE else Entry(now, 1, at))
        return
    changed = now.digest != old.content.digest
    assert new.version == old.version + changed, f"DAT-1: expected version {old.version + changed}, got {new.version}"
    assert new.collected_at == (at if changed or collected else AT), "DAT-1: the time of collection is wrong"


def test_saved_commit_runs():
    expected, got = saved.runs("commit"), record()
    assert sorted(got) == sorted(expected), saved.ADVICE
    for name, events in got.items():
        wrong = saved.difference(expected[name], events)
        assert not wrong, f"the run {name}, {wrong}. {saved.ADVICE}"
