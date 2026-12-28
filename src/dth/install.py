"""Install / update / remove dth: the `dth` command, the skill in every agent harness, and the data (see paths.HOME).

    dth install [--agent claude,codex,...|--detected|--all] [--scope user|project] [--no-data] [--no-plugin]
    dth uninstall [--yes] [--keep-data]    remove the skill from every harness, the plugins, the data lake (after a confirmation) and the command
    dth status                             what is installed where

There is ONE skill, `dth` (skills/dth/: SKILL.md + references/ + scripts/). Claude Code, Codex and oh-my-pi get it through a namespaced plugin
(`/dth:dth`, Codex `$dth:dth`, omp `/skill:dth`); an already-installed plugin is refreshed. Every other harness gets the directory copied as `dth`.
A harness copies the folder that a plugin names, so the plugin is a folder of its own, `paths.plugin_folder()`, written from the manifests and skills/.

Earlier versions were called data-harness (command `dh`, plugin `dh@dh-skills`, directories marked `.dh-install`). Their plugin and marketplace go
before the new ones come: both can name the same folder, and then a harness refuses the new one or serves the wrong one. When the new plugin fails, the
skill is placed as a plain copy, so that an agent is never without one. What dth may remove: a directory whose marker file it wrote (`owner()`), the
plugin and marketplace of the old name, and a marketplace `dth-skills` that names a folder of this computer. Everything else stays.
Standard library only.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .paths import HOME, PLUGIN_ROOT, ROOT, SKILLS_DIR, holds_lake, old_home, plugin_folder

SKILLS = SKILLS_DIR
PLUGIN = "dth"
MARKETPLACE = "dth-skills"
MARKER = ".dth-install"
ROUTER = "dth"   # the one skill: entry point that routes to every reference
OLD_PLUGIN = "dh"                  # what earlier versions installed (project name data-harness)
OLD_MARKETPLACE = "dh-skills"
OLD_MARKER = ".dh-install"
MANIFESTS = (".claude-plugin", ".codex-plugin", ".agents/plugins", ".omp-plugin")      # with skills/ all that a plugin holds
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


def _put(new: Path, dest: Path) -> bool:
    """Give a complete new folder its name. -> False: the one that is there is the same, and stays."""
    if dest.exists():
        if _tree(new) == _tree(dest):
            return False
        dest.replace(new.parent / "replaced")                             # the caller deletes the folder around `new`
    new.replace(dest)
    return True


def _stands_in(entry: Path) -> str:
    """The harness whose failed plugin this copy of the skill replaces, "" for any other copy."""
    try:
        return str(json.loads((entry / MARKER).read_text(encoding="utf-8")).get("instead_of", ""))
    except (OSError, ValueError, AttributeError):
        return ""


def install_skills(agent: Agent, scope: str, project_dir: Path, names: list[str], dry: bool, *, instead_of: str = "") -> int:
    """`instead_of`: the plugin of this harness could not be installed. The copy goes again when it can."""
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
            wanted = there and not _stands_in(dest)                       # somebody asked for this copy before: it stays when the plugin works again
            mark = {"source": str(PLUGIN_ROOT), "skill": name} | ({"instead_of": instead_of} if instead_of and not wanted else {})
            (new / MARKER).write_text(json.dumps(mark) + "\n", encoding="utf-8")
            print(f"  install {dest.name}" if _put(new, dest) else f"  {dest.name} is up to date")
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
    With the plugin in place a copy of the current skill is a second one too, unless other harnesses read that directory. The copy that stood in for the
    plugin goes from there as well."""
    current = set(skill_names())
    second = has_plugin and not _shared(agent, scope, project_dir)
    return _remove_owned(agent, scope, project_dir, dry, lambda entry, marker, skill: second or marker != MARKER or skill not in current or entry.name != skill or (has_plugin and _stands_in(entry) == agent.plugin),
                         " (a second copy, or one of an older version)")


def uninstall_skills(agent: Agent, scope: str, project_dir: Path, dry: bool) -> int:
    return _remove_owned(agent, scope, project_dir, dry, lambda entry, marker, skill: True)


# ------------------------------------------------------------------------------------------------ plugin install (Claude Code, Codex, omp)
ALREADY = re.compile(r"already\s+(exists?|installed|added|registered|configured|enabled|present|up[ -]to[ -]date)|is already|no changes", re.I)
ELSEWHERE = re.compile(r"different source", re.I)                          # Codex: "already added from a different source", which is no success
ABSENT = re.compile(r"not (found|configured|installed)|no such|does not exist", re.I)


def call(cmd: list[str], dry: bool, tolerate_existing: bool = False) -> tuple[int, str]:
    """Run one harness command. -> (exit code, what it said). `tolerate_existing`: "already registered / installed" is success (re-running `dth install` must exit 0)."""
    print("  $ " + shlex.join(cmd))
    if dry:
        return 0, ""
    try:
        result = subprocess.run(cmd, capture_output=True, text=True)
    except OSError as e:
        print(f"    {e}")
        return 1, str(e)
    text = (result.stdout + result.stderr).strip()
    for line in text.splitlines()[-3:]:
        print("    " + line)
    if result.returncode and tolerate_existing and ALREADY.search(text) and not ELSEWHERE.search(text):
        print("    (already there: nothing to do)")
        return 0, text
    return result.returncode, text


def run(cmd: list[str], dry: bool, tolerate_existing: bool = False) -> int:
    return call(cmd, dry, tolerate_existing)[0]


def listing(agent: Agent, *args: str) -> str | None:
    """Output of `<harness> plugin <args>` (read-only), as JSON where the harness has that. None = it could not be read, which is not "nothing is there"."""
    for form in (("--json",), ()) if agent.plugin in ("claude", "codex") else ((),):      # () for a version that does not know --json
        try:
            out = subprocess.run([agent.plugin, "plugin", *args, *form], capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.SubprocessError):
            return None
        if out.returncode == 0:
            return out.stdout
    return None


@dataclass(frozen=True)
class Found:
    """What is known of a plugin or a marketplace in one harness."""
    there: bool | None             # None: the harness could not list, and its config file does not name it
    at: Path | None = None         # the folder: where a marketplace reads from, where a plugin is installed
    remote: bool = False           # a marketplace that is no folder of this computer: somebody added it by hand


def codex_home() -> Path:
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


def plugins_home(agent: Agent) -> Path:
    """Where Claude Code or Codex keeps its plugins and their cache."""
    if agent.plugin == "codex":
        return codex_home() / "plugins"
    return Path(os.environ.get("CLAUDE_CODE_PLUGIN_CACHE_DIR") or Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "plugins")


def _codex_config(name: str) -> Found | None:
    """What Codex keeps under this name. Its lists take the name from the folder of the marketplace, so a name that changed there is in config.toml only."""
    import tomllib

    try:
        data = tomllib.loads((codex_home() / "config.toml").read_text(encoding="utf-8"))
        entry = data.get("plugins" if "@" in name else "marketplaces", {}).get(name)
        if entry is None:
            return None
        local = entry.get("source_type") == "local"
        return Found(True, Path(entry["source"]) if local else None, remote="@" not in name and not local)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def look(agent: Agent, scope: str, name: str) -> Found:
    """Is this plugin (`dth@dth-skills`) or marketplace (`dth-skills`) in the harness, and where?"""
    if agent.plugin == "codex" and (kept := _codex_config(name)):
        return kept
    text = listing(agent, *(("list",) if "@" in name else ("marketplace", "list")))
    if text is None:
        return Found(None)
    try:
        data = json.loads(text)
    except ValueError:
        return _in_text(text, name)
    if isinstance(data, dict):
        data = data.get("installed", data.get("marketplaces"))
    if not isinstance(data, list):
        return Found(None)
    for e in data:
        if isinstance(e, dict) and name in (e.get("id"), e.get("pluginId"), e.get("name")) and e.get("scope", scope) == scope:
            source = e.get("marketplaceSource") or {"sourceType": e.get("source"), "source": e.get("path")}
            at = e.get("installPath") if "@" in name else source["source"] if source["sourceType"] in ("directory", "local") else None
            return Found(True, Path(at) if at else None, remote="@" not in name and not at)
    return Found(False)


def _in_text(text: str, name: str) -> Found:
    for line in text.splitlines():
        if re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", line) and "not installed" not in line:
            at = re.search(r"\s(/.*\S)\s*$", line)                       # omp ends the line of a marketplace with its folder
            return Found(True, Path(at[1]) if at else None)
    return Found(False)


def place_plugin(dry: bool) -> bool:
    """Write the folder that a harness installs the plugin from. -> is it there?"""
    dest = plugin_folder()
    if (dest.exists() or dest.is_symlink()) and owner(dest) is None:
        print(f"  {dest}: exists and was not made by dth, so the plugin has no place. Give it another name, then run: dth install --no-data")
        return False
    if dry:
        print(f"  would write the plugin to {dest}")
        return True
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix=".dth-new-", dir=dest.parent))
        try:
            new = work / dest.name
            for part in MANIFESTS:
                shutil.copytree(PLUGIN_ROOT / part, new / part, ignore=IGNORED)
            shutil.copytree(SKILLS, new / "skills", ignore=IGNORED)
            (new / MARKER).write_text(json.dumps({"skill": PLUGIN}) + "\n", encoding="utf-8")
            print(f"  the plugin in {dest} is " + ("written" if _put(new, dest) else "up to date"))
        finally:
            shutil.rmtree(work, ignore_errors=True)
    except OSError as e:
        print(f"  could not write the plugin to {dest}: {e}. To try again: dth install --no-data")
        return False
    return True


def install_plugin(agent: Agent, scope: str, dry: bool) -> int:
    """The plugin of the old name out, marketplace and plugin of the new one in. -> 0, or 1 when the harness has no working plugin afterwards.

    Running it again is safe: what is there is not added again, an installed plugin is REFRESHED (`refresh_commands`). A refresh that fails is reported
    with the command to run by hand; the plugin stays installed (0).
    """
    folder, key = plugin_folder(), f"{PLUGIN}@{MARKETPLACE}"
    placed = place_plugin(dry)
    old_gone = remove_old_plugin(agent, scope, dry)
    if not placed:
        return 1
    add, enable = plugin_commands(agent, scope, "install")
    failed = False
    market = look(agent, scope, MARKETPLACE)
    if market.there and (market.remote or market.at in (None, folder)):
        print(f"  marketplace {MARKETPLACE} already registered" + (" from an address that somebody chose: it stays as it is" if market.remote else ""))
    else:
        if market.there and agent.plugin != "claude":                     # it names another folder. Claude Code moves it, the others refuse
            run(plugin_commands(agent, scope, "uninstall")[1], dry)
        failed |= bool(run(add, dry, tolerate_existing=True))
    said, there = "", agent.plugin != "omp" and look(agent, scope, key).there      # omp's `install --force` refreshes in place
    if not there:
        code, said = call(enable, dry, tolerate_existing=True)
        failed |= bool(code)
    if there or (there is None and not failed):                            # None: it can have been there before, in an older version
        print(f"  plugin {key} already installed: refreshing it" if there else f"  refreshing the plugin {key}, which can have been there before")
        for cmd in refresh_commands(agent, scope, local=not market.remote):
            code, said = call(cmd, dry, tolerate_existing=True)
            if code:
                print(f"  WARNING: could not refresh the plugin; it may still serve an older version until you run: {shlex.join(cmd)}")
    if dry:
        return int(failed)
    now = _installed_at(agent, scope, said)
    if now.at and not now.at.is_dir():                                     # cut off, or deleted since: once more puts it there
        now = _installed_at(agent, scope, call(enable, dry, tolerate_existing=True)[1])
        if now.at and not now.at.is_dir():
            print(f"  the folder that {agent.label} names for the plugin is not there: {now.at}")
            failed = True
    if now.there is False:
        print(f"  {agent.label} does not list the plugin {key}")
        failed = True
    if failed:
        by_hand = [enable] if market.remote else [add, enable]
        print(f"  the plugin could not be installed. To try again by hand: {' && '.join(shlex.join(c) for c in by_hand)}")
    name_old_copies(agent, now.at, old_gone)
    return int(failed)


def _installed_at(agent: Agent, scope: str, said: str) -> Found:
    """The installed plugin, with the folder that the harness names: Codex says it when it installs, Claude Code in its list."""
    found = look(agent, scope, f"{PLUGIN}@{MARKETPLACE}")
    at = re.search(r"Installed plugin root: (.*\S)", said)
    return Found(found.there, Path(at[1])) if at else found


def remove_old_plugin(agent: Agent, scope: str, dry: bool) -> bool:
    """Remove the plugin and the marketplace of the old name. A harness that cannot list them is asked to remove them by name. -> are they gone?"""
    gone = True
    for name, cmd in zip((f"{OLD_PLUGIN}@{OLD_MARKETPLACE}", OLD_MARKETPLACE), plugin_commands(agent, scope, "uninstall", OLD_PLUGIN, OLD_MARKETPLACE)):
        there = look(agent, scope, name).there
        if there is False:
            continue
        if there is None:
            print(f"  {agent.label} could not list what it has, so the old {name} is removed by its name:")
        code, said = call(cmd, dry)
        if code and there is None and ABSENT.search(said):
            print(f"    (the old {name} was not there)")
        elif code:
            print(f"  WARNING: the old {name} is still there; remove it with: {shlex.join(cmd)}")
            gone = False
    return gone


def name_old_copies(agent: Agent, current: Path | None, old_gone: bool) -> None:
    """Say which copies of earlier versions are left in the plugin cache of the harness, and how large they are. They belong to the harness: dth deletes none."""
    if agent.plugin not in ("claude", "codex"):
        return
    cache = plugins_home(agent) / "cache"
    copies = list((cache / OLD_MARKETPLACE / OLD_PLUGIN).glob("*")) if old_gone else []
    if current:
        copies += [p for p in (cache / MARKETPLACE / PLUGIN).glob("*") if p.resolve() != current.resolve()]
    for copy in sorted(p for p in copies if p.is_dir() and not p.is_symlink()):
        try:
            size = sum(f.lstat().st_size for f in copy.rglob("*") if not f.is_dir())
        except OSError:                                                    # the harness is deleting it just now
            continue
        if size:
            print(f"  an old copy is left in the cache of {agent.label}, {size / 1e6:,.1f} MB, which nothing uses any more: {copy}")


def refresh_commands(agent: Agent, scope: str, *, local: bool = False) -> list[list[str]]:
    """Commands that make an installed `dth@dth-skills` read its source again (marketplace first, then the plugin). `local`: the marketplace is a folder."""
    key, sc = f"{PLUGIN}@{MARKETPLACE}", "user" if scope == "user" else "project"
    if agent.plugin == "claude":
        return [["claude", "plugin", "marketplace", "update", MARKETPLACE], ["claude", "plugin", "update", key, "--scope", sc]]
    if agent.plugin == "codex":
        upgrade = [] if local else [["codex", "plugin", "marketplace", "upgrade", MARKETPLACE]]      # Codex upgrades Git marketplaces only
        return [*upgrade, ["codex", "plugin", "add", key]]
    return []


def plugin_commands(agent: Agent, scope: str, action: str, plugin: str = PLUGIN, marketplace: str = MARKETPLACE) -> list[list[str]]:
    tool, key = agent.plugin, f"{plugin}@{marketplace}"
    sc = "user" if scope == "user" else "project"
    if tool == "claude":
        if action == "install":
            return [["claude", "plugin", "marketplace", "add", str(plugin_folder())], ["claude", "plugin", "install", key, "--scope", sc]]
        return [["claude", "plugin", "uninstall", key, "--scope", sc], ["claude", "plugin", "marketplace", "remove", marketplace]]
    if tool == "omp":
        if action == "install":
            return [["omp", "plugin", "marketplace", "add", str(plugin_folder())], ["omp", "plugin", "install", "--force", "--scope", sc, key]]
        return [["omp", "plugin", "uninstall", "--scope", sc, key], ["omp", "plugin", "marketplace", "remove", marketplace]]
    if action == "install":  # codex
        return [["codex", "plugin", "marketplace", "add", str(plugin_folder())], ["codex", "plugin", "add", key]]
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
            copied = install_skills(agent, scope, pdir, names, dry, instead_of=agent.plugin) if failed else 0
            gone = 0 if target in done else prune_stale(agent, scope, pdir, dry, has_plugin=not failed)
            done.add(target)
            hint = {"claude": "/dth:dth", "codex": "$dth:dth", "omp": "/skill:dth"}[agent.plugin]
            here = f"plugin NOT installed (see above); {f'the skill is a plain copy in {target}, start with `{ROUTER}`' if copied else 'there is no copy of the skill either'}"
            print(f"  -> {here if failed else 'enabled as ' + hint}" + (f"; {gone} stale skill dir(s) removed" if gone else ""))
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
    if plugin:
        remove_plugin_folder(dry)


def remove_plugin_folder(dry: bool) -> None:
    """Remove the folder that the harnesses installed the plugin from, unless one of them still reads it: Codex lists no plugin at all when a folder is missing."""
    folder = plugin_folder()
    if owner(folder) is None:
        return
    users = [a.label for a in AGENTS.values() if a.plugin and _names(a, folder)]
    if users:
        print(f"  {folder} stays: {', '.join(users)} still names it")
        return
    print(f"  {'would remove' if dry else 'remove'} {folder}")
    if not dry:
        _rm(folder)


def _names(agent: Agent, folder: Path) -> bool:
    if agent.plugin == "omp":
        return shutil.which("omp") is not None and str(folder) in (listing(agent, "marketplace", "list") or "")
    try:
        text = (codex_home() / "config.toml" if agent.plugin == "codex" else plugins_home(agent) / "known_marketplaces.json").read_text(encoding="utf-8")
    except OSError:
        return False
    return str(folder) in text or json.dumps(str(folder)) in text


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
            plug = "  plugin: " + {True: "installed", False: "not installed", None: f"unknown ({agent.plugin} plugin list fails)"}[look(agent, "user", f"{PLUGIN}@{MARKETPLACE}").there]
        print(f"{key:15} {len(owned):2} skill dir(s) in {base}{plug}")
