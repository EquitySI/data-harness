"""Records runs of the real commit.Session for the TLA+ model, one event per line: python3 -m logic.commit_record <dir>"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from logic.commit_world import World

NEW = ({"a": 2, "b": 2}, ("a", "b"))


def _play(script: list[str], *updates: tuple) -> World:
    """An older lake with two files, then the updates, then a healthy process."""
    world = World()
    world.live = {"a": 1, "b": 1}
    world.settle()
    world.calls, world.script = 0, iter(script)
    for new, collected, *stop in updates or (NEW,):
        world.update(new, collected, *stop)
    world.settle()
    return world


def _dies(moment: str, event: str, nth: int = 1) -> list[str]:
    """The script of a process that dies at the call that makes the n-th `event`."""
    calm = _play([])
    call = [at for e, at in zip(calm.events, calm.at) if e["event"] == event][nth - 1]
    return ["ok"] * (call - 1) + [moment]


def record() -> dict[str, list[dict]]:
    """The events of every run, the same each time."""
    return {name: world.events for name, world in {
        "calm": _play([], NEW, ({"a": 2, "b": 3}, ("a", "b")), ({"a": 2}, ("a",))),
        "cancelled": _play([], ({"a": 5}, ("a",), "cancelled"), NEW),
        "dies_before_the_commit": _play(_dies("dies_before", "commit")),
        "dies_after_the_commit": _play(_dies("dies_after", "commit")),
        "dies_between_the_moves": _play(_dies("dies_after", "move"), NEW, ({"a": 3}, ("a",))),
        "dies_before_the_close": _play(_dies("dies_after", "move", 2)),
    }.items()}


def main(folder: Path) -> None:
    for name, events in record().items():
        (folder / f"{name}.ndjson").write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
