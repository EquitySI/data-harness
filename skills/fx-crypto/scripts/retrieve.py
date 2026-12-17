#!/usr/bin/env python3
"""Retrieve rows of a `fx-crypto` table to the screen, CSV or Parquet.

    python scripts/retrieve.py crypto_derivatives_1d --market us --symbols AAPL --start 2024-01-01
    python scripts/retrieve.py crypto_derivatives_1d --limit 20 --out /tmp/x.csv        (.csv or .parquet)
Tables: crypto_derivatives_1d, crypto_funding_8h, options_summary_1d, crypto_ohlcv_1d, fx_ohlcv_1d. Explanations: references/tables.md. Needs the `dh` command. Standard library only.
"""
import shutil
import subprocess
import sys

if not shutil.which("dh"):
    sys.exit("`dh` not found: run `make install` in the data-harness repository (see /dh:manager)")
sys.exit(subprocess.call(["dh", "get", *sys.argv[1:]]))
