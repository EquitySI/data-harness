#!/usr/bin/env python3
"""Check the lake against the catalog (wraps `dh validate`): schema, keys, nulls, checks, foreign keys, freshness.

    python scripts/validate.py                       every table; exit 1 on ERROR
    python scripts/validate.py free_float macro_series
Needs the `dh` command (`make install` in the data-harness repository). Standard library only.
"""
import shutil
import subprocess
import sys

if not shutil.which("dh"):
    sys.exit("`dh` not found: run `make install` in the data-harness repository (see SKILL.md)")
sys.exit(subprocess.call(["dh", "validate", *sys.argv[1:]]))
