"""Data sources that a person or an agent adds without writing Python: `dth source find | look | add | list | show | remove` and `dth update NAME`.

    text          what came from a source, marked as such in every output (SRC-7)
    fetch         one answer from a public address: which addresses, robots.txt, limits, keys (SRC-1, SRC-2, SRC-6)
    robots        what a robots.txt allows
    formats       CSV, JSON, JSON lines, Parquet and XLSX, also in ZIP or GZIP, to a table of raw columns (SRC-2)
    description   what dth knows about a source: data, never code
    values        the type of a column and its strict conversion (SRC-5)
    propose       names, types, dates, key and category of a table that nobody has described yet
    loading       the checks of a load and what is new, changed or equal in it (SRC-3, SRC-4, SRC-5)
    tables        the descriptions and rows in the lake, and the table spec made from a description
    catalogues    the search in open data catalogues
    command       `dth source ...`
"""
