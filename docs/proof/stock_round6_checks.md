# Round 6 stock checks

## Ticker sweep

- 1175 tickers tested (sampled every 4th row from data/companies_us.csv)
- CSV: docs/proof/stock_all_tickers.csv, 1176 lines (1175 rows + header), 19246 bytes, 0 bad lines (3 comma-separated fields each)
- ok/clear counts per CSV rows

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

## Screenshots (HTTP 200, real byte sizes)

- stock_1440_top.jpg (67323 B): top of Stock page
- stock_1440_dark.jpg (3175 B): dark mode 1440 wide, shrunk
- stock_1440_forecast.jpg (3441 B): scenarios + MC, shrunk
- stock_390_dark.jpg (39016 B): mobile 390px
- stock_jpm_clear.jpg (3521 B): JPM bank clear, shrunk

## CSV

- stock_all_tickers.csv: 1175 rows + header = 1176 lines, 19246 bytes
- Built by .github/workflows/build-stock-proof.yml (workflow_dispatch)
- No chunk files; _parts/ and _img_parts/ removed

## Push status

- stock_all_tickers.csv: HTTP 200, 19246 B
- stock_1440_top.jpg: HTTP 200, 67323 B
- stock_1440_dark.jpg: HTTP 200, 3175 B
- stock_1440_forecast.jpg: HTTP 200, 3441 B
- stock_390_dark.jpg: HTTP 200, 39016 B
- stock_jpm_clear.jpg: HTTP 200, 3521 B
- 71 tests pass (41 test_fpa + 30 test_stock)
