from pathlib import Path

p = Path("ui_theme.py")
s = p.read_text(encoding="utf-8")
old = '[data-testid="collapsedControl"] { display: none !important; }'
new = """[data-testid="collapsedControl"] {
  display: none !important;
  visibility: hidden !important;
  width: 0 !important; height: 0 !important;
  overflow: hidden !important;
  pointer-events: none !important;
}"""
if old in s:
    s = s.replace(old, new)
    p.write_text(s, encoding="utf-8")

p = Path("tools/shoot_stock.py")
s = p.read_text(encoding="utf-8")
start = s.index("def check_no_stray_glyph")
end = s.index("def check_no_page_hscroll")
new_block = r'''def check_no_stray_glyph(page, label: str) -> None:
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
        """() => Array.from(document.querySelectorAll('div')).some(e => /do not apply to a real company/i.test(e.textContent || ''))"""
    )
    if not note:
        raise RuntimeError(f"Stock mode missing driver-controls note at {label}")
    log(f"stock mode hides driver controls at {label}")


'''
s = s[:start] + new_block + s[end:]
old = 'check_no_stray_glyph(page, "stock mode 1440")\n        shoot(page, "stock_mode_1440.jpg")'
new = 'check_no_stray_glyph(page, "stock mode 1440")\n        check_stock_mode_hides_driver_controls(page, "stock mode 1440")\n        shoot(page, "stock_mode_1440.jpg")'
if old in s:
    s = s.replace(old, new)
old = 'check_no_stray_glyph(page, "stock mode 390")\n        shoot(page, "stock_mode_390.jpg")'
new = 'check_no_stray_glyph(page, "stock mode 390")\n        check_stock_mode_hides_driver_controls(page, "stock mode 390")\n        shoot(page, "stock_mode_390.jpg")'
if old in s:
    s = s.replace(old, new)
p.write_text(s, encoding="utf-8")
print("patched")
