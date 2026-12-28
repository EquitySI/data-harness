#!/usr/bin/env python3
"""Discover and explain tables (wraps `dth list`, `dth describe`, `dth find`).

    python scripts/describe.py                       every table with rows and date range (= dth list; --domain prices|macro|...)
    python scripts/describe.py fundamental_facts     columns, key, time semantics, caveats (= dth describe)
    python scripts/describe.py --find brent crude    search tables, macro series, instruments, sectors (= dth find)
Needs the `dth` command (`make install` in the dth repository). Standard library only.
"""
import shutil
import subprocess
import sys

if not shutil.which("dth"):
    sys.exit("`dth` not found: run `make install` in the dth repository (see SKILL.md)")
args = sys.argv[1:]
if args and args[0] == "--find":
    cmd = ["dth", "find", *args[1:]]
elif args and not args[0].startswith("-"):
    cmd = ["dth", "describe", *args]
else:
    cmd = ["dth", "list", *args]
sys.exit(subprocess.call(cmd))
