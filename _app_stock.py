# ---------------------------------------------------------------------------
# 11. Stock edition: a real company
# ---------------------------------------------------------------------------

import plotly.graph_objects as _go

import stock as stock_engine


def _stock_pick_quick(ticker: str) -> None:
    st.session_state["stock_query"] = ticker
    st.session_state.pop("stock_pick", None)


@st.cache_data(show_spinner=False, max_entries=64, ttl=3600)
def cached_stock_analysis(ticker: str):
    return stock_engine.analyse_ticker(ticker)


def _stock_tornado_swing(table) -> float:
    try:
        return float(table.abs().to_numpy().max())
    except Exception:
        return 0.0


st.markdown(
    section_head_html(
        "11",
        "Stock edition: forecast a real company",
        "Search a company by ticker or name. The same 12-month engine then uses that "
        "company's reported revenue, cost of revenue, operating expense and tax rate, "
        "with every assumption labelled.",
    ),
    unsafe_allow_html=True,
)

st.markdown(
    callout_html(
        "info",
        "<strong>Projection, not investment advice.</strong> Actuals come from Yahoo Finance "
        "through yfinance. Growth, scenario offsets, opex inflation and flat seasonality are "
        "assumptions, not facts. Banks, insurers, REITs and companies without revenue get a "
        "plain message instead of a forecast.",
        "Stock edition: real financials, labelled assumptions",
    ),
    unsafe_allow_html=True,
)

with st.container(key="panel_stock_search"):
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
            _stock_result = cached_stock_analysis(_stock_ticker)
    except Exception as _stock_exc:  # defensive: never crash the page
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

    _base_sum = _stock_model.summary.loc["Base"]
    _lever_label = stock_engine.tornado_labels().get(
        _stock_model.top_lever, _stock_model.top_lever
    )
    st.markdown(
        metric_grid(
            [
                {
                    "label": f"Actual revenue · {_stock_fin.fiscal_year}",
                    "value": money(_stock_fin.revenue),
                    "sub": (
                        f"Reported actual · {_stock_cur} · latest complete fiscal year"
                    ),
                },
                {
                    "label": "Base revenue · next 12 months",
                    "value": money(_base_sum["Revenue"]),
                    "sub": f"Projection · {pct(_stock_model.base_growth)} assumed growth",
                },
                {
                    "label": "Base EBIT · next 12 months",
                    "value": money(_base_sum["EBIT"]),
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
    _fig_stock_be.update_yaxes(tickprefix="$", tickformat=",.0f")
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

    # --- commentary --------------------------------------------------------
    st.markdown(
        '<div class="commentary"><span class="kicker">Auto-written commentary · '
        + html_lib.escape(_stock_fin.ticker)
        + " · real numbers</span>"
        + html_lib.escape(_stock_views["commentary"])
        + "</div>",
        unsafe_allow_html=True,
    )
    st.caption(
        "Three sentences generated from the company's reported financials and its Base projection: "
        "actual results, the main assumption and lever, and the simulated range. Check it before you use it."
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
