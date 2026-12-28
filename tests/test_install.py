"""`dth install` is idempotent: running it again exits 0, also when the Claude marketplace is already registered."""
import json
import os
import shutil
import stat
import textwrap

import pytest

import fake_agents
from dth import cli, install, skills

FAKE_CLAUDE = textwrap.dedent("""\
    #!/bin/sh
    # a stand-in for the `claude` CLI: remembers what was registered in $FAKE_STATE, complains like the real one when asked twice
    echo "$@" >> "$FAKE_STATE/calls"
    case "$*" in
      "plugin marketplace list"*) [ -f "$FAKE_STATE/market" ] && echo "  > dth-skills"; exit 0 ;;
      "plugin list"*) [ -f "$FAKE_STATE/plugin" ] && echo "  > dth@dth-skills"; exit 0 ;;
      "plugin marketplace add"*)
        if [ -n "$FAKE_BROKEN" ]; then echo "network down" >&2; exit 1; fi
        if [ -f "$FAKE_STATE/market" ]; then echo "Marketplace 'dth-skills' already exists" >&2; exit 1; fi
        touch "$FAKE_STATE/market"; echo "Added marketplace dth-skills" ;;
      "plugin install"*)
        if [ -f "$FAKE_STATE/plugin" ]; then echo "dth@dth-skills is already installed" >&2; exit 1; fi
        touch "$FAKE_STATE/plugin"; echo "Installed dth@dth-skills" ;;
      "plugin marketplace update"*)
        if [ -n "$FAKE_REFRESH_BROKEN" ]; then echo "network down" >&2; exit 1; fi
        if [ -f "$FAKE_STATE/fresh" ]; then echo "Marketplace dth-skills is already up to date" >&2; exit 1; fi
        echo "Updated marketplace dth-skills" ;;
      "plugin update"*)
        if [ -n "$FAKE_REFRESH_BROKEN" ]; then echo "network down" >&2; exit 1; fi
        if [ -f "$FAKE_STATE/fresh" ]; then echo "dth@dth-skills is already at the latest version" >&2; exit 1; fi
        touch "$FAKE_STATE/fresh"; echo "Updated dth@dth-skills to 0.3.0" ;;
      *) exit 0 ;;
    esac
""")


@pytest.fixture()
def fake_claude(tmp_path, monkeypatch):
    bin_dir, state, home = tmp_path / "bin", tmp_path / "state", tmp_path / "home"
    for d in (bin_dir, state, home):
        d.mkdir()
    exe = bin_dir / "claude"
    exe.write_text(FAKE_CLAUDE)
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_STATE", str(state))
    monkeypatch.setenv("HOME", str(home))
    for variable in ("FAKE_BROKEN", "FAKE_REFRESH_BROKEN", "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_PLUGIN_CACHE_DIR"):
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setattr(skills, "generate", lambda: [])        # never rewrite the repository's generated files from a test
    return state


def _calls(state):
    return [c for c in (state / "calls").read_text().splitlines() if c.startswith("plugin marketplace add") or c.startswith("plugin install")]


def test_second_install_exits_zero_and_registers_nothing_twice(fake_claude, capsys):
    assert install.install(["claude"], project_dir=str(fake_claude)) == 0
    assert len(_calls(fake_claude)) == 2
    assert install.install(["claude"], project_dir=str(fake_claude)) == 0
    assert len(_calls(fake_claude)) == 2, "marketplace and plugin were registered again"
    out = capsys.readouterr().out
    assert "already registered" in out and "already installed" in out and "enabled as /dth:dth" in out


def test_already_registered_marketplace_is_success_even_when_the_listing_is_unreadable(fake_claude, monkeypatch, capsys):
    (fake_claude / "market").touch()
    (fake_claude / "plugin").touch()
    monkeypatch.setattr(install, "listing", lambda agent, *a: None)      # the harness cannot list: rely on the error message of `add` / `install`
    assert install.install(["claude"], project_dir=str(fake_claude)) == 0
    out = capsys.readouterr().out
    assert out.count("already there") == 2


def test_other_failures_still_fail(fake_claude, monkeypatch, capsys):
    monkeypatch.setenv("FAKE_BROKEN", "1")
    assert install.install(["claude"], project_dir=str(fake_claude)) == 1
    assert "NOT installed" in capsys.readouterr().out


def test_dry_run_changes_nothing(fake_claude):
    assert install.install(["claude"], dry=True, project_dir=str(fake_claude)) == 0
    assert not (fake_claude / "market").exists() and not (fake_claude / "plugin").exists()


def test_command_line_install_twice_exits_zero(fake_claude):
    for _ in range(2):
        assert cli.run(["install", "--agent", "claude", "--no-data"]) == 0
    assert len(_calls(fake_claude)) == 2


def test_skill_directories_are_replaced_not_duplicated(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(skills, "generate", lambda: [])
    monkeypatch.setattr(install.shutil, "which", lambda name: None)    # no harness CLI: copy the skills into the harness's directory
    for _ in range(3):
        assert install.install(["hermes"], project_dir=str(tmp_path)) == 0
    base = home / ".hermes" / "skills" / "dth"
    names = sorted(p.name for p in base.iterdir())
    assert names == ["dth"] == install.skill_names()
    assert (base / "dth" / install.MARKER).exists()
    assert (base / "dth" / "SKILL.md").read_text().startswith("---\nname: dth\n")


def test_already_pattern_matches_the_usual_messages():
    for text in ("Marketplace 'dth-skills' already exists", "Plugin dth@dth-skills is already installed", "already registered", "Already added"):
        assert install.ALREADY.search(text), text
    assert not install.ALREADY.search("network down")


LEGACY = ["catalog", "commodities", "conventions", "equities", "events-text", "extract", "fundamentals", "fx-crypto", "indices-etf-factors", "ingest",
          "load", "macro", "manager", "market-structure", "panel", "pdf-understand", "point-in-time", "validate", "vietnam-market"]


def _legacy_dirs(base):
    """The 19 `dh-<skill>` directories an earlier version's install left in a harness, plus one directory the user owns."""
    base.mkdir(parents=True, exist_ok=True)
    for name in LEGACY:
        d = base / f"dh-{name}"
        d.mkdir()
        (d / "SKILL.md").write_text(f"---\nname: dh-{name}\ndescription: old\n---\n")
        (d / install.OLD_MARKER).write_text(json.dumps({"source": "/old/checkout", "skill": name}) + "\n")
    (base / "dth-mine").mkdir()                       # not installed by dth: no marker, never touched
    (base / "dth-mine" / "SKILL.md").write_text("mine")


def test_install_prunes_the_19_legacy_skill_dirs_in_every_harness(tmp_path, monkeypatch, capsys):
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(skills, "generate", lambda: [])
    monkeypatch.setattr(install.shutil, "which", lambda name: None)
    bases = [home / ".hermes" / "skills" / "dth", home / ".config" / "opencode" / "skills", home / ".gemini" / "skills"]
    for b in bases:
        _legacy_dirs(b)
    (bases[0] / "dth-dth").mkdir()           # a double-prefixed copy is stale too
    (bases[0] / "dth-dth" / install.MARKER).write_text(json.dumps({"skill": "dth"}))
    assert install.install(["hermes", "opencode", "gemini-cli"], project_dir=str(tmp_path)) == 0
    for b in bases:
        assert sorted(p.name for p in b.iterdir()) == ["dth", "dth-mine"], b
        assert (b / "dth" / "references" / "domains" / "commodities.md").exists() and (b / "dth" / "scripts" / "update.py").exists()
    assert "19 stale removed" in capsys.readouterr().out
    assert install.install(["hermes", "opencode", "gemini-cli"], project_dir=str(tmp_path)) == 0     # idempotent
    assert sorted(p.name for p in bases[1].iterdir()) == ["dth", "dth-mine"]


def test_dry_run_prune_only_reports(tmp_path):
    base = tmp_path / "skills"
    _legacy_dirs(base)
    agent = install.Agent("t", str(base), "x")
    assert install.prune_stale(agent, "user", tmp_path, dry=True) == 19
    assert len(list(base.iterdir())) == 20


def test_plugin_install_also_prunes_legacy_copies(fake_claude, capsys):
    base = fake_claude.parent / "home" / ".claude" / "skills"
    _legacy_dirs(base)
    assert install.install(["claude"], project_dir=str(fake_claude)) == 0
    assert sorted(p.name for p in base.iterdir()) == ["dth-mine"]
    assert "19 stale skill dir(s) removed" in capsys.readouterr().out


def _refresh_calls(state):
    return [c for c in (state / "calls").read_text().splitlines() if c.startswith("plugin marketplace update") or c.startswith("plugin update")]


def test_installed_plugin_is_refreshed_and_install_stays_idempotent(fake_claude, capsys):
    assert install.install(["claude"], project_dir=str(fake_claude)) == 0
    assert _refresh_calls(fake_claude) == []                     # fresh install: nothing to refresh
    assert install.install(["claude"], project_dir=str(fake_claude)) == 0
    assert _refresh_calls(fake_claude) == ["plugin marketplace update dth-skills", "plugin update dth@dth-skills --scope user"]
    assert install.install(["claude"], project_dir=str(fake_claude)) == 0     # already up to date: still 0
    out = capsys.readouterr().out
    assert "refreshing it" in out and "already there: nothing to do" in out and "WARNING" not in out
    assert len(_calls(fake_claude)) == 2, "marketplace and plugin were registered again"


def test_failed_refresh_warns_but_keeps_the_installed_plugin(fake_claude, monkeypatch, capsys):
    assert install.install(["claude"], project_dir=str(fake_claude)) == 0
    monkeypatch.setenv("FAKE_REFRESH_BROKEN", "1")
    assert install.install(["claude"], project_dir=str(fake_claude)) == 0
    out = capsys.readouterr().out
    assert "WARNING: could not refresh the plugin" in out and "claude plugin update dth@dth-skills" in out


def test_refresh_commands_per_harness():
    assert install.refresh_commands(install.AGENTS["claude"], "project")[1] == ["claude", "plugin", "update", "dth@dth-skills", "--scope", "project"]
    assert install.refresh_commands(install.AGENTS["codex"], "user")[0] == ["codex", "plugin", "marketplace", "upgrade", "dth-skills"]
    assert install.refresh_commands(install.AGENTS["codex"], "user", local=True) == [["codex", "plugin", "add", "dth@dth-skills"]]
    assert install.refresh_commands(install.AGENTS["omp"], "user") == []          # omp reinstalls with --force every time


# ------------------------------------------------------------------------------------------- a computer without a coding agent
@pytest.fixture()
def no_harness(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(skills, "generate", lambda: [])
    monkeypatch.setattr(install.shutil, "which", lambda name: None)
    return home


def test_without_a_harness_the_install_ends_well_and_says_what_to_do_later(no_harness, capsys):
    assert cli.run(["install", "--detected", "--no-data"]) == 0
    assert "no coding agent" in (said := capsys.readouterr().out) and "dth install --no-data" in said
    assert list(no_harness.iterdir()) == []
    (no_harness / ".hermes").mkdir()                                       # the agent is there now: the command of the note places the skill
    assert cli.run(["install", "--no-data"]) == 0
    assert (no_harness / ".hermes" / "skills" / "dth" / "dth" / "SKILL.md").exists()


def test_without_a_harness_the_data_is_installed(no_harness, tmp_path, monkeypatch, capsys):
    from dth import paths, snapshot

    unpacked = []
    monkeypatch.setattr(paths, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(paths, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(snapshot, "addable", lambda: 3)
    monkeypatch.setattr(snapshot, "restore", lambda: unpacked.append(1))
    assert cli.run(["install", "--detected"]) == 0 and unpacked == [1]


def test_an_unknown_name_stays_an_error(no_harness, capsys):
    with pytest.raises(SystemExit) as e:
        cli.run(["install", "--agent", "claud", "--no-data"])
    assert "unknown agent(s): claud" in str(e.value) and list(no_harness.iterdir()) == []


# ------------------------------------------------------------------------------------------- an upgrade in Claude Code and Codex (issue 28)
KEY, OLD_KEY = "dth@dth-skills", "dh@dh-skills"


@pytest.fixture(params=["claude", "codex"])
def upgrade(request, tmp_path, monkeypatch):
    """A home where the version before DTH-01 installed its plugin from the folder that now holds this version. -> (name, agent, repository)"""
    name, home = request.param, tmp_path / "home"
    home.mkdir()
    agent, repo = fake_agents.KINDS[name](home), fake_agents.write_repo(tmp_path / "repo", "dh", "dh-skills", "0.3.0")
    monkeypatch.setenv("HOME", str(home))
    for variable in ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_PLUGIN_CACHE_DIR", "CODEX_HOME"):
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setattr(skills, "generate", lambda: [])
    monkeypatch.setattr(install, "PLUGIN_ROOT", repo)
    monkeypatch.setattr(install, "SKILLS", repo / "skills")
    monkeypatch.setattr(install.shutil, "which", lambda command: f"/bin/{command}" if command == name else None)
    monkeypatch.setattr(install.subprocess, "run", fake_agents.fake_run({name: agent}))
    agent.marketplace_add(str(repo))
    getattr(agent, "install" if name == "claude" else "add")(OLD_KEY)
    assert set(agent.have) == {OLD_KEY}
    fake_agents.write_repo(repo)                                            # git pull
    return name, agent, repo


def _copies(agent):
    return sorted(p for p in (agent.root / "plugins" / "cache").glob("*/*/*") if p.is_dir())


def test_an_upgrade_gives_a_small_plugin(upgrade, capsys):
    name, agent, repo = upgrade
    assert install.install([name]) == 0
    new = [p for p in _copies(agent) if p.parent.name == "dth"]
    assert len(new) == 1 and (new[0] / "skills" / "dth" / "SKILL.md").is_file()
    assert not (new[0] / "snapshot").exists() and not (new[0] / ".agents" / "skills").exists(), "the plugin is a copy of the whole repository"


def test_an_upgrade_in_the_same_folder_leaves_one_plugin(upgrade, capsys):
    name, agent, repo = upgrade
    assert install.install([name]) == 0, capsys.readouterr().out
    assert set(agent.have) == {KEY} and set(agent.known) == {"dth-skills"}


def test_a_list_that_fails_is_unknown_and_not_absent(upgrade, capsys):
    name, agent, repo = upgrade
    agent.blind = True
    assert install.install([name]) == 0, capsys.readouterr().out
    assert set(agent.have) == {KEY} and set(agent.known) == {"dth-skills"}
    out = capsys.readouterr().out
    if name == "claude":                                                    # Codex: its config.toml still tells
        assert "could not list" in out and "by its name" in out
    assert install.install([name]) == 0 and set(agent.have) == {KEY}        # nothing of the old name is left: that is no failure


def test_a_broken_marketplace_of_somebody_else_does_not_hide_the_old_plugin(upgrade, tmp_path, capsys):
    name, agent, repo = upgrade
    if name != "codex":
        pytest.skip("only Codex stops at it")
    other = fake_agents.write_repo(tmp_path / "other", "tool", "other")
    agent.marketplace_add(str(other))
    shutil.rmtree(other)
    assert agent(["list"])[0] == 1
    assert install.install([name]) == 0, capsys.readouterr().out
    assert set(agent.have) == {KEY} and set(agent.known) == {"dth-skills", "other"}


def test_a_plugin_folder_that_is_missing_is_said_and_the_skill_is_a_copy(upgrade, capsys):
    name, agent, repo = upgrade
    agent.cut_off = True
    assert install.install([name]) == 1
    out = capsys.readouterr().out
    assert "is not there" in out and f"{name} plugin marketplace add" in out and KEY in out
    copy = install.target_dir(install.AGENTS[name], "user", repo) / "dth"
    assert (copy / "SKILL.md").is_file()
    agent.cut_off = False
    assert install.install([name]) == 0 and not copy.exists(), "the plugin and the copy that stood in for it are two skills"


def test_the_old_copy_in_the_cache_is_named_with_its_size_and_stays(upgrade, capsys):
    name, agent, repo = upgrade
    old = _copies(agent)[0]
    (old / "snapshot" / "prices.bin").write_bytes(b"x" * 3_000_000)
    assert install.install([name]) == 0
    out = capsys.readouterr().out
    if name == "claude":
        assert old.is_dir() and str(old) in out and "3.0 MB" in out
    else:                                                                   # `codex plugin remove` deletes its own copy
        assert not old.exists() and str(old) not in out
