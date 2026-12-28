"""Where things live. The code (catalog, skill) is the repository or the wheel; the data is one folder, HOME.

HOME is, first match wins: DTH_HOME (or its old name DH_HOME); `~/.cache/equitysi-dh` when it holds a data lake (the place of earlier versions:
used where it is, never moved); else `~/.lazyquant/dth`.
"""

from __future__ import annotations

import os
from pathlib import Path

from . import env

PACKAGE = Path(__file__).resolve().parent
ROOT = PACKAGE.parents[1]                            # source checkout (editable install): catalog/, skills/, docs/


def holds_lake(home: Path) -> bool:
    """Is there a data lake in this folder? An empty folder, or one with only a cache or a daemon socket, is not one."""
    try:
        with os.scandir(home / "data") as entries:
            return any(not e.name.startswith(".") for e in entries)
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError:                                  # there, but not readable: say so later instead of starting a second lake now
        return True


def old_home() -> Path:
    return Path.home() / ".cache" / "equitysi-dh"


def default_home() -> Path:
    return Path.home() / ".lazyquant" / "dth"


def plugin_folder() -> Path:
    """The plugin that `dth install` hands to Claude Code, Codex and omp: the manifests and the skill, not the repository around them. They keep this
    path, so it does not follow DTH_HOME."""
    return Path.home() / ".lazyquant" / "dth-plugin"


def find_home() -> Path:
    chosen = env.get("HOME").strip()                 # point a container or a wheel install at a mounted data lake
    if chosen:
        return Path(chosen).expanduser()
    return old_home() if holds_lake(old_home()) else default_home()


HOME = find_home()                                   # everything `make install` creates and `dth uninstall` removes after its confirmation
DATA_DIR = HOME / "data"                             # the parquet lake, hive partitioned
CACHE_DIR = HOME / "cache"                           # download scratch, logs
RAW_DIR = HOME / "raw"                               # raw HTML/PDF/XLSX artifacts (<source>/<doc_hash>.<ext>, never in git)
STATS_FILE = HOME / "stats.json"                     # row counts / coverage of the local lake (dth stats)
RUN_DIR = HOME / "run"                               # `dth daemon`: dth.sock (0600) + dth.pid + dth.log; the directory is 0700
SOCKET_FILE = RUN_DIR / "dth.sock"
PID_FILE = RUN_DIR / "dth.pid"
CATALOG_DIR = (ROOT / "catalog" if (ROOT / "catalog" / "columns.yaml").is_file()      # checkout / editable install
               else PACKAGE / "_catalog")                                                # wheel: force-included by pyproject
TABLES_DIR = CATALOG_DIR / "tables"
COLUMNS_FILE = CATALOG_DIR / "columns.yaml"
NORMALIZATION_FILE = CATALOG_DIR / "normalization.yaml"
IS_CHECKOUT = (ROOT / "skills" / "dth" / "SKILL.md").is_file()
PLUGIN_ROOT = ROOT if IS_CHECKOUT else PACKAGE / "_plugin"     # where the plugin manifests and skills/ are; see plugin_folder
SKILLS_DIR = PLUGIN_ROOT / "skills"
