# Sources of `equities`

Generated from `catalog/sources.yaml`. `auth: key` sources are skipped unless the environment variable is set;
these variables (and `DH_SEC_CONTACT`) are the only configuration data-harness has.

## `vndirect` - VNDirect finfo / dchart / widata APIs

- **trust**: aggregator
- **url**: https://finfo-api.vndirect.com.vn
- **provides**: Vietnam stocks, indices, VN30F1M, financial statements with publication timestamps, ratios, foreign and order flow, shareholders, subsidiaries, capital events, ICB classification.
- **cadence**: daily; statements when published
- **terms**: Public endpoints used by the broker's website; research use, no redistribution.
- **auth**: none
- **feeds**: `capital_events`, `equity_ohlcv_1d`, `classification`, `classification_nodes`

## `yahoo` - Yahoo Finance (via yfinance)

- **trust**: aggregator
- **url**: https://finance.yahoo.com
- **provides**: Daily OHLCV for stocks, indices, ETFs, FX, futures, crypto; dividends and splits; company info snapshot (sector, market cap, ratios).
- **cadence**: daily after the close (incomplete current-day bars are dropped)
- **terms**: Personal / research use only; unofficial API, can change or throttle without notice.
- **notes**: Quotes of some exchanges are in minor units (GBp, ZAc, ILa); see instruments.currency.
- **auth**: none
- **feeds**: `corporate_actions`, `equity_ohlcv_1d`, `classification`

## `exchange_listings` - Official exchange and regulator listings

- **trust**: official
- **url**: https://www.nasdaqtrader.com/trader.aspx?id=symboldirdefs
- **provides**: Complete lists of ordinary shares of the exchange - Nasdaq Trader symbol directory (all US exchanges), Japan Exchange Group (Prime / Standard / Growth), Taiwan Stock Exchange and Taipei Exchange open data, ASX listed companies, Korea Exchange KIND (KOSPI / KOSDAQ), Shenzhen Stock Exchange.
- **cadence**: on every equity refresh (the lists change daily)
- **terms**: Published by the exchanges for public use; reference data only (prices come from the price source of the table).
- **notes**: A listed symbol that the price vendor has no bars for is not asked again for 30 days.
- **auth**: none
- **feeds**: `equity_ohlcv_1d`

## `screener` - Yahoo Finance screener (whole-exchange company lists)

- **trust**: aggregator
- **url**: https://finance.yahoo.com/research-hub/screener/
- **provides**: Every listed company with a market cap on exchanges that have no reachable official list - Hong Kong, India (NSE, BSE), London, Xetra, Euronext Paris / Amsterdam / Brussels / Lisbon / Dublin, Milan, Madrid, Nordics, SIX, Toronto, TSX Venture and CSE, Sao Paulo, Mexico, Johannesburg, Singapore, Malaysia, Thailand, Indonesia, Tel Aviv, Istanbul, Warsaw, Athens, Budapest, Prague, Shanghai, New Zealand, Saudi Arabia, Buenos Aires, Santiago, Colombia.
- **cadence**: on every equity refresh
- **terms**: Personal / research use only; unofficial API, can change or throttle without notice.
- **notes**: Warrants, certificates and other derivatives that Yahoo labels as equities have no market cap and are excluded. Where an official list is reachable (US, JP, TW, AU, KR, CN-Shenzhen) that list is used instead.
- **auth**: none
- **feeds**: `equity_ohlcv_1d`

## `wikipedia` - Wikipedia constituent lists

- **trust**: community
- **url**: https://en.wikipedia.org
- **provides**: Current members of 35 indices (S&P 500, FTSE 100, DAX, MDAX, CAC 40, CAC Next 20, AEX, IBEX 35, FTSE MIB, SMI, OMXS30, OMXC25, OMXH25, OBX, BEL 20, ISEQ 20, EURO STOXX 50, HSI, HSCEI, Nifty 50, Nifty Next 50, Sensex, ASX 200, NZX 50, TSX 60, KOSPI 200, STI, CSI 300, SET50, LQ45, KLCI, TA-35, Bovespa).
- **cadence**: on refresh (current membership only; no history)
- **terms**: CC BY-SA.
- **auth**: none
- **feeds**: `equity_ohlcv_1d`, `classification`
