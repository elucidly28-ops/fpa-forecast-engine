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


