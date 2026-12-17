#!/usr/bin/env python3
"""Retrieve rows of a `indices-etf-factors` table to the screen, CSV or Parquet.

    python scripts/retrieve.py options_summary_1d --market us --symbols AAPL --start 2024-01-01
    python scripts/retrieve.py options_summary_1d --limit 20 --out /tmp/x.csv        (.csv or .parquet)
Tables: options_summary_1d, etf_ohlcv_1d, factor_returns_1d, index_ohlcv_1d, index_valuation_1d, index_membership, index_rebalance_events, index_weights. Explanations: references/tables.md. Needs the `dh` command. Standard library only.
"""
import shutil
import subprocess
import sys

if not shutil.which("dh"):
    sys.exit("`dh` not found: run `make install` in the data-harness repository (see /dh:manager)")
sys.exit(subprocess.call(["dh", "get", *sys.argv[1:]]))
