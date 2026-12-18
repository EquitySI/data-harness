"""data-harness: one uniform format for market data, plus the tools to find, load, join and validate it.

The public names below load their module on first use (PEP 562), so `import data_harness` - and therefore the `dh` command's
`--help`, `--version` and the thin daemon client - never imports polars, duckdb, pyarrow or yaml.
"""

from __future__ import annotations

import importlib

__version__ = "0.1.0"

_LAZY = {
    "catalog": ("describe", "find", "list_tables", "spec"),
    "normalize": ("ingest_staged", "normalize_dataframe", "save_raw_artifact"),
    "pdf_preprocess": ("compare_extractions", "convert_pdf_to_markdown", "cross_check_loop", "preprocess_pdf"),
    "store": ("load", "scan", "sql", "write_table"),
    "pit": ("asof_join", "available_asof", "free_float_asof", "fundamentals_asof"),
}
_HOME = {name: module for module, names in _LAZY.items() for name in names}

__all__ = sorted(_HOME)


def __getattr__(name: str):
    module = _HOME.get(name)
    if module is not None:
        value = getattr(importlib.import_module(f".{module}", __name__), name)
        globals()[name] = value
        return value
    if not name.startswith("_"):  # submodules used as attributes (`data_harness.store`), as they were when everything was imported here
        try:
            return importlib.import_module(f".{name}", __name__)
        except ModuleNotFoundError as e:
            if e.name != f"{__name__}.{name}":
                raise
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted([*globals(), *__all__])
