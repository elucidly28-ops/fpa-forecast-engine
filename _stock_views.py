"""Stock edition views: actuals vs projection tables, assumptions, commentary.

Loaded into stock.py's namespace by the shim at the end of stock.py, so the
names defined in stock.py (Financials, StockModel, StockResult, SOURCE_URL)
are available here at call time.
"""

from __future__ import annotations

import math
from typing import Any

import pandas as pd


# ---------------------------------------------------------------------------
# Display tables (actuals vs assumptions, commentary, views)
# ---------------------------------------------------------------------------


def _fmt_money(value: float | None, currency: str = "USD") -> str:
    if value is None or not isinstance(value, (int, float)) or not math.isfinite(value):
        return "n/a"
    prefix = "$" if currency == "USD" else f"{currency} "
    sign = "-" if value < 0 else ""
    value = abs(float(value))
    if value >= 1e9:
        return f"{sign}{prefix}{value / 1e9:,.2f}B"
    if value >= 1e6:
        return f"{sign}{prefix}{value / 1e6:,.1f}M"
    return f"{sign}{prefix}{value:,.0f}"


def _fmt_pct(value: float | None) -> str:
    if value is None or not isinstance(value, (int, float)) or not math.isfinite(value):
        return "n/a"
    return f"{value:.1%}"


def actuals_table(result: StockResult) -> pd.DataFrame:
    """Rows of reported actuals next to the Base projection for the next 12 months."""
    fin = result.financials
    model = result.model
    if fin is None or model is None:
        return pd.DataFrame()
    base = model.runs["Base"]
    proj_rev = float(base["Revenue"].sum())
    proj_cogs = float(base["COGS"].sum())
    proj_opex = float(base["Opex"].sum())
    proj_ebit = float(base["EBIT"].sum())
    proj_net = float(base["Net income"].sum())
    rows = [
        ("Revenue", fin.revenue, fin.prior_revenue, proj_rev, "money"),
        ("Cost of revenue", fin.cogs, None, proj_cogs, "money"),
        ("Operating expense", fin.opex, None, proj_opex, "money"),
        ("Operating income (EBIT)", fin.operating_income, None, proj_ebit, "money"),
        ("Net income", fin.net_income, None, proj_net, "money"),
    ]
    out = []
    cur = fin.currency or "USD"
    for label, latest, prior, projected, kind in rows:
        out.append(
            {
                "Metric": label,
                f"Actual {fin.fiscal_year or 'latest FY'}": _fmt_money(latest, cur),
                f"Actual {fin.prior_fiscal_year or 'prior FY'}": _fmt_money(prior, cur),
                "Base projection, next 12 months": _fmt_money(projected, cur),
            }
        )
    if fin.revenue:
        out.append(
            {
                "Metric": "Revenue growth vs prior year",
                f"Actual {fin.fiscal_year or 'latest FY'}": _fmt_pct(
                    (fin.revenue / fin.prior_revenue - 1.0) if fin.prior_revenue else None
                ),
                f"Actual {fin.prior_fiscal_year or 'prior FY'}": "n/a",
                "Base projection, next 12 months": _fmt_pct(model.base_growth),
            }
        )
        out.append(
            {
                "Metric": "Cost of revenue % of revenue",
                f"Actual {fin.fiscal_year or 'latest FY'}": _fmt_pct(model.cogs_pct),
                f"Actual {fin.prior_fiscal_year or 'prior FY'}": "n/a",
                "Base projection, next 12 months": _fmt_pct(
                    model.scenarios["Base"]["cogs_pct"]
                ),
            }
        )
        if fin.operating_income is not None:
            out.append(
                {
                    "Metric": "Operating margin",
                    f"Actual {fin.fiscal_year or 'latest FY'}": _fmt_pct(
                        fin.operating_income / fin.revenue
                    ),
                    f"Actual {fin.prior_fiscal_year or 'prior FY'}": "n/a",
                    "Base projection, next 12 months": _fmt_pct(proj_ebit / proj_rev),
                }
            )
        out.append(
            {
                "Metric": "Tax rate",
                f"Actual {fin.fiscal_year or 'latest FY'}": _fmt_pct(model.tax_rate)
                + ("" if model.tax_rate_actual else " (assumed)"),
                f"Actual {fin.prior_fiscal_year or 'prior FY'}": "n/a",
                "Base projection, next 12 months": _fmt_pct(model.tax_rate),
            }
        )
    return pd.DataFrame(out)


def assumptions_table(result: StockResult) -> pd.DataFrame:
    """Every input with its basis: reported actual or model assumption."""
    fin = result.financials
    model = result.model
    if fin is None or model is None:
        return pd.DataFrame()
    rows = [
        (
            "Latest fiscal year revenue",
            _fmt_money(fin.revenue, fin.currency),
            "Actual",
            f"Yahoo Finance income statement, {fin.fiscal_year}. Source: {SOURCE_URL}.",
        ),
        (
            "Latest cost of revenue %",
            _fmt_pct(model.cogs_pct),
            "Actual",
            f"Cost of revenue / revenue, {fin.fiscal_year}.",
        ),
        (
            "Latest operating expense",
            _fmt_money(fin.opex, fin.currency),
            "Actual",
            f"Operating Expense row (or revenue - cost of revenue - operating income), {fin.fiscal_year}.",
        ),
        (
            "Latest operating margin",
            _fmt_pct(
                (fin.operating_income / fin.revenue) if fin.revenue and fin.operating_income is not None else None
            ),
            "Actual",
            f"Operating income / revenue, {fin.fiscal_year}.",
        ),
        (
            "Base revenue growth, next 12 months",
            _fmt_pct(model.base_growth),
            "Assumption",
            "Average of up to the last 3 reported yearly growth rates, clamped to -25% to +45% "
            "(or 8% when only one year exists).",
        ),
        (
            "Worst revenue growth",
            _fmt_pct(model.worst_growth),
            "Assumption",
            "Base growth minus 5 percentage points.",
        ),
        (
            "Best revenue growth",
            _fmt_pct(model.best_growth),
            "Assumption",
            "Base growth plus 5 percentage points.",
        ),
        (
            "Cost of revenue %, Worst / Base / Best",
            " / ".join(
                _fmt_pct(model.scenarios[s]["cogs_pct"]) for s in ("Worst", "Base", "Best")
            ),
            "Assumption",
            "Latest cost of revenue %; Worst is +1 point, Best is -1 point.",
        ),
        (
            "Operating expense growth per year, Worst / Base / Best",
            "5.0% / 3.0% / 1.0%",
            "Assumption",
            "All operating expense is treated as fixed; variable opex share is 0%.",
        ),
        (
            "Tax rate",
            _fmt_pct(model.tax_rate),
            "Actual" if model.tax_rate_actual else "Assumption",
            "Tax provision / pretax income when both are positive and the rate is 0% to 45%; "
            "otherwise 21% assumed.",
        ),
        (
            "Seasonality",
            "Flat, 1.0 every month",
            "Assumption",
            "Reported statements are yearly, so no monthly seasonality is inferred.",
        ),
        (
            "Churn and price rises",
            "0% churn, 0% price rise",
            "Assumption",
            "Growth and decline are carried by the revenue growth rate; the engine's churn and "
            "price-rise drivers are set to zero.",
        ),
    ]
    return pd.DataFrame(rows, columns=["Input", "Value", "Basis", "How it was set"])


def build_commentary(fin: Financials, model: StockModel, growth_note: str) -> str:
    """Three sentences built from the company's real numbers and its projection."""
    cur = fin.currency or "USD"
    rev = fin.revenue or 0.0
    prior = fin.prior_revenue
    growth_txt = ""
    if prior and prior > 0:
        growth_txt = f", {_fmt_pct(rev / prior - 1.0)} vs {fin.prior_fiscal_year}"
    op_inc = fin.operating_income
    op_txt = ""
    if op_inc is not None and rev:
        op_txt = (
            f" and operating income of {_fmt_money(op_inc, cur)} "
            f"({_fmt_pct(op_inc / rev)} margin)"
        )
    sentence_1 = (
        f"{fin.name} ({fin.ticker}) reported revenue of {_fmt_money(rev, cur)} in "
        f"{fin.fiscal_year or 'its latest year'}{growth_txt}{op_txt} (actuals)."
    )
    base = model.runs["Base"]
    proj_rev = float(base["Revenue"].sum())
    proj_ebit = float(base["EBIT"].sum())
    lever_labels = {
        "arpu": "revenue level (ARPU)",
        "cogs_pct": "cost of revenue %",
        "monthly_growth": "monthly revenue growth",
        "churn": "churn",
        "opex_growth": "operating expense growth",
    }
    sentence_2 = (
        f"The Base projection assumes {_fmt_pct(model.base_growth)} revenue growth "
        f"({growth_note}), a {_fmt_pct(model.cogs_pct)} cost of revenue rate and "
        f"{_fmt_pct(model.opex_growth_annual)} yearly operating expense growth, giving "
        f"projected revenue of {_fmt_money(proj_rev, cur)} and projected EBIT of "
        f"{_fmt_money(proj_ebit, cur)} ({_fmt_pct(proj_ebit / proj_rev if proj_rev else None)} "
        f"margin); the largest sensitivity lever is {lever_labels.get(model.top_lever, model.top_lever)}."
    )
    be = model.breakeven
    if be.get("month") is not None:
        be_txt = (
            f"the Base plan first turns EBIT-positive in month {be['month_number']} "
            f"({be['month']})"
        )
    else:
        be_txt = "the Base plan does not turn EBIT-positive in the next 12 months"
    sentence_3 = (
        f"The Monte Carlo puts annual EBIT between {_fmt_money(model.mc.p10, cur)} (P10) and "
        f"{_fmt_money(model.mc.p90, cur)} (P90), with a "
        f"{_fmt_pct(model.mc.probability_of_loss)} probability of a loss, and {be_txt}."
    )
    return f"{sentence_1} {sentence_2} {sentence_3}"


def tornado_labels() -> dict[str, str]:
    return {
        "arpu": "Revenue level",
        "cogs_pct": "Cost of revenue %",
        "monthly_growth": "Monthly growth",
        "churn": "Churn",
        "opex_growth": "Opex growth",
    }


# ---------------------------------------------------------------------------
# View checks: the exact tables/values the Stock edition page draws
# ---------------------------------------------------------------------------


def stock_views(result: StockResult) -> dict[str, Any]:
    """Build every Stock edition view for a result.

    The page and the all-company test harness both call this, so an exception
    here is a real page bug.
    """
    views: dict[str, Any] = {}
    if result.status != "ok" or result.model is None:
        views["message"] = result.message
        return views
    model = result.model
    views["actuals"] = actuals_table(result)
    views["assumptions"] = assumptions_table(result)
    views["forecast"] = model.runs["Base"][
        ["Revenue", "COGS", "Opex", "EBIT", "Tax", "Net income"]
    ]
    views["summary"] = model.summary
    views["scenarios"] = model.scenarios
    views["tornado"] = model.tornado
    views["monte_carlo"] = {
        "p10": model.mc.p10,
        "p50": model.mc.p50,
        "p90": model.mc.p90,
        "probability_of_loss": model.mc.probability_of_loss,
    }
    views["breakeven"] = {
        "month": model.breakeven["month"],
        "month_number": model.breakeven["month_number"],
        "revenue_needed_at_turn": model.breakeven["customers_needed_at_turn"],
        "revenue_at_turn": model.breakeven["customers_at_turn"],
        "revenue_needed_last": model.breakeven["customers_needed_last"],
        "revenue_last": model.breakeven["customers_last"],
    }
    views["commentary"] = model.commentary
    return views
