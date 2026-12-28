---
name: dth-contributing
description: >-
  How a change of dth becomes a pull request: which documents and generated files belong to it,
  commit titles, what must never be in this public repository, data snapshots. Open it before you
  change a document, commit, push, or open or update a pull request.
---

# From a change to a pull request

## What belongs to the same change
| you changed | also change |
|---|---|
| a table spec or a source | `dth skills generate`; for a new table also `README.md` and `docs/SKILLS.md`, which list every one |
| a command, an option or a variable | `docs/CLI_AND_DAEMON.md`, for a variable also `.env.example` |
| how a person installs, upgrades or removes dth | `INSTALL.md`; other pages link to it |
| how an agent uses dth | `skills/dth/` |
| a rule, folder or command for work on dth | `AGENTS.md`, or the skill in `.agents/skills/` that has it |
| the register or its database | `docs/REGISTER.md` |
| data that was wrong and is repaired | `docs/DATA_QUALITY_LOG.md` and the `caveats` of the spec |

A skill is for users (`skills/`) or for developers (`.agents/skills/`), never in both places.

## Public repository
- No credential, personal path, name of a computer, private address or pasted output that has one, in a file, a commit, an issue or a pull request.
- No data in git, except `snapshot/` written by `make snapshot`. No raw documents, no database.
- No study, model or result of a project that uses dth.

## Commits and the pull request
- A branch from the newest `main`, and a pull request to `main`. Nobody pushes to `main`.
- Title: `<type>(<id>): <what changes>`, such as `fix(dth-12): keep the last bar of a delisted share`. `Closes #<issue>` in the text.
- Run the tests of what you changed and `dth validate` after a change of data ([dth-testing](../dth-testing/SKILL.md)). Say in the text what you ran and what you did not.
- A snapshot is its own commit, occasionally and by a maintainer ([docs/SNAPSHOT.md](../../../docs/SNAPSHOT.md)).
