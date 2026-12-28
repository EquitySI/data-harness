"""Install / update / remove dth: the `dth` command, the skill in every agent harness, and the data (see paths.HOME).

    dth install [--agent claude,codex,...|--detected|--all] [--scope user|project] [--no-data] [--no-plugin]
    dth uninstall [--yes] [--keep-data]    remove the skill from every harness, the plugins, the data lake (after a confirmation) and the command
    dth status                             what is installed where

There is ONE skill, `dth` (skills/dth/: SKILL.md + references/ + scripts/). Claude Code, Codex and oh-my-pi get it through a namespaced plugin
(`/dth:dth`, Codex `$dth:dth`, omp `/skill:dth`); an already-installed plugin is refreshed. Every other harness gets the directory copied as `dth`.

Earlier versions were called data-harness (command `dh`, plugin `dh@dh-skills`, directories marked `.dh-install`). `dth install` puts the new
skill in place first and then removes the old one, so that an agent sees one skill. What it may remove is decided in one place, `owner()`: a directory
whose marker file this tool wrote, and the plugin and marketplace of the old name. Everything else stays.
Standard library only.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .paths import HOME, PLUGIN_ROOT, ROOT, SKILLS_DIR, holds_lake, old_home

SKILLS = SKILLS_DIR
PLUGIN = "dth"
MARKETPLACE = "dth-skills"
MARKER = ".dth-install"
ROUTER = "dth"   # the one skill: entry point that routes to every reference
OLD_PLUGIN = "dh"                  # what earlier versions installed (project name data-harness)
OLD_MARKETPLACE = "dh-skills"
OLD_MARKER = ".dh-install"
IGNORED = shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache", ".git")


@dataclass(frozen=True)
class Agent:
    label: str
    user: str  # global skills directory ("~" expanded)
    project: str  # project-relative skills directory
    commands: tuple[str, ...] = ()  # executables whose presence means "installed"
    home_dirs: tuple[str, ...] = ()  # directories whose presence means "installed"
    plugin: str = ""  # "claude" | "codex" | "omp": supports a namespaced plugin
    subdir: str = ""  # extra category directory inside the skills directory (Hermes)


# Skill directories per harness (documentation of each harness, and the agent table of github.com/vercel-labs/skills).
AGENTS: dict[str, Agent] = {
    "claude": Agent("Claude Code", "~/.claude/skills", ".claude/skills", ("claude",), ("~/.claude",), plugin="claude"),
    "codex": Agent("Codex", "~/.agents/skills", ".agents/skills", ("codex",), ("~/.codex",), plugin="codex"),
    "omp": Agent("oh-my-pi (omp)", "~/.omp/agent/skills", ".omp/skills", ("omp",), ("~/.omp",), plugin="omp"),
    "devin": Agent("Devin for Terminal", "~/.config/devin/skills", ".devin/skills", ("devin",), ("~/.config/devin",)),
    "opencode": Agent("OpenCode", "~/.config/opencode/skills", ".opencode/skills", ("opencode",), ("~/.config/opencode", "~/.opencode")),
    "hermes": Agent("Hermes Agent", "~/.hermes/skills", ".hermes/skills", ("hermes",), ("~/.hermes",), subdir=PLUGIN),
    "universal": Agent("Universal (.agents: Amp, Cline, Warp, Zed, Pi, Replit, ...)", "~/.agents/skills", ".agents/skills"),
    "amp": Agent("Amp", "~/.config/agents/skills", ".agents/skills", ("amp",), ("~/.config/amp",)),
    "gemini-cli": Agent("Gemini CLI", "~/.gemini/skills", ".agents/skills", ("gemini",), ("~/.gemini",)),
    "cursor": Agent("Cursor", "~/.cursor/skills", ".agents/skills", ("cursor-agent", "cursor"), ("~/.cursor",)),
    "github-copilot": Agent("GitHub Copilot", "~/.copilot/skills", ".agents/skills", ("copilot",), ("~/.copilot",)),
    "windsurf": Agent("Windsurf", "~/.codeium/windsurf/skills", ".windsurf/skills", ("windsurf",), ("~/.codeium/windsurf",)),
    "goose": Agent("Goose", "~/.config/goose/skills", ".goose/skills", ("goose",), ("~/.config/goose",)),
    "cline": Agent("Cline", "~/.agents/skills", ".agents/skills", ("cline",), ("~/.cline",)),
    "roo": Agent("Roo Code", "~/.roo/skills", ".roo/skills", (), ("~/.roo",)),
    "kilo": Agent("Kilo Code", "~/.kilo/skills", ".agents/skills", ("kilo",), ("~/.kilo",)),
    "droid": Agent("Droid (Factory)", "~/.factory/skills", ".agents/skills", ("droid",), ("~/.factory",)),
    "qwen-code": Agent("Qwen Code", "~/.qwen/skills", ".qwen/skills", ("qwen",), ("~/.qwen",)),
    "trae": Agent("Trae", "~/.trae/skills", ".trae/skills", (), ("~/.trae",)),
    "continue": Agent("Continue", "~/.continue/skills", ".continue/skills", (), ("~/.continue",)),
    "augment": Agent("Augment", "~/.augment/skills", ".augment/skills", ("auggie",), ("~/.augment",)),
    "crush": Agent("Crush", "~/.config/crush/skills", ".crush/skills", ("crush",), ("~/.config/crush",)),
    "junie": Agent("Junie", "~/.junie/skills", ".junie/skills", (), ("~/.junie",)),
    "kiro-cli": Agent("Kiro CLI", "~/.kiro/skills", ".kiro/skills", ("kiro-cli",), ("~/.kiro",)),
    "openhands": Agent("OpenHands", "~/.openhands/skills", ".openhands/skills", (), ("~/.openhands",)),
    "mistral-vibe": Agent("Mistral Vibe", "~/.vibe/skills", ".vibe/skills", ("vibe",), ("~/.vibe",)),
    "antigravity": Agent("Antigravity", "~/.gemini/antigravity/skills", ".agents/skills", (), ("~/.gemini/antigravity",)),
    "qoder": Agent("Qoder", "~/.qoder/skills", ".qoder/skills", (), ("~/.qoder",)),
    "codebuddy": Agent("CodeBuddy", "~/.codebuddy/skills", ".codebuddy/skills", (), ("~/.codebuddy",)),
    "iflow-cli": Agent("iFlow CLI", "~/.iflow/skills", ".iflow/skills", ("iflow",), ("~/.iflow",)),
    "openclaw": Agent("OpenClaw", "~/.openclaw/skills", "skills", ("openclaw",), ("~/.openclaw",)),
    "pi": Agent("Pi", "~/.agents/skills", ".agents/skills", (), ("~/.pi",)),
    "warp": Agent("Warp", "~/.agents/skills", ".agents/skills", (), ("~/.warp",)),
    "zed": Agent("Zed", "~/.agents/skills", ".agents/skills", ("zed",), ("~/.config/zed",)),
    "kimi-code-cli": Agent("Kimi Code CLI", "~/.agents/skills", ".agents/skills", ("kimi",), ("~/.kimi",)),
    "antigravity-cli": Agent("Antigravity CLI", "~/.gemini/antigravity-cli/skills", ".agents/skills", (), ("~/.gemini/antigravity-cli",)),
    "bob": Agent("IBM Bob", "~/.bob/skills", ".bob/skills", ("bob",), ("~/.bob",)),
    "cortex": Agent("Cortex Code (Snowflake)", "~/.snowflake/cortex/skills", ".cortex/skills", (), ("~/.snowflake/cortex",)),
    "forgecode": Agent("ForgeCode", "~/.forge/skills", ".forge/skills", ("forge",), ("~/.forge",)),
    "grok": Agent("Grok Build", "~/.grok/skills", ".grok/skills", ("grok",), ("~/.grok",)),
    "tabnine-cli": Agent("Tabnine CLI", "~/.tabnine/agent/skills", ".tabnine/agent/skills", ("tabnine",), ("~/.tabnine",)),
    "rovodev": Agent("Rovo Dev (Atlassian)", "~/.rovodev/skills", ".rovodev/skills", (), ("~/.rovodev",)),
    "zencoder": Agent("Zencoder", "~/.zencoder/skills", ".zencoder/skills", (), ("~/.zencoder",)),
    "command-code": Agent("Command Code", "~/.commandcode/skills", ".commandcode/skills", ("cmd",), ("~/.commandcode",)),
    "lingma": Agent("Lingma (Alibaba)", "~/.lingma/skills", ".lingma/skills", (), ("~/.lingma",)),
    "deepagents": Agent("Deep Agents", "~/.deepagents/agent/skills", ".agents/skills", ("deepagents",), ("~/.deepagents",)),
    "neovate": Agent("Neovate", "~/.neovate/skills", ".neovate/skills", ("neovate",), ("~/.neovate",)),
    "pochi": Agent("Pochi", "~/.pochi/skills", ".pochi/skills", ("pochi",), ("~/.pochi",)),
    "mux": Agent("Mux", "~/.mux/skills", ".mux/skills", ("mux",), ("~/.mux",)),
    "aider-desk": Agent("AiderDesk", "~/.aider-desk/skills", ".aider-desk/skills", (), ("~/.aider-desk",)),
    "trae-cn": Agent("Trae CN", "~/.trae-cn/skills", ".trae/skills", (), ("~/.trae-cn",)),
    "qoder-cn": Agent("Qoder CN", "~/.qoder-cn/skills", ".qoder/skills", (), ("~/.qoder-cn",)),
    "firebender": Agent("Firebender", "~/.firebender/skills", ".agents/skills", (), ("~/.firebender",)),
    "kimchi": Agent("Kimchi", "~/.config/kimchi/harness/skills", ".kimchi/skills", (), ("~/.config/kimchi",)),
    "adal": Agent("AdaL", "~/.adal/skills", ".adal/skills", (), ("~/.adal",)),
}


def expand(path: str) -> Path:
    return Path.home() / path[2:] if path.startswith("~/") else Path(path)


def skill_names(only: list[str] | None = None) -> list[str]:
    names = sorted(p.parent.name for p in SKILLS.glob("*/SKILL.md"))
    if only:
        unknown = sorted(set(only) - set(names))
        if unknown:
            sys.exit(f"unknown skill(s): {', '.join(unknown)} (have: {', '.join(names)})")
        names = [n for n in names if n in only]
    return names


def detected(agent: Agent) -> bool:
    return any(shutil.which(c) for c in agent.commands) or any(expand(d).exists() for d in agent.home_dirs)


def target_dir(agent: Agent, scope: str, project_dir: Path) -> Path:
    base = expand(agent.user) if scope == "user" else project_dir / agent.project
    return base / agent.subdir if agent.subdir else base


def _rm(path: Path) -> None:
    shutil.rmtree(path) if path.is_dir() and not path.is_symlink() else path.unlink()


# ------------------------------------------------------------------------------------------------ skills-directory install
def rewrite(skill_dir: Path, name: str) -> None:
    """Keep `name:` equal to the directory name and turn plugin references `/dth:<skill>` into the bare skill name (no colon namespaces here)."""
    for md in skill_dir.rglob("*.md"):
        text = md.read_text(encoding="utf-8")
        if md.name == "SKILL.md" and md.parent == skill_dir:
            text = re.sub(r"^name:\s*.*$", f"name: {name}", text, count=1, flags=re.M)
        text = re.sub(r"/dth:([a-z][a-z-]*)", r"\1", text)
        md.write_text(text, encoding="utf-8")


def owner(entry: Path) -> tuple[str, str] | None:
    """(marker file, skill) when this tool, now or under its old name, wrote this directory; None = not ours, never touch it."""
    if not entry.is_dir() or entry.is_symlink():
        return None
    for marker in (MARKER, OLD_MARKER):
        try:
            skill = json.loads((entry / marker).read_text(encoding="utf-8"))["skill"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if isinstance(skill, str) and skill:
            return marker, skill
    return None


def _tree(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}


def install_skills(agent: Agent, scope: str, project_dir: Path, names: list[str], dry: bool) -> int:
    base = target_dir(agent, scope, project_dir)
    count = 0
    for name in names:
        dest = base / name
        there = dest.exists() or dest.is_symlink()
        if there and not owner(dest):
            print(f"  skip {dest}: exists and was not installed by dth")
            continue
        count += 1
        if dry:
            print(f"  would install {dest.name}")
            continue
        base.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix=".dth-new-", dir=base))       # complete, marker included, before it takes the name
        try:
            new = work / name
            shutil.copytree(SKILLS / name, new, ignore=IGNORED)
            rewrite(new, name)
            (new / MARKER).write_text(json.dumps({"source": str(PLUGIN_ROOT), "skill": name}) + "\n", encoding="utf-8")
            if there and _tree(new) == _tree(dest):
                print(f"  {dest.name} is up to date")
                continue
            if there:
                _rm(dest)
            new.replace(dest)
            print(f"  install {dest.name}")
        finally:
            shutil.rmtree(work, ignore_errors=True)
    return count


def _bases(agent: Agent, scope: str, project_dir: Path) -> list[Path]:
    """The skills directory of a harness, and the category directory of the old name beside it (Hermes: skills/dh/)."""
    base = target_dir(agent, scope, project_dir)
    return [base, base.with_name(OLD_PLUGIN)] if agent.subdir else [base]


def _remove_owned(agent: Agent, scope: str, project_dir: Path, dry: bool, unwanted, why: str = "") -> int:
    removed = 0
    for base in _bases(agent, scope, project_dir):
        if not base.is_dir():
            continue
        for entry in sorted(base.iterdir()):
            own = owner(entry)
            if own and unwanted(entry, *own):
                print(f"  {'would remove' if dry else 'remove'} {entry.name}{why}")
                if not dry:
                    _rm(entry)
                removed += 1
        if removed and not dry and agent.subdir and not any(base.iterdir()):
            base.rmdir()
    return removed


def _shared(agent: Agent, scope: str, project_dir: Path) -> bool:
    """Do other harnesses read this skills directory too?"""
    return sum(target_dir(a, scope, project_dir) == target_dir(agent, scope, project_dir) for a in AGENTS.values()) > 1


def prune_stale(agent: Agent, scope: str, project_dir: Path, dry: bool, *, has_plugin: bool = False) -> int:
    """Remove the skill directories this tool installed that are not the current skill under its own name: the old name, the 19 dh-<skill> directories.
    With the plugin in place a copy of the current skill is a second one too, unless other harnesses read that directory."""
    current = set(skill_names())
    second = has_plugin and not _shared(agent, scope, project_dir)
    return _remove_owned(agent, scope, project_dir, dry, lambda entry, marker, skill: second or marker != MARKER or skill not in current or entry.name != skill,
                         " (a second copy, or one of an older version)")


def uninstall_skills(agent: Agent, scope: str, project_dir: Path, dry: bool) -> int:
    return _remove_owned(agent, scope, project_dir, dry, lambda entry, marker, skill: True)


# ------------------------------------------------------------------------------------------------ plugin install (Claude Code, Codex, omp)
ALREADY = re.compile(r"already\s+(exists?|installed|added|registered|configured|enabled|present|up[ -]to[ -]date)|is already|no changes", re.I)


def run(cmd: list[str], dry: bool, tolerate_existing: bool = False) -> int:
    """Run one harness command. `tolerate_existing`: "already registered / installed" is success (re-running `dth install` must exit 0)."""
    print("  $ " + " ".join(cmd))
    if dry:
        return 0
    try:
        result = subprocess.run(cmd, capture_output=True, text=True)
    except OSError as e:
        print(f"    {e}")
        return 1
    text = (result.stdout + result.stderr).strip()
    for line in text.splitlines()[-3:]:
        print("    " + line)
    if result.returncode and tolerate_existing and ALREADY.search(text):
        print("    (already there: nothing to do)")
        return 0
    return result.returncode


def listing(agent: Agent, *args: str) -> str:
    """Output of `<harness> plugin <args>` (read-only), "" when it cannot be read."""
    try:
        out = subprocess.run([agent.plugin, "plugin", *args], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return ""
    return out.stdout + out.stderr


def registered(text: str, name: str) -> bool:
    return re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", text) is not None


def install_plugin(agent: Agent, scope: str, dry: bool) -> int:
    """Marketplace + plugin, idempotent: a marketplace or plugin that is already there is not added again (0), a failure of anything else is 1.

    An already-installed plugin is REFRESHED (`refresh_commands`), so a harness that cached an older version (the 19 skills) serves the one
    `dth` skill after `dth install`. A refresh that fails is reported with the command to run by hand; the plugin stays installed (0).
    """
    add, enable = plugin_commands(agent, scope, "install")
    failed = 0
    if registered(listing(agent, "marketplace", "list"), MARKETPLACE):
        print(f"  marketplace {MARKETPLACE} already registered")
    else:
        failed |= bool(run(add, dry, tolerate_existing=True))
    if agent.plugin != "omp" and registered(listing(agent, "list"), f"{PLUGIN}@{MARKETPLACE}"):   # omp's `install --force` refreshes in place
        print(f"  plugin {PLUGIN}@{MARKETPLACE} already installed: refreshing it")
        for cmd in refresh_commands(agent, scope):
            if run(cmd, dry, tolerate_existing=True):
                print(f"  WARNING: could not refresh the plugin; it may still serve an older version until you run: {' '.join(cmd)}")
    else:
        failed |= bool(run(enable, dry, tolerate_existing=True))
    return failed


def remove_old_plugin(agent: Agent, scope: str, dry: bool) -> int:
    """Remove the plugin and the marketplace of the old name, when the harness lists them. -> how many of the two were there."""
    found = 0
    for what, listed, name in ((0, listing(agent, "list"), f"{OLD_PLUGIN}@{OLD_MARKETPLACE}"), (1, listing(agent, "marketplace", "list"), OLD_MARKETPLACE)):
        if registered(listed, name):
            found += 1
            cmd = plugin_commands(agent, scope, "uninstall", OLD_PLUGIN, OLD_MARKETPLACE)[what]
            if run(cmd, dry):
                print(f"  WARNING: the old {name} is still there; remove it with: {' '.join(cmd)}")
    return found


def refresh_commands(agent: Agent, scope: str) -> list[list[str]]:
    """Commands that make an installed `dth@dth-skills` re-read this repository (marketplace first, then the plugin)."""
    key, sc = f"{PLUGIN}@{MARKETPLACE}", "user" if scope == "user" else "project"
    if agent.plugin == "claude":
        return [["claude", "plugin", "marketplace", "update", MARKETPLACE], ["claude", "plugin", "update", key, "--scope", sc]]
    if agent.plugin == "codex":
        return [["codex", "plugin", "marketplace", "upgrade", MARKETPLACE], ["codex", "plugin", "add", key]]
    return []


def plugin_commands(agent: Agent, scope: str, action: str, plugin: str = PLUGIN, marketplace: str = MARKETPLACE) -> list[list[str]]:
    tool, key = agent.plugin, f"{plugin}@{marketplace}"
    sc = "user" if scope == "user" else "project"
    if tool == "claude":
        if action == "install":
            return [["claude", "plugin", "marketplace", "add", str(PLUGIN_ROOT)], ["claude", "plugin", "install", key, "--scope", sc]]
        return [["claude", "plugin", "uninstall", key, "--scope", sc], ["claude", "plugin", "marketplace", "remove", marketplace]]
    if tool == "omp":
        if action == "install":
            return [["omp", "plugin", "marketplace", "add", str(PLUGIN_ROOT)], ["omp", "plugin", "install", "--force", "--scope", sc, key]]
        return [["omp", "plugin", "uninstall", "--scope", sc, key], ["omp", "plugin", "marketplace", "remove", marketplace]]
    if action == "install":  # codex
        return [["codex", "plugin", "marketplace", "add", str(PLUGIN_ROOT)], ["codex", "plugin", "add", key]]
    return [["codex", "plugin", "remove", key], ["codex", "plugin", "marketplace", "remove", marketplace]]


def select_agents(agent_args: list[str] | None, all_: bool, detect: bool) -> list[str]:
    chosen = [a.strip() for item in (agent_args or []) for a in item.split(",") if a.strip()]
    if all_:
        chosen = list(AGENTS)
    elif detect or not chosen:
        chosen += [k for k, a in AGENTS.items() if detected(a) and k != "universal"]
    unknown = sorted(set(chosen) - set(AGENTS))
    if unknown:
        sys.exit(f"unknown agent(s): {', '.join(unknown)} (see: dth agents)")
    return list(dict.fromkeys(chosen))


def install(agent_args=None, *, all_=False, detect=False, scope="user", project_dir=".", plugin=True, only=None, dry=False) -> int:
    from .skills import generate

    generate()
    pdir = Path(project_dir).expanduser().resolve()
    agents = select_agents(agent_args, all_, detect)
    if not agents:
        print("no coding agent was found, so the skill was not placed. Later, when there is one: dth install --no-data (or name it: --agent NAME; dth agents lists them)")
        return 0
    names, done, code = skill_names(only), set(), 0
    for key in agents:
        agent = AGENTS[key]
        print(f"{key}: {agent.label}")
        target = target_dir(agent, scope, pdir)
        if plugin and agent.plugin and shutil.which(agent.plugin):
            failed = install_plugin(agent, scope, dry)
            code |= failed
            gone = 0
            if not failed:                        # the new skill is there: now the old name can go (a failed install leaves the old one working)
                remove_old_plugin(agent, scope, dry)
                gone = 0 if target in done else prune_stale(agent, scope, pdir, dry, has_plugin=True)
            done.add(target)
            hint = {"claude": "/dth:dth", "codex": "$dth:dth", "omp": "/skill:dth"}[agent.plugin]
            print(f"  -> {'NOT installed (see above)' if failed else 'enabled as ' + hint}" + (f"; {gone} stale skill dir(s) removed" if gone else ""))
            continue
        if target in done:
            print(f"  {target} already handled by another selected harness")
            continue
        done.add(target)
        n = install_skills(agent, scope, pdir, names, dry)
        if agent.plugin and shutil.which(agent.plugin):       # --no-plugin: the plugin of the old name would be a second skill
            remove_old_plugin(agent, scope, dry)
        gone = prune_stale(agent, scope, pdir, dry)
        print(f"  -> {n} skill(s) in {target}" + (f", {gone} stale removed" if gone else "") + f"; start with `{ROUTER}`")
    return code


def uninstall_everywhere(scope="user", project_dir=".", plugin=True, dry=False) -> None:
    pdir = Path(project_dir).expanduser().resolve()
    done: set[Path] = set()
    for key, agent in AGENTS.items():
        if plugin and agent.plugin and shutil.which(agent.plugin):
            for cmd in plugin_commands(agent, scope, "uninstall"):
                run(cmd, dry)
            remove_old_plugin(agent, scope, dry)
        target = target_dir(agent, scope, pdir)
        if target in done:
            continue
        done.add(target)
        n = uninstall_skills(agent, scope, pdir, dry)
        if n:
            print(f"  {key}: removed {n} skill dir(s) from {target}")


def status() -> None:
    print(f"data home : {HOME}  ({'present' if HOME.exists() else 'missing'})")
    if HOME != old_home() and holds_lake(old_home()):
        print(f"            another data lake is at {old_home()} (not used)")
    print(f"repository: {ROOT}")
    print(f"command   : {shutil.which('dth') or 'dth not on PATH'}")
    for key, agent in AGENTS.items():
        if not detected(agent):
            continue
        base = target_dir(agent, "user", Path.cwd())
        owned = [e.name for b in _bases(agent, "user", Path.cwd()) if b.is_dir() for e in b.iterdir() if owner(e)]
        plug = ""
        if agent.plugin and shutil.which(agent.plugin):
            out = subprocess.run([agent.plugin, "plugin", "list"], capture_output=True, text=True)
            plug = "  plugin: " + ("installed" if f"{PLUGIN}@{MARKETPLACE}" in out.stdout + out.stderr else "not installed")
        print(f"{key:15} {len(owned):2} skill dir(s) in {base}{plug}")
