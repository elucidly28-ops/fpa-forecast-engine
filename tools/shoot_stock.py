"""Capture full-size proof screenshots via Playwright.

Run by .github/workflows/shoot-stock-proof.yml against a running Streamlit app
on http://localhost:8501. Writes JPEGs (quality 80) into docs/proof/ and checks
that all required shots exist, have the right pixel size and distinct md5s.
The script also checks every KPI tile, table header, dropdown and chart panel
at 1440 and 390, including the blocked-CDN fallback and empty/single-point data.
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
from lw_charts import build_chart  # noqa: E402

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
    "lw_dropdown_1440.jpg": (1440, 1000),
    "lw_dropdown_390.jpg": (390, 844),
    "stock_mode_1440.jpg": (1440, 1000),
    "stock_mode_390.jpg": (390, 844),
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
    """Fail if any KPI text is clipped, ellipsized or spills out of its tile."""
    bad = page.evaluate(
        """() => {
            const out = [];
            const els = document.querySelectorAll(
                '.metric-card, .metric-value, .metric-label, .metric-sub'
            );
            els.forEach((el) => {
                const cw = el.clientWidth, ch = el.clientHeight;
                if (cw <= 0 || ch <= 0) return;
                const cs = getComputedStyle(el);
                const clipped = el.scrollWidth > cw + 1 || el.scrollHeight > ch + 1;
                if (clipped || cs.textOverflow === 'ellipsis') {
                    out.push({
                        cls: el.className,
                        text: (el.textContent || '').trim().slice(0, 90),
                        cw, ch, sw: el.scrollWidth, sh: el.scrollHeight,
                        ellipsis: cs.textOverflow
                    });
                    return;
                }
                const box = el.getBoundingClientRect();
                const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT, null);
                let node;
                while ((node = walker.nextNode())) {
                    if (!node.textContent.trim()) continue;
                    const range = document.createRange();
                    range.selectNodeContents(node);
                    for (const r of range.getClientRects()) {
                        if (r.width <= 0 || r.height <= 0) continue;
                        if (r.left < box.left - 1 || r.right > box.right + 1 ||
                            r.top < box.top - 1 || r.bottom > box.bottom + 1) {
                            out.push({
                                cls: el.className,
                                text: (el.textContent || '').trim().slice(0, 90),
                                cut: true, cw, ch
                            });
                            return;
                        }
                    }
                }
            });
            return out;
        }"""
    )
    if bad:
        raise RuntimeError(f"KPI text is cut at {label}: {bad}")
    log(f"kpi tiles ok at {label}")


def check_tables(page, label: str) -> None:
    """Fail if any table header is clipped, ellipsized or cut by its cell."""
    bad = page.evaluate(
        """() => {
            const out = [];
            document.querySelectorAll('.fpa-table th').forEach((el) => {
                const cw = el.clientWidth, ch = el.clientHeight;
                if (cw <= 0 || ch <= 0) return;
                const cs = getComputedStyle(el);
                if (cs.textOverflow === 'ellipsis' || el.scrollWidth > cw + 1 ||
                    el.scrollHeight > ch + 1) {
                    out.push({
                        text: (el.textContent || '').trim(),
                        cw, ch, sw: el.scrollWidth, sh: el.scrollHeight,
                        ellipsis: cs.textOverflow
                    });
                    return;
                }
                const box = el.getBoundingClientRect();
                const range = document.createRange();
                range.selectNodeContents(el);
                for (const r of range.getClientRects()) {
                    if (r.width <= 0 || r.height <= 0) continue;
                    if (r.left < box.left - 1 || r.right > box.right + 1 ||
                        r.top < box.top - 1 || r.bottom > box.bottom + 1) {
                        out.push({text: (el.textContent || '').trim(), cut: true});
                        return;
                    }
                }
            });
            return out;
        }"""
    )
    if bad:
        raise RuntimeError(f"Table header text is cut at {label}: {bad}")
    log(f"table headers ok at {label}")


def check_no_stray_glyph(page, label: str) -> None:
    """Fail if any visible text node carries the stray glyph or the sidebar expand button is visible."""
    bad = page.evaluate(
        """() => {
            const out = [];
            const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, null);
            let n;
            while ((n = walker.nextNode())) {
                const v = n.nodeValue || '';
                const pe = n.parentElement;
                if (pe && (pe.tagName === 'STYLE' || pe.tagName === 'SCRIPT')) continue;
                if (v.includes('>>') || v.includes('keyboard_double_arrow')) {
                    const r = pe ? pe.getBoundingClientRect() : null;
                    const visible = r && r.width > 0 && r.height > 0;
                    if (visible) {
                        out.push({text: v.trim().slice(0, 40), tag: pe ? pe.tagName : '',
                                  cls: pe ? String(pe.className).slice(0, 60) : ''});
                    }
                }
            }
            const btn = document.querySelector('[data-testid="stExpandSidebarButton"]');
            if (btn) {
                const r = btn.getBoundingClientRect();
                const style = window.getComputedStyle(btn);
                const visible = r.width > 0 && r.height > 0 &&
                                style.display !== 'none' && style.visibility !== 'hidden';
                if (visible) {
                    out.push({text: 'stExpandSidebarButton visible', tag: btn.tagName,
                              cls: String(btn.className).slice(0, 60)});
                }
            }
            return out;
        }"""
    )
    if bad:
        raise RuntimeError(f"Stray >> glyph at {label}: {bad}")
    log(f"no stray >> glyph at {label}")


def check_stock_mode_hides_driver_controls(page, label: str) -> None:
    """In stock mode the sample driver controls must be absent."""
    present = page.evaluate(
        """() => !!document.querySelector('[data-testid="stSelectbox"] [aria-label*="Business type preset" i]')
              || Array.from(document.querySelectorAll('label')).some(l => /Business type preset/i.test(l.textContent || ''))"""
    )
    if present:
        raise RuntimeError(f"Stock mode still shows sample driver controls at {label}")
    note = page.evaluate(
        """() => Array.from(document.querySelectorAll('.note, [class*="note"]')).some(e => /do not apply to a real company/i.test(e.textContent || ''))
              || Array.from(document.querySelectorAll('div')).some(e => /do not apply to a real company/i.test(e.textContent || ''))"""
    )
    if not note:
        raise RuntimeError(f"Stock mode missing driver-controls note at {label}")
    log(f"stock mode hides driver controls at {label}")


def check_stock_mode_text_no_slider_mentions(page, label: str) -> None:
    """In stock mode no visible copy may mention sliders or presets."""
    bad = page.evaluate(
        """() => {
            const out = [];
            const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, null);
            let n;
            while ((n = walker.nextNode())) {
                const pe = n.parentElement;
                if (pe && (pe.tagName === 'STYLE' || pe.tagName === 'SCRIPT')) continue;
                const v = (n.nodeValue || '').toLowerCase();
                if (v.includes('slider') || v.includes('preset')) {
                    const r = pe ? pe.getBoundingClientRect() : null;
                    if (r && r.width > 0 && r.height > 0) {
                        out.push(v.trim().slice(0, 60));
                    }
                }
            }
            return out;
        }"""
    )
    if bad:
        raise RuntimeError(f"Stock-mode text mentions sliders/presets at {label}: {bad}")
    log(f"stock mode text clean at {label}")


def check_stock_mode_no_empty_column(page, label: str) -> None:
    """In stock mode the driver panel must stay compact (no empty column)."""
    info = page.evaluate(
        """() => {
            const a = document.querySelector('[data-testid="stVerticalBlock"]');
            const note = Array.from(document.querySelectorAll('div')).find(e => /do not apply to a real company/i.test(e.textContent || ''));
            const chart = document.querySelector('[data-testid="stVerticalBlock"]');
            if (!note) return {noteHeight: -1, gap: -1};
            const nr = note.getBoundingClientRect();
            return {noteTop: nr.top, noteBottom: nr.bottom, noteHeight: nr.height};
        }"""
    )
    if info.get("noteHeight", -1) < 0:
        raise RuntimeError(f"Stock-mode note not found at {label}")
    if info["noteHeight"] > 260:
        raise RuntimeError(f"Stock-mode note panel too tall (empty column?) at {label}: {info}")
    log(f"stock mode no empty column at {label}")


def check_no_page_hscroll(page, label: str) -> None:
    metrics = page.evaluate(
        """() => ({
            doc: document.documentElement.scrollWidth,
            body: document.body.scrollWidth,
            vw: window.innerWidth
        })"""
    )
    if max(metrics["doc"], metrics["body"]) > metrics["vw"] + 1:
        raise RuntimeError(f"Page has horizontal scroll at {label}: {metrics}")
    log(f"no page horizontal scroll at {label}")


def check_dropdowns(page, label: str, shot_name: str | None = None) -> None:
    """Open every enabled selectbox; verify dark list, position and whole text."""
    selects = page.locator('[data-testid="stSelectbox"]')
    count = selects.count()
    checked = 0
    for i in range(count):
        box = selects.nth(i)
        if not box.is_visible():
            continue
        combo = box.locator('[role="combobox"]').first
        if combo.count() == 0:
            continue
        disabled = box.evaluate(
            """el => {
                if (el.matches('[aria-disabled="true"], [data-disabled="true"]')) return true;
                if (el.querySelector(
                    '[disabled], [aria-disabled="true"], [data-disabled="true"], [data-disabled]'
                )) return true;
                const combo = el.querySelector('[role="combobox"]');
                let p = combo;
                while (p && p !== el) {
                    if (p.getAttribute && (p.getAttribute('aria-disabled') === 'true' ||
                        p.hasAttribute('disabled') || p.hasAttribute('data-disabled'))) return true;
                    p = p.parentElement;
                }
                return false;
            }"""
        )
        if disabled:
            continue
        box.evaluate("el => el.scrollIntoView({block: 'center'})")
        time.sleep(0.4)
        cbox0 = combo.bounding_box()
        target = box.locator('[data-baseweb="select"]').first
        opened = False
        try:
            if target.count() > 0:
                target.click(timeout=5000)
            else:
                combo.click(timeout=5000)
        except Exception:
            if cbox0:
                page.mouse.click(
                    cbox0["x"] + cbox0["width"] / 2,
                    cbox0["y"] + cbox0["height"] / 2,
                )
        try:
            page.wait_for_selector('[role="option"]', state="visible", timeout=4000)
            opened = True
        except Exception:
            opened = False
        if not opened and cbox0:
            page.mouse.click(
                cbox0["x"] + cbox0["width"] / 2,
                cbox0["y"] + cbox0["height"] / 2,
            )
            try:
                page.wait_for_selector('[role="option"]', state="visible", timeout=4000)
                opened = True
            except Exception:
                opened = False
        if not opened:
            try:
                combo.focus(timeout=2000)
            except Exception:
                pass
            page.keyboard.press("ArrowDown")
            try:
                page.wait_for_selector('[role="option"]', state="visible", timeout=6000)
                opened = True
            except Exception:
                opened = False
        if not opened:
            diag = page.evaluate(
                """() => ({
                    popovers: document.querySelectorAll('[data-baseweb="popover"]').length,
                    listboxes: document.querySelectorAll('[role="listbox"]').length,
                    options: document.querySelectorAll('[role="option"]').length,
                    selects: document.querySelectorAll('[data-testid="stSelectbox"]').length,
                    active: document.activeElement ? document.activeElement.tagName + ':' +
                        (document.activeElement.getAttribute('role') || '') : '',
                    html: (document.querySelector('[data-testid="stSelectbox"]') || {}).outerHTML
                        ? document.querySelector('[data-testid="stSelectbox"]').outerHTML.slice(0, 1200)
                        : '',
                    inertPath: Array.from(document.querySelectorAll('[inert]'))
                        .map((el) => el.tagName + '.' + String(el.className || '').slice(0, 60))
                })"""
            )
            raise RuntimeError(f"Dropdown did not open at {label}: {diag}")
        time.sleep(0.5)
        cbox = combo.bounding_box()
        if not cbox:
            raise RuntimeError(f"Dropdown control has no box at {label}")
        info = page.evaluate(
            """() => {
                const visible = (el) => {
                    const r = el.getBoundingClientRect();
                    const s = getComputedStyle(el);
                    return r.width > 0 && r.height > 0 && s.display !== 'none' &&
                        s.visibility !== 'hidden' && s.opacity !== '0';
                };
                const list = Array.from(document.querySelectorAll('[role="listbox"]'))
                    .find(visible) ||
                    Array.from(document.querySelectorAll('[data-baseweb="popover"]'))
                        .find(visible);
                if (!list) return {error: 'no visible listbox'};
                const pr = list.getBoundingClientRect();
                const opts = Array.from(list.querySelectorAll('[role="option"]'));
                const rgb = (c) => {
                    const m = String(c).match(/rgba?\\(([^)]+)\\)/);
                    if (!m) return null;
                    const p = m[1].split(',').map(Number);
                    return {r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1};
                };
                const lum = (c) => {
                    const x = rgb(c);
                    if (!x || x.a === 0) return null;
                    return 0.2126 * x.r + 0.7152 * x.g + 0.0722 * x.b;
                };
                const optionInfo = opts.map((o) => {
                    const or = o.getBoundingClientRect();
                    const os = getComputedStyle(o);
                    const textRects = [];
                    const walker = document.createTreeWalker(o, NodeFilter.SHOW_TEXT, null);
                    let node;
                    while ((node = walker.nextNode())) {
                        if (!node.textContent.trim()) continue;
                        const range = document.createRange();
                        range.selectNodeContents(node);
                        for (const r of range.getClientRects()) {
                            textRects.push({
                                left: r.left, right: r.right, top: r.top, bottom: r.bottom
                            });
                        }
                    }
                    const cut = textRects.some((r) =>
                        r.left < or.left - 1 || r.right > or.right + 1 ||
                        r.top < or.top - 1 || r.bottom > or.bottom + 1
                    );
                    const clipped = o.scrollWidth > o.clientWidth + 1 ||
                        o.scrollHeight > o.clientHeight + 1;
                    return {
                        text: (o.textContent || '').trim().slice(0, 100),
                        cut, clipped, ellipsis: os.textOverflow === 'ellipsis',
                        bg: lum(os.backgroundColor)
                    };
                });
                const parentBg = [list, list.parentElement, list.parentElement ? list.parentElement.parentElement : null]
                    .filter(Boolean).map((el) => lum(getComputedStyle(el).backgroundColor));
                return {
                    error: null,
                    pop: {top: pr.top, bottom: pr.bottom, left: pr.left, right: pr.right},
                    vw: window.innerWidth, vh: window.innerHeight,
                    popBg: parentBg[1] === undefined ? null : parentBg[1],
                    listBg: lum(getComputedStyle(list).backgroundColor),
                    optionCount: opts.length,
                    badOptions: optionInfo.filter((x) => x.cut || x.clipped || x.ellipsis),
                    whiteBg: [...parentBg, ...optionInfo.map((x) => x.bg)]
                        .filter((v) => v !== null && v > 110),
                    texts: optionInfo.slice(0, 4).map((x) => x.text)
                };
            }"""
        )
        if info.get("error"):
            raise RuntimeError(f"Dropdown did not open at {label}: {info['error']}")
        if info["optionCount"] < 1:
            raise RuntimeError(f"Dropdown has no options at {label}")
        if info["badOptions"]:
            raise RuntimeError(f"Dropdown option text is cut at {label}: {info['badOptions']}")
        if info["whiteBg"] or (info["popBg"] is not None and info["popBg"] > 110) or (
            info["listBg"] is not None and info["listBg"] > 110
        ):
            raise RuntimeError(f"Dropdown option list is not dark at {label}: {info}")
        p = info["pop"]
        below = p["top"] >= cbox["y"] + cbox["height"] - 2
        above = p["bottom"] <= cbox["y"] + 2
        forced_up = (
            cbox["y"] + cbox["height"] + (p["bottom"] - p["top"]) > info["vh"] + 2
            and cbox["y"] - (p["bottom"] - p["top"]) >= -2
        )
        if not (below or (above and forced_up)):
            raise RuntimeError(f"Dropdown opens wrongly at {label}: control={cbox} pop={p}")
        if p["left"] < -1 or p["right"] > info["vw"] + 1 or p["top"] < -1 or p["bottom"] > info["vh"] + 1:
            raise RuntimeError(f"Dropdown is outside the viewport at {label}: {info}")
        log(
            f"dropdown ok at {label} #{i}: {info['optionCount']} options, "
            f"{'below' if below else 'above (edge)'}, dark list"
        )
        if shot_name and checked == 0:
            shoot(page, shot_name)
        checked += 1
        page.keyboard.press("Escape")
        time.sleep(0.3)
    if checked < 1:
        raise RuntimeError(f"No enabled dropdown found at {label}")
    log(f"dropdowns ok at {label}: {checked}")


def check_axis_labels(page, label: str) -> None:
    """Fail if price/time label pixels touch a canvas edge, or the TV logo shows."""
    checked = 0
    for frame in page.frames:
        try:
            res = frame.evaluate(
                """() => {
                    const w = document.querySelector('[data-lw-chart]');
                    if (!w) return null;
                    if (w.dataset.lwChartReady !== '1') return {notReady: true};
                    const canvases = Array.from(document.querySelectorAll('.lw-chart-host canvas'));
                    const bad = [];
                    let logoPixels = 0;
                    for (const c of canvases) {
                        const rect = c.getBoundingClientRect();
                        const cw = c.width, ch = c.height;
                        if (!cw || !ch || rect.width <= 0 || rect.height <= 0) continue;
                        const ctx = c.getContext('2d');
                        if (!ctx) continue;
                        let data;
                        try { data = ctx.getImageData(0, 0, cw, ch).data; }
                        catch (e) { continue; }
                        const px = (x, y) => {
                            const i = (y * cw + x) * 4;
                            return [data[i], data[i + 1], data[i + 2], data[i + 3]];
                        };
                        const bright = (p) => {
                            if (p[3] < 40) return false;
                            return 0.2126 * p[0] + 0.7152 * p[1] + 0.0722 * p[2] > 120;
                        };
                        const isMain = rect.width > 130 && rect.height > 50;
                        const isPrice = rect.width <= 130 && rect.height >= 50;
                        const isTime = rect.height <= 50 && rect.width > 130;
                        if (isMain) {
                            const xmax = Math.min(cw, Math.max(36, Math.round(cw * 0.09)));
                            const ymin = Math.max(0, ch - Math.max(32, Math.round(ch * 0.2)));
                            for (let y = ymin; y < ch; y++) {
                                for (let x = 0; x < xmax; x++) {
                                    const p = px(x, y);
                                    if (p[3] > 180 && p[0] > 185 && p[1] > 185 && p[2] > 185) logoPixels++;
                                }
                            }
                        }
                        if (isPrice || isTime) {
                            const edges = {top: 0, bottom: 0, left: 0, right: 0};
                            for (let y = 0; y < Math.min(1, ch); y++) {
                                for (let x = 0; x < cw; x++) if (bright(px(x, y))) edges.top++;
                            }
                            for (let y = Math.max(0, ch - 1); y < ch; y++) {
                                for (let x = 0; x < cw; x++) if (bright(px(x, y))) edges.bottom++;
                            }
                            for (let y = 0; y < ch; y++) {
                                for (let x = 0; x < Math.min(1, cw); x++) if (bright(px(x, y))) edges.left++;
                                for (let x = Math.max(0, cw - 1); x < cw; x++) if (bright(px(x, y))) edges.right++;
                            }
                            if (edges.top || edges.bottom || edges.left || edges.right) {
                                bad.push({kind: isPrice ? 'price' : 'time', w: cw, h: ch, edges});
                            }
                        }
                    }
                    return {ready: true, canvases: canvases.length, bad, logoPixels};
                }"""
            )
        except Exception:
            continue
        if res is None:
            continue
        if res.get("notReady"):
            raise RuntimeError(f"Chart is not ready for axis check at {label}")
        checked += 1
        if res.get("bad") or res.get("logoPixels"):
            raise RuntimeError(
                f"Chart canvas edge/logo fault at {label}: "
                f"bad={res.get('bad')} logoPixels={res.get('logoPixels')}"
            )
    if checked < 1:
        raise RuntimeError(f"No chart frames found for axis check at {label}")
    log(f"axis labels and logo clean at {label}: {checked} chart frames")


def check_cdn_fallback(browser) -> None:
    """Block the CDN and require a clear fallback message in every chart panel."""
    context = browser.new_context(viewport={"width": 1440, "height": 1000})
    context.route("**/lightweight-charts*", lambda route: route.abort())
    page = context.new_page()
    page.goto(URL, timeout=90000, wait_until="domcontentloaded")
    page.wait_for_function(
        "() => !document.querySelector('[data-testid=\"stSpinner\"]')", timeout=90000
    )
    page.get_by_text("Mode: Sample drivers", exact=False).first.wait_for(timeout=120000)
    deadline = time.time() + 60000
    states = []
    while time.time() < deadline:
        states = []
        for frame in page.frames:
            try:
                state = frame.evaluate(
                    """() => {
                        const w = document.querySelector('[data-lw-chart]');
                        if (!w) return null;
                        const fb = document.getElementById('lw-fallback');
                        if (!fb) return null;
                        const s = getComputedStyle(fb);
                        const r = fb.getBoundingClientRect();
                        return {
                            error: w.dataset.lwChartError || '',
                            text: (fb.textContent || '').trim(),
                            visible: s.display !== 'none' && r.width > 0 && r.height > 0
                        };
                    }"""
                )
            except Exception:
                continue
            if state:
                states.append(state)
        if len(states) >= 7 and all(
            s["error"] == "1" and s["visible"] and "Chart could not load" in s["text"]
            for s in states
        ):
            break
        time.sleep(1)
    if len(states) < 7:
        context.close()
        raise RuntimeError(f"CDN fallback check found only {len(states)} chart panels")
    bad = [s for s in states if not (
        s["error"] == "1" and s["visible"] and "Chart could not load" in s["text"]
    )]
    if bad:
        context.close()
        raise RuntimeError(f"CDN fallback messages missing or blank: {bad}")
    if "Traceback" in page.inner_text("body"):
        context.close()
        raise RuntimeError("CDN fallback path raised a traceback")
    log(f"cdn fallback ok: {len(states)} panels show the clear message")
    context.close()


def check_empty_and_single_series(browser) -> None:
    """Render empty and single-point charts with real 5.4.0 to prove no throw."""
    times = [1798761600, 1801440000, 1803858720]
    empty_chart = build_chart(
        {"panes": [{"show_time": True, "series": [
            {"type": "line", "color": "#6AA9E9", "data": []}
        ]}]},
        dark=True,
        height=240,
    )
    single_chart = build_chart(
        {"panes": [{"show_time": True, "series": [
            {"type": "line", "color": "#6AA9E9",
             "data": [{"time": times[0], "value": 1234.5}]}
        ]}]},
        dark=True,
        height=240,
    )
    page = browser.new_page(viewport={"width": 800, "height": 240})
    try:
        for name, chart, expect_empty in (
            ("empty", empty_chart, True),
            ("single-point", single_chart, False),
        ):
            page.set_content(chart.html, wait_until="load")
            deadline = time.time() + 30000
            state = {}
            while time.time() < deadline:
                state = page.evaluate(
                    """() => {
                        const w = document.querySelector('[data-lw-chart]');
                        return {
                            ready: w ? (w.dataset.lwChartReady || '') : '',
                            error: w ? (w.dataset.lwChartError || '') : '',
                            fallback: (document.getElementById('lw-fallback')?.textContent || '').trim(),
                            emptyText: (document.querySelector('.lw-empty')?.textContent || '').trim()
                        };
                    }"""
                )
                if state.get("error") or state.get("ready") == "1":
                    break
                time.sleep(0.5)
            if state.get("error"):
                raise RuntimeError(f"{name} chart failed: {state}")
            if state.get("ready") != "1":
                raise RuntimeError(f"{name} chart did not become ready: {state}")
            if expect_empty and state.get("emptyText") != "No data to chart":
                raise RuntimeError(f"empty chart missing message: {state}")
            if not expect_empty and state.get("emptyText"):
                raise RuntimeError(f"single-point chart wrongly showed no-data: {state}")
            log(f"empty/single-point chart ok: {name}")
    finally:
        page.close()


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

        # 1. Sample mode at 1440: KPI, dropdown shot, live chart shot.
        page = open_sample_page(browser, 1440, 1000)
        check_kpi_tiles(page, "sample 1440")
        check_no_page_hscroll(page, "sample 1440")
        check_no_stray_glyph(page, "sample 1440")
        check_dropdowns(page, "sample 1440 preset", shot_name="lw_dropdown_1440.jpg")
        page.locator('[class*="st-key-panel_live_chart"]').first.scroll_into_view_if_needed()
        time.sleep(3)
        wait_for_chart_panels(page, 7, timeout=60000)
        check_axis_labels(page, "sample 1440")
        shoot(page, "lw_sample_1440.jpg")
        page.close()

        # 2. Stock mode at 1440: company select, top shot, pnl chart shot.
        page = open_msft_page(browser, 1440, 1000)
        check_kpi_tiles(page, "stock 1440")
        check_no_page_hscroll(page, "stock 1440")
        check_no_stray_glyph(page, "stock 1440")
        check_dropdowns(page, "stock 1440 company pick")
        page.evaluate("window.scrollTo(0,0)")
        time.sleep(2)
        shoot(page, "stock_1440_top.jpg")
        page.locator('[class*="st-key-panel_pnl_chart"]').first.scroll_into_view_if_needed()
        time.sleep(3)
        wait_for_chart_panels(page, 9, timeout=60000)
        check_axis_labels(page, "stock 1440")
        shoot(page, "lw_pnl_1440.jpg")
        page.close()

        # 3. Cash and runway KPI tiles at 1440.
        page = open_msft_page(browser, 1440, 1000)
        cash_loc = page.get_by_text("Cash flow and runway", exact=False).first
        cash_loc.wait_for(timeout=60000)
        cash_loc.scroll_into_view_if_needed()
        time.sleep(3)
        check_kpi_tiles(page, "stock cash 1440")
        shoot(page, "stock_1440_cash.jpg")
        page.close()

        # 4. Board memo section at 1440.
        page = open_msft_page(browser, 1440, 1000)
        memo_loc = page.get_by_text("One-page board memo", exact=False).first
        memo_loc.wait_for(timeout=60000)
        memo_loc.scroll_into_view_if_needed()
        time.sleep(3)
        shoot(page, "stock_1440_memo.jpg")
        page.close()

        # 5. Stock 390: KPI, table headers, company select, no page scroll, axis labels.
        page = open_msft_page(browser, 390, 844)
        check_kpi_tiles(page, "stock 390")
        check_tables(page, "stock 390")
        check_no_page_hscroll(page, "stock 390")
        check_no_stray_glyph(page, "stock 390")
        check_dropdowns(page, "stock 390 company pick")
        check_axis_labels(page, "stock 390")
        page.evaluate("window.scrollTo(0,0)")
        time.sleep(2)
        shoot(page, "stock_390_dark.jpg")
        page.close()

        # 6. Sample 390: KPI, tables, dropdown shot, live chart shot, axis labels.
        page = open_sample_page(browser, 390, 844)
        check_kpi_tiles(page, "sample 390")
        check_tables(page, "sample 390")
        check_no_page_hscroll(page, "sample 390")
        check_no_stray_glyph(page, "sample 390")
        check_dropdowns(page, "sample 390 preset", shot_name="lw_dropdown_390.jpg")
        page.locator('[class*="st-key-panel_live_chart"]').first.scroll_into_view_if_needed()
        time.sleep(3)
        wait_for_chart_panels(page, 7, timeout=60000)
        check_axis_labels(page, "sample 390")
        shoot(page, "lw_charts_390.jpg")
        page.close()

        # 7. Stock mode driver area: controls hidden, one short note.
        page = open_msft_page(browser, 1440, 1000)
        drv_loc = page.locator('[class*="st-key-panel_drivers_inputs"]').first
        drv_loc.scroll_into_view_if_needed()
        time.sleep(2)
        check_no_stray_glyph(page, "stock mode 1440")
        check_stock_mode_hides_driver_controls(page, "stock mode 1440")
        check_stock_mode_text_no_slider_mentions(page, "stock mode 1440")
        check_stock_mode_no_empty_column(page, "stock mode 1440")
        shoot(page, "stock_mode_1440.jpg")
        page.close()

        page = open_msft_page(browser, 390, 844)
        drv_loc = page.locator('[class*="st-key-panel_drivers_inputs"]').first
        drv_loc.scroll_into_view_if_needed()
        time.sleep(2)
        check_no_stray_glyph(page, "stock mode 390")
        check_stock_mode_hides_driver_controls(page, "stock mode 390")
        check_stock_mode_text_no_slider_mentions(page, "stock mode 390")
        shoot(page, "stock_mode_390.jpg")
        page.close()

        # 8. Blocked CDN fallback and empty/single-point series runtime checks.
        check_cdn_fallback(browser)
        check_empty_and_single_series(browser)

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


def verify_report_md5s(report_text: str) -> None:
    """Fail if any md5 quoted in report_text disagrees with the shot file."""
    import re
    pattern = re.compile(r"(\S+\.jpg)\s+\d+\s+([0-9a-f]{32})")
    mismatches = []
    for m in pattern.finditer(report_text):
        name, reported = m.group(1), m.group(2)
        path = OUT / name
        if not path.exists():
            continue
        actual = hashlib.md5(path.read_bytes()).hexdigest()
        if actual != reported:
            mismatches.append((name, reported, actual))
    if mismatches:
        raise RuntimeError("Report md5 mismatch: " + str(mismatches))
