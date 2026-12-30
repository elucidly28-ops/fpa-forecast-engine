# ---------------------------------------------------------------------------
# 12+ Follow-up features: cash flow, cohorts, bridge, snapshots, memo
# Loaded by app.py after _app_part1.py, _app_part2.py and _app_stock.py, so
# every name from those parts is available in this module's globals.
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# 12 Cash flow and runway
# ---------------------------------------------------------------------------

st.markdown(
    section_head_html(
        "12",
        "Cash flow and runway",
        "Turn the monthly P&L into cash: collections after collection days, supplier "
        "payments after payment days, fixed opex and tax paid in month, plus capex. "
        "Closing cash shows when the plan runs short.",
    ),
    unsafe_allow_html=True,
)

_cf_c1, _cf_c2, _cf_c3, _cf_c4 = st.columns(4, gap="small")
with _cf_c1:
    _cf_start = st.number_input(
        "Starting cash ($)",
        min_value=0.0,
        max_value=100_000_000.0,
        value=float(st.session_state.get("cf_starting_cash", 50_000.0)),
        step=5_000.0,
        key="cf_starting_cash",
        help="Cash on hand at the start of month 1.",
    )
with _cf_c2:
    _cf_dso = st.slider(
        "Collection days", 0, 90, int(st.session_state.get("cf_collection_days", 30)), 1,
        key="cf_collection_days",
        help="Days from a sale to the cash arriving. 30 means one month of revenue sits in receivables.",
    )
with _cf_c3:
    _cf_dpo = st.slider(
        "Payment days", 0, 90, int(st.session_state.get("cf_payment_days", 30)), 1,
        key="cf_payment_days",
        help="Days from a cost to paying it. Controls payables on COGS + variable opex.",
    )
with _cf_c4:
    _cf_capex = st.number_input(
        "Capex per month ($)",
        min_value=0.0,
        max_value=10_000_000.0,
        value=float(st.session_state.get("cf_capex", 0.0)),
        step=500.0,
        key="cf_capex",
        help="Flat monthly cash spending on equipment or software that is not in opex.",
    )

_cf_error = None
try:
    _cf = fpa.cash_flow(
        runs["Base"],
        starting_cash=float(_cf_start),
        collection_days=float(_cf_dso),
        payment_days=float(_cf_dpo),
        capex_monthly=float(_cf_capex),
    )
    _cfs = fpa.cash_summary(_cf, starting_cash=float(_cf_start))
except ValueError as _exc:
    _cf_error = str(_exc)
    _cf = None
    _cfs = None

if _cf_error is not None:
    st.markdown(
        callout_html("danger", "<strong>Cash flow could not run.</strong> " + html_lib.escape(_cf_error)),
        unsafe_allow_html=True,
    )
else:
    _cf_runway = (
        month_label(_cfs["runway_month"])
        if _cfs["runway_month"] is not None
        else "No shortfall in 12 months"
    )
    _cf_months = (
        f"{_cfs['months_of_cash']:.1f} months at the average burn"
        if _cfs["months_of_cash"] is not None
        else "No average monthly cash burn"
    )
    st.markdown(
        metric_grid(
            [
                {
                    "label": "Closing cash · month 12",
                    "value": money_compact(_cfs["end_cash"]),
                    "title": money(_cfs["end_cash"]),
                    "sub": "Base scenario, after collections, payments, tax and capex",
                    "tone": "pos" if _cfs["end_cash"] >= 0 else "neg",
                },
                {
                    "label": "Lowest cash in the year",
                    "value": money_compact(_cfs["lowest_cash"]),
                    "title": money(_cfs["lowest_cash"]),
                    "sub": f"Lowest in {month_label(_cfs['lowest_month'])}",
                    "tone": "neg" if _cfs["lowest_cash"] < 0 else "",
                },
                {
                    "label": "Runway",
                    "value": _cf_runway,
                    "sub": "First month closing cash is at or below zero",
                    "tone": "neg" if _cfs["runway_month"] is not None else "pos",
                },
                {
                    "label": "Months of cash",
                    "value": _cf_months,
                    "sub": f"Net cash change over 12 months {money(_cfs['net_change'])}",
                },
            ]
        ),
        unsafe_allow_html=True,
    )
    _cf_rows = []
    for _m, _row in _cf.iterrows():
        _cf_rows.append(
            [
                month_label(_m),
                money_span(_row["Collections"]),
                money_span(-_row["Cash paid for revenue costs"]),
                money_span(-_row["Fixed opex paid"]),
                money_span(-_row["Tax paid"]),
                money_span(-_row["Capex"]),
                money_span(_row["Net cash change"]),
                f"<strong>{money(_row['Closing cash'])}</strong>",
            ]
        )
    st.markdown(
        html_table(
            [
                "Month",
                "Collections",
                "Cash paid for revenue costs",
                "Fixed opex",
                "Tax",
                "Capex",
                "Net cash change",
                "Closing cash",
            ],
            _cf_rows,
            numeric_cols=range(1, 8),
            table_class="compact",
        ),
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="note">Collections = Revenue + opening receivables - closing receivables; '
        "closing receivables = Revenue x collection days / 30, and the opening balance equals "
        "the first month's balance. Cash paid for revenue costs (COGS + variable opex) follows "
        "payment days the same way. Fixed opex and tax are paid in the month they hit the P&L. "
        "Capex is a flat monthly outflow. Closing cash = starting cash + cumulative net change. "
        "This is a simple cash view, not a full balance sheet.</div>",
        unsafe_allow_html=True,
    )

# ---------------------------------------------------------------------------
# 13 Customer cohorts and net revenue retention
# ---------------------------------------------------------------------------

st.markdown(
    section_head_html(
        "13",
        "Cohort churn and net revenue retention",
        "Replace the single churn rate with retention by customer age, and let a price "
        "rise lose some customers. The cohort table shows what the starting book is worth "
        "at the end of the year.",
    ),
    unsafe_allow_html=True,
)

_DEFAULT_RETENTION_TEXT = "0.99, 0.97, 0.95, 0.93, 0.92, 0.91, 0.90, 0.90, 0.89, 0.89, 0.88, 0.88"

with st.container(key="panel_cohort_controls"):
    _co1, _co2 = st.columns([1.0, 1.4], gap="medium")
    with _co1:
        _cohort_on = st.toggle(
            "Use cohort churn model",
            value=bool(st.session_state.get("use_cohorts", False)),
            key="use_cohorts",
            help="When on, the Base scenario reruns with retention by customer age and the price-churn link below.",
        )
    with _co2:
        _cohort_elasticity = st.slider(
            "Price-churn link (extra churn per 100% price rise)",
            min_value=0.0,
            max_value=1.0,
            value=float(st.session_state.get("cohort_elasticity", 0.25)),
            step=0.05,
            key="cohort_elasticity",
            help="0 means a price rise does not change churn. 0.25 means a 4% price rise adds 1 point of monthly churn from the price-rise month onward.",
        )
    _cohort_text = st.text_input(
        "Monthly retention by customer age (12 rates, month 1 to month 12 of a customer's life)",
        value=str(st.session_state.get("cohort_retention_text", _DEFAULT_RETENTION_TEXT)),
        key="cohort_retention_text",
    )

if not _cohort_on:
    st.markdown(
        callout_html(
            "info",
            "The cohort model is off, so the forecasts above use one constant churn rate. "
            "Turn the switch on to rerun the Base scenario with age-based retention and the "
            "price-churn link. The other sections keep their numbers.",
            "Cohort model is off",
        ),
        unsafe_allow_html=True,
    )
else:
    _cohort_error = None
    try:
        _ret_parts = [p.strip() for p in _cohort_text.replace(";", ",").split(",") if p.strip()]
        if len(_ret_parts) != fpa.N_MONTHS:
            raise ValueError(
                f"Retention needs exactly {fpa.N_MONTHS} rates; got {len(_ret_parts)}."
            )
        _retention = [float(p) for p in _ret_parts]
        _cohort = fpa.cohort_analysis(
            scenarios["Base"],
            seasonality=season_weights,
            retention=_retention,
            price_churn_elasticity=float(_cohort_elasticity),
        )
    except ValueError as _exc:
        _cohort_error = str(_exc)
        _cohort = None

    if _cohort_error is not None:
        st.markdown(
            callout_html(
                "danger",
                "<strong>The cohort model could not run.</strong> " + html_lib.escape(_cohort_error),
            ),
            unsafe_allow_html=True,
        )
    else:
        _co_sum = _cohort["summary"].set_index("Metric")["Value"]
        _nrr = float(_co_sum["Net revenue retention (NRR)"])
        _grr = float(_co_sum["Gross revenue retention (GRR)"])
        _co_base = runs["Base"]
        _co_rev_change = float(_cohort["pnl"]["Revenue"].sum() - _co_base["Revenue"].sum())
        st.markdown(
            metric_grid(
                [
                    {
                        "label": "Net revenue retention (NRR)",
                        "value": pct(_nrr),
                        "sub": "Starting cohort month-12 revenue / its month-1 revenue, including price",
                        "tone": "pos" if _nrr >= 1 else "neg",
                    },
                    {
                        "label": "Gross revenue retention (GRR)",
                        "value": pct(_grr),
                        "sub": "Starting cohort month-12 customers / its month-1 customers",
                        "tone": "pos" if _grr >= 0.8 else "neg",
                    },
                    {
                        "label": "Base annual revenue · cohort model",
                        "value": money_compact(_cohort["pnl"]["Revenue"].sum()),
                        "title": money(_cohort["pnl"]["Revenue"].sum()),
                        "sub": f"Constant-churn forecast {money(_co_base['Revenue'].sum())} · change {money(_co_rev_change)}",
                    },
                    {
                        "label": "First cohort revenue · month 12",
                        "value": money_compact(_cohort["cohort_revenue"].iloc[0, -1]),
                        "title": money(_cohort["cohort_revenue"].iloc[0, -1]),
                        "sub": f"First cohort month 1 {money(_cohort['cohort_revenue'].iloc[0, 0])}",
                    },
                ]
            ),
            unsafe_allow_html=True,
        )
        _co_rev = _cohort["cohort_revenue"]
        _cohort_rows = []
        for _start in list(_co_rev.index)[: fpa.N_MONTHS]:
            _row = _co_rev.loc[_start]
            _cohort_rows.append(
                [
                    month_label(_start),
                    money(_row.iloc[0]),
                    money(_row.iloc[-1]),
                    pct(_row.iloc[-1] / _row.iloc[0]) if _row.iloc[0] else "n/a",
                ]
            )
        st.markdown(
            '<div class="subhead">Revenue by start cohort · first and last month</div>',
            unsafe_allow_html=True,
        )
        st.markdown(
            html_table(
                ["Start cohort", "Revenue in first month", "Revenue in month 12", "Retention"],
                _cohort_rows,
                numeric_cols=(1, 2, 3),
                table_class="compact",
            ),
            unsafe_allow_html=True,
        )
        st.markdown(
            '<div class="note">Each month adds new customers at monthly growth x the current '
            "book. Older cohorts survive at the retention rate for their age. A positive price "
            "rise adds price-churn link x price rise to monthly churn from the price-rise month "
            "onward. NRR includes the price change; GRR counts only surviving customers. "
            "Month 12 revenue for later cohorts is low because those customers have had less "
            "time to pay back.</div>",
            unsafe_allow_html=True,
        )

# ---------------------------------------------------------------------------
# 14 Revenue variance bridge (price vs volume)
# ---------------------------------------------------------------------------

st.markdown(
    section_head_html(
        "14",
        "Revenue variance bridge: price vs volume",
        "Split the revenue gap against budget into customers (volume) and revenue per "
        "customer (price and mix).",
    ),
    unsafe_allow_html=True,
)

_bridge_error = None
try:
    _bridge = fpa.revenue_bridge(budget_period, actual_period)
    _bridge_sum = fpa.revenue_bridge_summary(_bridge)
except ValueError as _exc:
    _bridge_error = str(_exc)
    _bridge = None
    _bridge_sum = None

if _bridge_error is not None:
    st.markdown(
        callout_html("danger", "<strong>Revenue bridge could not run.</strong> " + html_lib.escape(_bridge_error)),
        unsafe_allow_html=True,
    )
else:
    _bg_rows = []
    for _m, _row in _bridge.iterrows():
        _bg_rows.append(
            [
                month_label(_m),
                money(_row["Budget"]),
                money(_row["Actual"]),
                money_span(_row["Volume"]),
                money_span(_row["Price / mix"]),
                money_span(_row["Total variance"]),
            ]
        )
    st.markdown(
        html_table(
            ["Month", "Budget", "Actual", "Volume", "Price / mix", "Total variance"],
            _bg_rows,
            numeric_cols=(1, 2, 3, 4, 5),
            table_class="compact",
        ),
        unsafe_allow_html=True,
    )
    _bs_rows = []
    for _r in _bridge_sum.itertuples(index=False, name=None):
        _bs_rows.append(
            [
                f"<strong>{_r[0]}</strong>",
                money_span(_r[1]),
                pct(_r[2]) if _r[2] == _r[2] else "n/a",
            ]
        )
    st.markdown(
        html_table(
            ["Driver", "Effect on revenue", "Share of total variance"],
            _bs_rows,
            numeric_cols=(1, 2),
            table_class="compact",
        ),
        unsafe_allow_html=True,
    )
    if "Customers" not in actual_period.columns:
        st.markdown(
            callout_html(
                "warn",
                "The actuals have no Customers column, so the bridge takes customers as the "
                "budget plan. All of the gap then shows as price/mix. Upload actuals with a "
                "Customers column to separate volume from price.",
                "Volume needs actual customer counts",
            ),
            unsafe_allow_html=True,
        )
    st.markdown(
        '<div class="note">Volume = (actual customers - budget customers) x budget revenue per '
        "customer. Price/mix = actual customers x (actual revenue per customer - budget revenue "
        "per customer). Volume + price/mix = actual revenue - budget revenue.</div>",
        unsafe_allow_html=True,
    )

# ---------------------------------------------------------------------------
# 15 Scenario snapshots: save, load, download and compare
# ---------------------------------------------------------------------------

st.markdown(
    section_head_html(
        "15",
        "Saved scenarios and comparison",
        "Save the current drivers as a named snapshot, download it as JSON, load one back, "
        "and compare snapshots side by side.",
    ),
    unsafe_allow_html=True,
)

if "saved_scenarios" not in st.session_state or not isinstance(
    st.session_state["saved_scenarios"], dict
):
    st.session_state["saved_scenarios"] = {}
_saved = st.session_state["saved_scenarios"]

_sn1, _sn2, _sn3 = st.columns([1.2, 1.0, 1.0], gap="medium")
with _sn1:
    _snap_label = st.text_input(
        "Snapshot label", value=str(st.session_state.get("snap_label", "My plan")), key="snap_label"
    )
with _sn2:
    st.markdown('<div style="height: 26px"></div>', unsafe_allow_html=True)
    if st.button("Save current scenarios", key="snap_save", use_container_width=True):
        try:
            _snap_json = fpa.scenarios_to_json(
                scenarios,
                seasonality=season_weights,
                label=_snap_label or f"Snapshot {len(_saved) + 1}",
                headcount=headcount_plan,
            )
            _snap_key = _snap_label or f"Snapshot {len(_saved) + 1}"
            _saved[_snap_key] = _snap_json
            st.markdown(
                callout_html(
                    "ok",
                    f"Saved snapshot <strong>{html_lib.escape(_snap_key)}</strong> for this session.",
                ),
                unsafe_allow_html=True,
            )
        except ValueError as _exc:
            st.markdown(
                callout_html("danger", "Snapshot could not be saved: " + html_lib.escape(str(_exc))),
                unsafe_allow_html=True,
            )
with _sn3:
    st.markdown('<div style="height: 26px"></div>', unsafe_allow_html=True)
    try:
        _current_snapshot = fpa.scenarios_to_json(
            scenarios, seasonality=season_weights, label=_snap_label or "Current plan"
        )
    except ValueError:
        _current_snapshot = ""
    if _current_snapshot:
        st.download_button(
            "Download current scenarios (.json)",
            data=_current_snapshot,
            file_name="fpa_scenarios.json",
            mime="application/json",
            key="snap_download",
            use_container_width=True,
        )

_uploaded_snapshot = st.file_uploader(
    "Load a saved scenario file (JSON)",
    type=["json"],
    key="snap_upload",
    help="Upload a file from the download button above to bring its drivers back into the page.",
)
if _uploaded_snapshot is not None:
    try:
        _loaded = fpa.scenarios_from_json(_uploaded_snapshot.getvalue().decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as _exc:
        _loaded = None
        st.markdown(
            callout_html("danger", "<strong>Upload rejected.</strong> " + html_lib.escape(str(_exc))),
            unsafe_allow_html=True,
        )
    if _loaded is not None:
        st.session_state["_snap_loaded"] = _loaded

        def _apply_uploaded_snapshot() -> None:
            _snap_data = st.session_state.get("_snap_loaded")
            if not _snap_data:
                return
            for _sname, _drv in _snap_data["scenarios"].items():
                if _sname not in fpa.SCENARIO_ORDER:
                    continue
                for _k in fpa.DRIVER_KEYS:
                    st.session_state[f"drv_{_sname}_{_k}"] = float(_drv[_k]) * SLIDER_BY_KEY[_k][6]
            if _snap_data.get("seasonality"):
                st.session_state["season_text"] = ", ".join(
                    f"{float(w):.4f}" for w in _snap_data["seasonality"]
                )

        st.button(
            "Apply uploaded snapshot to the drivers",
            key="snap_apply",
            on_click=_apply_uploaded_snapshot,
        )

if _saved:
    _cmp_rows = []
    try:
        _cur_cmp_runs = fpa.run_scenarios(scenarios, seasonality=season_weights)
        _cur_cmp_sum = fpa.scenario_summary(_cur_cmp_runs)
    except ValueError:
        _cur_cmp_sum = summary
    _cmp_entries: list[tuple[str, dict[str, float]]] = [("Current page", _cur_cmp_sum)]
    for _label, _snap_text in _saved.items():
        try:
            _snap = fpa.scenarios_from_json(_snap_text)
            _snap_runs = fpa.run_scenarios(
                _snap["scenarios"], seasonality=_snap.get("seasonality")
            )
            _cmp_entries.append((_label, fpa.scenario_summary(_snap_runs)))
        except ValueError:
            continue
    for _label, _sum in _cmp_entries:
        _cmp_rows.append(
            [
                f"<strong>{html_lib.escape(_label)}</strong>",
                money(_sum.loc["Base", "Revenue"]),
                money(_sum.loc["Base", "EBIT"]),
                money(_sum.loc["Worst", "EBIT"]),
                money(_sum.loc["Best", "EBIT"]),
                money(_sum.loc["Best", "EBIT"] - _sum.loc["Worst", "EBIT"]),
            ]
        )
    st.markdown(
        html_table(
            ["Snapshot", "Base revenue", "Base EBIT", "Worst EBIT", "Best EBIT", "EBIT spread"],
            _cmp_rows,
            numeric_cols=(1, 2, 3, 4, 5),
            table_class="compact",
        ),
        unsafe_allow_html=True,
    )
    st.caption(
        "Snapshots saved in this session only; download the JSON to keep one. Every row, "
        "including Current page, is compared on the same basis: drivers and seasonality "
        "without the headcount plan."
    )
else:
    st.markdown(
        callout_html(
            "info",
            "No snapshots yet. Press Save current scenarios to add one, then change the drivers "
            "and add a second to compare.",
        ),
        unsafe_allow_html=True,
    )

# ---------------------------------------------------------------------------
# 16 Board memo download (printable HTML)
# ---------------------------------------------------------------------------

st.markdown(
    section_head_html(
        "16",
        "One-page board memo",
        "A printable memo with the key numbers, scenario table, variance, bridge, cash "
        "and your edited commentary. Open the file in a browser and print it to PDF.",
    ),
    unsafe_allow_html=True,
)

_memo_error = None
try:
    _memo_title = (
        f"{_stock_result.name} ({_stock_result.ticker}) · forecast memo"
        if stock_mode and _stock_result is not None
        else "FP&A forecast memo · sample subscription"
    )
    _memo_kpis = [
        {"label": "Base revenue · 12 months", "value": money(summary.loc["Base", "Revenue"]),
         "sub": f"{pct(summary.loc['Base', 'EBIT margin'])} EBIT margin"},
        {"label": "Base EBIT", "value": money(summary.loc["Base", "EBIT"]),
         "sub": f"Net income {money(summary.loc['Base', 'Net income'])}"},
        {"label": "Worst / Best EBIT", "value": f"{money(summary.loc['Worst', 'EBIT'])} / {money(summary.loc['Best', 'EBIT'])}",
         "sub": "Scenario range"},
        {"label": "Closing cash · month 12", "value": money(_cfs["end_cash"]) if _cfs else "n/a",
         "sub": "Base scenario, cash flow section"},
    ]
    _memo_sum_rows = []
    for _sname in [s for s in fpa.SCENARIO_ORDER if s in summary.index]:
        _r = summary.loc[_sname]
        _memo_sum_rows.append(
            [_sname, money(_r["Revenue"]), pct(_r["Gross margin"]), money(_r["EBIT"]),
             pct(_r["EBIT margin"]), money(_r["Net income"]), f"{_r['Exit customers']:,.1f}"]
        )
    _memo_var_rows = []
    for _r in var_totals.itertuples(index=False, name=None):
        _memo_var_rows.append(
            [str(_r[0]), money(_r[2]), money(_r[3]), money(_r[4]),
             pct(_r[5]) if _r[5] == _r[5] else "n/a", str(_r[6])]
        )
    _memo_tables = [
        {"title": f"Scenarios · {period_label_text} basis",
         "columns": ["Scenario", "Revenue", "Gross margin", "EBIT", "EBIT margin", "Net income", "Exit customers"],
         "rows": _memo_sum_rows},
        {"title": f"Budget vs actual · {period_label_text}",
         "columns": ["Line", "Budget", "Actual", "Variance", "Variance %", "Status"],
         "rows": _memo_var_rows},
    ]
    if _bridge_sum is not None:
        _memo_tables.append(
            {
                "title": "Revenue bridge · price vs volume",
                "columns": ["Driver", "Effect on revenue", "Share of total variance"],
                "rows": [
                    [str(_r[0]), money(_r[1]), pct(_r[2]) if _r[2] == _r[2] else "n/a"]
                    for _r in _bridge_sum.itertuples(index=False, name=None)
                ],
            }
        )
    _memo_notes = [
        "Educational model, not investment advice.",
        actual_note,
        f"Budget scenario: {budget_scenario}. Variance period: {period_label_text}.",
    ]
    if _cfs is not None:
        _memo_notes.append(
            f"Cash flow: starting cash {money(_cfs['starting_cash'])}, closing cash {money(_cfs['end_cash'])}, "
            f"runway {('month ' + str(_cfs['runway_month'])) if _cfs['runway_month'] is not None else 'no shortfall in 12 months'}."
        )
    _memo_html = fpa.build_memo_html(
        _memo_title,
        "Prepared from the FP&A Forecast Engine page. Check the commentary before you send it.",
        _memo_kpis,
        _memo_tables,
        commentary=commentary,
        notes=_memo_notes,
    )
except Exception as _exc:
    _memo_error = str(_exc)
    _memo_html = ""

if _memo_error is not None:
    st.markdown(
        callout_html("danger", "<strong>The memo could not be built.</strong> " + html_lib.escape(_memo_error)),
        unsafe_allow_html=True,
    )
else:
    st.download_button(
        "Download board memo (.html)",
        data=_memo_html,
        file_name="fpa_board_memo.html",
        mime="text/html",
        key="dl_memo",
        type="primary",
        use_container_width=True,
    )
    st.caption(
        "The memo is a single HTML file with no external files. Open it in a browser and use "
        "Print -> Save as PDF to share it."
    )
