# Stock edition browser checks (2026-12-27)

Checked with a headless Chromium browser against the Streamlit app assembled
from the files on `main` (fpa parts, app parts, `stock.py`, `_stock_views.py`,
`_app_stock.py`, `data/companies_us.csv`), port 3000.

## Screens

- 1440 x 1000, dark mode: section "11 Stock edition: forecast a real company",
  search box "Search a company by ticker or name", quick picks (Try Apple,
  Try Microsoft, Try a bank, Try a REIT).
- 1440 x 1000, dark mode, Microsoft selected: actuals table, assumptions
  table, scenarios, monthly P&L, tornado, Monte Carlo, break-even cards,
  commentary.
- 390 x 844, dark mode: same section at phone width.
- Local screenshots (not committed because of size):
  `stock_1440_dark.png`, `stock_1440_actuals_dark.png`, `stock_390_dark.png`.

## Results

| Check | Result |
| --- | --- |
| Apple (AAPL) | Status ok. Actual revenue $478.83B, Base revenue $495.80B, Base EBIT $165.31B, top lever cost of revenue %. Actuals table, assumptions table, scenarios, tornado, Monte Carlo, break-even cards and commentary all render. |
| JPMorgan (JPM) | Clear message: bank. No forecast, no error. |
| Streamlit exceptions in page | None (no "Traceback" in the page for AAPL, MSFT, JPM). |
| Horizontal overflow at 1440 | None (`scrollWidth == clientWidth == 1440`). |
| Horizontal overflow at 390 | None (`scrollWidth == clientWidth == 390`). |
| Dark mode | No white boxes; panels keep the dark theme. |

## Bug found and fixed during this check

- Break-even: the page reads `month_number` from `stock_views`. It was missing
  at first and caused an error on every modelled company. Fixed in
  `_stock_views.py` (`views["breakeven"]["month_number"]`) and covered by
  `tests/test_stock.py::test_real_company_model_builds_every_fpa_view` and by
  `tools/test_all_companies.py::check_views`.
