import ast
import json
import os
import re
import stat
import subprocess
import sys

from dth import install, skills
from dth.paths import ROOT
from dth.schema import all_specs

SKILL = ROOT / "skills" / "dth"
REFS = SKILL / "references"


def _section(text: str, table: str) -> str:
    """The generated documentation of one table inside a domain reference."""
    start = text.index(f'<a id="{table}"></a>')
    nxt = [i for i in (text.find('<a id="', start + 1), text.find(skills.END, start)) if i > 0]
    return text[start:min(nxt)]


# ---- one skill
def test_skills_dir_holds_only_the_dth_skill():
    assert sorted(p.name for p in (ROOT / "skills").iterdir()) == ["dth"]
    assert [p.parent.name for p in (ROOT / "skills").glob("*/SKILL.md")] == ["dth"]
    assert skills.legacy_skills() == [] and skills.missing_skills() == []
    assert install.skill_names() == ["dth"]


def test_frontmatter_and_size():
    text = (SKILL / "SKILL.md").read_text()
    m = re.match(r"---\nname: ([a-z0-9-]+)\ndescription: (.+)\n---\n", text)
    assert m and m.group(1) == "dth"
    desc = m.group(2).lower()
    for word in ("stocks", "commodities", "macro", "statements", "flows", "market structure", "vietnam", "text", "point-in-time", "pdf", "ingestion"):
        assert word in desc, word
    assert 140 <= len(text.splitlines()) <= 220, len(text.splitlines())


def test_guardrails_come_first_and_name_the_helpers():
    text = (SKILL / "SKILL.md").read_text()
    guard = text.index("## Look-ahead & point-in-time guardrails")
    assert guard < text.index("## Quickstart") < text.index("## Reference routing")
    block = text[guard:text.index("## Where things are")]
    for needle in ("available_at", "effective_date", "dth.asof_join", "dth.fundamentals_asof", "dth.free_float_asof", "fundamental_snapshot", "instruments",
                   "45d", "90d", "max(effective_date, available_at)", "revised vintage", "Tuesday", "Friday", "PIT block"):
        assert needle in block, needle
    for cmd in ("dth list", "dth describe", "dth find", "dth get", "dth update", "dth validate", "dth.load("):
        assert cmd in text, cmd


def test_routing_and_scripts_tables_point_to_every_file():
    text = (SKILL / "SKILL.md").read_text()
    for p in sorted(REFS.rglob("*.md")):
        rel = p.relative_to(SKILL).as_posix()
        assert f"]({rel})" in text, f"SKILL.md does not route to {rel}"
    for name in skills.SCRIPTS:
        assert f"](scripts/{name}.py)" in text, name
    assert sorted(p.stem for p in (SKILL / "scripts").glob("*.py")) == sorted(skills.SCRIPTS)
    assert sorted(p.stem for p in REFS.glob("*.md")) == sorted(skills.GUIDES + ["sources"])
    assert sorted(p.stem for p in (REFS / "domains").glob("*.md")) == sorted(skills.REFERENCE_GROUPS)


def test_links_inside_the_skill_resolve():
    for p in SKILL.rglob("*.md"):
        text = p.read_text()
        for target in re.findall(r"\]\(([^)\s]+)\)", text):
            if "://" in target:
                continue
            path, _, anchor = target.partition("#")
            dest = (p.parent / path) if path else p
            assert dest.exists(), f"{p.relative_to(ROOT)}: broken link {target}"
            if anchor and dest.suffix == ".md":
                assert f'<a id="{anchor}"></a>' in dest.read_text(), f"{p.relative_to(ROOT)}: missing anchor {target}"


def test_no_plugin_references_to_old_skills():
    for p in SKILL.rglob("*.md"):
        for ref in re.findall(r"/dth:([a-z][a-z-]*)", p.read_text()):
            assert ref == "dth", f"{p.relative_to(ROOT)} references the removed skill /dth:{ref}"


# ---- generated parts
def test_generated_skill_files_are_current():
    assert skills.stale() == [], "run: dth skills generate"


def test_every_table_is_documented_with_pit_and_every_column():
    specs = all_specs()
    assert len(specs) >= 51
    domains = {p.stem: p.read_text() for p in (REFS / "domains").glob("*.md")}
    pit = (REFS / "point-in-time.md").read_text()
    matrix = pit[pit.index('<a id="pit-matrix"></a>'):]
    for t, s in specs.items():
        g = skills.primary_group(s)
        sec = _section(domains[g], t)
        for needle in ("- time column:", "- available:", "- pit_safe:", "- safe join:", "**Columns**", "| column | type | unit | nullable | meaning & look-ahead note |"):
            assert needle in sec, (t, needle)
        assert f"`{', '.join(s.grain)}`" in sec, t
        for c in s.columns:
            row = re.search(rf"^\| `{re.escape(c.name)}` \| {c.type} \| {re.escape(c.unit or '-')} \| (no \(key\)|yes[^|]*) \| (.+) \|$", sec, re.M)
            assert row, f"{t}.{c.name} not documented with type / unit / nullable"
            assert len(row.group(2)) > 5, (t, c.name)
        rows = [line for line in matrix.splitlines() if line.startswith(f"| [`{t}`](domains/{g}.md#{t}) |")]
        assert len(rows) == 1, f"{t} missing from the PIT matrix"
        assert f"| `{s.time.get('column') or '-'}` |" in rows[0] and f"| {g} |" in rows[0], t
        if s.time.get("pit_safe") is not True or s.time.get("kind") == "snapshot":
            assert "LOOK-AHEAD WARNING" in sec and "**WARNING**" in rows[0], f"{t}: no look-ahead warning"
    assert skills.undocumented_tables() == []


def test_every_table_appears_in_every_domain_it_lists():
    for t, s in all_specs().items():
        for g in s.skills:
            if g in skills.DOMAIN_GROUPS:
                assert f"`{t}`" in (REFS / "domains" / f"{g}.md").read_text(), (t, g)


def test_critical_caveats_survived_the_consolidation():
    """Rules from the 19 old skills that must never be summarised away."""
    read = lambda *p: REFS.joinpath(*p).read_text()  # noqa: E731
    must = {
        ("point-in-time.md",): ["The four time columns", "decision=\"open\"", "extra_lag_days", "mode=\"known\"", "2026-10-12 scrape time",
                                "max(available_at, revised_at)", "Mistakes that silently leak the future", "Forward-filling a low-frequency series",
                                "full-sample mean/std", "adj_close", "Self-test before trusting a join"],
        ("domains", "fundamentals.md"): ["period_end + 45d", "+90d", "0-150 days", "QUARTER2/ANNUAL2", "Q4 = FY - (Q1+Q2+Q3)", "**not backtests**"],
        ("domains", "vietnam-market.md"): ["Prices are in thousand VND", "Join on `effective_date`", "published **after** the effective date",
                                           "free_float_asof(mode=\"applied\")", "+/-7% HOSE", "Tet"],
        ("domains", "commodities.md"): ["Tuesday", "Friday", "not roll-adjusted", "WTI is genuinely negative", "month end + 3 days"],
        ("domains", "macro.md"): ["Revised vintages, not first releases", "~ 9 months after year end", "never join two series on `date` equality"],
        ("domains", "market-structure.md"): ["Snapshots, not history", "`float_shares` ≠ index free float", "Weights differ by provider"],
        ("domains", "events-text.md"): ["**as of download**", "after 20:00 UTC", "Minutes appear ~3 weeks"],
        ("domains", "equities.md"): ["Minor units", "**today's** members", "Sector labels are today's classification"],
        ("domains", "fx-crypto.md"): ["no true close time", "UTC day", "known at settlement"],
        ("conventions.md",): ["thousand VND", "GBp", "unit: ratio", "Rates are percent", "Missing is `null`"],
        ("loading-and-panels.md",): ["Vietnam has no `adj_close`", "embargo", "rolling_median(60)", "vn prices are in thousand VND"],
        ("catalog-and-validation.md",): ["Problems found in the original lake", "795 free-float notices", "dth validate"],
        ("ingest-and-extract.md",): ["Never store scrape time as data time", "**NEVER write a scrape timestamp into `available_at` or `date`.**", "dth ingest-staged",
                                     "never `0.0`"],
        ("pdf-understand.md",): ["dth pdf-prep", "anymd", "dth pdf-check", "400 DPI", "dth ingest-staged", "dth validate", "agent_pdf"],
    }
    for path, needles in must.items():
        text = read(*path)
        for n in needles:
            assert n in text, f"{'/'.join(path)} lost: {n}"


def test_lookahead_notes_name_real_tables_and_reference_topics_exist():
    specs = all_specs()
    assert set(skills.LOOKAHEAD) <= set(specs)
    for t, s in specs.items():
        for name in s.skills:
            ref = skills.reference_for(name)
            assert ref and (SKILL / ref).exists(), f"{t}: skills entry {name} has no reference"


def test_every_source_is_described():
    srcs = skills.sources()
    text = (REFS / "sources.md").read_text()
    for t, s in all_specs().items():
        for x in s.sources:
            assert x in srcs, f"{t}: source {x} missing from catalog/sources.yaml"
    for x, d in srcs.items():
        assert f'<a id="{x}"></a>' in text and f"- **trust**: {d['trust']}" in text, x


def test_domain_groups_keep_working_for_dh_update():
    assert skills.DATA_SKILLS is skills.DOMAIN_GROUPS and len(skills.DOMAIN_GROUPS) == 9
    for g in skills.DOMAIN_GROUPS:
        assert skills.update_tables(g), f"`dth update --domain {g}` would have no tables (and fall back to everything)"
    assert "future_ohlcv_1d" in skills.update_tables("commodities")


# ---- scripts
def test_scripts_are_stdlib_only_and_executable():
    for name in skills.SCRIPTS:
        p = SKILL / "scripts" / f"{name}.py"
        assert p.stat().st_mode & stat.S_IXUSR, p
        tree = ast.parse(p.read_text())
        mods = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        mods |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        assert mods <= {"shutil", "subprocess", "sys"}, (name, mods)


def _fake_dh(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    exe = bin_dir / "dth"
    exe.write_text(f'#!/bin/sh\necho "$@" >> "{tmp_path}/calls"\n')
    exe.chmod(0o755)
    return {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}


def test_scripts_pass_their_arguments_to_dh(tmp_path):
    env = _fake_dh(tmp_path)
    cases = [("update", ["--domain", "commodities", "--dry-run"], "update --domain commodities --plan"),
             ("update", ["--skill", "macro", "--full"], "update --skill macro --full"),
             ("update", ["--all"], "update --all"),
             ("retrieve", ["future_ohlcv_1d", "--limit", "2"], "get future_ohlcv_1d --limit 2"),
             ("describe", [], "list"),
             ("describe", ["free_float"], "describe free_float"),
             ("describe", ["--find", "brent", "crude"], "find brent crude"),
             ("validate", ["free_float"], "validate free_float")]
    for name, args, expected in cases:
        out = subprocess.run([sys.executable, str(SKILL / "scripts" / f"{name}.py"), *args], env=env, capture_output=True, text=True)
        assert out.returncode == 0, out.stderr
        assert (tmp_path / "calls").read_text().splitlines()[-1] == expected, name


def test_dh_update_accepts_domain_and_skill_with_dry_run(capsys):
    from dth import cli

    for flag in ("--domain", "--skill"):
        assert cli.run(["update", flag, "commodities", "--dry-run"]) == 0
        out = capsys.readouterr().out
        assert "domain commodities" in out and "future_ohlcv_1d" in out
    assert cli.run(["update", "--domain", "nope", "--dry-run"]) == 2


# ---- install
def test_copy_for_harnesses_without_plugins(tmp_path):
    agent = install.Agent("t", str(tmp_path), "x")
    assert install.install_skills(agent, "user", tmp_path, install.skill_names(), dry=False) == 1
    dest = tmp_path / "dth"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["dth"]
    text = (dest / "SKILL.md").read_text()
    assert text.startswith("---\nname: dth\n") and "/dth:" not in text
    assert (dest / "references" / "point-in-time.md").exists() and (dest / "references" / "domains" / "commodities.md").exists()
    assert (dest / "scripts" / "update.py").exists() and json.loads((dest / install.MARKER).read_text())["skill"] == "dth"
    assert install.uninstall_skills(agent, "user", tmp_path, dry=False) == 1
    assert not list(tmp_path.iterdir())


def test_plugin_manifests_describe_the_single_skill():
    for f in (".claude-plugin/plugin.json", ".claude-plugin/marketplace.json", ".codex-plugin/plugin.json", ".agents/plugins/marketplace.json", ".omp-plugin/marketplace.json"):
        d = json.loads((ROOT / f).read_text())
        assert "dth" in json.dumps(d)
    plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text())
    assert plugin["name"] == "dth" and plugin["version"] == "0.5.0" and "/dth:dth" in plugin["description"]
    market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())
    assert "/dth:dth" in market["plugins"][0]["description"] and "/dth:<skill>" not in json.dumps(market)


def test_no_project_specific_names_or_env_in_repo():
    bad = re.compile("hypoq|DATA_HARNESS_HOME|DATA_HARNESS_DATA", re.I)
    for p in list((ROOT / "skills").rglob("*.md")) + [ROOT / "AGENTS.md", ROOT / "README.md"] + list((ROOT / "src").rglob("*.py")) + list((ROOT / "catalog").rglob("*.yaml")):
        assert not bad.search(p.read_text()), p


# ---- documentation: README lists every dataset, docs/SKILLS.md the skill, links resolve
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
    for needle in ("hypo-harness", "docs/SKILLS.md", "docs/CLI_AND_DAEMON.md", "docs/DASHBOARD.md", "docs/USING_FROM_PROJECTS.md", "make up-traefik", "DTH_NO_DAEMON",
                   "/dth:dth"):
        assert needle in text, needle
    assert "/dth:manager" not in text and "/dth:<skill>" not in text


def test_skills_doc_covers_the_skill_harnesses_and_the_pdf_loop():
    text = (ROOT / "docs" / "SKILLS.md").read_text()
    for entry in ("/dth:dth", "$dth:dth", "/skill:dth", "`dth`", "dth update --domain"):
        assert entry in text, entry
    for p in list(REFS.rglob("*.md")) + list((SKILL / "scripts").glob("*.py")):
        assert p.name.replace(".md", "") in text, p.name
    for step in ("Tesseract", "anymd", "Vision", "dth pdf-prep", "dth pdf-check", "dth ingest-staged"):
        assert step in text, step
    for t in all_specs():
        assert f"`{t}`" in text, f"docs/SKILLS.md does not mention {t}"
    for old in ("/dth:manager", "$dth:manager", "/dth:<skill>", "skills/pdf-understand"):
        assert old not in text, old


def test_agents_and_docs_point_to_the_single_skill():
    for name in ("AGENTS.md", "docs/USING_FROM_PROJECTS.md"):
        text = (ROOT / name).read_text()
        assert "/dth:dth" in text, name
        refs = set(re.findall(r"/dth:([a-z][a-z-]*)", text))
        assert refs == {"dth"}, (name, refs)


def test_cli_doc_covers_every_command_and_variable():
    import argparse

    from dth import cli, daemon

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
        assert f"dth {c}" in text, f"docs/CLI_AND_DAEMON.md does not document `dth {c}`"
    for var in ("DTH_NO_DAEMON", "DTH_DAEMON_IDLE_SECS", "1800", "dth.sock", "0600", "0700"):
        assert var in text, var
    for c in daemon.BYPASS_COMMANDS:
        assert c in text, c
    assert "@@" not in text and "ms" in text.split("## Command reference")[0]


def test_relative_links_in_docs_resolve():
    for name in ("README.md", "AGENTS.md", "INSTALL.md", *(f"docs/{p.name}" for p in (ROOT / "docs").glob("*.md")), *(p.relative_to(ROOT).as_posix() for p in (ROOT / ".agents" / "skills").rglob("*.md"))):
        base = (ROOT / name).parent
        for target in re.findall(r"\]\(([^)#\s]+)", (ROOT / name).read_text()):
            if "://" in target or target.startswith("mailto:"):
                continue
            assert (base / target).exists(), f"{name}: broken link {target}"


def test_agents_md_leads_to_the_daemon_and_traefik():
    pages = {"docs/CLI_AND_DAEMON.md": ("dth daemon", "DTH_NO_DAEMON", "DTH_DAEMON_IDLE_SECS"),
             "docs/DASHBOARD.md": ("make up-traefik", "compose.traefik.yaml", "/api/healthz"), "docs/SKILLS.md": ("dth pdf-prep",)}
    agents = (ROOT / "AGENTS.md").read_text()
    for page, needles in pages.items():
        assert f"]({page})" in agents, page
        for needle in needles:
            assert needle in (ROOT / page).read_text(), (page, needle)
