"""What a robots.txt allows (RFC 9309): the group of our name, else the group of everybody; the longest rule that matches wins, and an allow wins a tie."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import quote, unquote_to_bytes

NAME = "dth"
READ = 512 * 1024                 # bytes of the file that count; the RFC asks for at least 500 KiB


@dataclass
class Rules:
    rules: list[tuple[bool, str]] = field(default_factory=list)          # allowed?, path pattern
    delay: float = 0.0                                                   # seconds between two requests

    def forbids(self, path: str) -> str | None:
        """The rule that forbids this path with its query, or None."""
        path, best = _same(path), (-1, True, "")
        for allowed, pattern in self.rules:
            if _matches(_same(pattern), path):
                best = max(best, (len(_same(pattern)), allowed, pattern))
        return None if best[1] else f"Disallow: {best[2]}"


def parse(text: str) -> Rules:
    groups: dict[str, Rules] = {}
    names: list[str] = []
    in_rules = False
    for line in text.lstrip("\ufeff").splitlines():
        field_, colon, value = line.partition("#")[0].partition(":")
        field_, value = field_.strip().lower(), value.strip()
        if not colon:
            continue
        if field_ == "user-agent":
            names = [value.lower()] if in_rules else [*names, value.lower()]
            in_rules = False
            groups.setdefault(names[-1], Rules())
        elif field_ in ("allow", "disallow", "crawl-delay"):
            in_rules = True
            for group in (groups[n] for n in names):
                if field_ == "crawl-delay":
                    group.delay = max(group.delay, _seconds(value))
                elif value:                                               # an empty rule forbids and allows nothing
                    group.rules.append((field_ == "allow", value))
    return groups.get(NAME) or groups.get("*") or Rules()


def _seconds(text: str) -> float:
    return float(text) if re.fullmatch(r"\d{1,9}(\.\d{1,3})?", text) else 0.0


def _same(path: str) -> str:
    """Paths that mean the same, written the same way."""
    return re.sub(r"%[0-9a-fA-F]{2}|[^\x21-\x7e]+", lambda m: quote(unquote_to_bytes(m[0]) if m[0][0] == "%" else m[0], safe="-._~"), path)


def _matches(pattern: str, path: str) -> bool:
    end = pattern.endswith("$")
    parts = (pattern[:-1] if end else pattern).split("*")
    if not path.startswith(parts[0]):
        return False
    at = len(parts[0])
    for part in parts[1:-1]:
        at = path.find(part, at)
        if at < 0:
            return False
        at += len(part)
    last = parts[-1] if len(parts) > 1 else ""
    if not end:
        return path.find(last, at) >= 0
    return path[at:].endswith(last) if len(parts) > 1 else at == len(path)
