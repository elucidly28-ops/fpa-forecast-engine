"""Offline pytest suite for the FP&A Forecasting and Scenario Engine."""

from __future__ import annotations

import copy
import io
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import fpa

BASE = fpa.SAMPLE_SCENARIOS["Base"]
WORST = fpa.SAMPLE_SCENARIOS["Worst"]
BEST = fpa.SAMPLE_SCENARIOS["Best"]


def _actuals(n=12, **overrides):
    budget = fpa.forecast(BASE)
    df = budget[["Revenue", "COGS", "Opex", "EBIT"]].iloc[:n].copy()
    df.insert(0, "Month", [str(m) for m in df.index])
    for col, value in overrides.items():
        df[col] = value
    return df.reset_index(drop=True)


# ---- Core scenarios -------------------------------------------------------

def test_scenarios_ordered_and_sample_numbers():
    runs = fpa.run_scenarios()
    s = fpa.scenario_summary(runs)
    assert list(s.index) == ["Worst", "Base", "Best"]
    assert round(s.loc["Worst", "Revenue"]) == 502923
    assert round(s.loc["Base", "Revenue"]) == 653169
    assert round(s.loc["Best", "Revenue"]) == 818204
    assert round(s.loc["Worst", "EBIT"]) == -83531
    assert round(s.loc["Base", "EBIT"]) == 27653
    assert round(s.loc["Best", "EBIT"]) == 139737
    assert round(s.loc["Base", "Net income"]) == 20264


def test_exit_customers_base_1126_8():
    frame = fpa.forecast(BASE)
    assert round(frame["Customers"].iloc[-1], 1) == 1126.8


def test_seasonality_averages_to_one():
    weights, was = fpa.normalise_seasonality(fpa.RAW_SEASONALITY)
    assert was is True
    assert weights.mean() == pytest.approx(1.0, abs=1e-12)
    assert len(weights) == 12


def test_pnl_identity():
    runs = fpa.run_scenarios()
    for name, frame in runs.items():
        assert np.allclose(frame["Revenue"] - frame["COGS"], frame["Gross profit"], atol=1e-6)
        assert np.allclose(frame["Gross profit"] - frame["Opex"], frame["EBIT"], atol=1e-6)
        assert np.allclose(frame["EBIT"] - frame["Tax"], frame["Net income"], atol=1e-6)


def test_tax_zero_on_losses():
    worst = fpa.forecast(WORST)
    assert (worst["Tax"] == 0).all()


# ---- Variance sign logic --------------------------------------------------

def test_variance_sign_logic():
    budget = fpa.forecast(BASE)
    actual = budget.copy()
    actual["Revenue"] = budget["Revenue"] + 10000
    actual["COGS"] = budget["COGS"] + 5000
    actual["Opex"] = budget["Opex"] - 1000
    actual["EBIT"] = actual["Revenue"] - actual["COGS"] - actual["Opex"]
    v = fpa.variance(budget, actual)
    assert v[v["Line"] == "Revenue"].iloc[0]["Status"] == "Favourable"
    assert v[v["Line"] == "COGS"].iloc[0]["Status"] == "Unfavourable"
    assert v[v["Line"] == "Opex"].iloc[0]["Status"] == "Favourable"
    assert v[v["Line"] == "EBIT"].iloc[0]["Status"] == "Favourable"


def test_planted_cogs_overrun_flagged():
    budget = fpa.forecast(BASE)
    actual = fpa.fake_actuals(budget, cogs_pct=BASE["cogs_pct"])
    assert round(actual["Revenue"].sum()) == 651818
    assert round(actual["COGS"].sum()) == 214226
    assert round(actual["EBIT"].sum()) == 7744
    v = fpa.variance(budget, actual)
    flagged = fpa.flag_variances(v)
    assert len(flagged) == 21
    assert (flagged["Status"] == "Unfavourable").all()
    assert "Opex" not in set(flagged["Line"])


def test_flag_threshold_strict_five_percent():
    budget = fpa.forecast(BASE).iloc[3:4].copy()

    def flagged_count(line, factor):
        act = budget.copy()
        act[line] = float(budget[line].iloc[0]) * factor
        table = fpa.variance(budget, act, lines=(line,))
        return len(fpa.flag_variances(table))

    assert flagged_count("COGS", 1.05) == 0
    assert flagged_count("COGS", 1.0501) == 1
    assert flagged_count("Revenue", 0.95) == 0
    assert flagged_count("Revenue", 0.9499) == 1
    assert flagged_count("Revenue", 1.50) == 0  # favourable, never flagged


def test_variance_zero_budget_nan():
    budget = fpa.forecast(BASE)
    bz = budget.copy()
    bz["Revenue"] = 0.0
    az = budget.copy()
    az["Revenue"] = 100.0
    v = fpa.variance(bz, az, lines=("Revenue",))
    assert np.isnan(v["Variance %"].iloc[0])
    assert len(fpa.flag_variances(v)) == 0


# ---- Tornado ---------------------------------------------------------------

def test_tornado_top_lever_arpu():
    table = fpa.tornado()
    assert fpa.tornado_top_lever(table) == "arpu"
    assert list(table.index)[0] == "arpu"
    assert round(table.loc["arpu", "-10%"]) == -37884
    assert round(table.loc["arpu", "+10%"]) == 37884


# ---- Rolling forecast ------------------------------------------------------

def test_rolling_forecast():
    budget = fpa.forecast(BASE)
    actual = fpa.fake_actuals(budget, cogs_pct=BASE["cogs_pct"])
    roll = fpa.rolling_forecast(budget, actual, 4)
    assert np.allclose(roll.iloc[:4]["Revenue"], actual.iloc[:4]["Revenue"])
    assert np.allclose(roll.iloc[4:]["Revenue"], budget.iloc[4:]["Revenue"])
    assert fpa.rolling_sources(4) == ["Actual"] * 4 + ["Budget"] * 8


def test_rolling_forecast_guards():
    budget = fpa.forecast(BASE)
    actual = fpa.fake_actuals(budget, cogs_pct=BASE["cogs_pct"])
    for bad in (0, 12, 1.5, True, "4"):
        with pytest.raises(ValueError, match="Closed months"):
            fpa.rolling_forecast(budget, actual, bad)


# ---- Actuals validation and edge cases ------------------------------------

def test_validate_actuals_full_and_partial():
    full = _actuals(12)
    out = fpa.validate_actuals(full)
    assert len(out) == 12
    assert str(out.index[0]) == "2027-01"
    assert str(out.index[-1]) == "2027-12"
    partial = _actuals(4)
    assert len(fpa.validate_actuals(partial)) == 4


def test_validate_actuals_guards():
    good = _actuals(12)
    with pytest.raises(ValueError, match="missing column"):
        fpa.validate_actuals(good.drop(columns=["COGS"]))
    with pytest.raises(ValueError, match="consecutive months"):
        fpa.validate_actuals(good.drop(index=[3]).reset_index(drop=True))
    missing_val = good.copy()
    missing_val.loc[4, "Revenue"] = np.nan
    with pytest.raises(ValueError, match="missing value"):
        fpa.validate_actuals(missing_val)
    text_val = good.copy()
    text_val["Opex"] = text_val["Opex"].astype(object)
    text_val.loc[2, "Opex"] = "lots"
    with pytest.raises(ValueError, match="non-numeric"):
        fpa.validate_actuals(text_val)
    negative = good.copy()
    negative.loc[1, "COGS"] = -50.0
    with pytest.raises(ValueError, match="negative"):
        fpa.validate_actuals(negative)
    # bad file
    with pytest.raises(ValueError):
        fpa.load_actuals_csv(b"")


def test_load_actuals_csv_roundtrip():
    budget = fpa.forecast(BASE)
    actual = fpa.fake_actuals(budget, cogs_pct=BASE["cogs_pct"])
    text = fpa.actuals_to_csv(actual)
    assert text.splitlines()[0] == "Month,Revenue,COGS,Opex,EBIT"
    loaded = fpa.load_actuals_csv(text.encode("utf-8"))
    assert len(loaded) == 12


# ---- Flexible budget -------------------------------------------------------

def test_flexible_budget_splits():
    idx = pd.PeriodIndex(["2027-01"], freq="M")
    budget = pd.DataFrame(
        {"Revenue": [100000.0], "COGS": [30000.0], "Opex": [40000.0],
         "Fixed opex": [28000.0], "Variable opex": [12000.0]}, index=idx)
    actual = pd.DataFrame(
        {"Revenue": [120000.0], "COGS": [40000.0], "Opex": [45000.0], "EBIT": [35000.0]}, index=idx)
    flex = fpa.flexible_budget(budget, actual)
    summary = fpa.flexible_summary(flex).set_index("Line")
    assert summary.loc["COGS", "Volume variance"] == pytest.approx(6000)
    assert summary.loc["COGS", "Efficiency variance"] == pytest.approx(4000)
    assert summary.loc["COGS", "Total variance"] == pytest.approx(10000)
    assert np.allclose(flex["Volume variance"] + flex["Efficiency variance"], flex["Total variance"])


def test_flexible_budget_sample_efficiency_gap():
    budget = fpa.forecast(BASE)
    actual = fpa.fake_actuals(budget, cogs_pct=BASE["cogs_pct"])
    flex = fpa.flexible_budget(budget, actual)
    summary = fpa.flexible_summary(flex).set_index("Line")
    cogs = summary.loc["COGS"]
    assert round(cogs["Efficiency variance"]) == 18680
    assert abs(cogs["Efficiency variance"]) > abs(cogs["Volume variance"])


# ---- Monte Carlo -----------------------------------------------------------

def test_monte_carlo():
    result = fpa.monte_carlo(BASE, n=200, seed=42)
    assert result.p10 < result.p50 < result.p90
    assert 0.0 <= result.probability_of_loss <= 1.0
    again = fpa.monte_carlo(BASE, n=200, seed=42)
    assert np.array_equal(again.samples, result.samples)


def test_monte_carlo_guards():
    with pytest.raises(ValueError):
        fpa.monte_carlo(BASE, n=0)
    with pytest.raises(ValueError):
        fpa.monte_carlo(BASE, n=2.5)
    with pytest.raises(ValueError):
        fpa.monte_carlo(BASE, growth_sd=-0.01)


# ---- Break-even -----------------------------------------------------------

def test_breakeven():
    pnl = fpa.forecast(BASE)
    result = fpa.breakeven_analysis(BASE, pnl)
    assert str(result["month"]) == "2027-04"
    assert result["month_number"] == 4
    assert result["customers_needed_at_turn"] > 0


def test_breakeven_never_positive():
    worst = fpa.forecast(WORST)
    result = fpa.breakeven_analysis(WORST, worst)
    assert result["month"] is None


# ---- Headcount -----------------------------------------------------------

def test_headcount():
    plan = [{"Role": "Engineer", "Start month": 7, "Monthly salary": 3500.0, "Count": 1}]
    cost = fpa.headcount_opex(plan)
    assert np.allclose(cost[:6], 0.0)
    assert np.allclose(cost[6:], 3500.0)
    assert fpa.headcount_opex(fpa.DEFAULT_HEADCOUNT)[0] == pytest.approx(28000.0)


def test_headcount_guards():
    with pytest.raises(ValueError):
        fpa.headcount_opex([])
    with pytest.raises(ValueError):
        fpa.headcount_opex(None)
    with pytest.raises(ValueError, match="salary"):
        fpa.headcount_opex([{"Role": "X", "Start month": 1, "Monthly salary": 0, "Count": 1}])


# ---- Commentary -----------------------------------------------------------

def test_commentary_three_sentences():
    budget = fpa.forecast(BASE)
    actual = fpa.fake_actuals(budget, cogs_pct=BASE["cogs_pct"])
    var = fpa.variance(budget, actual)
    flagged = fpa.flag_variances(var)
    flex = fpa.flexible_budget(budget, actual)
    text = fpa.write_commentary(var, flagged, flex)
    sentences = [s for s in text.strip().split(". ") if s]
    assert len(sentences) == 3
    assert sentences[0].startswith("COGS is the largest adverse variance")
    assert "$214,226" in sentences[0]
    assert sentences[2].startswith("Action:")


# ---- Driver validation edge cases -----------------------------------------

def test_driver_guards_zero_volume_price():
    # zero volume (start_customers <= 0) rejected
    with pytest.raises(ValueError):
        fpa.forecast(dict(BASE, start_customers=0))
    # zero price (arpu <= 0) rejected
    with pytest.raises(ValueError):
        fpa.forecast(dict(BASE, arpu=0))
    # a single-month variance table works
    b = fpa.forecast(BASE).iloc[:1]
    a = b.copy()
    v = fpa.variance(b, a)
    assert len(v) == 4
    # nan rejected
    with pytest.raises(ValueError):
        fpa.forecast(dict(BASE, monthly_growth=float("nan")))
    # blank cell (None) rejected
    with pytest.raises(ValueError):
        fpa.forecast(dict(BASE, arpu=None))
    # bad file already covered; churn above growth allowed by default
    shrinking = dict(BASE, monthly_growth=0.01, churn=0.03)
    fpa.forecast(shrinking)  # runs
    with pytest.raises(ValueError):
        fpa.forecast(shrinking, allow_shrinking=False)


# ---- Excel export ---------------------------------------------------------

def test_excel_export():
    out = fpa.sample_outputs()
    data = fpa.build_excel(
        out["runs"], out["summary"], out["sens"], out["variance"], out["flagged"],
        out["rolling"], 4, flexible=out["flexible"], flexible_annual=out["flexible_annual"],
        monte_carlo_result=out["monte_carlo"], breakeven=out["breakeven"],
        headcount=fpa.DEFAULT_HEADCOUNT, headcount_active=False,
        commentary=out["commentary"], scenarios=fpa.SAMPLE_SCENARIOS)
    assert data[:2] == b"PK"
    wb = load_workbook(io.BytesIO(data))
    assert "Scenario summary" in wb.sheetnames
    assert "Base monthly" in wb.sheetnames
    s = pd.read_excel(io.BytesIO(data), sheet_name="Scenario summary", header=3, index_col=0)
    assert round(s.loc["Base", "Revenue"]) == 653169
    assert round(s.loc["Base", "Exit customers"], 1) == 1126.8
    # no formulas
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str):
                    assert not cell.value.startswith("=")
    # write file
    import tempfile, os
    p = Path(tempfile.mkdtemp()) / "m.xlsx"
    fpa.export_excel(out["runs"], out["summary"], out["sens"], out["variance"],
                     out["flagged"], out["rolling"], 4, p)
    assert p.exists()


def test_build_excel_guards_bad_rolling_count():
    out = fpa.sample_outputs()
    with pytest.raises(ValueError):
        fpa.build_excel(out["runs"], out["summary"], out["sens"], out["variance"],
                        out["flagged"], out["rolling"], 12)


# ---- Round 2 bug-hunt additions -------------------------------------------

def test_variance_signs_all_four_cases():
    budget = fpa.forecast(BASE)
    # revenue shortfall (actual below budget) is unfavourable
    a = budget.copy()
    a["Revenue"] = budget["Revenue"] - 1000
    a["EBIT"] = a["Revenue"] - a["COGS"] - a["Opex"]
    v = fpa.variance(budget, a, lines=("Revenue",))
    assert v.iloc[0]["Status"] == "Unfavourable"
    # revenue upside (actual above budget) is favourable
    a = budget.copy()
    a["Revenue"] = budget["Revenue"] + 1000
    a["EBIT"] = a["Revenue"] - a["COGS"] - a["Opex"]
    v = fpa.variance(budget, a, lines=("Revenue",))
    assert v.iloc[0]["Status"] == "Favourable"
    # cost overrun (actual above budget) is unfavourable
    a = budget.copy()
    a["COGS"] = budget["COGS"] + 1000
    a["EBIT"] = a["Revenue"] - a["COGS"] - a["Opex"]
    v = fpa.variance(budget, a, lines=("COGS",))
    assert v.iloc[0]["Status"] == "Unfavourable"
    # cost saving (actual below budget) is favourable
    a = budget.copy()
    a["COGS"] = budget["COGS"] - 1000
    a["EBIT"] = a["Revenue"] - a["COGS"] - a["Opex"]
    v = fpa.variance(budget, a, lines=("COGS",))
    assert v.iloc[0]["Status"] == "Favourable"


def test_rolling_forecast_no_gap_no_double_month():
    budget = fpa.forecast(BASE)
    actual = fpa.fake_actuals(budget, cogs_pct=BASE["cogs_pct"])
    roll = fpa.rolling_forecast(budget, actual, 4)
    assert len(roll) == fpa.N_MONTHS
    assert roll.index.duplicated().sum() == 0
    assert list(roll.index) == list(budget.index)
    assert str(roll.index[0]) == "2027-01"
    assert str(roll.index[-1]) == "2027-12"
    # no gap: month 4 (closed) is actual, month 5 is budget
    assert np.allclose(roll.iloc[3]["Revenue"], actual.iloc[3]["Revenue"])
    assert np.allclose(roll.iloc[4]["Revenue"], budget.iloc[4]["Revenue"])


def test_breakeven_ebit_crosses_zero():
    pnl = fpa.forecast(BASE)
    result = fpa.breakeven_analysis(BASE, pnl)
    assert result["month"] is not None
    idx = list(pnl.index).index(result["month"])
    assert pnl["EBIT"].iloc[idx] > 0
    if idx > 0:
        assert pnl["EBIT"].iloc[idx - 1] <= 0


def test_headcount_adds_up_to_opex():
    plan = fpa.DEFAULT_HEADCOUNT
    hc = fpa.headcount_opex(plan, salary_growth=BASE["opex_growth"])
    f = fpa.forecast(BASE, headcount=plan)
    assert np.allclose(f["Fixed opex"].to_numpy(dtype=float), hc)


def test_flag_names_real_driver_and_month():
    budget = fpa.forecast(BASE)
    actual = fpa.fake_actuals(budget, cogs_pct=BASE["cogs_pct"])
    v = fpa.variance(budget, actual)
    flagged = fpa.flag_variances(v)
    assert len(flagged) > 0
    assert set(flagged.columns) >= {"Month", "Line"}
    # every flagged row must carry a real month and a real line
    for _, row in flagged.iterrows():
        assert str(row["Month"]) in [str(m) for m in budget.index]
        assert row["Line"] in ("Revenue", "COGS", "Opex", "EBIT")
    # and the month/line must match the underlying variance row
    for _, row in flagged.iterrows():
        match = v[(v["Month"] == row["Month"]) & (v["Line"] == row["Line"])]
        assert len(match) == 1


def test_commentary_revenue_shortfall_says_below():
    budget = fpa.forecast(BASE)
    actual = budget.copy()
    actual["Revenue"] = budget["Revenue"] * 0.8
    actual["EBIT"] = actual["Revenue"] - actual["COGS"] - actual["Opex"]
    v = fpa.variance(budget, actual)
    flagged = fpa.flag_variances(v)
    flex = fpa.flexible_budget(budget, actual)
    text = fpa.write_commentary(v, flagged, flex)
    assert "below budget" in text
    assert "above budget" not in text


def test_excel_sheet_count():
    out = fpa.sample_outputs()
    data = fpa.build_excel(
        out["runs"], out["summary"], out["sens"], out["variance"], out["flagged"],
        out["rolling"], 4, flexible=out["flexible"], flexible_annual=out["flexible_annual"],
        monte_carlo_result=out["monte_carlo"], breakeven=out["breakeven"],
        headcount=fpa.DEFAULT_HEADCOUNT, headcount_active=False,
        commentary=out["commentary"], scenarios=fpa.SAMPLE_SCENARIOS,
    )
    from openpyxl import load_workbook
    import io
    wb = load_workbook(io.BytesIO(data))
    assert len(wb.sheetnames) == 14


def test_edge_zero_headcount_raises():
    # empty / None plans raise
    with pytest.raises(ValueError):
        fpa.headcount_opex([])
    with pytest.raises(ValueError):
        fpa.headcount_opex(None)
    # a zero-cost plan cannot be built: salary must be > 0 and count >= 1,
    # so the only zero-cost inputs are rejected by validation.
    with pytest.raises(ValueError):
        fpa.headcount_opex([{"Role": "X", "Start month": 1, "Monthly salary": 0.0, "Count": 1}])


def test_edge_one_month_variance_table():
    # a single-month variance table works and reports all four lines
    b = fpa.forecast(BASE).iloc[:1]
    a = b.copy()
    v = fpa.variance(b, a)
    assert len(v) == 4
    assert set(v["Line"]) == {"Revenue", "COGS", "Opex", "EBIT"}


def test_edge_forecast_requires_twelve_seasonality_weights():
    # a non-12-month forecast is rejected with a clear message rather than a crash
    with pytest.raises(ValueError, match="Seasonality has"):
        fpa.forecast(BASE, months=pd.PeriodIndex(["2027-01"], freq="M"))


def test_edge_negative_ebit_all_months_tax_zero():
    drivers = dict(BASE, arpu=1.0)  # tiny revenue -> negative EBIT
    # arpu too low; force negative EBIT by huge fixed opex
    drivers = dict(BASE, fixed_opex_start=1_000_000.0)
    frame = fpa.forecast(drivers)
    assert (frame["EBIT"] < 0).all()
    assert (frame["Tax"] == 0).all()


def test_edge_seasonality_wrong_length_raises():
    with pytest.raises(ValueError, match="exactly"):
        fpa.normalise_seasonality([1.0, 1.0, 1.0])
    with pytest.raises(ValueError, match="exactly"):
        fpa.seasonality_report([1.0] * 13)


def test_edge_blank_driver_raises():
    with pytest.raises(ValueError):
        fpa.forecast(dict(BASE, arpu=None))
    with pytest.raises(ValueError):
        fpa.forecast(dict(BASE, monthly_growth=""))
    with pytest.raises(ValueError):
        fpa.forecast(dict(BASE, arpu=float("nan")))


def test_flag_threshold_names_month():
    # 5.0% gap must not flag, 5.1% must flag (already covered; re-assert with month check)
    budget = fpa.forecast(BASE).iloc[3:4].copy()
    act5 = budget.copy()
    act5["COGS"] = float(budget["COGS"].iloc[0]) * 1.05
    t5 = fpa.variance(budget, act5, lines=("COGS",))
    assert len(fpa.flag_variances(t5)) == 0
    act51 = budget.copy()
    act51["COGS"] = float(budget["COGS"].iloc[0]) * 1.0501
    t51 = fpa.variance(budget, act51, lines=("COGS",))
    flagged = fpa.flag_variances(t51)
    assert len(flagged) == 1
    assert str(flagged.iloc[0]["Month"]) == str(budget.index[0])
    assert flagged.iloc[0]["Line"] == "COGS"
