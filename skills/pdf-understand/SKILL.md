---
name: pdf-understand
description: Read a PDF (annual report, central bank or exchange report, filing, scanned statement) into exact structured rows - rotate pages upright with Tesseract OSD and render at 300 DPI (dh pdf-prep), convert to Markdown with anymd, cross-check every value against a strong vision model reading the page images, loop until they match or the cell is null with a page citation, then normalize and stage-ingest. Use before extracting any number, table or date from a PDF.
---

# PDF understanding: upright pages, Markdown, vision cross-check (`/dh:pdf-understand`)

A PDF is read in this order, every time, for every table that goes into the lake. Skipping a step is how sideways scans
become garbage text and `(56.7)` becomes `56.7`.

| step | what | tool |
|---|---|---|
| 1 | **Rotate + DPI**: render every page at 300 DPI, Tesseract OSD (`tesseract page.png stdout --psm 0`) finds 0 / 90 / 180 / 270, pages are turned upright | `dh pdf-prep FILE.pdf` |
| 2 | **Markdown**: `anymd upright.pdf --ocr auto --images refs` (local; OCR through Tesseract) | `dh pdf-prep` (writes `upright.md`, `markdown_records.jsonl`) |
| 3 | **Vision**: a strong vision model (Claude Opus `claude-opus-5-5`, or Gemini Carbon / Neon high) reads the upright `page-NNNN.png` files and writes the same records | the agent |
| 4 | **Correction loop**: compare values, signs, units, dates and table structure; re-read mismatched pages at 400 DPI; at most 3 rounds; still different -> `null` with the page cited | `dh pdf-check`, `cross_check_loop()` |
| 5 | **Normalize** to the column's canonical unit (`catalog/normalization.yaml`) | `/dh:extract` |
| 6 | **Stage + validate** | `dh ingest-staged TABLE rows.jsonl --raw-unit .. --tz ..` and `dh validate TABLE` |

## Step 1-2: `dh pdf-prep`
```bash
dh pdf-prep report.pdf                          # all pages; work folder ~/.cache/equitysi-dh/cache/pdf_prep/<doc_hash>/
dh pdf-prep report.pdf --pages 1-12,40 --out /tmp/rep   # some pages (long reports: pick them with `anymd outline report.pdf`)
dh pdf-prep report.pdf --retry 3,5 --retry-dpi 400      # also render upright pages 3 and 5 at 400 DPI (step 4 retries)
dh pdf-prep report.pdf --json                   # machine-readable result
```
The work folder holds:

| file | content |
|---|---|
| `prep_manifest.json` | `doc_hash` (SHA-256 of the PDF), `page_count`, `target_dpi`, `detected_angles`, `applied_rotations`, per page: OSD orientation, confidence, script, `applied_rotation`, `verified_orientation` after turning, PNG size; tool versions |
| `upright.pdf` | the selected pages, turned upright (text layer kept) |
| `page-NNNN.png` | each upright page at the target DPI (DPI stored in the PNG) - **these are what the vision model reads** |
| `upright.md`, `markdown_records.jsonl` | anymd Markdown (`<!-- page N -->` marks pages) and one record per table cell: `{page, row, column, value}` |
| `dpi-400/page-NNNN.png` | retry renders |

A page OSD cannot judge (blank, a chart, too little text) is left as it is and the manifest carries the error; look at it before trusting its text.
Tools: `pdftoppm` (poppler-utils), `tesseract` with `osd` (+ `eng`, `vie`, `jpn`, `chi_sim`), `anymd` (PATH or `~/.bun/bin/anymd`); `dh pdf-prep` fails loudly if one is missing.

## Step 3: the vision pass
Give the model the upright PNGs of the pages that hold the table (never the original sideways pages) and ask for records in the
same shape as `markdown_records.jsonl`, plus what the page states about scale and period:
```json
{"page": 12, "row": "Net income", "column": "FY2025", "value": "(1,234.5)", "raw_unit": "VND million", "date": "2025-12-31"}
```
Copy cells as printed (parentheses, dashes, thousands separators); do not convert. A cell the model cannot read is `null`, not a guess.
The PNGs go only to the vision model the user's harness already uses; nothing else uploads them.

## Step 4: compare and loop
```bash
dh pdf-check work/markdown_records.jsonl vision.jsonl                  # exit 0 = match, 1 = discrepancies (listed with page citations)
dh pdf-check md.jsonl vision.jsonl --key page,row,column --tolerance value=0.05 --json
```
```python
from data_harness import pdf_preprocess as pp

prep = pp.preprocess_pdf("report.pdf", dpi=300)                         # step 1
md = pp.convert_pdf_to_markdown(prep.upright_pdf)                       # step 2
rep = pp.compare_extractions(pp.table_records(md, raw_unit="VND million"), vision_records)   # step 4, once
res = pp.cross_check_loop(read_markdown, read_vision, max_rounds=3, dpi=300, retry_dpi=400)  # step 4, the loop
res.status        # matched | unresolved;  res.records: agreed rows, unresolved cells null with `citation`;  res.rounds: every report
```
Each reader is called as `fn(round, dpi, discrepancies_of_last_round)`. Round 1 uses the 300 DPI pages; later rounds should
`pp.rerender(prep, pages, 400)` the cited pages, re-run anymd on them (`pp.images_to_pdf` + `convert_pdf_to_markdown`), and have
the vision model look again at the cited cells only.

What counts as a mismatch: a different number beyond the tolerance (default exact), a **sign** (`(56.7)` vs `56.7`), a **scale**
(`USD million` vs `USD thousand`; `USD million` == `million`), a **date** after parsing, text that differs beyond case and spaces,
a cell one side has and the other does not (**table structure**: merged or shifted columns), or a value vs a null.

Rules of the loop:
- The loop ends when both readings agree, never by picking the reading you prefer.
- After 3 rounds a disputed cell is `null` with its citation (`page 12 net income / fy2025 [value]: markdown='56.7' vision='(56.7)'`);
  never fabricate, interpolate or carry a neighbour's value.
- Record what you did: `extraction_method: agent_pdf` for rows the agent produced through this loop, `pdf_parser` for rows a
  source module parsed without an agent; `doc_hash` from the manifest; `raw_unit` / `unit_multiplier` as printed and applied.

## Step 5-6
Normalize and stage per `/dh:extract` (cache the raw PDF with `save_raw_artifact` first), then `dh ingest-staged` and `dh validate`.
Data rules stay those of `/dh:manager`: real data only, no hand edits of the lake, `available_at` is the publication time (`/dh:point-in-time`).

## In source modules
`pdf_preprocess.pdf_bytes_to_markdown(pdf_bytes, max_pages=12)` runs steps 1-2 on a downloaded PDF and returns
`(markdown, page_count, provenance)`; it raises `PrepError` when a tool is missing so the module can fall back to `pypdf`
and say so in `extractor_version` (`research_reports` does this).
