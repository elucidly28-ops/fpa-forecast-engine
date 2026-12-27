"""FP&A Forecasting and Scenario Engine - pure calculation engine."""
from __future__ import annotations
import os
_HERE = os.path.dirname(os.path.abspath(__file__))
def _load(name):
    path = os.path.join(_HERE, name)
    with open(path, "r", encoding="utf-8") as f:
        code = f.read()
    exec(compile(code, path, "exec"), globals())
_load("_fpa_part1.py")
_load("_fpa_part2.py")
# ---------------------------------------------------------------------------
# 12. Auto-written commentary
# ---------------------------------------------------------------------------


def _money(value: float) -> str:
    return f"${abs(float(value)):,.0f}"


def _pct(value: float) -> str:
    if value is None or not np.isfinite(value):
        return "n/a"
    return f"{abs(float(value)):.1%}"


def write_commentary(
    variance_df: pd.DataFrame,
    flagged_df: pd.DataFrame | None,
    flexible: pd.DataFrame | None = None,
    *,
    period_label: str = "full year",
) -> str:
    """Write exactly three sentences: biggest variance, likely cause, action."""
    if variance_df is None or len(variance_df) == 0:
        raise ValueError("Commentary needs a variance table.")
    totals = variance_totals(variance_df)
    root = totals[totals["Line"].isin(["Revenue", "COGS", "Opex"])].copy()
    if root.empty:
        root = totals[totals["Line"] != "EBIT"].copy()
    if root.empty:
        raise ValueError("Commentary needs Revenue, COGS or Opex lines.")
    flagged = (
        flagged_df
        if isinstance(flagged_df, pd.DataFrame) and len(flagged_df) > 0
        else pd.DataFrame(columns=["Line"])
    )
    flagged_lines = set(flagged["Line"]) if "Line" in flagged.columns else set()
    adverse = root[root["Status"] == "Unfavourable"].copy()
    has_flag = len(flagged) > 0 and len(adverse) > 0

    if has_flag:
        pool = adverse[adverse["Line"].isin(flagged_lines)]
        if pool.empty:
            pool = adverse
        main = pool.loc[pool["Variance"].abs().idxmax()]
        line = str(main["Line"])
        variance_value = float(main["Variance"])
        actual_value = float(main["Actual"])
        budget_value = float(main["Budget"])
        pct_value = variance_value / budget_value if budget_value else np.nan
        direction = "above" if variance_value > 0 else "below"
        sentence_1 = (
            f"{line} is the largest adverse variance for the {period_label}: actual "
            f"{_money(actual_value)} vs budget {_money(budget_value)}, "
            f"{_money(variance_value)} ({_pct(pct_value)}) {direction} budget."
        )
    else:
        ranked = root.copy()
        ranked["_abs"] = ranked["Variance"].abs()
        main = ranked.loc[ranked["_abs"].idxmax()]
        line = str(main["Line"])
        variance_value = float(main["Variance"])
        actual_value = float(main["Actual"])
        budget_value = float(main["Budget"])
        pct_value = variance_value / budget_value if budget_value else np.nan
        direction = "above" if variance_value > 0 else "below"
        sentence_1 = (
            f"No line missed budget in the wrong direction by more than 5% for the "
            f"{period_label}; {line} is the largest move at {_money(variance_value)} "
            f"({_pct(pct_value)}) {direction} budget."
        )

    # Sentence 2: likely cause
    if not has_flag:
        sentence_2 = (
            "The flags show only small or favourable movements, so there is no "
            "revenue or cost exception to explain from the threshold alone."
        )
    elif line in ("COGS", "Opex") and isinstance(flexible, pd.DataFrame) and len(flexible):
        summary = flexible_summary(flexible)
        match = summary[summary["Line"] == line]
        if len(match):
            row = match.iloc[0]
            volume = float(row["Volume variance"])
            efficiency = float(row["Efficiency variance"])
            total = float(row["Total variance"])
            if abs(efficiency) >= abs(volume):
                sentence_2 = (
                    "The flexible budget points to a cost-efficiency gap: only "
                    f"{_money(volume)} of the {_money(total)} total variance is "
                    f"explained by sales volume, while {_money(efficiency)} comes "
                    "from a different cost rate or spending level than the plan."
                )
            else:
                sentence_2 = (
                    "The flexible budget shows the miss is mostly volume-driven: "
                    f"{_money(volume)} of the {_money(total)} total variance follows "
                    f"actual revenue, and only {_money(efficiency)} is an efficiency "
                    "or spending gap."
                )
        else:
            sentence_2 = (
                "The flexible budget has no row for this line, so the flag shows the "
                "size of the miss rather than its cause."
            )
    elif line == "COGS":
        sentence_2 = (
            "COGS misses can come from higher sales volume, supplier price rises, "
            "product mix or waste, and the flag alone does not separate them."
        )
    elif line == "Opex":
        sentence_2 = (
            "Opex misses can come from hiring timing, higher fixed costs or variable "
            "spend growing with revenue, and the flag alone does not separate them."
        )
    elif line == "Revenue":
        sentence_2 = (
            "Revenue misses usually come from lower customer numbers, higher churn, "
            "discounting or a late price rise, and the flag alone does not separate "
            "those causes."
        )
    else:
        sentence_2 = (
            "This line is driven by the lines above it, so the flag shows the size "
            "of the miss rather than an independent cause."
        )

    # Sentence 3: action
    actions = {
        "COGS": (
            "Action: review supplier prices and unit costs against the budgeted COGS "
            "rate, separate volume from efficiency, and agree a corrective plan "
            "before the next close."
        ),
        "Opex": (
            "Action: review hiring timing and fixed spending, check variable cost per "
            "revenue dollar, and agree a corrective plan before the next close."
        ),
        "Revenue": (
            "Action: review customer growth, churn, discounting and the timing of the "
            "price rise, then update the forecast for the next close."
        ),
    }
    if not has_flag:
        sentence_3 = (
            "Action: keep monitoring the largest drivers and refresh the forecast at "
            "the next close."
        )
    else:
        sentence_3 = actions.get(
            line,
            "Action: trace the miss back to the revenue and cost lines, then update "
            "the forecast for the next close.",
        )
    return f"{sentence_1} {sentence_2} {sentence_3}"



_load("_fpa_part3.py")
