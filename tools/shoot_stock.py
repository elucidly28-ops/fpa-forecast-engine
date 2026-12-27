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
    page.add_style_tag(
        content='#stSidebar, section[data-testid="stSidebar"] {display:none !important;}'
    )
    time.sleep(0.5)


def wait_for_msft(page, timeout=90000):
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

        # 2. stock_1440_forecast.jpg : MSFT, scenarios + Monte Carlo
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        page.goto(URL, timeout=60000)
        time.sleep(8)
        collapse_sidebar(page)
        time.sleep(1)
        page.get_by_role("button", name="Try Microsoft").click(timeout=15000, force=True)
        wait_for_msft(page)
        info = page.evaluate("""() => {
            let best = null;
            const all = Array.from(document.querySelectorAll('*'));
            for (const el of all) {
                if (el.scrollHeight > el.clientHeight + 50 && el.clientHeight > 200) {
                    if (!best || el.scrollHeight > best.scrollHeight) best = el;
                }
            }
            if (best) {
                best.scrollTo(0, 2000);
                best.scrollTop = 2000;
                return {tag: best.tagName, cls: best.className, sh: best.scrollHeight, ch: best.clientHeight, id: best.id};
            }
            window.scrollTo(0, 2000);
            return {tag: 'window', sh: document.body.scrollHeight, ch: window.innerHeight};
        }""")
        print("scroll container:", info)
        time.sleep(3)
        # screenshot the chosen container if found, else viewport
        try:
            if info and info.get('tag') not in ('window', None):
                # re-find by tag+class
                sel = info['tag'].toLowerCase()
                page.locator(sel).first.screenshot(path=str(OUT / "stock_1440_forecast.jpg"), type="jpeg", quality=QUALITY)
            else:
                shoot(page, "stock_1440_forecast.jpg")
        except Exception as e:
            print("container screenshot failed:", e)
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
        page.evaluate("window.scrollBy(0, 600)")
        time.sleep(2)
        shoot(page, "stock_jpm_clear.jpg")
        page.close()

        browser.close()
    print("Done")


if __name__ == "__main__":
    main()
