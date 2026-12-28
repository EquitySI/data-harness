# Install, check, upgrade and remove dth

For Linux and macOS, on Windows in WSL. The same steps upgrade an older version, also one that was called data-harness.

| you want | go to |
|---|---|
| your coding agent to do it | [the text for an agent](#for-a-coding-agent) |
| to do it yourself | [Install](#install), [Check](#check) |
| a newer version | [Upgrade](#upgrade) |
| to get rid of it | [Remove](#remove) |

## For a coding agent
Give this to your agent:
```text
Install dth, the market data lake, and its skill for coding agents, or upgrade them if they are there.

Follow this page step by step: https://github.com/lazyquant-org/dth/blob/main/INSTALL.md
If `dth doctor` or `dh doctor` works already, begin with the part "Upgrade".

- Get dth only from https://github.com/lazyquant-org/dth. No sudo, and no download that is piped into a shell.
- Ask me in which folder the repository goes, and before a download of several gigabytes.
- Never delete or move a data lake or a database, and never run an uninstall command, unless I ask for that.
- If a skill folder is skipped because dth did not install it, leave it and tell me.
- Do the part "Check". Then tell me the version, the folder of the data, which agents have the skill, and what did not work.
```

## Install
You need `git`, `make` and [uv](https://docs.astral.sh/uv/). The repository carries a copy of the data, so the clone is several gigabytes; `--depth 1` leaves out its history.
```bash
git clone --depth 1 https://github.com/lazyquant-org/dth
cd dth
make install
```
`make install` does three things, and running it again is safe:
1. the command `dth` (and `dh`, its old name), which runs from this folder: keep the folder;
2. the skill `dth` in every coding agent it finds. It takes skills from `skills/` only;
3. the data in `~/.lazyquant/dth`, from the copy in the repository. A lake that is there already stays as it is.

| to | run |
|---|---|
| leave out the data | `make install SKIP_DATA=1` |
| choose the agents (`dth agents` lists them) | `make install AGENT=claude,codex` |
| see what would happen to the skills | `dth install --dry-run` |
| put the skill into one project only | `dth install --no-data --no-plugin --scope project --project-dir PATH` |

When `dth` is not found afterwards, add the folder that `make install` names to `PATH`. Restart your agent, so that it reads the skill.

## Check
```bash
dth --version
dth doctor
dth dates
```
`dth doctor` prints the folder of the data, the database of the [register](docs/REGISTER.md) and the agents that have the skill. `dth dates` lists up to which day each table is covered. In your agent the skill is `/dth:dth` (Claude Code), `$dth:dth` (Codex), `/skill:dth` (oh-my-pi) or `dth` (the others).

## Upgrade
In the folder of the repository:
```bash
git pull --ff-only
make install
dth update
```
`make install` refreshes the command and the skill in every agent, and changes no data. `dth update` then loads what is new since the last update; `dth update --plan` first says how long that usually takes.

**From data-harness.** Run `git remote set-url origin https://github.com/lazyquant-org/dth` first, then the same three commands. The new skill replaces the old one, and only what an older version installed is removed. A lake in `~/.cache/equitysi-dh` is used where it is. `dh`, `import data_harness` and the `DH_*` variables still work.

## Remove
| to remove | run |
|---|---|
| the command and the skill, and keep the data | `dth uninstall --keep-data` |
| the data too, after a question | `dth uninstall` |
| the same without a question | `make uninstall` |

No database is removed: `dth doctor` names the one in use. The folder of the repository stays; delete it yourself.
