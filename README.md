# FP&A Forecasting and Scenario Engine

**Educational, not investment advice.** All default drivers are sample
assumptions for an invented subscription business. They are not a real
company, not a benchmark and not a forecast you should act on.

A driver-based 12-month profit and loss model with three scenarios
(Worst, Base, Best), a tornado sensitivity chart, budget-versus-actual
variance with exception flags, a rolling forecast, Monte Carlo, a
flexible budget, break-even and a headcount plan. Built from Project 3 of
"3 Finance Projects for Your Resume: Complete Build Guide".

## Run it

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/streamlit run app.py
```

Open the URL that Streamlit prints (default `http://localhost:8501`).

Run the tests:

```bash
.venv/bin/python -m pytest tests -q
```

The pure maths lives in `fpa.py`. The page is `app.py`. Styling is in
`ui_theme.py` and `ui_charts.py`.

## Sample numbers (default drivers)

| Scenario | Revenue | EBIT | Net income | Exit customers |
|---|---|---|---|---|
| Worst | 502,923 | -83,531 | -83,531 | 784.7 |
| Base  | 653,169 | 27,653  | 20,264  | 1,126.8 |
| Best  | 818,204 | 139,737 | 110,123 | 1,511.1 |

- Top profit lever: ARPU, plus or minus 10% moves annual EBIT by 37,884.
- Simulated actuals: revenue 651,818, COGS 214,226 (9.3% over budget),
  EBIT 7,744 (72% under budget). Twenty-one exception flags.
- Rolling forecast with four closed months: revenue 652,217, EBIT 26,801.
- Monte Carlo (2,000 runs): P10 -1,897, P50 27,455, P90 57,493,
  probability of a loss 11.7%.
- Break-even: April 2027 (month 4), 1,005 customers needed against 1,041
  in plan.

## Formulas

Customer base, month t (1 to 12):

```
Customers_t = Customers_{t-1} * (1 + growth - churn)
```

Seasonality `s_t` is normalised to average 1.000 before use, so it moves
revenue between months but never changes the annual total:

```
s_t = w_t / mean(w_1..w_12)
Revenue_t = Customers_t * ARPU_t * s_t
ARPU_t = ARPU * (1 + price_rise)   if t >= price_rise_month else ARPU
COGS_t = Revenue_t * cogs_pct
Gross profit_t = Revenue_t - COGS_t
Opex_t = fixed_opex_t + Revenue_t * variable_opex_pct
EBIT_t = Gross profit_t - Opex_t
Tax_t = EBIT_t * tax_rate   if EBIT_t > 0 else 0
Net income_t = EBIT_t - Tax_t
```

Fixed opex grows monthly at `opex_growth`. When the headcount plan is
active, fixed opex is the sum of role salaries from each hire month,
still grown at `opex_growth`.

Variance:

```
Variance = Actual - Budget
Variance % = (Actual - Budget) / Budget
```

Revenue and profit are favourable when higher; costs are favourable when
lower. Variance % is not defined when the budget is zero.

Exception flag: a line-month is flagged when the adverse variance is
strictly more than 5% of the budget. The 5% test uses a tolerance of
1e-9 on the ratio.

Flexible budget:

```
COGS flexed = Actual revenue * budgeted COGS %
COGS volume = Flexed - Budget
COGS efficiency = Actual - Flexed

Opex flexed = Budget fixed opex + Actual revenue * budgeted variable opex %
Opex volume = (Actual revenue - Budget revenue) * budgeted variable opex %
Opex efficiency = Actual opex - Flexed
```

Rolling forecast: actuals replace the budget for the first `n` closed
months; the budget stays for the open months. Tax and net income use
actual columns when present, otherwise they are recalculated from actual
EBIT at the scenario tax rate. Customers stay on plan unless the actuals
include a Customers column.

Monte Carlo: monthly growth, churn and ARPU are drawn from independent
normal distributions around the Base drivers, clipped at zero. The same
forecast maths runs for each draw. Report P10, P50, P90 and the share of
runs with negative annual EBIT. Tax is zero on losses. Same seed gives
the same range.

Break-even:

```
Customers needed_t = fixed opex_t / (ARPU_t * season_t * (1 - cogs_pct - variable_opex_pct))
```

Not reachable when contribution per customer is zero or negative.

## Thresholds and guards

- Churn may be above growth by default. That models a shrinking book
  (the Worst scenario has churn 3% against growth 1% and exits 784.7
  customers). The `driver_warnings` function flags it. Strict rejection is
  available with `validate_drivers(..., allow_shrinking=False)` and
  `forecast(..., allow_shrinking=False)`, and is tested.
- Negative growth or churn is rejected.
- ARPU must be above zero.
- Tax rate must be between 0 and 1.
- COGS % must be between 0 and 1.
- Fixed opex must not be zero.
- Price-rise month must be between 1 and 12.
- Seasonality weights must be 12 numbers. They are normalised to average
  1.000 and a note is shown when normalisation changes them.
- Actuals must be 1 to 12 consecutive rows starting 2027-01. Missing
  months, wrong columns, negative revenue, COGS or opex, and negative
  customer counts are rejected.
- `n_actual` (closed months) must be an integer from 1 to 11. Zero and 12
  are rejected. When actuals cover fewer months than requested, the
  model uses the months that exist.
- Full-year variance needs 12 months of actuals; otherwise it falls back
  to closed months with a note.
- Zero budget gives no variance percentage and is never flagged.
- Monte Carlo runs: 1,000, 2,000 or 5,000. Seed 1 to 9,999.

## Watch-outs

- Exception flags show size, not cause. A COGS flag can come from volume,
  mix, supplier price, waste or booking timing.
- The 5% rule is a filter, not a judgement. Read the dollar variance too.
- Higher sales bring higher variable costs. The flexible budget separates
  volume from efficiency. Only the efficiency part is a true overspend.
- Timing can fake a flag. A bill booked a month early can reverse next
  month.
- Tax flags follow profit. They are not an independent operating problem.
- Budgets can be stale or padded.
- Flags do not show cash. Receivables, payables, capex, churn and
  customer cohorts are outside this model.
- Zero budget means no percentage.
- Sample actuals are invented. Replace them with real data before you
  claim a variance.

## Model limits

- Tax is charged only on positive EBIT. Losses get no tax refund and no
  loss carry-forward.
- A price rise does not change churn. Real price rises often lose
  customers.
- Churn is one constant rate. Real churn depends on cohort age and plan.
- Drivers are deterministic except in the Monte Carlo, which uses
  independent normal draws.
- Headcount salaries grow at the scenario's fixed-opex growth rate. There
  are no one-off bonuses or benefits.
- This is a profit forecast, not a cash flow or balance sheet forecast.
- All default drivers are sample assumptions, not a real company or a
  benchmark.

## Tests and proof

- 77 pytest tests in `tests/test_fpa.py` and `tests/test_stock.py`, all passing.
- `python fpa.py` prints the sample numbers and writes
  `outputs/fpa_model.xlsx`.
- Headless browser checks at 1440 and 390 wide, in dark and light mode,
  with screenshots in `docs/proof/`. Console errors: none. Horizontal
  overflow: none.
- The Excel workbook contains values only, no formulas, and opens without
  errors.

## Deploy on Streamlit Community Cloud

Harshad does this himself. No secrets are needed.

1. Go to `share.streamlit.io` and sign in with GitHub.
2. Click "New app".
3. Repository: `elucidly28-ops/fpa-forecast-engine`.
4. Branch: `main`.
5. Main file path: `app.py`.
6. Python version: 3.12 (or the default). No advanced settings needed.
7. Click "Deploy". The first build takes a few minutes.
8. Share the resulting URL.

The app reads no environment variables and needs no database. All inputs
come from the page.

## Stock edition

The sample driver model stays as it is. The Stock edition company picker is at the
top of the page, above the sample-driver inputs, and a banner shows which mode is
active: Sample drivers or Real stock: TICKER. Section 11 below still holds the
real-stock details (actuals vs assumptions, commentary).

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

## Repo layout

```
fpa.py          pure maths and Excel export
stock.py        Stock edition: company database, Yahoo Finance, real-company model
app.py          Streamlit page loader
_app_part1.py   Streamlit page, part 1 (inputs, forecast, scenarios, tornado)
_app_part2.py   Streamlit page, part 2 (variance, flexible budget, Monte Carlo, export)
_app_stock.py   Stock edition section
ui_theme.py     CSS and Plotly colours
ui_charts.py    chart and HTML helpers
fpa.py + _fpa_part*.py  engine (fpa.py loads the parts)
data/           companies_us.csv
tools/          build_company_db.py and test_all_companies.py
tests/          pytest suite
docs/           run output, test output, proof screenshots and proof CSVs
.streamlit/     theme config
requirements.txt
```

## Resume bullet

"Built a driver-based FP&A forecasting and scenario engine in Python and
Streamlit: 12-month P&L for three scenarios, tornado sensitivity, Monte
Carlo, flexible budget, rolling forecast, exception flags, an Excel export
and a real-stock edition using Yahoo Finance data for 4,700 US-listed
companies, with 77 automated tests plus an all-company proof run."