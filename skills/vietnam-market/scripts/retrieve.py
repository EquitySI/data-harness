#!/usr/bin/env python3
"""Retrieve rows of a `vietnam-market` table to the screen, CSV or Parquet.

    python scripts/retrieve.py capital_events --market us --symbols AAPL --start 2024-01-01
    python scripts/retrieve.py capital_events --limit 20 --out /tmp/x.csv        (.csv or .parquet)
Tables: capital_events, foreign_flow_1d, order_flow_1d, fundamental_facts, fundamental_ratios, macro_series, equity_ohlcv_1d, future_ohlcv_1d, index_ohlcv_1d, index_valuation_1d, classification, classification_nodes, index_membership, free_float, ownership_holders, ownership_network_edges, ownership_network_nodes, ownership_subsidiaries. Explanations: references/tables.md. Needs the `dh` command. Standard library only.
"""
import shutil
import subprocess
import sys

if not shutil.which("dh"):
    sys.exit("`dh` not found: run `make install` in the data-harness repository (see /dh:manager)")
sys.exit(subprocess.call(["dh", "get", *sys.argv[1:]]))
