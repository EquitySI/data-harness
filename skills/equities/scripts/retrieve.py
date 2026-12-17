#!/usr/bin/env python3
"""Retrieve rows of a `equities` table to the screen, CSV or Parquet.

    python scripts/retrieve.py capital_events --market us --symbols AAPL --start 2024-01-01
    python scripts/retrieve.py capital_events --limit 20 --out /tmp/x.csv        (.csv or .parquet)
Tables: capital_events, insider_trades, investor_flow_1d, short_interest, corporate_actions, equity_ohlcv_1d, classification, classification_nodes, delisting_events, institutional_holdings, share_structure. Explanations: references/tables.md. Needs the `dh` command. Standard library only.
"""
import shutil
import subprocess
import sys

if not shutil.which("dh"):
    sys.exit("`dh` not found: run `make install` in the data-harness repository (see /dh:manager)")
sys.exit(subprocess.call(["dh", "get", *sys.argv[1:]]))
