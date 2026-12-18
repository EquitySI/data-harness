"""Where things live. The code (catalog, skills) is the repository; the data is under ~/.cache/equitysi-dh unless DH_HOME is set."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]           # source checkout (editable install): catalog/, skills/, docs/
_home_env = os.environ.get("DH_HOME", "").strip()    # point a container or a wheel install at a mounted data lake
HOME = Path(_home_env).expanduser() if _home_env else Path.home() / ".cache" / "equitysi-dh"   # everything `make install` creates and `dh uninstall` removes
DATA_DIR = HOME / "data"                             # the parquet lake, hive partitioned
CACHE_DIR = HOME / "cache"                           # download scratch, logs
RAW_DIR = HOME / "raw"                               # raw HTML/PDF/XLSX artifacts (<source>/<doc_hash>.<ext>, never in git)
STATS_FILE = HOME / "stats.json"                     # row counts / coverage of the local lake (dh stats)
RUN_DIR = HOME / "run"                               # `dh daemon`: dh.sock (0600) + dh.pid + dh.log; the directory is 0700
SOCKET_FILE = RUN_DIR / "dh.sock"
PID_FILE = RUN_DIR / "dh.pid"
CATALOG_DIR = (ROOT / "catalog" if (ROOT / "catalog" / "columns.yaml").is_file()      # checkout / editable install
               else Path(__file__).resolve().parent / "_catalog")                        # wheel: force-included by pyproject
TABLES_DIR = CATALOG_DIR / "tables"
COLUMNS_FILE = CATALOG_DIR / "columns.yaml"
NORMALIZATION_FILE = CATALOG_DIR / "normalization.yaml"
