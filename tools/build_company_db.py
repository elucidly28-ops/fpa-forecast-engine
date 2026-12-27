"""Build data/companies_us.csv from three public lists.

Sources
-------
1. S&P 500: Wikipedia "List of S&P 500 companies" constituents table.
2. Russell 2000: iShares IWM holdings CSV. The iShares site returns HTTP 403
   from this build host, so the file is read from the Portfolio Terminal
   mirror of the iShares holdings file (dated in the file header).
3. NASDAQ: Nasdaq Trader symbol directory nasdaqlisted.txt.

Outputs
-------
data/companies_us.csv        ticker,name,sources,exchange
docs/company_db_sources.json source URLs, download date, row counts, skips
docs/company_db_sources.md   same note in readable form
docs/company_db_skips.csv    every dropped row with its reason

Run:  python tools/build_company_db.py
"""

from __future__ import annotations

import csv
import io
import json
import re
import sys
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
DOCS_DIR = ROOT / "docs"

UA = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
    )
}

SOURCES = {
    "sp500": "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies",
    "russell2000": "https://portfolio-terminal.com/etf/iwm/holdings.csv",
    "nasdaq": "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt",
}
OTHER_LISTED_URL = "https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt"
ISHARES_URL = (
    "https://www.ishares.com/us/products/239710/ishares-russell-2000-etf/"
    "latest-holdings.csv"
)
ISHARES_MIRROR_NOTE = (
    "Portfolio Terminal mirror of the iShares IWM holdings file; the direct "
    "iShares URL returned HTTP 403 from the build host on the download date."
)

TICKER_RE = re.compile(r"^[A-Z][A-Z0-9-]{0,6}$")
EXCHANGE_MAP = {
    "A": "NYSE American",
    "N": "NYSE",
    "P": "NYSE Arca",
    "Z": "Cboe",
    "V": "IEX",
}


def normalise_ticker(raw: str) -> str:
    return str(raw).strip().upper().replace(".", "-").replace("/", "-")


def clean_name(raw: str) -> str:
    name = re.sub(r"\s+", " ", str(raw)).strip()
    name = re.sub(r"\s*-\s*Common Stock.*$", "", name, flags=re.I)
    name = re.sub(r"\s+Common Stock\s*$", "", name, flags=re.I)
    name = re.sub(r"\s+Class [A-Z]\s+Common Stock\s*$", "", name, flags=re.I)
    name = re.sub(r"\s+Ordinary Shares\s*$", "", name, flags=re.I)
    return name.strip(" ,-")


def fetch_text(url: str) -> tuple[int, str]:
    resp = requests.get(url, headers=UA, timeout=60)
    return resp.status_code, resp.text


def main() -> int:
    DATA_DIR.mkdir(exist_ok=True)
    DOCS_DIR.mkdir(exist_ok=True)
    today = date.today().isoformat()
    download_stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    skips: list[dict[str, str]] = []
    records: dict[str, dict[str, str]] = {}
    source_stats: dict[str, dict] = {}

    def add(
        ticker: str,
        name: str,
        source: str,
        exchange: str = "",
    ) -> None:
        rec = records.get(ticker)
        if rec is None:
            records[ticker] = {
                "ticker": ticker,
                "name": name,
                "sources": [source],
                "exchange": exchange,
            }
            return
        if source not in rec["sources"]:
            rec["sources"].append(source)
        if not rec["exchange"] and exchange:
            rec["exchange"] = exchange

    # --- exchange lookup from Nasdaq Trader otherlisted + nasdaqlisted -----
    exchange_by_symbol: dict[str, str] = {}
    other_status, other_text = fetch_text(OTHER_LISTED_URL)
    other_rows = 0
    if other_status == 200:
        other_lines = other_text.splitlines()
        if other_lines and "|" in other_lines[0]:
            header = other_lines[0].split("|")
            for line in other_lines[1:]:
                if "File Creation Time" in line or "|" not in line:
                    continue
                parts = line.split("|")
                if len(parts) < 8:
                    continue
                other_rows += 1
                sym = normalise_ticker(parts[0])
                exch = EXCHANGE_MAP.get(parts[2].strip().upper(), parts[2].strip())
                if sym and exch and sym not in exchange_by_symbol:
                    exchange_by_symbol[sym] = exch

    # --- 1. S&P 500 (Wikipedia) --------------------------------------------
    wiki_status, wiki_html = fetch_text(SOURCES["sp500"])
    sp_rows = 0
    sp_accepted = 0
    if wiki_status != 200:
        raise RuntimeError(f"Wikipedia returned HTTP {wiki_status}")
    tables = pd.read_html(io.StringIO(wiki_html))
    sp_table = tables[0]
    sp_rows = len(sp_table)
    for _, row in sp_table.iterrows():
        raw_symbol = str(row["Symbol"])
        ticker = normalise_ticker(raw_symbol)
        name = clean_name(row["Security"])
        if not TICKER_RE.match(ticker):
            skips.append({"ticker": raw_symbol, "name": name, "list": "sp500", "reason": "ticker not in common-stock form"})
            continue
        add(ticker, name, "sp500", exchange_by_symbol.get(ticker, ""))
        sp_accepted += 1
    source_stats["sp500"] = {
        "url": SOURCES["sp500"],
        "rows_downloaded": sp_rows,
        "rows_accepted": sp_accepted,
        "rows_skipped": sp_rows - sp_accepted,
    }

    # --- 2. Russell 2000 (IWM holdings CSV mirror) --------------------------
    iwm_status, iwm_text = fetch_text(SOURCES["russell2000"])
    if iwm_status != 200:
        raise RuntimeError(f"IWM mirror returned HTTP {iwm_status}")
    iwm_as_of = ""
    iwm_rows = 0
    iwm_accepted = 0
    iwm_lines = [ln for ln in iwm_text.splitlines() if ln.strip()]
    if iwm_lines and iwm_lines[0].startswith("#"):
        m = re.search(r"as of (\d{4}-\d{2}-\d{2})", iwm_lines[0])
        if m:
            iwm_as_of = m.group(1)
    iwm_reader = csv.DictReader(
        [ln for ln in iwm_text.splitlines() if not ln.startswith("#") and ln.strip()]
    )
    for row in iwm_reader:
        ticker_raw = (row.get("ticker") or "").strip()
        name = clean_name(row.get("name") or "")
        iwm_rows += 1
        if not ticker_raw:
            skips.append({"ticker": "", "name": name, "list": "russell2000", "reason": "cash or blank line in holdings file"})
            continue
        ticker = normalise_ticker(ticker_raw)
        if not TICKER_RE.match(ticker):
            skips.append({"ticker": ticker_raw, "name": name, "list": "russell2000", "reason": "ticker not in common-stock form (warrant, unit, right, preferred or foreign line)"})
            continue
        add(ticker, name, "russell2000", exchange_by_symbol.get(ticker, ""))
        iwm_accepted += 1
    source_stats["russell2000"] = {
        "url": SOURCES["russell2000"],
        "url_official": ISHARES_URL,
        "note": ISHARES_MIRROR_NOTE,
        "holdings_as_of": iwm_as_of,
        "rows_downloaded": iwm_rows,
        "rows_accepted": iwm_accepted,
        "rows_skipped": iwm_rows - iwm_accepted,
    }

    # --- 3. NASDAQ (Nasdaq Trader symbol directory) -------------------------
    nq_status, nq_text = fetch_text(SOURCES["nasdaq"])
    if nq_status != 200:
        raise RuntimeError(f"nasdaqlisted.txt returned HTTP {nq_status}")
    nq_lines = nq_text.splitlines()
    nq_rows = 0
    nq_accepted = 0
    nq_header = nq_lines[0].split("|")
    for line in nq_lines[1:]:
        if "File Creation Time" in line or "|" not in line:
            continue
        parts = line.split("|")
        if len(parts) < len(nq_header):
            continue
        row = dict(zip(nq_header, parts))
        nq_rows += 1
        raw_symbol = (row.get("Symbol") or "").strip()
        name = clean_name(row.get("Security Name") or "")
        ticker = normalise_ticker(raw_symbol)
        if (row.get("Test Issue") or "").strip().upper() == "Y":
            skips.append({"ticker": raw_symbol, "name": name, "list": "nasdaq", "reason": "test issue"})
            continue
        if (row.get("ETF") or "").strip().upper() == "Y":
            skips.append({"ticker": raw_symbol, "name": name, "list": "nasdaq", "reason": "ETF or fund, not a company"})
            continue
        if (row.get("NextShares") or "").strip().upper() == "Y":
            skips.append({"ticker": raw_symbol, "name": name, "list": "nasdaq", "reason": "NextShares fund"})
            continue
        if "$" in raw_symbol or not TICKER_RE.match(ticker):
            skips.append({"ticker": raw_symbol, "name": name, "list": "nasdaq", "reason": "non-common security symbol (preferred, warrant, unit, right or note)"})
            continue
        if len(ticker) == 5 and ticker[-1] in ("W", "U", "R"):
            skips.append({"ticker": raw_symbol, "name": name, "list": "nasdaq", "reason": "warrant, unit or right (5-letter symbol ending W, U or R)"})
            continue
        if any(ch.isdigit() for ch in ticker):
            skips.append({"ticker": raw_symbol, "name": name, "list": "nasdaq", "reason": "symbol with digits (warrant, unit or preferred series)"})
            continue
        exchange_by_symbol.setdefault(ticker, "NASDAQ")
        add(ticker, name, "nasdaq", "NASDAQ")
        nq_accepted += 1
    source_stats["nasdaq"] = {
        "url": SOURCES["nasdaq"],
        "rows_downloaded": nq_rows,
        "rows_accepted": nq_accepted,
        "rows_skipped": nq_rows - nq_accepted,
        "exchange_lookup": {
            "url": OTHER_LISTED_URL,
            "http_status": other_status,
            "rows_read": other_rows,
        },
    }

    # --- final rows ---------------------------------------------------------
    out_rows = []
    for rec in records.values():
        out_rows.append(
            {
                "ticker": rec["ticker"],
                "name": rec["name"],
                "sources": ";".join(rec["sources"]),
                "exchange": rec["exchange"] or "US",
            }
        )
    out_rows.sort(key=lambda r: r["ticker"])
    summary_counts = Counter()
    for r in out_rows:
        for src in r["sources"].split(";"):
            summary_counts[src] += 1

    csv_path = DATA_DIR / "companies_us.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["ticker", "name", "sources", "exchange"])
        writer.writeheader()
        writer.writerows(out_rows)

    skips_path = DOCS_DIR / "company_db_skips.csv"
    with skips_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["ticker", "name", "list", "reason"])
        writer.writeheader()
        writer.writerows(skips)

    skip_summary = Counter((s["list"], s["reason"]) for s in skips)
    note = {
        "generated_at_utc": download_stamp,
        "download_date": today,
        "final_rows": len(out_rows),
        "tickers_by_source": dict(summary_counts),
        "sources": source_stats,
        "skip_summary": [
            {"list": lst, "reason": reason, "count": count}
            for (lst, reason), count in sorted(skip_summary.items())
        ],
        "total_skipped_rows": len(skips),
        "skip_list_file": "docs/company_db_skips.csv",
        "ticker_form": "Yahoo Finance form: upper case, dots replaced by dashes (BRK.B -> BRK-B).",
        "notes": [
            "One row per unique ticker. The sources column lists every list the ticker appears in.",
            "Exchange comes from Nasdaq Trader otherlisted.txt / nasdaqlisted.txt; US is used when neither lists the ticker.",
            "Duplicate rows inside one source (for example share classes) are merged by ticker.",
        ],
    }
    (DOCS_DIR / "company_db_sources.json").write_text(
        json.dumps(note, indent=2), encoding="utf-8"
    )

    md = [
        "# US company database sources",
        "",
        f"- Generated: {download_stamp}",
        f"- Final rows in `data/companies_us.csv`: **{len(out_rows)}**",
        f"- Ticker form: {note['ticker_form']}",
        "",
        "## Sources",
        "",
        "| List | URL | Rows downloaded | Accepted | Skipped |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    for name in ("sp500", "russell2000", "nasdaq"):
        st = source_stats[name]
        md.append(
            f"| {name} | {st['url']} | {st['rows_downloaded']} | {st['rows_accepted']} | {st['rows_skipped']} |"
        )
    md += [
        "",
        f"- Russell 2000 holdings as of: {iwm_as_of or 'see file header'}. {ISHARES_MIRROR_NOTE}",
        f"- Official iShares URL (HTTP 403 from the build host): {ISHARES_URL}",
        f"- Exchange lookup: {OTHER_LISTED_URL} (HTTP {other_status}, {other_rows} rows).",
        "",
        "## Tickers by list",
        "",
    ]
    for name in ("sp500", "russell2000", "nasdaq"):
        md.append(f"- {name}: {summary_counts.get(name, 0)}")
    md += [
        "",
        "## Skip list",
        "",
        f"Full list: `docs/company_db_skips.csv` ({len(skips)} rows).",
        "",
        "| List | Reason | Count |",
        "| --- | --- | ---: |",
    ]
    for item in note["skip_summary"]:
        md.append(f"| {item['list']} | {item['reason']} | {item['count']} |")
    md.append("")
    (DOCS_DIR / "company_db_sources.md").write_text("\n".join(md), encoding="utf-8")

    print(f"Wrote {csv_path} with {len(out_rows)} rows")
    for name in ("sp500", "russell2000", "nasdaq"):
        st = source_stats[name]
        print(
            f"  {name}: downloaded {st['rows_downloaded']}, accepted {st['rows_accepted']}, skipped {st['rows_skipped']}"
        )
    print("  by source:", dict(summary_counts))
    print("  skipped rows:", len(skips))
    for item in note["skip_summary"]:
        print(f"    {item['list']}: {item['reason']}: {item['count']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
