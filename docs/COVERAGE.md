# Coverage (generated 2026-12-17T21:57:38Z by `dth coverage --write`)

51 tables, 179,875,775 rows.

## events

| table | rows | partitions | symbols | from | to | MB |
|---|---:|---|---:|---|---|---:|
| `capital_events` | 23,999 | vn | 532 | 2014-12-24 | 2036-06-24 | 0.3 |
| `central_bank_comms` | 1,944 | eu, gb, jp, us, vn |  | 2016-01-03 10:30:00 | 2026-12-17 15:00:00 | 7.7 |
| `earnings_events` | 23,060 | cn, jp, us, vn | 1042 | 2016-01-04 11:05:35 | 2026-12-17 13:32:31 | 0.7 |
| `filings` | 71,389 | us | 502 | 2016-01-04 11:05:35 | 2026-12-17 13:32:31 | 1.6 |
| `insider_trades` | 1,086 | us | 47 | 2025-05-13 21:05:30 | 2026-12-17 02:57:30 | 0.1 |
| `policy_rate_decisions` | 227 | cn, eu, gb, jp, us |  | 2005-08-04 | 2026-11-05 | 0.0 |

## flows

| table | rows | partitions | symbols | from | to | MB |
|---|---:|---|---:|---|---|---:|
| `commodity_positioning_1w` | 174,313 | us |  | 2010-01-05 | 2026-12-14 | 4.0 |
| `crypto_derivatives_1d` | 1,559 | crypto | 27 | 2026-09-08 | 2026-12-16 | 0.0 |
| `crypto_funding_8h` | 385,845 | crypto | 100 | 2019-09-10 08:00:00 | 2026-12-17 11:00:00 | 3.1 |
| `foreign_flow_1d` | 1,045,461 | vn | 534 | 2018-08-30 | 2026-12-17 | 16.2 |
| `investor_flow_1d` | 35,128 | hk, tw | 1279 | 2026-11-19 | 2026-12-16 | 0.3 |
| `options_summary_1d` | 38,729 | crypto, us, vn | 10 | 1990-01-02 | 2026-12-16 | 0.5 |
| `order_flow_1d` | 698,321 | vn | 534 | 2021-07-09 | 2026-12-17 | 16.6 |
| `positioning_1w` | 41,115 | us |  | 2010-07-20 | 2026-12-14 | 1.3 |
| `short_interest` | 198,441 | hk, tw, us | 7917 | 2026-07-24 | 2026-12-16 | 4.2 |

## fundamentals

| table | rows | partitions | symbols | from | to | MB |
|---|---:|---|---:|---|---|---:|
| `fundamental_concepts` | 2,072 | 7 partitions |  |  |  | 0.0 |
| `fundamental_facts` | 19,190,293 | 7 partitions | 5695 | 2009-01-01 | 2026-11-30 | 73.9 |
| `fundamental_ratios` | 6,272,670 | vn | 534 | 2017-12-15 | 2026-12-16 | 24.3 |
| `fundamental_snapshot` | 1,248 | 13 partitions | 1227 | 2026-10-25 | 2026-12-18 | 0.2 |

## macro

| table | rows | partitions | symbols | from | to | MB |
|---|---:|---|---:|---|---|---:|
| `commodity_fundamentals` | 13,040 | us |  | 1982-08-20 | 2027-08-31 | 0.1 |
| `macro_release_calendar` | 489 | eu, us |  | 2025-01-07 11:00:00 | 2026-12-17 11:00:00 | 0.0 |
| `macro_series` | 1,556,958 | 221 partitions |  | 1913-01-31 | 2026-12-17 | 11.5 |
| `macro_series_meta` | 5,178 | _ |  |  |  | 0.1 |
| `yield_curve_1d` | 374,383 | ca, eu, gb, jp, us |  | 1974-09-24 | 2026-12-16 | 1.2 |

## prices

| table | rows | partitions | symbols | from | to | MB |
|---|---:|---|---:|---|---|---:|
| `corporate_actions` | 667,280 | 41 partitions | 38918 | 2010-01-04 | 2026-12-16 | 2.7 |
| `crypto_ohlcv_1d` | 220,057 | crypto | 157 | 2014-09-17 | 2026-12-16 | 7.5 |
| `equity_ohlcv_1d` | 146,078,029 | 42 partitions | 52180 | 2010-01-01 | 2026-12-16 | 1998.6 |
| `etf_ohlcv_1d` | 650,829 | tw, us, vn | 171 | 2010-01-04 | 2026-12-16 | 11.6 |
| `factor_returns_1d` | 386,987 | asia_pacific_ex_japan, developed, europe, japan, us |  | 1926-11-03 | 2026-10-30 | 1.0 |
| `future_ohlcv_1d` | 240,629 | eu, global, us, vn | 41 | 1997-10-29 | 2026-12-16 | 3.9 |
| `fx_ohlcv_1d` | 299,843 | global | 49 | 1996-10-30 | 2026-12-16 | 4.7 |
| `index_ohlcv_1d` | 716,375 | 37 partitions | 99 | 1927-12-30 | 2026-12-16 | 14.1 |
| `index_valuation_1d` | 2,877 | vn | 1 | 2015-05-04 | 2026-10-21 | 0.0 |

## reference

| table | rows | partitions | symbols | from | to | MB |
|---|---:|---|---:|---|---|---:|
| `classification` | 50,057 | 25 partitions | 25033 |  |  | 0.2 |
| `classification_nodes` | 185 | _ |  |  |  | 0.0 |
| `delisting_events` | 1,378 | jp, us, vn | 1248 | 2009-12-15 | 2027-04-01 | 0.1 |
| `index_membership` | 94,581 | 33 partitions | 13341 | 2019-08-05 | 2026-12-17 | 0.1 |
| `index_rebalance_events` | 19,299 | us, vn | 1550 | 1957-03-04 | 2026-12-04 | 0.1 |
| `index_weights` | 22,945 | cn, jp, kr, us | 9514 | 2026-09-30 | 2026-12-16 | 0.2 |
| `instruments` | 53,155 | _ | 52764 |  |  | 0.8 |

## structure

| table | rows | partitions | symbols | from | to | MB |
|---|---:|---|---:|---|---|---:|
| `free_float` | 39,825 | vn | 1452 | 2017-07-24 | 2026-11-16 | 0.1 |
| `institutional_holdings` | 2,846 | us | 679 | 2024-05-10 16:51:46 | 2026-11-16 21:39:15 | 0.1 |
| `ownership_holders` | 14,152 | vn | 529 | 2005-12-08 | 2026-12-11 | 0.3 |
| `ownership_network_edges` | 18,357 | vn |  | 1990-01-01 | 2026-12-11 | 0.6 |
| `ownership_network_nodes` | 13,473 | vn |  |  |  | 0.3 |
| `ownership_subsidiaries` | 8,398 | vn | 531 | 1990-01-01 | 2026-09-23 | 0.1 |
| `share_structure` | 35,887 | 21 partitions | 20567 | 2026-11-10 | 2026-12-17 | 1.0 |

## text

| table | rows | partitions | symbols | from | to | MB |
|---|---:|---|---:|---|---|---:|
| `filing_documents` | 491 | us | 262 | 2026-01-15 22:01:55 | 2026-12-17 13:32:31 | 1.4 |
| `news_articles` | 440 | 8 partitions |  | 2024-10-21 09:28:00 | 2026-12-17 15:00:00 | 0.1 |
| `research_reports` | 79 | bis, boe, boj, ecb, fed, worldbank_docs |  | 2025-02-06 00:00:00 | 2026-12-16 15:20:00 | 0.8 |
| `text_posts` | 80,373 | hackernews, mastodon, stackexchange_economics, stackexchange_money, stackexchange_quant, truth_social |  | 2009-10-06 | 2026-12-17 | 13.6 |
