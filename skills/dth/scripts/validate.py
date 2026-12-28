#!/usr/bin/env python3
"""Check the lake against the catalog (wraps `dth validate`): schema, keys, nulls, checks, foreign keys, freshness.

    python scripts/validate.py                       every table; exit 1 on ERROR
    python scripts/validate.py free_float macro_series
Needs the `dth` command (`make install` in the dth repository). Standard library only.
"""
import shutil
import subprocess
import sys

if not shutil.which("dth"):
    sys.exit("`dth` not found: run `make install` in the dth repository (see SKILL.md)")
sys.exit(subprocess.call(["dth", "validate", *sys.argv[1:]]))
