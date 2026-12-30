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
    v = float(value)
    if round(v, 4) == 0:
        v = 0.0
    return f"{v:.1%}"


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
    if model.mc is not None:
        mc_txt = (
            f"The Monte Carlo puts annual EBIT between {_fmt_money(model.mc.p10, cur)} (P10) and "
            f"{_fmt_money(model.mc.p90, cur)} (P90), with a "
            f"{_fmt_pct(model.mc.probability_of_loss)} probability of a loss"
        )
    else:
        mc_txt = "The Monte Carlo range is not shown in this fast view"
    sentence_3 = f"{mc_txt}, and {be_txt}."
    return f"{sentence_1} {sentence_2} {sentence_3}"


def history_table(fin: Financials) -> pd.DataFrame:
    """Multi-year reported history: revenue growth, cost ratios and margins."""
    rows = fin.history or []
    if not rows:
        # Fall back to revenue-only history for older cache entries.
        rows = [
            {"year": year, "revenue": rev}
            for year, rev in fin.revenue_history
        ]
    out: list[dict[str, Any]] = []
    prior_rev: float | None = None
    for item in rows:
        rev = item.get("revenue")
        cogs = item.get("cogs")
        opex = item.get("opex")
        opinc = item.get("operating_income")
        net = item.get("net_income")
        growth = (
            (rev / prior_rev - 1.0)
            if (rev is not None and prior_rev and prior_rev > 0)
            else None
        )
        out.append(
            {
                "Year": item.get("year", ""),
                "Revenue": _fmt_money(rev, fin.currency),
                "Revenue growth": _fmt_pct(growth),
                "COGS % of revenue": _fmt_pct((cogs / rev) if (cogs is not None and rev) else None),
                "Operating income": _fmt_money(opinc, fin.currency),
                "Operating margin": _fmt_pct((opinc / rev) if (opinc is not None and rev) else None),
                "Net margin": _fmt_pct((net / rev) if (net is not None and rev) else None),
                "Operating expense": _fmt_money(opex, fin.currency),
            }
        )
        if rev is not None:
            prior_rev = rev
    return pd.DataFrame(out)


def data_quality(fin: Financials) -> pd.DataFrame:
    """Data freshness and quality checks with plain reasons."""
    import datetime as _dt

    today = _dt.date.today()
    rows: list[dict[str, str]] = []
    fy_end: _dt.date | None = None
    if fin.fiscal_year_end:
        try:
            fy_end = _dt.date.fromisoformat(fin.fiscal_year_end[:10])
        except ValueError:
            fy_end = None
    if fy_end is None and fin.fiscal_year.startswith("FY"):
        try:
            fy_end = _dt.date(int(fin.fiscal_year[2:]), 12, 31)
        except ValueError:
            fy_end = None
    if fy_end is not None:
        age_months = (today.year - fy_end.year) * 12 + (today.month - fy_end.month)
        if age_months > 18:
            rows.append({
                "Check": "Data age",
                "Status": "warn",
                "Detail": f"Fiscal year ended {fy_end.isoformat()}, about {age_months} months ago. The statements may be stale.",
            })
        else:
            rows.append({
                "Check": "Data age",
                "Status": "ok",
                "Detail": f"Fiscal year ended {fy_end.isoformat()}, about {max(age_months, 0)} months ago.",
            })
    else:
        rows.append({
            "Check": "Data age",
            "Status": "warn",
            "Detail": "Fiscal year end date is not available, so data age cannot be checked.",
        })
    if fin.history:
        years = len({h.get("year") for h in fin.history if h.get("revenue") is not None})
        rows.append({
            "Check": "Revenue history",
            "Status": "ok" if years >= 3 else "info",
            "Detail": f"{years} revenue year(s) available; growth uses the last up to 3 rates.",
        })
    else:
        years = len(fin.revenue_history)
        rows.append({
            "Check": "Revenue history",
            "Status": "ok" if years >= 3 else "info",
            "Detail": f"{years} revenue year(s) available (compact cache; ratios need a fresh fetch).",
        })
    if (fin.currency or "USD") != "USD":
        rows.append({
            "Check": "Currency",
            "Status": "warn",
            "Detail": f"Statements are reported in {fin.currency}. Figures are not converted to USD.",
        })
    else:
        rows.append({"Check": "Currency", "Status": "ok", "Detail": "Statements are reported in USD."})
    if fin.opex is not None and fin.opex <= 0:
        rows.append({
            "Check": "Operating expense",
            "Status": "warn",
            "Detail": "Operating expense is zero or negative; a small positive value is used so the model can run.",
        })
    else:
        rows.append({"Check": "Operating expense", "Status": "ok", "Detail": "Operating expense is positive."})
    if fin.pretax_income is not None and fin.pretax_income <= 0:
        rows.append({
            "Check": "Tax rate",
            "Status": "info",
            "Detail": "The latest year had no positive pretax income, so a 21% tax rate is assumed.",
        })
    return pd.DataFrame(rows, columns=["Check", "Status", "Detail"])


def backtest(fin: Financials) -> pd.DataFrame:
    """Forecast each reported year from the year before and compare with actual."""
    hist = [h for h in (fin.history or []) if h.get("revenue") is not None]
    if len(hist) < 2:
        return pd.DataFrame(
            columns=[
                "Forecast year",
                "From year",
                "Actual revenue",
                "Forecast revenue",
                "Revenue error %",
                "Actual EBIT",
                "Forecast EBIT",
                "EBIT error %",
            ]
        )
    rows: list[dict[str, Any]] = []
    cur = fin.currency or "USD"
    for i in range(len(hist) - 1):
        prior = hist[i]
        actual = hist[i + 1]
        snapshot = Financials(
            ticker=fin.ticker,
            name=fin.name,
            sector=fin.sector,
            industry=fin.industry,
            quote_type="EQUITY",
            currency=cur,
            fiscal_year=str(prior.get("year", "")),
            revenue=prior.get("revenue"),
            cogs=prior.get("cogs"),
            opex=prior.get("opex"),
            operating_income=prior.get("operating_income"),
            pretax_income=prior.get("pretax_income"),
            tax=prior.get("tax"),
            net_income=prior.get("net_income"),
            revenue_history=[(str(h.get("year", "")), float(h["revenue"])) for h in hist[: i + 1]],
            history=hist[: i + 1],
        )
        try:
            reason, _ = classify(snapshot)
            if reason != "ok":
                continue
            model = build_model(snapshot, heavy=False)
        except Exception:
            continue
        base = model.runs["Base"]
        fc_rev = float(base["Revenue"].sum())
        fc_ebit = float(base["EBIT"].sum())
        act_rev = actual.get("revenue")
        act_ebit = actual.get("operating_income")
        rows.append(
            {
                "Forecast year": str(actual.get("year", "")),
                "From year": str(prior.get("year", "")),
                "Actual revenue": _fmt_money(act_rev, cur),
                "Forecast revenue": _fmt_money(fc_rev, cur),
                "Revenue error %": _fmt_pct(
                    (fc_rev / act_rev - 1.0) if act_rev else None
                ),
                "Actual EBIT": _fmt_money(act_ebit, cur),
                "Forecast EBIT": _fmt_money(fc_ebit, cur),
                "EBIT error %": _fmt_pct(
                    (fc_ebit / act_ebit - 1.0) if act_ebit else None
                ),
            }
        )
    return pd.DataFrame(rows)


def stock_commentary_grounding(fin: Financials, model: StockModel) -> list[dict[str, str]]:
    """Say which reported number or assumption each commentary sentence came from."""
    cur = fin.currency or "USD"
    return [
        {
            "Sentence": "1 · actual results",
            "Basis": (
                f"Reported income statement {fin.fiscal_year}: revenue {_fmt_money(fin.revenue, cur)}, "
                f"prior year {_fmt_money(fin.prior_revenue, cur)}, operating income {_fmt_money(fin.operating_income, cur)}."
            ),
        },
        {
            "Sentence": "2 · main assumption and lever",
            "Basis": (
                f"Base drivers: growth {_fmt_pct(model.base_growth)} from revenue history, "
                f"cost of revenue {_fmt_pct(model.cogs_pct)} from reported statements, operating expense growth "
                f"{_fmt_pct(model.opex_growth_annual)} assumed. Top lever from the tornado table: {model.top_lever}."
            ),
        },
        {
            "Sentence": "3 · simulated range and break-even",
            "Basis": (
                "Monte Carlo percentiles from the saved seed (P10, P90) and the break-even table (first positive EBIT month)."
                if model.mc is not None
                else "Break-even table (first positive EBIT month). Monte Carlo was skipped in the fast view."
            ),
        },
    ]


def cash_view(model: StockModel) -> pd.DataFrame:
    """Formatted monthly cash bridge for the stock page."""
    cf = model.cash_flow
    if cf is None or len(cf) == 0:
        return pd.DataFrame()
    cur = "USD"
    out = pd.DataFrame(index=cf.index)
    out.index.name = "Month"
    for col in cf.columns:
        out[col] = [_fmt_money(v, cur) for v in cf[col].to_numpy(dtype=float)]
    return out.reset_index()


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
    views["monte_carlo"] = (
        {
            "p10": model.mc.p10,
            "p50": model.mc.p50,
            "p90": model.mc.p90,
            "probability_of_loss": model.mc.probability_of_loss,
        }
        if model.mc is not None
        else None
    )
    views["breakeven"] = {
        "month": model.breakeven["month"],
        "month_number": model.breakeven["month_number"],
        "revenue_needed_at_turn": model.breakeven["customers_needed_at_turn"],
        "revenue_at_turn": model.breakeven["customers_at_turn"],
        "revenue_needed_last": model.breakeven["customers_needed_last"],
        "revenue_last": model.breakeven["customers_last"],
    }
    views["commentary"] = model.commentary
    views["data_quality"] = data_quality(result.financials)
    views["history"] = history_table(result.financials)
    views["backtest"] = backtest(result.financials)
    views["cash"] = model.cash_flow
    views["cash_summary"] = model.cash_summary
    views["commentary_grounding"] = stock_commentary_grounding(result.financials, model)
    views["industry_preset"] = fpa.preset_for_industry(
        result.financials.sector, result.financials.industry
    )
    return views
