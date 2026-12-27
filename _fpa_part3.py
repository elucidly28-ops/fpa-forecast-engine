# ---------------------------------------------------------------------------
# 13. Excel export
# ---------------------------------------------------------------------------

_HEADER_FILL = PatternFill("solid", fgColor="1F63AD")
_ALT_FILL = PatternFill("solid", fgColor="F2F5F9")
_HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
_TITLE_FONT = Font(name="Calibri", size=14, bold=True, color="1F63AD")
_BODY_FONT = Font(name="Calibri", size=11, color="1F2937")
_SUBTLE_FONT = Font(name="Calibri", size=10, italic=True, color="5E6877")
_THIN = Side(style="thin", color="D9E1EA")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)
_MONEY_FMT = '"$"#,##0;[Red]-"$"#,##0'
_PCT_FMT = "0.0%"
_INT_FMT = "#,##0"
_DEC_FMT = "#,##0.0"
_NUM_FMT = "#,##0.00"


def _clean_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (pd.Period, pd.Timestamp)):
        return str(value)
    if isinstance(value, (np.bool_, bool)):
        return "Yes" if bool(value) else "No"
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        out = float(value)
        return None if not np.isfinite(out) else out
    if isinstance(value, (np.ndarray, list, tuple)):
        return str(value)
    if pd.isna(value) if not isinstance(value, (str, bytes)) else False:
        return None
    return value


def _write_table(
    ws,
    df: pd.DataFrame,
    *,
    start_row: int = 1,
    start_col: int = 1,
    title: str | None = None,
    subtitle: str | None = None,
    index: bool = False,
    index_label: str | None = None,
    money_cols: Sequence[str] = (),
    pct_cols: Sequence[str] = (),
    int_cols: Sequence[str] = (),
    dec_cols: Sequence[str] = (),
    num_cols: Sequence[str] = (),
) -> int:
    """Write a styled table with plain values (no formulas). Returns next row."""
    row = start_row
    if title:
        cell = ws.cell(row=row, column=start_col, value=title)
        cell.font = _TITLE_FONT
        row += 1
    if subtitle:
        cell = ws.cell(row=row, column=start_col, value=subtitle)
        cell.font = _SUBTLE_FONT
        row += 1
    if title or subtitle:
        row += 1

    frame = df.copy()
    if index:
        label = index_label if index_label is not None else (frame.index.name or "Index")
        frame = frame.reset_index()
        if label not in frame.columns:
            frame = frame.rename(columns={frame.columns[0]: label})
    columns = list(frame.columns)
    header_row = row
    for offset, col_name in enumerate(columns):
        cell = ws.cell(row=header_row, column=start_col + offset, value=str(col_name))
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL
        cell.border = _BORDER
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[header_row].height = 26

    formats: dict[str, str] = {}
    for col in money_cols:
        formats[col] = _MONEY_FMT
    for col in pct_cols:
        formats[col] = _PCT_FMT
    for col in int_cols:
        formats[col] = _INT_FMT
    for col in dec_cols:
        formats[col] = _DEC_FMT
    for col in num_cols:
        formats[col] = _NUM_FMT

    for r_offset, (_, data_row) in enumerate(frame.iterrows(), start=1):
        excel_row = header_row + r_offset
        for c_offset, col_name in enumerate(columns):
            raw = data_row[col_name]
            if col_name in ("Month",) and isinstance(raw, (pd.Period, pd.Timestamp)):
                value: Any = str(raw)
            else:
                value = _clean_value(raw)
            cell = ws.cell(row=excel_row, column=start_col + c_offset, value=value)
            cell.font = _BODY_FONT
            cell.border = _BORDER
            if r_offset % 2 == 0:
                cell.fill = _ALT_FILL
            if col_name in formats and isinstance(value, (int, float)) and not isinstance(value, bool):
                cell.number_format = formats[col_name]
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                cell.alignment = Alignment(horizontal="right")
            else:
                cell.alignment = Alignment(horizontal="left", wrap_text=False)

    # Column widths from header and values.
    for c_offset, col_name in enumerate(columns):
        values = [str(col_name)] + [
            "" if _clean_value(v) is None else str(_clean_value(v))
            for v in frame[col_name].tolist()
        ]
        width = min(38, max(11, max(len(s) for s in values) + 3))
        ws.column_dimensions[get_column_letter(start_col + c_offset)].width = width
    ws.freeze_panes = ws.cell(row=header_row + 1, column=start_col)
    return header_row + len(frame) + 2


def _write_key_values(ws, rows: Sequence[tuple[str, Any, str | None]], start_row: int = 1) -> int:
    """Write Metric/Value rows with optional number format per row."""
    headers = ("Metric", "Value")
    for offset, text in enumerate(headers):
        cell = ws.cell(row=start_row, column=1 + offset, value=text)
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL
        cell.border = _BORDER
        cell.alignment = Alignment(horizontal="center")
    ws.column_dimensions["A"].width = 42
    ws.column_dimensions["B"].width = 44
    row = start_row
    for pos, (label, value, fmt) in enumerate(rows, start=1):
        row = start_row + pos
        a = ws.cell(row=row, column=1, value=str(label))
        b = ws.cell(row=row, column=2, value=_clean_value(value))
        for cell in (a, b):
            cell.font = _BODY_FONT
            cell.border = _BORDER
        if fmt and isinstance(b.value, (int, float)) and not isinstance(b.value, bool):
            b.number_format = fmt
        b.alignment = Alignment(horizontal="right" if isinstance(b.value, (int, float)) else "left")
    ws.freeze_panes = ws.cell(row=start_row + 1, column=1)
    return row + 2


def _text_rows(ws, lines: Sequence[str], start_row: int = 1) -> int:
    row = start_row
    for i, text in enumerate(lines):
        cell = ws.cell(row=row, column=1, value=text)
        if i == 0:
            cell.font = _TITLE_FONT
        elif text.endswith(":") or text in ("Key formulas", "Flags and thresholds", "Sheets"):
            cell.font = Font(name="Calibri", size=11, bold=True, color="1F63AD")
        else:
            cell.font = _BODY_FONT
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        row += 1
    ws.column_dimensions["A"].width = 110
    return row + 1


def build_excel(
    runs: Mapping[str, pd.DataFrame],
    summary: pd.DataFrame,
    sens: pd.DataFrame,
    variance_table: pd.DataFrame,
    flagged: pd.DataFrame,
    rolling: pd.DataFrame,
    n_actual: int,
    *,
    flexible: pd.DataFrame | None = None,
    flexible_annual: pd.DataFrame | None = None,
    monte_carlo_result: MonteCarloResult | None = None,
    breakeven: Mapping[str, Any] | None = None,
    headcount: Any = None,
    headcount_active: bool = False,
    commentary: str | None = None,
    scenarios: Mapping[str, Mapping[str, Any]] | None = None,
    actuals_note: str = (
        "Sample simulated actuals (fake_actuals with a planted COGS overrun) - "
        "not real company data."
    ),
    period_label: str = "full year",
) -> bytes:
    """Build the manager workbook and return it as bytes.

    Every cell holds a value, never a formula, so no cell can show a formula
    error. Numbers are the same values the page shows.
    """
    if not runs:
        raise ValueError("No scenario runs to export.")
    if rolling_sources(n_actual) is None:  # validates n_actual
        raise ValueError("Closed months are invalid.")
    wb = Workbook()
    wb.remove(wb.active)
    wb.properties.title = "FP&A Forecast Engine - sample model"
    wb.properties.creator = "FP&A Forecast Engine (educational project)"

    # --- Read me -----------------------------------------------------------
    ws = wb.create_sheet("Read me")
    readme = [
        "FP&A Forecasting and Scenario Engine",
        "Educational, not investment advice.",
        SAMPLE_ASSUMPTIONS_NOTE,
        "",
        "Sheets",
        "Scenario summary: Revenue, Gross margin, EBIT, EBIT margin, Net income and Exit customers for each scenario.",
        "Worst / Base / Best monthly: the 12-month P&L for each scenario (monthly P&L per scenario).",
        "Drivers: every driver used for each scenario.",
        "Sensitivity: tornado table, annual EBIT change for a 10% move in one driver.",
        "Variance: budget vs actual by month and line (period: " + period_label + ").",
        "Flagged variances: only lines that miss budget in the wrong direction by more than 5%.",
        "Flexible budget: budgeted COGS and opex restated at actual revenue, split into volume and efficiency.",
        "Rolling forecast: actuals for " + str(int(n_actual)) + " closed months, budget for the rest.",
        "Monte Carlo: annual EBIT percentiles over growth, churn and ARPU.",
        "Break-even: first EBIT-positive month and customers needed.",
        "Headcount: headcount plan and whether it is active in fixed opex.",
        "",
        "Key formulas",
        "Customers_t = Customers_(t-1) x (1 + monthly growth - churn).",
        "ARPU_t = ARPU x (1 + price rise) from the price-rise month onward.",
        "Revenue_t = Customers_t x ARPU_t x Season_t; seasonality is normalised to average 1.0.",
        "COGS = Revenue x COGS%; Gross profit = Revenue - COGS.",
        "Opex = Fixed opex + Revenue x Variable opex%; fixed opex = fixed opex start x (1 + opex growth)^t, or the headcount plan when active.",
        "EBIT = Gross profit - Opex; Tax = max(EBIT, 0) x tax rate; Net income = EBIT - Tax.",
        "Variance = Actual - Budget; Variance % = (Actual - Budget) / Budget.",
        "Flexible COGS = Actual revenue x budgeted COGS%; volume = flexed - budget; efficiency = actual - flexed.",
        "",
        "Flags and thresholds",
        "A line is flagged only when it misses budget in the wrong direction by MORE than 5% (strictly greater).",
        "Higher revenue and profit are favourable; higher costs are unfavourable.",
        "Variance % is blank when the budget is zero.",
        "Tornado: each driver moved +10% and -10% alone around Base, ranked by the change in annual EBIT.",
        "The tornado covers monthly growth, churn, ARPU, COGS % and fixed opex growth. Starting customers is excluded because a 10% move equals a 10% ARPU move; tax does not change EBIT.",
        "Break-even: first month with EBIT above zero.",
        "",
        "Actuals note",
        actuals_note,
        "",
    ]
    if commentary:
        readme.extend(["Written commentary", commentary, ""])
    _text_rows(ws, readme)

    # --- Scenario summary --------------------------------------------------
    ws = wb.create_sheet("Scenario summary")
    _write_table(
        ws,
        summary,
        index=True,
        index_label="Scenario",
        money_cols=("Revenue", "EBIT", "Net income"),
        pct_cols=("Gross margin", "EBIT margin"),
        dec_cols=("Exit customers",),
        title="Scenario summary (sample assumptions, dollars)",
        subtitle=SAMPLE_ASSUMPTIONS_NOTE,
    )

    # --- Monthly P&L per scenario -----------------------------------------
    for name, frame in runs.items():
        sheet_name = f"{name} monthly"[:31]
        ws = wb.create_sheet(sheet_name)
        table = frame[[c for c in PNL_COLUMNS if c in frame.columns]].copy()
        _write_table(
            ws,
            table,
            index=True,
            index_label="Month",
            money_cols=("Revenue", "COGS", "Gross profit", "Opex", "EBIT", "Tax", "Net income"),
            dec_cols=("Customers",),
            title=f"{name} scenario - monthly P&L ($)",
            subtitle=SAMPLE_ASSUMPTIONS_NOTE,
        )

    # --- Drivers -----------------------------------------------------------
    ws = wb.create_sheet("Drivers")
    drivers_df = drivers_frame(scenarios)
    _write_table(
        ws,
        drivers_df,
        index=True,
        index_label="Scenario",
        money_cols=tuple(
            DRIVER_LABELS[k] for k in MONEY_DRIVERS if DRIVER_LABELS[k] in drivers_df.columns
        ),
        pct_cols=tuple(
            DRIVER_LABELS[k] for k in PERCENT_DRIVERS if DRIVER_LABELS[k] in drivers_df.columns
        ),
        int_cols=("Starting customers", "Price-rise month (1-12)"),
        title="Drivers by scenario",
    )

    # --- Sensitivity -------------------------------------------------------
    ws = wb.create_sheet("Sensitivity")
    _write_table(
        ws,
        sens,
        index=True,
        index_label="Driver",
        money_cols=tuple(str(c) for c in sens.columns),
        title="Tornado: change in annual EBIT for a 10% move in each driver ($)",
        subtitle=(
            "Ranked by largest absolute change. Positive = EBIT rises; negative = "
            f"EBIT falls. Top lever: {tornado_top_lever(sens)}."
        ),
    )

    # --- Variance ----------------------------------------------------------
    ws = wb.create_sheet("Variance")
    var_table = variance_table.copy()
    if "Favourable" in var_table.columns:
        var_table["Favourable"] = var_table["Favourable"].map(lambda x: "Yes" if bool(x) else "No")
    if "Month" in var_table.columns:
        var_table["Month"] = [str(m) for m in var_table["Month"]]
    _write_table(
        ws,
        var_table,
        money_cols=("Budget", "Actual", "Variance"),
        pct_cols=("Variance %",),
        title=f"Budget vs actual variance - {period_label} ($)",
        subtitle="Variance = Actual - Budget. Higher revenue is favourable; higher costs are unfavourable.",
    )

    # --- Flagged variances -------------------------------------------------
    ws = wb.create_sheet("Flagged variances")
    flag_table = flagged.copy()
    if "Favourable" in flag_table.columns:
        flag_table["Favourable"] = flag_table["Favourable"].map(lambda x: "Yes" if bool(x) else "No")
    if "Month" in flag_table.columns:
        flag_table["Month"] = [str(m) for m in flag_table["Month"]]
    if len(flag_table):
        _write_table(
            ws,
            flag_table,
            money_cols=("Budget", "Actual", "Variance"),
            pct_cols=("Variance %",),
            title=f"Exception flags - {period_label}: adverse misses above 5%",
            subtitle="Only lines that miss budget in the wrong direction by more than 5%.",
        )
    else:
        _write_table(
            ws,
            flag_table,
            money_cols=("Budget", "Actual", "Variance"),
            pct_cols=("Variance %",),
            title=f"Exception flags - {period_label}: adverse misses above 5%",
            subtitle="No lines missed budget in the wrong direction by more than 5%.",
        )

    # --- Flexible budget ---------------------------------------------------
    if flexible is not None and len(flexible):
        annual = flexible_annual if flexible_annual is not None else flexible_summary(flexible)
        ws = wb.create_sheet("Flexible budget")
        next_row = _write_table(
            ws,
            annual,
            money_cols=("Budget", "Flexed", "Actual", "Total variance", "Volume variance", "Efficiency variance"),
            title="Flexible budget - annual summary ($)",
            subtitle="Budgeted cost restated at actual revenue. Total variance = Volume + Efficiency.",
        )
        flex_monthly = flexible.copy()
        if "Month" in flex_monthly.columns:
            flex_monthly["Month"] = [str(m) for m in flex_monthly["Month"]]
        _write_table(
            ws,
            flex_monthly,
            start_row=next_row,
            money_cols=("Budget", "Flexed", "Actual", "Total variance", "Volume variance", "Efficiency variance"),
            title="Flexible budget - monthly detail ($)",
        )

    # --- Rolling forecast --------------------------------------------------
    ws = wb.create_sheet("Rolling forecast")
    roll = rolling[[c for c in PNL_COLUMNS if c in rolling.columns]].copy()
    roll.insert(0, "Basis", rolling_sources(n_actual))
    _write_table(
        ws,
        roll,
        index=True,
        index_label="Month",
        money_cols=("Revenue", "COGS", "Gross profit", "Opex", "EBIT", "Tax", "Net income"),
        dec_cols=("Customers",),
        title=f"Rolling forecast - {int(n_actual)} closed months actual, rest budget ($)",
        subtitle="Basis column shows Actual or Budget for each month.",
    )

    # --- Monte Carlo -------------------------------------------------------
    if monte_carlo_result is not None:
        ws = wb.create_sheet("Monte Carlo")
        mc = monte_carlo_result
        _write_key_values(
            ws,
            [
                ("Runs", mc.n, _INT_FMT),
                ("Seed", mc.seed, None),
                ("P10 annual EBIT", mc.p10, _MONEY_FMT),
                ("P50 annual EBIT", mc.p50, _MONEY_FMT),
                ("P90 annual EBIT", mc.p90, _MONEY_FMT),
                ("Mean annual EBIT", mc.mean, _MONEY_FMT),
                ("Probability of a loss", mc.probability_of_loss, _PCT_FMT),
            ],
            start_row=1,
        )

    # --- Break-even --------------------------------------------------------
    if breakeven is not None:
        ws = wb.create_sheet("Break-even")
        month = breakeven.get("month")
        month_text = (
            f"{month} (month {breakeven.get('month_number')})"
            if month is not None
            else "Not within 12 months"
        )
        rows: list[tuple[str, Any, str | None]] = [
            ("First EBIT-positive month", month_text, None),
            (
                "Customers needed to break even in that month",
                breakeven.get("customers_needed_at_turn")
                if breakeven.get("customers_needed_at_turn") is not None
                else "n/a",
                None,
            ),
            (
                "Customers in plan in that month",
                breakeven.get("customers_at_turn")
                if breakeven.get("customers_at_turn") is not None
                else "n/a",
                None,
            ),
            ("Customers needed to break even in month 12", breakeven.get("customers_needed_last"), _DEC_FMT),
            ("Customers in plan in month 12", breakeven.get("customers_last"), _DEC_FMT),
        ]
        # Format numeric rows with one decimal.
        ws = wb["Break-even"]
        for offset, text in enumerate(("Metric", "Value")):
            cell = ws.cell(row=1, column=1 + offset, value=text)
            cell.font = _HEADER_FONT
            cell.fill = _HEADER_FILL
            cell.border = _BORDER
        ws.column_dimensions["A"].width = 46
        ws.column_dimensions["B"].width = 32
        for i, (label, value, fmt) in enumerate(rows, start=2):
            a = ws.cell(row=i, column=1, value=label)
            b = ws.cell(row=i, column=2, value=_clean_value(value))
            a.font = _BODY_FONT
            b.font = _BODY_FONT
            a.border = _BORDER
            b.border = _BORDER
            if isinstance(b.value, (int, float)) and not isinstance(b.value, bool):
                b.number_format = fmt or _DEC_FMT
                b.alignment = Alignment(horizontal="right")

    # --- Headcount ---------------------------------------------------------
    ws = wb.create_sheet("Headcount")
    try:
        plan = (
            normalise_headcount_plan(headcount)
            if headcount is not None
            else normalise_headcount_plan(DEFAULT_HEADCOUNT)
        )
    except ValueError:
        plan = pd.DataFrame(columns=["role", "start_month", "monthly_salary", "count"])
    if len(plan):
        display = plan.rename(
            columns={
                "role": "Role",
                "start_month": "Start month",
                "monthly_salary": "Monthly salary",
                "count": "Count",
            }
        )
        next_row = _write_table(
            ws,
            display,
            money_cols=("Monthly salary",),
            int_cols=("Start month", "Count"),
            title="Headcount plan",
            subtitle=(
                "Active in fixed opex for this model."
                if headcount_active
                else "Not active for this model; fixed opex uses the fixed opex start driver. Turn the headcount switch on to use it."
            ),
        )
        if headcount_active:
            t = np.arange(N_MONTHS)
            growth = plan.copy()
            monthly = pd.DataFrame(index=MONTHS)
            monthly.index.name = "Month"
            for name, drivers in _copy_scenarios(scenarios).items():
                try:
                    monthly[name] = headcount_opex(
                        plan, salary_growth=float(drivers["opex_growth"])
                    )
                except (KeyError, ValueError, TypeError):
                    continue
            if len(monthly.columns):
                _write_table(
                    ws,
                    monthly,
                    start_row=next_row,
                    index=True,
                    index_label="Month",
                    money_cols=tuple(monthly.columns),
                    title="Fixed opex from the headcount plan ($)",
                )
    else:
        ws.cell(row=1, column=1, value="Headcount plan is empty.").font = _BODY_FONT

    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def export_excel(
    runs: Mapping[str, pd.DataFrame],
    summary: pd.DataFrame,
    sens: pd.DataFrame,
    variance_table: pd.DataFrame,
    flagged: pd.DataFrame,
    rolling: pd.DataFrame,
    n_actual: int,
    path: str | Path = "outputs/fpa_model.xlsx",
    **kwargs: Any,
) -> Path:
    """Write build_excel() to a file. Returns the path."""
    target = Path(path)
    if target.parent and str(target.parent) not in ("", "."):
        target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(
        build_excel(
            runs, summary, sens, variance_table, flagged, rolling, n_actual, **kwargs
        )
    )
    return target


# ---------------------------------------------------------------------------
# 14. Command-line sample run (python fpa.py)
# ---------------------------------------------------------------------------


def sample_outputs():
    """Run the full sample once and return every part (used by fpa.py and app)."""
    runs = run_scenarios()
    summary = scenario_summary(runs)
    sens = tornado()
    budget = runs["Base"]
    base_cogs = SAMPLE_SCENARIOS["Base"]["cogs_pct"]
    actual = fake_actuals(budget, cogs_pct=base_cogs)
    var = variance(budget, actual)
    flagged = flag_variances(var)
    flex = flexible_budget(budget, actual)
    flex_annual = flexible_summary(flex)
    rolling = rolling_forecast(budget, actual, 4, tax_rate=SAMPLE_SCENARIOS["Base"]["tax_rate"])
    commentary = write_commentary(var, flagged, flex)
    mc = monte_carlo(SAMPLE_SCENARIOS["Base"])
    be = breakeven_analysis(SAMPLE_SCENARIOS["Base"], budget)
    return {
        "runs": runs,
        "summary": summary,
        "sens": sens,
        "budget": budget,
        "actual": actual,
        "variance": var,
        "flagged": flagged,
        "flexible": flex,
        "flexible_annual": flex_annual,
        "rolling": rolling,
        "commentary": commentary,
        "monte_carlo": mc,
        "breakeven": be,
    }


def main() -> None:  # pragma: no cover - printed demo, tested via functions
    print("FP&A Forecasting and Scenario Engine - sample run")
    print(SAMPLE_ASSUMPTIONS_NOTE)
    out = sample_outputs()
    print("\nScenario summary (sample assumptions, dollars):")
    print(out["summary"].round(3).to_string())
    print("\nTornado: change in base-case annual EBIT for a 10% move in each driver ($):")
    print(out["sens"].round(0).to_string())
    print("Top lever:", tornado_top_lever(out["sens"]))
    print("\nBase budget vs sample simulated actuals, full year ($):")
    print(variance_totals(out["variance"]).round(2).to_string(index=False))
    flagged = out["flagged"]
    print("\nFlagged lines:", len(flagged), dict(flagged["Line"].value_counts()))
    print("\nFlexible budget, full year ($):")
    print(out["flexible_annual"].round(0).to_string(index=False))
    print("\nCommentary:", out["commentary"])
    roll = out["rolling"]
    print(
        "\nRolling forecast (4 closed months) annual revenue / EBIT:",
        f"{roll['Revenue'].sum():,.0f}",
        "/",
        f"{roll['EBIT'].sum():,.0f}",
    )
    mc = out["monte_carlo"]
    print(
        "\nMonte Carlo (2,000 runs): P10 "
        f"{mc.p10:,.0f}, P50 {mc.p50:,.0f}, P90 {mc.p90:,.0f}, "
        f"P(loss) {mc.probability_of_loss:.1%}"
    )
    be = out["breakeven"]
    print(
        f"Break-even: {be['month']} (month {be['month_number']}), "
        f"{be['customers_needed_at_turn']:,.0f} customers needed vs "
        f"{be['customers_at_turn']:,.0f} in plan"
    )
    path = export_excel(
        out["runs"],
        out["summary"],
        out["sens"],
        out["variance"],
        flagged,
        roll,
        4,
        "outputs/fpa_model.xlsx",
        flexible=out["flexible"],
        flexible_annual=out["flexible_annual"],
        monte_carlo_result=mc,
        breakeven=be,
        commentary=out["commentary"],
    )
    print("Excel written to", path)


if __name__ == "__main__":  # pragma: no cover
    main()
