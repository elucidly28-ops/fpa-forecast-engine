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
    if not (np.isfinite(tax_rate) and 0 <= tax_rate <= 1):
        raise ValueError("Tax rate must be between 0 and 1.")

    out = budget.copy()
    closed = out.index[:n_actual]
    act = actual.iloc[:n_actual]
    out.loc[closed, "Revenue"] = act["Revenue"].to_numpy(dtype=float)
    out.loc[closed, "COGS"] = act["COGS"].to_numpy(dtype=float)
    out.loc[closed, "Opex"] = act["Opex"].to_numpy(dtype=float)
    out.loc[closed, "EBIT"] = act["EBIT"].to_numpy(dtype=float)
    out.loc[closed, "Gross profit"] = (
        out.loc[closed, "Revenue"] - out.loc[closed, "COGS"]
    )
    if "Customers" in act.columns:
        out.loc[closed, "Customers"] = act["Customers"].to_numpy(dtype=float)
    if "Tax" in act.columns:
        out.loc[closed, "Tax"] = act["Tax"].to_numpy(dtype=float)
    else:
        out.loc[closed, "Tax"] = (
            np.maximum(out.loc[closed, "EBIT"].to_numpy(dtype=float), 0.0) * tax_rate
        )
    out.loc[closed, "Net income"] = out.loc[closed, "EBIT"] - out.loc[closed, "Tax"]
    return out


def rolling_sources(n_actual: int) -> list[str]:
    """'Actual' for closed months, 'Budget' for the rest (for tables/exports)."""
    if isinstance(n_actual, bool) or not isinstance(n_actual, (int, np.integer)):
        raise ValueError("Closed months must be a whole number.")
    n_actual = int(n_actual)
    if not (1 <= n_actual <= N_MONTHS - 1):
        raise ValueError(f"Closed months must be from 1 to {N_MONTHS - 1}.")
    return ["Actual"] * n_actual + ["Budget"] * (N_MONTHS - n_actual)


# ---------------------------------------------------------------------------
# 9. Flexible budget
# ---------------------------------------------------------------------------


def flexible_budget(
    budget: pd.DataFrame,
    actual: pd.DataFrame,
    *,
    cogs_pct: float | None = None,
    variable_opex_pct: float | None = None,
) -> pd.DataFrame:
    """Restate budgeted COGS and opex at actual revenue, then split the gap.

    COGS:  flexed = actual revenue x budgeted COGS %
           volume = flexed - budget COGS;  efficiency = actual COGS - flexed
    Opex:  flexed = budget fixed opex + actual revenue x budgeted variable %
           volume = (actual revenue - budget revenue) x budgeted variable %
           efficiency = actual opex - flexed (variable rate gap + fixed spend gap)
    Total variance = actual - budget = volume + efficiency for each line.
    Budget must come from forecast() (it carries Fixed opex and Variable opex).
    """
    if not isinstance(budget, pd.DataFrame) or not isinstance(actual, pd.DataFrame):
        raise ValueError("Budget and actuals must be tables (DataFrames).")
    needed_budget = ["Revenue", "COGS", "Opex", "Fixed opex", "Variable opex"]
    missing = [c for c in needed_budget if c not in budget.columns]
    if missing:
        raise ValueError(
            "Flexible budget needs budget columns: "
            + ", ".join(missing)
            + ". Use a monthly P&L from forecast()."
        )
    missing_a = [c for c in ("Revenue", "COGS", "Opex") if c not in actual.columns]
    if missing_a:
        raise ValueError(
            "Flexible budget needs actual columns: " + ", ".join(missing_a) + "."
        )
    if len(budget) == 0 or len(actual) == 0:
        raise ValueError("No months to compare.")
    if len(budget) != len(actual) or not budget.index.equals(actual.index):
        raise ValueError("Budget and actuals must cover the same months.")
    revenue_budget = budget["Revenue"].astype(float)
    revenue_actual = actual["Revenue"].astype(float)
    revenue_total_budget = float(revenue_budget.sum())

    if cogs_pct is None:
        cogs_rate = (
            float(budget["COGS"].sum()) / revenue_total_budget
            if revenue_total_budget
            else 0.0
        )
    else:
        cogs_rate = float(cogs_pct)
    if variable_opex_pct is None:
        var_rate = (
            float(budget["Variable opex"].sum()) / revenue_total_budget
            if revenue_total_budget
            else 0.0
        )
    else:
        var_rate = float(variable_opex_pct)
    for label, rate in (("COGS %", cogs_rate), ("Variable opex %", var_rate)):
        if not np.isfinite(rate) or not (0.0 <= rate <= 1.0):
            raise ValueError(f"{label} must be between 0 and 1.")

    fixed_budget = budget["Fixed opex"].astype(float)
    frames: list[pd.DataFrame] = []
    for line in ("COGS", "Opex"):
        if line == "COGS":
            b = budget["COGS"].astype(float)
            a = actual["COGS"].astype(float)
            flexed = revenue_actual * cogs_rate
        else:
            b = budget["Opex"].astype(float)
            a = actual["Opex"].astype(float)
            flexed = fixed_budget + revenue_actual * var_rate
        total = a - b
        volume = flexed - b
        efficiency = a - flexed
        status = np.where(
            np.isclose(total.to_numpy(dtype=float), 0.0, atol=1e-9),
            "On budget",
            np.where(total.to_numpy(dtype=float) > 0, "Unfavourable", "Favourable"),
        )
        frames.append(
            pd.DataFrame(
                {
                    "Month": list(budget.index),
                    "Line": line,
                    "Budget": b.to_numpy(dtype=float),
                    "Flexed": flexed.to_numpy(dtype=float),
                    "Actual": a.to_numpy(dtype=float),
                    "Total variance": total.to_numpy(dtype=float),
                    "Volume variance": volume.to_numpy(dtype=float),
                    "Efficiency variance": efficiency.to_numpy(dtype=float),
                    "Favourable": total.to_numpy(dtype=float) < 0,
                    "Status": status,
                }
            )
        )
    return pd.concat(frames, ignore_index=True)


def flexible_summary(flex: pd.DataFrame) -> pd.DataFrame:
    """Annual sums of a monthly flexible budget, one row per line."""
    if flex is None or len(flex) == 0:
        raise ValueError("Flexible budget table is empty.")
    rows: list[dict[str, Any]] = []
    for line in pd.unique(flex["Line"]):
        sub = flex[flex["Line"] == line]
        budget = float(sub["Budget"].sum())
        flexed = float(sub["Flexed"].sum())
        actual = float(sub["Actual"].sum())
        total = actual - budget
        volume = flexed - budget
        efficiency = actual - flexed
        if np.isclose(total, 0.0, atol=1e-9):
            status, fav = "On budget", False
        else:
            fav = total < 0  # COGS and Opex are cost lines
            status = "Favourable" if fav else "Unfavourable"
        rows.append(
            {
                "Line": line,
                "Budget": budget,
                "Flexed": flexed,
                "Actual": actual,
                "Total variance": total,
                "Volume variance": volume,
                "Efficiency variance": efficiency,
                "Favourable": bool(fav),
                "Status": status,
            }
        )
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# 10. Monte Carlo
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class MonteCarloResult:
    n: int
    seed: int
    p10: float
    p50: float
    p90: float
    mean: float
    probability_of_loss: float
    samples: np.ndarray


def monte_carlo(
    base: Mapping[str, Any],
    n: int = MONTE_CARLO_RUNS,
    seed: int | None = MONTE_CARLO_SEED,
    growth_sd: float = MONTE_CARLO_GROWTH_SD,
    churn_sd: float = MONTE_CARLO_CHURN_SD,
    arpu_sd: float = MONTE_CARLO_ARPU_SD,
    seasonality: Sequence[float] | None = None,
    headcount: Any = None,
) -> MonteCarloResult:
    """Simulate annual EBIT over growth, churn and ARPU.

    Each draw takes monthly growth, churn and ARPU from independent normal
    distributions around the base drivers (clipped at zero) and runs the same
    forecast maths. Reports the 10th, 50th and 90th percentiles of annual EBIT.
    """
    validate_drivers(base, allow_shrinking=True)
    if isinstance(n, bool) or not isinstance(n, (int, np.integer)):
        raise ValueError("Monte Carlo runs must be a whole number.")
    n = int(n)
    if n < 1:
        raise ValueError("Monte Carlo runs must be at least 1.")
    if n > 200_000:
        raise ValueError(
            "Monte Carlo runs are capped at 200,000 to keep the page responsive."
        )
    for label, value in (
        ("Growth volatility", growth_sd),
        ("Churn volatility", churn_sd),
        ("ARPU volatility", arpu_sd),
    ):
        if not np.isfinite(value) or value < 0:
            raise ValueError(f"{label} must be zero or greater.")
    if seed is not None and (isinstance(seed, bool) or not isinstance(seed, (int, np.integer))):
        raise ValueError("Monte Carlo seed must be a whole number or None.")
    season = _season_weights(seasonality)
    d = {key: _number(base, key) for key in DRIVER_KEYS}
    rng = np.random.default_rng(seed)
    t = np.arange(N_MONTHS)
    growth = np.clip(rng.normal(d["monthly_growth"], growth_sd, n), 0.0, 0.999)
    churn = np.clip(rng.normal(d["churn"], churn_sd, n), 0.0, 0.999)
    arpu = np.clip(rng.normal(d["arpu"], arpu_sd, n), 0.0, None)
    net_factor = 1.0 + growth - churn
    customers = d["start_customers"] * np.cumprod(
        np.repeat(net_factor[:, None], N_MONTHS, axis=1), axis=1
    )
    rise_from = int(round(d["price_rise_month"])) - 1
    arpu_t = arpu[:, None] * (
        1.0 + d["price_rise"] * (t >= rise_from)[None, :]
    )
    revenue = customers * arpu_t * season[None, :]
    cogs = revenue * d["cogs_pct"]
    variable = revenue * d["variable_opex_pct"]
    if headcount is not None:
        fixed = headcount_opex(headcount, n=N_MONTHS, salary_growth=d["opex_growth"])
    else:
        fixed = d["fixed_opex_start"] * (1.0 + d["opex_growth"]) ** t
    ebit = revenue - cogs - variable - fixed[None, :]
    annual = ebit.sum(axis=1)
    p10, p50, p90 = np.percentile(annual, [10, 50, 90])
    return MonteCarloResult(
        n=n,
        seed=int(seed) if seed is not None else -1,
        p10=float(p10),
        p50=float(p50),
        p90=float(p90),
        mean=float(annual.mean()),
        probability_of_loss=float((annual < 0).mean()),
        samples=annual,
    )


# ---------------------------------------------------------------------------
# 11. Break-even
# ---------------------------------------------------------------------------


def breakeven_month(pnl: pd.DataFrame) -> pd.Period | None:
    """First month with EBIT above zero, or None if EBIT never turns positive."""
    if not isinstance(pnl, pd.DataFrame) or "EBIT" not in pnl.columns:
        raise ValueError("Break-even needs a monthly P&L with an EBIT column.")
    positive = pnl.index[pnl["EBIT"].to_numpy(dtype=float) > 0]
    return positive[0] if len(positive) else None


def breakeven_customers(
    drivers: Mapping[str, Any],
    month: int = N_MONTHS,
    seasonality: Sequence[float] | None = None,
    headcount: Any = None,
) -> float:
    """Customers needed for EBIT to equal zero in one month.

    Break-even customers = fixed opex_t / (ARPU_t x Season_t x
    (1 - COGS% - Variable opex%)). Returns inf when each customer loses money
    before fixed costs.
    """
    validate_drivers(drivers, allow_shrinking=True)
    if isinstance(month, bool) or not isinstance(month, (int, np.integer)):
        raise ValueError(f"Break-even month must be a whole number from 1 to {N_MONTHS}.")
    month = int(month)
    if not (1 <= month <= N_MONTHS):
        raise ValueError(f"Break-even month must be from 1 to {N_MONTHS}; got {month}.")
    d = {key: _number(drivers, key) for key in DRIVER_KEYS}
    season = _season_weights(seasonality)
    t = month - 1
    price_after_rise = month >= int(round(d["price_rise_month"]))
    arpu_t = d["arpu"] * (1.0 + d["price_rise"]) if price_after_rise else d["arpu"]
    contribution = arpu_t * season[t] * (1.0 - d["cogs_pct"] - d["variable_opex_pct"])
    if contribution <= 0:
        return float("inf")
    if headcount is not None:
        fixed = float(headcount_opex(headcount, salary_growth=d["opex_growth"])[t])
    else:
        fixed = d["fixed_opex_start"] * (1.0 + d["opex_growth"]) ** t
    return float(fixed / contribution)


def breakeven_analysis(
    drivers: Mapping[str, Any],
    pnl: pd.DataFrame,
    seasonality: Sequence[float] | None = None,
    headcount: Any = None,
) -> dict[str, Any]:
    """Break-even month and customers for one monthly P&L."""
    month = breakeven_month(pnl)
    needed_last = breakeven_customers(
        drivers, N_MONTHS, seasonality=seasonality, headcount=headcount
    )
    result: dict[str, Any] = {
        "month": month,
        "month_number": None,
        "customers_needed_at_turn": None,
        "customers_at_turn": None,
        "customers_needed_last": needed_last,
        "customers_last": float(pnl["Customers"].iloc[-1]),
    }
    if month is not None:
        months = list(pnl.index)
        idx = months.index(month)
        result["month_number"] = idx + 1
        result["customers_needed_at_turn"] = breakeven_customers(
            drivers, idx + 1, seasonality=seasonality, headcount=headcount
        )
        result["customers_at_turn"] = float(pnl["Customers"].iloc[idx])
    return result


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


# ---------------------------------------------------------------------------
# 15. Cash flow and runway
# ---------------------------------------------------------------------------


def cash_flow(
    pnl: pd.DataFrame,
    starting_cash: float = 0.0,
    collection_days: float = 30.0,
    payment_days: float = 30.0,
    capex_monthly: float = 0.0,
) -> pd.DataFrame:
    """Monthly cash bridge and closing cash from a forecast P&L.

    Collections = Revenue + opening receivables - closing receivables.
    Closing receivables = Revenue x collection_days / 30, assuming the opening
    balance equals the first month's balance (steady state). Cash paid for
    revenue costs (COGS + variable opex) follows payment_days the same way.
    Fixed opex and tax are paid in the month they hit the P&L. Capex is a flat
    monthly cash outflow. Closing cash = starting cash + cumulative net change.
    """
    if not isinstance(pnl, pd.DataFrame) or len(pnl) == 0:
        raise ValueError("Cash flow needs a monthly P&L with at least one month.")
    needed = ["Revenue", "COGS", "Variable opex", "Fixed opex", "Tax"]
    missing = [c for c in needed if c not in pnl.columns]
    if missing:
        raise ValueError("Cash flow needs columns: " + ", ".join(missing) + ".")
    if not np.isfinite(starting_cash):
        raise ValueError("Starting cash must be a finite number.")
    for label, value in (
        ("Collection days", collection_days),
        ("Payment days", payment_days),
        ("Monthly capex", capex_monthly),
    ):
        if not np.isfinite(value) or value < 0:
            raise ValueError(f"{label} must be zero or greater.")
    revenue = pnl["Revenue"].astype(float)
    cash_costs = pnl["COGS"].astype(float) + pnl["Variable opex"].astype(float)
    fixed = pnl["Fixed opex"].astype(float)
    tax = pnl["Tax"].astype(float).clip(lower=0.0)
    rec = revenue * (float(collection_days) / 30.0)
    payable = cash_costs * (float(payment_days) / 30.0)
    prev_rec = rec.shift(1)
    prev_rec.iloc[0] = rec.iloc[0]
    prev_pay = payable.shift(1)
    prev_pay.iloc[0] = payable.iloc[0]
    collections = revenue + prev_rec - rec
    cash_cost_paid = cash_costs + prev_pay - payable
    capex = pd.Series(float(capex_monthly), index=pnl.index, dtype=float)
    net = collections - cash_cost_paid - fixed - tax - capex
    closing = float(starting_cash) + net.cumsum()
    out = pd.DataFrame(
        {
            "Revenue": revenue,
            "Collections": collections,
            "Cash paid for revenue costs": cash_cost_paid,
            "Fixed opex paid": fixed,
            "Tax paid": tax,
            "Capex": capex,
            "Net cash change": net,
            "Closing cash": closing,
        },
        index=pnl.index,
    )
    out.index.name = pnl.index.name or "Month"
    return out


def cash_summary(cf: pd.DataFrame, starting_cash: float = 0.0) -> dict[str, Any]:
    """Headline runway facts from cash_flow()."""
    if not isinstance(cf, pd.DataFrame) or len(cf) == 0 or "Closing cash" not in cf.columns:
        raise ValueError("Cash summary needs a cash flow table from cash_flow().")
    closing = cf["Closing cash"].astype(float)
    shortfall = closing[closing <= 0]
    runway_month = shortfall.index[0] if len(shortfall) else None
    net = cf["Net cash change"].astype(float)
    avg_burn = max(0.0, -float(net.mean()))
    lowest_month = closing.idxmin()
    return {
        "starting_cash": float(starting_cash),
        "end_cash": float(closing.iloc[-1]),
        "lowest_cash": float(closing.min()),
        "lowest_month": lowest_month,
        "runway_month": runway_month,
        "average_monthly_burn": avg_burn,
        "months_of_cash": (float(starting_cash) / avg_burn) if avg_burn > 0 else None,
        "net_change": float(net.sum()),
    }


# ---------------------------------------------------------------------------
# 16. Customer cohorts and net revenue retention
# ---------------------------------------------------------------------------


def _cohort_matrices(
    drivers: Mapping[str, Any],
    months: Any = MONTHS,
    seasonality: Sequence[float] | None = None,
    retention: Sequence[float] | None = None,
    price_churn_elasticity: float = 0.0,
) -> dict[str, Any]:
    """Build the customer matrix by start cohort and the monthly P&L."""
    validate_drivers(drivers, allow_shrinking=True)
    if not np.isfinite(price_churn_elasticity) or price_churn_elasticity < 0:
        raise ValueError("Price-churn link must be zero or greater.")
    idx = _month_index(months)
    n = len(idx)
    if n < 1:
        raise ValueError("The forecast needs at least one month.")
    season = _season_weights(seasonality)
    if season.size != n:
        raise ValueError(
            f"Seasonality has {season.size} weights but the forecast has {n} months."
        )
    d = {key: _number(drivers, key) for key in DRIVER_KEYS}
    ret = np.asarray(
        [1.0 - d["churn"]] * N_MONTHS if retention is None else retention, dtype=float
    ).ravel()
    if ret.size != N_MONTHS:
        raise ValueError(
            f"Retention needs exactly {N_MONTHS} monthly rates (one per customer age)."
        )
    if not np.all(np.isfinite(ret)) or np.any(ret <= 0) or np.any(ret > 1):
        raise ValueError("Retention rates must be above 0 and at most 1 (100%).")

    rise_from = int(round(d["price_rise_month"])) - 1
    price_churn = price_churn_elasticity * max(d["price_rise"], 0.0)
    cust = np.zeros((n, n), dtype=float)
    new_customers = np.zeros(n, dtype=float)
    churned = np.zeros(n, dtype=float)
    prev_total = d["start_customers"]
    for t in range(n):
        net_rate = np.minimum(0.999, np.maximum(0.0, price_churn if t >= rise_from else 0.0))
        if t > 0:
            for start in range(t):
                age = min(t - start, N_MONTHS - 1)
                eff = max(0.0, ret[age] - net_rate)
                before = cust[start, t - 1]
                survived = before * eff
                churned[t] += before - survived
                cust[start, t] = survived
        first = prev_total
        if t == 0:
            first_survive = first * max(0.0, ret[0] - (net_rate if t >= rise_from else 0.0))
            churned[t] += first - first_survive
            cust[0, t] = first_survive
        new = first * d["monthly_growth"]
        new_customers[t] = new
        cust[t, t] += new
        prev_total = float(cust[:, t].sum())

    customers = cust.sum(axis=0)
    arpu_t = d["arpu"] * (1.0 + d["price_rise"] * (np.arange(n) >= rise_from))
    revenue = customers * arpu_t * season
    cogs = revenue * d["cogs_pct"]
    fixed = d["fixed_opex_start"] * (1.0 + d["opex_growth"]) ** np.arange(n)
    variable = revenue * d["variable_opex_pct"]
    opex = fixed + variable
    ebit = revenue - cogs - opex
    tax = np.maximum(ebit, 0.0) * d["tax_rate"]
    pnl = pd.DataFrame(
        {
            "New customers": new_customers,
            "Churned customers": churned,
            "Customers": customers,
            "Revenue": revenue,
            "COGS": cogs,
            "Gross profit": revenue - cogs,
            "Fixed opex": fixed,
            "Variable opex": variable,
            "Opex": opex,
            "EBIT": ebit,
            "Tax": tax,
            "Net income": ebit - tax,
        },
        index=idx,
    )
    pnl.index.name = "Month"
    cohort_rev = pd.DataFrame(
        cust * (arpu_t * season)[None, :],
        index=pd.Index(idx, name="Start cohort"),
        columns=idx,
    )
    cohort_rev.columns.name = "Month"
    return {"pnl": pnl, "cohort_revenue": cohort_rev, "cohort_customers": cust, "retention": ret}


def cohort_forecast(
    drivers: Mapping[str, Any],
    months: Any = MONTHS,
    seasonality: Sequence[float] | None = None,
    retention: Sequence[float] | None = None,
    price_churn_elasticity: float = 0.0,
) -> pd.DataFrame:
    """Monthly P&L with age-based cohort retention and an optional price-churn link.

    Each month adds new customers at the current monthly growth rate times the
    existing book. Older cohorts survive at the retention rate for their age.
    A price rise can add extra churn (price_churn_elasticity x price rise) for
    every cohort from the price-rise month onward.
    """
    return _cohort_matrices(
        drivers,
        months=months,
        seasonality=seasonality,
        retention=retention,
        price_churn_elasticity=price_churn_elasticity,
    )["pnl"]


def cohort_analysis(
    drivers: Mapping[str, Any],
    months: Any = MONTHS,
    seasonality: Sequence[float] | None = None,
    retention: Sequence[float] | None = None,
    price_churn_elasticity: float = 0.0,
) -> dict[str, Any]:
    """Cohort matrices plus net and gross revenue retention for the first cohort."""
    data = _cohort_matrices(
        drivers,
        months=months,
        seasonality=seasonality,
        retention=retention,
        price_churn_elasticity=price_churn_elasticity,
    )
    rev = data["cohort_revenue"]
    cust = data["cohort_customers"]
    first_cust = float(cust[0, 0])
    last_cust = float(cust[0, -1])
    rise_from = int(round(float(drivers["price_rise_month"]))) - 1
    price_rise = max(float(drivers["price_rise"]), 0.0)
    last_mult = 1.0 + (price_rise if (cust.shape[1] - 1) >= rise_from else 0.0)
    # Seasonality is left out of NRR so it measures retention and price only.
    nrr = (last_cust * last_mult) / first_cust if first_cust else float("nan")
    grr = last_cust / first_cust if first_cust else float("nan")
    summary = pd.DataFrame(
        [
            {"Metric": "Net revenue retention (NRR)", "Value": nrr,
             "Meaning": "Start cohort's month-12 revenue / its month-1 revenue at constant seasonality, including price changes"},
            {"Metric": "Gross revenue retention (GRR)", "Value": grr,
             "Meaning": "Start cohort's month-12 customers / its month-1 customers"},
        ]
    )
    return {
        "pnl": data["pnl"],
        "cohort_revenue": rev,
        "cohort_customers": data["cohort_customers"],
        "summary": summary,
    }


# ---------------------------------------------------------------------------
# 17. Revenue variance bridge (price vs volume)
# ---------------------------------------------------------------------------


def revenue_bridge(budget: pd.DataFrame, actual: pd.DataFrame) -> pd.DataFrame:
    """Split the revenue gap into customer volume and price/mix per month.

    Volume = (actual customers - budget customers) x budget revenue per customer.
    Price/mix = actual customers x (actual revenue per customer - budget revenue per customer).
    When actuals have no Customers column, actual customers are taken as budget
    customers, so the whole gap lands in price/mix (which then includes any
    revenue-per-customer change and mix).
    """
    if not isinstance(budget, pd.DataFrame) or not isinstance(actual, pd.DataFrame):
        raise ValueError("Revenue bridge needs budget and actual tables.")
    if "Revenue" not in budget.columns or "Customers" not in budget.columns:
        raise ValueError("Budget needs Revenue and Customers columns for the bridge.")
    if "Revenue" not in actual.columns:
        raise ValueError("Actuals need a Revenue column for the bridge.")
    for label, frame in (("Budget", budget), ("Actuals", actual)):
        if len(frame) == 0:
            raise ValueError(f"{label} has no months to compare.")
    if len(budget) != len(actual) or not budget.index.equals(actual.index):
        raise ValueError("Budget and actuals must cover the same months.")
    b_rev = budget["Revenue"].astype(float)
    a_rev = actual["Revenue"].astype(float)
    b_cust = budget["Customers"].astype(float)
    a_cust = actual["Customers"].astype(float) if "Customers" in actual.columns else b_cust.copy()
    b_arpu = (b_rev / b_cust.where(b_cust != 0)).fillna(0.0)
    a_arpu = (a_rev / a_cust.where(a_cust != 0)).fillna(0.0)
    volume = (a_cust - b_cust) * b_arpu
    price = a_cust * (a_arpu - b_arpu)
    total = a_rev - b_rev
    out = pd.DataFrame(
        {
            "Budget": b_rev,
            "Actual": a_rev,
            "Total variance": total,
            "Volume": volume,
            "Price / mix": price,
        },
        index=budget.index,
    )
    out.index.name = budget.index.name or "Month"
    return out


def revenue_bridge_summary(bridge: pd.DataFrame) -> pd.DataFrame:
    """Annual totals for a revenue bridge table."""
    if not isinstance(bridge, pd.DataFrame) or len(bridge) == 0:
        raise ValueError("Revenue bridge is empty.")
    total = float(bridge["Total variance"].sum())
    volume = float(bridge["Volume"].sum())
    price = float(bridge["Price / mix"].sum())
    rows = [
        {"Driver": "Volume (customers)", "Effect": volume,
         "Share of variance": (volume / total) if total else float("nan")},
        {"Driver": "Price / mix", "Effect": price,
         "Share of variance": (price / total) if total else float("nan")},
        {"Driver": "Total revenue variance", "Effect": total, "Share of variance": 1.0 if total else float("nan")},
    ]
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# 18. Driver presets by business type
# ---------------------------------------------------------------------------


def _preset(label, description, overrides=None):
    return {"label": label, "description": description, "overrides": overrides or {}}


DRIVER_PRESETS: dict[str, dict[str, Any]] = {
    "subscription": _preset(
        "Subscription (sample)",
        "The original sample subscription business: monthly growth, 2% churn, $50 ARPU.",
    ),
    "software": _preset(
        "Enterprise software",
        "Slower new logos, low churn, high price per customer, an annual price rise and low cost of revenue.",
        {
            "Worst": {"monthly_growth": 0.012, "churn": 0.012, "arpu": 180.0, "price_rise": 0.02, "cogs_pct": 0.16, "variable_opex_pct": 0.18},
            "Base": {"monthly_growth": 0.022, "churn": 0.008, "arpu": 200.0, "price_rise": 0.04, "cogs_pct": 0.14, "variable_opex_pct": 0.16, "fixed_opex_start": 60_000.0},
            "Best": {"monthly_growth": 0.034, "churn": 0.006, "arpu": 220.0, "price_rise": 0.05, "cogs_pct": 0.12, "variable_opex_pct": 0.16, "fixed_opex_start": 60_000.0},
        },
    ),
    "retail": _preset(
        "Retail",
        "Many small transactions, little churn, no price rise, high cost of goods and low fixed cost.",
        {
            "Worst": {"start_customers": 3000.0, "monthly_growth": 0.004, "churn": 0.008, "arpu": 35.0, "price_rise": 0.0, "cogs_pct": 0.68, "fixed_opex_start": 18_000.0, "variable_opex_pct": 0.08},
            "Base": {"start_customers": 3000.0, "monthly_growth": 0.008, "churn": 0.005, "arpu": 38.0, "price_rise": 0.0, "cogs_pct": 0.65, "fixed_opex_start": 18_000.0, "variable_opex_pct": 0.08},
            "Best": {"start_customers": 3000.0, "monthly_growth": 0.012, "churn": 0.004, "arpu": 40.0, "price_rise": 0.0, "cogs_pct": 0.62, "fixed_opex_start": 18_000.0, "variable_opex_pct": 0.08},
        },
    ),
    "manufacturing": _preset(
        "Manufacturing",
        "Few large customers, almost no churn, high cost of goods, low variable selling cost.",
        {
            "Worst": {"start_customers": 300.0, "monthly_growth": 0.003, "churn": 0.006, "arpu": 230.0, "price_rise": 0.0, "cogs_pct": 0.74, "fixed_opex_start": 32_000.0, "variable_opex_pct": 0.05},
            "Base": {"start_customers": 300.0, "monthly_growth": 0.005, "churn": 0.004, "arpu": 250.0, "price_rise": 0.0, "cogs_pct": 0.71, "fixed_opex_start": 32_000.0, "variable_opex_pct": 0.05},
            "Best": {"start_customers": 300.0, "monthly_growth": 0.008, "churn": 0.003, "arpu": 260.0, "price_rise": 0.0, "cogs_pct": 0.68, "fixed_opex_start": 32_000.0, "variable_opex_pct": 0.05},
        },
    ),
}


def preset_scenarios(
    name: str, base_scenarios: Mapping[str, Mapping[str, Any]] | None = None
) -> dict[str, dict[str, float]]:
    """Return full scenarios with a business-type preset applied on top."""
    key = str(name or "").strip().lower()
    if key not in DRIVER_PRESETS:
        raise ValueError(
            "Unknown preset. Choose one of: " + ", ".join(DRIVER_PRESETS) + "."
        )
    base = _copy_scenarios(base_scenarios)
    overrides = DRIVER_PRESETS[key]["overrides"]
    out: dict[str, dict[str, float]] = {}
    for scen_name, drivers in base.items():
        merged = dict(drivers)
        merged.update(overrides.get(scen_name, {}))
        out[scen_name] = {k: float(merged[k]) for k in DRIVER_KEYS}
        validate_drivers(out[scen_name], allow_shrinking=True)
    return out


def preset_for_industry(sector: str | None, industry: str | None) -> str:
    """Suggest a preset key from a company's sector and industry, or ''."""
    text = f"{sector or ''} {industry or ''}".lower()
    if any(word in text for word in ("bank", "insurance", "reit", "real estate")):
        return ""
    if any(word in text for word in ("software", "information technology", "internet", "technology")):
        return "software"
    if any(word in text for word in ("retail", "consumer", "restaurant", "apparel", "e-commerce")):
        return "retail"
    if any(word in text for word in ("manufactur", "industrial", "machinery", "automotive", "chemical", "steel")):
        return "manufacturing"
    return ""


# ---------------------------------------------------------------------------
# 19. Scenario snapshots and share links
# ---------------------------------------------------------------------------


def encode_state(state: Mapping[str, Any]) -> str:
    """Encode a small input state dict as a URL-safe text token."""
    import base64
    import json
    import zlib

    if not isinstance(state, Mapping):
        raise ValueError("State to encode must be a dictionary.")
    try:
        raw = json.dumps(dict(state), sort_keys=True, separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValueError(f"State could not be turned into JSON: {exc}") from None
    packed = zlib.compress(raw, 9)
    return base64.urlsafe_b64encode(packed).decode("ascii")


def decode_state(token: str) -> dict[str, Any]:
    """Decode a token from encode_state(). Raises ValueError on bad input."""
    import base64
    import json
    import zlib

    text = str(token or "").strip()
    if not text:
        raise ValueError("Share link has no state text.")
    try:
        padded = text + "=" * (-len(text) % 4)
        raw = zlib.decompress(base64.urlsafe_b64decode(padded.encode("ascii")))
        obj = json.loads(raw.decode("utf-8"))
    except Exception:
        raise ValueError("Share link state is not valid.") from None
    if not isinstance(obj, dict):
        raise ValueError("Share link state is not valid.")
    return obj


def scenarios_to_json(
    scenarios: Mapping[str, Mapping[str, Any]],
    *,
    seasonality: Sequence[float] | None = None,
    label: str = "",
    headcount: Any = None,
) -> str:
    """Serialise scenarios (and optional seasonality and headcount) to JSON text."""
    import json

    scen = _copy_scenarios(scenarios)
    for drivers in scen.values():
        validate_drivers(drivers, allow_shrinking=True)
    payload: dict[str, Any] = {
        "version": 1,
        "label": str(label or ""),
        "scenarios": scen,
    }
    if seasonality is not None:
        weights, _ = normalise_seasonality(seasonality)
        payload["seasonality"] = [float(w) for w in weights]
    if headcount is not None:
        plan = normalise_headcount_plan(headcount)
        payload["headcount"] = [
            {
                "role": str(r["role"]),
                "start_month": int(r["start_month"]),
                "monthly_salary": float(r["monthly_salary"]),
                "count": int(r["count"]),
            }
            for _, r in plan.iterrows()
        ]
    return json.dumps(payload, sort_keys=True, indent=2)


def scenarios_from_json(text: str) -> dict[str, Any]:
    """Read scenarios saved by scenarios_to_json(). Raises ValueError on bad input."""
    import json

    try:
        obj = json.loads(str(text))
    except Exception:
        raise ValueError("Saved scenario file is not valid JSON.") from None
    if not isinstance(obj, dict) or not isinstance(obj.get("scenarios"), dict):
        raise ValueError("Saved scenario file has no scenarios.")
    scen: dict[str, dict[str, float]] = {}
    for name, drivers in obj["scenarios"].items():
        if not isinstance(drivers, Mapping):
            raise ValueError(f"Scenario '{name}' is not a set of drivers.")
        missing = [k for k in DRIVER_KEYS if k not in drivers]
        if missing:
            raise ValueError(f"Scenario '{name}' is missing drivers: {', '.join(missing)}.")
        scen[str(name)] = {k: _number(drivers, k) for k in DRIVER_KEYS}
        validate_drivers(scen[str(name)], allow_shrinking=True)
    out: dict[str, Any] = {"label": str(obj.get("label") or ""), "scenarios": scen}
    if "seasonality" in obj:
        weights, _ = normalise_seasonality(obj["seasonality"])
        out["seasonality"] = [float(w) for w in weights]
    if "headcount" in obj and obj["headcount"] is not None:
        plan = normalise_headcount_plan(obj["headcount"])
        out["headcount"] = [
            {
                "role": str(r["role"]),
                "start_month": int(r["start_month"]),
                "monthly_salary": float(r["monthly_salary"]),
                "count": int(r["count"]),
            }
            for _, r in plan.iterrows()
        ]
    return out


# ---------------------------------------------------------------------------
# 20. Board memo (printable HTML)
# ---------------------------------------------------------------------------


def build_memo_html(
    title: str,
    subtitle: str,
    kpis: Sequence[Mapping[str, Any]],
    tables: Sequence[Mapping[str, Any]],
    commentary: str = "",
    notes: Sequence[str] = (),
) -> str:
    """Build a one-page printable HTML memo. Open in a browser and print to PDF.

    kpis: mappings with label, value and optional sub.
    tables: mappings with title, columns (list of str) and rows (list of lists of str).
    """
    import html as _html

    def esc(value: Any) -> str:
        return _html.escape(str(value))

    kpi_html = "".join(
        '<div class="kpi"><div class="k">'
        + esc(k.get("label", ""))
        + '</div><div class="v">'
        + esc(k.get("value", ""))
        + '</div>'
        + (f'<div class="s">{esc(k.get("sub", ""))}</div>' if k.get("sub") else "")
        + "</div>"
        for k in kpis
    )
    table_parts: list[str] = []
    for table in tables:
        cols = list(table.get("columns") or [])
        head = "".join(f"<th>{esc(c)}</th>" for c in cols)
        body = "".join(
            "<tr>" + "".join(f"<td>{esc(cell)}</td>" for cell in row) + "</tr>"
            for row in (table.get("rows") or [])
        )
        table_parts.append(
            f'<h2>{esc(table.get("title", ""))}</h2>'
            f'<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'
        )
    notes_html = "".join(f"<li>{esc(n)}</li>" for n in notes)
    return (
        "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>"
        f"<title>{esc(title)}</title>"
        "<style>"
        "body{font-family:Georgia,'Times New Roman',serif;color:#14213d;margin:32px auto;max-width:900px;line-height:1.45;padding:0 20px}"
        "h1{font-size:26px;margin:0 0 4px}h2{font-size:16px;margin:24px 0 8px;border-bottom:2px solid #14213d;padding-bottom:4px}"
        ".sub{color:#5a6478;margin-bottom:18px}.kpis{display:flex;flex-wrap:wrap;gap:12px;margin:16px 0}"
        ".kpi{border:1px solid #c9d2e3;border-radius:8px;padding:10px 14px;min-width:170px;flex:1}"
        ".k{font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:#5a6478}.v{font-size:20px;font-weight:700;margin-top:2px}.s{font-size:11px;color:#5a6478;margin-top:2px}"
        "table{width:100%;border-collapse:collapse;font-size:13px;margin-bottom:8px}th,td{text-align:left;padding:6px 8px;border-bottom:1px solid #d9e0ec}th{background:#eef2f8;font-size:11px;text-transform:uppercase;letter-spacing:.04em}"
        ".commentary{background:#f4f7fb;border-left:4px solid #2f6fde;padding:12px 14px;margin:18px 0;font-size:14px}"
        ".notes{font-size:12px;color:#5a6478}@media print{body{margin:12mm}.kpi{break-inside:avoid}h2{break-after:avoid}}"
        "</style></head><body>"
        f"<h1>{esc(title)}</h1><div class='sub'>{esc(subtitle)}</div>"
        f"<div class='kpis'>{kpi_html}</div>"
        + (f'<div class="commentary">{esc(commentary)}</div>' if commentary else "")
        + "".join(table_parts)
        + (f'<ul class="notes">{notes_html}</ul>' if notes_html else "")
        + "</body></html>"
    )


# ---------------------------------------------------------------------------
# 21. Grounding for the auto commentary
# ---------------------------------------------------------------------------


def commentary_grounding(
    variance_df: pd.DataFrame,
    flagged_df: pd.DataFrame | None,
    flexible: pd.DataFrame | None = None,
    *,
    period_label: str = "full year",
) -> list[dict[str, str]]:
    """Say which number or rule each auto-commentary sentence came from."""
    if variance_df is None or len(variance_df) == 0:
        raise ValueError("Commentary grounding needs a variance table.")
    totals = variance_totals(variance_df)
    root = totals[totals["Line"].isin(["Revenue", "COGS", "Opex"])].copy()
    if root.empty:
        root = totals[totals["Line"] != "EBIT"].copy()
    flagged = flagged_df if isinstance(flagged_df, pd.DataFrame) else pd.DataFrame()
    flagged_lines = set(flagged["Line"]) if "Line" in flagged.columns else set()
    adverse = root[root["Status"] == "Unfavourable"].copy()
    has_flag = len(flagged) > 0 and len(adverse) > 0
    sources = [
        {
            "Sentence": "1 · size of the miss",
            "Basis": (
                f"Variance table, {period_label}: actual minus budget. Adverse lines above 5%: "
                + (", ".join(sorted(flagged_lines)) if flagged_lines else "none")
                + "."
            ),
        }
    ]
    if has_flag:
        if any(ln in ("COGS", "Opex") for ln in flagged_lines) and isinstance(flexible, pd.DataFrame) and len(flexible):
            try:
                fs = flexible_summary(flexible)
                bits = []
                for ln in fs["Line"]:
                    if ln in flagged_lines:
                        row = fs[fs["Line"] == ln].iloc[0]
                        bits.append(
                            f"{ln} volume {_money(row['Volume variance'])} vs efficiency {_money(row['Efficiency variance'])}"
                        )
                basis2 = "Flexible budget: " + "; ".join(bits) + "."
            except Exception:
                basis2 = "Flexible budget table."
        else:
            basis2 = "Commentary rule: this line is usually driven by the lines above it."
    else:
        basis2 = "Threshold rule: no adverse line was above 5%, so there is no exception to explain."
    sources.append({"Sentence": "2 · likely cause", "Basis": basis2})
    sources.append(
        {
            "Sentence": "3 · action",
            "Basis": "Commentary rule for the flagged line; it is a prompt, not a finding in the data.",
        }
    )
    return sources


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
