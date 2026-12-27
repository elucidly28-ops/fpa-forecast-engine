# US company database sources

- Generated: 2026-12-27T10:09:00Z
- Final rows in `data/companies_us.csv`: **4700**
- Ticker form: Yahoo Finance form: upper case, dots replaced by dashes (BRK.B -> BRK-B).

## Sources

| List | URL | Rows downloaded | Accepted | Skipped |
| --- | --- | ---: | ---: | ---: |
| sp500 | https://en.wikipedia.org/wiki/List_of_S%26P_500_companies | 503 | 503 | 0 |
| russell2000 | https://portfolio-terminal.com/etf/iwm/holdings.csv | 1969 | 1967 | 2 |
| nasdaq | https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt | 5586 | 3592 | 1994 |

- Russell 2000 holdings as of: 2026-12-24. Portfolio Terminal mirror of the iShares IWM holdings file; the direct iShares URL returned HTTP 403 from the build host on the download date.
- Official iShares URL (HTTP 403 from the build host): https://www.ishares.com/us/products/239710/ishares-russell-2000-etf/latest-holdings.csv
- Exchange lookup: https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt (HTTP 200, 7718 rows).

## Tickers by list

- sp500: 503
- russell2000: 1966
- nasdaq: 3592

## Skip list

Full list: `docs/company_db_skips.csv` (1996 rows).

| List | Reason | Count |
| --- | --- | ---: |
| nasdaq | ETF or fund, not a company | 1303 |
| nasdaq | test issue | 8 |
| nasdaq | warrant, unit or right (5-letter symbol ending W, U or R) | 683 |
| russell2000 | cash or blank line in holdings file | 2 |
