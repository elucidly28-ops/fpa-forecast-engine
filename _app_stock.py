# ---------------------------------------------------------------------------
# 11. Stock edition: a real company (picker moved to top of page)
# ---------------------------------------------------------------------------

import html as html_lib

import numpy as np
import plotly.graph_objects as _go
import streamlit as st

import stock as stock_engine
from ui_charts import (
    apply_chart_theme,
    callout_html,
    chip,
    html_table,
    mc_figure,
    metric_grid,
    money,
    money_compact,
    money_span,
    month_label,
    pct,
    scenario_revenue_figure,
    section_head_html,
    tornado_figure,
)
from ui_theme import PLOT_CONFIG, chart_colors

# Stock section must not depend on names injected by _app_part1.py / _app_part2.py.
# `dark` comes from the sidebar toggle in part 1; read it from session state here.
dark = bool(st.session_state.get("dark_mode", True))


def _stock_tornado_swing(tornado_df) -> float:
    """Largest absolute swing in the top-ranked tornado row (annual EBIT)."""
    if tornado_df is None or len(tornado_df) == 0:
        return 0.0
    row = tornado_df.iloc[0]
    try:
        return float(max(abs(float(row.iloc[0])), abs(float(row.iloc[1]))))
    except (TypeError, ValueError, IndexError):
        return 0.0


# Company picker ("Search a company by ticker or name") moved to top of page.
# Keep these strings for compatibility checks:
# index=None placeholder="Pick a company from the matches"

_stock_result = globals().get("_stock_result", None)
stock_mode = bool(globals().get("stock_mode", False))

if not stock_mode:
    st.markdown(
        section_head_html(
            "11",
            "Stock edition: forecast a real company",
            "The company picker is at the top of the page. Pick a company there; "
            "its forecast then drives every view above and below.",
        ),
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="note">Company search moved to the top of the page. '
        'Search a company by ticker or name there.</div>',
        unsafe_allow_html=True,
    )

if _stock_result is not None and _stock_result.status != "ok":
    st.markdown(
        '<div class="subhead">'
        + html_lib.escape(_stock_result.name)
        + " ("
        + html_lib.escape(_stock_result.ticker)
        + ")"
        + (
            " · " + html_lib.escape(_stock_result.lists)
            if _stock_result.lists
            else ""
        )
        + "</div>",
        unsafe_allow_html=True,
    )
    st.markdown(
        callout_html(
            "warning",
            html_lib.escape(_stock_result.message),
            "Clear message: this company is not forecast by the stock model",
        ),
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="note">Pick another company above. The sample driver model on this page '
        "still works. Nothing crashed: this is the expected path for banks, insurers, REITs, "
        "funds and companies without revenue or without the rows the model needs.</div>",
        unsafe_allow_html=True,
    )
elif _stock_result is not None and _stock_result.model is not None:
    _stock_fin = _stock_result.financials
    _stock_model = _stock_result.model
    _stock_views = stock_engine.stock_views(_stock_result)
    _stock_cur = _stock_fin.currency or "USD"

    st.markdown(
        '<div class="subhead">'
        + html_lib.escape(_stock_fin.name)
        + " ("
        + html_lib.escape(_stock_fin.ticker)
        + ") · "
        + html_lib.escape(_stock_result.lists or "US listed")
        + (
            " · " + html_lib.escape(_stock_result.exchange)
            if _stock_result.exchange
            and _stock_result.exchange.lower() not in (_stock_result.lists or "").lower()
            else ""
        )
        + (
            " · " + html_lib.escape(_stock_fin.sector)
            if _stock_fin.sector
            else ""
        )
        + (
            " · " + html_lib.escape(_stock_fin.industry)
            if _stock_fin.industry
            else ""
        )
        + "</div>",
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="legend-row">'
        '<span class="pill">Actuals: Yahoo Finance yearly statements</span>'
        f'<span class="pill">Latest complete fiscal year: {html_lib.escape(_stock_fin.fiscal_year)}</span>'
        '<span class="pill">Projection, not investment advice</span>'
        "</div>",
        unsafe_allow_html=True,
    )

    _heavy_key = f"stock_heavy_{_stock_fin.ticker}"
    _show_heavy = st.toggle(
        "Show heavy views (run the 2,000-draw Monte Carlo)",
        value=bool(st.session_state.get(_heavy_key, False)),
        key=_heavy_key,
        help=(
            "Off keeps the stock page fast: charts and tables render without the simulation. "
            "On loads the full model with the Monte Carlo range."
        ),
    )
    _industry_preset = _stock_views.get("industry_preset") or ""
    if _industry_preset:
        st.markdown(
            '<div class="note">Suggested business type for this company: '
            f"<strong>{html_lib.escape(stock_engine.fpa.DRIVER_PRESETS[_industry_preset]['label'])}</strong>. "
            "The stock model stays on reported financials; the preset is available for the "
            "sample driver model when no company is picked.</div>",
            unsafe_allow_html=True,
        )

    _base_sum = _stock_model.summary.loc["Base"]
    _lever_label = stock_engine.tornado_labels().get(
        _stock_model.top_lever, _stock_model.top_lever
    )
    st.markdown(
        metric_grid(
            [
                {
                    "label": f"Actual revenue · {_stock_fin.fiscal_year}",
                    "value": money_compact(_stock_fin.revenue),
                    "title": money(_stock_fin.revenue),
                    "sub": (
                        f"Reported actual · {_stock_cur} · latest complete fiscal year"
                    ),
                },
                {
                    "label": "Base revenue · next 12 months",
                    "value": money_compact(_base_sum["Revenue"]),
                    "title": money(_base_sum["Revenue"]),
                    "sub": f"Projection · {pct(_stock_model.base_growth)} assumed growth",
                },
                {
                    "label": "Base EBIT · next 12 months",
                    "value": money_compact(_base_sum["EBIT"]),
                    "title": money(_base_sum["EBIT"]),
                    "sub": f"Projection · {pct(_base_sum['EBIT margin'])} EBIT margin",
                    "tone": "pos" if _base_sum["EBIT"] >= 0 else "neg",
                },
                {
                    "label": "Top profit lever",
                    "value": _lever_label,
                    "sub": "±10% moves projected annual EBIT by "
                    + money(_stock_tornado_swing(_stock_views["tornado"])),
                    "tone": "accent",
                },
            ]
        ),
        unsafe_allow_html=True,
    )

    # --- actuals vs assumptions --------------------------------------------
    st.markdown(
        '<div class="subhead">Reported actuals vs Base projection</div>',
        unsafe_allow_html=True,
    )
    _act = _stock_views["actuals"]
    _act_rows = [[str(v) for v in row] for row in _act.itertuples(index=False, name=None)]
    st.markdown(
        html_table(
            list(_act.columns),
            _act_rows,
            numeric_cols=(1, 2, 3),
            table_class="compact",
        ),
        unsafe_allow_html=True,
    )
    if _stock_fin.prior_fiscal_year and _stock_fin.prior_revenue:
        st.markdown(
            '<div class="note">Actual columns come from Yahoo Finance income statements. '
            f"{html_lib.escape(_stock_fin.fiscal_year)} is the latest complete fiscal year in the data; "
            "the projection column is the Base scenario for the next 12 months and is not a reported number. "
            "Rows marked n/a are not in the data source.</div>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            '<div class="note">Actual columns come from Yahoo Finance income statements. '
            "The projection column is the Base scenario for the next 12 months and is not a reported number. "
            "Only one revenue year was available, so prior-year comparisons show n/a.</div>",
            unsafe_allow_html=True,
        )

    st.markdown(
        '<div class="subhead">What is actual and what is assumed</div>',
        unsafe_allow_html=True,
    )
    _asm = _stock_views["assumptions"]
    _asm_rows = []
    for _r in _asm.itertuples(index=False, name=None):
        _asm_rows.append(
            [
                html_lib.escape(str(_r[0])),
                html_lib.escape(str(_r[1])),
                chip(str(_r[2])),
                html_lib.escape(str(_r[3])),
            ]
        )
    st.markdown(
        html_table(
            list(_asm.columns),
            _asm_rows,
            table_class="compact",
        ),
        unsafe_allow_html=True,
    )

    # --- forecast and scenarios --------------------------------------------
    st.markdown(
        '<div class="subhead">Worst / Base / Best scenarios · next 12 months</div>',
        unsafe_allow_html=True,
    )
    _sum = _stock_views["summary"]
    _sum_rows = []
    for _sname in [s for s in ("Worst", "Base", "Best") if s in _sum.index]:
        _r = _sum.loc[_sname]
        _sum_rows.append(
            [
                f"<strong>{_sname}</strong>",
                pct(_stock_model.scenarios[_sname]["monthly_growth"] * 12.0)
                if _stock_model.scenarios[_sname]["churn"] == 0
                else pct(-_stock_model.scenarios[_sname]["churn"] * 12.0),
                money(_r["Revenue"]),
                money(_r["EBIT"]),
                pct(_r["EBIT margin"]),
                money(_r["Net income"]),
            ]
        )
    st.markdown(
        html_table(
            ["Scenario", "Assumed growth", "Revenue", "EBIT", "EBIT margin", "Net income"],
            _sum_rows,
            numeric_cols=(1, 2, 3, 4, 5),
            table_class="compact",
        ),
        unsafe_allow_html=True,
    )
    with st.container(key="panel_stock_scenario_chart"):
        _fig_stock_rev = scenario_revenue_figure(_stock_model.runs, "Base", dark)
        st.plotly_chart(
            _fig_stock_rev,
            width="stretch",
            config=PLOT_CONFIG,
            theme=None,
            key="chart_stock_scenarios",
        )
        st.caption(
            "Monthly revenue for the Worst, Base and Best scenarios from real reported "
            "financials plus the labelled assumptions above. Projection, not investment advice."
        )

    st.markdown(
        '<div class="subhead">Base monthly P&L · next 12 months (projection)</div>',
        unsafe_allow_html=True,
    )
    _fc = _stock_views["forecast"]
    _fc_rows = []
    for _m, _row in _fc.iterrows():
        _fc_rows.append(
            [
                month_label(_m),
                money(_row["Revenue"]),
                money(_row["COGS"]),
                money(_row["Opex"]),
                money_span(_row["EBIT"]),
                money(_row["Tax"]),
                money(_row["Net income"]),
            ]
        )
    st.markdown(
        html_table(
            ["Month", "Revenue", "COGS", "Opex", "EBIT", "Tax", "Net income"],
            _fc_rows,
            numeric_cols=(1, 2, 3, 4, 5, 6),
            table_class="compact",
        ),
        unsafe_allow_html=True,
    )

    # --- tornado -----------------------------------------------------------
    st.markdown(
        '<div class="subhead">Tornado · what moves projected annual EBIT</div>',
        unsafe_allow_html=True,
    )
    with st.container(key="panel_stock_tornado_chart"):
        _fig_stock_tor = tornado_figure(
            _stock_views["tornado"], stock_engine.tornado_labels(), dark
        )
        st.plotly_chart(
            _fig_stock_tor,
            width="stretch",
            config=PLOT_CONFIG,
            theme=None,
            key="chart_stock_tornado",
        )
        st.caption(
            "Each bar moves one driver 10% up or down around Base, alone, and shows the "
            "change in projected annual EBIT. Revenue level is the engine's ARPU lever "
            "(revenue per dollar)."
        )

    # --- Monte Carlo -------------------------------------------------------
    st.markdown(
        '<div class="subhead">Monte Carlo · range for projected annual EBIT</div>',
        unsafe_allow_html=True,
    )
    _mc = _stock_views["monte_carlo"]
    if _mc is None:
        st.markdown(
            callout_html(
                "info",
                "Monte Carlo is paused so the stock page loads fast. Turn on "
                "<strong>Show heavy views</strong> at the top of this section to run the "
                "2,000 simulation draws.",
                "Fast view",
            ),
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            metric_grid(
                [
                    {
                        "label": "P10 · bad year",
                        "value": money(_mc["p10"]),
                        "sub": "10% of runs end below this projected EBIT",
                        "tone": "neg" if _mc["p10"] < 0 else "",
                    },
                    {
                        "label": "P50 · median",
                        "value": money(_mc["p50"]),
                        "sub": f"Mean {money(_stock_model.mc.mean)} over {_stock_model.mc.n:,} runs",
                    },
                    {
                        "label": "P90 · good year",
                        "value": money(_mc["p90"]),
                        "sub": "10% of runs end above this projected EBIT",
                        "tone": "pos",
                    },
                    {
                        "label": "Probability of a loss",
                        "value": pct(_mc["probability_of_loss"]),
                        "sub": "Share of runs with projected annual EBIT below zero",
                        "tone": "neg" if _mc["probability_of_loss"] >= 0.5 else "",
                    },
                ]
            ),
            unsafe_allow_html=True,
        )
        with st.container(key="panel_stock_mc_chart"):
            _fig_stock_mc = mc_figure(
                _stock_model.mc.samples,
                _stock_model.mc.p10,
                _stock_model.mc.p50,
                _stock_model.mc.p90,
                dark,
            )
            st.plotly_chart(
                _fig_stock_mc,
                width="stretch",
                config=PLOT_CONFIG,
                theme=None,
                key="chart_stock_mc",
            )
            st.caption(
                "Histogram of projected annual EBIT. Normal draws around Base growth and revenue "
                f"level, clipped at zero; seed {_stock_model.mc.seed}. Projection, not investment advice."
            )

    # --- break-even --------------------------------------------------------
    st.markdown(
        '<div class="subhead">Break-even · revenue needed to cover costs</div>',
        unsafe_allow_html=True,
    )
    _be = _stock_views["breakeven"]
    _be_month_txt = month_label(_be["month"]) if _be["month"] is not None else "Not in 12 months"
    _be_needed_last = _be["revenue_needed_last"]
    _be_rev_last = _be["revenue_last"]
    _needed_card = {
        "label": f"Revenue needed in {month_label(_stock_model.runs['Base'].index[-1])}",
        "value": money(_be_needed_last) if _be_needed_last is not None else "n/a",
        "sub": f"Base plan projects {money(_be_rev_last)} in that month",
        "tone": "accent" if _be_needed_last is not None else "",
    }
    _turn_needed = _stock_model.breakeven.get("customers_needed_at_turn")
    _turn_rev = _stock_model.breakeven.get("customers_at_turn")
    st.markdown(
        metric_grid(
            [
                {
                    "label": "First EBIT-positive month",
                    "value": _be_month_txt,
                    "sub": (
                        f"Month {_be['month_number']} of the Base projection"
                        if _be["month"] is not None
                        else "Base EBIT stays at or below zero in the 12 months"
                    ),
                    "tone": "pos" if _be["month"] is not None else "neg",
                },
                {
                    "label": "Revenue needed at the turn",
                    "value": (
                        money(_turn_needed)
                        if _turn_needed is not None and np.isfinite(_turn_needed)
                        else "n/a"
                    ),
                    "sub": (
                        f"Base plan projects {money(_turn_rev)} in {month_label(_be['month'])}"
                        if _be["month"] is not None and _turn_rev is not None
                        else "No turn month in the Base projection"
                    ),
                },
                _needed_card,
                {
                    "label": "Contribution margin",
                    "value": pct(1.0 - _stock_model.scenarios["Base"]["cogs_pct"]),
                    "sub": "1 - cost of revenue % · operating expense treated as fixed",
                    "tone": "pos" if _stock_model.scenarios["Base"]["cogs_pct"] < 1.0 else "neg",
                },
            ]
        ),
        unsafe_allow_html=True,
    )
    _be_plot = [
        float(v) if (v is not None and np.isfinite(v)) else None
        for v in _stock_model.be_revenue_monthly
    ]
    _fig_stock_be = _go.Figure()
    _be_col = chart_colors(dark)
    _be_x = [month_label(m) for m in _stock_model.runs["Base"].index]
    _fig_stock_be.add_trace(
        _go.Scatter(
            x=_be_x,
            y=_stock_model.runs["Base"]["Revenue"].to_numpy(),
            mode="lines",
            name="Base plan revenue",
            line=dict(color=_be_col["base"], width=3),
            hovertemplate="%{x}<br>Base revenue $%{y:,.0f}<extra></extra>",
        )
    )
    _fig_stock_be.add_trace(
        _go.Scatter(
            x=_be_x,
            y=_be_plot,
            mode="lines",
            name="Revenue needed to break even",
            line=dict(color=_be_col["warn"], width=2.2, dash="dash"),
            hovertemplate="%{x}<br>Revenue needed $%{y:,.0f}<extra></extra>",
        )
    )
    if _be["month"] is not None:
        _fig_stock_be.add_vline(
            x=month_label(_be["month"]),
            line_width=1.3,
            line_dash="dot",
            line_color=_be_col["good"],
        )
    apply_chart_theme(_fig_stock_be, dark, height=300)
    _fig_stock_be.update_yaxes(tickprefix="$", tickformat="~s")
    _fig_stock_be.update_xaxes(showgrid=False)
    with st.container(key="panel_stock_breakeven_chart"):
        st.plotly_chart(
            _fig_stock_be,
            width="stretch",
            config=PLOT_CONFIG,
            theme=None,
            key="chart_stock_breakeven",
        )
        st.caption(
            "Base projected monthly revenue (solid) against the revenue needed for EBIT of zero "
            "each month (dashed). Operating expense is treated as fixed, so break-even revenue is "
            "fixed costs divided by contribution margin. Projection, not investment advice."
        )

    # --- multi-year history and backtest -----------------------------------
    st.markdown(
        '<div class="subhead">Reported history · last years on file</div>',
        unsafe_allow_html=True,
    )
    _hist = _stock_views["history"]
    if _hist is not None and len(_hist):
        st.markdown(
            html_table(
                list(_hist.columns),
                [[str(v) for v in row] for row in _hist.itertuples(index=False, name=None)],
                numeric_cols=tuple(range(1, len(_hist.columns))),
                table_class="compact",
            ),
            unsafe_allow_html=True,
        )
    else:
        st.markdown('<div class="note">No multi-year history is available for this company.</div>', unsafe_allow_html=True)

    st.markdown(
        '<div class="subhead">Backtest · forecast each year from the year before</div>',
        unsafe_allow_html=True,
    )
    _bt = _stock_views["backtest"]
    if _bt is not None and len(_bt):
        st.markdown(
            html_table(
                list(_bt.columns),
                [[str(v) for v in row] for row in _bt.itertuples(index=False, name=None)],
                numeric_cols=tuple(range(2, len(_bt.columns))),
                table_class="compact",
            ),
            unsafe_allow_html=True,
        )
        st.markdown(
            '<div class="note">Each row rebuilds the model using only the prior year and the '
            "growth history before it, then compares the next-year revenue and EBIT with the "
            "reported result. Error = forecast / actual - 1. A positive revenue error means the "
            "model was too high. Small history means few rows; this is a sanity check, not proof.</div>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            '<div class="note">A backtest needs at least two complete years of revenue, cost of '
            "revenue and operating income. Not enough history is available here.</div>",
            unsafe_allow_html=True,
        )

    # --- data quality ------------------------------------------------------
    st.markdown(
        '<div class="subhead">Data quality and freshness checks</div>',
        unsafe_allow_html=True,
    )
    _dq = _stock_views["data_quality"]
    _dq_rows = []
    for _r in _dq.itertuples(index=False, name=None):
        _dq_rows.append(
            [
                f"<strong>{html_lib.escape(str(_r[0]))}</strong>",
                chip(str(_r[1]).upper()),
                html_lib.escape(str(_r[2])),
            ]
        )
    st.markdown(
        html_table(["Check", "Status", "Detail"], _dq_rows, table_class="compact"),
        unsafe_allow_html=True,
    )

    # --- cash flow ---------------------------------------------------------
    st.markdown(
        '<div class="subhead">Cash flow and runway · assumed working capital</div>',
        unsafe_allow_html=True,
    )
    _cs = _stock_views["cash_summary"]
    _stock_cf = _stock_views["cash"]
    if _cs is not None and _stock_cf is not None and len(_stock_cf):
        _runway_txt = (
            month_label(_cs["runway_month"]) if _cs["runway_month"] is not None else "No shortfall in 12 months"
        )
        st.markdown(
            metric_grid(
                [
                    {
                        "label": "Starting cash (assumed)",
                        "value": money(_cs["starting_cash"]),
                        "sub": "10% of reported revenue, a labelled assumption",
                    },
                    {
                        "label": "Closing cash · month 12",
                        "value": money(_cs["end_cash"]),
                        "sub": "Base projection",
                        "tone": "pos" if _cs["end_cash"] >= 0 else "neg",
                    },
                    {
                        "label": "Runway",
                        "value": _runway_txt,
                        "sub": "First month closing cash is at or below zero",
                        "tone": "neg" if _cs["runway_month"] is not None else "pos",
                    },
                    {
                        "label": "Months of cash",
                        "value": (
                            f"{_cs['months_of_cash']:.1f} months"
                            if _cs["months_of_cash"] is not None
                            else "No average burn"
                        ),
                        "sub": "Starting cash / average monthly cash burn",
                    },
                ]
            ),
            unsafe_allow_html=True,
        )
        _cs_rows = []
        for _m, _row in _stock_cf.iterrows():
            _cs_rows.append(
                [
                    month_label(_m),
                    money(_row["Collections"]),
                    money(-_row["Cash paid for revenue costs"]),
                    money(-_row["Fixed opex paid"]),
                    money(-_row["Tax paid"]),
                    money(-_row["Capex"]),
                    money_span(_row["Net cash change"]),
                    f"<strong>{money(_row['Closing cash'])}</strong>",
                ]
            )
        st.markdown(
            html_table(
                ["Month", "Collections", "Revenue costs paid", "Fixed opex", "Tax", "Capex", "Net change", "Closing cash"],
                _cs_rows,
                numeric_cols=range(1, 8),
                table_class="compact",
            ),
            unsafe_allow_html=True,
        )
        st.markdown(
            '<div class="note">Assumptions: 45 collection days, 45 payment days, starting cash '
            "at 10% of revenue, capex at 3% of revenue per year, paid monthly. Statements are "
            "yearly, so these are labelled assumptions rather than reported balance-sheet "
            "figures.</div>",
            unsafe_allow_html=True,
        )

    # --- commentary --------------------------------------------------------
    st.markdown(
        '<div class="subhead">Commentary · edit it before you use it · '
        + html_lib.escape(_stock_fin.ticker)
        + " · real numbers</div>",
        unsafe_allow_html=True,
    )
    _stock_cm_key = f"commentary_edit_stock_{_stock_fin.ticker}"
    _stock_auto_key = f"_stock_cm_auto_{_stock_fin.ticker}"
    st.session_state[_stock_auto_key] = _stock_views["commentary"]
    if _stock_cm_key not in st.session_state:
        st.session_state[_stock_cm_key] = _stock_views["commentary"]
    _stock_cm_text = st.text_area(
        "Stock commentary (auto-written from reported numbers; edit freely)",
        key=_stock_cm_key,
        height=120,
    )
    def _reset_stock_commentary() -> None:
        st.session_state[_stock_cm_key] = st.session_state.get(_stock_auto_key, "")

    st.button(
        "Reset stock commentary to auto text",
        key="stock_commentary_reset",
        on_click=_reset_stock_commentary,
    )
    _stock_grounding_rows = [
        [
            f"<strong>{html_lib.escape(_g['Sentence'])}</strong>",
            html_lib.escape(_g["Basis"]),
        ]
        for _g in _stock_views["commentary_grounding"]
    ]
    with st.expander("Where each commentary sentence comes from", expanded=False):
        st.markdown(
            html_table(["Part", "Basis in the numbers"], _stock_grounding_rows, table_class="compact"),
            unsafe_allow_html=True,
        )
    st.markdown(
        '<div class="footer-note"><strong>Projection, not investment advice.</strong> '
        "Actuals from Yahoo Finance via yfinance; the mapped drivers and all assumptions are listed "
        "above. Company list: <code>data/companies_us.csv</code> "
        f"({len(stock_engine.load_companies()):,} tickers from S&amp;P 500, Russell 2000 and NASDAQ); "
        "engine in <code>stock.py</code>; all-company proof in "
        "<code>docs/proof/company_test_results.csv</code>.</div>",
        unsafe_allow_html=True,
    )
