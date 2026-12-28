# The data snapshot

The repository carries a copy of the lake in `snapshot/`, so a fresh `make install` has data in seconds instead of hours of downloading.

## Why it looks the way it does
- Git hosts reject files over 100 MB, and the largest Parquet partitions are 100-300 MB. So the **snapshot** (not the lake) is chunked.
- The lake in `~/.lazyquant/dth/data` stays plain, un-chunked Parquet (zstd, hive-partitioned). Only `snapshot/` is compressed and split.
- Each Parquet file is gzip-compressed **on its own and deterministically** (fixed header, no timestamp) and split into chunks of at most 90,000,000 bytes:
  `snapshot/<domain>/<table>/market=<m>/part.parquet.gz.000`, `.001`, ...
- A file that did not change since the last snapshot produces identical bytes, so git stores its chunks once. A data update only adds the chunks of the partitions that changed.
- `snapshot/MANIFEST.json` lists every file with its sha256 and every chunk with size and sha256, plus row count and the last data date.
  `.gitattributes` marks `snapshot/**` as binary, and keeps it out of the source archive (`git archive`, and the one of GitHub): only a clone has the data.

## Use it
```bash
dth snapshot --info        # what the repository's snapshot contains (files, chunks, size, date)
make install              # unpacks what is missing when nothing would be replaced (downloads only if the repo has no snapshot)
dth restore                # the same without the rest of the installation; refuses if a table of dth has other data
dth restore --force        # replaces other data in the tables of dth with the snapshot
dth update                 # then bring it from the snapshot date to today
```
`dth restore` verifies every chunk checksum while reading and the sha256 of every restored file, puts one table after the other into the lake, each together with its entry in the [register](REGISTER.md), and rebuilds `stats.json`.
A corrupt or partial clone fails with the name of the bad chunk; the tables before it stay.

| the lake has | `dth restore` | with `--force` |
|---|---|---|
| nothing, or only tables that you added | unpacks the snapshot | the same |
| a part of the snapshot, after a stop | skips each file whose checksum is right, writes the others | the same |
| other data in a table of dth: updated, or a market that the snapshot does not have | refuses and changes nothing | replaces the files that the snapshot has; the others stay |
| a table that you added ([SOURCES.md](SOURCES.md)), or a folder that dth does not know | never touches it | never touches it |

A table that you added under a name that the snapshot has too stays yours: that table of the snapshot is left out, and the command says so. The snapshot is taken as collected on the day it was made, which `dth dates` shows.

## Make a new snapshot (maintainers)
```bash
dth update && dth validate      # 0 errors required
make snapshot                 # = dth snapshot: rewrites only changed files, deletes chunks of files that left the lake
git add snapshot && git commit -m "Data snapshot <date>" && git push
```
Current snapshot: 449 files, 460 chunks, 2,140 MB (raw 2,148 MB: Parquet is already zstd-compressed, so gzip gains almost nothing; it is there for the chunking), data up to 2026-11-10, 173,048,436 rows.

## Limits to plan for
- **Repository growth.** The big equity partitions change on most updates (new bars are appended), so a new snapshot adds roughly 0.3-1 GB of git history. Snapshot occasionally (monthly or quarterly), not daily; `dth update` is the way to stay current.
- **Pushing.** GitHub rejects a single push over 2 GB and a file over 100 MB. Push a large snapshot in parts: commit part of `snapshot/`, push it to a temporary
  branch, commit the rest, push, then fast-forward `main` and delete the temporary branch.
- **Clone size.** A clone downloads the whole history of `snapshot/`. For a quick look use `git clone --depth 1`.
- Never edit files in `snapshot/` by hand; the manifest checksums will reject them.
