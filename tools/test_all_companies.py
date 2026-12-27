"""Test every ticker in data/companies_us.csv on every Stock edition view.

For each ticker: pull real financials from Yahoo Finance (yfinance), build the
Stock edition result, and run the same view builders the page uses
(stock.stock_views: actuals, assumptions, forecast, scenarios, tornado,
Monte Carlo, break-even, commentary). Any exception or malformed view is an
unexpected error.

Outputs
-------
docs/proof/company_test_results.csv   ticker,list,result,reason
docs/proof/company_test_summary.json  counts and breakdown

Run:  python tools/test_all_companies.py [--workers 8] [--limit N]
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import json
import math
import os
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import stock  # noqa: E402

RESULTS_CSV = ROOT / "docs" / "proof" / "company_test_results.csv"
SUMMARY_JSON = ROOT / "docs" / "proof" / "company_test_summary.json"
DEFAULT_CACHE = Path("/tmp/stock_cache.jsonl")

EXPECTED_VIEWS = (
    "actuals",
    "assumptions",
    "forecast",
    "summary",
    "scenarios",
    "tornado",
    "monte_carlo",
    "breakeven",
    "commentary",
)


def load_cache(path: Path) -> dict[str, dict]:
    cache: dict[str, dict] = {}
    if path.exists():
        with path.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if "ticker" in obj:
                    cache[obj["ticker"]] = obj
    return cache


def save_cache_row(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(obj) + "\n")


def fin_from_cache(obj: dict) -> stock.Financials:
    allowed = {f.name for f in dataclasses.fields(stock.Financials)}
    data = {k: v for k, v in obj.items() if k in allowed}
    hist = data.get("revenue_history") or []
    data["revenue_history"] = [(str(a), float(b)) for a, b in hist]
    return stock.Financials(**data)


def fin_to_cache(fin: stock.Financials) -> dict:
    obj = dataclasses.asdict(fin)
    obj["revenue_history"] = [[a, b] for a, b in fin.revenue_history]
    return obj


def check_views(result: stock.StockResult) -> str:
    """Run every view builder and validate its shape. Raises on any problem."""
    views = stock.stock_views(result)
    missing = [k for k in EXPECTED_VIEWS if k not in views]
    if missing:
        raise AssertionError(f"missing views: {', '.join(missing)}")
    actuals = views["actuals"]
    assumptions = views["assumptions"]
    forecast = views["forecast"]
    summary = views["summary"]
    tornado = views["tornado"]
    if not isinstance(actuals, pd.DataFrame) or actuals.empty:
        raise AssertionError("actuals table is empty")
    if not isinstance(assumptions, pd.DataFrame) or assumptions.empty:
        raise AssertionError("assumptions table is empty")
    if not isinstance(forecast, pd.DataFrame) or len(forecast) != stock.fpa.N_MONTHS:
        raise AssertionError("forecast does not have 12 monthly rows")
    numeric = forecast.select_dtypes(include=[np.number])
    if numeric.empty or not np.isfinite(numeric.to_numpy(dtype=float)).all():
        raise AssertionError("forecast has non-finite values")
    if not isinstance(summary, pd.DataFrame) or not {"Worst", "Base", "Best"}.issubset(
        set(summary.index)
    ):
        raise AssertionError("scenario summary lacks Worst/Base/Best")
    if not isinstance(tornado, pd.DataFrame) or tornado.empty:
        raise AssertionError("tornado table is empty")
    if not np.isfinite(tornado.to_numpy(dtype=float)).all():
        raise AssertionError("tornado has non-finite values")
    mc = views["monte_carlo"]
    for key in ("p10", "p50", "p90", "probability_of_loss"):
        if not isinstance(mc.get(key), (int, float)) or not math.isfinite(float(mc[key])):
            raise AssertionError(f"Monte Carlo {key} is not finite")
    if not (0.0 <= float(mc["probability_of_loss"]) <= 1.0):
        raise AssertionError("Monte Carlo probability is outside 0..1")
    be = views["breakeven"]
    for key in (
        "month",
        "month_number",
        "revenue_needed_at_turn",
        "revenue_at_turn",
        "revenue_needed_last",
        "revenue_last",
    ):
        if key not in be:
            raise AssertionError(f"break-even result is missing {key}")
    text = views["commentary"]
    if not isinstance(text, str) or len(text) < 40:
        raise AssertionError("commentary is empty or too short")
    return (
        "model built; all 8 FP&A views checked: actuals, assumptions, forecast, "
        "scenarios, tornado, Monte Carlo, break-even, commentary"
    )


def test_one(ticker: str, cache_row: dict | None) -> tuple[dict, dict | None]:
    """Return (result row, cache row to append). Never raises."""
    try:
        if cache_row is not None:
            fin = fin_from_cache(cache_row)
            new_cache = None
        else:
            fin = stock.fetch_financials(ticker)
            # Only cache companies that returned statement rows. Empty answers
            # (often a throttled Yahoo request) are fetched again on a re-run.
            new_cache = fin_to_cache(fin) if (fin.fiscal_year or fin.revenue is not None) else None
        result = stock.analyse_financials(fin)
        if result.status == "ok":
            reason = check_views(result)
            row = {"ticker": ticker, "result": "ok", "reason": reason, "error": False}
        else:
            msg = result.message.strip().replace("\n", " ")
            row = {
                "ticker": ticker,
                "result": "clear message",
                "reason": f"{result.reason}: {msg}",
                "error": False,
            }
        return row, new_cache
    except Exception as exc:
        tb = traceback.format_exc(limit=4).replace("\n", " | ")
        row = {
            "ticker": ticker,
            "result": "error",
            "reason": f"UNEXPECTED {type(exc).__name__}: {exc} | {tb}",
            "error": True,
        }
        return row, None


def fetch_with_retry(ticker: str, cache_row: dict | None) -> tuple[dict, dict | None]:
    row, new_cache = test_one(ticker, cache_row)
    if cache_row is None and (row["error"] or row["reason"].startswith("no_data")):
        # Retry once: a throttled request looks like an empty company.
        time.sleep(0.8)
        retry_row, retry_cache = test_one(ticker, None)
        if retry_row["error"] and not row["error"]:
            return row, new_cache
        if not retry_row["reason"].startswith("no_data") or not new_cache:
            row, new_cache = retry_row, retry_cache
        elif not new_cache:
            new_cache = retry_cache
    return row, new_cache


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--limit", type=int, default=0, help="0 = every ticker")
    parser.add_argument("--start", type=int, default=0, help="first row index (for chunked runs)")
    parser.add_argument("--end", type=int, default=0, help="stop row index, exclusive (0 = to the end)")
    parser.add_argument("--cache", default=str(DEFAULT_CACHE))
    parser.add_argument("--out", default=str(RESULTS_CSV))
    args = parser.parse_args()

    companies = stock.load_companies()
    if args.limit:
        companies = companies.head(args.limit)
    if args.start or args.end:
        companies = companies.iloc[args.start : (args.end or None)]
    rows_db = companies.to_dict("records")
    cache_path = Path(args.cache)
    cache = load_cache(cache_path)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_rows: list[dict] = []
    started = time.time()
    done = 0

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = {
            pool.submit(fetch_with_retry, rec["ticker"], cache.get(rec["ticker"])): rec
            for rec in rows_db
        }
        for fut in as_completed(futures):
            rec = futures[fut]
            row, new_cache = fut.result()
            if new_cache is not None:
                save_cache_row(cache_path, new_cache)
            out_rows.append(
                {
                    "ticker": rec["ticker"],
                    "list": stock.lists_label(rec["sources"]),
                    "result": row["result"],
                    "reason": row["reason"],
                    "_error": row["error"],
                }
            )
            done += 1
            if done % 250 == 0:
                rate = done / max(time.time() - started, 1e-9)
                print(
                    f"  {done}/{len(rows_db)} tested ({rate:.1f}/s, "
                    f"{time.time() - started:.0f}s)",
                    flush=True,
                )

    out_rows.sort(key=lambda r: r["ticker"])
    fields = ["ticker", "list", "result", "reason"]
    with out_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for r in out_rows:
            writer.writerow({k: r[k] for k in fields})

    ok = sum(1 for r in out_rows if r["result"] == "ok")
    clear_rows = [r for r in out_rows if r["result"] == "clear message"]
    errors = [r for r in out_rows if r["_error"]]
    reason_counts: dict[str, int] = {}
    for r in clear_rows:
        code = r["reason"].split(":", 1)[0]
        reason_counts[code] = reason_counts.get(code, 0) + 1

    summary = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "database_rows": int(len(stock.load_companies())),
        "tested": len(out_rows),
        "ok": ok,
        "handled_with_clear_message": len(clear_rows),
        "unexpected_errors": len(errors),
        "clear_message_reasons": dict(sorted(reason_counts.items())),
        "seconds": round(time.time() - started, 1),
        "views_checked_per_ok_company": list(EXPECTED_VIEWS),
        "results_csv": str(out_path.relative_to(ROOT)) if out_path.is_relative_to(ROOT) else str(out_path),
    }
    SUMMARY_JSON.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("")
    print("Company test results")
    print(f"  database rows           : {summary['database_rows']}")
    print(f"  tested                  : {summary['tested']}")
    print(f"  ok                      : {summary['ok']}")
    print(f"  handled with clear msg  : {summary['handled_with_clear_message']}")
    print(f"  unexpected errors       : {summary['unexpected_errors']}")
    print(f"  clear message reasons   : {summary['clear_message_reasons']}")
    print(f"  seconds                 : {summary['seconds']}")
    if errors:
        print("  first errors:")
        for r in errors[:10]:
            print("   ", r["ticker"], r["reason"][:300])
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
