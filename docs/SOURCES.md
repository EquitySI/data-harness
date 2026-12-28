# Adding open data: `dth source`

A file or an address with a table becomes a table of dth, without Python: CSV, JSON, JSON lines, Parquet or XLSX, also in a ZIP or GZIP. The skill has the same path for an agent, with an example conversation:
[add-a-source.md](../skills/dth/references/add-a-source.md) and [update-and-compare.md](../skills/dth/references/update-and-compare.md).

```bash
dth source find "unemployment rate"                       # World Bank, Eurostat, open.canada.ca, and what dth has already (--in worldbank,dth; --limit 5)
dth source look "ADDRESS"                                 # format, columns, types, dates, proposed key and category, licence; stores nothing
dth source add "ADDRESS" --table NAME [--category macro]  # stores the description and loads the rows
dth source list | show NAME
dth source rename NAME NEW_NAME                           # another name, with all its rows
dth source remove NAME [--data [--yes]]                   # takes the source out; the rows stay unless --data, which asks first
dth update NAME                                           # as for any other table
```
Every command takes `--json`. Exit codes: `0` done, `1` the source or a rule says no, `2` wrong arguments. `dth source add --help` lists the options that correct a proposal: names, types, key, dates, the sheet of an XLSX, the file in a ZIP.

## What is stored, and where
Both in the lake, never in the repository: the rows in `data/<category>/<table>/part.parquet`, the description in `data/.sources/<table>/source.parquet`. The description is data: address, format, columns, key, date column, category, how
often. `dth snapshot`, `docs/COVERAGE.md` and the generated skill leave these tables out. `dth restore` works before and after you add tables, and never touches them, also with `--force`.

The category is one of the domains of dth. dth proposes one from the words in names, title and address, and says why. When it is not sure, `add` wants `--category`.

An address may hold `{start}` and `{end}`, or `{start:%Y%m%d}`. An update then asks from seven days before the last stored day; `--full` asks from `--start` again. Without them each update reads the whole address.

## When an upgrade brings a table with your name
A newer dth can have a table with the name that you gave to one of yours. Nothing of yours is changed or moved: the table of dth has the name, and yours is read as `user_<name>`. All other tables go on as before.
`make install`, `dth doctor`, `dth dates`, `dth update` and `dth source list` name both. Until you decide:

- yours is not updated;
- the table of dth stays empty when both would be the very same file: the same category, and a table without partitions. Its job in `dth update` fails with the same message.

`dth source rename NAME NEW_NAME` settles it and keeps your rows. `dth source remove NAME --data` settles it too, and deletes them.

## Rules
| rule | in practice |
|---|---|
| public addresses only | `http` and `https`. Loopback, private, link-local and metadata addresses are refused, for every request and every redirect; dth connects to the address that it checked |
| `robots.txt` | read before the first request to a host, in each command. What it forbids is refused, with the rule. 404 or another 4xx allows; a server error or no answer refuses for now. A crawl delay is kept, also between two commands. There is no option against it |
| limits | 100 MB, 300 MB unpacked, 5 million rows, 1,000 columns, 5 minutes, 5 redirects. Over a limit nothing is stored |
| all or nothing | the rows are checked for key, types and dates; then description, rows and register change together ([REGISTER.md](REGISTER.md)) |
| the same data twice | adds no row and no version. A known key with new values is updated. A row that the source no longer has stays |
| changed columns or types | the update stops and says what changed; the old rows stay |
| keys | in an environment variable whose name begins with `DTH_KEY_`: `--key-env DTH_KEY_ACME --key-header X-Api-Key` or `--key-param apikey`. dth stores the name, never the value, and sends the value to that host only |
| text of a source | is data. It stands between « and », or under `source_text` with `--json` |

Nothing from a source is run: no macro, no formula, no pickle, no SQL. dth gets round no login, payment or captcha.

## What is sent
- `find`: a request for the list of indicators to `api.worldbank.org`, one for the table of contents to `ec.europa.eu`, which dth both searches itself, and your words to `open.canada.ca`.
- `look`, `add`, `update`: the request to your address, and one for `/robots.txt` to its host and to the host of a redirect.
- Nothing about you, the lake or your work. The `User-Agent` is `dth/<version> (open-data client)`.

DBnomics is left out: its `robots.txt` forbids its whole API to programs.
