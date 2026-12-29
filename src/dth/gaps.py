"""What an update did not get (rules UPD-R1 and UPD-R2).

A job asks its sources through `Gaps`. What an error took away (an exchange list, or symbols) is asked for once more when the job is through with the
rest, and what is still missing then is the answer of `settle`. That a source does not know a symbol is an answer and no error: it does not come here.
"""

from __future__ import annotations

import time
from collections import Counter
from collections.abc import Callable, Iterable
from contextlib import contextmanager
from typing import Any, Iterator

PAUSE = 30                                    # seconds before the second time: a lock, a limit or a busy server may be over
BATCH = 400                                   # symbols in one question: their whole history is in memory at once
REASON_LENGTH = 200
Ask = Callable[[list[str]], dict[str, str]]   # asks for these symbols, stores what comes -> symbol: why an error lost it


class Incomplete(Exception):
    """A source gave a part of a list: `got`."""

    def __init__(self, got: Any, reason: str):
        super().__init__(reason)
        self.got = got


def say(error: BaseException) -> str:
    text = " ".join(str(error).split())
    return (text if isinstance(error, Incomplete) else f"{type(error).__name__}: {text}")[:REASON_LENGTH]


class Gaps:
    def __init__(self, *, log: Callable[[str], None] = print, sleep: Callable[[float], None] = time.sleep):
        self.log, self.sleep = log, sleep
        self._lists: list[tuple[str, Callable[[], Any], Callable[[Any], None]]] = []
        self._lost: dict[Ask, dict[str, tuple[str, str]]] = {}              # ask -> symbol -> market, reason

    def listing(self, market: str, fetch: Callable[[], Any], use: Callable[[Any], None]) -> str | None:
        """Fetch the list of a market and use it. -> why it failed; `settle` fetches it again. An error of `use` is no gap: it ends the job."""
        reason = self._fetch(market, fetch, use)
        if reason:
            self._lists.append((market, fetch, use))
        return reason

    def ask(self, ask: Ask, symbols: Iterable[str], market_of: dict[str, str]) -> None:
        symbols = list(symbols)
        lost = ask(symbols)
        for earlier in self._lost.values():                                 # another list of this job had the symbol too, and now it was answered
            for s in symbols:
                earlier.pop(s, None)
        if lost:
            self._lost.setdefault(ask, {}).update({s: (market_of[s], why) for s, why in lost.items()})

    def settle(self) -> list[dict]:
        """Ask once more for everything that is missing. -> what still is: {"market", "symbols": how many, or None for a list, "reason"}."""
        out: list[dict] = []
        if not self._lists and not any(self._lost.values()):
            return out
        self.log(f"asking again for what an error took away, in {PAUSE} s")
        self.sleep(PAUSE)
        lists, self._lists = self._lists, []
        for market, fetch, use in lists:                                    # first: the symbols of such a list can get lost as well
            reason = self._fetch(market, fetch, use)
            if reason:
                out.append({"market": market, "symbols": None, "reason": reason})
        still: dict[tuple[str, str], str] = {}
        for ask, lost in self._lost.items():
            symbols = list(lost)
            for i in range(0, len(symbols), BATCH):
                still |= {(lost[s][0], s): why for s, why in ask(symbols[i:i + BATCH]).items()}
        for market in sorted({m for m, _ in still}):
            reasons = Counter(why for (m, _), why in still.items() if m == market)
            out.append({"market": market, "symbols": reasons.total(), "reason": reasons.most_common(1)[0][0]})
        for m in out:
            self.log(f"! {line(m)}")
        return out

    def _fetch(self, market: str, fetch: Callable[[], Any], use: Callable[[Any], None]) -> str | None:
        reason = None
        try:
            got = fetch()
        except Incomplete as e:
            got, reason = e.got, say(e)
        except Exception as e:
            got, reason = None, say(e)
        if reason:
            self.log(f"! list of {market}: {reason}")
        if got is not None:
            use(got)
        return reason


def line(missing: dict) -> str:
    """One entry of `settle` for a person."""
    n = missing["symbols"]
    what = "its list of symbols" if n is None else f"{n:,} symbol{'' if n == 1 else 's'}"
    return f"{missing['market']}: {what} ({missing['reason']})"


_CURRENT: Gaps | None = None


@contextmanager
def job(log: Callable[[str], None]) -> Iterator[Gaps]:
    global _CURRENT
    before, _CURRENT = _CURRENT, Gaps(log=log)
    try:
        yield _CURRENT
    finally:
        _CURRENT = before


def current() -> Gaps:
    if _CURRENT is None:
        raise RuntimeError("a job of `dth update` is not running: nobody would hear what is missing")
    return _CURRENT
