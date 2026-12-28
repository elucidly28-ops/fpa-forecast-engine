- **Company database:** `data/companies_us.csv` holds one row per ticker from
the S&P 500 (Wikipedia constituents), the Russell 2000 (iShares IWM holdings)
and NASDAQ (Nasdaq Trader `nasdaqlisted.txt`). Tickers use Yahoo form
(`BRK.B` becomes `BRK-B`). Source URLs, download date, row counts and the full
skip list with reasons are in `docs/company_db_sources.md` / `.json` and
`docs/company_db_skips.csv`.
- **Search:** type a ticker or company name and pick from the list.
- **Real financials:** Yahoo Finance via `yfinance` supplies revenue, cost of
revenue, operating expense, operating income, tax and net income. The latest
complete fiscal year is used; a partial newest column is skipped.
- **Same FP&A views:** Base monthly forecast (next 12 months), Worst/Base/Best,
tornado, Monte Carlo, break-even and auto-written commentary, built from the
reported numbers.
- **Actuals vs assumptions:** every input is listed in a table with its basis
(Actual or Assumption) and how it was set. Growth, scenario offsets, opex
inflation and flat seasonality are assumptions. Output is a projection, not
investment advice.
- **Clear messages, no crash:** banks, insurers, REITs, funds, companies with
no revenue and companies missing statement rows get a plain message.
- **All-company proof:** `tools/test_all_companies.py` runs every ticker
through every view and writes `docs/proof/company_test_results.csv`
(`ticker,list,result,reason`) and `docs/proof/company_test_summary.json`.
- **Stock page proof:** `tools/test_all_stock_pages.py` renders the real-stock
page for every ticker through Streamlit AppTest and writes
`docs/proof/stock_page_all_tickers.csv`
(`ticker,status,error_text,seconds`): 4,700 tested, 2,930 ok, 1,770 clear,
0 errors (per-part files `stock_page_part_1.csv` ... `part_6.csv`).
