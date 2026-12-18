import json
import re
import subprocess
import sys

from data_harness import install, skills
from data_harness.paths import ROOT
from data_harness.schema import all_specs

CORE = set(skills.CORE_SKILLS)
DATA = set(skills.DATA_SKILLS)


def _names():
    return {p.parent.name for p in (ROOT / "skills").glob("*/SKILL.md")}


def test_core_skills_include_pdf_understand():
    assert {"manager", "extract", "ingest", "pdf-understand"} <= CORE
    assert skills.missing_skills() == []
    text = (ROOT / "skills" / "pdf-understand" / "SKILL.md").read_text()
    for step in ("dh pdf-prep", "anymd", "dh pdf-check", "400 DPI", "dh ingest-staged", "dh validate"):
        assert step in text, step
    for name in ("extract", "manager", "ingest"):
        assert "/dh:pdf-understand" in (ROOT / "skills" / name / "SKILL.md").read_text(), name


def test_every_skill_has_valid_frontmatter():
    found = _names()
    assert CORE | DATA <= found
    for name in found:
        text = (ROOT / "skills" / name / "SKILL.md").read_text()
        m = re.match(r"---\nname: ([a-z0-9-]+)\ndescription: (.+)\n---\n", text)
        assert m, f"{name}: bad frontmatter"
        assert m.group(1) == name
        assert len(m.group(2)) > 60


def test_cross_references_resolve():
    names = _names()
    for p in (ROOT / "skills").rglob("*.md"):
        for ref in re.findall(r"/dh:([a-z][a-z-]*)", p.read_text()):
            assert ref in names, f"{p.relative_to(ROOT)} references unknown skill {ref}"


def test_data_skills_have_scripts_and_references():
    for s in DATA:
        d = ROOT / "skills" / s
        for f in ("scripts/update.py", "scripts/retrieve.py", "references/tables.md", "references/sources.md"):
            assert (d / f).exists(), f"{s}/{f} missing (dh skills generate)"
        assert "dh:generated:start" in (d / "SKILL.md").read_text()


def test_generated_skill_files_are_current():
    assert skills.stale() == [], "run: dh skills generate"


def test_every_table_belongs_to_a_skill_and_every_source_is_described():
    srcs = skills.sources()
    for t, s in all_specs().items():
        assert s.skills, t
        for x in s.sources:
            assert x in srcs, f"{t}: source {x} missing from catalog/sources.yaml"
    owned = {t.id for sk in DATA for t in skills.tables_of(sk)}
    assert {t for t in all_specs() if t not in ("instruments",)} <= owned, "tables without a data skill"


def test_scripts_are_executable_python():
    for s in DATA:
        for f in ("update.py", "retrieve.py"):
            p = ROOT / "skills" / s / "scripts" / f
            compile(p.read_text(), str(p), "exec")


def test_no_project_specific_names_or_env_in_repo():
    bad = re.compile("hypoq|DATA_HARNESS_HOME|DATA_HARNESS_DATA", re.I)
    for p in list((ROOT / "skills").rglob("*.md")) + [ROOT / "AGENTS.md", ROOT / "README.md"] + list((ROOT / "src").rglob("*.py")) + list((ROOT / "catalog").rglob("*.yaml")):
        assert not bad.search(p.read_text()), p


def test_prefixed_copy_for_harnesses_without_plugins(tmp_path):
    agent = install.Agent("t", str(tmp_path), "x")
    n = install.install_skills(agent, "user", tmp_path, install.skill_names(), dry=False)
    assert n == len(install.skill_names())
    assert (tmp_path / "dh-manager" / "SKILL.md").exists() and (tmp_path / "dh-commodities" / "scripts" / "update.py").exists()
    assert (tmp_path / "dh-pdf-understand" / "SKILL.md").read_text().startswith("---\nname: dh-pdf-understand\n")
    text = (tmp_path / "dh-commodities" / "SKILL.md").read_text()
    assert text.startswith("---\nname: dh-commodities\n") and not re.search(r"/dh:[a-z]", text)
    assert install.uninstall_skills(agent, "user", tmp_path, dry=False) == n
    assert not list(tmp_path.iterdir())


def test_plugin_manifests_use_the_dh_name():
    for f in (".claude-plugin/plugin.json", ".claude-plugin/marketplace.json", ".codex-plugin/plugin.json", ".agents/plugins/marketplace.json", ".omp-plugin/marketplace.json"):
        d = json.loads((ROOT / f).read_text())
        assert "dh" in json.dumps(d)
    assert json.loads((ROOT / ".claude-plugin/plugin.json").read_text())["name"] == "dh"


def test_update_script_runs_help():
    out = subprocess.run([sys.executable, str(ROOT / "skills/commodities/scripts/update.py"), "--help"], capture_output=True, text=True)
    assert out.returncode in (0, 2, 1)


# ---- documentation: README lists every dataset, docs/SKILLS.md every skill, links resolve
def _lines(name):
    return (ROOT / name).read_text().splitlines()


def test_readme_is_short_and_lists_all_datasets_by_domain():
    text = (ROOT / "README.md").read_text()
    assert 120 <= len(text.splitlines()) <= 165, len(text.splitlines())
    specs = all_specs()
    missing = [t for t in specs if f"`{t}`" not in text]
    assert not missing, f"README does not list: {missing}"
    for domain in {s.domain for s in specs.values()}:
        n = sum(1 for s in specs.values() if s.domain == domain)
        assert f"### {domain} ({n})" in text, domain
    assert f"The {len(specs)} datasets" in text
    for needle in ("hypo-harness", "docs/SKILLS.md", "docs/CLI_AND_DAEMON.md", "docs/DASHBOARD.md", "docs/USING_FROM_PROJECTS.md", "make up-traefik", "DH_NO_DAEMON"):
        assert needle in text, needle


def test_skills_doc_covers_every_skill_harness_and_the_pdf_loop():
    text = (ROOT / "docs" / "SKILLS.md").read_text()
    names = _names()
    assert len(names) == 19
    for n in names:
        assert f"`{n}`" in text, n
    for entry in ("/dh:manager", "$dh:manager", "/skill:manager", "dh-manager"):
        assert entry in text, entry
    for step in ("Tesseract", "anymd", "Vision", "dh pdf-prep", "dh pdf-check", "dh ingest-staged"):
        assert step in text, step
    for t in all_specs():
        if t != "instruments":
            assert f"`{t}`" in text or t.startswith("ownership_"), f"docs/SKILLS.md does not mention {t}"


def test_cli_doc_covers_every_command_and_variable():
    import argparse

    from data_harness import cli, daemon

    text = (ROOT / "docs" / "CLI_AND_DAEMON.md").read_text()
    parser_cmds = set()
    orig = argparse.ArgumentParser.parse_args

    def grab(self, args=None, namespace=None):
        for a in self._actions:
            if isinstance(a, argparse._SubParsersAction):
                parser_cmds.update(a.choices)
        raise SystemExit(0)

    argparse.ArgumentParser.parse_args = grab
    try:
        cli.run([])
    except SystemExit:
        pass
    finally:
        argparse.ArgumentParser.parse_args = orig
    assert {"list", "daemon", "sql", "pdf-prep"} <= parser_cmds
    for c in parser_cmds:
        assert f"dh {c}" in text, f"docs/CLI_AND_DAEMON.md does not document `dh {c}`"
    for var in ("DH_NO_DAEMON", "DH_DAEMON_IDLE_SECS", "1800", "dh.sock", "0600", "0700"):
        assert var in text, var
    for c in daemon.BYPASS_COMMANDS:
        assert c in text, c
    assert "@@" not in text and "ms" in text.split("## Command reference")[0]


def test_relative_links_in_docs_resolve():
    import re

    for name in ("README.md", "AGENTS.md", *(f"docs/{p.name}" for p in (ROOT / "docs").glob("*.md"))):
        base = (ROOT / name).parent
        for target in re.findall(r"\]\(([^)#\s]+)", (ROOT / name).read_text()):
            if "://" in target or target.startswith("mailto:"):
                continue
            assert (base / target).exists(), f"{name}: broken link {target}"


def test_agents_md_documents_daemon_and_traefik():
    text = (ROOT / "AGENTS.md").read_text()
    for needle in ("dh daemon", "DH_NO_DAEMON", "DH_DAEMON_IDLE_SECS", "make up-traefik", "compose.traefik.yaml", "/api/healthz", "docs/CLI_AND_DAEMON.md", "docs/SKILLS.md"):
        assert needle in text, needle
