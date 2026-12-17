"""data-harness: one uniform format for market data, plus the tools to find, load, join and validate it."""

from .catalog import describe, find, list_tables, spec
from .normalize import ingest_staged, normalize_dataframe, save_raw_artifact
from .pdf_preprocess import compare_extractions, convert_pdf_to_markdown, cross_check_loop, preprocess_pdf
from .store import load, scan, sql, write_table
from .pit import asof_join, available_asof, free_float_asof, fundamentals_asof

__all__ = [
    "asof_join", "available_asof", "compare_extractions", "convert_pdf_to_markdown", "cross_check_loop", "describe", "find",
    "free_float_asof", "fundamentals_asof", "ingest_staged", "list_tables", "load", "normalize_dataframe", "preprocess_pdf",
    "save_raw_artifact",
    "scan", "spec", "sql", "write_table",
]
__version__ = "0.1.0"
