"""Build docs/proof/stock_all_tickers.csv from real Yahoo Finance runs.

Reads data/companies_us.csv, takes every N-th row (so the sample covers the
whole table), runs the real-stock classifier on each ticker, and writes
docs/proof/stock_all_tickers.csv with columns: ticker,result,reason.

result is "ok" or "clear". reason is the classifier code (empty for "ok").

Run:  python tools/proof_all_tickers.py [--step 4] [--workers 3] [--limit N]
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import stock  # noqa: E402

OUT_CSV = ROOT / "docs" / "proof" / "stock_all_tickers.csv"
COMPANIES = ROOT / "data" / "companies_us.csv"


def run_one(ticker: str) -> tuple[str, str, str]:
    try:
        r = stock.analyse_ticker(ticker)
    except Exception as exc:  # defensive
        return ticker, "clear", f"error: {exc}"
    if r.status == "ok":
        return ticker, "ok", ""
    return ticker, "clear", r.reason or "clear"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--step", type=int, default=4, help="take every N-th row")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--limit", type=int, default=0, help="cap number of tickers (0 = all sampled)")
    parser.add_argument("--out", default=str(OUT_CSV))
    args = parser.parse_args()

    with COMPANIES.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        all_rows = list(reader)
    sampled = all_rows[:: max(1, args.step)]
    if args.limit:
        sampled = sampled[: args.limit]
    tickers = [r["ticker"] for r in sampled]
    print(f"Sampling {len(tickers)} tickers (step={args.step}) from {len(all_rows)} companies")

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    results: list[tuple[str, str, str]] = []
    started = time.time()
    done = 0
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = {pool.submit(run_one, t): t for t in tickers}
        for fut in as_completed(futures):
            results.append(fut.result())
            done += 1
            if done % 100 == 0:
                rate = done / max(time.time() - started, 1e-9)
                print(f"  {done}/{len(tickers)} done ({rate:.1f}/s)", flush=True)

    results.sort(key=lambda r: r[0])
    with out_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["ticker", "result", "reason"])
        writer.writerows(results)

    ok = sum(1 for r in results if r[1] == "ok")
    clear = sum(1 for r in results if r[1] == "clear")
    print(f"Wrote {out_path} with {len(results)} rows (ok={ok}, clear={clear}) in {time.time()-started:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
