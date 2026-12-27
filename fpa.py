"""FP&A Forecasting and Scenario Engine - pure calculation engine.

Project 3 from "3 Finance Projects for Your Resume: Complete Build Guide".

All maths lives in this module and has no UI or network code, so pytest can
run offline. The Streamlit page (app.py) only collects inputs, calls these
functions and displays the results.

The default drivers are SAMPLE ASSUMPTIONS for a generic subscription
business. They are not a real company and not a benchmark.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

N_MONTHS = 12
MONTHS = pd.period_range("2027-01", periods=N_MONTHS, freq="M")

# Monthly demand shape. Normalised to average exactly 1.0 before use, so it
# moves revenue between months and never changes the annual total.
RAW_SEASONALITY = np.array(
    [0.85, 0.85, 0.95, 1.00, 1.00, 1.05, 1.00, 0.95, 1.05, 1.10, 1.15, 1.25],
    dtype=float,
)

SAMPLE_ASSUMPTIONS_NOTE = (
    "Sample assumptions: the default drivers are illustrative only. "
    "They are not a real company, a benchmark or investment advice."
)

DRIVER_KEYS = (
    "start_customers",
    "monthly_growth",
    "churn",
    "arpu",
    "price_rise",
    "price_rise_month",
    "cogs_pct",
    "fixed_opex_start",
    "opex_growth",
    "variable_opex_pct",
    "tax_rate",
)

DRIVER_LABELS = {
    "start_customers": "Starting customers",
    "monthly_growth": "Monthly growth",
    "churn": "Monthly churn",
    "arpu": "ARPU (revenue per customer per month)",
    "price_rise": "Price rise",
    "price_rise_month": "Price-rise month (1-12)",
    "cogs_pct": "COGS (% of revenue)",
    "fixed_opex_start": "Fixed opex, month 1",
    "opex_growth": "Fixed opex growth (monthly)",
    "variable_opex_pct": "Variable opex (% of revenue)",
    "tax_rate": "Tax rate",
}

PERCENT_DRIVERS = frozenset(
    {
        "monthly_growth",
        "churn",
        "price_rise",
        "cogs_pct",
        "opex_growth",
        "variable_opex_pct",
        "tax_rate",
    }
)
MONEY_DRIVERS = frozenset({"arpu", "fixed_opex_start"})

# Three consistent sets of sample drivers. Each scenario is a full dict.
SAMPLE_SCENARIOS: dict[str, dict[str, float]] = {
    "Worst": dict(
        start_customers=1000.0,
        monthly_growth=0.010,
        churn=0.030,
        arpu=48.0,
        price_rise=0.00,
        price_rise_month=7,
        cogs_pct=0.34,
        fixed_opex_start=28_000.0,
        opex_growth=0.010,
        variable_opex_pct=0.12,
        tax_rate=0.21,
    ),
    "Base": dict(
        start_customers=1000.0,
        monthly_growth=0.030,
        churn=0.020,
        arpu=50.0,
        price_rise=0.03,
        price_rise_month=7,
        cogs_pct=0.30,
        fixed_opex_start=28_000.0,
        opex_growth=0.008,
        variable_opex_pct=0.12,
        tax_rate=0.21,
    ),
    "Best": dict(
        start_customers=1000.0,
        monthly_growth=0.050,
        churn=0.015,
        arpu=52.0,
        price_rise=0.05,
        price_rise_month=7,
        cogs_pct=0.28,
        fixed_opex_start=28_000.0,
        opex_growth=0.008,
        variable_opex_pct=0.12,
        tax_rate=0.21,
    ),
}
SCENARIO_ORDER = ("Worst", "Base", "Best")

# Monthly P&L lines shown on screen and in the monthly export sheets.
PNL_COLUMNS = [
    "Customers",
    "Revenue",
    "COGS",
    "Gross profit",
    "Opex",
    "EBIT",
    "Tax",
    "Net income",
]
# Extra columns kept in forecast() output so flexible budgets and exports work.
FORECAST_COLUMNS = [
    "Customers",
    "Revenue",
    "COGS",
    "Gross profit",
    "Fixed opex",
    "Variable opex",
    "Opex",
    "EBIT",
    "Tax",
    "Net income",
]

INCOME_LINES = frozenset({"Revenue", "Gross profit", "EBIT", "Net income"})
COST_LINES = frozenset({"COGS", "Opex", "Tax", "Fixed opex", "Variable opex"})
DEFAULT_VARIANCE_LINES = ("Revenue", "COGS", "Opex", "EBIT")
ACTUAL_COLUMNS = ("Revenue", "COGS", "Opex", "EBIT")

FLAG_THRESHOLD = 0.05  # exception flag: adverse miss strictly above 5%
TORNADO_DRIVERS = ("monthly_growth", "churn", "arpu", "cogs_pct", "opex_growth")
SEASONALITY_TOL = 1e-9
MONTE_CARLO_RUNS = 2000
MONTE_CARLO_SEED = 42
MONTE_CARLO_GROWTH_SD = 0.005  # 0.5 percentage point on monthly growth
MONTE_CARLO_CHURN_SD = 0.005  # 0.5 percentage point on monthly churn
MONTE_CARLO_ARPU_SD = 2.0  # $2 on monthly ARPU

# Default headcount plan (only used when the headcount switch is on).
DEFAULT_HEADCOUNT: list[dict[str, Any]] = [
    {"Role": "Engineering", "Start month": 1, "Monthly salary": 9000.0, "Count": 2},
    {"Role": "Sales", "Start month": 1, "Monthly salary": 6000.0, "Count": 1},
    {"Role": "Customer success", "Start month": 1, "Monthly salary": 4000.0, "Count": 1},
    {"Role": "Support hire", "Start month": 7, "Monthly salary": 3500.0, "Count": 1},
    {"Role": "Marketing hire", "Start month": 10, "Monthly salary": 4500.0, "Count": 1},
]


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def _copy_scenarios(scenarios: Mapping[str, Mapping[str, Any]] | None = None):
    source = SAMPLE_SCENARIOS if scenarios is None else scenarios
    if not source:
        raise ValueError("At least one scenario is needed.")
    return {str(name): dict(drivers) for name, drivers in source.items()}


def _number(drivers: Mapping[str, Any], key: str) -> float:
    if key not in drivers:
        raise ValueError(f"Driver '{key}' is missing. Add every driver to the scenario.")
    value = drivers[key]
    if isinstance(value, bool):
        raise ValueError(f"Driver '{key}' must be a number, not true/false.")
    try:
        out = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"Driver '{key}' must be a number; got {value!r}.") from None
    if not np.isfinite(out):
        raise ValueError(f"Driver '{key}' must be a finite number; got {value!r}.")
    return out


def _month_index(months: Any) -> pd.PeriodIndex:
    if isinstance(months, pd.PeriodIndex):
        return months
    try:
        return pd.PeriodIndex(months, freq="M")
    except Exception as exc:  # pragma: no cover - defensive
        raise ValueError(f"Could not read the months: {exc}") from None


def _season_weights(seasonality: Sequence[float] | None) -> np.ndarray:
    raw = RAW_SEASONALITY if seasonality is None else seasonality
    weights, _ = normalise_seasonality(raw)
    return weights


# ---------------------------------------------------------------------------
# 1. Seasonality
# ---------------------------------------------------------------------------


def normalise_seasonality(
    weights: Sequence[float] | np.ndarray,
) -> tuple[np.ndarray, bool]:
    """Normalise 12 monthly weights so they average exactly 1.0.

    Returns (normalised_weights, was_normalised). Raises ValueError when the
    weights are not 12 positive finite numbers.
    """
    w = np.asarray(weights, dtype=float)
    if w.ndim != 1:
        w = w.ravel()
    if w.size != N_MONTHS:
        raise ValueError(
            f"Seasonality needs exactly {N_MONTHS} monthly weights; got {w.size}."
        )
    if not np.all(np.isfinite(w)):
        raise ValueError("Seasonality weights must all be finite numbers.")
    if np.any(w <= 0):
        raise ValueError("Seasonality weights must all be greater than zero.")
    mean = float(w.mean())
    was_normalised = abs(mean - 1.0) > SEASONALITY_TOL
    out = w / mean
    # Remove tiny floating drift so the mean lands on 1.0 to machine precision.
    out = out * (N_MONTHS / out.sum())
    return out, was_normalised


def seasonality_report(weights: Sequence[float] | np.ndarray) -> dict[str, Any]:
    """Normalise weights and return a plain message for the page."""
    raw = np.asarray(weights, dtype=float).ravel()
    normalised, was = normalise_seasonality(raw)
    raw_mean = float(raw.mean())
    if was:
        message = (
            f"Raw weights average {raw_mean:.3f}, so they were normalised to average "
            "1.000. Seasonality moves revenue between months; it never changes the "
            "annual total."
        )
    else:
        message = "Weights already average 1.000. No normalisation was needed."
    return {
        "weights": normalised,
        "raw_mean": raw_mean,
        "normalised": was,
        "message": message,
    }


# ---------------------------------------------------------------------------
# 2. Driver validation
# ---------------------------------------------------------------------------


def validate_drivers(
    drivers: Mapping[str, Any], *, allow_shrinking: bool = True
) -> None:
    """Raise ValueError for invalid drivers.

    Churn above growth is allowed by default and reported by driver_warnings(),
    because a contraction (shrinking customers) is a valid Worst scenario and
    the guide's sample Worst case uses one. Call with allow_shrinking=False to
    reject it as an error.
    """
    if not isinstance(drivers, Mapping):
        raise ValueError("A scenario must be a dictionary of drivers.")
    start = _number(drivers, "start_customers")
    growth = _number(drivers, "monthly_growth")
    churn = _number(drivers, "churn")
    arpu = _number(drivers, "arpu")
    price_rise = _number(drivers, "price_rise")
    month_raw = _number(drivers, "price_rise_month")
    cogs = _number(drivers, "cogs_pct")
    fixed = _number(drivers, "fixed_opex_start")
    opex_growth = _number(drivers, "opex_growth")
    variable = _number(drivers, "variable_opex_pct")
    tax = _number(drivers, "tax_rate")

    if start <= 0:
        raise ValueError("Start customers must be greater than zero.")
    if growth < 0:
        raise ValueError("Monthly growth cannot be negative. Use 0 for no growth.")
    if growth >= 1:
        raise ValueError("Monthly growth must be below 100% per month (less than 1.0).")
    if churn < 0:
        raise ValueError("Churn cannot be negative. Use 0 for no churn.")
    if churn >= 1:
        raise ValueError("Churn must be below 100% per month (less than 1.0).")
    if churn > growth and not allow_shrinking:
        raise ValueError(
            f"Churn ({churn:.1%}) is above monthly growth ({growth:.1%}): customers "
            "shrink every month. Raise growth, lower churn, or allow a contraction "
            "scenario."
        )
    if arpu <= 0:
        raise ValueError("ARPU must be greater than zero.")
    if not (-1.0 < price_rise <= 5.0):
        raise ValueError("Price rise must be above -100% and at most 500%.")
    if abs(month_raw - round(month_raw)) > 1e-9:
        raise ValueError(
            f"Price-rise month must be a whole number from 1 to {N_MONTHS}; "
            f"got {month_raw}."
        )
    if not (1 <= int(round(month_raw)) <= N_MONTHS):
        raise ValueError(
            f"Price-rise month must be from 1 to {N_MONTHS}; got {int(round(month_raw))}."
        )
    if not (0.0 <= cogs <= 1.0):
        raise ValueError("COGS % must be between 0 and 1 (0% to 100% of revenue).")
    if fixed <= 0:
        raise ValueError("Fixed opex start must be greater than zero.")
    if not (-0.99 <= opex_growth < 1.0):
        raise ValueError(
            "Monthly fixed-opex growth must be between -99% and below 100%."
        )
    if not (0.0 <= variable <= 1.0):
        raise ValueError(
            "Variable opex % must be between 0 and 1 (0% to 100% of revenue)."
        )
    if not (0.0 <= tax <= 1.0):
        raise ValueError("Tax rate must be between 0 and 1 (0% to 100%).")


def driver_warnings(drivers: Mapping[str, Any]) -> list[str]:
    """Visible warnings for valid-but-notable driver combinations."""
    warnings: list[str] = []
    try:
        growth = float(drivers["monthly_growth"])
        churn = float(drivers["churn"])
        cogs = float(drivers["cogs_pct"])
        variable = float(drivers["variable_opex_pct"])
        arpu = float(drivers["arpu"])
        price_rise = float(drivers["price_rise"])
    except (KeyError, TypeError, ValueError):
        return warnings
    if churn > growth:
        warnings.append(
            f"Churn ({churn:.1%}) is above monthly growth ({growth:.1%}). Customers "
            f"shrink by {churn - growth:.1%} a month. Check that this contraction is "
            "intended."
        )
    if cogs + variable >= 1.0:
        warnings.append(
            f"COGS ({cogs:.0%}) plus variable opex ({variable:.0%}) is "
            f"{cogs + variable:.0%} of revenue. Each extra revenue dollar loses money "
            "before fixed costs."
        )
    if price_rise > 0 and arpu > 0 and price_rise >= 0.5:
        warnings.append(
            f"A {price_rise:.0%} price rise is large; check that churn will not rise "
            "with it. This model does not link price rises to churn."
        )
    return warnings


# ---------------------------------------------------------------------------
# 3. Headcount plan
# ---------------------------------------------------------------------------


def _norm_key(name: Any) -> str:
    return str(name).strip().lower().replace("-", "_").replace(" ", "_")


_HEADCOUNT_ALIASES = {
    "role": {"role", "name", "title", "position"},
    "start_month": {"start_month", "month", "hire_month"},
    "monthly_salary": {"monthly_salary", "salary", "salary_monthly", "monthly_cost"},
    "count": {"count", "headcount", "people", "number"},
}


def normalise_headcount_plan(
    plan: Any, n_months: int = N_MONTHS
) -> pd.DataFrame:
    """Validate a headcount plan and return canonical columns.

    Accepts a DataFrame or a list of dicts with role, start month (1 to 12),
    monthly salary and count. Raises ValueError on bad input.
    """
    if plan is None:
        raise ValueError("Headcount plan is empty. Add at least one role.")
    if isinstance(plan, pd.DataFrame):
        df = plan.copy()
    elif isinstance(plan, (list, tuple)):
        if len(plan) == 0:
            raise ValueError("Headcount plan is empty. Add at least one role.")
        df = pd.DataFrame(list(plan))
    else:
        raise ValueError("Headcount plan must be a table or a list of rows.")
    if df.empty:
        raise ValueError("Headcount plan is empty. Add at least one role.")
    df = df.dropna(how="all")
    if df.empty:
        raise ValueError("Headcount plan is empty. Add at least one role.")

    lowered = {_norm_key(c): c for c in df.columns}
    renamed: dict[str, str] = {}
    for canonical, aliases in _HEADCOUNT_ALIASES.items():
        for alias in aliases:
            if alias in lowered:
                renamed[lowered[alias]] = canonical
                break
    df = df.rename(columns=renamed)
    for required in ("start_month", "monthly_salary"):
        if required not in df.columns:
            label = required.replace("_", " ")
            raise ValueError(
                f"Headcount plan is missing the '{label}' column. Expected columns: "
                "role, start month, monthly salary, count."
            )
    if "role" not in df.columns:
        df["role"] = [f"Role {i + 1}" for i in range(len(df))]
    if "count" not in df.columns:
        df["count"] = 1

    rows: list[dict[str, Any]] = []
    for pos, (_, row) in enumerate(df.iterrows(), start=1):
        role = row["role"]
        role_text = (
            str(role).strip()
            if pd.notna(role) and str(role).strip() != ""
            else f"Role {pos}"
        )
        if pd.isna(row["start_month"]) or pd.isna(row["monthly_salary"]):
            raise ValueError(f"Headcount row {pos} ({role_text}) has a missing value.")
        try:
            month_val = float(row["start_month"])
            salary_val = float(row["monthly_salary"])
            count_val = float(row["count"])
        except (TypeError, ValueError):
            raise ValueError(
                f"Headcount row {pos} ({role_text}) must use numbers for start month, "
                "salary and count."
            ) from None
        if not np.isfinite(month_val) or abs(month_val - round(month_val)) > 1e-9:
            raise ValueError(
                f"Headcount row {pos} ({role_text}): start month must be a whole "
                f"number from 1 to {n_months}."
            )
        start_month = int(round(month_val))
        if not (1 <= start_month <= n_months):
            raise ValueError(
                f"Headcount row {pos} ({role_text}): start month must be from 1 to "
                f"{n_months}; got {start_month}."
            )
        if not np.isfinite(salary_val) or salary_val <= 0:
            raise ValueError(
                f"Headcount row {pos} ({role_text}): monthly salary must be greater "
                "than zero."
            )
        if not np.isfinite(count_val) or count_val < 1 or abs(count_val - round(count_val)) > 1e-9:
            raise ValueError(
                f"Headcount row {pos} ({role_text}): count must be a whole number of "
                "at least 1."
            )
        rows.append(
            {
                "role": role_text,
                "start_month": start_month,
                "monthly_salary": salary_val,
                "count": int(round(count_val)),
            }
        )
    out = pd.DataFrame(rows, columns=["role", "start_month", "monthly_salary", "count"])
    if out.empty:
        raise ValueError("Headcount plan is empty. Add at least one role.")
    return out


def headcount_opex(
    plan: Any, n: int = N_MONTHS, salary_growth: float = 0.0
) -> np.ndarray:
    """Monthly fixed cost from a headcount plan.

    Each role costs count x monthly salary from its start month to month n.
    Salaries grow at salary_growth from month 1 (the scenario's opex_growth).
    """
    if not np.isfinite(salary_growth) or not (-0.99 <= salary_growth < 1.0):
        raise ValueError("Salary growth must be between -99% and below 100%.")
    table = normalise_headcount_plan(plan, n_months=n)
    t = np.arange(n, dtype=float)
    growth = (1.0 + salary_growth) ** t
    total = np.zeros(n, dtype=float)
    for row in table.itertuples(index=False):
        active = (t + 1) >= row.start_month
        total += row.count * row.monthly_salary * growth * active
    if not np.isfinite(total).all() or total.sum() <= 0:
        raise ValueError(
            "Headcount plan produces zero fixed cost. Add a salary or turn the "
            "headcount plan off."
        )
    return total


# ---------------------------------------------------------------------------
# 4. Monthly forecast
# ---------------------------------------------------------------------------


def forecast(
    drivers: Mapping[str, Any],
    months: Any = MONTHS,
    seasonality: Sequence[float] | None = None,
    headcount: Any = None,
    *,
    allow_shrinking: bool = True,
) -> pd.DataFrame:
    """Build the monthly P&L for one scenario from its drivers.

    Customers_t = Customers_{t-1} x (1 + growth - churn)
    ARPU_t      = ARPU x (1 + price_rise) from the price-rise month onward
    Revenue_t   = Customers_t x ARPU_t x Season_t
    COGS_t      = Revenue_t x COGS%
    Opex_t      = Fixed_t + Revenue_t x Variable%
    EBIT_t      = Revenue_t - COGS_t - Opex_t  (= Gross profit_t - Opex_t)
    Tax_t       = max(EBIT_t, 0) x tax rate
    Net income  = EBIT_t - Tax_t
    """
    validate_drivers(drivers, allow_shrinking=allow_shrinking)
    idx = _month_index(months)
    n = len(idx)
    if n == 0:
        raise ValueError("The forecast needs at least one month.")
    season = _season_weights(seasonality)
    if season.size != n:
        raise ValueError(
            f"Seasonality has {season.size} weights but the forecast has {n} months."
        )
    d = {key: _number(drivers, key) for key in DRIVER_KEYS}
    t = np.arange(n)

    customers = np.empty(n, dtype=float)
    c = d["start_customers"]
    for i in range(n):
        c = c * (1.0 + d["monthly_growth"] - d["churn"])
        customers[i] = c

    rise_from = int(round(d["price_rise_month"])) - 1
    arpu_t = d["arpu"] * (1.0 + d["price_rise"] * (t >= rise_from))
    revenue = customers * arpu_t * season
    cogs = revenue * d["cogs_pct"]
    gross_profit = revenue - cogs

    if headcount is not None:
        fixed = headcount_opex(headcount, n=n, salary_growth=d["opex_growth"])
    else:
        fixed = d["fixed_opex_start"] * (1.0 + d["opex_growth"]) ** t
    variable = revenue * d["variable_opex_pct"]
    opex = fixed + variable
    ebit = gross_profit - opex
    tax = np.maximum(ebit, 0.0) * d["tax_rate"]
    net_income = ebit - tax

    out = pd.DataFrame(
        {
            "Customers": customers,
            "Revenue": revenue,
            "COGS": cogs,
            "Gross profit": gross_profit,
            "Fixed opex": fixed,
            "Variable opex": variable,
            "Opex": opex,
            "EBIT": ebit,
            "Tax": tax,
            "Net income": net_income,
        },
        index=idx,
    )
    out.index.name = "Month"
    return out[FORECAST_COLUMNS]


def run_scenarios(
    scenarios: Mapping[str, Mapping[str, Any]] | None = None,
    months: Any = MONTHS,
    seasonality: Sequence[float] | None = None,
    headcount: Any = None,
    *,
    allow_shrinking: bool = True,
) -> dict[str, pd.DataFrame]:
    """Run every scenario through forecast(). Returns {name: monthly P&L}."""
    scen = _copy_scenarios(scenarios)
    runs: dict[str, pd.DataFrame] = {}
    for name, drivers in scen.items():
        try:
            runs[name] = forecast(
                drivers,
                months=months,
                seasonality=seasonality,
                headcount=headcount,
                allow_shrinking=allow_shrinking,
            )
        except ValueError as exc:
            raise ValueError(f"Scenario '{name}': {exc}") from None
    return runs


def scenario_summary(runs: Mapping[str, pd.DataFrame]) -> pd.DataFrame:
    """Worst/Base/Best summary: revenue, margins, EBIT, net income, exit customers."""
    if not runs:
        raise ValueError("No scenario runs to summarise.")
    order = [k for k in SCENARIO_ORDER if k in runs] + [
        k for k in runs if k not in SCENARIO_ORDER
    ]
    rows: dict[str, dict[str, float]] = {}
    for name in order:
        f = runs[name]
        for col in ("Revenue", "Gross profit", "EBIT", "Net income", "Customers"):
            if col not in f.columns:
                raise ValueError(f"Monthly P&L is missing column '{col}'.")
        revenue = float(f["Revenue"].sum())
        gross = float(f["Gross profit"].sum())
        ebit = float(f["EBIT"].sum())
        rows[name] = {
            "Revenue": revenue,
            "Gross margin": gross / revenue if revenue else np.nan,
            "EBIT": ebit,
            "EBIT margin": ebit / revenue if revenue else np.nan,
            "Net income": float(f["Net income"].sum()),
            "Exit customers": float(f["Customers"].iloc[-1]),
        }
    out = pd.DataFrame.from_dict(rows, orient="index")
    out = out[
        [
            "Revenue",
            "Gross margin",
            "EBIT",
            "EBIT margin",
            "Net income",
            "Exit customers",
        ]
    ]
    out.index.name = "Scenario"
    return out


def drivers_frame(
    scenarios: Mapping[str, Mapping[str, Any]] | None = None,
) -> pd.DataFrame:
    """Scenarios as rows and drivers as labelled columns (for export/display)."""
    scen = _copy_scenarios(scenarios)
    rows: dict[str, dict[str, float]] = {}
    for name, drivers in scen.items():
        rows[name] = {
            DRIVER_LABELS[key]: float(drivers[key])
            for key in DRIVER_KEYS
            if key in drivers
        }
    out = pd.DataFrame.from_dict(rows, orient="index")
    out.index.name = "Scenario"
    return out


# ---------------------------------------------------------------------------
# 5. Tornado sensitivity
# ---------------------------------------------------------------------------

_TORNADO_BOUNDS = {
    "monthly_growth": (0.0, 0.999),
    "churn": (0.0, 0.999),
    "arpu": (1e-9, None),
    "cogs_pct": (0.0, 1.0),
    "opex_growth": (-0.99, 0.999),
}


def _bump_driver(key: str, value: float) -> float:
    lo, hi = _TORNADO_BOUNDS[key]
    out = float(value)
    if lo is not None:
        out = max(out, lo)
    if hi is not None:
        out = min(out, hi)
    return out


def tornado(
    base_key: str = "Base",
    bump: float = 0.10,
    metric: str = "EBIT",
    scenarios: Mapping[str, Mapping[str, Any]] | None = None,
    seasonality: Sequence[float] | None = None,
    headcount: Any = None,
) -> pd.DataFrame:
    """Move each driver +bump and -bump alone around Base; rank by annual effect.

    Returns a table indexed by driver with columns '-10%' and '+10%' (the
    change in the annual metric against Base). Ranked by largest absolute move.
    """
    scen = _copy_scenarios(scenarios)
    if base_key not in scen:
        raise ValueError(
            f"Unknown base scenario '{base_key}'. Choose one of: {', '.join(scen)}."
        )
    if metric not in ("EBIT", "Net income", "Revenue"):
        raise ValueError("Tornado metric must be EBIT, Net income or Revenue.")
    if not np.isfinite(bump) or bump <= 0 or bump >= 1:
        raise ValueError(
            "Tornado bump must be between 0 and 1 (for example 0.10 for 10%)."
        )
    base = scen[base_key]
    base_metric = float(
        forecast(base, seasonality=seasonality, headcount=headcount)[metric].sum()
    )
    down_label = f"-{bump:.0%}"
    up_label = f"+{bump:.0%}"
    out: dict[str, list[float]] = {}
    for key in TORNADO_DRIVERS:
        row: list[float] = []
        for factor in (1.0 - bump, 1.0 + bump):
            bumped = dict(base)
            bumped[key] = _bump_driver(key, float(base[key]) * factor)
            result = forecast(bumped, seasonality=seasonality, headcount=headcount)
            row.append(float(result[metric].sum()) - base_metric)
        out[key] = row
    table = pd.DataFrame.from_dict(out, orient="index", columns=[down_label, up_label])
    table.index.name = "Driver"
    ranking = table.abs().max(axis=1).sort_values(ascending=False, kind="stable")
    return table.loc[ranking.index]


def tornado_top_lever(table: pd.DataFrame) -> str:
    """Name of the driver with the largest absolute swing in the tornado."""
    if table is None or len(table) == 0:
        raise ValueError("Tornado table is empty.")
    return str(table.index[0])


# ---------------------------------------------------------------------------
# 6. Budget vs actual variance
# ---------------------------------------------------------------------------


def variance(
    budget: pd.DataFrame,
    actual: pd.DataFrame,
    lines: Sequence[str] = DEFAULT_VARIANCE_LINES,
) -> pd.DataFrame:
    """Variance = Actual - Budget with line-specific favourable logic.

    Higher revenue and profit are favourable. Higher costs are unfavourable.
    Variance % is blank (NaN) when budget is zero.
    """
    if not isinstance(budget, pd.DataFrame) or not isinstance(actual, pd.DataFrame):
        raise ValueError("Budget and actuals must be tables (DataFrames).")
    lines = tuple(lines)
    if not lines:
        raise ValueError("Choose at least one line to compare.")
    missing_budget = [ln for ln in lines if ln not in budget.columns]
    missing_actual = [ln for ln in lines if ln not in actual.columns]
    if missing_budget or missing_actual:
        parts = []
        if missing_budget:
            parts.append(f"budget is missing {', '.join(missing_budget)}")
        if missing_actual:
            parts.append(f"actuals are missing {', '.join(missing_actual)}")
        raise ValueError("Cannot calculate variance: " + "; ".join(parts) + ".")
    if len(budget) == 0 or len(actual) == 0:
        raise ValueError("No months to compare.")
    if len(budget) != len(actual):
        raise ValueError(
            "Budget and actuals must cover the same months: budget has "
            f"{len(budget)} rows, actuals have {len(actual)} rows."
        )
    if not budget.index.equals(actual.index):
        raise ValueError(
            "Budget and actuals must use the same month index (one row per month, "
            "in order)."
        )

    frames: list[pd.DataFrame] = []
    for line in lines:
        try:
            b = pd.to_numeric(budget[line], errors="raise").astype(float)
            a = pd.to_numeric(actual[line], errors="raise").astype(float)
        except (TypeError, ValueError):
            raise ValueError(f"Line '{line}' contains a non-numeric value.") from None
        if b.isna().any() or a.isna().any():
            raise ValueError(f"Line '{line}' contains a missing value.")
        if not (np.isfinite(b).all() and np.isfinite(a).all()):
            raise ValueError(f"Line '{line}' contains a non-finite value.")
        diff = a - b
        is_cost = line in COST_LINES
        fav = (diff < 0) if is_cost else (diff > 0)
        status = np.where(
            np.isclose(diff.to_numpy(dtype=float), 0.0, atol=1e-9),
            "On budget",
            np.where(fav.to_numpy(), "Favourable", "Unfavourable"),
        )
        var_pct = diff / b.where(b != 0, np.nan)
        frames.append(
            pd.DataFrame(
                {
                    "Month": list(budget.index),
                    "Line": line,
                    "Budget": b.to_numpy(dtype=float),
                    "Actual": a.to_numpy(dtype=float),
                    "Variance": diff.to_numpy(dtype=float),
                    "Variance %": var_pct.to_numpy(dtype=float),
                    "Favourable": fav.to_numpy(dtype=bool),
                    "Status": status,
                }
            )
        )
    return pd.concat(frames, ignore_index=True)


def variance_totals(v: pd.DataFrame) -> pd.DataFrame:
    """Sum a monthly variance table to one row per line."""
    if v is None or len(v) == 0:
        raise ValueError("Variance table is empty.")
    rows: list[dict[str, Any]] = []
    for line in pd.unique(v["Line"]):
        sub = v[v["Line"] == line]
        budget = float(sub["Budget"].sum())
        actual = float(sub["Actual"].sum())
        diff = actual - budget
        is_cost = line in COST_LINES
        if np.isclose(diff, 0.0, atol=1e-9):
            status, fav = "On budget", False
        else:
            fav = (diff < 0) if is_cost else (diff > 0)
            status = "Favourable" if fav else "Unfavourable"
        rows.append(
            {
                "Line": line,
                "Budget": budget,
                "Actual": actual,
                "Variance": diff,
                "Variance %": (diff / budget) if budget != 0 else np.nan,
                "Favourable": bool(fav),
                "Status": status,
            }
        )
    return pd.DataFrame(rows)


def flag_variances(v: pd.DataFrame, threshold: float = FLAG_THRESHOLD) -> pd.DataFrame:
    """Management by exception: rows that miss budget in the wrong direction by
    strictly more than the threshold (default 5%)."""
    if not np.isfinite(threshold) or threshold < 0 or threshold >= 1:
        raise ValueError(
            "Flag threshold must be between 0 and 1 (for example 0.05 for 5%)."
        )
    if v is None:
        raise ValueError("Variance table is missing.")
    if len(v) == 0:
        return v.copy()
    for col in ("Status", "Variance %", "Variance", "Line"):
        if col not in v.columns:
            raise ValueError(f"Variance table is missing column '{col}'.")
    pct = pd.to_numeric(v["Variance %"], errors="coerce").abs()
    # The tiny tolerance keeps an exact 5.0% miss inside the threshold when
    # floating-point arithmetic makes it 0.050000000000000044.
    mask = (v["Status"] == "Unfavourable") & pct.notna() & (pct > threshold + 1e-9)
    return v.loc[mask].reset_index(drop=True)


# ---------------------------------------------------------------------------
# 7. Simulated actuals and actuals validation
# ---------------------------------------------------------------------------


def fake_actuals(
    budget: pd.DataFrame,
    seed: int = 3,
    cogs_pct: float = 0.30,
    overrun: float = 0.12,
    tax_rate: float = 0.21,
) -> pd.DataFrame:
    """SAMPLE SIMULATION ONLY - budget plus noise and a planted COGS overrun.

    Revenue has 3% monthly noise. COGS is revenue x cogs_pct, with a 12%
    overrun from month 4. Opex has 2% monthly noise. Tax and net income are
    recalculated from the simulated EBIT. With the sample Base budget this
    gives the guide's figures: revenue $651,818, COGS $214,226 (+9.3%),
    EBIT $7,744 (-72%). This is invented data, not a real company.
    """
    if not isinstance(budget, pd.DataFrame):
        raise ValueError("Budget must be a monthly P&L table.")
    missing = [c for c in ("Revenue", "COGS", "Opex", "EBIT") if c not in budget.columns]
    if missing:
        raise ValueError("Budget is missing column(s): " + ", ".join(missing) + ".")
    n = len(budget)
    if n == 0:
        raise ValueError("Budget has no months.")
    if not (np.isfinite(cogs_pct) and 0 <= cogs_pct <= 1):
        raise ValueError("COGS % must be between 0 and 1.")
    if not (np.isfinite(overrun) and overrun >= 0):
        raise ValueError("Overrun must be zero or greater.")
    if not (np.isfinite(tax_rate) and 0 <= tax_rate <= 1):
        raise ValueError("Tax rate must be between 0 and 1.")
    rng = np.random.default_rng(seed)
    out = budget.copy()
    revenue = budget["Revenue"].to_numpy(dtype=float) * (
        1.0 + rng.normal(0.0, 0.03, n)
    )
    cogs = (
        revenue
        * float(cogs_pct)
        * np.where(np.arange(n) >= 3, 1.0 + float(overrun), 1.0)
    )
    opex = budget["Opex"].to_numpy(dtype=float) * (1.0 + rng.normal(0.0, 0.02, n))
    ebit = revenue - cogs - opex
    tax = np.maximum(ebit, 0.0) * float(tax_rate)
    out["Revenue"] = revenue
    out["COGS"] = cogs
    out["Opex"] = opex
    out["EBIT"] = ebit
    if "Gross profit" in out.columns:
        out["Gross profit"] = revenue - cogs
    if "Tax" in out.columns:
        out["Tax"] = tax
    if "Net income" in out.columns:
        out["Net income"] = ebit - tax
    return out


def validate_actuals(actual: pd.DataFrame) -> pd.DataFrame:
    """Validate an actuals table and return it indexed by month.

    Expected columns: Revenue, COGS, Opex, EBIT, plus an optional Month column
    and an optional Customers column. Rows must be consecutive months starting
    at 2027-01, with no gaps. If Month is absent, the rows are taken as
    2027-01 onward. Revenue, COGS and Opex cannot be negative. Raises
    ValueError with a plain message on any problem.
    """
    if not isinstance(actual, pd.DataFrame):
        raise ValueError("Actuals must be a table (DataFrame).")
    df = actual.copy()
    df.columns = [str(c).strip() for c in df.columns]
    drop = [
        c
        for c in df.columns
        if c.lower().startswith("unnamed:") and df[c].isna().all()
    ]
    if drop:
        df = df.drop(columns=drop)
    missing = [c for c in ACTUAL_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(
            "Actuals are missing column(s): "
            + ", ".join(missing)
            + ". Expected columns: Month (optional), Revenue, COGS, Opex, EBIT."
        )
    if len(df) == 0:
        raise ValueError("Actuals file has no data rows. Add one row per month.")
    if len(df) > N_MONTHS:
        raise ValueError(
            f"Actuals must have at most {N_MONTHS} rows (one per month); got {len(df)}."
        )

    if "Month" in df.columns:
        parsed: list[pd.Period] = []
        for pos, value in enumerate(df["Month"].tolist(), start=1):
            if pd.isna(value) or str(value).strip() == "":
                raise ValueError(
                    f"Actuals are missing a month in the Month column at row {pos}."
                )
            try:
                stamp = pd.to_datetime(str(value).strip(), errors="raise")
            except Exception:
                raise ValueError(
                    f"Could not read '{value}' in the Month column at row {pos}. "
                    "Use YYYY-MM (for example 2027-01)."
                ) from None
            parsed.append(pd.Period(stamp, freq="M"))
        months = pd.PeriodIndex(parsed, freq="M")
        expected = MONTHS[: len(df)]
        if not months.equals(expected):
            got = ", ".join(str(m) for m in months)
            raise ValueError(
                "Actuals must cover consecutive months starting at "
                f"{expected[0]} with no gaps or repeats; got {got}. Expected "
                f"{expected[0]} to {expected[-1]}."
            )
    else:
        months = MONTHS[: len(df)]

    clean = pd.DataFrame(index=months)
    clean.index.name = "Month"
    optional = [c for c in ("Customers",) if c in df.columns]
    for col in list(ACTUAL_COLUMNS) + optional:
        series = df[col].reset_index(drop=True)
        if series.isna().any():
            row = int(series[series.isna()].index[0]) + 1
            raise ValueError(
                f"Actuals column '{col}' has a missing value at row {row} "
                f"({months[row - 1]}). Fill every month before uploading."
            )
        numeric = pd.to_numeric(series, errors="coerce")
        if numeric.isna().any():
            row = int(numeric[numeric.isna()].index[0]) + 1
            raise ValueError(
                f"Actuals column '{col}' has a non-numeric value at row {row}: "
                f"'{series.iloc[row - 1]}'."
            )
        values = numeric.to_numpy(dtype=float)
        if not np.isfinite(values).all():
            raise ValueError(f"Actuals column '{col}' has a non-finite value.")
        if col in ("Revenue", "COGS", "Opex", "Customers") and (values < 0).any():
            row = int(np.where(values < 0)[0][0]) + 1
            raise ValueError(
                f"Actuals column '{col}' cannot be negative (row {row}: "
                f"{values[row - 1]:,.2f})."
            )
        clean[col] = values
    return clean


def load_actuals_csv(data: bytes | str) -> pd.DataFrame:
    """Read a CSV (bytes or text) and validate it as actuals."""
    try:
        if isinstance(data, (bytes, bytearray)):
            df = pd.read_csv(io.BytesIO(bytes(data)))
        elif isinstance(data, str):
            df = pd.read_csv(io.StringIO(data))
        else:
            raise ValueError("Actuals must be CSV bytes or CSV text.")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"Could not read the CSV file: {exc}") from None
    return validate_actuals(df)


def actuals_to_csv(actual: pd.DataFrame, *, include_customers: bool = False) -> str:
    """Write a validated actuals table (Month index) to CSV text.

    Columns: Month, Revenue, COGS, Opex, EBIT. Customers is optional and only
    included when include_customers=True and the column exists.
    """
    if not isinstance(actual, pd.DataFrame):
        raise ValueError("Actuals must be a table.")
    names = ["Revenue", "COGS", "Opex", "EBIT"]
    if include_customers:
        names.append("Customers")
    columns = [c for c in names if c in actual.columns]
    missing = [c for c in ("Revenue", "COGS", "Opex", "EBIT") if c not in actual.columns]
    if missing:
        raise ValueError(
            "Actuals table is missing column(s): " + ", ".join(missing) + "."
        )
    out = actual[columns].copy()
    idx = actual.index
    if isinstance(idx, pd.PeriodIndex):
        out.insert(0, "Month", idx.astype(str))
    else:
        out.insert(0, "Month", [str(m) for m in idx])
    return out.to_csv(index=False, float_format="%.2f")


# ---------------------------------------------------------------------------
# 8. Rolling forecast
# ---------------------------------------------------------------------------


def rolling_forecast(
    budget: pd.DataFrame,
    actual: pd.DataFrame,
    n_actual: int,
    tax_rate: float = 0.21,
) -> pd.DataFrame:
    """Actuals for the first n_actual closed months, budget for the rest.

    n_actual must be a whole number from 1 to 11 (0 means nothing has closed;
    12 means the year is complete). Actuals may cover only the closed months,
    or all 12. Tax and net income for closed months use actual Tax/Net income
    when present, otherwise they are recalculated from actual EBIT at
    tax_rate. Customers stay on plan unless the actuals include Customers.
    """
    if isinstance(n_actual, bool) or not isinstance(n_actual, (int, np.integer)):
        raise ValueError(
            f"Closed months must be a whole number from 1 to {N_MONTHS - 1}; "
            f"got {n_actual!r}."
        )
    n_actual = int(n_actual)
    if n_actual < 1 or n_actual > N_MONTHS - 1:
        reason = (
            "With 0 closed months there is no actual data to roll in."
            if n_actual <= 0
            else "With 12 closed months the year is complete and no budget months remain."
        )
        raise ValueError(
            f"Closed months must be from 1 to {N_MONTHS - 1}; got {n_actual}. {reason}"
        )
    if not isinstance(budget, pd.DataFrame) or not isinstance(actual, pd.DataFrame):
        raise ValueError("Budget and actuals must be tables (DataFrames).")
    missing_b = [c for c in PNL_COLUMNS if c not in budget.columns]
    if missing_b:
        raise ValueError("Budget is missing column(s): " + ", ".join(missing_b) + ".")
    missing_a = [c for c in ACTUAL_COLUMNS if c not in actual.columns]
    if missing_a:
        raise ValueError("Actuals are missing column(s): " + ", ".join(missing_a) + ".")
    if len(actual) < n_actual:
        raise ValueError(
            f"Closed months ({n_actual}) is more than the number of actual months "
            f"available ({len(actual)}). Upload actuals for those months or lower "
            "the closed-month count."
        )
    if len(budget) != N_MONTHS:
        raise ValueError(
            f"Rolling forecast needs a {N_MONTHS}-month budget; got {len(budget)} months."
        )
    if not actual.index[: len(actual)].equals(budget.index[: len(actual)]):
        raise ValueError(
            "Actuals must cover consecutive months from the start of the budget year."
        )