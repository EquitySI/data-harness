#!/usr/bin/env python3
"""Retrieve rows of any data-harness table to the screen, CSV or Parquet (wraps `dh get`).

    python scripts/retrieve.py future_ohlcv_1d --symbols CL=F,GC=F --start 2024-01-01
    python scripts/retrieve.py equity_ohlcv_1d --market us --symbols AAPL --where "close>=100" --sort=-date --limit 20 --out /tmp/x.csv
Tables are documented in references/domains/*.md; check the table's point-in-time block before joining it to prices.
Needs the `dh` command (`make install` in the data-harness repository). Standard library only.
"""
import shutil
import subprocess
import sys

if not shutil.which("dh"):
    sys.exit("`dh` not found: run `make install` in the data-harness repository (see SKILL.md)")
sys.exit(subprocess.call(["dh", "get", *sys.argv[1:]]))
