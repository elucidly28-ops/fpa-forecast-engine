"""Tests for the Lightweight Charts panels and the KPI tile fixes."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import fpa
import stock
from lw_charts import LW_VERSION, build_chart
from ui_charts import (
    breakeven_figure,
    breakeven_revenue_figure,
    mc_figure,
    metric_grid,
    pnl_figure,
    rolling_figure,
    scenario_revenue_figure,
    summary_figure,
    tornado_figure,
)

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


# ---- Library and fallback ---------------------------------------------------


def test_pinned_lightweight_charts_cdn_and_text_fallback():
    assert LW_VERSION == "5.4.0"
    chart = build_chart(
        {"panes": [{"series": [{"type": "line", "data": [{"time": 1798761600, "value": 1}]}]}]},
        dark=True,
        height=200,
    )
    assert "lightweight-charts@5.4.0" in chart.html
    assert "lightweight-charts.standalone.production.js" in chart.html
    assert "Chart could not load" in chart.html
    assert "data-lw-fallback" in chart.html
    assert "#141B24" in chart.html
    assert "plotly" not in chart.html.lower()


def test_active_app_has_no_plotly_or_matplotlib_charts():
    for name in ("_app_part1.py", "_app_part2.py", "_app_stock.py", "_app_extensions.py", "ui_charts.py"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "st.plotly_chart" not in text, name
        assert "import plotly" not in text, name
        assert "matplotlib" not in text.lower(), name
        assert "st.pyplot" not in text, name
    requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert "plotly" not in requirements.lower()


# ---- Every chart builder ----------------------------------------------------


def test_every_sample_chart_builder_returns_lightweight_panel():
    runs = fpa.run_scenarios(seasonality=fpa.RAW_SEASONALITY)
    summary = fpa.scenario_summary(runs)
    sens = fpa.tornado(seasonality=fpa.RAW_SEASONALITY)
    base_pnl = runs["Base"]
    mc = fpa.monte_carlo(BASE, n=200, seed=42)
    be = fpa.breakeven_analysis(BASE, base_pnl, seasonality=fpa.RAW_SEASONALITY)
    rolling = fpa.rolling_forecast(base_pnl, fpa.fake_actuals(base_pnl, cogs_pct=BASE["cogs_pct"]), 4)
    charts = [
        scenario_revenue_figure(runs, "Base", True),
        pnl_figure(base_pnl, True, "Base"),
        summary_figure(summary, True),
        tornado_figure(sens, {"arpu": "ARPU", "cogs_pct": "COGS %"}, True),
        mc_figure(mc.samples, mc.p10, mc.p50, mc.p90, True),
        breakeven_figure(base_pnl, [1000.0] * 12, True, be["month"]),
        rolling_figure(rolling, fpa.rolling_sources(4), True),
    ]
    for chart in charts:
        assert isinstance(chart, type(charts[0]))
        assert chart.html.startswith("<!DOCTYPE html>")
        assert "lightweight-charts@5.4.0" in chart.html
        assert chart.spec["panes"]


def test_chart_types_match_the_requested_shapes_and_zero_line_colours():
    runs = fpa.run_scenarios(seasonality=fpa.RAW_SEASONALITY)
    summary = fpa.scenario_summary(runs)
    base_pnl = runs["Base"]
    scenario = scenario_revenue_figure(runs, "Base", True)
    assert all(s["type"] == "line" for s in scenario.spec["panes"][0]["series"])
    pnl = pnl_figure(base_pnl, True, "Base")
    assert all(s["type"] == "histogram" for pane in pnl.spec["panes"] for s in pane["series"])
    ebit_points = pnl.spec["panes"][1]["series"][0]["data"]
    colours = {pt["color"] for pt in ebit_points}
    assert colours  # per-bar colour is set
    if (base_pnl["EBIT"] < 0).any():
        assert "#FF8A7E" in colours  # red below zero
    if (base_pnl["EBIT"] >= 0).any():
        assert "#4AD2A0" in colours  # green at or above zero
    summary_chart = summary_figure(summary, True)
    assert all(s["type"] == "histogram" for pane in summary_chart.spec["panes"] for s in pane["series"])
    assert "revenue" in str(summary_chart.spec).lower()


def test_stock_charts_build_without_an_exception():
    result = stock.analyse_financials(_fin(), heavy=True)
    assert result.status == "ok"
    model = result.model
    views = stock.stock_views(result)
    base = model.runs["Base"]
    charts = [
        scenario_revenue_figure(model.runs, "Base", True),
        tornado_figure(views["tornado"], stock.tornado_labels(), True),
        mc_figure(model.mc.samples, model.mc.p10, model.mc.p50, model.mc.p90, True),
        breakeven_revenue_figure(base, model.be_revenue_monthly, True, model.breakeven["month"]),
    ]
    for chart in charts:
        assert chart.spec["panes"]
        assert "lightweight-charts@5.4.0" in chart.html
    assert "No shortfall in 12 months" not in (ROOT / "_app_stock.py").read_text(encoding="utf-8")


def test_metric_values_are_compact_and_long_text_wraps():
    grid = metric_grid(
        [
            {"label": "Base revenue", "value": "$355.7B"},
            {"label": "Runway", "value": "No shortfall in 12 months"},
            {"label": "Runway short", "value": "No shortfall"},
        ]
    )
    assert "$355.7B" in grid
    assert "metric-value wrap" in grid
    assert ".metric-value.wrap" in grid
    assert "white-space: normal" in grid
    # The stock cash tile no longer uses the long cut wording; the sample tile
    # wraps the full text through the shared metric grid helper.
    stock_text = (ROOT / "_app_stock.py").read_text(encoding="utf-8")
    assert "No shortfall in 12 months" not in stock_text
    assert '"No shortfall"' in stock_text
    sample_tile = metric_grid([{"label": "Runway", "value": "No shortfall in 12 months"}])
    assert "No shortfall in 12 months" in sample_tile
    assert 'metric-value wrap' in sample_tile
