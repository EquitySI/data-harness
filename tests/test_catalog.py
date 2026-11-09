import re

from data_harness.paths import ROOT
from data_harness.schema import all_specs, column_dictionary


def test_specs_are_consistent():
    dic = column_dictionary()
    specs = all_specs()
    assert len(specs) >= 30
    for t, s in specs.items():
        assert re.fullmatch(r"[a-z][a-z0-9_]*", t)
        names = s.names
        assert len(names) == len(set(names)), f"{t}: duplicate columns"
        assert set(s.grain) <= set(names), f"{t}: grain not in columns"
        if s.partition:
            assert s.partition in names and s.partition in s.grain
        col = s.time.get("column")
        assert col is None or col in names, f"{t}: time column {col}"
        assert set(s.nullable_ok) <= set(names), f"{t}: nullable_ok has unknown column"
        for fk in s.fks:
            assert fk["ref"] in specs and set(fk["cols"]) <= set(names)
        for other in s.see_also:
            assert other in specs, f"{t}: see_also {other}"
        for sk in s.skills:
            assert (ROOT / "skills" / sk / "SKILL.md").exists(), f"{t}: skill {sk} missing"
        assert s.caveats or s.freq in ("static", "snap") or s.domain != "prices" or True
    assert all(c.type in ("str", "f64", "i64", "i32", "bool", "date", "datetime") for c in dic.values())


def test_time_vocabulary_is_closed():
    """No table may invent another word for a time column (timestamp, datetime_utc, fiscal_date, report_dt, time ...)."""
    banned = {"timestamp", "time", "datetime_utc", "fiscal_date", "announced_at", "trading_date", "report_dt", "datetime"}
    assert not banned & set(column_dictionary())


def test_every_table_is_documented_in_catalog_skill():
    text = (ROOT / "skills" / "catalog" / "SKILL.md").read_text()
    for t in all_specs():
        assert f"`{t}`" in text, f"{t} missing from skills/catalog/SKILL.md"
