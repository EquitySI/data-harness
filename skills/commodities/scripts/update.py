#!/usr/bin/env python3
"""Download / update the data of the `commodities` skill: commodity_positioning_1w, positioning_1w, commodity_fundamentals, future_ohlcv_1d.

    python scripts/update.py             incremental: new days, new symbols get full history
    python scripts/update.py --full      rebuild history of these tables
    python scripts/update.py --only vn   limit to markets / sources (comma list)
    python scripts/update.py --plan      what would run and how long it takes;  --detach runs it in the background,  --follow / --status / --cancel
Needs the `dh` command (make install in the data-harness repository). Standard library only.
"""
import shutil
import subprocess
import sys

if not shutil.which("dh"):
    sys.exit("`dh` not found: run `make install` in the data-harness repository (see /dh:manager)")
sys.exit(subprocess.call(["dh", "update", "--skill", "commodities", *sys.argv[1:]]))
