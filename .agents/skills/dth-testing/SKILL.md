---
name: dth-testing
description: >-
  How to test and check dth: which tests exist and which need a lake, tools or a server, testing
  without touching the real home, PostgreSQL, the data quality gate, the logic gate, what CI runs.
  Open it before you write or change a test or run the checks before a pull request.
---

# Test and check dth

## Run
```bash
uv sync --extra dev
uv run pytest -q tests/test_store.py          # the tests of what you changed
uv run pytest -q                              # all
dth validate                                  # the quality gate of a real lake: no ERROR before and after a change of data
```
| tests | need |
|---|---|
| most | nothing: a temporary lake (`lake` in `tests/conftest.py`) and a register of their own |
| `test_lake.py` and some of the API, terminal and web tests | a real lake; without one they skip themselves |
| `test_packaging.py`, `test_rename.py` | `uv`, and the network for the packages of a new environment |
| `test_install_agents.py` | `DTH_TEST_AGENTS=1` and the real `claude` and `codex` commands; CI skips it |
| `test_pdf_preprocess.py` | `pdftoppm`, `tesseract` with `osd`, `anymd` |

## Rules for a test
- No test reads or writes the home of the person who runs it. A test of `dth install`, `dth uninstall` or the command as a process sets `HOME` to a temporary folder and clears `DTH_*`, `DH_*`, `DATABASE_*`, `POSTGRES_*` and the config folders of the harnesses.
- A test that starts a daemon gives it a folder of its own and stops only that one.
- No network in a test of a source: give the parser a small saved answer. `tests/fake_yahoo.py` answers the real yfinance.
- Fix the code, not the check. Do not skip, weaken or delete a test to get a pass.

## The register on PostgreSQL
CI runs these with both backends. Here, only with a throwaway server that you remove afterwards: the tests make and drop the schema `dth`.
```bash
DATABASE_BACKEND=postgres DATABASE_DSN=postgresql://... uv run pytest -q tests/test_register.py tests/test_database_settings.py tests/test_dates_cli.py tests/test_commit_rules.py
```

## Risky logic
`logic.json` has the rules for updates, versions, the choice of the database, what install and uninstall may do, added sources, their names after an upgrade, the restore, what an update did not get, and rows that are no prices. Each has a property test in `tests/test_commit_rules.py`, `test_database_settings.py`, `test_register.py`, `test_install_rules.py`, `test_source_rules.py`, `test_update_rules.py` or `test_snapshot_restore.py`; `logic/tla/` has the model of an interrupted update. `LOGIC_CASES=<n>` sets the number of random cases.
Never weaken a rule to get a pass. After a change on purpose, record the saved runs again and say in the pull request which rule changed.

## What CI runs
`.github/workflows/ci.yml`: all tests on Python 3.11 and 3.13, the PDF tests, the wheel in a new environment, the register on PostgreSQL, and the build of the dashboard (`npm run typecheck`, `npm run build` in `web/`). It has no lake, so run `dth validate` yourself after a change of data.
