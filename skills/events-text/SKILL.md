---
name: events-text
description: Event and text data in data-harness - SEC 8-K filings, Federal Reserve statements/minutes/speeches, Fed decisions, Vietnamese capital events, and public posts (Truth Social, Hacker News, Mastodon, Stack Exchange) - with timestamps, event-study alignment and leakage pitfalls. Use for NLP, sentiment and event-study research.
---

# Events and text

## Tables
| table | rows | what | time key |
|---|---|---|---|
| `filings` | SEC 8-K index of S&P 500 companies since 2016 | accession, items (2.02 earnings, 5.02 officers, 1.01 agreements, 8.01 other...), url | `available_at` = EDGAR acceptance (UTC) |
| `filing_documents` | Extracted SEC 8-K / 10-K / 10-Q HTML sections (Item 2.02/1.01/5.02, Risk Factors, MD&A, Debt Footnotes) | section, text, `doc_hash` | `available_at` = EDGAR acceptance (UTC) |
| `insider_trades` | SEC Form 4 XML insider buys/sells/awards | insider_name, transaction_code, shares, price | `available_at` = EDGAR acceptance (UTC) |
| `earnings_events` | SEC 8-K Item 2.02 + XBRL actuals (us), VN results, CN Eastmoney | eps_actual, revenue_actual, net_income_actual | `available_at` (UTC) |
| `central_bank_comms` | Fed, ECB, BoE, and BoJ statements, minutes, speeches, press releases (full text) | doc_type, speaker, venue | `available_at` (UTC) |
| `policy_rate_decisions` | Fed, ECB, BoE, BoJ, PBoC, SBV policy rate decisions/changes | rate before/after, bps, action | `available_at` |
| `news_articles` | Official SEC, CFTC, HKEX, JPX, ECB, BoE, BoJ RSS + VNDirect market news | title, summary, text, url | `available_at` (UTC) |
| `research_reports` | Public World Bank & BIS working paper PDFs (extracted via `pypdf`) | title, author, summary, text, page_count, `doc_hash` | `available_at` (UTC) |
| `text_posts` | `truth_social`, `hackernews`, `mastodon`, `stackexchange_money/_quant/_economics` | raw text, author, engagement | `available_at` (post time, UTC) |
| `capital_events` (vn) | issuance / rights / bonus shares | see `/dh:vietnam-market` | `available_at` (date) |

Only raw text and counters are stored - **no sentiment, no labels**. Derive them yourself with a documented method.

## Event-study alignment
```python
import data_harness as dh, polars as pl
ev = dh.load("filings", market="us").filter(pl.col("items").str.contains("2.02"))           # earnings releases
px = dh.load("equity_ohlcv_1d", market="us", start="2016-01-01").select("symbol","date","close")
# first session whose close is AFTER the event: US filings accepted after 20:00 UTC (16:00 ET) belong to the next session
ev = ev.with_columns(pl.when(pl.col("available_at").dt.hour() >= 20).then(pl.col("available_at").dt.date() + pl.duration(days=1)).otherwise(pl.col("available_at").dt.date()).alias("event_day"))
# CAR window: use sessions >= event_day (join on trading calendar, not calendar days)
```
Rules: (1) decide market hours per market; (2) events on non-trading days map to the next session; (3) estimation window must end before the event; (4) use `symbol` for filings (company-level) and market-level indices for macro/Fed/Trump posts.

## Fed text
```python
fomc = dh.load("central_bank_comms", market="us", doc_type="press_release").filter(pl.col("title").str.contains("FOMC statement"))
# statement-to-statement change: difflib / token set diff of consecutive `text` (hawkish/dovish features must be your own)
```
- Minutes appear ~3 weeks after the meeting; their `available_at` is the release time, not the meeting date.
- Speeches: `available_at` is the posting time, often after the live delivery - for intraday work the market already knew.
- Decisions: 14:00 New York announcement -> `available_at` 18:00 or 19:00 UTC; same-day close already reflects it.

## Social posts
```python
tw = dh.load("text_posts", source="truth_social", start="2025-01-01").select("available_at","text","score","n_replies","n_reposts")
```
- Engagement counters (`score`, `n_replies`, `n_reposts`, `n_views`) are **as of download**, not as of posting: they leak the post's later reception. Do not use them as features at post time.
- `matched_query` records which collection query matched (selection bias: Hacker News/Mastodon are keyword-sampled, not complete).
- Posts can be deleted later; the archive is a point-in-time capture of what existed at download.
- Truth Social is a single account (Donald Trump); `author` is a constant. Timestamps are UTC.
- Text is raw: URLs, HTML-stripped, may contain emoji and ALL CAPS - keep case if you use it as a signal.

## Joining text to prices safely
Aggregate posts into the session they precede: `session_date = next trading date with close after available_at`; features for day *d* use posts with `available_at <= close(d)`; labels start at the next open/close.

## Caveats
- `filings` covers current S&P 500 members only (survivorship) and 8-K/8-K/A forms only; full-text of filings is behind `url` (not stored).
- Fed comms since 2016-01 only (press releases classified "Monetary Policy" + speeches/testimony).
- Stack Exchange items are top-voted questions, not time-complete.

<!-- dh:generated:start -->
## Download, retrieve, explain (generated)

| do | how |
|---|---|
| **download / update** (incremental) | `dh update --skill events-text` or `python scripts/update.py` (`central_bank_comms`, `earnings_events`, `filings`, `insider_trades`, `filing_documents`, `news_articles`, `research_reports`, `text_posts`); `--full` rebuilds history |
| **retrieve** | `dh get <table> --market .. --symbols .. --start .. --out file.csv`, `python scripts/retrieve.py <table> ...`, or `dh.load(...)` in Python |
| **explain** | [references/tables.md](references/tables.md) (grain, every column, time semantics, caveats, checks), [references/sources.md](references/sources.md) (origin, terms, cadence, credentials), `dh describe <table>` |

Tables: `central_bank_comms`, `earnings_events`, `filings`, `insider_trades`, `filing_documents`, `news_articles`, `research_reports`, `text_posts`.
Credentials: `DH_SEC_CONTACT` (optional; the source is skipped without it).
<!-- dh:generated:end -->
