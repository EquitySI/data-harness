---
name: dth-coding
description: >-
  How to write or change code, a table spec or a source of dth: adding a dataset or a source, the
  rules for time columns and real data, writing to the lake, lazy imports, the old names. Open it
  before you change anything in src/, catalog/ or web/.
---

# Change the code or the catalog

The rules in [AGENTS.md](../../../AGENTS.md) come first. This page says how to meet them.

## Add a source or a table
1. **Probe first**: no login, a stable address, terms that allow it. Without a free real source the table is not created.
2. `src/dth/sources/<name>.py`: one function per dataset, which returns a Polars DataFrame in catalog column names. Use `sources.http.get` (retries, user agent).
   Declare a new credential in `catalog/sources.yaml` (`env:`); a variable exists only for a source that needs an account.
3. `catalog/sources.yaml`: address, terms, cadence and the `trust` tier: official, institutional, aggregator or community. Prefer the producer of the number.
4. A new shape: new columns in `catalog/columns.yaml` first, then `catalog/tables/<table>.yaml` with grain, columns, `time:`, `caveats`, `checks`, `fks` and the domain group.
5. Register a job in `refresh.JOBS`. It calls `store.write_table(table, df, mode="upsert")`, which casts to the spec, refuses unknown columns and duplicate keys, and sorts.
6. `dth refresh <table> && dth validate && dth stats`, and a test for the parser.
7. Write the caveats you learned into the spec and the hand-written part of `skills/dth/references/domains/<group>.md`, then `dth skills generate`. A dataset never gets its own skill.

Tickers only: one line in `catalog/universes/*.yaml`. Documents: [ingest-and-extract](../../../skills/dth/references/ingest-and-extract.md).

## Time
- `date` is the day a row is about, `effective_date` when a fact starts to apply, `available_at` when the public could know it (UTC), `snapshot_date` when a snapshot was taken.
- Timestamps are UTC without a zone, in milliseconds. A download time is never stored as one of these four.
- Slow facts are joined on `effective_date` or `available_at`. [point-in-time](../../../skills/dth/references/point-in-time.md) has the rule of every table.

## Write to the lake
- Only through `store.write_table` inside a job, or `dth ingest-staged`. Both run in a commit unit, so a dataset changes completely or not at all.
- A job that fails raises. It does not return a part of the data as if it were everything.
- Do not repair vendor values. When rows must be dropped, log how many and say so in `docs/DATA_QUALITY_LOG.md`.
- A change to `commit`, `staging`, `versions`, `register`, `database` or the removal rules of `install` touches a rule in `logic.json`: see [dth-testing](../dth-testing/SKILL.md).

## Commands and variables
- A new command goes into `cli.py` with its imports inside the branch, and into the table of [docs/CLI_AND_DAEMON.md](../../../docs/CLI_AND_DAEMON.md). `daemon.py` lists it as served or as bypass; one that writes, waits for input or opens the database is bypass.
- A daemon that fails never changes a result: the command runs in its own process.
- Read variables with `env.get("NAME")`: `DTH_NAME`, then the old `DH_NAME`. The database variables are read only in `database.py`. New ones also go into `.env.example`.
- An error for the user is one line on stderr, without a password. `--json` output is a contract: do not rename, drop or reuse a field.
- The old names (`dh`, `data_harness`, `DH_*`, `~/.cache/equitysi-dh`) keep working. Do not use them in new code.
