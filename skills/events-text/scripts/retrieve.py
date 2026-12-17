#!/usr/bin/env python3
"""Retrieve rows of a `events-text` table to the screen, CSV or Parquet.

    python scripts/retrieve.py central_bank_comms --market us --symbols AAPL --start 2024-01-01
    python scripts/retrieve.py central_bank_comms --limit 20 --out /tmp/x.csv        (.csv or .parquet)
Tables: central_bank_comms, earnings_events, filings, insider_trades, filing_documents, news_articles, research_reports, text_posts. Explanations: references/tables.md. Needs the `dh` command. Standard library only.
"""
import shutil
import subprocess
import sys

if not shutil.which("dh"):
    sys.exit("`dh` not found: run `make install` in the data-harness repository (see /dh:manager)")
sys.exit(subprocess.call(["dh", "get", *sys.argv[1:]]))
