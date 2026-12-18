#!/usr/bin/env python3
"""Discover and explain tables (wraps `dh list`, `dh describe`, `dh find`).

    python scripts/describe.py                       every table with rows and date range (= dh list; --domain prices|macro|...)
    python scripts/describe.py fundamental_facts     columns, key, time semantics, caveats (= dh describe)
    python scripts/describe.py --find brent crude    search tables, macro series, instruments, sectors (= dh find)
Needs the `dh` command (`make install` in the data-harness repository). Standard library only.
"""
import shutil
import subprocess
import sys

if not shutil.which("dh"):
    sys.exit("`dh` not found: run `make install` in the data-harness repository (see SKILL.md)")
args = sys.argv[1:]
if args and args[0] == "--find":
    cmd = ["dh", "find", *args[1:]]
elif args and not args[0].startswith("-"):
    cmd = ["dh", "describe", *args]
else:
    cmd = ["dh", "list", *args]
sys.exit(subprocess.call(cmd))
