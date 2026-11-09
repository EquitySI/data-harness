# Sources of `events-text`

Generated from `catalog/sources.yaml`. `auth: key` sources are skipped unless the environment variable is set;
these variables (and `DH_SEC_CONTACT`) are the only configuration data-harness has.

## `federalreserve.gov` - Federal Reserve Board

- **trust**: official
- **url**: https://www.federalreserve.gov
- **provides**: FOMC statements and other communications (JSON feeds), policy-rate decisions parsed from statement text.
- **cadence**: per meeting
- **terms**: US public domain.
- **auth**: none
- **feeds**: `central_bank_comms`

## `sec_edgar` - SEC EDGAR submissions

- **trust**: official
- **url**: https://data.sec.gov/submissions
- **provides**: 8-K filing index (acceptance time, items).
- **cadence**: real time
- **terms**: SEC fair access - at most 10 requests/second; an optional contact string (DH_SEC_CONTACT) is added to the User-Agent.
- **auth**: none - environment: `DH_SEC_CONTACT`
- **feeds**: `filings`

## `truth_social_archive` - CNN Truth Social archive

- **trust**: community
- **url**: https://ix.cnn.io/data/truth-social
- **provides**: Public posts of a public political account as mirrored by a news archive.
- **cadence**: hourly
- **terms**: Public archive; check redistribution terms before sharing.
- **auth**: none
- **feeds**: `text_posts`

## `hn_algolia` - Hacker News (Algolia API)

- **trust**: community
- **url**: https://hn.algolia.com/api
- **provides**: Stories and comments matching market topics.
- **cadence**: continuous
- **terms**: Public API, rate limited.
- **auth**: none
- **feeds**: `text_posts`

## `mastodon` - Mastodon public timelines

- **trust**: community
- **url**: https://mastodon.social
- **provides**: Public posts with finance hashtags.
- **cadence**: continuous
- **terms**: Public timelines; respect instance rules.
- **auth**: none
- **feeds**: `text_posts`

## `stackexchange` - Stack Exchange API

- **trust**: community
- **url**: https://api.stackexchange.com
- **provides**: Questions from quantitative finance and personal finance sites.
- **cadence**: continuous
- **terms**: CC BY-SA; 300 requests/day anonymous.
- **auth**: none
- **feeds**: `text_posts`
