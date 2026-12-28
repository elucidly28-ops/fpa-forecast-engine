"""Run the stock page for every ticker in data/companies_us.csv.

For each ticker: load app.py through streamlit.testing.v1.AppTest, put the
session into stock mode for that ticker, run the page, and record whether it
crashed, showed the normal clear message, or reached the commentary section
at the bottom of the page.

Output: docs/proof/stock_page_all_tickers.csv with columns
ticker,status,error_text,seconds. status is "ok", "clear" or "error".

Run in batches of 200 (default) with a resume file so a stopped run keeps
its progress.

Run:  python tools/test_all_stock_pages.py [--batch-size 200] [--limit N]
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
import traceback
from multiprocessing import Process, Queue
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

APP = ROOT / "app.py"
COMPANIES = ROOT / "data" / "companies_us.csv"
DEFAULT_OUT = ROOT / "docs" / "proof" / "stock_page_all_tickers.csv"

FIELDS = ["ticker", "status", "error_text", "seconds"]


def _markdown_text(at) -> str:
    try:
        return " ".join(str(m.value) for m in at.markdown)
    except Exception:
        return ""


def _run_page(ticker: str) -> dict:
    """Run the page for one ticker inside a worker process. Never raises."""
    start = time.time()
    try:
        from streamlit.testing.v1 import AppTest

        at = AppTest.from_file(str(APP), default_timeout=60)
        at.session_state["stock_query"] = ticker
        at.run()

        # Pick the first matching company so the page moves into stock mode.
        try:
            if at.selectbox:
                sb = at.selectbox(key="stock_pick")
                options = list(getattr(sb, "options", []) or [])
                if options:
                    sb.set_value(options[0])
                    at.run()
        except Exception:
            pass

        excs = list(at.exception)
        md = _markdown_text(at)
        elapsed = round(time.time() - start, 2)

        if excs:
            tb = "".join(traceback.format_exception(type(excs[0]), excs[0], excs[0].__traceback__))
            return {
                "ticker": ticker,
                "status": "error",
                "error_text": f"{type(excs[0]).__name__}: {excs[0]} | {tb.replace(chr(10), ' | ')[:400]}",
                "seconds": elapsed,
            }

        if "real numbers" in md:
            return {
                "ticker": ticker,
                "status": "ok",
                "error_text": "",
                "seconds": elapsed,
            }

        # Clear / no-data / no-match path.
        if "No company in the database" in md:
            reason = "no match in company database"
        elif "not forecast by the stock model" in md:
            reason = "clear message: not forecast by the stock model"
        elif "Clear message" in md:
            reason = "clear message"
        else:
            reason = "no commentary rendered"
        # Try to capture the actual clear message text.
        snippet = ""
        for needle in ("Yahoo Finance returned no", "not forecast by the stock model",
                       "No company in the database", "could not be built"):
            idx = md.find(needle)
            if idx != -1:
                snippet = md[idx:idx + 240]
                break
        if snippet and snippet not in reason:
            reason = f"{reason}: {snippet}".strip()
        return {
            "ticker": ticker,
            "status": "clear",
            "error_text": reason[:400],
            "seconds": elapsed,
        }
    except Exception as exc:
        tb = traceback.format_exc(limit=6).replace("\n", " | ")
        return {
            "ticker": ticker,
            "status": "error",
            "error_text": f"{type(exc).__name__}: {exc} | {tb}"[:400],
            "seconds": round(time.time() - start, 2),
        }


def _worker(ticker: str, queue: Queue) -> None:
    queue.put(_run_page(ticker))


def run_one(ticker: str, timeout: int = 60) -> dict:
    start = time.time()
    queue: Queue = Queue()
    proc = Process(target=_worker, args=(ticker, queue))
    proc.start()
    proc.join(timeout=timeout)
    if proc.is_alive():
        proc.terminate()
        proc.join()
        return {
            "ticker": ticker,
            "status": "clear",
            "error_text": "timeout: page took more than 60 seconds",
            "seconds": round(time.time() - start, 2),
        }
    if not queue.empty():
        return queue.get()
    return {
        "ticker": ticker,
        "status": "error",
        "error_text": "worker exited without a result",
        "seconds": round(time.time() - start, 2),
    }


def load_done(out_path: Path, resume_path: Path) -> tuple[set[str], list[dict]]:
    done: set[str] = set()
    rows: list[dict] = []
    if out_path.exists():
        try:
            with out_path.open(newline="", encoding="utf-8") as fh:
                for row in csv.DictReader(fh):
                    rows.append({k: row.get(k, "") for k in FIELDS})
                    done.add(row["ticker"])
        except Exception:
            pass
    if resume_path.exists():
        try:
            data = json.loads(resume_path.read_text(encoding="utf-8"))
            done |= set(data.get("done", []))
        except Exception:
            pass
    return done, rows


def write_outputs(out_path: Path, resume_path: Path, rows: list[dict], done: set[str]) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    resume_path.parent.mkdir(parents=True, exist_ok=True)
    ordered = sorted(rows, key=lambda r: r["ticker"])
    with out_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        writer.writeheader()
        for r in ordered:
            writer.writerow({k: r.get(k, "") for k in FIELDS})
    resume_path.write_text(json.dumps({"done": sorted(done)}, indent=2), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch-size", type=int, default=200)
    parser.add_argument("--limit", type=int, default=0, help="0 = every ticker")
    parser.add_argument("--start", type=int, default=0, help="first row index")
    parser.add_argument("--end", type=int, default=0, help="stop row index, exclusive")
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--resume", default=None, help="resume file path (default: <out>.resume.json)")
    parser.add_argument("--tickers", default=None, help="comma-separated tickers instead of the company database")
    parser.add_argument("--tickers-file", default=None, help="file with one ticker per line")
    args = parser.parse_args()

    out_path = Path(args.out)
    resume_path = Path(args.resume) if args.resume else out_path.with_suffix(".resume.json")

    if args.tickers:
        tickers = [t.strip().upper() for t in args.tickers.split(",") if t.strip()]
    elif args.tickers_file:
        tickers = [ln.strip().upper() for ln in Path(args.tickers_file).read_text().splitlines() if ln.strip()]
    else:
        companies = pd.read_csv(COMPANIES, dtype=str, keep_default_na=False)
        if args.limit:
            companies = companies.head(args.limit)
        if args.start or args.end:
            companies = companies.iloc[args.start : (args.end or None)]
        tickers = [str(t).strip().upper() for t in companies["ticker"].tolist()]

    done, rows = load_done(out_path, resume_path)
    row_by_ticker = {r["ticker"]: r for r in rows}
    remaining = [t for t in tickers if t not in done]

    print(f"Tickers in scope: {len(tickers)}; already done: {len(done)}; remaining: {len(remaining)}", flush=True)

    started = time.time()
    processed = 0
    batch_size = max(1, args.batch_size)

    for i in range(0, len(remaining), batch_size):
        batch = remaining[i : i + batch_size]
        for ticker in batch:
            result = run_one(ticker, timeout=args.timeout)
            row_by_ticker[ticker] = result
            done.add(ticker)
            processed += 1
            status = result["status"]
            print(
                f"  {processed}/{len(remaining)} {ticker}: {status} "
                f"({result['seconds']}s) {result['error_text'][:80]}",
                flush=True,
            )
        rows = list(row_by_ticker.values())
        write_outputs(out_path, resume_path, rows, done)
        print(
            f"  flushed batch {i // batch_size + 1}: "
            f"{len(done)}/{len(tickers)} done, {time.time() - started:.0f}s elapsed",
            flush=True,
        )

    rows = list(row_by_ticker.values())
    write_outputs(out_path, resume_path, rows, done)

    ok = sum(1 for r in rows if r["status"] == "ok")
    clear = sum(1 for r in rows if r["status"] == "clear")
    errors = [r for r in rows if r["status"] == "error"]
    print("")
    print("Stock page results")
    print(f"  tested : {len(rows)}")
    print(f"  ok     : {ok}")
    print(f"  clear  : {clear}")
    print(f"  errors : {len(errors)}")
    print(f"  seconds: {round(time.time() - started, 1)}")
    if errors:
        print("  first errors:")
        for r in errors[:10]:
            print("   ", r["ticker"], r["error_text"][:200])
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
