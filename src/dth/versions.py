"""When the version and the collection time of a table in a market change (rule DAT-1). Pure: no files, no database, no clock."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime


@dataclass(frozen=True, slots=True)
class Content:
    """What the lake stores for one table in one market."""

    digest: str
    rows: int
    data_to: date | None


GONE = Content("", 0, None)         # the market is not in the lake any more


@dataclass(frozen=True, slots=True)
class Entry:
    """What the register says about it."""

    content: Content
    version: int
    collected_at: datetime


def after(old: Entry | None, now: Content, *, collected: bool, at: datetime) -> Entry | None:
    """The entry after an update that left `now` in the lake. `collected`: the update asked the source for this market.

    Changed data: one version more. The same data, collected again: the time only. Neither: nothing.
    """
    if old is None:
        return None if now == GONE else Entry(now, 1, at)
    if now.digest != old.content.digest:
        return Entry(now, old.version + 1, at)
    return replace(old, content=now, collected_at=at if collected else old.collected_at)
