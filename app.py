"""FP&A Forecasting and Scenario Engine - Streamlit page.

Run locally:  streamlit run app.py
The maths lives in fpa.py; this file only collects inputs and draws results.
"""

from __future__ import annotations

import html as html_lib

import numpy as np
import pandas as pd
import streamlit as st

import fpa
from ui_charts import (
    apply_chart_theme,
    breakeven_figure,
    callout_html,
    chip,
    html_table,
    mc_figure,
    metric_grid,
    money,
    money_span,
    month_label,
    month_short,
    pct,
    pct_span,
    pnl_figure,
    rolling_figure,
    scenario_revenue_figure,
    section_head_html,
    signed_money,
    summary_figure,
    tornado_figure,
)
from ui_theme import PLOT_CONFIG, chart_colors, theme_css

st.set_page_config(
    page_title="FP&A Forecast Engine",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Page constants
# ---------------------------------------------------------------------------

DEFAULT_SEASON_TEXT = ", ".join(f"{w:g}" for w in fpa.RAW_SEASONALITY)

# key, label, min (display), max (display), step (display), format, scale to driver, help
SLIDER_SPECS = [
    ("start_customers", "Starting customers", 100.0, 5000.0, 50.0, "%.0f", 1.0,
     "Customers on the books at the start of month 1."),
    ("monthly_growth", "Monthly growth", 0.0, 10.0, 0.1, "%.1f%%", 100.0,
     "New customers added each month as a share of the customer base."),
    ("churn", "Monthly churn", 0.0, 10.0, 0.1, "%.1f%%", 100.0,
     "Customers lost each month as a share of the customer base."),
    ("arpu", "ARPU ($ per customer per month)", 10.0, 200.0, 1.0, "$%.0f", 1.0,
     "Revenue per customer per month, before any price rise."),
    ("price_rise", "Price rise", 0.0, 25.0, 0.5, "%.1f%%", 100.0,
     "One-off ARPU increase that lands in the price-rise month."),
    ("price_rise_month", "Price-rise month (1-12)", 1.0, 12.0, 1.0, "%.0f", 1.0,
     "Month the price rise lands: 1 = January, 7 = July, 12 = December."),
    ("cogs_pct", "COGS (% of revenue)", 0.0, 90.0, 0.5, "%.1f%%", 100.0,
     "Cost of goods sold as a share of revenue."),
    ("fixed_opex_start", "Fixed opex, month 1", 1000.0, 200000.0, 1000.0, "$%,.0f", 1.0,
     "Monthly fixed costs in month 1: salaries, rent, software. Grows at the rate below."),
    ("opex_growth", "Fixed opex growth (monthly)", 0.0, 5.0, 0.1, "%.1f%%", 100.0,
     "Monthly growth in fixed costs and, when the headcount plan is active, salaries."),
    ("variable_opex_pct", "Variable opex (% of revenue)", 0.0, 60.0, 0.5, "%.1f%%", 100.0,
     "Sales and marketing and other costs that vary with revenue."),
    ("tax_rate", "Tax rate", 0.0, 60.0, 1.0, "%.0f%%", 100.0,
     "Tax on positive EBIT only. Losses get no tax refund."),
]
SLIDER_BY_KEY = {spec[0]: spec for spec in SLIDER_SPECS}

TORNADO_LABELS = {
    "arpu": "ARPU",
    "cogs_pct": "COGS %",
    "monthly_growth": "Monthly growth",
    "churn": "Churn",
    "opex_growth": "Fixed opex growth",
}

RESET_KEYS = {
    "season_text",
    "edit_scenario",
    "pnl_scenario",
    "actuals_source",
    "actuals_file",
    "n_actual",
    "var_period",
    "budget_scenario",
    "mc_runs",
    "mc_growth_sd",
    "mc_churn_sd",
    "mc_arpu_sd",
    "mc_seed",
    "use_headcount",
}


# ---------------------------------------------------------------------------
# Callbacks
# ---------------------------------------------------------------------------


def _reset_sample() -> None:
    for key in list(st.session_state.keys()):
        if key.startswith(("drv_", "hc_")) or key in RESET_KEYS:
            del st.session_state[key]


def _reroll_seed() -> None:
    st.session_state["mc_seed"] = int(st.session_state.get("mc_seed", 42)) + 1


# ---------------------------------------------------------------------------
# Cached Monte Carlo (pure function in fpa.py)
# ---------------------------------------------------------------------------


@st.cache_data(show_spinner=False, max_entries=48)
def cached_monte_carlo(base_items, n, seed, g_sd, c_sd, a_sd, season_tuple, hc_key):
    base = dict(base_items)
    headcount = None
    if hc_key is not None:
        headcount = [
            {"role": r, "start_month": m, "monthly_salary": s, "count": c}
            for r, m, s, c in hc_key
        ]
    return fpa.monte_carlo(
        base,
        n=int(n),
        seed=int(seed),
        growth_sd=float(g_sd),
        churn_sd=float(c_sd),
        arpu_sd=float(a_sd),
        seasonality=list(season_tuple),
        headcount=headcount,
    )


# ---------------------------------------------------------------------------
# Read widget state (before widgets are drawn, so every section uses today's values)
# ---------------------------------------------------------------------------


def scenario_from_state(name: str) -> dict[str, float]:
    defaults = fpa.SAMPLE_SCENARIOS[name]
    out: dict[str, float] = {}
    for key in fpa.DRIVER_KEYS:
        spec = SLIDER_BY_KEY[key]
        scale = spec[6]
        default_display = float(defaults[key]) * scale
        stored = st.session_state.get(f"drv_{name}_{key}", default_display)
        try:
            value = float(stored)
        except (TypeError, ValueError):
            value = float(default_display)
        out[key] = value / scale
    return out


# ---------------------------------------------------------------------------
# Sidebar: appearance and reset
# ---------------------------------------------------------------------------

with st.sidebar:
    st.markdown(
        '<div class="side-brand"><span class="brand-mark"><i></i><i></i></span>'
        '<span class="brand-word">FP&A Forecast Engine</span></div>',
        unsafe_allow_html=True,
    )
    st.markdown('<div class="side-label">Appearance</div>', unsafe_allow_html=True)
    dark = st.toggle("Dark mode", value=True, key="dark_mode")
    motion = st.toggle(
        "Smooth animations",
        value=True,
        key="motion",
        help="Fade and slide when cards load, plus soft hover lifts. Turn off for instant changes.",
    )
    st.markdown('<div class="side-label">Sample controls</div>', unsafe_allow_html=True)
    st.button(
        "Reset sample assumptions",
        on_click=_reset_sample,
        key="reset_all",
        use_container_width=True,
    )
    st.caption(
        "Resets drivers, seasonality, headcount, actuals choice and Monte Carlo settings "
        "to the sample values. Dark mode and animations stay as they are."
    )
    st.markdown('<div class="side-label">About</div>', unsafe_allow_html=True)
    st.caption(
        "Project 3 from the 3 Finance Projects guide. Educational, not investment advice. "
        "Default drivers are sample assumptions, not a real company."
    )

st.html(theme_css(dark, motion))

# ---------------------------------------------------------------------------
# Build current inputs from state
# ---------------------------------------------------------------------------

scenarios = {name: scenario_from_state(name) for name in fpa.SCENARIO_ORDER}

season_text = str(st.session_state.get("season_text", DEFAULT_SEASON_TEXT))
season_error: str | None = None
try:
    parts = [p.strip() for p in season_text.replace(";", ",").split(",") if p.strip() != ""]
    if len(parts) != fpa.N_MONTHS:
        raise ValueError(
            f"Seasonality needs exactly {fpa.N_MONTHS} monthly weights; got {len(parts)}."
        )
    try:
        raw_weights = [float(p) for p in parts]
    except ValueError:
        raise ValueError(
            "Seasonality weights must be numbers separated by commas, for example "
            "0.85, 0.85, 0.95, 1, 1, 1.05, 1, 0.95, 1.05, 1.1, 1.15, 1.25."
        ) from None
    season = fpa.seasonality_report(raw_weights)
except ValueError as exc:
    season_error = str(exc)
    season = fpa.seasonality_report(fpa.RAW_SEASONALITY)
season_weights = season["weights"]

use_headcount = bool(st.session_state.get("use_headcount", False))
HC_ROWS = len(fpa.DEFAULT_HEADCOUNT)
hc_rows: list[dict] = []
for _i, _default in enumerate(fpa.DEFAULT_HEADCOUNT):
    hc_rows.append(
        {
            "Role": str(st.session_state.get(f"hc_role_{_i}", _default["Role"])),
            "Start month": int(st.session_state.get(f"hc_month_{_i}", _default["Start month"])),
            "Monthly salary": float(
                st.session_state.get(f"hc_salary_{_i}", _default["Monthly salary"])
            ),
            "Count": int(st.session_state.get(f"hc_count_{_i}", _default["Count"])),
        }
    )
headcount_plan = None
headcount_error: str | None = None
if use_headcount:
    try:
        headcount_plan = fpa.normalise_headcount_plan(hc_rows)
        fpa.headcount_opex(headcount_plan)
    except ValueError as exc:
        headcount_error = str(exc)
        headcount_plan = None

# ---------------------------------------------------------------------------
# Core calculations (pure functions)
# ---------------------------------------------------------------------------

try:
    runs = fpa.run_scenarios(scenarios, seasonality=season_weights, headcount=headcount_plan)
    summary = fpa.scenario_summary(runs)
    sens = fpa.tornado(scenarios=scenarios, seasonality=season_weights, headcount=headcount_plan)
    base_pnl = runs["Base"]
    be = fpa.breakeven_analysis(
        scenarios["Base"], base_pnl, seasonality=season_weights, headcount=headcount_plan
    )
    core_error = None
except ValueError as exc:
    core_error = str(exc)

if core_error is not None:
    st.markdown(
        callout_html(
            "danger",
            f"<strong>The model could not run.</strong> {html_lib.escape(core_error)}",
            "Check the drivers",
        ),
        unsafe_allow_html=True,
    )
    st.stop()

base_summary = summary.loc["Base"]
top_lever_key = fpa.tornado_top_lever(sens)
top_lever_label = TORNADO_LABELS.get(top_lever_key, top_lever_key)
top_up = float(sens.iloc[0, 1])
top_down = float(sens.iloc[0, 0])
top_swing = max(abs(top_up), abs(top_down))
be_month_text = month_label(be["month"]) if be["month"] is not None else "Never in 12 months"
base_exit = float(base_summary["Exit customers"])
base_start = float(scenarios["Base"]["start_customers"])
exit_change = base_exit / base_start - 1.0 if base_start else float("nan")

# ---------------------------------------------------------------------------
# Header and hero metrics
# ---------------------------------------------------------------------------

st.markdown(
    '<div class="brandbar"><div class="brand-left">'
    '<span class="brand-mark"><i></i><i></i></span>'
    '<span class="brand-word">FP&A Forecast Engine</span></div>'
    '<span class="brand-badge">Educational, not investment advice</span></div>',
    unsafe_allow_html=True,
)
st.markdown(
    '<div class="hero">'
    '<div class="hero-eyebrow">Project 3 · Driver-based planning</div>'
    '<div class="hero-title">FP&amp;A Forecasting and Scenario Engine</div>'
    '<div class="hero-sub">A 12-month driver-based plan for a subscription business. Set the '
    "drivers, compare Worst, Base and Best, find the biggest profit lever, test budget vs actual, "
    "and roll the forecast as months close.</div>"
    '<div class="hero-pills">'
    '<span class="pill">Sample assumptions · not a real company</span>'
    '<span class="pill">12-month plan</span>'
    '<span class="pill">Pure Python engine · offline pytest suite</span>'
    '<span class="pill">Educational, not investment advice</span>'
    "</div></div>",
    unsafe_allow_html=True,
)

st.markdown(
    metric_grid(
        [
            {
                "label": "Base revenue · 12 months",
                "value": money(base_summary["Revenue"]),
                "sub": "Base scenario · sample assumptions",
            },
            {
                "label": "Base EBIT · 12 months",
                "value": money(base_summary["EBIT"]),
                "sub": f"{pct(base_summary['EBIT margin'])} EBIT margin",
                "tone": "pos" if base_summary["EBIT"] >= 0 else "neg",
            },
            {
                "label": "Base net income",
                "value": money(base_summary["Net income"]),
                "sub": f"{pct(base_summary['Net income'] / base_summary['Revenue'])} net margin",
            },
            {
                "label": "Exit customers · Base",
                "value": f"{base_exit:,.1f}",
                "sub": f"{exit_change:+.1%} vs {base_start:,.0f} starting customers",
            },
            {
                "label": "First EBIT-positive month",
                "value": be_month_text,
                "sub": "Base scenario, monthly EBIT above zero",
            },
            {
                "label": "Top profit lever",
                "value": top_lever_label,
                "sub": f"±10% moves annual EBIT by {money(top_swing)}",
                "tone": "accent",
            },
        ]
    ),
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# 01 Drivers and live scenario chart
# ---------------------------------------------------------------------------

st.markdown(
    section_head_html(
        "01",
        "Drivers & live scenario chart",
        "Edit the drivers for Worst, Base and Best. Every slider re-runs all three scenarios "
        "and the live revenue chart. Driver definitions and formulas are in the README.",
    ),
    unsafe_allow_html=True,
)
left, right = st.columns([1.02, 1.15], gap="medium")
with left:
    with st.container(key="panel_drivers_inputs"):
        selected = st.radio(
            "Scenario to edit",
            fpa.SCENARIO_ORDER,
            index=1,
            horizontal=True,
            key="edit_scenario",
            label_visibility="collapsed",
        )
        st.caption(
            f"Editing: {selected}. Changes stay in this scenario only; all three scenarios "
            "re-run together."
        )
        for key, label, lo, hi, step, fmt, scale, help_text in SLIDER_SPECS:
            widget_key = f"drv_{selected}_{key}"
            default_display = float(fpa.SAMPLE_SCENARIOS[selected][key]) * scale
            current = st.session_state.get(widget_key, default_display)
            try:
                current = float(current)
            except (TypeError, ValueError):
                current = float(default_display)
            current = min(max(current, lo), hi)
            st.slider(
                label,
                min_value=float(lo),
                max_value=float(hi),
                value=float(current),
                step=float(step),
                format=fmt,
                key=widget_key,
                help=help_text,
            )
        with st.expander("Seasonality weights (12 months)", expanded=False):
            st.text_input(
                "Monthly weights, comma separated (Jan to Dec)",
                value=season_text,
                key="season_text",
                help=(
                    "Weights are normalised to average 1.000, so seasonality moves revenue "
                    "between months but never changes the annual total."
                ),
            )
            if season_error:
                st.markdown(
                    callout_html(
                        "danger",
                        "<strong>Using the sample seasonality weights.</strong> "
                        + html_lib.escape(season_error),
                    ),
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    callout_html(
                        "info" if season["normalised"] else "ok",
                        html_lib.escape(season["message"]),
                    ),
                    unsafe_allow_html=True,
                )
            pills = "".join(
                f'<span class="weight-pill">{month_short(m)} {w:.3f}</span>'
                for m, w in zip(fpa.MONTHS, season_weights)
            )
            st.markdown(f'<div class="weights-list">{pills}</div>', unsafe_allow_html=True)

with right:
    with st.container(key="panel_live_chart"):
        st.markdown(
            '<div class="subhead" style="margin-top:0">Monthly revenue by scenario</div>',
            unsafe_allow_html=True,
        )
        fig_live = scenario_revenue_figure(runs, selected, dark)
        st.plotly_chart(
            fig_live, width="stretch", config=PLOT_CONFIG, theme=None, key="chart_live"
        )
        st.caption(
            f"Live chart: {selected} is highlighted. Any slider change updates this chart and "
            "every number on the page."
        )
        warnings_html = []
        for name in fpa.SCENARIO_ORDER:
            ws = fpa.driver_warnings(scenarios[name])
            if ws:
                warnings_html.append(
                    f"<strong>{name}:</strong> " + " ".join(html_lib.escape(w) for w in ws)
                )
        if warnings_html:
            st.markdown(
                callout_html("warn", "<br>".join(warnings_html), "Driver watch-outs"),
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                callout_html(
                    "ok",
                    "No driver warnings. Growth covers churn in every scenario and each "
                    "revenue dollar contributes before fixed costs.",
                ),
                unsafe_allow_html=True,
            )

# ---------------------------------------------------------------------------
# 02 12-month P&L
# ---------------------------------------------------------------------------

st.markdown(
    section_head_html(
        "02",
        "12-month P&L",
        "Monthly customers, revenue, costs, EBIT, tax and net income for the chosen "
        "scenario. Identity check: Gross profit - Opex = EBIT and EBIT - Tax = Net income "
        "in every month.",
    ),
    unsafe_allow_html=True,
)
pnl_choice = st.radio(
    "P&L scenario",
    fpa.SCENARIO_ORDER,
    index=1,
    horizontal=True,
    key="pnl_scenario",
    label_visibility="collapsed",
)
pnl_frame = runs[pnl_choice]
with st.container(key="panel_pnl_chart"):
    fig_pnl = pnl_figure(pnl_frame, dark, pnl_choice)
    st.plotly_chart(
        fig_pnl, width="stretch", config=PLOT_CONFIG, theme=None, key="chart_pnl"
    )
    st.caption(
        f"{pnl_choice} scenario · top: monthly revenue · bottom: monthly EBIT (green above "
        "zero, red below)."
    )

pnl_rows: list[list[str]] = []
for month, row in pnl_frame.iterrows():
    pnl_rows.append(
        [
            month_label(month),
            f"{row['Customers']:,.0f}",
            money_span(row["Revenue"]),
            money_span(row["COGS"]),
            money_span(row["Gross profit"]),
            money_span(row["Opex"]),
            money_span(row["EBIT"]),
            money_span(row["Tax"]),
            money_span(row["Net income"]),
        ]
    )
pnl_rows.append(
    ["Total / exit", f"{pnl_frame['Customers'].iloc[-1]:,.1f}"]
    + [
        money_span(pnl_frame[col].sum())
        for col in ("Revenue", "COGS", "Gross profit", "Opex", "EBIT", "Tax", "Net income")
    ]
)
st.markdown(
    html_table(
        ["Month", "Customers", "Revenue", "COGS", "Gross profit", "Opex", "EBIT", "Tax", "Net income"],
        pnl_rows,
        numeric_cols=range(1, 9),
        row_classes=[""] * 12 + ["total"],
    ),
    unsafe_allow_html=True,
)
drv_disp = scenarios[pnl_choice]
st.markdown(
    f'<div class="note">{pnl_choice} scenario · sample assumptions · dollars. Opex = fixed '
    "opex + variable opex. Tax = max(EBIT, 0) × "
    f"{pct(drv_disp['tax_rate'], 0)}. Price rise of {pct(drv_disp['price_rise'], 1)} "
    f"lands in month {int(round(drv_disp['price_rise_month']))}. 'Total / exit' shows the "
    "12-month sum for money lines and the December customer count for Customers.</div>",
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# 03 Scenario summary
# ---------------------------------------------------------------------------

st.markdown(
    section_head_html(
        "03",
        "Scenario summary: Worst, Base, Best",
        "One table for the three consistent driver sets: revenue, margins, EBIT, net "
        "income and exit customers.",
    ),
    unsafe_allow_html=True,
)
summary_rows: list[list[str]] = []
for name, row in summary.iterrows():
    summary_rows.append(
        [
            f"<strong>{name}</strong>",
            money(row["Revenue"]),
            pct(row["Gross margin"]),
            money_span(row["EBIT"]),
            pct_span(row["EBIT margin"]),
            money_span(row["Net income"]),
            f"{row['Exit customers']:,.1f}",
        ]
    )
st.markdown(
    html_table(
        ["Scenario", "Revenue", "Gross margin", "EBIT", "EBIT margin", "Net income", "Exit customers"],
        summary_rows,
        numeric_cols=range(1, 7),
        table_class="compact",
    ),
    unsafe_allow_html=True,
)
spread_value = float(summary.loc["Best", "EBIT"] - summary.loc["Worst", "EBIT"])
st.markdown(
    callout_html(
        "info",
        f"Scenario spread: annual EBIT ranges from {money(summary.loc['Worst', 'EBIT'])} "
        f"(Worst) to {money(summary.loc['Best', 'EBIT'])} (Best), a spread of "
        f"{money(spread_value)}. A wide spread means the plan is very sensitive to the "
        "assumptions; a narrow one means the drivers are stable. Sample assumptions only.",
        "Reading the spread",
    ),
    unsafe_allow_html=True,
)
with st.container(key="panel_summary_chart"):
    fig_summary = summary_figure(summary, dark)
    st.plotly_chart(
        fig_summary, width="stretch", config=PLOT_CONFIG, theme=None, key="chart_summary"
    )
    st.caption("Annual revenue and EBIT by scenario. Revenue bars use the scenario colour; EBIT bars are green when positive and red when negative.")

# ---------------------------------------------------------------------------
# 04 Tornado sensitivity
# ---------------------------------------------------------------------------

st.markdown(
    section_head_html(
        "04",
        "Tornado sensitivity: what moves EBIT most",
        "Move each driver +10% and -10% alone around Base, rank by the change in annual "
        "EBIT, and put attention on the top bar.",
    ),
    unsafe_allow_html=True,
)
t_left, t_right = st.columns([1.25, 1.0], gap="medium")
with t_left:
    with st.container(key="panel_tornado_chart"):
        fig_tornado = tornado_figure(sens, TORNADO_LABELS, dark)
        st.plotly_chart(
            fig_tornado, width="stretch", config=PLOT_CONFIG, theme=None, key="chart_tornado"
        )
        st.caption(
            "Each bar moves one driver +10% or -10% alone around Base and shows the change "
            "in annual EBIT. Green = EBIT rises; red = EBIT falls."
        )
with t_right:
    with st.container(key="panel_tornado_side"):
        share_text = ""
        if base_summary["EBIT"] > 0:
            share_text = (
                f" That swing equals {pct(top_swing / base_summary['EBIT'])} of Base annual EBIT."
            )
        st.markdown(
            callout_html(
                "info",
                f"<strong>Top lever: {top_lever_label}.</strong> A 10% move changes annual EBIT "
                f"by {signed_money(top_down)} (down) or {signed_money(top_up)} (up)."
                + share_text,
                "What matters most",
            ),
            unsafe_allow_html=True,
        )
        t_rows: list[list[str]] = []
        for driver, row in sens.iterrows():
            t_rows.append(
                [
                    f"<strong>{TORNADO_LABELS.get(driver, driver)}</strong>",
                    money_span(row.iloc[0]),
                    money_span(row.iloc[1]),
                ]
            )
        st.markdown(
            html_table(
                ["Driver", str(sens.columns[0]), str(sens.columns[1])],
                t_rows,
                numeric_cols=(1, 2),
                row_classes=["hl"] + [""] * (len(t_rows) - 1),
                table_class="compact",
            ),
            unsafe_allow_html=True,
        )
        st.markdown(
            '<div class="note">The tornado covers monthly growth, churn, ARPU, COGS % and '
            "fixed opex growth. Starting customers is left out because a 10% move equals a "
            "10% ARPU move; tax does not change EBIT; the price-rise month is not a scale "
            "driver.</div>",
            unsafe_allow_html=True,
        )

# ---------------------------------------------------------------------------
# 05 Budget vs actual, exception flags, flexible budget and rolling forecast
# ---------------------------------------------------------------------------

st.markdown(
    section_head_html(
        "05",
        "Budget vs actual, exception flags and rolling forecast",
        "Compare the budget with actuals, show only lines that miss budget in the wrong "
        "direction by more than 5%, then restate costs on a flexible budget and roll the "
        "forecast as months close.",
    ),
    unsafe_allow_html=True,
)

with st.container(key="panel_actuals_controls"):
    src_col, opt_col = st.columns([1.05, 1.0], gap="medium")
    with src_col:
        actuals_source = st.radio(
            "Actuals source",
            ["Sample simulated actuals", "Upload CSV"],
            index=0,
            horizontal=True,
            key="actuals_source",
        )
        if actuals_source == "Upload CSV":
            uploaded_file = st.file_uploader(
                "Actuals CSV · Month (optional), Revenue, COGS, Opex, EBIT",
                type=["csv"],
                key="actuals_file",
                help=(
                    "One row per month from 2027-01 with no gaps. If Month is present it must "
                    "be consecutive from 2027-01. Revenue, COGS and Opex cannot be negative; "
                    "EBIT can be negative."
                ),
            )
        else:
            uploaded_file = None
            st.caption(
                "Sample simulated actuals: budget plus noise (3% revenue, 2% opex) and a "
                "planted 12% COGS overrun from month 4. Invented data, not a real company."
            )
    with opt_col:
        budget_scenario = st.radio(
            "Budget scenario for variance and rolling forecast",
            fpa.SCENARIO_ORDER,
            index=1,
            horizontal=True,
            key="budget_scenario",
        )
        n_actual_widget = int(
            st.slider(
                "Closed months in the rolling forecast",
                1,
                11,
                4,
                1,
                key="n_actual",
                help=(
                    "Actuals are used for this many closed months; the budget is used for "
                    "the rest. 0 means nothing has closed; 12 means the year is complete."
                ),
            )
        )
        var_period = st.radio(
            "Variance period",
            ["Full year", "Closed months"],
            index=0,
            horizontal=True,
            key="var_period",
        )
    sample_csv_budget = runs[budget_scenario]
    sample_actuals_for_csv = fpa.fake_actuals(
        sample_csv_budget,
        seed=3,
        cogs_pct=float(scenarios[budget_scenario]["cogs_pct"]),
        overrun=0.12,
        tax_rate=float(scenarios[budget_scenario]["tax_rate"]),
    )
    st.download_button(
        "Download sample actuals CSV (simulated)",
        data=fpa.actuals_to_csv(sample_actuals_for_csv),
        file_name="sample_actuals.csv",
        mime="text/csv",
        key="dl_actuals_csv",
    )

budget_sel_drivers = scenarios[budget_scenario]
budget_sel_pnl = runs[budget_scenario]
sample_actuals = fpa.fake_actuals(
    budget_sel_pnl,
    seed=3,
    cogs_pct=float(budget_sel_drivers["cogs_pct"]),
    overrun=0.12,
    tax_rate=float(budget_sel_drivers["tax_rate"]),
)

upload_error: str | None = None
upload_pending = False
using_sample = True
actual_note = (
    "Sample simulated actuals (fake_actuals with a planted COGS overrun) - not real "
    "company data."
)
if actuals_source == "Upload CSV":
    if uploaded_file is None:
        upload_pending = True
        actual = sample_actuals
    else:
        try:
            actual = fpa.load_actuals_csv(uploaded_file.getvalue())
            using_sample = False
            actual_note = f"Uploaded actuals from {uploaded_file.name}."
        except ValueError as exc:
            upload_error = str(exc)
            actual = sample_actuals
else:
    actual = sample_actuals

if upload_error:
    st.markdown(
        callout_html(
            "danger",
            "<strong>Upload rejected.</strong> "
            + html_lib.escape(upload_error)
            + " The tables below use the sample simulated actuals instead.",
            "Actuals CSV problem",
        ),
        unsafe_allow_html=True,
    )
elif upload_pending:
    st.markdown(
        callout_html(
            "info",
            "No CSV uploaded yet. The tables below use the sample simulated actuals until "
            "you upload a file.",
        ),
        unsafe_allow_html=True,
    )
elif using_sample:
    st.markdown(
        callout_html(
            "warn",
            "<strong>Sample simulated actuals.</strong> Budget plus noise and a planted COGS "
            "overrun from month 4. Not a real company. Upload real actuals before you claim "
            "a variance.",
            "Simulated data",
        ),
        unsafe_allow_html=True,
    )

n_eff = min(n_actual_widget, len(actual))
if n_actual_widget > len(actual):
    st.markdown(
        callout_html(
            "warn",
            f"Closed months is set to {n_actual_widget}, but the actuals cover {len(actual)} "
            f"months. The rolling forecast uses {n_eff} closed months.",
        ),
        unsafe_allow_html=True,
    )

period_mode = var_period
period_fallback_note: str | None = None
if period_mode == "Full year" and len(actual) < fpa.N_MONTHS:
    period_mode = "Closed months"
    period_fallback_note = (
        f"Full-year variance needs {fpa.N_MONTHS} months of actuals; showing the "
        f"{len(actual)} closed months instead."
    )
if period_mode == "Full year":
    budget_period = budget_sel_pnl
    actual_period = actual.iloc[: fpa.N_MONTHS]
    period_label_text = "full year"
    n_period = fpa.N_MONTHS
else:
    n_period = n_eff
    budget_period = budget_sel_pnl.iloc[:n_period]
    actual_period = actual.iloc[:n_period]
    period_label_text = f"{n_period} closed months"
if period_fallback_note:
    st.markdown(callout_html("warn", period_fallback_note), unsafe_allow_html=True)

try:
    var_table = fpa.variance(budget_period, actual_period)
    flagged = fpa.flag_variances(var_table)
    var_totals = fpa.variance_totals(var_table)
    flex = fpa.flexible_budget(budget_period, actual_period)
    flex_annual = fpa.flexible_summary(flex)
    rolling = fpa.rolling_forecast(
        budget_sel_pnl, actual, n_eff, tax_rate=float(budget_sel_drivers["tax_rate"])
    )
    commentary = fpa.write_commentary(
        var_table, flagged, flex, period_label=period_label_text
    )
    var_error: str | None = None
except ValueError as exc:
    var_error = str(exc)

if var_error is not None:
    st.markdown(
        callout_html(
            "danger",
            "<strong>The variance engine could not run.</strong> "
            + html_lib.escape(var_error),
        ),
        unsafe_allow_html=True,
    )
    st.stop()

# --- headline cards for this section --------------------------------------
root_totals = var_totals[var_totals["Line"].isin(["Revenue", "COGS", "Opex"])].copy()
adverse_root = root_totals[root_totals["Status"] == "Unfavourable"].copy()
if len(adverse_root):
    biggest_adverse = adverse_root.loc[adverse_root["Variance"].abs().idxmax()]
    biggest_abs = adverse_root.loc[adverse_root["Variance"].abs().idxmax()]
    # Prefer the largest line that is actually flagged; fall back to the largest adverse.
    flagged_root = adverse_root[adverse_root["Line"].isin(set(flagged["Line"]))] if len(flagged) else adverse_root.iloc[0:0]
    if len(flagged_root):
        biggest_abs = flagged_root.loc[flagged_root["Variance"].abs().idxmax()]
    big_line = str(biggest_abs["Line"])
    big_val = float(biggest_abs["Variance"])
    big_pct = big_val / float(biggest_abs["Budget"]) if float(biggest_abs["Budget"]) else float("nan")
    largest_card = {
        "label": f"Largest adverse line · {big_line}",
        "value": signed_money(big_val),
        "sub": f"{pct(big_pct)} vs budget · {period_label_text}",
        "tone": "neg",
    }
else:
    largest_card = {
        "label": "Largest adverse line",
        "value": "None",
        "sub": f"No adverse line variance in the {period_label_text}",
        "tone": "pos",
    }
flex_cogs = flex_annual[flex_annual["Line"] == "COGS"]
if len(flex_cogs):
    fc = flex_cogs.iloc[0]
    flex_card = {
        "label": "COGS efficiency variance",
        "value": money(fc["Efficiency variance"]),
        "sub": f"of {money(fc['Total variance'])} total COGS variance · volume {money(fc['Volume variance'])}",
        "tone": "neg" if fc["Efficiency variance"] > 0 else "pos",
    }
else:
    flex_card = {"label": "COGS efficiency variance", "value": "n/a", "sub": ""}
rolling_rev_delta = float(rolling["Revenue"].sum() - budget_sel_pnl["Revenue"].sum())
rolling_ebit_delta = float(rolling["EBIT"].sum() - budget_sel_pnl["EBIT"].sum())
st.markdown(
    metric_grid(
        [
            {
                "label": "Flagged rows",
                "value": f"{len(flagged)}",
                "sub": f"of {len(var_table)} line-months · adverse > 5%",
                "tone": "neg" if len(flagged) else "pos",
            },
            largest_card,
            flex_card,
            {
                "label": "Rolling annual revenue",
                "value": money(rolling["Revenue"].sum()),
                "sub": f"Budget {money(budget_sel_pnl['Revenue'].sum())} · {signed_money(rolling_rev_delta)} · {n_eff} closed months",
            },
            {
                "label": "Rolling annual EBIT",
                "value": money(rolling["EBIT"].sum()),
                "sub": f"Budget {money(budget_sel_pnl['EBIT'].sum())} · {signed_money(rolling_ebit_delta)} · {budget_scenario} budget",
                "tone": "pos" if rolling["EBIT"].sum() >= 0 else "neg",
            },
        ]
    ),
    unsafe_allow_html=True,
)

# --- variance summary -----------------------------------------------------
st.markdown(
    f'<div class="subhead">Variance summary · {period_label_text} · {budget_scenario} budget</div>',
    unsafe_allow_html=True,
)
vt_rows: list[list[str]] = []
for _, row in var_totals.iterrows():
    vt_rows.append(
        [
            f"<strong>{row['Line']}</strong>",
            money(row["Budget"]),
            money(row["Actual"]),
            money_span(row["Variance"]),
            pct_span(row["Variance %"]),
            chip(row["Status"]),
        ]
    )
st.markdown(
    html_table(
        ["Line", "Budget", "Actual", "Variance", "Variance %", "Status"],
        vt_rows,
        numeric_cols=(1, 2, 3, 4),
        table_class="compact",
    ),
    unsafe_allow_html=True,
)
st.markdown(
    '<div class="note">Variance = Actual - Budget; Variance % = (Actual - Budget) / Budget. '
    "Higher revenue and profit are favourable; higher costs are unfavourable. Variance % is "
    "n/a when the budget is zero and is never flagged.</div>",
    unsafe_allow_html=True,
)

# --- auto commentary ------------------------------------------------------
st.markdown(
    '<div class="commentary"><span class="kicker">Auto-written commentary</span>'
    + html_lib.escape(commentary)
    + "</div>",
    unsafe_allow_html=True,
)
st.caption(
    "Three sentences generated from the numbers above: the biggest variance, its likely "
    "cause and an action. Review it before you send it."
)

# --- exception flags ------------------------------------------------------
st.markdown(
    '<div class="subhead">Exception flags · only lines that miss budget in the wrong direction '
    "by more than 5%</div>",
    unsafe_allow_html=True,
)
if len(flagged) == 0:
    st.markdown(
        callout_html(
            "ok",
            f"No line missed budget in the wrong direction by more than 5% for the "
            f"{period_label_text}. All revenue, cost and profit lines are inside the threshold.",
            "No exception flags",
        ),
        unsafe_allow_html=True,
    )
else:
    counts = flagged["Line"].value_counts()
    count_text = ", ".join(f"{int(v)} {k}" for k, v in counts.items())
    st.markdown(
        f'<div class="note">Showing <strong>{len(flagged)}</strong> flagged rows out of '
        f"{len(var_table)} line-months checked ({html_lib.escape(count_text)}). Threshold: "
        "strictly more than 5% in the adverse direction.</div>",
        unsafe_allow_html=True,
    )
    f_rows: list[list[str]] = []
    for _, row in flagged.iterrows():
        f_rows.append(
            [
                month_label(row["Month"]),
                row["Line"],
                money(row["Budget"]),
                money(row["Actual"]),
                money_span(row["Variance"]),
                pct_span(row["Variance %"]),
                chip(row["Status"]),
            ]
        )
    st.markdown(
        html_table(
            ["Month", "Line", "Budget", "Actual", "Variance", "Variance %", "Status"],
            f_rows,
            numeric_cols=(2, 3, 4, 5),
            table_class="compact",
        ),
        unsafe_allow_html=True,
    )

# --- flexible budget ------------------------------------------------------
st.markdown(
    '<div class="subhead">Flexible budget · budgeted costs restated at actual revenue</div>',
    unsafe_allow_html=True,
)
fb_rows: list[list[str]] = []
for _, row in flex_annual.iterrows():
    fb_rows.append(
        [
            f"<strong>{row['Line']}</strong>",
            money(row["Budget"]),
            money(row["Flexed"]),
            money(row["Actual"]),
            money_span(row["Total variance"]),
            money_span(row["Volume variance"]),
            money_span(row["Efficiency variance"]),
            chip(row["Status"]),
        ]
    )
st.markdown(
    html_table(
        [
            "Line",
            "Budget",
            "Flexed at actual revenue",
            "Actual",
            "Total variance",
            "Volume",
            "Efficiency",
            "Status",
        ],
        fb_rows,
        numeric_cols=(1, 2, 3, 4, 5, 6),
    ),
    unsafe_allow_html=True,
)
explain_parts: list[str] = []
for line in ("COGS", "Opex"):
    match = flex_annual[flex_annual["Line"] == line]
    if len(match):
        row = match.iloc[0]
        total = float(row["Total variance"])
        volume = float(row["Volume variance"])
        efficiency = float(row["Efficiency variance"])
        if abs(total) < 1.0:
            continue
        driver = "a volume effect" if abs(volume) > abs(efficiency) else "an efficiency gap"
        explain_parts.append(
            f"<strong>{line}:</strong> of the {money(total)} total variance, {money(volume)} "
            f"comes from volume and {money(efficiency)} from efficiency or fixed spending "
            f"({driver})."
        )
if explain_parts:
    explain_html = (
        "Restating budgeted COGS and variable opex at actual revenue separates volume from "
        "efficiency. "
        + " ".join(explain_parts)
        + " Only the efficiency part is a true overspend; the volume part is expected when "
        "revenue differs from plan, so the raw variance flag overstates the problem."
    )
    st.markdown(
        callout_html("info", explain_html, "How a flexible budget changes the answer"),
        unsafe_allow_html=True,
    )
st.markdown(
    '<div class="note">COGS: flexed = actual revenue × budgeted COGS %; volume = flexed - '
    "budget; efficiency = actual - flexed. Opex: flexed = budget fixed opex + actual revenue "
    "× budgeted variable opex %; volume = (actual revenue - budget revenue) × variable %; "
    "efficiency = actual opex - flexed (variable rate gap plus fixed-spend gap). Total = "
    "volume + efficiency for both lines.</div>",
    unsafe_allow_html=True,
)

# --- rolling forecast -----------------------------------------------------
st.markdown(
    f'<div class="subhead">Rolling forecast · {n_eff} closed months at actual, '
    f"{fpa.N_MONTHS - n_eff} at budget ({budget_scenario} budget)</div>",
    unsafe_allow_html=True,
)
roll_sources = fpa.rolling_sources(n_eff)
col = chart_colors(dark)
st.markdown(
    '<div class="legend-row">'
    f'<span class="pill"><span class="legend-dot" style="background:{col["base"]}"></span>Actual months</span>'
    f'<span class="pill"><span class="legend-dot" style="background:{col["muted_bar"]}"></span>Budget months</span>'
    "</div>",
    unsafe_allow_html=True,
)
with st.container(key="panel_rolling_chart"):
    fig_roll = rolling_figure(rolling, roll_sources, dark)
    st.plotly_chart(
        fig_roll, width="stretch", config=PLOT_CONFIG, theme=None, key="chart_rolling"
    )
    st.caption(
        "Top: monthly revenue · bottom: monthly EBIT. Accent bars are closed months at "
        f"actual; muted bars are budget months. Closed months: {n_eff} of {fpa.N_MONTHS}."
    )
roll_rows: list[list[str]] = []
for i, (month, row) in enumerate(rolling.iterrows()):
    roll_rows.append(
        [
            month_label(month),
            chip(roll_sources[i]),
            money_span(row["Revenue"]),
            money_span(row["COGS"]),
            money_span(row["Opex"]),
            money_span(row["EBIT"]),
            money_span(row["Tax"]),
            money_span(row["Net income"]),
        ]
    )
st.markdown(
    html_table(
        ["Month", "Basis", "Revenue", "COGS", "Opex", "EBIT", "Tax", "Net income"],
        roll_rows,
        numeric_cols=(2, 3, 4, 5, 6, 7),
        table_class="compact",
    ),
    unsafe_allow_html=True,
)
st.markdown(
    '<div class="note">Actuals replace the budget for the first ' + str(n_eff) + " months; the "
    "budget stays for the open months, so the full-year view is always current. Closed-month "
    "tax and net income use actual Tax/Net income when present; otherwise they are recalculated "
    f"from actual EBIT at {pct(float(budget_sel_drivers['tax_rate']), 0)}. Customers stay on "
    "plan unless the actuals include a Customers column.</div>",
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# 06 Monte Carlo
# ---------------------------------------------------------------------------

st.markdown(
    section_head_html(
        "06",
        "Monte Carlo: a range for annual EBIT",
        "Draw monthly growth, churn and ARPU from independent normal distributions around "
        "Base, run the same forecast maths thousands of times, and report the 10th, 50th "
        "and 90th percentiles of annual EBIT.",
    ),
    unsafe_allow_html=True,
)

with st.container(key="panel_mc_controls"):
    mc_runs = st.radio(
        "Runs",
        [1000, 2000, 5000],
        index=1,
        horizontal=True,
        key="mc_runs",
        format_func=lambda x: f"{x:,}",
    )
    c1, c2, c3 = st.columns(3, gap="small")
    with c1:
        mc_growth_pp = st.slider(
            "Growth volatility (pp)",
            0.0,
            2.0,
            0.5,
            0.1,
            key="mc_growth_sd",
            format="%.1f pp",
            help="Standard deviation of monthly growth in percentage points, around the Base driver.",
        )
    with c2:
        mc_churn_pp = st.slider(
            "Churn volatility (pp)",
            0.0,
            2.0,
            0.5,
            0.1,
            key="mc_churn_sd",
            format="%.1f pp",
            help="Standard deviation of monthly churn in percentage points, around the Base driver.",
        )
    with c3:
        mc_arpu_sd = st.slider(
            "ARPU volatility ($)",
            0.0,
            10.0,
            2.0,
            0.5,
            key="mc_arpu_sd",
            format="$%.1f",
            help="Standard deviation of monthly ARPU in dollars, around the Base driver.",
        )
    s1, s2 = st.columns([1.0, 1.0], gap="small")
    with s1:
        mc_seed = st.number_input(
            "Random seed",
            min_value=1,
            max_value=9999,
            value=42,
            step=1,
            key="mc_seed",
            help="Same seed gives the same draws. Press New random seed for a fresh set.",
        )
    with s2:
        st.markdown('<div style="height: 26px"></div>', unsafe_allow_html=True)
        st.button(
            "New random seed",
            on_click=_reroll_seed,
            key="mc_reroll",
            use_container_width=True,
        )

hc_key = None
if headcount_plan is not None:
    hc_key = tuple(
        (str(r["role"]), int(r["start_month"]), float(r["monthly_salary"]), int(r["count"]))
        for _, r in headcount_plan.iterrows()
    )
base_items = tuple(sorted((k, float(v)) for k, v in scenarios["Base"].items()))
mc_error: str | None = None
try:
    mc_result = cached_monte_carlo(
        base_items,
        int(mc_runs),
        int(mc_seed),
        float(mc_growth_pp) / 100.0,
        float(mc_churn_pp) / 100.0,
        float(mc_arpu_sd),
        tuple(float(w) for w in season_weights),
        hc_key,
    )
except ValueError as exc:
    mc_error = str(exc)
    mc_result = None

if mc_error is not None:
    st.markdown(
        callout_html("danger", "<strong>Monte Carlo could not run.</strong> " + html_lib.escape(mc_error)),
        unsafe_allow_html=True,
    )
else:
    st.markdown(
        metric_grid(
            [
                {
                    "label": "P10 · bad year",
                    "value": money(mc_result.p10),
                    "sub": "10% of runs end below this annual EBIT",
                    "tone": "neg" if mc_result.p10 < 0 else "",
                },
                {
                    "label": "P50 · median",
                    "value": money(mc_result.p50),
                    "sub": f"Mean {money(mc_result.mean)} over {mc_result.n:,} runs",
                },
                {
                    "label": "P90 · good year",
                    "value": money(mc_result.p90),
                    "sub": "10% of runs end above this annual EBIT",
                    "tone": "pos",
                },
                {
                    "label": "Probability of a loss",
                    "value": pct(mc_result.probability_of_loss, 1),
                    "sub": "Share of runs with annual EBIT below zero",
                    "tone": "neg" if mc_result.probability_of_loss >= 0.5 else "",
                },
            ]
        ),
        unsafe_allow_html=True,
    )
    with st.container(key="panel_mc_chart"):
        fig_mc = mc_figure(
            mc_result.samples, mc_result.p10, mc_result.p50, mc_result.p90, dark
        )
        st.plotly_chart(
            fig_mc, width="stretch", config=PLOT_CONFIG, theme=None, key="chart_mc"
        )
        st.caption(
            "Histogram of annual EBIT across the runs; dotted lines are P10 and P90, the solid "
            "line is the median. Independent normal draws around Base growth, churn and ARPU, "
            f"clipped at zero; seed {mc_result.seed}. Sample assumptions only."
        )

# ---------------------------------------------------------------------------
# 07 Break-even
# ---------------------------------------------------------------------------

st.markdown(
    section_head_html(
        "07",
        "Break-even: the month and the customers needed",
        "Break-even is the first month with EBIT above zero, and the customer count where "
        "revenue x (1 - COGS % - variable opex %) covers fixed opex.",
    ),
    unsafe_allow_html=True,
)
be_customers_monthly: list[float] = []
for _m in range(1, fpa.N_MONTHS + 1):
    try:
        be_customers_monthly.append(
            fpa.breakeven_customers(
                scenarios["Base"], _m, seasonality=season_weights, headcount=headcount_plan
            )
        )
    except ValueError:
        be_customers_monthly.append(float("inf"))

base_be_drivers = scenarios["Base"]
season_last = float(season_weights[-1])
arpu_last = float(base_be_drivers["arpu"]) * (
    1.0 + float(base_be_drivers["price_rise"])
    if fpa.N_MONTHS >= int(round(float(base_be_drivers["price_rise_month"])))
    else 1.0
)
cm_last = arpu_last * season_last * (
    1.0 - float(base_be_drivers["cogs_pct"]) - float(base_be_drivers["variable_opex_pct"])
)
needed_last = be["customers_needed_last"]
last_month_label = month_label(fpa.MONTHS[-1])
if be["month"] is not None:
    turn_card = {
        "label": "First EBIT-positive month",
        "value": month_label(be["month"]),
        "sub": f"Month {be['month_number']} of the Base plan",
        "tone": "pos",
    }
    needed_turn = be["customers_needed_at_turn"]
    cust_turn = be["customers_at_turn"]
    if needed_turn is None or not np.isfinite(needed_turn):
        turn_needed_card = {
            "label": "Customers needed at the turn",
            "value": "n/a",
            "sub": "Contribution margin is not positive in that month",
        }
    else:
        turn_needed_card = {
            "label": "Customers needed at the turn",
            "value": f"{needed_turn:,.0f}",
            "sub": f"Plan has {cust_turn:,.0f} in {month_label(be['month'])} · "
            f"{cust_turn - needed_turn:,.0f} above break-even",
            "tone": "accent",
        }
else:
    turn_card = {
        "label": "First EBIT-positive month",
        "value": "Not in 12 months",
        "sub": "Base EBIT stays at or below zero under these drivers",
        "tone": "neg",
    }
    turn_needed_card = {
        "label": "Customers needed at the turn",
        "value": "n/a",
        "sub": "Base EBIT never turns positive in the 12 months",
    }
if needed_last is not None and np.isfinite(needed_last):
    last_needed_card = {
        "label": f"Customers needed in {last_month_label}",
        "value": f"{needed_last:,.0f}",
        "sub": f"Plan has {be['customers_last']:,.0f} in {last_month_label}",
        "tone": "accent" if be["customers_last"] >= needed_last else "neg",
    }
else:
    last_needed_card = {
        "label": f"Customers needed in {last_month_label}",
        "value": "n/a",
        "sub": "Each customer loses money before fixed costs",
    }
st.markdown(
    metric_grid(
        [
            turn_card,
            turn_needed_card,
            last_needed_card,
            {
                "label": f"Contribution per customer · {last_month_label}",
                "value": money(cm_last, 2),
                "sub": "ARPU x season x (1 - COGS % - variable opex %)",
                "tone": "pos" if cm_last > 0 else "neg",
            },
        ]
    ),
    unsafe_allow_html=True,
)
with st.container(key="panel_breakeven_chart"):
    fig_be = breakeven_figure(base_pnl, be_customers_monthly, dark, be["month"])
    st.plotly_chart(
        fig_be, width="stretch", config=PLOT_CONFIG, theme=None, key="chart_breakeven"
    )
    st.caption(
        "Base plan customers (solid) against the customers needed to break even each month "
        "(dashed). The dotted vertical line marks the first EBIT-positive month."
    )
st.markdown(
    '<div class="note">Customers needed_t = fixed opex_t / (ARPU_t × Season_t × (1 - COGS% - '
    "variable opex%)). Fixed opex_t follows the headcount plan when active, otherwise "
    "fixed opex start × (1 + fixed opex growth)^(t-1). Break-even is not reachable when "
    "contribution per customer is zero or negative.</div>",
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# 08 Headcount plan
# ---------------------------------------------------------------------------

st.markdown(
    section_head_html(
        "08",
        "Headcount plan: hire dates and salaries",
        "Replace the single fixed-opex line with roles, start months, salaries and headcount. "
        "When the plan is on, fixed opex is the sum of salaries from each hire month, and "
        "each scenario's fixed-opex growth raises salary levels each month.",
    ),
    unsafe_allow_html=True,
)
use_hc_now = st.toggle(
    "Use headcount plan for fixed opex (all scenarios)",
    value=use_headcount,
    key="use_headcount",
    help=(
        "When on, the plan replaces 'Fixed opex, month 1' and its growth for all three "
        "scenarios. Salaries still grow at each scenario's fixed-opex growth rate."
    ),
)
if headcount_error:
    st.markdown(
        callout_html(
            "danger",
            "<strong>Headcount plan problem.</strong> "
            + html_lib.escape(headcount_error)
            + " The model is using the fixed-opex driver line instead.",
        ),
        unsafe_allow_html=True,
    )

try:
    plan_display = fpa.normalise_headcount_plan(hc_rows)
except ValueError as exc:
    plan_display = None
    st.markdown(
        callout_html("danger", "<strong>Headcount plan problem.</strong> " + html_lib.escape(str(exc))),
        unsafe_allow_html=True,
    )

if plan_display is not None:
    base_opex_growth = float(scenarios["Base"]["opex_growth"])
    try:
        hc_cost_base = fpa.headcount_opex(plan_display, salary_growth=base_opex_growth)
    except ValueError as exc:
        hc_cost_base = None
        if not headcount_error:
            st.markdown(
                callout_html("danger", "<strong>Headcount plan problem.</strong> " + html_lib.escape(str(exc))),
                unsafe_allow_html=True,
            )
    fixed_line_year = float(scenarios["Base"]["fixed_opex_start"]) * float(
        np.sum((1.0 + base_opex_growth) ** np.arange(fpa.N_MONTHS))
    )
    if hc_cost_base is not None:
        active_text = (
            "Active: replacing the fixed-opex driver line."
            if use_hc_now and headcount_plan is not None
            else "Off: the model uses the fixed-opex driver line. Turn the switch on to use this plan."
        )
        st.markdown(
            metric_grid(
                [
                    {
                        "label": "Month-1 fixed opex from plan",
                        "value": money(hc_cost_base[0]),
                        "sub": f"Fixed-opex driver: {money(scenarios['Base']['fixed_opex_start'])}",
                    },
                    {
                        "label": "Year-1 cost from plan (Base)",
                        "value": money(hc_cost_base.sum()),
                        "sub": f"Fixed-opex driver year 1: {money(fixed_line_year)}",
                    },
                    {
                        "label": "Headcount plan status",
                        "value": "On" if use_hc_now and headcount_plan is not None else "Off",
                        "sub": active_text,
                        "tone": "accent" if use_hc_now and headcount_plan is not None else "",
                    },
                ]
            ),
            unsafe_allow_html=True,
        )
        role_rows: list[list[str]] = []
        for _, row in plan_display.iterrows():
            start = int(row["start_month"])
            role_cost = sum(
                int(row["count"])
                * float(row["monthly_salary"])
                * (1.0 + base_opex_growth) ** t
                for t in range(start - 1, fpa.N_MONTHS)
            )
            role_rows.append(
                [
                    html_lib.escape(str(row["role"])),
                    f"{start} ({month_short(fpa.MONTHS[start - 1])})",
                    money(row["monthly_salary"]),
                    f"{int(row['count'])}",
                    money(role_cost),
                ]
            )
        st.markdown(
            html_table(
                ["Role", "Start month", "Monthly salary", "Count", "Year-1 cost (Base growth)"],
                role_rows,
                numeric_cols=(2, 3, 4),
                table_class="compact",
            ),
            unsafe_allow_html=True,
        )

    with st.expander("Edit roles, hire months and salaries", expanded=False):
        for i, default in enumerate(fpa.DEFAULT_HEADCOUNT):
            e1, e2, e3, e4 = st.columns([2.1, 1.1, 1.5, 0.9], gap="small")
            with e1:
                st.text_input(
                    "Role",
                    value=hc_rows[i]["Role"],
                    key=f"hc_role_{i}",
                    placeholder=f"Role {i + 1}",
                )
            with e2:
                st.number_input(
                    "Start month",
                    min_value=1,
                    max_value=12,
                    value=int(hc_rows[i]["Start month"]),
                    step=1,
                    key=f"hc_month_{i}",
                    help="1 = January, 12 = December.",
                )
            with e3:
                st.number_input(
                    "Monthly salary ($)",
                    min_value=100.0,
                    max_value=100000.0,
                    value=float(hc_rows[i]["Monthly salary"]),
                    step=250.0,
                    key=f"hc_salary_{i}",
                    format="%.0f",
                )
            with e4:
                st.number_input(
                    "Count",
                    min_value=1,
                    max_value=50,
                    value=int(hc_rows[i]["Count"]),
                    step=1,
                    key=f"hc_count_{i}",
                )
        st.caption(
            "Each role costs count x monthly salary from its start month to month 12. "
            "Salaries grow from month 1 at each scenario's fixed-opex growth rate. The plan "
            "is validated before use; bad values show an error and the model falls back to "
            "the fixed-opex driver line."
        )

if not use_hc_now and not headcount_error:
    st.markdown(
        callout_html(
            "info",
            "The headcount plan is off, so the model uses the 'Fixed opex, month 1' driver "
            "times (1 + fixed opex growth) for each scenario. Turn the switch on to replace "
            "that line with the roles above.",
            "Headcount plan is off",
        ),
        unsafe_allow_html=True,
    )

# ---------------------------------------------------------------------------
# 09 Excel export
# ---------------------------------------------------------------------------

st.markdown(
    section_head_html(
        "09",
        "Excel export",
        "One workbook a manager can open with no Python: scenario summary, monthly P&L per "
        "scenario, drivers, sensitivity, variance, flagged variances, flexible budget, "
        "rolling forecast, Monte Carlo, break-even and headcount. Every cell holds a value, "
        "never a formula.",
    ),
    unsafe_allow_html=True,
)

with st.container(key="panel_export"):
    if plan_display is not None:
        hc_export = [
            {
                "role": str(r["role"]),
                "start_month": int(r["start_month"]),
                "monthly_salary": float(r["monthly_salary"]),
                "count": int(r["count"]),
            }
            for _, r in plan_display.iterrows()
        ]
    else:
        hc_export = [dict(r) for r in fpa.DEFAULT_HEADCOUNT]
    excel_error: str | None = None
    excel_bytes: bytes | None = None
    try:
        excel_bytes = fpa.build_excel(
            runs,
            summary,
            sens,
            var_table,
            flagged,
            rolling,
            n_eff,
            flexible=flex,
            flexible_annual=flex_annual,
            monte_carlo_result=mc_result,
            breakeven=be,
            headcount=hc_export,
            headcount_active=bool(use_hc_now and headcount_plan is not None),
            commentary=commentary,
            scenarios=scenarios,
            actuals_note=actual_note,
            period_label=period_label_text,
        )
    except ValueError as exc:
        excel_error = str(exc)
    if excel_error is not None:
        st.markdown(
            callout_html("danger", "<strong>Excel export could not be built.</strong> " + html_lib.escape(excel_error)),
            unsafe_allow_html=True,
        )
    else:
        sheet_pills = "".join(
            f'<span class="pill">{name}</span>'
            for name in (
                "Read me",
                "Scenario summary",
                "Worst / Base / Best monthly",
                "Drivers",
                "Sensitivity",
                "Variance",
                "Flagged variances",
                "Flexible budget",
                "Rolling forecast",
                "Monte Carlo",
                "Break-even",
                "Headcount",
            )
        )
        st.markdown(f'<div class="legend-row">{sheet_pills}</div>', unsafe_allow_html=True)
        st.download_button(
            "Download Excel model (.xlsx)",
            data=excel_bytes,
            file_name="fpa_forecast_model.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            key="dl_excel",
            type="primary",
            use_container_width=True,
        )
        st.caption(
            f"Matches the numbers on this page: {budget_scenario} budget, "
            f"{period_label_text} variance, {n_eff} closed months in the rolling forecast, "
            f"Monte Carlo seed {mc_result.seed if mc_result is not None else 'n/a'}. "
            + actual_note
        )

# ---------------------------------------------------------------------------
# 10 Watch-outs
# ---------------------------------------------------------------------------

st.markdown(
    section_head_html(
        "10",
        "Watch-outs: what the flags do not tell you",
        "Read this before acting on a flag. It covers what the exception flags miss, how a "
        "flexible budget changes the answer, and the limits of the model.",
    ),
    unsafe_allow_html=True,
)

WATCH_GROUPS = [
    (
        "What the exception flags do not tell you",
        [
            "<strong>They show size, not cause.</strong> A COGS flag can come from volume, mix, supplier price, waste or booking timing.",
            "<strong>The 5% rule is a filter, not a judgement.</strong> A 4% miss on a large line can cost more than a 6% miss on a small line; read the dollar variance too.",
            "<strong>Higher sales bring higher variable costs.</strong> Some COGS flags are revenue noise, not waste; the flexible budget separates these.",
            "<strong>Timing can fake a flag.</strong> A bill booked a month early can reverse next month; flags ignore accruals and one-offs.",
            "<strong>Tax flags follow profit.</strong> They are not an independent operating problem.",
            "<strong>Budgets can be stale or padded.</strong> A miss against a soft budget can hide a real problem.",
            "<strong>Flags do not show cash.</strong> Receivables, payables, capex, churn and customer cohorts are outside this model.",
            "<strong>Zero budget means no percentage.</strong> Variance % is n/a when the budget is zero and is never flagged.",
            "<strong>Sample actuals are invented.</strong> Replace them with real data before you claim a variance.",
        ],
    ),
    (
        "How a flexible budget changes the answer",
        [
            "A flexible budget restates budgeted COGS and variable opex at actual revenue before it judges the cost.",
            "The total cost variance splits into <strong>volume</strong> (actual revenue differs from budget) and <strong>efficiency</strong> (cost per revenue dollar differs from plan).",
            "<strong>Only the efficiency part is a true overspend.</strong> In the sample, COGS is over budget, but almost none of it is volume: the gap is efficiency.",
            "The volume part is expected when sales differ from plan; flagging it as waste sends managers to the wrong problem.",
            "Opex efficiency also includes fixed spending, because actuals give total opex only, not its fixed and variable split.",
        ],
    ),
    (
        "Model limits",
        [
            "Tax is charged only on positive EBIT. Losses get no tax refund and no loss carry-forward.",
            "A price rise does not change churn here. Real price rises often lose customers.",
            "Churn is one constant rate. Real churn depends on cohort age and plan.",
            "Drivers are deterministic except in the Monte Carlo, which uses independent normal draws.",
            "Headcount salaries grow at the scenario's fixed-opex growth rate; there are no one-off bonuses or benefits.",
            "This is a profit forecast, not a cash flow or balance sheet forecast.",
            "All default drivers are sample assumptions, not a real company or a benchmark.",
        ],
    ),
]
watch_cards = []
for title, items in WATCH_GROUPS:
    lis = "".join(f"<li>{item}</li>" for item in items)
    watch_cards.append(f'<div class="watch-card"><h3>{title}</h3><ul>{lis}</ul></div>')
st.markdown(f'<div class="watch-grid">{"".join(watch_cards)}</div>', unsafe_allow_html=True)

st.markdown(
    '<div class="footer-note"><strong>Educational, not investment advice.</strong> '
    "Sample assumptions are illustrative and not a real company. Built from "
    "&quot;3 Finance Projects for Your Resume: Complete Build Guide&quot;, Project 3. "
    "Pure engine in <code>fpa.py</code>; tests in <code>tests/test_fpa.py</code>; run "
    "<code>streamlit run app.py</code>.</div>",
    unsafe_allow_html=True,
)



