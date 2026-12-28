"""The environment variables of this project: `DTH_<NAME>`, with the old name `DH_<NAME>` as a fallback.

A set `DTH_*` variable wins over its `DH_*` twin. An empty one counts as not set (Compose passes empty values for variables nobody set).
Standard library only: the thin command line path imports this.
"""

from __future__ import annotations

import os
from collections.abc import Mapping

PREFIXES = ("DTH_", "DH_")      # the order is the priority; DH_ is the name of earlier versions


def get(name: str, default: str = "", env: Mapping[str, str] | None = None) -> str:
    """The value of DTH_<name>, else of DH_<name>, else `default`."""
    env = os.environ if env is None else env
    for prefix in PREFIXES:
        value = env.get(prefix + name, "")
        if value.strip():
            return value
    return default
