"""Stand-ins for the `claude` and `codex` commands: they answer `plugin ...` as the real ones do (measured with Claude Code 2.1.354 and codex-cli 0.174.0) and keep
their state in the same files. `test_install_agents.py` compares with the real commands.

What matters here, and differs between the two:
- Claude Code has one marketplace per folder: adding a folder that another marketplace names says "already on disk", exits 0 and adds nothing.
- Codex reads the name of a marketplace from its folder each time. After a `git pull` that renames it, the old one is in config.toml and in no list.
- Codex lists nothing at all, and exits 1, when one marketplace cannot be read. Adding, removing and installing go on working.
- Codex refuses a known marketplace from another folder. Claude Code moves it there.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tomllib
from pathlib import Path


class Agent:
    """`fails`: words of commands that exit 1, such as "marketplace add". `cut_off`: an installed folder is gone at once. `blind`: no list can be read."""

    def __init__(self, home: Path):
        self.home, self.fails, self.cut_off, self.blind, self.calls = home, set(), False, False, []
        self.root.mkdir(parents=True, exist_ok=True)

    def __call__(self, args: list[str]) -> tuple[int, str, str]:
        self.calls.append(" ".join(args))
        words = " ".join(a for a in args if not a.startswith("-"))
        if any(words.startswith(f) for f in self.fails):
            return 1, "", "network down"
        args = [a for a in args if a != "--json"]
        if args[-1] == "list":
            if self.blind or self.unreadable():
                return 1, "", "Error: failed to load marketplace(s): `other`: marketplace root does not contain a supported manifest"
            return 0, json.dumps(self.markets() if args[0] == "marketplace" else self.plugins()), ""
        verb = "_".join(args[:2]) if args[0] == "marketplace" else args[0]
        return getattr(self, verb)(args[2] if args[0] == "marketplace" else args[1])

    def unreadable(self) -> bool:
        return False

    def put(self, source: Path, key: str) -> Path:
        plugin, market = key.split("@")
        folder = self.root / "plugins" / "cache" / market / plugin / json.loads((source / self.manifest).read_text())["version"]
        shutil.rmtree(folder, ignore_errors=True)
        shutil.copytree(source, folder)
        if self.cut_off:
            shutil.rmtree(folder)
        return folder


class Claude(Agent):
    manifest = ".claude-plugin/plugin.json"

    def __init__(self, home: Path):
        self.root = home / ".claude"
        super().__init__(home)

    def _read(self, name: str) -> dict:
        try:
            return json.loads((self.root / "plugins" / name).read_text())
        except OSError:
            return {}

    def _write(self, name: str, data: dict) -> None:
        (self.root / "plugins").mkdir(exist_ok=True)
        (self.root / "plugins" / name).write_text(json.dumps(data))

    known, have = property(lambda self: self._read("known_marketplaces.json")), property(lambda self: self._read("installed_plugins.json"))

    def markets(self):
        return [{"name": n, "source": m["source"], "path" if m["source"] == "directory" else "repo": m["at"]} for n, m in self.known.items()]

    def plugins(self):
        return [{"id": k, "scope": "user", "installPath": at} for k, at in self.have.items()]

    def marketplace_add(self, source):
        name, known = json.loads((Path(source) / ".claude-plugin" / "marketplace.json").read_text())["name"], self.known
        for other, m in known.items():
            if m["at"] == source:
                return 0, f"Marketplace '{other}' already on disk — declared in user settings", ""
        self._write("known_marketplaces.json", known | {name: {"source": "directory", "at": source}})
        return 0, f"Successfully added marketplace: {name}", ""

    def marketplace_remove(self, name):
        if name not in self.known:
            return 1, "", f"Failed to remove marketplace: Marketplace '{name}' not found"
        self._write("known_marketplaces.json", {n: m for n, m in self.known.items() if n != name})
        self._write("installed_plugins.json", {k: at for k, at in self.have.items() if not k.endswith("@" + name)})
        return 0, "removed", ""

    def marketplace_update(self, name):
        return 0, "updated", ""

    def install(self, key):
        market = self.known.get(key.split("@")[1])
        if not market:
            return 1, "", f'Failed to install plugin "{key}": No marketplace by that name has been added.'
        if key in self.have and Path(self.have[key]).is_dir():
            return 0, f'Plugin "{key}" is already installed', ""
        self._write("installed_plugins.json", self.have | {key: str(self.put(Path(market["at"]), key))})
        return 0, "installed", ""

    def update(self, key):
        source = Path(self.known[key.split("@")[1]]["at"])
        if json.loads((source / self.manifest).read_text())["version"] != Path(self.have[key]).name:
            self._write("installed_plugins.json", self.have | {key: str(self.put(source, key))})
        return 0, "already at the latest version", ""

    def uninstall(self, key):
        if key not in self.have:
            return 1, "", f'Plugin "{key}" not found in installed plugins'
        self._write("installed_plugins.json", {k: at for k, at in self.have.items() if k != key})      # the folder in the cache stays
        return 0, "uninstalled", ""


class Codex(Agent):
    manifest = ".codex-plugin/plugin.json"

    def __init__(self, home: Path):
        self.root = home / ".codex"
        super().__init__(home)

    def _read(self) -> tuple[dict, dict]:
        try:
            data = tomllib.loads((self.root / "config.toml").read_text())
        except OSError:
            data = {}
        return data.get("marketplaces", {}), data.get("plugins", {})

    def _write(self, known: dict, have: dict) -> None:
        text = "".join(f'[marketplaces.{n}]\nsource_type = {json.dumps(m["source_type"])}\nsource = {json.dumps(m["source"])}\n\n' for n, m in sorted(known.items()))
        (self.root / "config.toml").write_text(text + "".join(f'[plugins."{k}"]\nenabled = true\n\n' for k in sorted(have)))

    known, have = property(lambda self: self._read()[0]), property(lambda self: self._read()[1])

    @staticmethod
    def _name(source: str) -> str | None:
        try:
            return json.loads((Path(source) / ".agents" / "plugins" / "marketplace.json").read_text())["name"]
        except (OSError, ValueError):
            return None

    def unreadable(self) -> bool:
        return any(m["source_type"] == "local" and self._name(m["source"]) is None for m in self.known.values())

    def _shown(self) -> dict[str, dict]:
        return {self._name(m["source"]) if m["source_type"] == "local" else n: m for n, m in reversed(sorted(self.known.items()))}

    def markets(self):
        return {"marketplaces": [{"name": n, "root": m["source"], "marketplaceSource": {"sourceType": m["source_type"], "source": m["source"]}} for n, m in self._shown().items()]}

    def plugins(self):
        return {"installed": [{"pluginId": k, "installed": True} for k in self.have if k.split("@")[1] in self._shown()], "available": []}

    def marketplace_add(self, source):
        name, known = self._name(source), self.known
        if name is None:
            return 1, "", "Error: marketplace root does not contain a supported manifest"
        if known.get(name, {"source": source})["source"] != source:
            return 1, "", f"Error: marketplace '{name}' is already added from a different source; remove it before adding this source"
        self._write(known | {name: {"source_type": "local", "source": source}}, self.have)
        return 0, f"Added marketplace `{name}` from {source}.", ""

    def marketplace_remove(self, name):
        if name not in self.known:
            return 1, "", f"Error: marketplace `{name}` is not configured or installed"
        self._write({n: m for n, m in self.known.items() if n != name}, self.have)
        return 0, f"Removed marketplace `{name}`.", ""

    def marketplace_upgrade(self, name):
        if self.known[name]["source_type"] == "local":
            return 1, "", f"Error: marketplace `{name}` is not configured as a Git marketplace"
        return 0, "upgraded", ""

    def add(self, key):
        market = self._shown().get(key.split("@")[1])
        if not market:
            return 1, "", "Error: marketplace is not configured"
        if market["source_type"] == "local":
            folder = self.put(Path(market["source"]), key)
        else:
            folder = self.root / "plugins" / "cache" / "dth-skills" / "dth" / "from-git"
            folder.mkdir(parents=True, exist_ok=True)
        self._write(self.known, self.have | {key: {}})
        return 0, f"Added plugin.\nInstalled plugin root: {folder}", ""

    def remove(self, key):
        plugin, market = key.split("@")
        shutil.rmtree(self.root / "plugins" / "cache" / market / plugin, ignore_errors=True)
        self._write(self.known, {k: v for k, v in self.have.items() if k != key})
        return 0, "Removed plugin.", ""


KINDS = {"claude": Claude, "codex": Codex}


def fake_run(agents: dict[str, Agent]):
    """A `subprocess.run` that knows only these agents."""
    def run(cmd, **kw):
        assert cmd[1] == "plugin", cmd
        code, out, err = agents[cmd[0]](list(cmd[2:]))
        return subprocess.CompletedProcess(cmd, code, out, err)
    return run


def write_repo(top: Path, name: str = "dth", market: str = "dth-skills", version: str = "0.5.0") -> Path:
    """A checkout as an agent sees it: the manifests, the skill, and the copy of the data beside them."""
    for path, text in {
        ".claude-plugin/marketplace.json": json.dumps({"name": market, "plugins": [{"name": name, "source": "./"}]}),
        ".claude-plugin/plugin.json": json.dumps({"name": name, "version": version}),
        ".codex-plugin/plugin.json": json.dumps({"name": name, "version": version, "skills": "./skills/"}),
        ".agents/plugins/marketplace.json": json.dumps({"name": market, "plugins": [{"name": name}]}),
        ".agents/skills/dth-coding/SKILL.md": "---\nname: dth-coding\n---\n",
        ".omp-plugin/marketplace.json": json.dumps({"name": market}),
        "skills/dth/SKILL.md": f"---\nname: dth\n---\n{version}",
        "snapshot/prices.bin": "the data",
    }.items():
        (top / path).parent.mkdir(parents=True, exist_ok=True)
        (top / path).write_text(text)
    return top
