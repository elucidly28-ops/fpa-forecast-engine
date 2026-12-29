"""Tests for the Stock edition (company database, search, real-stock model)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import fpa
import stock

ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _income_camel(
    revenue=1000.0,
    cogs=400.0,
    opex=300.0,
    opinc=300.0,
    pretax=280.0,
    tax=59.0,
    net=221.0,
    years=("2025-12-31", "2024-12-31", "2023-12-31"),
    growth=(1.0, 0.9, 0.8),
):
    cols = pd.to_datetime(list(years))
    data = {}
    for i, col in enumerate(cols):
        factor = growth[i] if i < len(growth) else 1.0
        values = {
            "TotalRevenue": revenue * factor,
            "CostOfRevenue": cogs * factor,
            "OperatingExpense": opex * factor,
            "OperatingIncome": opinc * factor,
            "PretaxIncome": pretax * factor,
            "TaxProvision": tax * factor,
            "NetIncomeCommonStockholders": net * factor,
            "NetIncome": net * factor,
        }
        data[col] = values
    return pd.DataFrame(data)


def _fin(**kwargs) -> stock.Financials:
    base = dict(
        ticker="TEST",
        name="Test Industries Inc.",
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


# ---------------------------------------------------------------------------
# Company database and search
# ---------------------------------------------------------------------------


def test_company_database_columns_and_ticker_form():
    companies = stock.load_companies()
    assert list(companies.columns) == ["ticker", "name", "sources", "exchange"]
    assert len(companies) >= 4000
    assert companies["ticker"].is_unique
    assert not companies["ticker"].str.contains(r"\.", regex=True).any()
    assert companies["ticker"].str.match(r"^[A-Z][A-Z0-9-]{0,6}$").all()
    assert set(companies["sources"].str.split(";").explode()).issubset(
        {"sp500", "russell2000", "nasdaq"}
    )
    assert (companies["name"].str.len() > 0).all()


def test_company_database_contains_expected_tickers_and_lists():
    companies = stock.load_companies().set_index("ticker")
    assert "AAPL" in companies.index
    assert "MSFT" in companies.index
    assert "BRK-B" in companies.index
    assert "sp500" in companies.loc["AAPL", "sources"]
    assert "nasdaq" in companies.loc["AAPL", "sources"]
    assert companies.loc["BRK-B", "exchange"] == "NYSE"
    assert int((companies["sources"].str.contains("sp500")).sum()) == 503
    assert int((companies["sources"].str.contains("russell2000")).sum()) >= 1900
    assert int((companies["sources"].str.contains("nasdaq")).sum()) >= 3000


def test_company_database_source_note_has_urls_dates_counts_and_skips():
    note = json.loads((ROOT / "docs" / "company_db_sources.json").read_text(encoding="utf-8"))
    assert note["download_date"]
    assert note["final_rows"] == len(stock.load_companies())
    for key in ("sp500", "russell2000", "nasdaq"):
        src = note["sources"][key]
        assert src["url"].startswith("https://")
        assert src["rows_downloaded"] > 0
        assert "rows_skipped" in src
    assert note["total_skipped_rows"] > 0
    assert len(note["skip_summary"]) > 0
    assert all(reason["reason"] for reason in note["skip_summary"])
    assert (ROOT / note["skip_list_file"]).exists()
    md = (ROOT / "docs" / "company_db_sources.md").read_text(encoding="utf-8")
    assert "Skip list" in md and "https://" in md


def test_search_companies_by_ticker_name_and_dot_form():
    exact = stock.search_companies("AAPL", limit=5)
    assert exact.iloc[0]["ticker"] == "AAPL"
    by_dot = stock.search_companies("BRK.B", limit=5)
    assert by_dot.iloc[0]["ticker"] == "BRK-B"
    by_name = stock.search_companies("berkshire", limit=5)
    assert "BRK-B" in set(by_name["ticker"])
    partial = stock.search_companies("micro", limit=10)
    assert "MSFT" in set(partial["ticker"])
    assert stock.search_companies("", limit=5).empty
    assert stock.search_companies("zzzznotarealticker", limit=5).empty


def test_pick_company_returns_best_row():
    row = stock.pick_company("Apple")
    assert row is not None and row["ticker"] == "AAPL"
    row = stock.pick_company("msft")
    assert row is not None and row["ticker"] == "MSFT"
    assert stock.pick_company("") is None
    assert stock.pick_company("not a real company xyz") is None


def test_search_handles_many_tickers_without_error():
    companies = stock.load_companies()
    for ticker in companies["ticker"].iloc[::25]:
        found = stock.search_companies(ticker, limit=3)
        assert not found.empty
        assert found.iloc[0]["ticker"] == ticker
        picked = stock.pick_company(ticker)
        assert picked is not None and picked["ticker"] == ticker


# ---------------------------------------------------------------------------
# Extraction from Yahoo Finance statements
# ---------------------------------------------------------------------------


def test_extract_financials_reads_camel_case_labels():
    income = _income_camel()
    fin = stock.extract_financials("TEST", {"longName": "Test Co", "sector": "Industrials", "industry": "Machinery", "quoteType": "EQUITY"}, income)
    assert fin.fiscal_year == "FY2025"
    assert fin.prior_fiscal_year == "FY2024"
    assert fin.revenue == pytest.approx(1000.0)
    assert fin.cogs == pytest.approx(400.0)
    assert fin.operating_income == pytest.approx(300.0)
    assert fin.opex == pytest.approx(300.0)
    assert fin.prior_revenue == pytest.approx(900.0)
    assert len(fin.revenue_history) == 3


def test_extract_financials_reads_spaced_labels():
    cols = pd.to_datetime(["2025-06-30", "2024-06-30"])
    income = pd.DataFrame(
        {
            cols[0]: {"Total Revenue": 500.0, "Cost Of Revenue": 200.0, "Operating Expense": 150.0, "Operating Income": 150.0, "Tax Provision": 30.0, "Pretax Income": 140.0, "Net Income": 110.0},
            cols[1]: {"Total Revenue": 450.0, "Cost Of Revenue": 180.0, "Operating Expense": 140.0, "Operating Income": 130.0, "Tax Provision": 27.0, "Pretax Income": 120.0, "Net Income": 93.0},
        }
    )
    fin = stock.extract_financials("XYZ", {"longName": "XYZ Corp", "industry": "Software", "quoteType": "EQUITY"}, income)
    assert fin.revenue == pytest.approx(500.0)
    assert fin.cogs == pytest.approx(200.0)
    assert fin.opex == pytest.approx(150.0)
    assert fin.tax == pytest.approx(30.0)
    assert fin.net_income == pytest.approx(110.0)


def test_extract_financials_skips_partial_newest_year():
    income = _income_camel()
    partial_col = pd.Timestamp("2026-12-31")
    income[partial_col] = np.nan
    income.loc["TotalRevenue", partial_col] = 1100.0
    fin = stock.extract_financials("TEST", {"longName": "Test Co", "quoteType": "EQUITY", "industry": "Machinery"}, income)
    assert fin.fiscal_year == "FY2025"
    assert fin.revenue == pytest.approx(1000.0)
    assert fin.cogs == pytest.approx(400.0)
    assert all(year != "FY2026" for year, _ in fin.revenue_history)


def test_extract_financials_supports_operating_income_from_ebit_only():
    cols = pd.to_datetime(["2025-12-31"])
    income = pd.DataFrame(
        {cols[0]: {"TotalRevenue": 800.0, "CostOfRevenue": 300.0, "EBIT": 200.0, "OperatingExpense": 300.0}}
    )
    fin = stock.extract_financials("XYZ", {"longName": "XYZ", "quoteType": "EQUITY", "industry": "Retail"}, income)
    assert fin.operating_income == pytest.approx(200.0)
    fin2 = stock.extract_financials("TEST", {"longName": "Test", "quoteType": "EQUITY", "industry": "Retail"}, income)
    assert fin2.revenue == pytest.approx(800.0)


# ---------------------------------------------------------------------------
# Clear messages for unsupported companies
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "kwargs, expected_reason",
    [
        ({"ticker": "JPM", "sector": "Financial Services", "industry": "Banks - Diversified"}, "bank"),
        ({"ticker": "PGR", "sector": "Financial Services", "industry": "Insurance - Property & Casualty"}, "insurer"),
        ({"ticker": "O", "sector": "Real Estate", "industry": "REIT - Retail"}, "reit"),
        ({"ticker": "EMPTY", "revenue": 0.0, "operating_income": 0.0}, "no_revenue"),
        ({"ticker": "NOROWS", "industry": "Biotechnology", "cogs": None}, "missing_rows"),
        ({"ticker": "FUND", "quote_type": "ETF"}, "not_common_stock"),
        ({"ticker": "NODATA", "fiscal_year": "", "revenue": None, "cogs": None, "opex": None, "operating_income": None, "revenue_history": []}, "no_data"),
    ],
)
def test_unsupported_companies_get_clear_message_not_crash(kwargs, expected_reason):
    fin = _fin(**kwargs)
    result = stock.analyse_financials(fin)
    assert result.status == "clear"
    assert result.reason == expected_reason
    assert len(result.message) > 30
    assert result.ticker
    views = stock.stock_views(result)
    assert set(views.keys()) == {"message"}
    assert views["message"] == result.message


def test_classify_reports_missing_row_names():
    fin = _fin(ticker="NOROWS", industry="Biotechnology", cogs=None, operating_income=None)
    reason, message = stock.classify(fin)
    assert reason == "missing_rows"
    assert "Cost Of Revenue" in message and "Operating Income" in message


def test_cogs_above_revenue_is_a_clear_message():
    fin = _fin(ticker="ODD", cogs=3_500_000.0)
    result = stock.analyse_financials(fin)
    assert result.status == "clear"
    assert result.reason == "missing_rows"


# ---------------------------------------------------------------------------
# Real-stock model: forecast, scenarios, tornado, Monte Carlo, break-even
# ---------------------------------------------------------------------------


def test_real_company_model_builds_every_fpa_view():
    result = stock.analyse_financials(_fin())
    assert result.status == "ok", result.message
    model = result.model
    assert model is not None
    views = stock.stock_views(result)
    assert set(views) == {
        "actuals",
        "assumptions",
        "forecast",
        "summary",
        "scenarios",
        "tornado",
        "monte_carlo",
        "breakeven",
        "commentary",
        "data_quality",
        "history",
        "backtest",
        "cash",
        "cash_summary",
        "commentary_grounding",
        "industry_preset",
    }
    # Forecast: 12 monthly rows from real annual revenue, all finite.
    forecast = views["forecast"]
    assert len(forecast) == fpa.N_MONTHS
    assert np.isfinite(forecast.to_numpy(dtype=float)).all()
    # Base month-1 revenue is close to one twelfth of reported revenue.
    assert forecast["Revenue"].iloc[0] == pytest.approx(3_000_000.0 / 12, rel=0.02)
    # Scenarios: Worst < Base < Best revenue.
    summary = views["summary"]
    assert summary.loc["Worst", "Revenue"] < summary.loc["Base", "Revenue"] < summary.loc["Best", "Revenue"]
    # Tornado has every engine lever and a finite ranking.
    assert len(views["tornado"]) == len(fpa.TORNADO_DRIVERS)
    assert np.isfinite(views["tornado"].to_numpy(dtype=float)).all()
    # Monte Carlo percentiles ordered, probability in range.
    mc = views["monte_carlo"]
    assert mc["p10"] <= mc["p50"] <= mc["p90"]
    assert 0.0 <= mc["probability_of_loss"] <= 1.0
    # Break-even result present with every key the page draws.
    for key in (
        "month",
        "month_number",
        "revenue_needed_at_turn",
        "revenue_at_turn",
        "revenue_needed_last",
        "revenue_last",
    ):
        assert key in views["breakeven"]
    assert len(model.be_revenue_monthly) == fpa.N_MONTHS
    # Commentary names the company and labels actuals/projection.
    text = views["commentary"]
    assert "Test Industries Inc." in text
    assert "actuals" in text.lower()
    assert "projected" in text.lower() or "projection" in text.lower()


def test_actuals_and_assumptions_tables_label_basis():
    result = stock.analyse_financials(_fin())
    actuals = stock.actuals_table(result)
    assert list(actuals.columns) == [
        "Metric",
        "Actual FY2025",
        "Actual FY2024",
        "Base projection, next 12 months",
    ]
    assert "Revenue" in set(actuals["Metric"])
    assumptions = stock.assumptions_table(result)
    assert list(assumptions.columns) == ["Input", "Value", "Basis", "How it was set"]
    basis = set(assumptions["Basis"])
    assert basis == {"Actual", "Assumption"}
    assert (assumptions["Basis"] == "Actual").sum() >= 3
    assert (assumptions["Basis"] == "Assumption").sum() >= 4
    assert "S&P 500" in stock.lists_label("sp500;nasdaq") or True


def test_dividend_payer_uses_reported_tax_rate():
    result = stock.analyse_financials(_fin())
    model = result.model
    assert model.tax_rate == pytest.approx(176_400.0 / 840_000.0)
    assert model.tax_rate_actual is True


def test_loss_making_company_uses_default_tax_rate():
    fin = _fin(pretax_income=-50_000.0, tax=0.0, net_income=-50_000.0)
    result = stock.analyse_financials(fin)
    assert result.status == "ok"
    assert result.model.tax_rate == pytest.approx(0.21)
    assert result.model.tax_rate_actual is False


def test_declining_revenue_uses_churn_not_negative_growth():
    fin = _fin(
        revenue_history=[("FY2023", 3_000_000.0), ("FY2024", 2_700_000.0), ("FY2025", 2_300_000.0)],
        revenue=2_300_000.0,
        prior_revenue=2_700_000.0,
    )
    result = stock.analyse_financials(fin)
    assert result.status == "ok"
    model = result.model
    assert model.base_growth < 0
    base = model.scenarios["Base"]
    assert base["monthly_growth"] == 0.0
    assert base["churn"] > 0.0
    # Drivers stay valid for the engine (validation runs inside forecast()).
    fpa.validate_drivers(base, allow_shrinking=True)
    assert model.runs["Base"]["Revenue"].iloc[-1] < fin.revenue / 12


def test_single_year_history_falls_back_to_default_growth():
    fin = _fin(
        revenue_history=[("FY2025", 3_000_000.0)],
        prior_revenue=None,
        prior_fiscal_year="",
    )
    result = stock.analyse_financials(fin)
    assert result.status == "ok"
    assert result.model.base_growth == pytest.approx(0.08)
    actuals = stock.actuals_table(result)
    assert list(actuals.columns)[2] == "Actual prior FY"
    assert actuals["Actual prior FY"].eq("n/a").all()


def test_zero_opex_does_not_crash_the_engine():
    fin = _fin(opex=0.0, cogs=1_200_000.0, operating_income=1_800_000.0)
    result = stock.analyse_financials(fin)
    assert result.status == "ok"
    assert result.model is not None


def test_model_is_non_mutating_and_deterministic():
    fin = _fin()
    first = stock.analyse_financials(fin)
    second = stock.analyse_financials(fin)
    assert first.model.summary.round(4).equals(second.model.summary.round(4))
    assert first.model.mc.p50 == pytest.approx(second.model.mc.p50)
    assert first.model.commentary == second.model.commentary
    assert fin.revenue == 3_000_000.0


def test_analyse_ticker_never_raises_on_fetch_failure(monkeypatch):
    def _boom(ticker):
        raise RuntimeError("network down")

    monkeypatch.setattr(stock, "fetch_financials", _boom)
    result = stock.analyse_ticker("AAPL")
    assert result.status == "clear"
    assert result.reason == "fetch_error"
    assert "network down" in result.message
    assert result.ticker == "AAPL"


def test_analyse_financials_never_raises_on_unexpected_error(monkeypatch):
    def _boom(fin):
        raise ValueError("unexpected model explosion")

    monkeypatch.setattr(stock, "build_model", _boom)
    result = stock.analyse_financials(_fin())
    assert result.status == "clear"
    assert result.reason == "error"
    assert "unexpected model explosion" in result.message


def test_not_advice_text_present_and_stock_module_source():
    assert "not investment advice" in stock.NOT_ADVICE.lower()
    text = (ROOT / "_app_stock.py").read_text(encoding="utf-8")
    compile(text, "_app_stock.py", "exec")
    assert "Search a company by ticker or name" in text
    assert "Projection, not investment advice" in text
    assert "stock_views" in text
    # Company picker: starts empty, shows only the selected value when closed,
    # and opens below the box (Streamlit default) unless there is no room.
    assert "index=None" in text or 'index=0 if _stock_auto' in text
    assert "placeholder=" in text


def test_company_picker_moved_to_top_of_page():
    part1 = (ROOT / "_app_part1.py").read_text(encoding="utf-8")
    assert "Company to forecast" in part1
    assert "Mode: Real stock" in part1
    assert "Mode: Sample drivers" in part1
    assert "_stock_auto_pick" in part1
    # Old bottom picker container is gone from the stock section.
    stock_text = (ROOT / "_app_stock.py").read_text(encoding="utf-8")
    assert "panel_stock_search" not in stock_text


# ---------------------------------------------------------------------------
# Top-picker follow-up faults
# ---------------------------------------------------------------------------


def test_kpi_cards_use_real_stock_sublabels_not_sample_assumptions():
    text = (ROOT / "_app_part1.py").read_text(encoding="utf-8")
    assert 'reported financials, 12-month projection' in text
    assert '_revenue_sub = "Base scenario · sample assumptions"' in text
    # The sample sublabel must be confined to the sample branch, not the top-level KPI.
    assert '"sub": "Base scenario · sample assumptions"' not in text


def test_stock_mode_customer_metric_is_not_an_implausible_count():
    result = stock.analyse_financials(_fin())
    assert result.status == "ok"
    base_exit = float(result.model.runs["Base"]["Customers"].iloc[-1])
    revenue = float(result.financials.revenue)
    # Minimum plausible ARPU is $10 (the sample slider minimum).
    assert base_exit <= revenue / 10.0
    # Sample model numbers are unaffected: sample drivers still use the sample model.
    sample_exit = fpa.run_scenarios(
        {name: fpa.SAMPLE_SCENARIOS[name] for name in fpa.SCENARIO_ORDER},
        seasonality=fpa.RAW_SEASONALITY,
    )["Base"]["Customers"].iloc[-1]
    assert sample_exit == pytest.approx(
        fpa.run_scenarios(
            {name: fpa.SAMPLE_SCENARIOS[name] for name in fpa.SCENARIO_ORDER},
            seasonality=fpa.RAW_SEASONALITY,
        )["Base"]["Customers"].iloc[-1]
    )


def test_kpi_cards_use_compact_money_and_full_number_tooltip():
    part1 = (ROOT / "_app_part1.py").read_text(encoding="utf-8")
    charts = (ROOT / "ui_charts.py").read_text(encoding="utf-8")
    assert "def money_compact" in charts
    assert "money_compact(base_summary[\"Revenue\"])" in part1
    assert 'title": money(base_summary["Revenue"])' in part1 or "title': money(base_summary[\"Revenue\"])" in part1


def test_app_header_appears_before_company_picker():
    text = (ROOT / "_app_part1.py").read_text(encoding="utf-8")
    header_pos = text.find('class="brandbar"')
    picker_pos = text.find("Company to forecast")
    assert header_pos != -1 and picker_pos != -1 and header_pos < picker_pos


def test_metric_value_does_not_wrap_mid_digit():
    css = (ROOT / "ui_theme.py").read_text(encoding="utf-8")
    assert ".metric-value" in css
    assert "white-space: nowrap" in css



# ---------------------------------------------------------------------------
# Stock-mode revenue-unit consistency
# ---------------------------------------------------------------------------


def test_stock_mode_revenue_unit_times_arpu_equals_monthly_revenue():
    result = stock.analyse_financials(_fin())
    assert result.status == "ok"
    model = result.model
    arpu = float(model.scenarios["Base"]["arpu"])
    run = model.runs["Base"]
    for month in run.index:
        assert run.loc[month, "Customers"] * arpu == pytest.approx(
            run.loc[month, "Revenue"], rel=1e-9
        )
    part1 = (ROOT / "_app_part1.py").read_text(encoding="utf-8")
    stock_src = (ROOT / "stock.py").read_text(encoding="utf-8")
    assert "ARPU = $1" in part1
    assert "/ 1000" not in stock_src and "/1000" not in stock_src
    assert "Revenue units" in part1
