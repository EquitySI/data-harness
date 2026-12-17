"""PDF preprocessing (Tesseract OSD rotation, DPI normalization), anymd Markdown, and the Markdown-vs-Vision loop.

The integration tests run the real tools (pdftoppm, tesseract with osd, anymd) on a PDF this file draws: a scan-like
document at 100 DPI whose first page is turned 90 degrees, second upright, third upside down. They fail, not skip,
when a tool is missing. Nothing leaves the machine: the "vision" side of the loop is the table the fixture drew.
"""

import json
import subprocess

import pytest
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader

from data_harness import cli
from data_harness import pdf_preprocess as pp

SCAN_DPI = 100
TABLE_LINES = [
    "Quarterly Results Statement",
    "All amounts in USD million unless stated otherwise.",
    "Reporting period ended 30 September 2026.",
    "",
    "Item                     Q3 2026      Q3 2025",
    "Revenue                  1,234.5      1,100.2",
    "Operating income           210.4        198.7",
    "Net income                (56.7)        88.1",
    "Total assets            9,876.0      9,500.3",
    "",
    "The board reviewed the results and approved them for",
    "publication. Revenue growth reflects higher volumes in",
    "the commodity segment and favourable currency effects.",
    "Net income turned negative because of an impairment.",
]
PROSE_LINES = [
    "Management discussion and analysis",
    "",
    "Demand for refined products stayed firm during the quarter",
    "while crude input costs eased from the levels of last year.",
    "The company kept its capital spending plan unchanged and",
    "expects to complete the maintenance programme on schedule.",
    "Liquidity remained adequate with undrawn credit facilities",
    "and no significant debt maturities before the next year.",
    "Risks include weaker margins, currency moves and delays",
    "in regulatory approvals for the new terminal project.",
]
# What the fixture drew on page 1: the reference reading for the vision side of the loop.
DRAWN_TABLE = [
    {"page": 1, "row": "Revenue", "column": "Q3 2026", "value": "1,234.5", "raw_unit": "USD million"},
    {"page": 1, "row": "Revenue", "column": "Q3 2025", "value": "1,100.2", "raw_unit": "USD million"},
    {"page": 1, "row": "Operating income", "column": "Q3 2026", "value": "210.4", "raw_unit": "USD million"},
    {"page": 1, "row": "Operating income", "column": "Q3 2025", "value": "198.7", "raw_unit": "USD million"},
    {"page": 1, "row": "Net income", "column": "Q3 2026", "value": "(56.7)", "raw_unit": "USD million"},
    {"page": 1, "row": "Net income", "column": "Q3 2025", "value": "88.1", "raw_unit": "USD million"},
    {"page": 1, "row": "Total assets", "column": "Q3 2026", "value": "9,876.0", "raw_unit": "USD million"},
    {"page": 1, "row": "Total assets", "column": "Q3 2025", "value": "9,500.3", "raw_unit": "USD million"},
]


def _page(lines: list[str], turn_ccw: int) -> Image.Image:
    img = Image.new("L", (int(8.5 * SCAN_DPI), int(11 * SCAN_DPI)), 255)
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=22)
    for i, line in enumerate(lines):
        draw.text((60, 60 + 34 * i), line, fill=0, font=font)
    return img.rotate(turn_ccw, expand=True) if turn_ccw else img


@pytest.fixture(scope="module")
def tools():
    missing = pp.missing_tools()
    if missing:
        pytest.fail(f"PDF tools missing: {', '.join(missing)} - install poppler-utils, tesseract-ocr (+osd) and anymd", pytrace=False)
    return pp.tool_paths()


@pytest.fixture(scope="module")
def scan_pdf(tmp_path_factory):
    path = tmp_path_factory.mktemp("scan") / "scan.pdf"
    pages = [_page(TABLE_LINES, 90), _page(PROSE_LINES, 0), _page(PROSE_LINES, 180)]
    pages[0].save(path, "PDF", resolution=SCAN_DPI, save_all=True, append_images=pages[1:])
    return path


@pytest.fixture(scope="module")
def prep(tools, scan_pdf, tmp_path_factory):
    return pp.preprocess_pdf(scan_pdf, tmp_path_factory.mktemp("prep"), dpi=300)


@pytest.fixture(scope="module")
def markdown(prep):
    return pp.convert_pdf_to_markdown(prep.upright_pdf)


# ---------------------------------------------------------------------------------------------- pure functions
def test_parse_osd_reads_tesseract_output():
    o = pp.parse_osd("Page number: 0\nOrientation in degrees: 270\nRotate: 90\nOrientation confidence: 13.79\nScript: Latin\nScript confidence: 16.33\n")
    assert (o.orientation, o.rotate, o.orientation_confidence, o.script, o.error) == (270, 90, 13.79, "Latin", None)
    assert pp.parse_osd("Too few characters. Skipping this page").error


def test_parse_pages():
    assert pp.parse_pages(None, 3) == [1, 2, 3]
    assert pp.parse_pages("1-2,5,2", 4) == [1, 2]
    assert pp.parse_pages("2-9", 4) == [2, 3, 4]
    with pytest.raises(ValueError):
        pp.parse_pages("3-1", 4)


def test_anymd_binary_falls_back_to_bun(monkeypatch, tmp_path):
    bun = tmp_path / ".bun" / "bin"
    bun.mkdir(parents=True)
    (bun / "anymd").write_text("#!/bin/sh\n")
    monkeypatch.setattr(pp.shutil, "which", lambda name: None)
    monkeypatch.setattr(pp.Path, "home", classmethod(lambda cls: tmp_path))
    assert pp.anymd_binary() == str(bun / "anymd")


def test_markdown_tables_and_records():
    md = "<!-- page 2 -->\n\nintro\n\n|Item|2026|2025|\n|-|-|-|\n|Revenue|1,234.5|1,100.2|\n|Net income|(56.7)|—|\n\ntext\n"
    tables = pp.markdown_tables(md)
    assert len(tables) == 1 and tables[0].page == 2 and tables[0].header == ["Item", "2026", "2025"]
    recs = pp.table_records(md, raw_unit="USD million")
    assert recs[0] == {"page": 2, "row": "Revenue", "column": "2026", "value": "1,234.5", "raw_unit": "USD million"}
    assert len(recs) == 4


def test_compare_extractions_finds_every_kind_of_mismatch():
    vision = [
        {"row": "Revenue", "column": "2026", "value": "1,234.5", "raw_unit": "USD million", "date": "2026-09-30"},
        {"row": "Net income", "column": "2026", "value": "(56.7)", "raw_unit": "USD million"},
        {"row": "Assets", "column": "2026", "value": "9,876.0", "raw_unit": "USD million"},
        {"row": "Debt", "column": "2026", "value": "500", "raw_unit": "USD million"},
        {"row": "Segment", "column": "2026", "value": "Refining"},
        {"row": "Capex", "column": "2026", "value": "12"},
    ]
    markdown = [
        {"row": "revenue ", "column": "2026", "value": "1234.5", "raw_unit": "million", "date": "30/09/2026"},   # same after normalization
        {"row": "Net income", "column": "2026", "value": "56.7", "raw_unit": "USD million"},                    # lost parentheses
        {"row": "Assets", "column": "2026", "value": "9,876.0", "raw_unit": "USD thousand"},                   # wrong scale
        {"row": "Segment", "column": "2026", "value": "Retail"},                                             # text
        {"row": "Capex", "column": "2026", "value": "—"},                                                    # null vs value
        {"row": "Goodwill", "column": "2026", "value": "40"},                                                # extra row
    ]
    rep = pp.compare_extractions(markdown, vision, tolerances={"value": 0.0})
    kinds = {(d.key[0], d.kind) for d in rep.discrepancies}
    assert kinds == {("net income", "sign"), ("assets", "unit"), ("debt", "missing_in_markdown"), ("segment", "text"),
                     ("capex", "null"), ("goodwill", "missing_in_vision")}
    assert not rep.matched and rep.compared == 7
    assert pp.compare_extractions([{"row": "a", "column": "b", "value": "10.04"}], [{"row": "a", "column": "b", "value": "10"}],
                                  tolerances={"value": 0.05}).matched
    assert not pp.compare_extractions([{"row": "a", "column": "b", "value": "10.04"}], [{"row": "a", "column": "b", "value": "10"}]).matched
    bad_date = pp.compare_extractions([{"row": "a", "column": "b", "date": "2026-09-30"}], [{"row": "a", "column": "b", "date": "2026-06-30"}])
    assert [d.kind for d in bad_date.discrepancies] == ["date"]


def test_cross_check_loop_corrects_until_match():
    vision = [{"page": 4, "row": "Net income", "column": "2026", "value": "(56.7)", "raw_unit": "USD million"},
              {"page": 4, "row": "Revenue", "column": "2026", "value": "1,234.5", "raw_unit": "USD million"}]
    seen = []

    def md(rnd, dpi, prev):
        seen.append((rnd, dpi, [d.kind for d in prev]))
        if rnd == 1:   # first reading lost the parentheses and the scale
            return [{"page": 4, "row": "Net income", "column": "2026", "value": "56.7", "raw_unit": "USD million"},
                    {"page": 4, "row": "Revenue", "column": "2026", "value": "1,234.5", "raw_unit": "USD thousand"}]
        return [dict(r) for r in vision]

    res = pp.cross_check_loop(md, lambda rnd, dpi, prev: vision)
    assert res.matched and res.unresolved == []
    assert [r["dpi"] for r in res.rounds] == [300, 400]
    assert seen == [(1, 300, []), (2, 400, ["sign", "unit"])]
    assert res.rounds[0]["report"]["matched"] is False and res.rounds[1]["report"]["matched"] is True


def test_cross_check_loop_marks_unresolved_cells_null_with_citation():
    vision = [{"page": 7, "row": "Debt", "column": "2026", "value": "500"}, {"page": 7, "row": "Cash", "column": "2026", "value": "80"}]
    md = [{"page": 7, "row": "Debt", "column": "2026", "value": "800"}, {"page": 7, "row": "Cash", "column": "2026", "value": "80"}]
    res = pp.cross_check_loop(lambda *a: md, lambda *a: vision, max_rounds=3)
    assert res.status == "unresolved" and len(res.rounds) == 3 and [r["dpi"] for r in res.rounds] == [300, 400, 400]
    by_row = {r["row"]: r for r in res.records}
    assert by_row["Debt"]["value"] is None and "page 7" in by_row["Debt"]["citation"]
    assert by_row["Cash"]["value"] == "80" and "citation" not in by_row["Cash"]
    assert len(res.unresolved) == 1 and "page 7" in res.unresolved[0]


def test_pdf_check_cli(tmp_path, capsys):
    a, b = tmp_path / "md.jsonl", tmp_path / "vision.json"
    a.write_text(json.dumps({"row": "Revenue", "column": "2026", "value": "(5)"}) + "\n")
    b.write_text(json.dumps([{"row": "Revenue", "column": "2026", "value": "5"}]))
    assert cli.main(["pdf-check", str(a), str(b)]) == 1
    assert "sign" in capsys.readouterr().out
    b.write_text(json.dumps([{"row": "Revenue", "column": "2026", "value": "-5"}]))
    assert cli.main(["pdf-check", str(a), str(b), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["matched"] is True


# ---------------------------------------------------------------------------------------------- real tools
def test_tesseract_osd_detects_rotation_and_pages_come_out_upright(prep, scan_pdf):
    assert prep.page_count == 3 and [p.source_page for p in prep.pages] == [1, 2, 3]
    assert [p.osd.orientation for p in prep.pages] == [270, 0, 180]
    assert [p.applied_rotation for p in prep.pages] == [90, 0, 180]
    assert prep.rotated_pages() == [1, 3]
    assert all(p.osd.orientation_confidence >= pp.MIN_OSD_CONFIDENCE for p in prep.pages)
    assert [p.verified_orientation for p in prep.pages] == [0, None, 0]
    assert pp.detect_orientation(prep.png(2)).orientation == 0   # the page left alone is upright too
    assert [int(pg.get("/Rotate", 0)) % 360 for pg in PdfReader(str(prep.upright_pdf)).pages] == [90, 0, 180]


def test_dpi_is_normalized_to_target(prep, scan_pdf):
    src = PdfReader(str(scan_pdf)).pages[0]
    img = next(iter(src.images)).image
    assert img.size == (1100, 850)   # the input page is a 100 DPI landscape scan
    for p in prep.pages:   # every output page: upright letter at 300 DPI, with the DPI recorded in the PNG
        assert (p.width_px, p.height_px, p.dpi) == (2550, 3300, 300)
        with Image.open(prep.png(p.page)) as im:
            assert im.size == (2550, 3300) and round(im.info["dpi"][0]) == 300
    retry = pp.rerender(prep, [1], 400)
    with Image.open(retry[1]) as im:
        assert im.size == (3400, 4400) and round(im.info["dpi"][0]) == 400


def test_manifest_records_angles_rotations_dpi_and_hash(prep, scan_pdf):
    m = pp.load_manifest(prep.out_dir)
    assert m["doc_hash"] == pp.file_doc_hash(scan_pdf) and len(m["doc_hash"]) == 64
    assert (m["page_count"], m["pages_processed"], m["target_dpi"]) == (3, 3, 300)
    assert m["detected_angles"] == [270, 0, 180] and m["applied_rotations"] == [90, 0, 180]
    assert m["upright_pdf"] == "upright.pdf" and all((prep.out_dir / p["png"]).exists() for p in m["pages"])
    assert m["tools"]["tesseract"].startswith("tesseract") and m["tools"]["anymd"]


def test_anymd_markdown_of_the_upright_pdf(tools, prep, markdown, scan_pdf):
    pages = pp.markdown_pages(markdown)
    assert set(pages) == {1, 2, 3}
    for word in ("Quarterly Results Statement", "USD million", "Revenue", "1,234.5", "(56.7)", "9,500.3"):
        assert word in pages[1], word
    assert "Management discussion" in pages[2] and "Management discussion" in pages[3]
    rows = {r["row"] for r in pp.table_records(markdown)}
    assert {"Revenue", "Net income", "Total assets"} <= rows
    sideways = pp.convert_pdf_to_markdown(scan_pdf, pages="1,3")   # the same pages without preprocessing are unreadable
    assert "Revenue" not in sideways and "Management discussion" not in sideways


def test_markdown_vs_vision_loop_on_real_pages(prep, markdown):
    """Round 1 reads anymd at 300 DPI; later rounds re-render the cited pages at 400 DPI and read them again with anymd."""
    def md_reader(rnd, dpi, prev):
        if rnd == 1:
            return [r | {"raw_unit": "USD million"} for r in pp.table_records(markdown) if r["page"] == 1]
        pages = sorted({d.page for d in prev if d.page})
        pngs = pp.rerender(prep, pages, dpi)
        pdf = pp.images_to_pdf([pngs[p] for p in pages], prep.out_dir / f"retry-{rnd}.pdf", dpi)
        recs = pp.table_records(pp.convert_pdf_to_markdown(pdf), raw_unit="USD million")
        return [r | {"page": pages[r["page"] - 1]} for r in recs]

    res = pp.cross_check_loop(md_reader, lambda rnd, dpi, prev: DRAWN_TABLE)
    assert res.rounds[0]["dpi"] == 300 and all(r["dpi"] == 400 for r in res.rounds[1:])
    truth = {(r["row"], r["column"]): r for r in DRAWN_TABLE}
    agreed = 0
    for r in res.records:
        if r.get("value") is None:
            assert "page 1" in r["citation"]          # never a guess: unresolved cells are null and cited
        else:
            assert pp.compare_extractions([r], [truth[(r["row"], r["column"])]]).matched
            agreed += 1
    if res.matched:
        assert len(res.rounds) == 1 or res.rounds[0]["report"]["matched"] is False
    assert agreed >= 6
    net = [r for r in res.records if r["row"] == "Net income" and r["column"] == "Q3 2026"]
    assert net and pp._num(net[0]["value"]) == -56.7


def test_pdf_prep_cli_end_to_end(tools, scan_pdf, tmp_path, capsys):
    out = tmp_path / "cli"
    assert cli.main(["pdf-prep", str(scan_pdf), "--out", str(out), "--pages", "1", "--retry", "1", "--json"]) == 0
    res = json.loads(capsys.readouterr().out)
    assert res["rotated_pages"] == [1] and res["dpi"] == 300 and res["pages"] == 1
    assert (out / "prep_manifest.json").exists() and (out / "upright.md").exists() and (out / "dpi-400" / "page-0001.png").exists()
    recs = [json.loads(x) for x in (out / "markdown_records.jsonl").read_text().splitlines()]
    assert any(x["row"] == "Revenue" for x in recs)


def test_pdf_prep_help():
    r = subprocess.run(["uv", "run", "dh", "pdf-prep", "--help"], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0 and "--retry-dpi" in r.stdout


def test_pdf_bytes_to_markdown_for_sources(tools, scan_pdf):
    md, n, prov = pp.pdf_bytes_to_markdown(scan_pdf.read_bytes(), max_pages=1)
    assert n == 3 and "Revenue" in md and set(pp.markdown_pages(md)) == {1}
    assert prov["extraction_method"] == "pdf_parser" and "anymd" in prov["extractor_version"] and prov["rotated_pages"] == [1]


def test_research_reports_parser_uses_the_pipeline_and_falls_back_to_pypdf(tools, scan_pdf, monkeypatch, tmp_path):
    from data_harness import normalize as norm
    from data_harness.sources import derivatives_text as dt

    monkeypatch.setattr(pp, "PREP_DIR", tmp_path / "pdf_prep")
    text, n, prov = dt._extract_pdf_text(scan_pdf.read_bytes(), max_pages=1, log=lambda m: None)
    assert n == 3 and "Revenue" in text and "<!-- OCR text -->" not in text
    assert prov["extraction_method"] == "anymd_pdf" and "pdf_preprocess" in prov["extractor_version"]
    assert prov["extraction_method"] in norm.allowed_extraction_methods()
    # the upright 300 DPI pages stay in the prep cache for the vision pass
    work = tmp_path / "pdf_prep" / norm.sha256_bytes(scan_pdf.read_bytes())
    assert (work / "page-0001.png").is_file() and (work / "prep_manifest.json").is_file()
    monkeypatch.setattr(pp, "tool_paths", lambda: {"pdftoppm": None, "tesseract": None, "anymd": None, "qpdf": None})
    logs = []
    text, n, prov = dt._extract_pdf_text(scan_pdf.read_bytes(), max_pages=1, log=logs.append)
    assert n == 3 and prov == {"extraction_method": "pdf_parser", "extractor_version": "data-harness/0.1 pypdf"}
    assert "falling back to pypdf" in logs[0]


def test_unresolved_missing_cell_keeps_the_printed_labels():
    vision = [{"page": 2, "row": "Operating Income", "column": "Q3 2026", "value": "210.4"}]
    res = pp.cross_check_loop(lambda *a: [], lambda *a: vision, max_rounds=1)
    assert res.records == [{"page": 2, "row": "Operating Income", "column": "Q3 2026", "value": None, "citation": res.unresolved[0]}]


def test_a_file_named_like_an_option_is_passed_as_a_path(tools, scan_pdf, tmp_path, monkeypatch):
    odd = tmp_path / "-r.pdf"
    odd.write_bytes(scan_pdf.read_bytes())
    monkeypatch.chdir(tmp_path)
    md = pp.convert_pdf_to_markdown("-r.pdf", pages="2", images="none")
    assert "Management discussion" in md
