from ui_theme import chart_colors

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

# --- auto commentary, editable and grounded -------------------------------
st.markdown(
    '<div class="subhead">Commentary · edit it before you send it</div>',
    unsafe_allow_html=True,
)
_cm_grounding = fpa.commentary_grounding(
    var_table, flagged, flex, period_label=period_label_text
)
st.session_state["_commentary_auto"] = commentary
if "commentary_edit" not in st.session_state:
    st.session_state["commentary_edit"] = commentary
_cm_text = st.text_area(
    "Commentary text (auto-written; edit freely)",
    key="commentary_edit",
    height=130,
    help="Three sentences generated from the numbers above. Edit them, or reset to the auto text.",
)
def _reset_commentary() -> None:
    st.session_state["commentary_edit"] = st.session_state.get("_commentary_auto", "")

st.button(
    "Reset to auto-written commentary",
    key="commentary_reset",
    on_click=_reset_commentary,
)
commentary = _cm_text if str(_cm_text).strip() else commentary
_cm_rows = []
for _cm_g in _cm_grounding:
    _cm_rows.append(
        [
            f"<strong>{html_lib.escape(_cm_g['Sentence'])}</strong>",
            html_lib.escape(_cm_g["Basis"]),
        ]
    )
with st.expander("Where each commentary sentence comes from", expanded=False):
    st.markdown(
        html_table(["Part", "Basis in the numbers"], _cm_rows, table_class="compact"),
        unsafe_allow_html=True,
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
    fig_roll.render()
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
if globals().get("stock_mode"):
    mc_result = _stock_result.model.mc
    if mc_result is None:
        mc_error = (
            "Monte Carlo is paused in the fast stock view. Turn on 'Show heavy views' "
            "in the Stock edition section below to run the 2,000 simulation draws."
        )
else:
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
                    "value": money_compact(mc_result.p10),
                    "title": money(mc_result.p10),
                    "sub": "10% of runs end below this annual EBIT",
                    "tone": "neg" if mc_result.p10 < 0 else "",
                },
                {
                    "label": "P50 · median",
                    "value": money_compact(mc_result.p50),
                    "title": money(mc_result.p50),
                    "sub": f"Mean {money(mc_result.mean)} over {mc_result.n:,} runs",
                },
                {
                    "label": "P90 · good year",
                    "value": money_compact(mc_result.p90),
                    "title": money(mc_result.p90),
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
        fig_mc.render()
        st.caption(
            "Histogram of annual EBIT across the runs; markers show P10, P50 and P90. "
            "Independent normal draws around Base growth, churn and ARPU, "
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
        "value": "Not in 12 mo",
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
                "value": money_compact(cm_last, 2),
                "title": money(cm_last, 2),
                "sub": "ARPU x season x (1 - COGS % - variable opex %)",
                "tone": "pos" if cm_last > 0 else "neg",
            },
        ]
    ),
    unsafe_allow_html=True,
)
with st.container(key="panel_breakeven_chart"):
    fig_be = breakeven_figure(base_pnl, be_customers_monthly, dark, be["month"])
    fig_be.render()
    st.caption(
        "Base plan customers (solid) against the customers needed to break even each month "
        "(dashed). The dot marker shows the first EBIT-positive month."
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
                        "value": money_compact(hc_cost_base[0]),
                        "title": money(hc_cost_base[0]),
                        "sub": f"Fixed-opex driver: {money(scenarios['Base']['fixed_opex_start'])}",
                    },
                    {
                        "label": "Year-1 cost from plan (Base)",
                        "value": money_compact(hc_cost_base.sum()),
                        "title": money(hc_cost_base.sum()),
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
            "<strong>Flags do not show cash.</strong> The cash flow section adds a simple cash bridge with assumed collection days, payment days and capex; it is not a full balance sheet.",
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
            "By default a price rise does not change churn. The cohort section can link a price rise to extra churn.",
            "The default churn is one constant rate. The cohort section uses retention by customer age.",
            "Drivers are deterministic except in the Monte Carlo, which uses independent normal draws.",
            "Headcount salaries grow at the scenario's fixed-opex growth rate; there are no one-off bonuses or benefits.",
            "The cash view uses assumed collection and payment days and flat capex. It is not a full balance sheet forecast.",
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



