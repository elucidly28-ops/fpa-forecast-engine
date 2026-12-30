import os
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app.py"
ROOT = Path(__file__).resolve().parents[1]


def _patch_stock(monkeypatch):
    import _app_stock as _m
    monkeypatch.setattr(_m, "_stock_result", None, raising=False)
    monkeypatch.setattr(_m, "stock_mode", False, raising=False)


def _markdown_text(at) -> str:
    try:
        return " ".join(m.value for m in at.markdown)
    except Exception:
        return ""


def _assert_no_crash(at, label):
    excs = list(at.exception)
    assert not excs, f"{label}: unexpected exception: {excs}"
    txt = _markdown_text(at)
    assert "Traceback" not in txt


def test_stock_mode_hides_sample_driver_controls(monkeypatch):
    _patch_stock(monkeypatch)
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(APP), default_timeout=120)
    at.run()
    at.button(key="stock_quick_MSFT").click()
    at.run()
    _assert_no_crash(at, "MSFT")
    txt = _markdown_text(at)
    assert "Driver controls do not apply to a real company" in txt
    present = False
    try:
        at.selectbox(key="preset_choice")
        present = True
    except Exception:
        present = False
    assert not present, "Business type preset should be hidden in stock mode"


def test_stock_mode_text_has_no_slider_mentions(monkeypatch):
    _patch_stock(monkeypatch)
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(APP), default_timeout=120)
    at.run()
    at.button(key="stock_quick_MSFT").click()
    at.run()
    _assert_no_crash(at, "MSFT")
    txt = _markdown_text(at).lower()
    assert "slider" not in txt, "stock mode must not mention sliders"
    assert "preset" not in txt, "stock mode must not mention presets"


def test_stock_mode_scenario_radio_explains_itself(monkeypatch):
    _patch_stock(monkeypatch)
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(APP), default_timeout=120)
    at.run()
    at.button(key="stock_quick_MSFT").click()
    at.run()
    _assert_no_crash(at, "MSFT")
    txt = _markdown_text(at) + " " + " ".join(c.value for c in at.caption)
    assert "Switches which scenario" in txt


def test_stock_mode_section01_uses_one_column():
    src = (ROOT / "_app_part1.py").read_text(encoding="utf-8")
    stock_branch = src.split("if stock_mode:\n    with st.container(key=\"panel_drivers_inputs\")", 1)
    assert len(stock_branch) == 2
    head = stock_branch[1].split("else:\n    left, right = st.columns", 1)[0]
    assert "panel_live_chart" in head
    assert "st.columns" not in head
