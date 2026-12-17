#!/usr/bin/env python3
"""Retrieve rows of a `fundamentals` table to the screen, CSV or Parquet.

    python scripts/retrieve.py earnings_events --market us --symbols AAPL --start 2024-01-01
    python scripts/retrieve.py earnings_events --limit 20 --out /tmp/x.csv        (.csv or .parquet)
Tables: earnings_events, fundamental_concepts, fundamental_facts, fundamental_ratios, fundamental_snapshot, share_structure, filing_documents. Explanations: references/tables.md. Needs the `dh` command. Standard library only.
"""
import shutil
import subprocess
import sys

if not shutil.which("dh"):
    sys.exit("`dh` not found: run `make install` in the data-harness repository (see /dh:manager)")
sys.exit(subprocess.call(["dh", "get", *sys.argv[1:]]))
