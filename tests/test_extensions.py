"""Tests for the follow-up features: cash, cohorts, bridge, presets, links, memo."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import fpa
import stock

ROOT = Path(__file__).resolve().parents[1]
BASE = fpa.SAMPLE_SCENARIOS["Base"]


def _fin(**kwargs) -> stock.Financials:
    hist = [
        {"year": "FY2023", "fiscal_year_end": "2023-12-31", "revenue": 2_400_000.0, "cogs": 960_000.0,
         "opex": 720_000.0, "operating_income": 720_000.0, "pretax_income": 700_000.0, "tax": 147_000.0, "net_income": 553_000.0},
        {"year": "FY2024", "fiscal_year_end": "2024-12-31", "revenue": 2_700_000.0, "cogs": 1_080_000.0,
         "opex": 810_000.0, "operating_income": 810_000.0, "pretax_income": 780_000.0, "tax": 163_800.0, "net_income": 616_200.0},
        {"year": "FY2025", "fiscal_year_end": "2025-12-31", "revenue": 3_000_000.0, "cogs": 1_200_000.0,
         "opex": 900_000.0, "operating_income": 900_000.0, "pretax_income": 840_000.0, "tax": 176_400.0, "net_income": 663_600.0},
    ]
    base = dict(
        ticker="TEST", name="Test Industries Inc.", sector="Industrials",
        industry="Specialty Industrial Machinery", quote_type="EQUITY", currency="USD",
        fiscal_year="FY2025", prior_fiscal_year="FY2024", fiscal_year_end="2025-12-31",
        revenue=3_000_000.0, prior_revenue=2_700_000.0, cogs=1_200_000.0, opex=900_000.0,
        operating_income=900_000.0, pretax_income=840_000.0, tax=176_400.0, net_income=663_600.0,
        revenue_history=[("FY2023", 2_400_000.0), ("FY2024", 2_700_000.0), ("FY2025", 3_000_000.0)],
        history=hist,
    )
    base.update(kwargs)
    return stock.Financials(**base)


# ---- 1. Cash flow and runway ------------------------------------------------

def test_cash_flow_matches_pnl_and_detects_runway():
    pnl = fpa.forecast(BASE)
    cf = fpa.cash_flow(pnl, starting_cash=100_000.0, collection_days=30, payment_days=30, capex_monthly=0.0)
    assert list(cf.columns) == [
        "Revenue", "Collections", "Cash paid for revenue costs", "Fixed opex paid",
        "Tax paid", "Capex", "Net cash change", "Closing cash",
    ]
    # With 30-day terms, month 1 cash equals month 1 revenue (opening receivables are
    # assumed equal to month 1), and later months collect the prior month's revenue.
    assert cf["Collections"].iloc[0] == pytest.approx(pnl["Revenue"].iloc[0])
    assert cf["Collections"].iloc[1] == pytest.approx(pnl["Revenue"].iloc[0])
    # Total collections = revenue - the change in receivables (Dec balance - Jan balance).
    expected_collections = pnl["Revenue"].sum() - (pnl["Revenue"].iloc[-1] - pnl["Revenue"].iloc[0])
    assert cf["Collections"].sum() == pytest.approx(expected_collections)
    costs = pnl["COGS"] + pnl["Variable opex"]
    assert cf["Cash paid for revenue costs"].sum() == pytest.approx(
        costs.sum() - (costs.iloc[-1] - costs.iloc[0])
    )
    summary = fpa.cash_summary(cf, starting_cash=100_000.0)
    assert summary["runway_month"] is None
    assert summary["end_cash"] == pytest.approx(100_000.0 + cf["Net cash change"].sum())

    short = fpa.cash_flow(pnl, starting_cash=0.0, collection_days=90, payment_days=0, capex_monthly=50_000.0)
    short_summary = fpa.cash_summary(short, starting_cash=0.0)
    assert short_summary["runway_month"] is not None
    assert short_summary["lowest_cash"] < 0


def test_cash_flow_guards_bad_inputs():
    pnl = fpa.forecast(BASE)
    with pytest.raises(ValueError):
        fpa.cash_flow(pnl, collection_days=-1)
    with pytest.raises(ValueError):
        fpa.cash_flow(pnl.drop(columns=["Fixed opex"]))
    with pytest.raises(ValueError):
        fpa.cash_summary(pd.DataFrame())


# ---- 2. Cohorts and retention ----------------------------------------------

def test_cohort_constant_retention_matches_forecast():
    pnl = fpa.forecast(BASE, seasonality=fpa.RAW_SEASONALITY)
    cohort = fpa.cohort_forecast(BASE, seasonality=fpa.RAW_SEASONALITY)
    assert np.allclose(cohort["Revenue"], pnl["Revenue"], atol=1e-6)
    assert np.allclose(cohort["Customers"], pnl["Customers"], atol=1e-6)
    assert np.allclose(cohort["EBIT"], pnl["EBIT"], atol=1e-6)


def test_cohort_price_rise_can_add_churn_and_lower_nrr():
    off = fpa.cohort_analysis(BASE, seasonality=fpa.RAW_SEASONALITY, retention=[0.97] * 12, price_churn_elasticity=0.0)
    on = fpa.cohort_analysis(BASE, seasonality=fpa.RAW_SEASONALITY, retention=[0.97] * 12, price_churn_elasticity=0.5)
    nrr_off = float(off["summary"].set_index("Metric").loc["Net revenue retention (NRR)", "Value"])
    nrr_on = float(on["summary"].set_index("Metric").loc["Net revenue retention (NRR)", "Value"])
    assert on["pnl"]["Revenue"].sum() < off["pnl"]["Revenue"].sum()
    assert nrr_on < nrr_off
    assert np.isfinite(off["cohort_revenue"].to_numpy(dtype=float)).all()


def test_cohort_guards():
    with pytest.raises(ValueError):
        fpa.cohort_forecast(BASE, retention=[0.9] * 5)
    with pytest.raises(ValueError):
        fpa.cohort_forecast(BASE, retention=[1.2] * 12)
    with pytest.raises(ValueError):
        fpa.cohort_forecast(BASE, price_churn_elasticity=-0.1)


# ---- 3. Revenue bridge ------------------------------------------------------

def test_revenue_bridge_splits_volume_and_price():
    budget = fpa.forecast(BASE).iloc[:3].copy()
    actual = budget.copy()
    actual["Customers"] = budget["Customers"] + 10.0
    actual["Revenue"] = actual["Customers"] * (budget["Revenue"] / budget["Customers"]) * 1.05
    bridge = fpa.revenue_bridge(budget, actual)
    assert np.allclose(bridge["Volume"] + bridge["Price / mix"], bridge["Total variance"], atol=1e-6)
    assert (bridge["Volume"] > 0).all()
    assert (bridge["Price / mix"] > 0).all()
    summary = fpa.revenue_bridge_summary(bridge)
    total_row = summary[summary["Driver"] == "Total revenue variance"].iloc[0]
    assert total_row["Effect"] == pytest.approx(float(bridge["Total variance"].sum()))


def test_revenue_bridge_without_actual_customers_puts_gap_in_price():
    budget = fpa.forecast(BASE).iloc[:4].copy()
    actual = budget[["Revenue", "COGS", "Opex", "EBIT"]].copy()
    actual["Revenue"] = actual["Revenue"] * 0.9
    bridge = fpa.revenue_bridge(budget, actual)
    assert np.allclose(bridge["Volume"], 0.0, atol=1e-9)
    assert np.allclose(bridge["Price / mix"], bridge["Total variance"], atol=1e-6)
    with pytest.raises(ValueError):
        fpa.revenue_bridge(budget, actual.iloc[:2])


# ---- 7. Presets -------------------------------------------------------------

def test_presets_are_valid_and_run():
    for name in fpa.DRIVER_PRESETS:
        scenarios = fpa.preset_scenarios(name)
        runs = fpa.run_scenarios(scenarios)
        summary = fpa.scenario_summary(runs)
        assert list(summary.index) == ["Worst", "Base", "Best"]
        assert summary.loc["Worst", "Revenue"] < summary.loc["Base", "Revenue"] < summary.loc["Best", "Revenue"]
    with pytest.raises(ValueError):
        fpa.preset_scenarios("not-a-preset")
    assert fpa.preset_for_industry("Technology", "Software - Infrastructure") == "software"
    assert fpa.preset_for_industry("Consumer Cyclical", "Specialty Retail") == "retail"
    assert fpa.preset_for_industry("Industrials", "Specialty Industrial Machinery") == "manufacturing"
    assert fpa.preset_for_industry("Financial Services", "Banks - Diversified") == ""
    assert fpa.preset_for_industry("Real Estate", "REIT - Retail") == ""


# ---- 5. Snapshots and share links -------------------------------------------

def test_state_round_trip_and_bad_tokens():
    token = fpa.encode_state({"scenarios": {"Base": BASE}, "n_actual": 3, "ticker": "MSFT"})
    assert fpa.decode_state(token)["n_actual"] == 3
    with pytest.raises(ValueError):
        fpa.decode_state("not-a-real-token")
    with pytest.raises(ValueError):
        fpa.decode_state("")


def test_scenarios_json_round_trip_and_rejects_bad_files():
    text = fpa.scenarios_to_json(
        fpa.SAMPLE_SCENARIOS,
        seasonality=fpa.RAW_SEASONALITY,
        label="Plan A",
        headcount=fpa.DEFAULT_HEADCOUNT,
    )
    loaded = fpa.scenarios_from_json(text)
    assert loaded["label"] == "Plan A"
    assert set(loaded["scenarios"]) == {"Worst", "Base", "Best"}
    assert np.allclose(loaded["seasonality"], fpa.normalise_seasonality(fpa.RAW_SEASONALITY)[0])
    assert len(loaded["headcount"]) == len(fpa.DEFAULT_HEADCOUNT)
    with pytest.raises(ValueError):
        fpa.scenarios_from_json("{not json")
    with pytest.raises(ValueError):
        fpa.scenarios_from_json('{"scenarios": {"Base": {"arpu": 5}}}')


# ---- 6. Board memo ----------------------------------------------------------

def test_memo_html_contains_values_and_escapes_text():
    html = fpa.build_memo_html(
        "Memo <title>",
        "Sub",
        [{"label": "Revenue", "value": "$100", "sub": "Base"}],
        [{"title": "Table", "columns": ["Line", "Value"], "rows": [["COGS", "$5"]]}],
        commentary="Looks fine.",
        notes=["Not investment advice."],
    )
    assert "<!DOCTYPE html>" in html
    assert "Memo &lt;title&gt;" in html
    assert "$100" in html and "COGS" in html and "$5" in html
    assert "Looks fine." in html and "Not investment advice." in html


# ---- 9. Commentary grounding ------------------------------------------------

def test_grounding_names_source_for_each_sentence():
    budget = fpa.forecast(BASE)
    actual = fpa.fake_actuals(budget, cogs_pct=BASE["cogs_pct"])
    var = fpa.variance(budget, actual)
    flagged = fpa.flag_variances(var)
    flex = fpa.flexible_budget(budget, actual)
    rows = fpa.commentary_grounding(var, flagged, flex, period_label="full year")
    assert len(rows) == 3
    assert "Variance table" in rows[0]["Basis"]
    assert "Flexible budget" in rows[1]["Basis"]


# ---- 3/8/11. Stock history, backtest, data quality, lazy Monte Carlo --------

def test_extract_financials_builds_multi_year_history_and_year_end():
    cols = pd.to_datetime(["2025-06-30", "2024-06-30", "2023-06-30"])
    income = pd.DataFrame(
        {
            cols[0]: {"TotalRevenue": 1000.0, "CostOfRevenue": 400.0, "OperatingExpense": 300.0, "OperatingIncome": 300.0, "TaxProvision": 50.0, "PretaxIncome": 250.0, "NetIncome": 200.0},
            cols[1]: {"TotalRevenue": 900.0, "CostOfRevenue": 380.0, "OperatingExpense": 280.0, "OperatingIncome": 240.0, "TaxProvision": 45.0, "PretaxIncome": 210.0, "NetIncome": 165.0},
            cols[2]: {"TotalRevenue": 800.0, "CostOfRevenue": 340.0, "OperatingExpense": 260.0, "OperatingIncome": 200.0, "TaxProvision": 38.0, "PretaxIncome": 180.0, "NetIncome": 142.0},
        }
    )
    fin = stock.extract_financials("TEST", {"longName": "Test Co", "quoteType": "EQUITY", "industry": "Machinery"}, income)
    assert fin.fiscal_year_end == "2025-06-30"
    assert [h["year"] for h in fin.history] == ["FY2023", "FY2024", "FY2025"]
    assert fin.history[-1]["cogs"] == pytest.approx(400.0)
    assert fin.history[-1]["operating_income"] == pytest.approx(300.0)


def test_stock_history_table_and_backtest_have_rows():
    result = stock.analyse_financials(_fin(), heavy=False)
    views = stock.stock_views(result)
    hist = views["history"]
    assert list(hist["Year"]) == ["FY2023", "FY2024", "FY2025"]
    assert hist["Revenue growth"].iloc[0] == "n/a"
    bt = views["backtest"]
    assert list(bt["Forecast year"]) == ["FY2024", "FY2025"]
    assert {"Actual revenue", "Forecast revenue", "Revenue error %"}.issubset(bt.columns)


def test_data_quality_flags_stale_data_and_foreign_currency():
    stale = _fin(fiscal_year="FY2019", fiscal_year_end="2019-12-31", currency="EUR")
    result = stock.analyse_financials(stale, heavy=False)
    dq = stock.stock_views(result)["data_quality"].set_index("Check")
    assert dq.loc["Data age", "Status"] == "warn"
    assert dq.loc["Currency", "Status"] == "warn"
    assert dq.loc["Revenue history", "Status"] == "ok"
    fresh = stock.analyse_financials(_fin(), heavy=False)
    dq2 = stock.stock_views(fresh)["data_quality"].set_index("Check")
    assert dq2.loc["Data age", "Status"] == "ok"


def test_stock_fast_view_skips_monte_carlo_and_heavy_view_adds_it():
    fin = _fin()
    fast = stock.analyse_financials(fin, heavy=False)
    assert fast.status == "ok"
    assert fast.model.mc is None
    fast_views = stock.stock_views(fast)
    assert fast_views["monte_carlo"] is None
    assert "Monte Carlo range is not shown" in fast.model.commentary
    assert np.isfinite(fast.model.cash_flow["Closing cash"].to_numpy(dtype=float)).all()
    assert fast.model.cash_summary["starting_cash"] == pytest.approx(300_000.0)

    heavy = stock.analyse_financials(fin, heavy=True)
    assert heavy.model.mc is not None
    assert stock.stock_views(heavy)["monte_carlo"] is not None
    # The fast path still returns every other view and the same Base forecast.
    assert np.allclose(
        fast.model.runs["Base"]["EBIT"].to_numpy(dtype=float),
        heavy.model.runs["Base"]["EBIT"].to_numpy(dtype=float),
    )


# ---- UI smoke checks for the new sections -----------------------------------

def _fake_fin(ticker, **kwargs):
    base = dict(
        ticker=ticker, name=f"{ticker} Test Co", sector="Industrials",
        industry="Specialty Industrial Machinery", quote_type="EQUITY", currency="USD",
        fiscal_year="FY2025", prior_fiscal_year="FY2024", fiscal_year_end="2025-12-31",
        revenue=3_000_000.0, prior_revenue=2_700_000.0, cogs=1_200_000.0, opex=900_000.0,
        operating_income=900_000.0, pretax_income=840_000.0, tax=176_400.0, net_income=663_600.0,
        revenue_history=[("FY2023", 2_400_000.0), ("FY2024", 2_700_000.0), ("FY2025", 3_000_000.0)],
        history=_fin().history,
    )
    base.update(kwargs)
    return stock.Financials(**base)


def _markdown(at) -> str:
    return " ".join(m.value for m in at.markdown)


def test_page_new_sections_preset_snapshot_and_share(monkeypatch):
    monkeypatch.setattr(stock, "fetch_financials", lambda t: _fake_fin(t))
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=120)
    at.run()
    assert not list(at.exception)
    text = _markdown(at)
    for needle in (
        "Cash flow and runway",
        "Cohort churn and net revenue retention",
        "Revenue variance bridge",
        "Saved scenarios and comparison",
        "One-page board memo",
    ):
        assert needle in text, f"missing section {needle}"

    # Preset changes the drivers.
    at.selectbox(key="preset_choice").set_value("retail")
    at.run()
    at.button(key="apply_preset").click()
    at.run()
    assert at.session_state["drv_Base_arpu"] == pytest.approx(38.0)
    assert not list(at.exception)

    # Cohort model on.
    at.toggle(key="use_cohorts").set_value(True)
    at.run()
    assert not list(at.exception)
    assert "Net revenue retention (NRR)" in _markdown(at)

    # Save a snapshot and build the share link.
    at.button(key="snap_save").click()
    at.run()
    assert "My plan" in at.session_state["saved_scenarios"]
    at.button(key="share_link_btn").click()
    at.run()
    assert at.session_state.get("_share_ready") is True
    assert any(b.key == "dl_memo" for b in at.get("download_button"))
    assert not list(at.exception)


def test_page_loads_shared_state_and_stock_heavy_toggle(monkeypatch):
    monkeypatch.setattr(stock, "fetch_financials", lambda t: _fake_fin(t))
    from streamlit.testing.v1 import AppTest

    token = fpa.encode_state(
        {
            "scenarios": {"Base": dict(BASE, arpu=99.0)},
            "season_text": ", ".join(["1"] * 12),
            "n_actual": 2,
            "budget_scenario": "Base",
        }
    )
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=120)
    at.query_params["s"] = token
    at.run()
    assert not list(at.exception)
    assert at.session_state["drv_Base_arpu"] == pytest.approx(99.0)
    assert at.session_state["n_actual"] == 2

    at.text_input(key="stock_query").set_value("MSFT")
    at.run()
    pick = at.selectbox(key="stock_pick")
    pick.set_value(pick.options[0])
    at.run()
    assert not list(at.exception)
    fast_text = _markdown(at)
    assert "Data quality and freshness checks" in fast_text
    assert "Backtest" in fast_text
    assert "Fast view" in fast_text

    at.toggle(key="stock_heavy_MSFT").set_value(True)
    at.run()
    assert not list(at.exception)
    heavy_text = _markdown(at)
    assert "P10" in heavy_text
    assert "Fast view" not in heavy_text
    from streamlit.testing.v1 import AppTest as _AT

    # Stock commentary edits and resets without the widget-state crash.
    auto_key = "_stock_cm_auto_MSFT"
    auto = at.session_state[auto_key]
    at.text_area(key="commentary_edit_stock_MSFT").set_value("Edited stock note.")
    at.run()
    at.button(key="stock_commentary_reset").click()
    at.run()
    assert not list(at.exception), at.exception[0].value
    assert at.session_state["commentary_edit_stock_MSFT"] == auto


# ---- Fault-hunt regression tests -------------------------------------------

def test_flat_95_retention_nrr_equals_grr_without_seasonality_distortion():
    drivers = dict(BASE, churn=0.05, price_rise=0.0)
    standard = fpa.forecast(drivers, seasonality=fpa.RAW_SEASONALITY)
    cohort = fpa.cohort_forecast(drivers, seasonality=fpa.RAW_SEASONALITY, retention=[0.95] * 12)
    assert np.allclose(standard["Revenue"], cohort["Revenue"], atol=1e-6)
    analysis = fpa.cohort_analysis(drivers, seasonality=fpa.RAW_SEASONALITY, retention=[0.95] * 12)
    summary = analysis["summary"].set_index("Metric")["Value"]
    nrr = float(summary["Net revenue retention (NRR)"])
    grr = float(summary["Gross revenue retention (GRR)"])
    assert nrr == pytest.approx(0.95 ** 11)
    assert grr == pytest.approx(0.95 ** 11)
    # With a price rise, NRR scales with the price change and GRR does not.
    priced = dict(BASE, churn=0.05, price_rise=0.10, price_rise_month=1)
    analysis2 = fpa.cohort_analysis(priced, seasonality=fpa.RAW_SEASONALITY, retention=[0.95] * 12)
    summary2 = analysis2["summary"].set_index("Metric")["Value"]
    assert float(summary2["Net revenue retention (NRR)"]) == pytest.approx(float(summary2["Gross revenue retention (GRR)"]) * 1.10)


def test_runway_detects_exact_zero_cash_month():
    idx = pd.period_range("2027-01", periods=3, freq="M")
    cf = pd.DataFrame(
        {
            "Net cash change": [-100.0, -100.0, -100.0],
            "Closing cash": [0.0, -100.0, -200.0],
        },
        index=idx,
    )
    summary = fpa.cash_summary(cf, starting_cash=100.0)
    assert summary["runway_month"] == idx[0]


def test_all_presets_apply_and_render_every_scenario(monkeypatch):
    monkeypatch.setattr(stock, "fetch_financials", lambda t: _fake_fin(t))
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=120)
    at.run()
    for name, expected_base_arpu in (
        ("subscription", 50.0),
        ("software", 200.0),
        ("retail", 38.0),
        ("manufacturing", 250.0),
    ):
        at.selectbox(key="preset_choice").set_value(name)
        at.run()
        at.button(key="apply_preset").click()
        at.run()
        assert not list(at.exception), (name, at.exception[0].value)
        assert at.session_state["drv_Base_arpu"] == pytest.approx(expected_base_arpu)
        for scenario in ("Worst", "Base", "Best"):
            at.radio(key="edit_scenario").set_value(scenario)
            at.run()
            assert not list(at.exception), (name, scenario, at.exception[0].value)
        at.radio(key="edit_scenario").set_value("Base")
        at.run()


def test_commentary_edit_and_reset_do_not_crash(monkeypatch):
    monkeypatch.setattr(stock, "fetch_financials", lambda t: _fake_fin(t))
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=120)
    at.run()
    auto = at.session_state["commentary_edit"]
    assert str(auto).strip()
    at.text_area(key="commentary_edit").set_value("My edited commentary.")
    at.run()
    assert at.session_state["commentary_edit"] == "My edited commentary."
    at.button(key="commentary_reset").click()
    at.run()
    assert not list(at.exception), at.exception[0].value
    assert at.session_state["commentary_edit"] == auto
    # The grounding expander stays tied to the computed variance table.
    text = _markdown(at)
    assert "Variance table" in text
    assert "Flexible budget" in text


def test_snapshots_compare_and_share_round_trip_every_driver(monkeypatch):
    monkeypatch.setattr(stock, "fetch_financials", lambda t: _fake_fin(t))
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=120)
    at.run()
    at.text_input(key="snap_label").set_value("Plan A")
    at.run()
    at.button(key="snap_save").click()
    at.run()
    for scenario in fpa.SCENARIO_ORDER:
        at.session_state[f"drv_{scenario}_arpu"] = 99.0
    at.text_input(key="snap_label").set_value("Plan B")
    at.run()
    at.button(key="snap_save").click()
    at.run()
    assert not list(at.exception)
    text = _markdown(at)
    assert "Plan A" in text and "Plan B" in text and "Current page" in text
    saved = at.session_state["saved_scenarios"]
    loaded_a = fpa.scenarios_from_json(saved["Plan A"])
    loaded_b = fpa.scenarios_from_json(saved["Plan B"])
    assert loaded_a["scenarios"]["Base"]["arpu"] == pytest.approx(BASE["arpu"])
    assert loaded_b["scenarios"]["Base"]["arpu"] == pytest.approx(99.0)
    cmp_a = fpa.scenario_summary(fpa.run_scenarios(loaded_a["scenarios"], seasonality=loaded_a["seasonality"]))
    cmp_b = fpa.scenario_summary(fpa.run_scenarios(loaded_b["scenarios"], seasonality=loaded_b["seasonality"]))
    assert cmp_a.loc["Base", "Revenue"] != pytest.approx(cmp_b.loc["Base", "Revenue"])

    # Share link keeps every driver, seasonality, closed months and budget.
    at.session_state["season_text"] = "1, 1.1, 0.9, 1, 1, 1, 1, 1, 1, 1, 1, 1"
    at.session_state["n_actual"] = 3
    at.session_state["budget_scenario"] = "Worst"
    at.run()
    at.button(key="share_link_btn").click()
    at.run()
    token = at.query_params["s"]
    at2 = AppTest.from_file(str(ROOT / "app.py"), default_timeout=120)
    at2.query_params["s"] = token
    at2.run()
    assert not list(at2.exception)
    for scenario in fpa.SCENARIO_ORDER:
        for key in fpa.DRIVER_KEYS:
            assert at2.session_state[f"drv_{scenario}_{key}"] == pytest.approx(
                at.session_state[f"drv_{scenario}_{key}"]
            )
    assert at2.session_state["season_text"] == at.session_state["season_text"]
    assert at2.session_state["n_actual"] == 3
    assert at2.session_state["budget_scenario"] == "Worst"
