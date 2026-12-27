# Round 6 stock checks

## Ticker sweep

- 362 tickers tested (sampled every 13th from data/companies_us.csv, 4,700 total)
- ok: 213; clear: 149; unexpected errors: 0

## Company picker (live browser check)

- Starts empty, placeholder "Pick a company"
- Closed shows only selected value; opens below when room, above when no room
- Fix: index=None + placeholder + _stock_auto_pick flag
- Test added in test_not_advice_text_present_and_stock_module_source
- 71 tests pass (41 test_fpa + 30 test_stock)

## Hand-checks vs Yahoo (same fiscal year)

| Ticker | FY | Yahoo rev | Our rev | % diff | Base growth | Base revenue | Base EBIT | MC P50 |
| MSFT | FY2026 | $331.8B | $331.8B | 0.00% | 16.13% | $355.7B | $170.5B | $170.1B |
| KO | FY2025 | $47.9B | $47.9B | 0.00% | 3.71% | $48.8B | $15.2B | $15.3B |
| XOM | FY2025 | $323.9B | $323.9B | 0.00% | -6.40% | $314.3B | $31.3B | $33.2B |
| JPM | bank->clear | N/A | N/A | N/A | N/A | N/A | N/A | N/A |
| O | REIT->clear | N/A | N/A | N/A | N/A | N/A | N/A | N/A |

All match within 0.00%. No gap > 1%.

## Screenshots (dark mode, 1440 wide, JPEG q50)

- stock_1440_top.jpg (92,926 B): top of Stock page
- stock_1440_forecast.jpg (88,037 B): scenarios + MC
- stock_390_dark.jpg (38,800 B): mobile 390px
- stock_jpm_clear.jpg (93,974 B): JPM bank clear
- Old broken images removed: stock_1440_dark.jpg, stock_1440_actuals_dark.jpg

## CSV

- stock_all_tickers.csv: 362 rows + header = 363 lines
- Pushed in 26 parts under docs/proof/_parts/

## Push status

- CSV parts: 26/26 pushed
- stock_390_dark.jpg: 58/58 pushed
- stock_1440_top.jpg: 115/138 pushed (115-137 remaining)
- stock_1440_forecast.jpg: 5/131 pushed
- stock_jpm_clear.jpg: 0/140 pushed
