#!/usr/bin/env python3
"""Retrieve rows of a `market-structure` table to the screen, CSV or Parquet.

    python scripts/retrieve.py foreign_flow_1d --market us --symbols AAPL --start 2024-01-01
    python scripts/retrieve.py foreign_flow_1d --limit 20 --out /tmp/x.csv        (.csv or .parquet)
Tables: foreign_flow_1d, investor_flow_1d, short_interest, classification, delisting_events, index_membership, index_rebalance_events, index_weights, free_float, institutional_holdings, share_structure. Explanations: references/tables.md. Needs the `dh` command. Standard library only.
"""
import shutil
import subprocess
import sys

if not shutil.which("dh"):
    sys.exit("`dh` not found: run `make install` in the data-harness repository (see /dh:manager)")
sys.exit(subprocess.call(["dh", "get", *sys.argv[1:]]))
