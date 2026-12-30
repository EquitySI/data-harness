# Install, check, upgrade and remove dth

For Linux and macOS, on Windows in WSL. The same steps upgrade an older version, also one that was called data-harness.

| you want | go to |
|---|---|
| your coding agent to do it | [the text for an agent](#for-a-coding-agent) |
| to do it yourself | [Install](#install), [Check](#check) |
| only the package, for another tool or an image | [Without the data](#without-the-data) |
| data that dth does not have | [Add a source](#add-a-source) |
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
2. the skill `dth` in every coding agent it finds. It takes skills from `skills/` only. Claude Code, Codex and oh-my-pi get it as a plugin, from the small folder `~/.lazyquant/dth-plugin`. Without an agent on the computer the rest is installed all the same; when you have one, `dth install --no-data` places the skill;
3. the data in `~/.lazyquant/dth`, from the copy in the repository. Was it stopped, run it again: it goes on with what is missing. A lake with other data stays as it is, and so does a table that you added.

| to | run |
|---|---|
| leave out the data | `make install SKIP_DATA=1`; `dth restore` unpacks it later, also when you have added sources by then |
| choose the agents (`dth agents` lists them) | `make install AGENT=claude,codex` |
| see what would happen to the skills | `dth install --dry-run` |
| put the skill into one project only | `dth install --no-data --no-plugin --scope project --project-dir PATH` |

When `dth` is not found afterwards, add the folder that `make install` names to `PATH`. Restart your agent, so that it reads the skill.

When an agent does not take the plugin, `make install` does the rest, ends with an error, names the commands to run and leaves the skill as a plain copy, so your agent has it all the same. `dth install --no-data` tries it again.

### Without the data
The source archive of GitHub has the code, the catalog and the skill, but not the copy of the data: less than 1 MB instead of gigabytes. Another tool or an image can install the package from it:
```bash
uv tool install https://github.com/lazyquant-org/dth/archive/refs/heads/main.tar.gz
```
`dth restore` needs a clone. Without one, `dth update` downloads the data, or `DTH_HOME` names a folder that has it.

### The dashboard in Docker
`make up` makes `~/.lazyquant/dth` and `~/.lazyquant/db` as you and starts the container, which sees these two folders only ([docs/DASHBOARD.md](docs/DASHBOARD.md)). Plain `docker compose up` stops with an error when one of them is not there.

The dashboard, in Docker and with `dth web`, answers on this computer only. **Upgrading from a version that was open to your network?** `DTH_HOST=0.0.0.0 make up` opens it again. It has no login, and starting an update from the page is then off unless you add `DTH_WEB_UPDATES=1`. A dashboard that you open at another name than `localhost` or an address needs that name in `DTH_PUBLISHED_HOST` ([docs/DASHBOARD.md](docs/DASHBOARD.md#the-names-it-answers-at)).

## Add a source
Data that dth does not have, from a file or an address with a table in it, becomes a table like the others:
```bash
dth source look "ADDRESS"
dth source add "ADDRESS" --table NAME
dth update NAME
```
A source that needs a key: put the key into a variable whose name begins with `DTH_KEY_`, such as `DTH_KEY_ACME`, and add `--key-env DTH_KEY_ACME --key-header X-Api-Key`. dth stores the name, never the key. [docs/SOURCES.md](docs/SOURCES.md) has the rules and every option; your agent can do all of it.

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

A table that you added keeps its rows. When the newer version has a table of the same name, `make install` and `dth doctor` name both and the command that settles it ([docs/SOURCES.md](docs/SOURCES.md#when-an-upgrade-brings-a-table-with-your-name)).

**From data-harness.** Run `git remote set-url origin https://github.com/lazyquant-org/dth` first, then the same three commands. The new skill replaces the old one, and only what an older version installed is removed. An old copy of several gigabytes can be left in the plugin cache of your agent: `make install` names it with its size, and you can delete it. A lake in `~/.cache/equitysi-dh` is used where it is. `dh`, `import data_harness` and the `DH_*` variables still work.

## Remove
| to remove | run |
|---|---|
| the command and the skill, and keep the data | `dth uninstall --keep-data` |
| the data too, after a question | `dth uninstall` |
| the same without a question | `make uninstall` |

The folder `~/.lazyquant/dth-plugin` goes with the skill, unless an agent still names it. No database is removed: `dth doctor` names the one in use. The folder of the repository stays; delete it yourself.
