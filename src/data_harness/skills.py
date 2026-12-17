"""Skill generator: every data skill gets scripts/ (download, retrieve) and references/ (tables, sources) built from the catalog.

    skills/<data-skill>/SKILL.md              hand-written guidance + a generated block (between the dh:generated markers)
    skills/<data-skill>/scripts/update.py     download / update this skill's tables   (stdlib only; calls `dh update --skill <name>`)
    skills/<data-skill>/scripts/retrieve.py   export rows of a table                   (calls `dh get`)
    skills/<data-skill>/references/tables.md  every table: grain, columns (type, unit, meaning), time semantics, caveats, checks
    skills/<data-skill>/references/sources.md where the data comes from, terms, cadence, credentials (environment variables)
`dh skills generate` rewrites them; tests fail when they are stale. Core skills (CORE_SKILLS) are hand-written SKILL.md files only;
`dh install` copies every skills/*/SKILL.md folder, core and data alike.
"""

from __future__ import annotations

import re

import yaml

from .paths import CATALOG_DIR, ROOT
from .schema import TableSpec, all_specs

SKILLS_DIR = ROOT / "skills"
CORE_SKILLS = ["manager", "catalog", "load", "conventions", "point-in-time", "panel", "validate", "ingest", "extract", "pdf-understand"]
DATA_SKILLS = ["equities", "indices-etf-factors", "market-structure", "commodities", "fx-crypto", "macro", "fundamentals", "vietnam-market", "events-text"]
START, END = "<!-- dh:generated:start -->", "<!-- dh:generated:end -->"


def sources() -> dict[str, dict]:
    return yaml.safe_load((CATALOG_DIR / "sources.yaml").read_text())


def tables_of(skill: str, primary_only: bool = False) -> list[TableSpec]:
    out = []
    for s in all_specs().values():
        if skill in s.skills and (not primary_only or s.skills[0] == skill):
            out.append(s)
    return sorted(out, key=lambda s: (s.domain, s.id))


def update_tables(skill: str) -> list[str]:
    """Tables the skill's `update` refreshes: those where it is the first-listed (owning) skill and that have a live refresh."""
    return [s.id for s in tables_of(skill, True) if (s.raw.get("refresh") or {}).get("mode") in ("live", "mixed", "derived") and s.id not in
            {"instruments", "fundamental_concepts", "macro_series_meta", "classification_nodes", "ownership_network_nodes"}]


# ------------------------------------------------------------------------------------------------ references
def _table_md(s: TableSpec) -> str:
    L = [f"## `{s.id}` - {s.title}", "", s.description, ""]
    L += [f"- **domain / path**: `{s.domain}/{s.id}`  (partition `{s.partition or 'none'}`, frequency `{s.freq or '-'}`)",
          f"- **grain** (unique key): `{', '.join(s.grain)}`"]
    t = s.time or {}
    if t:
        L.append(f"- **time**: column `{t.get('column')}` ({t.get('kind')}); available: {t.get('available')}; point-in-time safe: {t.get('pit_safe')}")
    r = s.raw.get("refresh") or {}
    L.append(f"- **refresh**: {r.get('mode', '-')}" + (f" - `{r['command']}`" if r.get("command", "").startswith("dh ") else (f" - {r.get('command')}" if r.get("command") else "")))
    L.append(f"- **sources**: {', '.join(f'`{x}`' for x in s.sources) or '-'}")
    if s.see_also:
        L.append(f"- **see also**: {', '.join(f'`{x}`' for x in s.see_also)}")
    L += ["", "| column | type | unit | meaning |", "|---|---|---|---|"]
    for c in s.columns:
        desc = (c.note or c.desc or "").replace("|", "/").replace("\n", " ")
        L.append(f"| `{c.name}` | {c.type} | {c.unit or ''} | {desc} |")
    if s.caveats:
        L += ["", "**Caveats**"] + [f"- {c}" for c in s.caveats]
    if s.checks:
        L += ["", "**Checks** (`dh validate`): " + "; ".join(f"`{c['name']}`" for c in s.checks)]
    return "\n".join(L) + "\n"


def tables_md(skill: str) -> str:
    specs = tables_of(skill)
    head = [f"# Tables of `{skill}`", "", "Generated from `catalog/` by `dh skills generate`. Types: str, f64, i64, i32, bool, date, datetime (UTC, ms, tz-naive).",
            "Explore live: `dh describe <table>`, `dh sample <table>`, `dh sql \"select ...\"`.", "",
            "| table | what |", "|---|---|"] + [f"| [`{s.id}`](#{s.id}) | {s.title} |" for s in specs] + [""]
    return "\n".join(head) + "\n" + "\n".join(_table_md(s) for s in specs)


def sources_md(skill: str) -> str:
    src, ids = sources(), []
    for s in tables_of(skill):
        for x in s.sources:
            if x not in ids:
                ids.append(x)
    L = [f"# Sources of `{skill}`", "", "Generated from `catalog/sources.yaml`. `auth: key` sources are skipped unless the environment variable is set;",
         "these variables (and `DH_SEC_CONTACT`) are the only configuration data-harness has.", ""]
    for i in ids:
        d = src.get(i, {})
        L += [f"## `{i}` - {d.get('name', i)}", ""]
        for k, label in (("trust", "trust"), ("url", "url"), ("provides", "provides"), ("cadence", "cadence"), ("terms", "terms"), ("notes", "notes")):
            if d.get(k):
                L.append(f"- **{label}**: {d[k]}")
        auth = d.get("auth", "none")
        env = ", ".join(f"`{e}`" for e in d.get("env", []))
        L.append(f"- **auth**: {auth}" + (f" - environment: {env}" if env else ""))
        used = [s.id for s in tables_of(skill) if i in s.sources]
        L += [f"- **feeds**: {', '.join(f'`{u}`' for u in used)}", ""]
    return "\n".join(L)


# ------------------------------------------------------------------------------------------------ scripts
UPDATE_PY = '''#!/usr/bin/env python3
"""Download / update the data of the `{skill}` skill: {tables}.

    python scripts/update.py             incremental: new days, new symbols get full history
    python scripts/update.py --full      rebuild history of these tables
    python scripts/update.py --only vn   limit to markets / sources (comma list)
    python scripts/update.py --plan      what would run and how long it takes;  --detach runs it in the background,  --follow / --status / --cancel
Needs the `dh` command (make install in the data-harness repository). Standard library only.
"""
import shutil
import subprocess
import sys

if not shutil.which("dh"):
    sys.exit("`dh` not found: run `make install` in the data-harness repository (see /dh:manager)")
sys.exit(subprocess.call(["dh", "update", "--skill", "{skill}", *sys.argv[1:]]))
'''

RETRIEVE_PY = '''#!/usr/bin/env python3
"""Retrieve rows of a `{skill}` table to the screen, CSV or Parquet.

    python scripts/retrieve.py {first} --market us --symbols AAPL --start 2024-01-01
    python scripts/retrieve.py {first} --limit 20 --out /tmp/x.csv        (.csv or .parquet)
Tables: {tables}. Explanations: references/tables.md. Needs the `dh` command. Standard library only.
"""
import shutil
import subprocess
import sys

if not shutil.which("dh"):
    sys.exit("`dh` not found: run `make install` in the data-harness repository (see /dh:manager)")
sys.exit(subprocess.call(["dh", "get", *sys.argv[1:]]))
'''


def _generated_block(skill: str) -> str:
    specs = tables_of(skill)
    upd = update_tables(skill)
    keyed = sorted({e for s in specs for x in s.sources for e in sources().get(x, {}).get("env", [])})
    L = [START, "## Download, retrieve, explain (generated)", "",
         "| do | how |", "|---|---|",
         f"| **download / update** (incremental) | `dh update --skill {skill}` or `python scripts/update.py` ({', '.join(f'`{t}`' for t in upd) or 'nothing live'}); `--full` rebuilds history |",
         f"| **retrieve** | `dh get <table> --market .. --symbols .. --start .. --out file.csv`, `python scripts/retrieve.py <table> ...`, or `dh.load(...)` in Python |",
         "| **explain** | [references/tables.md](references/tables.md) (grain, every column, time semantics, caveats, checks), [references/sources.md](references/sources.md) (origin, terms, cadence, credentials), `dh describe <table>` |",
         "", "Tables: " + ", ".join(f"`{s.id}`" for s in specs) + ".",
         "Credentials: " + (", ".join(f"`{k}`" for k in keyed) + " (optional; the source is skipped without it)." if keyed else "none needed."), END]
    return "\n".join(L)


def _expected(skill: str) -> dict:
    """path -> text of every generated file of a data skill (SKILL.md carries the generated block)."""
    d = SKILLS_DIR / skill
    names = [s.id for s in tables_of(skill)]
    md = d / "SKILL.md"
    body, block = md.read_text(), _generated_block(skill)
    new = re.sub(re.escape(START) + r".*?" + re.escape(END), lambda m: block, body, flags=re.S) if START in body else body.rstrip() + "\n\n" + block + "\n"
    return {
        d / "scripts" / "update.py": UPDATE_PY.format(skill=skill, tables=", ".join(update_tables(skill)) or "none"),
        d / "scripts" / "retrieve.py": RETRIEVE_PY.format(skill=skill, first=names[0], tables=", ".join(names)),
        d / "references" / "tables.md": tables_md(skill),
        d / "references" / "sources.md": sources_md(skill),
        md: new,
    }


def missing_skills() -> list[str]:
    """Core or data skills without a SKILL.md (`dh skills generate` refuses to run then)."""
    return [s for s in CORE_SKILLS + DATA_SKILLS if not (SKILLS_DIR / s / "SKILL.md").exists()]


def generate() -> list[str]:
    """Rewrite scripts/, references/ and the generated block of every data skill. Returns the files written."""
    if missing_skills():
        raise SystemExit(f"skills without SKILL.md: {', '.join(missing_skills())}")
    written = []
    for skill in DATA_SKILLS:
        if not (SKILLS_DIR / skill / "SKILL.md").exists():
            continue
        for p, text in _expected(skill).items():
            p.parent.mkdir(exist_ok=True)
            if not p.exists() or p.read_text() != text:
                p.write_text(text)
                written.append(str(p.relative_to(ROOT)))
            if p.suffix == ".py":
                p.chmod(0o755)
    return written


def stale() -> list[str]:
    """Generated files that differ from what `generate()` would write (used by the tests)."""
    return [str(p.relative_to(ROOT)) for skill in DATA_SKILLS for p, text in _expected(skill).items() if not p.exists() or p.read_text() != text]
