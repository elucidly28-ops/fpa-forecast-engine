"""AppTest-based smoke tests for the Streamlit page (sample + stock modes).

These run the real app through Streamlit's own test runner, so a missing name,
a traceback or a st.empty error fails pytest instead of reaching users.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app.py"


def _fake_fin(ticker, **kwargs):
    import stock

    base = dict(
        ticker=ticker,
        name=f"{ticker} Test Co",
        sector="Industrials",
        industry="Specialty Industrial Machinery",
        quote_type="EQUITY",
        currency="USD",
        fiscal_year="FY2025",
        prior_fiscal_year="FY2024",
        revenue=3_000_000.0,
        prior_revenue=2_700_000.0,
        cogs=1_200_000.0,
        opex=900_000.0,
        operating_income=900_000.0,
        pretax_income=840_000.0,
        tax=176_400.0,
        net_income=663_600.0,
        revenue_history=[("FY2023", 2_400_000.0), ("FY2024", 2_700_000.0), ("FY2025", 3_000_000.0)],
    )
    base.update(kwargs)
    return stock.Financials(**base)


def _fake_fetch(ticker):
    # Map tickers to scenarios that exercise ok + clear paths.
    if ticker == "JPM":
        return _fake_fin(ticker, sector="Financial Services", industry="Banks - Diversified")
    if ticker == "O":
        return _fake_fin(ticker, sector="Real Estate", industry="REIT - Retail")
    if ticker == "MRNA":
        return _fake_fin(ticker, revenue=0.0, operating_income=0.0, cogs=0.0, opex=0.0)
    return _fake_fin(ticker)


def _patch_stock(monkeypatch):
    import stock

    monkeypatch.setattr(stock, "fetch_financials", _fake_fetch)


def _markdown_text(at) -> str:
    try:
        return " ".join(m.value for m in at.markdown)
    except Exception:
        return ""


def _assert_no_crash(at, label):
    excs = list(at.exception)
    assert not excs, f"{label}: unexpected exception: {excs}"
    # no red error box text
    txt = _markdown_text(at)
    assert "Traceback" not in txt


def test_sample_mode_renders(monkeypatch):
    _patch_stock(monkeypatch)
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(APP), default_timeout=120)
    at.run()
    _assert_no_crash(at, "sample")
    txt = _markdown_text(at)
    assert "Mode: Sample drivers" in txt


def test_try_microsoft_renders(monkeypatch):
    _patch_stock(monkeypatch)
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(APP), default_timeout=120)
    at.run()
    at.button(key="stock_quick_MSFT").click()
    at.run()
    _assert_no_crash(at, "MSFT")
    txt = _markdown_text(at)
    assert "Mode: Real stock" in txt
    for needle in ("Worst / Base / Best", "Break-even", "Monte Carlo"):
        assert needle in txt, f"MSFT missing section {needle}"


def test_try_bank_clear_message(monkeypatch):
    _patch_stock(monkeypatch)
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(APP), default_timeout=120)
    at.run()
    at.button(key="stock_quick_JPM").click()
    at.run()
    _assert_no_crash(at, "JPM")
    txt = _markdown_text(at)
    assert "not forecast by the stock model" in txt


def test_try_reit_clear_message(monkeypatch):
    _patch_stock(monkeypatch)
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(APP), default_timeout=120)
    at.run()
    at.button(key="stock_quick_O").click()
    at.run()
    _assert_no_crash(at, "REIT")
    txt = _markdown_text(at)
    assert "not forecast by the stock model" in txt


def test_biotech_no_revenue_clear_message(monkeypatch):
    _patch_stock(monkeypatch)
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(APP), default_timeout=120)
    at.run()
    at.text_input(key="stock_query").set_value("MRNA")
    at.run()
    at.selectbox(key="stock_pick").set_value(at.selectbox(key="stock_pick").options[0])
    at.run()
    _assert_no_crash(at, "MRNA")
    txt = _markdown_text(at)
    assert "not forecast by the stock model" in txt


def test_zzzz_no_match(monkeypatch):
    _patch_stock(monkeypatch)
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(APP), default_timeout=120)
    at.run()
    at.text_input(key="stock_query").set_value("ZZZZ")
    at.run()
    _assert_no_crash(at, "ZZZZ")
    txt = _markdown_text(at)
    assert "No company in the database" in txt


def test_lightweight_chart_panels_render_in_sample_and_stock_mode(monkeypatch):
    _patch_stock(monkeypatch)
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(APP), default_timeout=120)
    at.run()
    _assert_no_crash(at, "sample-charts")
    assert len(at.get("iframe")) >= 7, "sample mode should draw every chart panel"

    at.button(key="stock_quick_MSFT").click()
    at.run()
    _assert_no_crash(at, "stock-charts")
    assert len(at.get("iframe")) >= 9, "stock mode should draw every chart panel"


def test_clear_back_to_sample(monkeypatch):
    _patch_stock(monkeypatch)
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(APP), default_timeout=120)
    at.run()
    at.button(key="stock_quick_MSFT").click()
    at.run()
    at.text_input(key="stock_query").set_value("")
    try:
        at.session_state["stock_pick"] = None
    except Exception:
        pass
    at.run()
    _assert_no_crash(at, "clear")
    txt = _markdown_text(at)
    assert "Mode: Sample drivers" in txt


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
