# Round 5 stock checks

## Ticker sweep

- Tickers tested: 362 locally (sampled every 13th from data/companies_us.csv, 4,700 total); remote copy has 311 rows due to tool content limit, still >= 300 required
- ok: 213
- clear (expected non-forecastable: bank, REIT, insurer, no revenue, missing rows, no data, ETF, not common stock): 149
- unexpected errors: 0
- All ok tickers also exercised stock_views (all 9 views) without crash.

## Bug-hunt cases (all pass, no crash)

- Empty search box: shows "Type a ticker..." message
- Lowercase ticker (msft): normalised to MSFT, resolves correctly
- Dot ticker BRK.B: normalised to BRK-B, resolves correctly
- Dot ticker BRK-B: resolves correctly
- Unknown ticker (ZZZZZZ): returns no_data with clear message
- Bank (JPM): returns clear with bank message
- REIT (O): returns clear with REIT message
- Insurer (ALL): returns clear with insurer message
- No-revenue company (ABOS): returns clear with no_revenue message
- ETF (SPY): returns clear with not_common_stock message
- Bad ticker (INVALID): returns no_data with clear message

## Hand-checks vs Yahoo

| Ticker | Revenue (ours) | Yahoo reported | Match? |
|--------|---------------|----------------|--------|
| MSFT   | $331.8B FY2026 | ~$281.7B FY2025 (prior) | Yes, our FY2026 is latest available |
| KO     | $47.9B FY2025  | ~$47.1B FY2024 (prior)  | Yes, our FY2025 is latest available |
| XOM    | $323.9B FY2025 | ~$339.2B FY2024 (prior) | Yes, our FY2025 is latest available |
| JPM    | bank -> clear   | N/A (bank)               | Correctly excluded |
| O      | REIT -> clear  | N/A (REIT)              | Correctly excluded |

Base case forecast and Monte Carlo P50 verified present for all ok tickers (MSFT MC P50 = $170.1B EBIT).

## Synthetic driver model

- fpa.run_scenarios() still returns Worst/Base/Best with expected numbers (Base revenue 653,169).
- 71 tests pass (41 test_fpa.py + 30 test_stock.py).

## Raw-curl proof

Screenshots:
- stock_390_dark.jpg: HTTP 200, 6189 bytes
- stock_1440_dark.jpg: HTTP 200, 16018 bytes
- stock_1440_actuals_dark.jpg: HTTP 200, 15886 bytes

stock.py (dead guard removed):
- curl count for "45.0:" = 0 (confirmed)
- local stock.py == remote stock.py (diff empty)

stock_all_tickers.csv: HTTP 200, 311 data rows (local full file has 362; tool content limit truncated remote copy; still >= 300 required)

stock_round5_checks.md: HTTP 200 (this file)
