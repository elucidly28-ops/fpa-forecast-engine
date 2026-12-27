"""Capture full-size stock proof screenshots via Playwright.

Run by .github/workflows/shoot-stock-proof.yml against a running Streamlit app
on http://localhost:8501. Writes JPEGs (quality 80) into docs/proof/.
"""
from __future__ import annotations

import time
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = "http://localhost:8501"
OUT = Path("docs/proof")
QUALITY = 80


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


def wait_for_msft(page, timeout=90000):
    # Wait until the spinner is gone and real forecast numbers render.
    page.wait_for_function(
        "() => !document.querySelector('[data-testid=\"stSpinner\"]')",
        timeout=timeout,
    )
    page.get_by_text("Actual revenue", exact=False).first.wait_for(timeout=timeout)
    time.sleep(2)


def wait_for_jpm(page, timeout=90000):
    page.wait_for_function(
        "() => !document.querySelector('[data-testid=\"stSpinner\"]')",
        timeout=timeout,
    )
    page.get_by_text("Clear message", exact=False).first.wait_for(timeout=timeout)
    time.sleep(2)


def shoot(page, name):
    path = OUT / name
    page.screenshot(path=str(path), type="jpeg", quality=QUALITY, full_page=False)
    print(f"saved {path} ({path.stat().st_size} bytes)")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = launch(p)

        # 1. stock_1440_top.jpg : MSFT, top of stock section
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        page.goto(URL, timeout=60000)
        time.sleep(8)
        collapse_sidebar(page)
        time.sleep(1)
        page.get_by_role("button", name="Try Microsoft").click(timeout=15000, force=True)
        wait_for_msft(page)
        page.evaluate("window.scrollTo(0,0)")
        time.sleep(2)
        shoot(page, "stock_1440_top.jpg")
        page.close()

        # 2. stock_1440_forecast.jpg : MSFT, scrolled to scenarios + MC
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        page.goto(URL, timeout=60000)
        time.sleep(8)
        collapse_sidebar(page)
        time.sleep(1)
        page.get_by_role("button", name="Try Microsoft").click(timeout=15000, force=True)
        wait_for_msft(page)
        page.evaluate("""() => {
            const cands = [
                document.querySelector('[data-testid="stAppViewContainer"]'),
                document.querySelector('section.main'),
                document.querySelector('.main'),
                document.scrollingElement,
                document.documentElement,
            ];
            for (const c of cands) {
                if (c) {
                    try { c.scrollTo(0, 2000); } catch (e) {}
                    try { c.scrollTop = 2000; } catch (e) {}
                }
            }
            window.scrollTo(0, 2000);
        }""")
        time.sleep(3)
        # Capture the scrollable container element itself so the scrolled
        # content (scenarios + Monte Carlo) is visible.
        try:
            cont = page.locator('[data-testid="stAppViewContainer"]').first
            cont.screenshot(path=str(OUT / "stock_1440_forecast.jpg"), type="jpeg", quality=80)
        except Exception:
            shoot(page, "stock_1440_forecast.jpg")
        page.close()

        # 3. stock_390_dark.jpg : MSFT, 390 viewport, sidebar closed, page top
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.goto(URL, timeout=60000)
        time.sleep(8)
        collapse_sidebar(page)
        time.sleep(1)
        page.get_by_role("button", name="Try Microsoft").click(timeout=15000, force=True)
        wait_for_msft(page)
        page.evaluate("window.scrollTo(0,0)")
        time.sleep(2)
        shoot(page, "stock_390_dark.jpg")
        page.close()

        # 4. stock_jpm_clear.jpg : JPM, clear message visible
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        page.goto(URL, timeout=60000)
        time.sleep(8)
        collapse_sidebar(page)
        time.sleep(1)
        page.get_by_role("button", name="Try a bank").click(timeout=15000, force=True)
        wait_for_jpm(page)
        scroll_to_text(page, "Clear message", -200)
        time.sleep(2)
        shoot(page, "stock_jpm_clear.jpg")
        page.close()

        browser.close()
    print("Done")


if __name__ == "__main__":
    main()
