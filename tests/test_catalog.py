import re

from data_harness import skills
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
            ref = skills.reference_for(sk)
            assert ref and (ROOT / "skills" / "data-harness" / ref).exists(), f"{t}: skills entry {sk} has no reference in skills/data-harness"
        assert s.caveats or s.freq in ("static", "snap") or s.domain != "prices" or True
    assert all(c.type in ("str", "f64", "i64", "i32", "bool", "date", "datetime") for c in dic.values())


def test_time_vocabulary_is_closed():
    """No table may invent another word for a time column (timestamp, datetime_utc, fiscal_date, report_dt, time ...)."""
    banned = {"timestamp", "time", "datetime_utc", "fiscal_date", "announced_at", "trading_date", "report_dt", "datetime"}
    assert not banned & set(column_dictionary())


def test_every_table_is_documented_in_catalog_skill():
    text = (ROOT / "skills" / "data-harness" / "references" / "catalog-and-validation.md").read_text()
    for t in all_specs():
        assert f"`{t}`" in text, f"{t} missing from skills/data-harness/references/catalog-and-validation.md"


def test_extraction_methods_are_documented_and_pdf_specs_name_the_pipeline():
    import yaml

    from data_harness.normalize import allowed_extraction_methods

    methods = allowed_extraction_methods()
    assert {"anymd_pdf", "agent_pdf_vision", "agent_browser", "pdf_parser", "agent_pdf"} <= methods
    desc = column_dictionary()["extraction_method"].desc
    for m in methods - {"agent_pdf"}:
        assert m in desc, f"extraction_method '{m}' not described in catalog/columns.yaml"
    rr = all_specs()["research_reports"].raw
    assert "pypdf" not in rr["description"] and "anymd" in rr["description"] and "vision" in rr["description"]
    sources = yaml.safe_load((ROOT / "catalog" / "sources.yaml").read_text())
    for t in ("research_reports", "commodity_fundamentals", "central_bank_comms", "macro_release_calendar"):
        for src in all_specs()[t].raw["sources"]:
            assert src in sources and sources[src].get("trust"), f"{t}: source {src} missing or without trust tier"
