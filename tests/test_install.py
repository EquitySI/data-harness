"""`dh install` is idempotent: running it again exits 0, also when the Claude marketplace is already registered."""
import os
import stat
import textwrap

import pytest

from data_harness import cli, install, skills

FAKE_CLAUDE = textwrap.dedent("""\
    #!/bin/sh
    # a stand-in for the `claude` CLI: remembers what was registered in $FAKE_STATE, complains like the real one when asked twice
    echo "$@" >> "$FAKE_STATE/calls"
    case "$*" in
      "plugin marketplace list") [ -f "$FAKE_STATE/market" ] && echo "  > dh-skills"; exit 0 ;;
      "plugin list") [ -f "$FAKE_STATE/plugin" ] && echo "  > dh@dh-skills"; exit 0 ;;
      "plugin marketplace add"*)
        if [ -n "$FAKE_BROKEN" ]; then echo "network down" >&2; exit 1; fi
        if [ -f "$FAKE_STATE/market" ]; then echo "Marketplace 'dh-skills' already exists" >&2; exit 1; fi
        touch "$FAKE_STATE/market"; echo "Added marketplace dh-skills" ;;
      "plugin install"*)
        if [ -f "$FAKE_STATE/plugin" ]; then echo "dh@dh-skills is already installed" >&2; exit 1; fi
        touch "$FAKE_STATE/plugin"; echo "Installed dh@dh-skills" ;;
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
    monkeypatch.delenv("FAKE_BROKEN", raising=False)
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
    assert "already registered" in out and "already installed" in out and "enabled as /dh:manager" in out


def test_already_registered_marketplace_is_success_even_when_the_listing_is_unreadable(fake_claude, monkeypatch, capsys):
    (fake_claude / "market").touch()
    (fake_claude / "plugin").touch()
    monkeypatch.setattr(install, "listing", lambda agent, *a: "")      # the harness cannot list: rely on the error message of `add` / `install`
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
    base = home / ".hermes" / "skills" / "dh"
    names = sorted(p.name for p in base.iterdir())
    assert names == sorted(f"dh-{n}" for n in install.skill_names())
    assert (base / "dh-manager" / install.MARKER).exists()


def test_already_pattern_matches_the_usual_messages():
    for text in ("Marketplace 'dh-skills' already exists", "Plugin dh@dh-skills is already installed", "already registered", "Already added"):
        assert install.ALREADY.search(text), text
    assert not install.ALREADY.search("network down")
