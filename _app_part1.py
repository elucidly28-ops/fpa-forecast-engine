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
import stock as stock_engine
from ui_charts import (
    breakeven_figure,
    callout_html,
    chip,
    html_table,
    mc_figure,
    metric_grid,
    money,
    money_compact,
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
from ui_theme import theme_css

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
    ("arpu", "ARPU ($ per customer per month)", 10.0, 1000.0, 1.0, "$%.0f", 1.0,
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


def _stock_pick_quick(ticker: str) -> None:
    st.session_state["stock_query"] = ticker
    st.session_state.pop("stock_pick", None)
    st.session_state["_stock_auto_pick"] = True


def _apply_preset() -> None:
    """Copy a business-type preset into every scenario slider."""
    _name = str(st.session_state.get("preset_choice", "subscription"))
    try:
        _scen = fpa.preset_scenarios(_name)
    except ValueError:
        return
    for _sname, _drv in _scen.items():
        for _k, _v in _drv.items():
            st.session_state[f"drv_{_sname}_{_k}"] = float(_v) * SLIDER_BY_KEY[_k][6]


def _make_share_link() -> None:
    """Put the current inputs into the URL query text (?s=...)."""
    try:
        _scen = {name: scenario_from_state(name) for name in fpa.SCENARIO_ORDER}
        _payload = {
            "scenarios": _scen,
            "season_text": str(st.session_state.get("season_text", DEFAULT_SEASON_TEXT)),
            "n_actual": int(st.session_state.get("n_actual", 4)),
            "budget_scenario": str(st.session_state.get("budget_scenario", "Base")),
        }
        _picked = str(st.session_state.get("stock_pick") or "").strip()
        if _picked:
            _payload["ticker"] = _picked.split(" · ")[0].strip().upper()
        st.query_params["s"] = fpa.encode_state(_payload)
        st.session_state["_share_ready"] = True
    except Exception:
        st.session_state["_share_ready"] = False


@st.cache_data(show_spinner=False, max_entries=64, ttl=3600)
def cached_stock_analysis(ticker: str, heavy: bool = False):
    return stock_engine.analyse_ticker(ticker, heavy=heavy)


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
# Share link: apply inputs from ?s=... once per token, before widgets are drawn
# ---------------------------------------------------------------------------

try:
    _shared_token = st.query_params.get("s")
except Exception:
    _shared_token = None
if isinstance(_shared_token, list):
    _shared_token = _shared_token[0] if _shared_token else None
if _shared_token and st.session_state.get("_share_applied") != _shared_token:
    try:
        _shared = fpa.decode_state(str(_shared_token))
        _shared_scen = _shared.get("scenarios") or {}
        for _sname, _drv in _shared_scen.items():
            if _sname not in fpa.SCENARIO_ORDER or not isinstance(_drv, dict):
                continue
            for _k in fpa.DRIVER_KEYS:
                if _k in _drv:
                    st.session_state[f"drv_{_sname}_{_k}"] = float(_drv[_k]) * SLIDER_BY_KEY[_k][6]
        if isinstance(_shared.get("season_text"), str):
            st.session_state["season_text"] = _shared["season_text"]
        try:
            st.session_state["n_actual"] = min(11, max(1, int(_shared.get("n_actual", 4))))
        except (TypeError, ValueError):
            pass
        if _shared.get("budget_scenario") in fpa.SCENARIO_ORDER:
            st.session_state["budget_scenario"] = _shared["budget_scenario"]
        if isinstance(_shared.get("ticker"), str) and _shared["ticker"].strip():
            st.session_state["stock_query"] = _shared["ticker"].strip().upper()
            st.session_state.pop("stock_pick", None)
            st.session_state["_stock_auto_pick"] = True
        st.session_state["_share_applied"] = _shared_token
    except Exception:
        pass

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
    st.markdown('<div class="side-label">Share this view</div>', unsafe_allow_html=True)
    st.button(
        "Put share link in address bar",
        on_click=_make_share_link,
        key="share_link_btn",
        use_container_width=True,
    )
    if st.session_state.get("_share_ready"):
        st.caption(
            "The drivers, seasonality and closed months are now in the address bar as "
            "?s=... . Copy the full URL to share it."
        )
    else:
        st.caption(
            "Puts the drivers, seasonality and closed months into the URL as ?s=... . "
            "Nothing leaves this page."
        )
    st.markdown('<div class="side-label">About</div>', unsafe_allow_html=True)
    st.caption(
        "Project 3 from the 3 Finance Projects guide. Educational, not investment advice. "
        "Default drivers are sample assumptions, not a real company."
    )

st.html(theme_css(dark, motion))

# ---------------------------------------------------------------------------
# App header (must come before the company picker so the page has context)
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
    '<span class="pill">Sample or real company drivers</span>'
    '<span class="pill">12-month plan</span>'
    '<span class="pill">Pure Python engine · offline pytest suite</span>'
    '<span class="pill">Educational, not investment advice</span>'
    "</div></div>",
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# Top: company to forecast (Stock edition picker moved here)
# ---------------------------------------------------------------------------

st.markdown(
    section_head_html(
        "00",
        "Company to forecast",
        "Pick a real US-listed company at the top. Its reported financials then drive "
        "every forecast view below. Leave it empty to keep the synthetic sample drivers.",
    ),
    unsafe_allow_html=True,
)

with st.container(key="panel_stock_search_top"):
    stock_query = st.text_input(
        "Search a company by ticker or name",
        key="stock_query",
        placeholder="e.g. AAPL, Microsoft, BRK.B",
        help="Type a ticker (dots become dashes: BRK.B finds BRK-B) or part of a company name, then pick from the list.",
    )
    quick_cols = st.columns(4, gap="small")
    for _i, (_qt, _ql) in enumerate(
        [("AAPL", "Try Apple"), ("MSFT", "Try Microsoft"), ("JPM", "Try a bank"), ("O", "Try a REIT")]
    ):
        with quick_cols[_i]:
            st.button(
                _ql,
                key=f"stock_quick_{_qt}",
                on_click=_stock_pick_quick,
                args=(_qt,),
                use_container_width=True,
            )
    _stock_matches = (
        stock_engine.search_companies(stock_query, limit=50)
        if str(stock_query or "").strip()
        else stock_engine.load_companies().head(0)
    )
    _stock_picked = None
    _stock_auto = bool(st.session_state.pop("_stock_auto_pick", False))
    if str(stock_query or "").strip() and _stock_matches.empty:
        st.markdown(
            callout_html(
                "warning",
                "No company in the database matches <strong>"
                + html_lib.escape(str(stock_query))
                + "</strong>. Try a ticker such as AAPL or part of a company name.",
                "No match",
            ),
            unsafe_allow_html=True,
        )
    elif not _stock_matches.empty:
        _stock_options = [
            f"{row['ticker']} · {row['name']} · {stock_engine.lists_label(row['sources'])}"
            for _, row in _stock_matches.iterrows()
        ]
        _stock_picked = st.selectbox(
            "Pick a company",
            _stock_options,
            key="stock_pick",
            index=0 if _stock_auto and _stock_options else None,
            placeholder="Pick a company from the matches",
            help=f"{len(stock_engine.load_companies()):,} companies from the S&P 500, Russell 2000 and NASDAQ lists.",
        )
    else:
        st.markdown(
            '<div class="note">Type a ticker or company name above, or press a quick pick. '
            f"The database holds {len(stock_engine.load_companies()):,} US-listed companies "
            "(S&P 500, Russell 2000, NASDAQ).</div>",
            unsafe_allow_html=True,
        )

_stock_result = None
if _stock_picked:
    _stock_ticker = str(_stock_picked).split(" · ")[0].strip()
    try:
        with st.spinner(f"Loading real financials for {_stock_ticker} from Yahoo Finance..."):
            _stock_heavy = bool(st.session_state.get(f"stock_heavy_{_stock_ticker}", False))
            _stock_result = cached_stock_analysis(_stock_ticker, heavy=_stock_heavy)
    except Exception as _stock_exc:
        st.markdown(
            callout_html(
                "danger",
                "<strong>Yahoo Finance could not be reached for "
                + html_lib.escape(_stock_ticker)
                + ".</strong> "
                + html_lib.escape(str(_stock_exc))
                + ". Try again or pick another company.",
            ),
            unsafe_allow_html=True,
        )
        _stock_result = None

stock_mode = bool(_stock_result is not None and _stock_result.status == "ok")
if stock_mode:
    st.markdown(
        callout_html(
            "ok",
            f"<strong>Mode: Real stock: {html_lib.escape(_stock_result.ticker)}</strong>. "
            "Reported financials drive every forecast view below. Driver controls do not "
            "apply to a real company and are hidden below.",
            "Active mode",
        ),
        unsafe_allow_html=True,
    )
else:
    st.markdown(
        callout_html(
            "info",
            "<strong>Mode: Sample drivers.</strong> No company picked (or company not "
            "forecastable). The synthetic sample driver model below is active.",
            "Active mode",
        ),
        unsafe_allow_html=True,
    )
    if _stock_result is not None and _stock_result.status != "ok":
        st.markdown(
            callout_html(
                "warning",
                html_lib.escape(_stock_result.message),
                "Clear message: this company is not forecast by the stock model",
            ),
            unsafe_allow_html=True,
        )

# ---------------------------------------------------------------------------
# Build current inputs from state
# ---------------------------------------------------------------------------

if stock_mode:
    scenarios = _stock_result.model.scenarios
    season_weights = list(stock_engine.FLAT_SEASONALITY)
    season_error = None
    use_headcount = False
    headcount_plan = None
    headcount_error = None
else:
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

if stock_mode:
    scenarios = _stock_result.model.scenarios
    season_weights = list(stock_engine.FLAT_SEASONALITY)
    season_error = None
    use_headcount = False
    headcount_plan = None
    headcount_error = None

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
_TORNADO_LABELS = stock_engine.tornado_labels() if stock_mode else TORNADO_LABELS
top_lever_label = _TORNADO_LABELS.get(top_lever_key, top_lever_key)
top_up = float(sens.iloc[0, 1])
top_down = float(sens.iloc[0, 0])
top_swing = max(abs(top_up), abs(top_down))
be_month_text = month_label(be["month"]) if be["month"] is not None else "Never in 12 mo"
base_exit = float(base_summary["Exit customers"])
base_start = float(scenarios["Base"]["start_customers"])
exit_change = base_exit / base_start - 1.0 if base_start else float("nan")

# ---------------------------------------------------------------------------
# Header and hero metrics
# ---------------------------------------------------------------------------

if stock_mode:
    _revenue_sub = f"{_stock_result.ticker} reported financials, 12-month projection"
    _customer_label = "Revenue level · Base"
    _customer_value = money_compact(base_exit)
    _customer_sub = "Revenue units (ARPU = $1 by model convention), not a customer count"
    _top_lever_sub = f"±10% moves projected annual EBIT by {money_compact(top_swing)}"
else:
    _revenue_sub = "Base scenario · sample assumptions"
    _customer_label = "Exit customers · Base"
    _customer_value = f"{base_exit:,.1f}"
    _customer_sub = f"{exit_change:+.1%} vs {base_start:,.0f} starting customers"
    _top_lever_sub = f"±10% moves annual EBIT by {money(top_swing)}"

st.markdown(
    metric_grid(
        [
            {
                "label": "Base revenue · 12 months",
                "value": money_compact(base_summary["Revenue"]),
                "sub": _revenue_sub,
                "title": money(base_summary["Revenue"]),
            },
            {
                "label": "Base EBIT · 12 months",
                "value": money_compact(base_summary["EBIT"]),
                "sub": f"{pct(base_summary['EBIT margin'])} EBIT margin",
                "tone": "pos" if base_summary["EBIT"] >= 0 else "neg",
                "title": money(base_summary["EBIT"]),
            },
            {
                "label": "Base net income",
                "value": money_compact(base_summary["Net income"]),
                "sub": f"{pct(base_summary['Net income'] / base_summary['Revenue'])} net margin",
                "title": money(base_summary["Net income"]),
            },
            {
                "label": _customer_label,
                "value": _customer_value,
                "sub": _customer_sub,
                "title": f"{base_exit:,.0f}",
            },
            {
                "label": "First EBIT-positive month",
                "value": be_month_text,
                "sub": "Base scenario, monthly EBIT above zero",
            },
            {
                "label": "Top profit lever",
                "value": top_lever_label,
                "sub": _top_lever_sub,
                "tone": "accent",
                "wrap": True,
            },
        ]
    ),
    unsafe_allow_html=True,
)

LIVE_CHART_TITLE = "Monthly revenue by scenario"

# ---------------------------------------------------------------------------
# 01 Drivers and live scenario chart
# ---------------------------------------------------------------------------

if stock_mode:
    _section01_desc = (
        "The model runs on the company's reported financials. Nothing here is editable; "
        "the three scenarios come from reported revenue, costs and growth."
    )
else:
    _section01_desc = (
        "Edit the drivers for Worst, Base and Best. Every slider re-runs all three scenarios "
        "and the live revenue chart. Driver definitions and formulas are in the README."
    )
if stock_mode:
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
)
if stock_mode:
    _chart_caption = (
        "Live chart: Base is highlighted. Reported financials drive every value; nothing "
        "here is editable."
    )
else:
    _chart_caption = None
if stock_mode:
    with st.container(key="panel_drivers_inputs"):
        st.markdown(
            '<div class="note">Driver controls do not apply to a real company: '
            'the stock model uses reported financials. Clear the company above to '
            'return to the sample driver controls.</div>',
            unsafe_allow_html=True,
        )
        selected = "Base"
    with st.container(key="panel_live_chart"):
        st.markdown(
            '<div class="subhead" style="margin-top:0">' + LIVE_CHART_TITLE + '</div>',
            unsafe_allow_html=True,
        )
        fig_live = scenario_revenue_figure(runs, selected, dark)
        fig_live.render()
        st.caption(_chart_caption)
        warnings_html = []
        for name in fpa.SCENARIO_ORDER:
            ws = fpa.driver_warnings(scenarios[name])
            if ws:
                warnings_html.append(
                    f"<strong>{name}:</strong> " + " ".join(html_lib.escape(w) for w in ws)
                )
        if warnings_html:
            st.markdown(
                callout_html("warn", "<br>".join(warnings_html), "Model watch-outs"),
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
else:
    left, right = st.columns([1.02, 1.15], gap="medium")
    with left:
        with st.container(key="panel_drivers_inputs"):
            _preset_names = list(fpa.DRIVER_PRESETS)
            _preset_labels = {k: fpa.DRIVER_PRESETS[k]["label"] for k in _preset_names}
            _preset_choice = st.selectbox(
                "Business type preset",
                _preset_names,
                index=0,
                format_func=lambda k: _preset_labels[k],
                key="preset_choice",
                help="A ready-made driver set for a business type. Apply it, then edit the sliders freely.",
            )
            st.caption(fpa.DRIVER_PRESETS[_preset_choice]["description"])
            st.button(
                "Apply preset to all scenarios",
                on_click=_apply_preset,
                key="apply_preset",
                use_container_width=True,
            )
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
                '<div class="subhead" style="margin-top:0">' + LIVE_CHART_TITLE + '</div>',
                unsafe_allow_html=True,
            )
            fig_live = scenario_revenue_figure(runs, selected, dark)
            fig_live.render()
            if _chart_caption is not None:
                st.caption(_chart_caption)
            else:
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
if stock_mode:
    st.caption(
        "Switches which scenario's 12-month P&L and table are shown below. "
        "Base is the reported-financials case."
    )
pnl_frame = runs[pnl_choice]
with st.container(key="panel_pnl_chart"):
    fig_pnl = pnl_figure(pnl_frame, dark, pnl_choice)
    fig_pnl.render()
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
_pnl_customer_header = "Revenue units" if stock_mode else "Customers"
st.markdown(
    html_table(
        ["Month", _pnl_customer_header, "Revenue", "COGS", "Gross profit", "Opex", "EBIT", "Tax", "Net income"],
        pnl_rows,
        numeric_cols=range(1, 9),
        row_classes=[""] * len(pnl_frame) + ["total"],
    ),
    unsafe_allow_html=True,
)
drv_disp = scenarios[pnl_choice]
if stock_mode:
    _pnl_basis = f"{pnl_choice} scenario · real stock · dollars. Revenue units (ARPU = $1 by model convention), not a customer count."
else:
    _pnl_basis = f"{pnl_choice} scenario · sample assumptions · dollars."
st.markdown(
    f'<div class="note">{_pnl_basis} Opex = fixed '
    "opex + variable opex. Tax = max(EBIT, 0) × "
    f"{pct(drv_disp['tax_rate'], 0)}. Price rise of {pct(drv_disp['price_rise'], 1)} "
    f"lands in month {int(round(drv_disp['price_rise_month']))}. 'Total / exit' shows the "
    "12-month sum for money lines and the December count for the first column.</div>",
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
    fig_summary.render()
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
        fig_tornado = tornado_figure(sens, _TORNADO_LABELS, dark)
        fig_tornado.render()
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
                    f"<strong>{_TORNADO_LABELS.get(driver, driver)}</strong>",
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
                    "the rest. Choose 1 to 11: 0 means nothing has closed and 12 means "
                    "the year is complete, and neither leaves a budget month to roll."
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
        "value": money_compact(big_val),
        "title": signed_money(big_val),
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
        "value": money_compact(fc["Efficiency variance"]),
        "title": money(fc["Efficiency variance"]),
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
                "value": money_compact(rolling["Revenue"].sum()),
                "title": money(rolling["Revenue"].sum()),
                "sub": f"Budget {money(budget_sel_pnl['Revenue'].sum())} · {signed_money(rolling_rev_delta)} · {n_eff} closed months",
            },
            {
                "label": "Rolling annual EBIT",
                "value": money_compact(rolling["EBIT"].sum()),
                "title": money(rolling["EBIT"].sum()),
                "sub": f"Budget {money(budget_sel_pnl['EBIT'].sum())} · {signed_money(rolling_ebit_delta)} · {budget_scenario} budget",
                "tone": "pos" if rolling["EBIT"].sum() >= 0 else "neg",
            },
        ]
    ),
    unsafe_allow_html=True,
)

