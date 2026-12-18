"""Where things live. No configuration: the code (catalog, skills) is the repository, the data is under ~/.cache/equitysi-dh."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]           # source checkout (editable install): catalog/, skills/, docs/
HOME = Path.home() / ".cache" / "equitysi-dh"        # everything `make install` creates and `dh uninstall` removes
DATA_DIR = HOME / "data"                             # the parquet lake, hive partitioned
CACHE_DIR = HOME / "cache"                           # download scratch, logs
RAW_DIR = HOME / "raw"                               # raw HTML/PDF/XLSX artifacts (<source>/<doc_hash>.<ext>, never in git)
STATS_FILE = HOME / "stats.json"                     # row counts / coverage of the local lake (dh stats)
RUN_DIR = HOME / "run"                               # `dh daemon`: dh.sock (0600) + dh.pid + dh.log; the directory is 0700
SOCKET_FILE = RUN_DIR / "dh.sock"
PID_FILE = RUN_DIR / "dh.pid"
CATALOG_DIR = ROOT / "catalog"
TABLES_DIR = CATALOG_DIR / "tables"
COLUMNS_FILE = CATALOG_DIR / "columns.yaml"
NORMALIZATION_FILE = CATALOG_DIR / "normalization.yaml"
