from pathlib import Path
import subprocess, hashlib, re

# Restore _app_part1.py from the known-good round-8 base commit first.
subprocess.run(["git", "checkout", "38558e8d38dc356536a083f1a8690baa277cae7e", "--", "_app_part1.py"], check=True)

# 1. Stock-mode heading
p = Path("_app_part1.py")
s = p.read_text(encoding="utf-8")
old = '''st.markdown(
    section_head_html(
        "01",
        "Drivers & live scenario chart",
        _section01_desc,
    ),
    unsafe_allow_html=True,
)'''
new = '''if stock_mode:
    _section01_heading = "Model & live scenario chart"
else:
    _section01_heading = "Drivers & live scenario chart"
st.markdown(
    section_head_html(
        "01",
        _section01_heading,
        _section01_desc,
    ),
    unsafe_allow_html=True,
)'''
assert old in s, "heading block not found"
p.write_text(s.replace(old, new, 1), encoding="utf-8")

# 2. Dropdown value-pill hide rule
p = Path("ui_theme.py")
s = p.read_text(encoding="utf-8")
old = '[data-testid="stSliderThumbValue"] { background-color: var(--fpa-surface) !important; color: var(--fpa-text) !important; border: 1px solid var(--fpa-border) !important; font-size: 11.5px !important; border-radius: 8px !important; z-index: 1 !important; }'
if "body:has([data-baseweb" not in s:
    addition = '\n/* Hide a slider floating value pill while any dropdown list is open. */\nbody:has([data-baseweb="popover"]) [data-testid="stSliderThumbValue"] { display: none !important; }'
    assert old in s, "slider pill rule not found"
    p.write_text(s.replace(old, old + addition, 1), encoding="utf-8")

# 3. Tests
p = Path("tests/test_app_streamlit.py")
s = p.read_text(encoding="utf-8")
addition = '''

def test_stock_mode_heading_says_model_not_drivers(monkeypatch):
    _patch_stock(monkeypatch)
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(APP), default_timeout=120)
    at.run()
    at.button(key="stock_quick_MSFT").click()
    at.run()
    _assert_no_crash(at, "MSFT")
    txt = _markdown_text(at)
    assert "Model & live scenario chart" in txt
    assert "Drivers & live scenario chart" not in txt


def test_dropdown_value_pill_hides_when_list_open():
    css = (ROOT / "ui_theme.py").read_text(encoding="utf-8")
    assert 'body:has([data-baseweb="popover"]) [data-testid="stSliderThumbValue"]' in css
    assert "display: none !important" in css


def test_dead_duplicate_files_are_gone():
    for rel in (
        "_fpa_part1.py",
        "_fpa_part2.py",
        "_fpa_part3.py",
        "_fpa_shim.py",
        "_app_shim.py",
        "tools/fix_stock_section.py",
        "tools/fix_test_stock.py",
    ):
        assert not (ROOT / rel).exists(), f"dead file still present: {rel}"


def test_shoot_script_has_report_md5_check():
    src = (ROOT / "tools" / "shoot_stock.py").read_text(encoding="utf-8")
    assert "def verify_report_md5s" in src
'''
if "test_stock_mode_heading_says_model_not_drivers" not in s:
    s = s.rstrip() + "\n" + addition
    p.write_text(s, encoding="utf-8")

# 4. shoot_stock.py md5 check
p = Path("tools/shoot_stock.py")
s = p.read_text(encoding="utf-8")
func = '''

def verify_report_md5s(report_text: str) -> None:
    """Fail if any md5 quoted in report_text disagrees with the shot file."""
    import re
    pattern = re.compile(r"(\\S+\\.jpg)\\s+\\d+\\s+([0-9a-f]{32})")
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
'''
if "def verify_report_md5s" not in s:
    s = s.rstrip() + "\n" + func
    p.write_text(s, encoding="utf-8")

# 5. Delete dead files
for rel in ("_fpa_part1.py","_fpa_part2.py","_fpa_part3.py","_fpa_shim.py","_app_shim.py","tools/fix_stock_section.py","tools/fix_test_stock.py"):
    Path(rel).unlink(missing_ok=True)

print("done")
