"""Capture full-size stock proof screenshots via Playwright.

Run by .github/workflows/shoot-stock-proof.yml against a running Streamlit app
on http://localhost:8501. Writes JPEGs (quality 80) into docs/proof/ and checks
that all required shots exist, have the right pixel size and distinct md5s.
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

SHOTS = {
    "stock_1440_top.jpg": (1440, 1000),
    "stock_1440_cash.jpg": (1440, 1000),
    "stock_1440_memo.jpg": (1440, 1000),
    "stock_390_dark.jpg": (390, 844),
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


def scroll_to_text(page, text, offset=-80):
    return page.evaluate(
        """(args) => {
            const [text, offset] = args;
            const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
            let node;
            while (node = walker.nextNode()) {
                if (node.textContent.includes(text)) {
                    const el = node.parentElement;
                    const rect = el.getBoundingClientRect();
                    const y = window.scrollY + rect.top + offset;
                    window.scrollTo(0, y);
                    const containers = [
                        document.scrollingElement,
                        document.querySelector('section.main'),
                        document.querySelector('.main'),
                        document.querySelector('[data-testid="stAppViewContainer"]'),
                        document.documentElement,
                    ];
                    for (const c of containers) {
                        if (c && typeof c.scrollTo === 'function') {
                            try { c.scrollTo(0, (c.scrollTop || 0) + rect.top + offset); } catch (e) {}
                        }
                    }
                    return true;
                }
            }
            window.scrollBy(0, 1400);
            return false;
        }""",
        [text, offset],
    )


def scroll_until_found(page, text, offset=-80, timeout=60):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if scroll_to_text(page, text, offset):
            return True
        time.sleep(1)
    raise RuntimeError(f"Could not find text on page: {text}")


def wait_for_msft(page, timeout=90000):
    # Wait until the spinner is gone and real forecast numbers render.
    page.wait_for_function(
        "() => !document.querySelector('[data-testid=\"stSpinner\"]')",
        timeout=timeout,
    )
    page.get_by_text("Actual revenue", exact=False).first.wait_for(timeout=timeout)
    time.sleep(2)


def shoot(page, name):
    path = OUT / name
    page.screenshot(path=str(path), type="jpeg", quality=QUALITY, full_page=False)
    log(f"saved {path} ({path.stat().st_size} bytes)")


def open_msft_page(browser, width, height):
    log(f"open page {width}x{height}")
    page = browser.new_page(viewport={"width": width, "height": height})
    page.goto(msft_url(), timeout=90000, wait_until="domcontentloaded")
    page.wait_for_function(
        "() => !document.querySelector('[data-testid=\"stSpinner\"]')",
        timeout=90000,
    )
    collapse_sidebar(page)
    wait_for_msft(page, timeout=120000)
    log("page ready")
    return page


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

        # 1. stock_1440_top.jpg : MSFT, top of stock section
        page = open_msft_page(browser, 1440, 1000)
        page.evaluate("window.scrollTo(0,0)")
        time.sleep(2)
        shoot(page, "stock_1440_top.jpg")
        page.close()

        # 2. stock_1440_cash.jpg : MSFT, new cash flow and runway view
        page = open_msft_page(browser, 1440, 1000)
        cash_loc = page.get_by_text("Cash flow and runway", exact=False).first
        cash_loc.wait_for(timeout=60000)
        cash_loc.scroll_into_view_if_needed()
        time.sleep(3)
        shoot(page, "stock_1440_cash.jpg")
        page.close()

        # 3. stock_1440_memo.jpg : MSFT, board memo section
        page = open_msft_page(browser, 1440, 1000)
        memo_loc = page.get_by_text("One-page board memo", exact=False).first
        memo_loc.wait_for(timeout=60000)
        memo_loc.scroll_into_view_if_needed()
        time.sleep(3)
        shoot(page, "stock_1440_memo.jpg")
        page.close()

        # 4. stock_390_dark.jpg : MSFT, 390 viewport, sidebar closed, page top
        page = open_msft_page(browser, 1440, 1000)
        page = open_msft_page(browser, 390, 844)
        page.evaluate("window.scrollTo(0,0)")
        time.sleep(2)
        shoot(page, "stock_390_dark.jpg")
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
