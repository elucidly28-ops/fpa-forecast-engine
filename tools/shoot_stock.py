"""Capture full-size proof screenshots via Playwright.

Run by .github/workflows/shoot-stock-proof.yml against a running Streamlit app
on http://localhost:8501. Writes JPEGs (quality 80) into docs/proof/ and checks
that all required shots exist, have the right pixel size and distinct md5s.
The script also checks every KPI tile for clipped text at 1440 and at 390.
"""
from __future__ import annotations

import hashlib
import sys
import time
import traceback
from pathlib import Path
from urllib.parse import quote

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import fpa  # noqa: E402

URL = "http://localhost:8501"
OUT = Path("docs/proof")
QUALITY = 80
LOG: list[str] = []


def log(message: str) -> None:
    print(message, flush=True)
    LOG.append(str(message))


def msft_url() -> str:
    token = fpa.encode_state({"scenarios": fpa.SAMPLE_SCENARIOS, "ticker": "MSFT"})
    return f"{URL}/?s={quote(token, safe='')}"


def sample_url() -> str:
    return URL


SHOTS = {
    "stock_1440_top.jpg": (1440, 1000),
    "stock_1440_cash.jpg": (1440, 1000),
    "stock_1440_memo.jpg": (1440, 1000),
    "stock_390_dark.jpg": (390, 844),
    "lw_sample_1440.jpg": (1440, 1000),
    "lw_pnl_1440.jpg": (1440, 1000),
    "lw_charts_390.jpg": (390, 844),
}


def launch(p):
    return p.chromium.launch(
        headless=True,
        args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
    )


def collapse_sidebar(page):
    page.evaluate(
        """() => {
            const btn = document.querySelector(
                'button[kind="header"], [data-testid="stSidebarCollapseButton"], '
                + 'button[aria-label*="sidebar" i], button[aria-label*="Sidebar" i]'
            );
            if (btn) btn.click();
        }"""
    )
    time.sleep(1)
    # Fallback: hide the sidebar entirely so it can never intercept pointer events
    # and the shot reflects a collapsed sidebar.
    page.add_style_tag(
        content='#stSidebar, section[data-testid="stSidebar"] {display:none !important;}'
    )
    time.sleep(0.5)


def wait_for_chart_panels(page, min_ready: int, timeout: int = 90000) -> int:
    """Wait until the Lightweight Charts iframes draw, and fail on a CDN error."""
    deadline = time.time() + timeout
    ready = 0
    errors: list[str] = []
    while time.time() < deadline:
        ready = 0
        errors = []
        for frame in page.frames:
            try:
                state = frame.evaluate(
                    """() => {
                        const w = document.querySelector('[data-lw-chart]');
                        if (!w) return null;
                        const fb = document.getElementById('lw-fallback');
                        return {
                            ready: w.dataset.lwChartReady || '',
                            error: w.dataset.lwChartError || '',
                            text: fb ? (fb.textContent || '') : ''
                        };
                    }"""
                )
            except Exception:
                continue
            if not state:
                continue
            if state.get("error"):
                errors.append(str(state.get("text") or state.get("error")))
            if state.get("ready") == "1":
                ready += 1
        if errors:
            raise RuntimeError(f"Lightweight Charts panel showed an error: {errors}")
        if ready >= min_ready:
            return ready
        time.sleep(1)
    raise RuntimeError(f"Only {ready} Lightweight Charts panels ready; expected {min_ready}")


def check_kpi_tiles(page, label: str) -> None:
    """Fail if any KPI value or label is clipped by its box."""
    bad = page.evaluate(
        """() => {
            const out = [];
            document.querySelectorAll('.metric-value, .metric-label').forEach((el) => {
                const cw = el.clientWidth, ch = el.clientHeight;
                if (cw <= 0 || ch <= 0) return;
                const clipped = el.scrollWidth > cw + 1 || el.scrollHeight > ch + 1;
                if (clipped) {
                    out.push({
                        cls: el.className,
                        text: (el.textContent || '').trim().slice(0, 90),
                        cw, ch, sw: el.scrollWidth, sh: el.scrollHeight
                    });
                }
            });
            return out;
        }"""
    )
    if bad:
        raise RuntimeError(f"KPI text is cut at {label}: {bad}")
    log(f"kpi tiles ok at {label}")


def wait_for_msft(page, timeout=90000):
    # Wait until the spinner is gone and real forecast numbers render.
    page.wait_for_function(
        "() => !document.querySelector('[data-testid=\"stSpinner\"]')",
        timeout=timeout,
    )
    page.get_by_text("Actual revenue", exact=False).first.wait_for(timeout=timeout)
    time.sleep(2)


def wait_for_sample(page, timeout=90000):
    page.wait_for_function(
        "() => !document.querySelector('[data-testid=\"stSpinner\"]')",
        timeout=timeout,
    )
    page.get_by_text("Mode: Sample drivers", exact=False).first.wait_for(timeout=timeout)
    time.sleep(1)


def shoot(page, name):
    path = OUT / name
    page.screenshot(path=str(path), type="jpeg", quality=QUALITY, full_page=False)
    log(f"saved {path} ({path.stat().st_size} bytes)")


def open_page(browser, url: str, width: int, height: int, *, sample: bool = False):
    log(f"open page {width}x{height} {'sample' if sample else 'stock'}")
    page = browser.new_page(viewport={"width": width, "height": height})
    page.goto(url, timeout=90000, wait_until="domcontentloaded")
    page.wait_for_function(
        "() => !document.querySelector('[data-testid=\"stSpinner\"]')",
        timeout=90000,
    )
    collapse_sidebar(page)
    if sample:
        wait_for_sample(page, timeout=120000)
        charts = wait_for_chart_panels(page, 7, timeout=120000)
    else:
        wait_for_msft(page, timeout=120000)
        charts = wait_for_chart_panels(page, 9, timeout=120000)
    log(f"page ready · {charts} Lightweight Charts panels ready")
    return page


def open_msft_page(browser, width, height):
    return open_page(browser, msft_url(), width, height, sample=False)


def open_sample_page(browser, width, height):
    return open_page(browser, sample_url(), width, height, sample=True)


def verify_shots():
    digests = {}
    for name, expected_size in SHOTS.items():
        path = OUT / name
        if not path.exists():
            raise RuntimeError(f"Missing required shot: {path}")
        with Image.open(path) as im:
            if im.size != expected_size:
                raise RuntimeError(f"{name}: size {im.size} != expected {expected_size}")
        digest = hashlib.md5(path.read_bytes()).hexdigest()
        if digest in digests:
            raise RuntimeError(f"Duplicate md5: {name} and {digests[digest]} = {digest}")
        digests[digest] = name
        log(f"ok {name}: {path.stat().st_size} bytes {expected_size[0]}x{expected_size[1]} md5 {digest}")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = launch(p)

        # 1. Lightweight Charts panel in sample mode at 1440, and KPI check 1440.
        page = open_sample_page(browser, 1440, 1000)
        check_kpi_tiles(page, "sample 1440")
        page.locator('[class*="st-key-panel_live_chart"]').first.scroll_into_view_if_needed()
        time.sleep(3)
        wait_for_chart_panels(page, 7, timeout=60000)
        shoot(page, "lw_sample_1440.jpg")
        page.close()

        # 2. Existing stock_1440_top.jpg plus monthly P&L chart with MSFT loaded.
        page = open_msft_page(browser, 1440, 1000)
        check_kpi_tiles(page, "stock 1440")
        page.evaluate("window.scrollTo(0,0)")
        time.sleep(2)
        shoot(page, "stock_1440_top.jpg")
        page.locator('[class*="st-key-panel_pnl_chart"]').first.scroll_into_view_if_needed()
        time.sleep(3)
        wait_for_chart_panels(page, 9, timeout=60000)
        shoot(page, "lw_pnl_1440.jpg")
        page.close()

        # 3. Existing stock_1440_cash.jpg : cash and runway KPI tiles at 1440.
        page = open_msft_page(browser, 1440, 1000)
        cash_loc = page.get_by_text("Cash flow and runway", exact=False).first
        cash_loc.wait_for(timeout=60000)
        cash_loc.scroll_into_view_if_needed()
        time.sleep(3)
        check_kpi_tiles(page, "stock cash 1440")
        shoot(page, "stock_1440_cash.jpg")
        page.close()

        # 4. Existing stock_1440_memo.jpg : MSFT, board memo section.
        page = open_msft_page(browser, 1440, 1000)
        memo_loc = page.get_by_text("One-page board memo", exact=False).first
        memo_loc.wait_for(timeout=60000)
        memo_loc.scroll_into_view_if_needed()
        time.sleep(3)
        shoot(page, "stock_1440_memo.jpg")
        page.close()

        # 5. Existing stock_390_dark.jpg : 390 viewport, sidebar closed, page top.
        page = open_msft_page(browser, 390, 844)
        check_kpi_tiles(page, "stock 390")
        page.evaluate("window.scrollTo(0,0)")
        time.sleep(2)
        shoot(page, "stock_390_dark.jpg")
        page.close()

        # 6. Lightweight Charts panel at 390x844, and sample KPI check at 390.
        page = open_sample_page(browser, 390, 844)
        check_kpi_tiles(page, "sample 390")
        page.locator('[class*="st-key-panel_live_chart"]').first.scroll_into_view_if_needed()
        time.sleep(3)
        wait_for_chart_panels(page, 7, timeout=60000)
        shoot(page, "lw_charts_390.jpg")
        page.close()

        browser.close()
    verify_shots()
    print("Done")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        OUT.mkdir(parents=True, exist_ok=True)
        detail = traceback.format_exc() + "\n--- log ---\n" + "\n".join(LOG)
        (OUT / "shoot_error.txt").write_text(detail, encoding="utf-8")
        raise
