"""PDF preprocessing and the Markdown-vs-Vision cross-check loop (`dh pdf-prep`, skill `/dh:pdf-understand`).

Pipeline (in this order, every time a PDF is read):
    1. preprocess_pdf()            render every page at a fixed DPI (pdftoppm), detect its orientation with Tesseract OSD
                                   (`tesseract page.png stdout --psm 0`), rotate sideways / upside-down pages upright (pypdf),
                                   write upright.pdf + page-NNNN.png (upright, target DPI) + prep_manifest.json
    2. convert_pdf_to_markdown()   `anymd upright.pdf --ocr auto --images refs` (local only; OCR through Tesseract)
    3. vision pass                 an agent with a strong vision model reads the upright PNGs (not done here: no data leaves the machine)
    4. compare_extractions()       values, signs, units, dates and table structure of Markdown records vs Vision records
       cross_check_loop()          repeat (up to 3 rounds, re-rendering at a higher DPI) until they match; cells that never
                                   match become null with the page they came from - never a guessed value
    5-6. normalize + `dh ingest-staged` + `dh validate` (skill `/dh:extract`)

Tools: `pdftoppm` (poppler-utils), `tesseract` (+ osd traineddata), `anymd` (PATH, else ~/.bun/bin/anymd); `qpdf` is optional.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

from pypdf import PdfReader, PdfWriter

from . import normalize as norm
from . import paths

DEFAULT_DPI = 300
RETRY_DPI = 400
MAX_ROUNDS = 3
MIN_OSD_CONFIDENCE = 1.0
MANIFEST = "prep_manifest.json"
UPRIGHT_PDF = "upright.pdf"
PREP_DIR = paths.CACHE_DIR / "pdf_prep"
EXTRACTOR = "data-harness/0.2 pdf_preprocess"


class PrepError(RuntimeError):
    """A required tool is missing or a step of the pipeline failed."""


# ---------------------------------------------------------------------------------------------- tools
def anymd_binary() -> str | None:
    """`anymd` on PATH, else ~/.bun/bin/anymd (non-interactive shells often lack ~/.bun/bin on PATH)."""
    found = shutil.which("anymd")
    if found:
        return found
    bun = Path.home() / ".bun" / "bin" / "anymd"
    return str(bun) if bun.is_file() else None


def tool_paths() -> dict[str, str | None]:
    return {"pdftoppm": shutil.which("pdftoppm"), "tesseract": shutil.which("tesseract"), "anymd": anymd_binary(), "qpdf": shutil.which("qpdf")}


def missing_tools(needed: Iterable[str] = ("pdftoppm", "tesseract", "anymd")) -> list[str]:
    have = tool_paths()
    return [t for t in needed if not have.get(t)]


def _require(*names: str) -> dict[str, str]:
    have = tool_paths()
    missing = [n for n in names if not have.get(n)]
    if missing:
        raise PrepError(f"missing tool(s): {', '.join(missing)} (install poppler-utils, tesseract-ocr with osd, and anymd)")
    return {n: have[n] for n in names}


def _run(cmd: list[str], timeout: float, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False, env=env)
    except subprocess.TimeoutExpired as e:
        raise PrepError(f"{Path(cmd[0]).name} timed out after {timeout:.0f}s") from e


def tool_versions() -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    for name, args in (("tesseract", ["--version"]), ("pdftoppm", ["-v"]), ("anymd", ["version"]), ("qpdf", ["--version"])):
        exe = tool_paths()[name]
        if not exe:
            out[name] = None
            continue
        r = _run([exe, *args], 30)
        text = (r.stdout or r.stderr).strip().splitlines()
        out[name] = text[0].strip() if text else None
    return out


def file_doc_hash(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_pages(spec: str | None, n_pages: int) -> list[int]:
    """`"1-3,7"` -> [1, 2, 3, 7] (1-based, within the document); None -> every page."""
    if not spec:
        return list(range(1, n_pages + 1))
    out: list[int] = []
    for part in str(spec).split(","):
        part = part.strip()
        if not part:
            continue
        lo, sep, hi = part.partition("-")
        a = int(lo)
        b = int(hi) if sep else a
        if a < 1 or b < a:
            raise ValueError(f"bad page range {part!r}")
        out.extend(p for p in range(a, min(b, n_pages) + 1) if p not in out)
    if not out:
        raise ValueError(f"no pages of 1-{n_pages} selected by {spec!r}")
    return out


def _local_pdf(path: str | Path) -> str:
    """Absolute path of an existing local file, so a name starting with '-' never reaches a tool as an option."""
    p = Path(path).resolve()
    if not p.is_file():
        raise PrepError(f"no such file: {path}")
    return str(p)


def _pages_spec(pages: Iterable[int]) -> str:
    return ",".join(str(p) for p in pages)


# ---------------------------------------------------------------------------------------------- render + OSD
def render_page(pdf_path: str | Path, page: int, dpi: int, out_png: str | Path, *, timeout: float = 180) -> Path:
    """Render one page (1-based) to PNG at `dpi` with pdftoppm; the PNG carries the DPI in its pHYs chunk."""
    exe = _require("pdftoppm")["pdftoppm"]
    out_png = Path(out_png).resolve()
    out_png.parent.mkdir(parents=True, exist_ok=True)
    stem = out_png.with_suffix("")
    r = _run([exe, "-r", str(int(dpi)), "-png", "-f", str(page), "-l", str(page), "-singlefile", _local_pdf(pdf_path), str(stem)], timeout)
    produced = stem.with_suffix(".png")
    if r.returncode != 0 or not produced.exists():
        raise PrepError(f"pdftoppm failed on page {page}: {r.stderr.strip()[:300]}")
    if produced != out_png:
        produced.replace(out_png)
    return out_png


@dataclass
class Osd:
    """Tesseract orientation and script detection of one page image."""

    orientation: int = 0              # degrees the text is turned (Tesseract "Orientation in degrees")
    rotate: int = 0                   # clockwise degrees that make the page upright (Tesseract "Rotate")
    orientation_confidence: float = 0.0
    script: str | None = None
    script_confidence: float = 0.0
    error: str | None = None          # e.g. "Too few characters" on blank pages: then the page is left as it is


_OSD_FIELDS = {
    "Orientation in degrees": ("orientation", int),
    "Rotate": ("rotate", int),
    "Orientation confidence": ("orientation_confidence", float),
    "Script": ("script", str),
    "Script confidence": ("script_confidence", float),
}


def parse_osd(text: str) -> Osd:
    o = Osd()
    seen = False
    for line in text.splitlines():
        k, sep, v = line.partition(":")
        if sep and k.strip() in _OSD_FIELDS:
            name, typ = _OSD_FIELDS[k.strip()]
            try:
                setattr(o, name, typ(v.strip()))
                seen = True
            except ValueError:
                pass
    if not seen:
        o.error = "no OSD output"
    if o.rotate % 90 != 0:
        o.error, o.rotate = f"unexpected rotation {o.rotate}", 0
    o.rotate %= 360
    return o


def detect_orientation(png: str | Path, *, timeout: float = 120, single_thread: bool = False) -> Osd:
    """`tesseract <png> stdout --psm 0`. A page Tesseract cannot judge (blank, too little text) gets rotate 0 and an `error`."""
    exe = _require("tesseract")["tesseract"]
    env = {**os.environ, "OMP_THREAD_LIMIT": "1"} if single_thread else None
    r = _run([exe, str(Path(png).resolve()), "stdout", "--psm", "0"], timeout, env)
    o = parse_osd(r.stdout)
    if r.returncode != 0 or o.error:
        msg = " ".join(x for x in (r.stderr or "").splitlines() if "Warning" not in x).strip()
        return Osd(error=msg[:200] or o.error or f"tesseract exit {r.returncode}")
    return o


# ---------------------------------------------------------------------------------------------- preprocess
@dataclass
class PageResult:
    page: int                          # page number in upright.pdf (1-based)
    source_page: int                   # page number in the original PDF
    osd: Osd
    applied_rotation: int              # clockwise degrees added to the page (0 when OSD was unsure)
    png: str                           # upright PNG at `dpi`, relative to the work folder
    dpi: int
    width_px: int
    height_px: int
    verified_orientation: int | None = None   # OSD orientation after the rotation (0 = upright), only for rotated pages


@dataclass
class PrepResult:
    source_pdf: str
    doc_hash: str
    out_dir: Path
    upright_pdf: Path
    dpi: int
    page_count: int                    # pages in the original PDF
    pages: list[PageResult] = field(default_factory=list)
    tools: dict[str, str | None] = field(default_factory=dict)
    created_at: str = ""

    @property
    def manifest_path(self) -> Path:
        return self.out_dir / MANIFEST

    def png(self, page: int) -> Path:
        return self.out_dir / self.pages[page - 1].png

    def rotated_pages(self) -> list[int]:
        return [p.page for p in self.pages if p.applied_rotation]

    def manifest(self) -> dict[str, Any]:
        return {
            "version": 1, "source_pdf": self.source_pdf, "doc_hash": self.doc_hash, "page_count": self.page_count,
            "pages_processed": len(self.pages), "target_dpi": self.dpi, "upright_pdf": UPRIGHT_PDF,
            "detected_angles": [p.osd.orientation for p in self.pages],
            "applied_rotations": [p.applied_rotation for p in self.pages],
            "pages": [{**asdict(p), "osd": asdict(p.osd)} for p in self.pages],
            "tools": self.tools, "created_at": self.created_at,
        }


def _png_size(path: Path) -> tuple[int, int]:
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        raise PrepError(f"not a PNG: {path}")
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


def _workers(n: int | None, jobs: int) -> int:
    return max(1, min(n or min(4, os.cpu_count() or 1), jobs))


def preprocess_pdf(pdf_path: str | Path, out_dir: str | Path | None = None, *, dpi: int = DEFAULT_DPI, pages: str | Iterable[int] | None = None,
                   min_confidence: float = MIN_OSD_CONFIDENCE, verify: bool = True, timeout: float = 180, workers: int | None = None,
                   log: Callable[[str], Any] | None = None) -> PrepResult:
    """Render, detect orientation (Tesseract OSD), rotate upright, and write upright.pdf + page PNGs + prep_manifest.json.

    `out_dir` defaults to ~/.cache/equitysi-dh/cache/pdf_prep/<doc_hash>/. `pages` limits the work to some pages ("1-12" or
    [1, 2]); upright.pdf then holds only those pages, in order, and the manifest maps each to its `source_page`.
    A rotation is applied only when OSD names one with confidence >= `min_confidence`; pages it cannot judge stay as they are.
    Pages are rendered and checked `workers` at a time (default up to 4).
    """
    _require("pdftoppm", "tesseract")
    if dpi < 72 or dpi > 1200:
        raise ValueError(f"dpi must be within 72..1200, got {dpi}")
    pdf_path = Path(pdf_path).resolve()
    if not pdf_path.is_file():
        raise PrepError(f"no such PDF: {pdf_path}")
    doc_hash = file_doc_hash(pdf_path)
    out = (Path(out_dir) if out_dir else PREP_DIR / doc_hash).resolve()
    out.mkdir(parents=True, exist_ok=True)
    try:
        reader = PdfReader(str(pdf_path))
        n_pages = len(reader.pages)
    except Exception as e:  # noqa: BLE001 - any pypdf failure means we cannot read this file
        raise PrepError(f"cannot read PDF {pdf_path.name}: {e}") from e
    selected = parse_pages(pages if isinstance(pages, (str, type(None))) else _pages_spec(pages), n_pages)
    say = log or (lambda _m: None)
    n_workers = _workers(workers, len(selected))
    single = n_workers > 1

    def first_pass(item: tuple[int, int]) -> tuple[Path, Osd]:
        i, src = item
        png = render_page(pdf_path, src, dpi, out / f".src-{i:04d}.png", timeout=timeout)
        return png, detect_orientation(png, timeout=timeout, single_thread=single)

    with ThreadPoolExecutor(n_workers) as ex:
        firsts = list(ex.map(first_pass, enumerate(selected, start=1)))

    writer = PdfWriter()
    results: list[PageResult] = []
    for (i, src), (png, osd) in zip(enumerate(selected, start=1), firsts):
        turn = osd.rotate if (not osd.error and osd.rotate and osd.orientation_confidence >= min_confidence) else 0
        page = reader.pages[src - 1]
        if turn:
            page.rotate(turn)
            png.unlink()
        else:
            png.replace(out / f"page-{i:04d}.png")
        writer.add_page(page)
        results.append(PageResult(page=i, source_page=src, osd=osd, applied_rotation=turn, png=f"page-{i:04d}.png", dpi=dpi, width_px=0, height_px=0))
        say(f"page {src}: orientation {osd.orientation} (conf {osd.orientation_confidence:.2f}) -> rotate {turn}" + (f" [{osd.error}]" if osd.error else ""))
    upright = out / UPRIGHT_PDF
    tmp_pdf = upright.with_suffix(".pdf.tmp")
    with open(tmp_pdf, "wb") as f:
        writer.write(f)
    tmp_pdf.replace(upright)

    def second_pass(r: PageResult) -> None:
        final = out / r.png
        if r.applied_rotation:
            render_page(upright, r.page, dpi, final, timeout=timeout)
            if verify:
                r.verified_orientation = detect_orientation(final, timeout=timeout, single_thread=single).orientation
        r.width_px, r.height_px = _png_size(final)

    with ThreadPoolExecutor(n_workers) as ex:
        list(ex.map(second_pass, results))

    res = PrepResult(source_pdf=str(pdf_path), doc_hash=doc_hash, out_dir=out, upright_pdf=upright, dpi=dpi, page_count=n_pages,
                     pages=results, tools=tool_versions(), created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    res.manifest_path.write_text(json.dumps(res.manifest(), indent=2, ensure_ascii=False) + "\n")
    return res


def load_manifest(out_dir: str | Path) -> dict[str, Any]:
    return json.loads((Path(out_dir) / MANIFEST).read_text())


def rerender(prep: PrepResult, pages: Iterable[int], dpi: int = RETRY_DPI, *, timeout: float = 180) -> dict[int, Path]:
    """Render upright pages again at a higher DPI (the retry of the cross-check loop): page -> out_dir/dpi-<dpi>/page-NNNN.png."""
    folder = prep.out_dir / f"dpi-{int(dpi)}"
    return {p: render_page(prep.upright_pdf, p, dpi, folder / f"page-{p:04d}.png", timeout=timeout) for p in pages}


def images_to_pdf(pngs: list[str | Path], out_pdf: str | Path, dpi: int) -> Path:
    """One page per PNG, at `dpi` (so a page keeps its physical size): an OCR-ready PDF of high-DPI renders for anymd."""
    from PIL import Image

    if not pngs:
        raise ValueError("no images")
    imgs = [Image.open(p).convert("RGB") for p in pngs]
    out_pdf = Path(out_pdf)
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    imgs[0].save(out_pdf, "PDF", resolution=float(dpi), save_all=True, append_images=imgs[1:])
    for im in imgs:
        im.close()
    return out_pdf


# ---------------------------------------------------------------------------------------------- anymd
def convert_pdf_to_markdown(pdf_path: str | Path, *, pages: str | Iterable[int] | None = None, ocr: str = "auto", images: str = "refs",
                            out_path: str | Path | None = None, timeout: float = 900) -> str:
    """`anymd <pdf> --ocr auto --images refs [--pages 1-5]` -> Markdown (`<!-- page N -->` marks each page). Runs locally."""
    exe = anymd_binary()
    if not exe:
        raise PrepError("anymd not found (PATH or ~/.bun/bin/anymd)")
    if ocr not in ("auto", "tesseract", "vlm", "none"):
        raise ValueError(f"ocr must be auto | tesseract | vlm | none, got {ocr!r}")
    if images not in ("refs", "none"):
        raise ValueError(f"images must be refs | none, got {images!r}")
    cmd = [exe, _local_pdf(pdf_path), *(["--no-ocr"] if ocr == "none" else ["--ocr", ocr]), "--images", images]
    if pages is not None:
        cmd += ["--pages", pages if isinstance(pages, str) else _pages_spec(pages)]
    r = _run(cmd, timeout)
    if r.returncode != 0:
        raise PrepError(f"anymd failed ({r.returncode}): {r.stderr.strip()[:300]}")
    if out_path:
        Path(out_path).write_text(r.stdout)
    return r.stdout


def pdf_outline(pdf_path: str | Path, *, timeout: float = 300) -> dict[str, Any]:
    """`anymd outline <pdf> --format json`: the heading tree with page ranges, to pick `--pages` of long reports."""
    exe = anymd_binary()
    if not exe:
        raise PrepError("anymd not found (PATH or ~/.bun/bin/anymd)")
    r = _run([exe, "outline", _local_pdf(pdf_path), "--format", "json"], timeout)
    if r.returncode != 0:
        raise PrepError(f"anymd outline failed ({r.returncode}): {r.stderr.strip()[:300]}")
    return json.loads(r.stdout)


_PAGE_MARK = re.compile(r"<!--\s*page\s+(\d+)\s*-->")


def markdown_pages(md: str) -> dict[int, str]:
    """Split anymd output on its `<!-- page N -->` marks (text before the first mark belongs to page 1)."""
    out: dict[int, str] = {}
    page, last = 1, 0
    for m in _PAGE_MARK.finditer(md):
        if md[last:m.start()].strip():
            out[page] = out.get(page, "") + md[last:m.start()]
        page, last = int(m.group(1)), m.end()
    if md[last:].strip():
        out[page] = out.get(page, "") + md[last:]
    return {k: v.strip() for k, v in out.items()}


@dataclass
class MarkdownTable:
    page: int
    header: list[str]
    rows: list[list[str]]


def _cells(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def markdown_tables(md: str) -> list[MarkdownTable]:
    """Pipe tables of anymd Markdown, with the page each one is on."""
    out: list[MarkdownTable] = []
    for page, text in sorted(markdown_pages(md).items()):
        lines = text.splitlines()
        i = 0
        while i < len(lines) - 1:
            if lines[i].strip().startswith("|") and re.fullmatch(r"\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?", lines[i + 1].strip()):
                header = _cells(lines[i])
                rows: list[list[str]] = []
                i += 2
                while i < len(lines) and lines[i].strip().startswith("|"):
                    rows.append(_cells(lines[i]))
                    i += 1
                out.append(MarkdownTable(page, header, rows))
            else:
                i += 1
    return out


def table_records(md: str, *, label_column: int = 0, raw_unit: str | None = None, unit_multiplier: float | None = None) -> list[dict[str, Any]]:
    """One record per table cell: {page, row (the label in `label_column`), column (header), value (cell text)}.

    A row with more or fewer cells than the header keeps its cells by position; the structure check of
    compare_extractions() then reports the cells that do not line up with the Vision reading.
    """
    out: list[dict[str, Any]] = []
    for t in markdown_tables(md):
        for row in t.rows:
            if not row or len(row) <= label_column:
                continue
            label = row[label_column]
            for j, cell in enumerate(row):
                if j == label_column:
                    continue
                col = t.header[j] if j < len(t.header) else f"col{j + 1}"
                rec = {"page": t.page, "row": label, "column": col, "value": cell}
                if raw_unit is not None:
                    rec["raw_unit"] = raw_unit
                if unit_multiplier is not None:
                    rec["unit_multiplier"] = unit_multiplier
                out.append(rec)
    return out


# ---------------------------------------------------------------------------------------------- Markdown vs Vision
@dataclass
class Discrepancy:
    key: tuple
    field: str
    kind: str                         # missing_in_markdown | missing_in_vision | value | sign | null | text | unit | date
    markdown: Any
    vision: Any
    page: int | None = None

    def cite(self) -> str:
        where = f"page {self.page}" if self.page is not None else "page ?"
        return f"{where} {' / '.join(str(k) for k in self.key)} [{self.field}]: markdown={self.markdown!r} vision={self.vision!r} ({self.kind})"


@dataclass
class CrossCheckReport:
    compared: int
    discrepancies: list[Discrepancy]

    @property
    def matched(self) -> bool:
        return not self.discrepancies

    def to_dict(self) -> dict[str, Any]:
        return {"matched": self.matched, "compared": self.compared,
                "discrepancies": [{**asdict(d), "key": list(d.key), "citation": d.cite()} for d in self.discrepancies]}

    def summary(self) -> str:
        if self.matched:
            return f"match: {self.compared} records agree"
        return f"{len(self.discrepancies)} discrepancies in {self.compared} records:\n" + "\n".join(f"  - {d.cite()}" for d in self.discrepancies)


VALUE_FIELDS = ("value",)
UNIT_FIELDS = ("raw_unit", "unit_multiplier")
DATE_FIELDS = ("date", "period_end", "effective_date")


def _num(v: Any) -> float | None | str:
    """Number, None (a null token) or the text itself when it is not a number."""
    if v is None:
        return None
    try:
        return norm.parse_accounting_number(v)
    except ValueError:
        return " ".join(str(v).split()).casefold()


def _multiplier(rec: dict) -> float | None:
    if rec.get("unit_multiplier") is not None:
        return float(rec["unit_multiplier"])
    u = rec.get("raw_unit")
    if u is None or str(u).strip() == "":
        return None
    try:
        return norm.resolve_monetary_multiplier(str(u))[0]
    except ValueError:
        return None


def _compare_value(key: tuple, f: str, a: Any, b: Any, tol: float, page: int | None) -> Discrepancy | None:
    x, y = _num(a), _num(b)
    if x is None and y is None:
        return None
    if x is None or y is None:
        return Discrepancy(key, f, "null", a, b, page)
    if isinstance(x, float) and isinstance(y, float):
        if x != 0 and y != 0 and math.copysign(1, x) != math.copysign(1, y):
            return Discrepancy(key, f, "sign", a, b, page)
        if abs(x - y) > tol + 1e-9 * max(abs(x), abs(y)):
            return Discrepancy(key, f, "value", a, b, page)
        return None
    if x != y:
        return Discrepancy(key, f, "text", a, b, page)
    return None


def compare_extractions(md_records: list[dict], vision_records: list[dict], *, key: tuple[str, ...] = ("row", "column"),
                        tolerances: dict[str, float] | None = None) -> CrossCheckReport:
    """Compare records extracted from anymd Markdown with records read from the page images by a vision model.

    Records are dicts; `key` names the fields that identify a cell (default row label + column header; add "page" for multi-page
    tables). Checked: presence (table structure), `value` (number with sign, or text; `tolerances["value"]` is the absolute
    tolerance, default exact), `raw_unit` / `unit_multiplier` (compared as scale factors, so "USD million" == "million"), and
    dates (`date`, `period_end`, `effective_date`, compared after norm.parse_date). Labels are compared without case/space noise.
    """
    tol = {"value": 0.0, **(tolerances or {})}

    def k(r: dict) -> tuple:
        return tuple(" ".join(str(r.get(x, "")).split()).casefold() for x in key)

    md = {k(r): r for r in md_records}
    vi = {k(r): r for r in vision_records}
    out: list[Discrepancy] = []
    for kk in [x for x in vi if x not in md]:
        out.append(Discrepancy(kk, "*", "missing_in_markdown", None, vi[kk].get("value"), vi[kk].get("page")))
    for kk in [x for x in md if x not in vi]:
        out.append(Discrepancy(kk, "*", "missing_in_vision", md[kk].get("value"), None, md[kk].get("page")))
    for kk in [x for x in vi if x in md]:
        a, b = md[kk], vi[kk]
        page = b.get("page", a.get("page"))
        for f in VALUE_FIELDS:
            if f in a or f in b:
                d = _compare_value(kk, f, a.get(f), b.get(f), tol.get(f, 0.0), page)
                if d:
                    out.append(d)
        if any(f in a or f in b for f in UNIT_FIELDS):
            ma, mb = _multiplier(a), _multiplier(b)
            if ma != mb:
                out.append(Discrepancy(kk, "unit", "unit", a.get("raw_unit", a.get("unit_multiplier")), b.get("raw_unit", b.get("unit_multiplier")), page))
        for f in DATE_FIELDS:
            if f in a or f in b:
                try:
                    da, db = norm.parse_date(a.get(f)), norm.parse_date(b.get(f))
                except ValueError:
                    da, db = a.get(f), b.get(f)
                if da != db:
                    out.append(Discrepancy(kk, f, "date", a.get(f), b.get(f), page))
    return CrossCheckReport(compared=len(set(md) | set(vi)), discrepancies=out)


@dataclass
class LoopResult:
    status: str                       # matched | unresolved
    rounds: list[dict[str, Any]]      # per round: round, dpi, report (to_dict)
    records: list[dict[str, Any]]     # the agreed records; unresolved cells are null with `citation`
    unresolved: list[str]             # one citation per cell that never matched

    @property
    def matched(self) -> bool:
        return self.status == "matched"


ExtractFn = Callable[[int, int, list[Discrepancy]], list[dict]]


def cross_check_loop(extract_markdown: ExtractFn, extract_vision: ExtractFn, *, max_rounds: int = MAX_ROUNDS, dpi: int = DEFAULT_DPI,
                     retry_dpi: int = RETRY_DPI, key: tuple[str, ...] = ("row", "column"), tolerances: dict[str, float] | None = None) -> LoopResult:
    """Run Markdown and Vision extraction until they agree, at most `max_rounds` times.

    Each extractor is called as fn(round, dpi, discrepancies_of_previous_round) and returns records. Round 1 uses `dpi`;
    later rounds use `retry_dpi` (re-render the cited pages with rerender() and read them again). If the readings still
    disagree after the last round, every disputed field is set to null and given a page citation; a disputed cell is never
    resolved by picking one reading.
    """
    if max_rounds < 1:
        raise ValueError("max_rounds must be >= 1")
    rounds: list[dict[str, Any]] = []
    prev: list[Discrepancy] = []
    md: list[dict] = []
    vis: list[dict] = []
    report = CrossCheckReport(0, [])
    for rnd in range(1, max_rounds + 1):
        d = dpi if rnd == 1 else retry_dpi
        md = extract_markdown(rnd, d, prev)
        vis = extract_vision(rnd, d, prev)
        report = compare_extractions(md, vis, key=key, tolerances=tolerances)
        rounds.append({"round": rnd, "dpi": d, "report": report.to_dict()})
        if report.matched:
            return LoopResult("matched", rounds, [dict(r) for r in md], [])
        prev = report.discrepancies

    def k(r: dict) -> tuple:
        return tuple(" ".join(str(r.get(x, "")).split()).casefold() for x in key)

    by_key = {k(r): dict(r) for r in md}
    vis_by_key = {k(r): r for r in vis}
    for d in report.discrepancies:
        if d.kind == "missing_in_vision":
            by_key.pop(d.key, None)
            continue
        if d.key not in by_key:
            v = vis_by_key[d.key]
            by_key[d.key] = {**{x: v.get(x) for x in key}, "page": v.get("page", d.page)}
        rec = by_key[d.key]
        fields = ["value", "raw_unit", "unit_multiplier"] if d.field in ("*", "unit") else [d.field]
        for f in fields:
            if f in rec or f == "value":
                rec[f] = None
        rec["citation"] = "; ".join(x for x in (rec.get("citation"), d.cite()) if x)
    return LoopResult("unresolved", rounds, list(by_key.values()), [d.cite() for d in report.discrepancies])


# ---------------------------------------------------------------------------------------------- for source modules
def pdf_bytes_to_markdown(pdf_bytes: bytes, *, max_pages: int | None = None, dpi: int = DEFAULT_DPI, work_dir: str | Path | None = None,
                          images: str = "none", timeout: float = 900) -> tuple[str, int, dict[str, Any]]:
    """Steps 1-2 for a downloaded PDF: preprocess (first `max_pages` pages) then anymd. Returns (markdown, page_count, provenance).

    Raises PrepError when a tool is missing or a step fails; callers fall back to their old parser and record that in
    `extraction_method` / `extractor_version`.
    """
    _require("pdftoppm", "tesseract", "anymd")
    digest = norm.sha256_bytes(pdf_bytes)
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / f"{digest}.pdf"
        src.write_bytes(pdf_bytes)
        try:
            n = len(PdfReader(str(src)).pages)
        except Exception as e:  # noqa: BLE001 - any pypdf failure means we cannot read this file
            raise PrepError(f"cannot read PDF: {e}") from e
        pages = f"1-{min(max_pages, n)}" if max_pages else None
        out = Path(work_dir) if work_dir else Path(tmp) / "prep"
        prep = preprocess_pdf(src, out, dpi=dpi, pages=pages, timeout=timeout)
        md = convert_pdf_to_markdown(prep.upright_pdf, images=images, timeout=timeout)
    anymd_v = (prep.tools.get("anymd") or "anymd").replace(" ", "/")
    return md, n, {"doc_hash": digest, "extraction_method": "pdf_parser", "extractor_version": f"{EXTRACTOR}+{anymd_v}",
                   "rotated_pages": [p.source_page for p in prep.pages if p.applied_rotation], "dpi": dpi}
