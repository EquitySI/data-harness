#!/usr/bin/env python3
"""Download / update data-harness tables (wraps `dh update`).

    python scripts/update.py --domain commodities        one domain group (alias: --skill commodities)
    python scripts/update.py future_ohlcv_1d macro       tables, refresh jobs or domain groups
    python scripts/update.py --all                       everything (incremental: new days; new symbols get full history)
    python scripts/update.py --domain macro --full       rebuild the history of these tables
    python scripts/update.py --domain macro --dry-run    what would run and how long (= --plan); --only us,jp; --detach / --follow / --status / --cancel
Domain groups: equities, indices-etf-factors, market-structure, commodities, fx-crypto, macro, fundamentals, vietnam-market, events-text.
Needs the `dh` command (`make install` in the data-harness repository). Standard library only.
"""
import shutil
import subprocess
import sys

if not shutil.which("dh"):
    sys.exit("`dh` not found: run `make install` in the data-harness repository (see SKILL.md)")
sys.exit(subprocess.call(["dh", "update", *["--plan" if a == "--dry-run" else a for a in sys.argv[1:]]]))
