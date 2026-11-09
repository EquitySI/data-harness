# Tables of `events-text`

Generated from `catalog/` by `dh skills generate`. Types: str, f64, i64, i32, bool, date, datetime (UTC, ms, tz-naive).
Explore live: `dh describe <table>`, `dh sample <table>`, `dh sql "select ..."`.

| table | what |
|---|---|
| [`central_bank_comms`](#central_bank_comms) | Central-bank communications (full text) |
| [`filings`](#filings) | Regulatory filings index (SEC 8-K) |
| [`text_posts`](#text_posts) | Public text posts (social, forums, Q&A) |

## `central_bank_comms` - Central-bank communications (full text)

FOMC statements, minutes, speeches and testimony of the Federal Reserve with the full text and the UTC release time.

- **domain / path**: `events/central_bank_comms`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, bank, url`
- **time**: column `available_at` (publication); available: available_at; point-in-time safe: True
- **refresh**: live - `dh refresh central_bank_comms`
- **sources**: `federalreserve.gov`
- **see also**: `policy_rate_decisions`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `bank` | str |  | Central bank code (fed, ecb, boj, sbv ...). |
| `doc_type` | str |  | statement / minutes / speech / testimony / press_release ... |
| `available_at` | datetime |  | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. |
| `title` | str |  | Title/headline. |
| `speaker` | str |  | Speaker (speeches/testimony). |
| `venue` | str |  | Venue / event of a speech. |
| `url` | str |  | Canonical URL of the document / filing / post. |
| `text` | str |  | Full raw text (body). |

**Caveats**
- Minutes are published 3 weeks after the meeting; the meeting date is NOT available_at.
- Speeches are often scheduled: available_at is the posting time, not the delivery time, and can lag it.

## `filings` - Regulatory filings index (SEC 8-K)

SEC EDGAR 8-K filings (current reports) of US large caps with the exact acceptance time and item codes. Text of the filing is at `url`.

- **domain / path**: `events/filings`  (partition `market`, frequency `event`)
- **grain** (unique key): `market, accession`
- **time**: column `available_at` (publication); available: available_at (EDGAR acceptance time, UTC); point-in-time safe: True
- **refresh**: live - `dh refresh filings`
- **sources**: `sec_edgar`
- **see also**: `fundamental_facts`

| column | type | unit | meaning |
|---|---|---|---|
| `market` | str |  | Listing/jurisdiction code, lowercase ISO-3166 alpha-2 (us, vn, jp, gb, de ...), or 'global' for cross-border series, 'crypto' for digital assets, 'eu' for euro-area aggregates. |
| `symbol` | str |  | Instrument ticker exactly as the vendor serves it (AAPL, 7203.T, ^GSPC, EURUSD=X, BTC-USD, VCB). Unique inside (asset_class, market). |
| `cik` | i64 |  | SEC Central Index Key. |
| `accession` | str |  | Regulator filing id (SEC accession number). |
| `form` | str |  | Regulatory form type (10-K, 10-Q, 8-K ...). |
| `items` | str |  | Comma-separated 8-K item codes. |
| `report_date` | date |  | Calendar date stated on the filing/report. |
| `available_at` | datetime |  | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. |
| `document_description` | str |  | Filing document description. |
| `url` | str |  | Canonical URL of the document / filing / post. |

**Caveats**
- Item 2.02 = earnings release; 5.02 = executive change; 1.01 = material agreement; 8.01 = other events.

## `text_posts` - Public text posts (social, forums, Q&A)

Raw public posts from several sources in one schema: truth_social (Donald Trump), hackernews (finance-related stories),
mastodon (finance hashtags), stackexchange_money / _economics / _quant. Partitioned by `source`.

- **domain / path**: `text/text_posts`  (partition `source`, frequency `event`)
- **grain** (unique key): `source, post_id`
- **time**: column `date` (publication); available: available_at (UTC); point-in-time safe: True
- **refresh**: live - `dh refresh text_posts`
- **sources**: `truth_social_archive`, `hn_algolia`, `mastodon`, `stackexchange`
- **see also**: `central_bank_comms`, `filings`

| column | type | unit | meaning |
|---|---|---|---|
| `source` | str |  | Where the row came from (vendor / dataset id). Also the partition key of text_posts. |
| `post_id` | str |  | Source-native post/document id. |
| `available_at` | datetime |  | UTC instant the row became publicly known. Filter available_at <= t to be point-in-time safe. Null = unknown. |
| `date` | date |  | Observation date: the local exchange session date for prices, the reference period end for macro series. |
| `author` | str |  | Author handle. |
| `title` | str |  | Title/headline. |
| `text` | str |  | Full raw text (body). |
| `url` | str |  | Canonical URL of the document / filing / post. |
| `lang` | str |  | Language code if known. |
| `tags` | str |  | Comma-separated tags/hashtags/matched queries. |
| `matched_query` | str |  | Search queries / hashtags used to collect the post (selection metadata, NOT author tags). |
| `score` | i64 |  | Votes / points / likes-equivalent score. |
| `n_replies` | i64 |  | Replies / comments. |
| `n_reposts` | i64 |  | Reposts / boosts / shares. |
| `n_views` | i64 |  | Views. |
| `n_answers` | i64 |  | Answer count (Q&A). |
| `has_media` | bool |  | Post contains media. |

**Caveats**
- Engagement counters (score, replies, reposts) are as of download time, not as of posting time: do not use them as features at post time.
- Posts can be deleted at the source later; the archive is a one-time capture.
- Selection: hackernews/mastodon were collected with finance keyword queries (`tags` records which).
