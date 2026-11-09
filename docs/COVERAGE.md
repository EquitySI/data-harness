# Coverage (generated 2026-11-09T09:49:31Z by `dh coverage --write`)

35 tables, 31,713,817 rows.

## events

| table | rows | partitions | symbols | from | to | MB |
|---|---:|---|---:|---|---|---:|
| `capital_events` | 23,515 | vn | 527 | 2014-12-24 | 2036-06-24 | 0.3 |
| `central_bank_comms` | 1,215 | us |  | 2016-01-03 10:30:00 | 2026-10-28 18:00:00 | 4.2 |
| `filings` | 67,811 | us | 477 | 2016-01-04 11:05:35 | 2026-11-06 21:32:08 | 1.5 |
| `policy_rate_decisions` | 89 | us |  | 2016-01-27 | 2026-10-28 | 0.0 |

## flows

| table | rows | partitions | symbols | from | to | MB |
|---|---:|---|---:|---|---|---:|
| `commodity_positioning_1w` | 172,621 | us |  | 2010-01-05 | 2026-11-03 | 4.0 |
| `crypto_funding_8h` | 372,305 | crypto | 73 | 2019-09-10 08:00:00 | 2026-11-09 05:00:00 | 3.0 |
| `foreign_flow_1d` | 1,022,082 | vn | 529 | 2018-08-30 | 2026-11-09 | 16.1 |
| `order_flow_1d` | 677,334 | vn | 529 | 2021-07-09 | 2026-11-06 | 16.2 |
| `positioning_1w` | 40,537 | us |  | 2010-07-20 | 2026-11-03 | 1.2 |

## fundamentals

| table | rows | partitions | symbols | from | to | MB |
|---|---:|---|---:|---|---|---:|
| `fundamental_concepts` | 2,002 | us, vn |  |  |  | 0.0 |
| `fundamental_facts` | 7,590,245 | us, vn | 544 | 2009-01-25 | 2026-09-30 | 20.3 |
| `fundamental_ratios` | 6,132,341 | vn | 529 | 2017-12-15 | 2026-11-06 | 23.8 |
| `fundamental_snapshot` | 764 | 12 partitions | 761 | 2026-10-25 | 2026-11-09 | 0.1 |

## macro

| table | rows | partitions | symbols | from | to | MB |
|---|---:|---|---:|---|---|---:|
| `macro_series` | 1,512,220 | 221 partitions |  | 1913-01-31 | 2026-11-09 | 10.8 |
| `macro_series_meta` | 5,074 | _ |  |  |  | 0.1 |
| `yield_curve_1d` | 127,693 | us |  | 1990-01-02 | 2026-11-06 | 0.3 |

## prices

| table | rows | partitions | symbols | from | to | MB |
|---|---:|---|---:|---|---|---:|
| `corporate_actions` | 66,484 | 19 partitions | 1947 | 2010-01-04 | 2026-11-06 | 0.3 |
| `crypto_ohlcv_1d` | 187,600 | crypto | 125 | 2014-09-17 | 2026-11-08 | 6.3 |
| `equity_ohlcv_1d` | 11,208,368 | 20 partitions | 3426 | 2010-01-04 | 2026-11-06 | 163.4 |
| `etf_ohlcv_1d` | 646,266 | tw, us, vn | 171 | 2010-01-04 | 2026-11-06 | 11.6 |
| `factor_returns_1d` | 386,217 | asia_pacific_ex_japan, developed, europe, japan, us |  | 1926-11-03 | 2026-09-30 | 1.1 |
| `future_ohlcv_1d` | 239,523 | eu, global, us, vn | 41 | 1997-10-29 | 2026-11-06 | 3.9 |
| `fx_ohlcv_1d` | 298,471 | global | 49 | 1996-10-30 | 2026-11-07 | 4.7 |
| `index_ohlcv_1d` | 713,696 | 37 partitions | 99 | 1927-12-30 | 2026-11-06 | 14.1 |
| `index_valuation_1d` | 2,877 | vn | 1 | 2015-05-04 | 2026-10-21 | 0.0 |

## reference

| table | rows | partitions | symbols | from | to | MB |
|---|---:|---|---:|---|---|---:|
| `classification` | 9,366 | 16 partitions | 3567 |  |  | 0.0 |
| `classification_nodes` | 185 | _ |  |  |  | 0.0 |
| `index_membership` | 56,939 | 18 partitions | 3235 | 2019-08-05 | 2026-11-09 | 0.1 |
| `instruments` | 4,374 | _ | 4290 |  |  | 0.1 |

## structure

| table | rows | partitions | symbols | from | to | MB |
|---|---:|---|---:|---|---|---:|
| `free_float` | 38,542 | vn | 1450 | 2017-07-24 | 2026-08-03 | 0.1 |
| `ownership_holders` | 13,827 | vn | 524 | 2005-12-08 | 2026-11-04 | 0.3 |
| `ownership_network_edges` | 7,723 | vn |  | 1990-01-01 | 2026-10-09 | 0.2 |
| `ownership_network_nodes` | 6,028 | vn |  |  |  | 0.1 |
| `ownership_subsidiaries` | 8,348 | vn | 526 | 1990-01-01 | 2026-09-23 | 0.1 |

## text

| table | rows | partitions | symbols | from | to | MB |
|---|---:|---|---:|---|---|---:|
| `text_posts` | 71,135 | hackernews, mastodon, stackexchange_economics, stackexchange_money, stackexchange_quant, truth_social |  | 2009-10-06 | 2026-11-09 | 11.8 |
