"""Skill generator: ONE skill, `skills/dth/`, whose references and scripts are built from the catalog.

    skills/dth/SKILL.md                         hand-written entry + a generated summary block (between the dth:generated markers)
    skills/dth/references/<guide>.md            hand-written workflow guides (point-in-time, conventions, loading-and-panels, ...)
    skills/dth/references/point-in-time.md      ... + a generated look-ahead / PIT risk matrix of EVERY table
    skills/dth/references/domains/<group>.md    hand-written domain guidance + generated per-table docs (PIT block, column dictionary)
    skills/dth/references/sources.md            every source: origin, terms, cadence, trust, credentials, tables (fully generated)
    skills/dth/scripts/{update,retrieve,describe,validate}.py   stdlib-only wrappers around `dth` (fully generated)

`dth skills generate` rewrites the generated parts; `stale()` (tested) lists what differs. A new dataset = a table spec whose `skills:`
names a domain group: it lands in that group's reference file, the PIT matrix and the summary without any new skill.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from .paths import CATALOG_DIR, IS_CHECKOUT, PLUGIN_ROOT, SKILLS_DIR
from .schema import TableSpec, catalog_specs

SKILL_NAME = "dth"
SKILL_DIR = SKILLS_DIR / SKILL_NAME
START, END = "<!-- dth:generated:start -->", "<!-- dth:generated:end -->"

# Domain groups: `dth update --domain <group>` (alias `--skill <group>`) and references/domains/<group>.md.
DOMAIN_GROUPS = ["equities", "indices-etf-factors", "market-structure", "commodities", "fx-crypto", "macro", "fundamentals", "vietnam-market", "events-text"]
DATA_SKILLS = DOMAIN_GROUPS   # backward-compatible name (updater, external callers)
INSTRUMENTS = "instruments"   # reference file for the tables no domain group lists (the instrument master)
REFERENCE_GROUPS = DOMAIN_GROUPS + [INSTRUMENTS]
GUIDES = ["point-in-time", "conventions", "loading-and-panels", "catalog-and-validation", "ingest-and-extract", "pdf-understand", "add-a-source", "update-and-compare"]
SCRIPTS = ["update", "retrieve", "describe", "validate"]

# Where each name a table spec's `skills:` may use (the old skill names) is documented now, relative to skills/dth/.
REFERENCE_OF = {
    "manager": "SKILL.md",
    "catalog": "references/catalog-and-validation.md",
    "validate": "references/catalog-and-validation.md",
    "load": "references/loading-and-panels.md",
    "panel": "references/loading-and-panels.md",
    "conventions": "references/conventions.md",
    "point-in-time": "references/point-in-time.md",
    "ingest": "references/ingest-and-extract.md",
    "extract": "references/ingest-and-extract.md",
    "pdf-understand": "references/pdf-understand.md",
    **{g: f"references/domains/{g}.md" for g in REFERENCE_GROUPS},
}


def reference_for(name: str) -> str | None:
    """The file (relative to skills/dth/) that documents a topic named in a table spec's `skills:`."""
    return REFERENCE_OF.get(name)


def sources() -> dict[str, dict]:
    return yaml.safe_load((CATALOG_DIR / "sources.yaml").read_text())


def primary_group(s: TableSpec) -> str:
    """The domain group whose reference file documents the table in full."""
    return next((x for x in s.skills if x in DOMAIN_GROUPS), INSTRUMENTS)


def tables_of(group: str, primary_only: bool = False) -> list[TableSpec]:
    if group == INSTRUMENTS:
        out = [s for s in catalog_specs().values() if primary_group(s) == INSTRUMENTS]
    else:
        out = [s for s in catalog_specs().values() if group in s.skills and (not primary_only or s.skills[0] == group)]
    return sorted(out, key=lambda s: (s.domain, s.id))


def update_tables(group: str) -> list[str]:
    """Tables `dth update --domain <group>` refreshes: those where the group is listed first (owning) and that have a live refresh."""
    return [s.id for s in tables_of(group, True) if (s.raw.get("refresh") or {}).get("mode") in ("live", "mixed", "derived") and s.id not in
            {"instruments", "fundamental_concepts", "macro_series_meta", "classification_nodes", "ownership_network_nodes"}]


# ------------------------------------------------------------------------------------------------ look-ahead / point-in-time
HELPER = {"fundamental_facts": "dth.fundamentals_asof(panel, facts, concepts=[...], basis=...)", "free_float": "dth.free_float_asof(panel, ff, index=..., mode='applied')"}

# Table-specific look-ahead traps (each one a past bug or a documented caveat). Shown next to the warnings derived from the table spec.
LOOKAHEAD: dict[str, list[str]] = {
    "equity_ohlcv_1d": [
        "`adj_close` is adjusted with FUTURE dividends/splits: fine for returns, never for absolute price filters (use `close` for 'price > 5', limit hits).",
        "Universes are today's listings: survivorship bias outside vn (vn keeps delisted tickers, `instruments.status='delisted'`).",
        "A signal at the close of `date` trades at the next session at the earliest. vn prices are thousand VND, vendor-adjusted, no `adj_close`.",
    ],
    "etf_ohlcv_1d": ["The ETF list is today's (closed ETFs are absent). `adj_close` embeds later distributions: use it for returns only."],
    "index_ohlcv_1d": ["Asian indices close before European and US ones on the same `date`: shift the later market by one day before same-day signals."],
    "fx_ohlcv_1d": ["Yahoo FX has no true close time (`close` can sit outside [low, high]): close-to-close daily moves only, no intraday logic."],
    "crypto_ohlcv_1d": ["`date` is the UTC day (a 'Friday close' is 00:00 UTC Saturday). Only coins listed today (dead coins are absent: survivorship)."],
    "crypto_funding_8h": ["A funding rate is known at its settlement instant (`available_at`): trade after it, never before."],
    "corporate_actions": ["`date` is the ex-date; the announcement time is not stored, so a dividend/split is not usable as 'known' before its ex-date."],
    "capital_events": ["Future-dated PLANNED events exist: filter `actual_date IS NOT NULL` for executed events; `available_at` is the disclosure date."],
    "index_membership": [
        "Outside vn only the CURRENT list exists (one snapshot from the first refresh): a backtest that starts earlier is survivorship-biased.",
        "Take the latest snapshot with `effective_date <= t` AND `available_at <= t`.",
    ],
    "index_weights": ["Dated snapshots that start at your first refresh: join on `effective_date`; never backfill a past date with today's weights."],
    "index_rebalance_events": ["Trade an announced change only from `available_at`; the change applies from `effective_date`."],
    "share_structure": ["One snapshot per refresh: join on `snapshot_date`; never backfill a past date with today's shares, float or foreign room."],
    "classification": ["Today's classification only (no history): sector labels in a backtest leak the present (sector changes, survivors)."],
    "classification_nodes": ["Static code dictionary; describes today's scheme."],
    "instruments": [
        "Current metadata (name, sector, exchange, status, listing): selecting a historical universe from it is survivorship / look-ahead.",
        "vn keeps delisted tickers (`status='delisted'`, ~450); other markets list only what exists today.",
    ],
    "free_float": [
        "Join on `effective_date`, NEVER on a scrape/retrieval time (the legacy `time` column was the 2026-10-12 scrape time for 22% of rows; it is gone).",
        "Usable only from `max(effective_date, available_at date)`: ~2% of notices (795) were published AFTER their effective date (up to 91 days). `dth.free_float_asof(mode='applied')` does this; do not hand-roll.",
        "`available_at` is the notice publication (~14 days before effective); null = archived document -> assume `effective_date`. `mode='known'` = the factor announced but not yet in force (trade the announcement).",
        "Key is `(index, symbol, effective_date)`: the factor depends on the index you replicate; a symbol missing from the snapshot in force is not a member.",
    ],
    "fundamental_facts": [
        "NEVER join on `period_end`: the quarter's numbers are not known at quarter end. Use `available_at` via `dth.fundamentals_asof`.",
        "us: `available_at` = SEC acceptance time. vn: vendor `createdDate` only when it falls 0-150 days after `period_end` (sources/vnd.py; the catalog column note says 0-120), else null -> `period_end + 45d` (quarter) / `+ 90d` (year). cn/hk: Eastmoney UPDATE_DATE/NOTICE_DATE where plausible; jp/gb/de (Yahoo): always null -> 45d / 90d lag.",
        "Restatements: `revised_at > available_at` means the stored value is a LATER vintage; strict PIT uses `max(available_at, revised_at)` or an extra quarter of lag.",
        "US Q4 is not filed standalone: Q4 = FY - (Q1+Q2+Q3), available only at the 10-K time. Pick ONE `basis` (vn QUARTER / ANNUAL; QUARTER2/ANNUAL2 are alternative bases of the same period).",
        "Values are in reporting-currency base units (vn in VND, NOT thousand VND like vn prices).",
    ],
    "fundamental_ratios": ["Valuation ratios embed the price of `date`: PIT as of `date` only; the vendor may recompute history after restatements."],
    "fundamental_snapshot": [
        "Today's cross-section only: NOT backtestable. For history compute valuation from prices + `fundamental_facts`.",
        "Yahoo `debt_to_equity` is in percent; `dividend_yield` may be a percent or a ratio depending on the vendor version - inspect before use.",
    ],
    "fundamental_concepts": ["Static dictionary of line-item codes (no time)."],
    "macro_series": [
        "NEVER join on `date` (reference period end: CPI for March is dated Mar 31). Join on `available_at` = `date + lag_days` unless a true release time is stored (`macro_series_meta.lag_days`).",
        "Values are the LATEST REVISED vintage, not the first release: GDP / payrolls / CPI revisions leak; add lag or prefer unrevised market series (rates, yields, FX) for tight work.",
        "World Bank annual series (`*_wb`) become available ~9 months after year end: cross-country structure only, not timing. Pink Sheet commodity prices are monthly averages dated at month end (+3 days).",
        "Never forward-fill a low-frequency series on its own calendar before the PIT join, and never join two series of different frequency on `date` equality.",
    ],
    "macro_series_meta": ["Static dictionary (unit, frequency, `lag_days`): `lag_days` is the rule that builds `macro_series.available_at`."],
    "macro_release_calendar": ["Exact BEA / BLS publication instants: use them to time macro events instead of the reference period."],
    "commodity_positioning_1w": [
        "`date` is the TUESDAY the positions are measured; the public release is the following FRIDAY 15:30 New York (`available_at` = date + 3 days 20:30 UTC). Never use `date`.",
        "Holiday weeks slip the release by a day or more: add one day of margin (`extra_lag_days=1`).",
    ],
    "positioning_1w": [
        "`date` is the TUESDAY the positions are measured; the public release is the following FRIDAY 15:30 New York (`available_at` = date + 3 days 20:30 UTC). Never use `date`.",
        "Holiday weeks slip the release by a day or more: add one day of margin (`extra_lag_days=1`).",
    ],
    "commodity_fundamentals": ["EIA weekly data is published Wednesday (petroleum) / Thursday (gas) 10:30 New York for a week that ended earlier: join on `available_at`, not `period_end`."],
    "factor_returns_1d": ["Fama-French factors are revised ex-post and published with a lag of about a month: attribution only; lag >= 1 month for live use."],
    "ownership_holders": ["No disclosure time in the source: usable from `effective_date + 2 trading days` (approximate)."],
    "ownership_subsidiaries": ["No disclosure time: annual-report season, assume `effective_date + 90d` (approximate)."],
    "ownership_network_edges": ["Derived SNAPSHOT graph, not point-in-time: present cross-section only."],
    "ownership_network_nodes": ["Derived SNAPSHOT (PageRank, degree), not point-in-time: present cross-section only."],
    "foreign_flow_1d": ["Known after the close of the session: shift by one day if you trade the same close."],
    "order_flow_1d": ["Whole-session statistics, known after the close (not the open book): shift by one day for same-close trading."],
    "text_posts": [
        "Engagement counters (`score`, `n_replies`, `n_reposts`, `n_views`) are as of DOWNLOAD, not as of posting: never features at post time.",
        "Keyword-sampled sources (Hacker News, Mastodon) and top-voted Stack Exchange items are not time-complete; deleted posts are missing.",
    ],
    "filings": ["Current S&P 500 members only (survivorship). Accepted after 20:00 UTC (16:00 New York) = next session."],
    "filing_documents": ["Accepted after 20:00 UTC (16:00 New York) = next session."],
    "insider_trades": ["Use the EDGAR acceptance time (`available_at`), not the transaction date."],
    "earnings_events": ["After-hours releases belong to the next session; join on `available_at`, not the fiscal period."],
    "central_bank_comms": ["Minutes publish ~3 weeks after the meeting (`available_at` = release, not meeting date); speeches are timestamped when posted, often after delivery."],
    "policy_rate_decisions": ["Join on `available_at` (e.g. 14:00 New York = 18:00/19:00 UTC; the same-day close already reflects it), not `meeting_date`."],
    "institutional_holdings": ["13F holdings are public ~45 days after `period_end`: join on `available_at`."],
    "index_valuation_1d": ["Snapshot source, not refreshed: no new rows after the migration date."],
}

TIME_ROLE = {
    "available_at": "PIT key: filter `available_at <= t` (null = unknown publication time: apply the table's fallback rule, never a scrape time).",
    "filed_at": "Regulator acceptance time; prefer `available_at` for joins.",
    "revised_at": "LOOK-AHEAD: later than `available_at` = the stored value is a later vintage (restatement).",
    "effective_date": "PIT: the fact applies from this day; usable only from `max(effective_date, available_at)`.",
    "snapshot_date": "PIT: valid only from this day on; says nothing about earlier dates.",
    "period_end": "LOOK-AHEAD: period end, NOT publication - never join on it.",
    "period_start": "Period start (no publication meaning).",
    "report_date": "Date printed on the report; not a publication timestamp.",
    "meeting_date": "Decision day; join on `available_at` instead.",
    "actual_date": "Execution date of the action (null = not executed yet).",
    "trading_start_date": "First trading date after the action.",
    "listed_date": "Current metadata (as of the last refresh).",
}


def _pit_safe_text(v) -> str:
    return {True: "yes", False: "NO"}.get(v, str(v)) if v is not None else "n/a (no time column)"


def _flag(s: TableSpec) -> str:
    v, kind = s.time.get("pit_safe"), s.time.get("kind")
    if v is True and kind not in ("snapshot", "static"):
        return "safe"
    if kind == "static" or (kind is None and not s.time):
        return "static"
    if kind == "snapshot" or v is False:
        return "NOT SAFE"
    return "partial"


def safe_join(s: TableSpec) -> str:
    t, names = s.time, set(s.names)
    col, kind = t.get("column"), t.get("kind")
    helper = HELPER.get(s.id)
    if helper:
        return f"`{helper}`"
    if kind == "static" or (col is None and kind != "snapshot"):
        return "dimension: join on its keys; it describes the present"
    if kind == "snapshot":
        return f"snapshot: use only from `{col or 'the refresh day'}` on; never backfill earlier dates"
    if col == "available_at" or kind in ("publication", "event", "reference_period_end") and "available_at" in names:
        return f"`dth.asof_join(panel, t, right_available='available_at')` - never on `{col}`" if col != "available_at" else "`dth.asof_join(panel, t, right_available='available_at')`"
    if kind == "effective":
        return (f"as-of on `{col}`, usable from `max({col}, available_at)`" if "available_at" in names
                else f"as-of on `{col}` + the stated lag ({t.get('available')})")
    if kind in ("session_date", "observation_day"):
        if "available_at" in names:
            return "`dth.asof_join(panel, t, right_available='available_at')`"
        return "as of `date` after the close (`decision='close'`); trade the next session" if t.get("pit_safe") is True else f"as of `date` with lag: {t.get('available')}"
    return f"as-of on `{col}`"


def warnings(s: TableSpec) -> list[str]:
    """Explicit LOOK-AHEAD warnings of a table: derived from its time spec + the table-specific traps."""
    t, names, out = s.time, set(s.names), []
    v, kind, col, avail = t.get("pit_safe"), t.get("kind"), t.get("column"), str(t.get("available", ""))
    if v is False:
        out.append(f"Not point-in-time safe ({avail or kind}).")
    elif v is not None and v is not True:
        out.append(f"Only partly point-in-time safe: {v}. Availability rule: {avail}.")
    if kind == "snapshot":
        out.append("Snapshot table: not backtestable before its snapshot / first refresh; never backfill the past with it.")
    if kind == "reference_period_end":
        out.append(f"`{col}` is the reference period end, not the publication time: join on `available_at`.")
    if "available_at" in names and col != "available_at" and re.search(r"null|else|assume|lag|estimate", avail, re.I):
        out.append(f"`available_at` can be null or estimated: fallback rule `{avail}`; never substitute a scrape time.")
    out += LOOKAHEAD.get(s.id, [])
    return out


def _nullable(s: TableSpec, c: str) -> str:
    if c in s.nullable_ok:
        return "yes (may be all null)"
    return "no (key)" if c in s.grain else "yes"


def _refs(x: str) -> str:
    """Catalog text written for the old skills (`/dth:pdf-understand`) -> the reference file that holds that topic now."""
    return re.sub(r"`?/dth:([a-z][a-z-]*)`?", lambda m: f"`{REFERENCE_OF.get(m.group(1), m.group(1))}`", x)


def _cell(x: str) -> str:
    return _refs(" ".join(str(x).split()).replace("|", "/"))


def _column_rows(s: TableSpec) -> list[str]:
    L = ["| column | type | unit | nullable | meaning & look-ahead note |", "|---|---|---|---|---|"]
    tcol = s.time.get("column")
    for c in s.columns:
        parts = [c.desc]
        if c.note and c.note != c.desc:
            parts.append(f"Table note: {c.note}")
        if c.name == tcol:
            parts.append(f"**Time column of this table** ({s.time.get('kind')}).")
        if c.name in TIME_ROLE:
            parts.append(f"**{TIME_ROLE[c.name]}**")
        elif c.name == "date" and s.time.get("kind") == "reference_period_end":
            parts.append("**LOOK-AHEAD: reference period end, NOT publication - join on `available_at`.**")
        elif c.name == "date":
            parts.append("**PIT: known after the session/day of `date` closes.**")
        if c.name == s.partition:
            parts.append("Partition column (in the path, not inside the file).")
        L.append(f"| `{c.name}` | {c.type} | {c.unit or '-'} | {_nullable(s, c.name)} | {_cell(' '.join(parts))} |")
    return L


def table_md(s: TableSpec) -> str:
    src = sources()
    t, r = s.time or {}, s.raw.get("refresh") or {}
    cmd = r.get("command", "")
    L = [f'<a id="{s.id}"></a>', f"### `{s.id}` - {s.title}", "", _refs(s.description), "",
         "| | |", "|---|---|",
         f"| domain / path | `{s.domain}/{s.id}` |",
         f"| partition | `{s.partition or 'none'}` |",
         f"| frequency | `{s.freq or '-'}` |",
         f"| grain (unique key) | `{', '.join(s.grain)}` |",
         f"| refresh | {r.get('mode', '-')}" + (f" - `{cmd}`" if cmd.startswith("dth ") else (f" - {_cell(cmd)}" if cmd else "")) + " |",
         "| sources | " + (", ".join(f"`{x}` ({src.get(x, {}).get('trust', '?')})" for x in s.sources) or "-") + " |"]
    if s.see_also:
        L.append("| see also | " + ", ".join(f"`{x}`" for x in s.see_also) + " |")
    L += ["", "**Look-ahead / point-in-time**", "",
          f"- time column: `{t.get('column') or '-'}` ({t.get('kind', '-')})",
          f"- available: {t.get('available', 'n/a (no time column)')}",
          f"- pit_safe: `{_pit_safe_text(t.get('pit_safe'))}`",
          f"- safe join: {safe_join(s)}"]
    L += [f"- **LOOK-AHEAD WARNING**: {w}" for w in warnings(s)]
    L += ["", "**Columns**", ""] + _column_rows(s)
    if s.caveats:
        L += ["", "**Caveats**"] + [f"- {_cell(c)}" for c in s.caveats]
    if s.checks:
        L += ["", "**Checks** (`dth validate`)"] + [f"- `{c['name']}`: violation `{_cell(c.get('violation', ''))}`, tolerated {c.get('max_frac', 0)}" for c in s.checks]
    return "\n".join(L) + "\n"


def _one_line(s: TableSpec) -> str:
    w = warnings(s)
    return f"{_flag(s)}: {safe_join(s)}" + (f". **LOOK-AHEAD**: {_cell(w[0])}" if w else "")


def domain_block(group: str) -> str:
    specs = tables_of(group)
    own = [s for s in specs if primary_group(s) == group]
    other = [s for s in specs if primary_group(s) != group]
    L = [START, "## Tables (generated)", "",
         "Generated from `catalog/` by `dth skills generate`. Types: str, f64, i64, i32, bool, date, datetime (UTC, ms, tz-naive). "
         "Full point-in-time matrix: [../point-in-time.md](../point-in-time.md#pit-matrix). Explore live: `dth describe <table>`, `dth sample <table>`.", "",
         "| table | what | time column | PIT |", "|---|---|---|---|"]
    for s in specs:
        link = f"#{s.id}" if s in own else f"{primary_group(s)}.md#{s.id}"
        L.append(f"| [`{s.id}`]({link}) | {_cell(s.title)} | `{s.time.get('column') or '-'}` | {_flag(s)} |")
    L.append("")
    if group != INSTRUMENTS:
        upd = update_tables(group)
        L += [f"Download / update: `dth update --domain {group}` or `python scripts/update.py --domain {group}` "
              f"({', '.join(f'`{x}`' for x in upd) or 'nothing live'}); `--full` rebuilds history.", ""]
    if other:
        L += ["Also relevant here (documented in full in their own domain file):", ""]
        L += [f"- [`{s.id}`]({primary_group(s)}.md#{s.id}) - {_cell(s.title)}. {_one_line(s)}" for s in other]
        L.append("")
    L += [table_md(s) for s in own]
    return "\n".join(L).rstrip() + "\n" + END


def pit_matrix() -> str:
    specs = sorted(catalog_specs().values(), key=lambda s: (REFERENCE_GROUPS.index(primary_group(s)), s.id))
    L = [START, '<a id="pit-matrix"></a>', "## Complete PIT & look-ahead risk matrix (generated)", "",
         f"Every table of `catalog/tables/*.yaml` ({len(specs)}). `PIT`: safe = join as stated; partial = only with the lag rule; "
         "NOT SAFE = snapshot or not point-in-time; static = dictionary / current metadata. Details and column notes: the domain file.", "",
         "| table | domain | time column | time kind | available rule | pit_safe | look-ahead warning / safe join |", "|---|---|---|---|---|---|---|"]
    for s in specs:
        g, t = primary_group(s), s.time
        w = warnings(s)
        note = f"{_flag(s)}: {safe_join(s)}" + ("".join(f"<br>**WARNING**: {_cell(x)}" for x in w))
        L.append(f"| [`{s.id}`](domains/{g}.md#{s.id}) | {g} | `{t.get('column') or '-'}` | {t.get('kind', '-')} | {_cell(t.get('available', '-'))} | "
                 f"`{_pit_safe_text(t.get('pit_safe'))}` | {note} |")
    return "\n".join(L) + "\n" + END


def sources_md() -> str:
    src, specs = sources(), catalog_specs()
    used = {i for s in specs.values() for i in s.sources}
    L = ["# Sources", "", "Generated from `catalog/sources.yaml` by `dth skills generate`. Trust tiers: **official** (statistical office, central bank, exchange, regulator),",
         "**institutional**, **aggregator** (vendor prices: research, cross-check before money decisions), **community** (reference only).",
         "`auth: key` sources are skipped unless the environment variable is set; these variables (and `DTH_SEC_CONTACT`) are the only configuration dth has.", "",
         "| source | trust | auth | tables |", "|---|---|---|---|"]
    ids = sorted(src, key=lambda i: (i not in used, i))
    for i in ids:
        d = src[i]
        feeds = sorted(s.id for s in specs.values() if i in s.sources)
        L.append(f"| [`{i}`](#{i}) | {d.get('trust', '-')} | {d.get('auth', 'none')} | {', '.join(f'`{x}`' for x in feeds) or '-'} |")
    L.append("")
    for i in ids:
        d = src[i]
        L += [f'<a id="{i}"></a>', f"## `{i}` - {d.get('name', i)}", ""]
        for k in ("trust", "url", "provides", "cadence", "terms", "notes"):
            if d.get(k):
                L.append(f"- **{k}**: {_cell(d[k])}")
        env = ", ".join(f"`{e}`" for e in d.get("env", []))
        L.append(f"- **auth**: {d.get('auth', 'none')}" + (f" - environment: {env}" if env else ""))
        feeds = sorted(s.id for s in specs.values() if i in s.sources)
        L += [f"- **tables**: {', '.join(f'`{u}`' for u in feeds) or '-'}", ""]
    return "\n".join(L)


def summary_block() -> str:
    specs = catalog_specs()
    keyed = sorted({e for d in sources().values() for e in d.get("env", [])})
    L = [START, "## Domains, tables, credentials (generated)", "",
         f"**{len(specs)} tables** in {len(REFERENCE_GROUPS)} reference groups. Every table is documented in full (PIT block, every column) in exactly one domain file.", "",
         "| group | `dth update --domain` | tables documented there |", "|---|---|---|"]
    for g in REFERENCE_GROUPS:
        own = [s.id for s in tables_of(g) if primary_group(s) == g]
        upd = "-" if g == INSTRUMENTS else f"`{g}`"
        L.append(f"| [{g}](references/domains/{g}.md) | {upd} | {len(own)}: {', '.join(f'`{x}`' for x in own)} |")
    L += ["", "Credentials: " + (", ".join(f"`{k}`" for k in keyed) + " (optional; a source that needs one is skipped without it). " if keyed else "none needed. ")
          + "Details: [references/sources.md](references/sources.md).", END]
    return "\n".join(L)


# ------------------------------------------------------------------------------------------------ scripts
_HEAD = '''#!/usr/bin/env python3
"""{doc}
Needs the `dth` command (`make install` in the dth repository). Standard library only.
"""
import shutil
import subprocess
import sys

if not shutil.which("dth"):
    sys.exit("`dth` not found: run `make install` in the dth repository (see SKILL.md)")
'''

UPDATE_DOC = """Download / update dth tables (wraps `dth update`).

    python scripts/update.py --domain commodities        one domain group (alias: --skill commodities)
    python scripts/update.py future_ohlcv_1d macro       tables, refresh jobs or domain groups
    python scripts/update.py --all                       everything (incremental: new days; new symbols get full history)
    python scripts/update.py --domain macro --full       rebuild the history of these tables
    python scripts/update.py --domain macro --dry-run    what would run and how long (= --plan); --only us,jp; --detach / --follow / --status / --cancel
Domain groups: {groups}."""

RETRIEVE_DOC = """Retrieve rows of any dth table to the screen, CSV or Parquet (wraps `dth get`).

    python scripts/retrieve.py future_ohlcv_1d --symbols CL=F,GC=F --start 2024-01-01
    python scripts/retrieve.py equity_ohlcv_1d --market us --symbols AAPL --where "close>=100" --sort=-date --limit 20 --out /tmp/x.csv
Tables are documented in references/domains/*.md; check the table's point-in-time block before joining it to prices."""

DESCRIBE_DOC = """Discover and explain tables (wraps `dth list`, `dth describe`, `dth find`).

    python scripts/describe.py                       every table with rows and date range (= dth list; --domain prices|macro|...)
    python scripts/describe.py fundamental_facts     columns, key, time semantics, caveats (= dth describe)
    python scripts/describe.py --find brent crude    search tables, macro series, instruments, sectors (= dth find)"""

VALIDATE_DOC = """Check the lake against the catalog (wraps `dth validate`): schema, keys, nulls, checks, foreign keys, freshness.

    python scripts/validate.py                       every table; exit 1 on ERROR
    python scripts/validate.py free_float macro_series"""

SCRIPT_BODY = {
    "update": 'sys.exit(subprocess.call(["dth", "update", *["--plan" if a == "--dry-run" else a for a in sys.argv[1:]]]))\n',
    "retrieve": 'sys.exit(subprocess.call(["dth", "get", *sys.argv[1:]]))\n',
    "describe": '''args = sys.argv[1:]
if args and args[0] == "--find":
    cmd = ["dth", "find", *args[1:]]
elif args and not args[0].startswith("-"):
    cmd = ["dth", "describe", *args]
else:
    cmd = ["dth", "list", *args]
sys.exit(subprocess.call(cmd))
''',
    "validate": 'sys.exit(subprocess.call(["dth", "validate", *sys.argv[1:]]))\n',
}


def script_text(name: str) -> str:
    doc = {"update": UPDATE_DOC.format(groups=", ".join(DOMAIN_GROUPS)), "retrieve": RETRIEVE_DOC, "describe": DESCRIBE_DOC, "validate": VALIDATE_DOC}[name]
    return _HEAD.format(doc=doc) + SCRIPT_BODY[name]


# ------------------------------------------------------------------------------------------------ files
def _with_block(path: Path, block: str) -> str:
    body = path.read_text() if path.exists() else ""
    if START in body:
        return re.sub(re.escape(START) + r".*?" + re.escape(END), lambda m: block, body, flags=re.S)
    return body.rstrip() + "\n\n" + block + "\n"


def _expected() -> dict[Path, str]:
    """path -> text of every generated file (files with a hand-written part keep it above the generated block)."""
    d, refs = SKILL_DIR, SKILL_DIR / "references"
    out: dict[Path, str] = {d / "SKILL.md": _with_block(d / "SKILL.md", summary_block()),
                            refs / "point-in-time.md": _with_block(refs / "point-in-time.md", pit_matrix()),
                            refs / "sources.md": sources_md()}
    for g in REFERENCE_GROUPS:
        p = refs / "domains" / f"{g}.md"
        out[p] = _with_block(p, domain_block(g))
    for name in SCRIPTS:
        out[d / "scripts" / f"{name}.py"] = script_text(name)
    return out


def hand_written() -> list[Path]:
    """Files whose hand-written part must exist before `generate()` runs."""
    refs = SKILL_DIR / "references"
    return [SKILL_DIR / "SKILL.md"] + [refs / f"{g}.md" for g in GUIDES] + [refs / "domains" / f"{g}.md" for g in REFERENCE_GROUPS]


def missing_skills() -> list[str]:
    """Hand-written skill files that do not exist (`dth skills generate` refuses to run then)."""
    return [str(p.relative_to(PLUGIN_ROOT)) for p in hand_written() if not p.exists()]


def legacy_skills() -> list[str]:
    """Skill directories other than skills/dth/ (the 19 old skills must be gone)."""
    return sorted(p.parent.name for p in SKILLS_DIR.glob("*/SKILL.md") if p.parent.name != SKILL_NAME)


def generate() -> list[str]:
    """Rewrite every generated file and block. Returns the files written. An installed wheel ships them ready: nothing to write there."""
    if not IS_CHECKOUT:
        return []
    if missing_skills():
        raise SystemExit(f"hand-written skill files missing: {', '.join(missing_skills())}")
    written = []
    for p, text in _expected().items():
        p.parent.mkdir(parents=True, exist_ok=True)
        if not p.exists() or p.read_text() != text:
            p.write_text(text)
            written.append(str(p.relative_to(PLUGIN_ROOT)))
        if p.suffix == ".py":
            p.chmod(0o755)
    return written


def undocumented_tables() -> list[str]:
    """Catalog tables missing from the domain references or from the PIT matrix."""
    refs = SKILL_DIR / "references"
    domains = "".join(p.read_text() for p in sorted((refs / "domains").glob("*.md")))
    pit = (refs / "point-in-time.md").read_text() if (refs / "point-in-time.md").exists() else ""
    return [t for t in catalog_specs() if f'<a id="{t}"></a>' not in domains or f"[`{t}`](domains/" not in pit]


def stale() -> list[str]:
    """Generated files that differ from what `generate()` would write, plus tables no reference documents (used by the tests)."""
    if missing_skills():
        return missing_skills()
    out = [str(p.relative_to(PLUGIN_ROOT)) for p, text in _expected().items() if not p.exists() or p.read_text() != text]
    return out + [f"undocumented table: {t}" for t in undocumented_tables()]
