"""Stock edition: real-company data from Yahoo Finance on the FP&A engine.

The sample driver model in fpa.py stays as it is. This module maps a real
company's reported financials onto the same monthly engine:

- "Customers" are revenue dollars: ARPU is fixed at 1.0 and churn at 0, so the
  engine's Revenue line is the company's revenue in dollars.
- Revenue growth, cost of revenue %, operating expense, tax rate and recent
  growth history come from the company's income statement (actuals).
- Everything the statements do not report (next-year growth, scenario offsets,
  opex inflation, flat seasonality) is an explicit assumption, labelled so.

Outputs are projections for education, not investment advice.
"""

from __future__ import annotations

import csv
import dataclasses
import functools
import json
import math
import os
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

import fpa

_HERE = os.path.dirname(os.path.abspath(__file__))
COMPANIES_PATH = os.path.join(_HERE, "data", "companies_us.csv")
CACHE_DIR = os.path.join(_HERE, ".cache", "stock_financials")

NOT_ADVICE = (
    "Projection for education only, not investment advice. Actuals come from "
    "Yahoo Finance (yfinance); assumptions are labelled and can be wrong."
)

LIST_LABELS = {
    "sp500": "S&P 500",
    "russell2000": "Russell 2000",
    "nasdaq": "NASDAQ",
}

FLAT_SEASONALITY = tuple([1.0] * fpa.N_MONTHS)

SOURCE_URL = "https://finance.yahoo.com (via yfinance)"
# yfinance 1.9 returns CamelCase labels; older versions use spaced labels.
REVENUE_ROWS = ("Total Revenue", "TotalRevenue", "Operating Revenue", "OperatingRevenue")
COGS_ROWS = (
    "Cost Of Revenue",
    "CostOfRevenue",
    "Reconciled Cost Of Revenue",
    "ReconciledCostOfRevenue",
)
OPEX_ROWS = ("Operating Expense", "OperatingExpense")
OPINC_ROWS = ("Operating Income", "OperatingIncome", "EBIT")
PRETAX_ROWS = ("Pretax Income", "PretaxIncome")
TAX_ROWS = ("Tax Provision", "TaxProvision")
NET_ROWS = (
    "Net Income Common Stockholders",
    "NetIncomeCommonStockholders",
    "Net Income",
    "NetIncome",
)


@dataclass
class Financials:
    ticker: str
    name: str
    sector: str = ""
    industry: str = ""
    quote_type: str = ""
    currency: str = "USD"
    fiscal_year: str = ""
    prior_fiscal_year: str = ""
    revenue: float | None = None
    prior_revenue: float | None = None
    cogs: float | None = None
    opex: float | None = None
    operating_income: float | None = None
    pretax_income: float | None = None
    tax: float | None = None
    net_income: float | None = None
    revenue_history: list[tuple[str, float]] = field(default_factory=list)
    fiscal_year_end: str = ""
    history: list[dict[str, Any]] = field(default_factory=list)
    source: str = SOURCE_URL


@dataclass
class StockModel:
    ticker: str
    name: str
    fiscal_year: str
    prior_fiscal_year: str
    base_growth: float
    worst_growth: float
    best_growth: float
    cogs_pct: float
    opex_annual: float
    opex_growth_annual: float
    tax_rate: float
    tax_rate_actual: bool
    scenarios: dict[str, dict[str, float]]
    runs: dict[str, pd.DataFrame]
    summary: pd.DataFrame
    tornado: pd.DataFrame
    mc: fpa.MonteCarloResult | None
    breakeven: dict[str, Any]
    be_revenue_monthly: list[float]
    commentary: str
    top_lever: str
    cash_flow: pd.DataFrame | None = None
    cash_summary: dict[str, Any] | None = None


@dataclass
class StockResult:
    ticker: str
    name: str
    status: str  # "ok" or "clear"
    reason: str
    message: str
    lists: str
    exchange: str
    financials: Financials | None = None
    model: StockModel | None = None


# ---------------------------------------------------------------------------
# Company database and search
# ---------------------------------------------------------------------------


@functools.lru_cache(maxsize=1)
def load_companies(path: str = COMPANIES_PATH) -> pd.DataFrame:
    """Load data/companies_us.csv as ticker, name, sources, exchange."""
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    df["ticker"] = df["ticker"].str.upper().str.strip()
    df["name"] = df["name"].str.strip()
    df["sources"] = df["sources"].str.strip()
    df["exchange"] = df["exchange"].str.strip()
    return df


def normalise_ticker(text: str) -> str:
    return str(text).strip().upper().replace(".", "-").replace("/", "-")


def lists_label(sources: str) -> str:
    return ", ".join(LIST_LABELS.get(s, s) for s in str(sources).split(";") if s)


def search_companies(query: str, limit: int = 40) -> pd.DataFrame:
    """Find companies by ticker or name. Exact ticker first, then prefix, then name."""
    companies = load_companies()
    q = str(query or "").strip()
    if not q:
        return companies.head(0)
    tq = normalise_ticker(q)
    ql = q.lower()
    exact = companies[companies["ticker"] == tq]
    prefix = companies[
        companies["ticker"].str.startswith(tq) & (companies["ticker"] != tq)
    ]
    name = companies[
        companies["name"].str.lower().str.contains(ql, regex=False)
        & ~companies["ticker"].isin(exact["ticker"])
        & ~companies["ticker"].isin(prefix["ticker"])
    ]
    out = pd.concat([exact, prefix, name], ignore_index=True)
    return out.head(int(limit))


def pick_company(text: str) -> pd.Series | None:
    """Return the best database row for a ticker or a company name, or None."""
    q = str(text or "").strip()
    if not q:
        return None
    companies = load_companies()
    tq = normalise_ticker(q)
    exact = companies[companies["ticker"] == tq]
    if len(exact):
        return exact.iloc[0]
    ql = q.lower()
    exact_name = companies[companies["name"].str.lower() == ql]
    if len(exact_name):
        return exact_name.iloc[0]
    found = search_companies(q, limit=1)
    return found.iloc[0] if len(found) else None


# ---------------------------------------------------------------------------
# Yahoo Finance fetch
# ---------------------------------------------------------------------------


def _row_value(frame: pd.DataFrame, names: tuple[str, ...], col: Any) -> float | None:
    if frame is None or frame.empty or col not in frame.columns:
        return None
    for label in names:
        if label in frame.index:
            try:
                value = frame.loc[label, col]
            except Exception:
                continue
            if isinstance(value, pd.Series):
                value = value.iloc[0]
            try:
                number = float(value)
            except (TypeError, ValueError):
                continue
            if math.isfinite(number):
                return number
    return None


def _fiscal_label(col: Any) -> str:
    try:
        return f"FY{pd.Timestamp(col).year}"
    except Exception:
        return str(col)


def extract_financials(ticker: str, info: dict, income: pd.DataFrame) -> Financials:
    """Turn a yfinance info dict and yearly income statement into Financials."""
    ticker = normalise_ticker(ticker)
    name = ""
    if isinstance(info, dict):
        name = str(info.get("longName") or info.get("shortName") or "").strip()
    if not name:
        try:
            row = pick_company(ticker)
            if row is not None:
                name = str(row["name"])
        except Exception:
            name = ""
    fin = Financials(
        ticker=ticker,
        name=name or ticker,
        sector=str(info.get("sector") or "").strip() if isinstance(info, dict) else "",
        industry=str(info.get("industry") or "").strip() if isinstance(info, dict) else "",
        quote_type=str(info.get("quoteType") or "").strip() if isinstance(info, dict) else "",
        currency=str(info.get("financialCurrency") or "USD").strip() if isinstance(info, dict) else "USD",
    )
    if income is None or not isinstance(income, pd.DataFrame) or income.empty:
        return fin
    cols = [c for c in income.columns if pd.notna(c)]
    try:
        cols = sorted(cols, reverse=True)
    except Exception:
        cols = list(cols)
    if not cols:
        return fin
    # Yahoo sometimes fills only a few rows in the newest column (a partial
    # year). Use the latest column that has revenue, cost of revenue and
    # operating income; fall back to the newest column with revenue.
    selected_idx = 0
    for idx, col in enumerate(cols):
        rev = _row_value(income, REVENUE_ROWS, col)
        cogs = _row_value(income, COGS_ROWS, col)
        opinc = _row_value(income, OPINC_ROWS, col)
        if rev is not None and cogs is not None and opinc is not None:
            selected_idx = idx
            break
    else:
        for idx, col in enumerate(cols):
            if _row_value(income, REVENUE_ROWS, col) is not None:
                selected_idx = idx
                break
    latest = cols[selected_idx]
    prior = cols[selected_idx + 1] if len(cols) > selected_idx + 1 else None
    fin.fiscal_year = _fiscal_label(latest)
    try:
        fin.fiscal_year_end = pd.Timestamp(latest).strftime("%Y-%m-%d")
    except Exception:
        fin.fiscal_year_end = ""
    fin.prior_fiscal_year = _fiscal_label(prior) if prior is not None else ""
    fin.revenue = _row_value(income, REVENUE_ROWS, latest)
    fin.cogs = _row_value(income, COGS_ROWS, latest)
    fin.operating_income = _row_value(income, OPINC_ROWS, latest)
    fin.opex = _row_value(income, OPEX_ROWS, latest)
    fin.pretax_income = _row_value(income, PRETAX_ROWS, latest)
    fin.tax = _row_value(income, TAX_ROWS, latest)
    fin.net_income = _row_value(income, NET_ROWS, latest)
    if prior is not None:
        fin.prior_revenue = _row_value(income, REVENUE_ROWS, prior)
    if fin.opex is None and None not in (fin.revenue, fin.cogs, fin.operating_income):
        fin.opex = fin.revenue - fin.cogs - fin.operating_income
    history: list[tuple[str, float]] = []
    full_history: list[dict[str, Any]] = []
    for col in reversed(cols[selected_idx:]):
        rev = _row_value(income, REVENUE_ROWS, col)
        if rev is None:
            continue
        history.append((_fiscal_label(col), rev))
        row_cogs = _row_value(income, COGS_ROWS, col)
        row_opinc = _row_value(income, OPINC_ROWS, col)
        row_opex = _row_value(income, OPEX_ROWS, col)
        if row_opex is None and row_opinc is not None and row_cogs is not None:
            row_opex = rev - row_cogs - row_opinc
        try:
            end_text = pd.Timestamp(col).strftime("%Y-%m-%d")
        except Exception:
            end_text = ""
        full_history.append(
            {
                "year": _fiscal_label(col),
                "fiscal_year_end": end_text,
                "revenue": rev,
                "cogs": row_cogs,
                "opex": row_opex,
                "operating_income": row_opinc,
                "pretax_income": _row_value(income, PRETAX_ROWS, col),
                "tax": _row_value(income, TAX_ROWS, col),
                "net_income": _row_value(income, NET_ROWS, col),
            }
        )
    fin.revenue_history = history
    fin.history = full_history
    return fin


def _cached_financials_path(ticker: str) -> str:
    return os.path.join(CACHE_DIR, f"{normalise_ticker(ticker)}.json")


def _load_cached_financials(ticker: str) -> Financials | None:
    path = _cached_financials_path(ticker)
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            obj = json.load(fh)
    except Exception:
        return None
    try:
        allowed = {f.name for f in dataclasses.fields(Financials)}
        data = {k: v for k, v in obj.items() if k in allowed}
        hist = data.get("revenue_history") or []
        data["revenue_history"] = [(str(a), float(b)) for a, b in hist]
        return Financials(**data)
    except Exception:
        return None


def _save_cached_financials(fin: Financials) -> None:
    if not (fin.fiscal_year or fin.revenue is not None):
        return
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        obj = dataclasses.asdict(fin)
        obj["revenue_history"] = [[a, b] for a, b in fin.revenue_history]
        with open(_cached_financials_path(fin.ticker), "w", encoding="utf-8") as fh:
            json.dump(obj, fh)
    except Exception:
        pass


def fetch_financials(ticker: str) -> Financials:
    """Pull real yearly financials from Yahoo Finance for one ticker.

    Results are cached on disk under .cache/stock_financials/ so a rerun does
    not hit Yahoo Finance again.
    """
    ticker = normalise_ticker(ticker)
    cached = _load_cached_financials(ticker)
    if cached is not None:
        return cached
    import yfinance as yf

    tk = yf.Ticker(ticker)
    info: dict = {}
    try:
        raw_info = tk.info
        if isinstance(raw_info, dict):
            info = raw_info
    except Exception:
        info = {}
    income = pd.DataFrame()
    for getter in ("get_income_stmt", "income_stmt"):
        try:
            candidate = getattr(tk, getter)
            frame = candidate(freq="yearly") if getter == "get_income_stmt" else candidate
            if isinstance(frame, pd.DataFrame) and not frame.empty:
                income = frame
                break
        except Exception:
            continue
    fin = extract_financials(ticker, info, income)
    _save_cached_financials(fin)
    return fin


# ---------------------------------------------------------------------------
# Classification: which companies this model can and cannot forecast
# ---------------------------------------------------------------------------


def classify(fin: Financials) -> tuple[str, str]:
    """Return ("ok", "") or (reason, plain message) for a company."""
    ticker = fin.ticker
    label = f"{fin.name} ({ticker})" if fin.name and fin.name != ticker else ticker
    qt = (fin.quote_type or "").upper()
    if qt and qt not in ("EQUITY", "MUTUALFUND_DUMMY"):
        return (
            "not_common_stock",
            f"{label} is not a common stock (Yahoo Finance type: {fin.quote_type}). "
            "This model only covers operating companies.",
        )
    if not qt and not fin.fiscal_year and fin.revenue is None:
        return (
            "no_data",
            f"Yahoo Finance returned no financial statements for {label}. "
            "This can be a SPAC, shell or fund with no statements, a delisted or renamed ticker, "
            "or a temporary Yahoo Finance rate limit; wait a minute and try again.",
        )
    sector = fin.sector.lower()
    industry = fin.industry.lower()
    if "reit" in industry or sector == "real estate":
        return (
            "reit",
            f"{label} is a real estate company or REIT (sector: {fin.sector or 'Real Estate'}). "
            "REIT statements use funds from operations and property gains, not a cost-of-revenue "
            "and operating-income layout, so this model does not forecast it.",
        )
    if "bank" in industry or industry.startswith("banks"):
        return (
            "bank",
            f"{label} is a bank or lender (industry: {fin.industry}). "
            "Banks report net interest income and credit provisions, not revenue, cost of revenue "
            "and operating income, so this model does not forecast it.",
        )
    if "insurance" in industry:
        return (
            "insurer",
            f"{label} is an insurer (industry: {fin.industry}). "
            "Insurers report premiums, claims and reserves, not a cost-of-revenue and operating-income "
            "layout, so this model does not forecast it.",
        )
    if fin.revenue is None:
        if not fin.fiscal_year:
            return (
                "no_data",
                f"Yahoo Finance returned no usable income statement rows for {label}. "
                "This can be a SPAC, shell or fund with no statements, a delisted or renamed ticker, "
                "or a temporary Yahoo Finance rate limit; wait a minute and try again.",
            )
        return (
            "missing_rows",
            f"{label} has no Total Revenue row in its Yahoo Finance income statement, so the "
            "forecast cannot be built. This is common for funds, shells and pre-revenue companies.",
        )
    if not math.isfinite(fin.revenue) or fin.revenue <= 0:
        return (
            "no_revenue",
            f"{label} reports no revenue in {fin.fiscal_year or 'its latest year'}. "
            "A revenue forecast is not meaningful for a company with no revenue.",
        )
    missing: list[str] = []
    if fin.cogs is None or not math.isfinite(fin.cogs):
        missing.append("Cost Of Revenue")
    if fin.operating_income is None or not math.isfinite(fin.operating_income):
        missing.append("Operating Income")
    if fin.opex is None or not math.isfinite(fin.opex):
        missing.append("Operating Expense")
    if missing:
        return (
            "missing_rows",
            f"{label} is missing these income statement rows on Yahoo Finance: "
            f"{', '.join(missing)}. The forecast needs revenue, cost of revenue and operating "
            "income, so it cannot be built for this company.",
        )
    if fin.cogs < 0 or fin.cogs > fin.revenue:
        return (
            "missing_rows",
            f"{label} reports a cost of revenue ({fin.cogs:,.0f}) outside the range 0 to revenue "
            f"({fin.revenue:,.0f}). The cost ratio cannot be used for a forecast.",
        )
    return "ok", ""


# ---------------------------------------------------------------------------
# Model: actuals -> drivers -> full FP&A pipeline
# ---------------------------------------------------------------------------


def _annual_to_monthly_growth(annual: float) -> float:
    annual = max(-0.90, min(0.90, float(annual)))
    return (1.0 + annual) ** (1.0 / fpa.N_MONTHS) - 1.0


def _growth_drivers(annual_growth: float, base: dict[str, float]) -> dict[str, float]:
    """Map an annual revenue growth rate onto engine growth/churn (churn=0)."""
    d = dict(base)
    monthly = _annual_to_monthly_growth(annual_growth)
    if monthly >= 0:
        d["monthly_growth"] = monthly
        d["churn"] = 0.0
    else:
        d["monthly_growth"] = 0.0
        d["churn"] = -monthly
    return d


def historical_growth(fin: Financials) -> list[float]:
    """Year-over-year revenue growth rates from the cleanest available years."""
    hist = fin.revenue_history
    out: list[float] = []
    for (_, prev), (_, cur) in zip(hist, hist[1:]):
        if prev and prev > 0 and cur is not None and math.isfinite(cur):
            out.append(cur / prev - 1.0)
    if not out and fin.prior_revenue and fin.prior_revenue > 0 and fin.revenue:
        out.append(fin.revenue / fin.prior_revenue - 1.0)
    return out


def _clean_number(value: float | None, default: float) -> float:
    if value is None or not isinstance(value, (int, float)) or not math.isfinite(value):
        return default
    return float(value)


def build_model(fin: Financials, heavy: bool = True) -> StockModel:
    """Build scenarios, forecast, tornado, Monte Carlo, break-even, cash and commentary.

    Set heavy=False to skip the Monte Carlo simulation (2,000 runs). The page
    loads the fast model first and runs the simulation only when asked.
    """
    reason, message = classify(fin)
    if reason != "ok":
        raise ValueError(message or f"{fin.ticker} cannot be modelled.")
    revenue = float(fin.revenue)  # type: ignore[arg-type]
    cogs = float(fin.cogs)  # type: ignore[arg-type]
    opex_annual = float(fin.opex)  # type: ignore[arg-type]
    if opex_annual <= 0:
        opex_annual = max(revenue * 1e-6, 1.0)
    cogs_pct = max(0.0, min(0.95, cogs / revenue))

    growth_hist = historical_growth(fin)
    if growth_hist:
        recent = growth_hist[-3:]
        raw_growth = float(np.mean(recent))
        growth_note = "average of the last up to 3 reported yearly growth rates"
    else:
        raw_growth = 0.08
        growth_note = "8% default because only one revenue year is available"
    base_growth = max(-0.25, min(0.45, raw_growth))

    worst_growth = base_growth - 0.05
    best_growth = base_growth + 0.05

    pretax = _clean_number(fin.pretax_income, 0.0)
    tax = _clean_number(fin.tax, 0.0)
    if pretax > 0 and 0.0 <= tax / pretax <= 0.45:
        tax_rate = tax / pretax
        tax_actual = True
    else:
        tax_rate = 0.21
        tax_actual = False

    opex_growth_annual = {"Worst": 0.05, "Base": 0.03, "Best": 0.01}
    base_driver_seed: dict[str, float] = {
        "start_customers": revenue / fpa.N_MONTHS,
        "monthly_growth": 0.0,
        "churn": 0.0,
        "arpu": 1.0,  # one "customer" = one revenue dollar
        "price_rise": 0.0,
        "price_rise_month": 1,
        "cogs_pct": cogs_pct,
        "fixed_opex_start": opex_annual / fpa.N_MONTHS,
        "opex_growth": _annual_to_monthly_growth(0.03),
        "variable_opex_pct": 0.0,
        "tax_rate": tax_rate,
    }
    base_drivers = _growth_drivers(base_growth, base_driver_seed)
    base_monthly = _annual_to_monthly_growth(base_growth)
    base_drivers["start_customers"] = revenue / fpa.N_MONTHS / (1.0 + base_monthly)

    scenarios: dict[str, dict[str, float]] = {}
    for name, growth, cogs_delta, opex_g in (
        ("Worst", worst_growth, 0.01, opex_growth_annual["Worst"]),
        ("Base", base_growth, 0.0, opex_growth_annual["Base"]),
        ("Best", best_growth, -0.01, opex_growth_annual["Best"]),
    ):
        d = _growth_drivers(growth, base_driver_seed)
        d["start_customers"] = revenue / fpa.N_MONTHS / (
            1.0 + _annual_to_monthly_growth(growth)
        )
        d["cogs_pct"] = max(0.0, min(0.97, cogs_pct + cogs_delta))
        d["opex_growth"] = _annual_to_monthly_growth(opex_g)
        d["tax_rate"] = tax_rate
        scenarios[name] = d

    runs = fpa.run_scenarios(scenarios, seasonality=FLAT_SEASONALITY)
    summary = fpa.scenario_summary(runs)
    sens = fpa.tornado("Base", 0.10, "EBIT", scenarios=scenarios, seasonality=FLAT_SEASONALITY)
    top_lever = fpa.tornado_top_lever(sens)

    growth_sd = 0.01
    if len(growth_hist) >= 2:
        hist_sd = float(np.std(growth_hist[-4:], ddof=1)) / math.sqrt(fpa.N_MONTHS)
        growth_sd = max(0.003, min(0.03, hist_sd))
    mc = None
    if heavy:
        mc = fpa.monte_carlo(
            scenarios["Base"],
            n=fpa.MONTE_CARLO_RUNS,
            seed=fpa.MONTE_CARLO_SEED,
            growth_sd=growth_sd,
            churn_sd=0.0,
            arpu_sd=0.03,
            seasonality=FLAT_SEASONALITY,
        )
    be = fpa.breakeven_analysis(scenarios["Base"], runs["Base"], seasonality=FLAT_SEASONALITY)
    be_monthly: list[float] = []
    for month in range(1, fpa.N_MONTHS + 1):
        be_monthly.append(
            fpa.breakeven_customers(scenarios["Base"], month, seasonality=FLAT_SEASONALITY)
        )

    cash_start = revenue * 0.10
    stock_cf = fpa.cash_flow(
        runs["Base"],
        starting_cash=cash_start,
        collection_days=45.0,
        payment_days=45.0,
        capex_monthly=revenue * 0.03 / fpa.N_MONTHS,
    )
    stock_cash_summary = fpa.cash_summary(stock_cf, starting_cash=cash_start)

    model = StockModel(
        ticker=fin.ticker,
        name=fin.name,
        fiscal_year=fin.fiscal_year,
        prior_fiscal_year=fin.prior_fiscal_year,
        base_growth=base_growth,
        worst_growth=worst_growth,
        best_growth=best_growth,
        cogs_pct=cogs_pct,
        opex_annual=opex_annual,
        opex_growth_annual=opex_growth_annual["Base"],
        tax_rate=tax_rate,
        tax_rate_actual=tax_actual,
        scenarios=scenarios,
        runs=runs,
        summary=summary,
        tornado=sens,
        mc=mc,
        breakeven=be,
        be_revenue_monthly=be_monthly,
        commentary="",
        top_lever=top_lever,
        cash_flow=stock_cf,
        cash_summary=stock_cash_summary,
    )
    model.commentary = build_commentary(fin, model, growth_note)
    return model


def analyse_financials(fin: Financials, heavy: bool = True) -> StockResult:
    """Classify and model one set of Financials. Never raises."""
    lists = ""
    exchange = ""
    try:
        row = None
        companies = load_companies()
        match = companies[companies["ticker"] == fin.ticker]
        if len(match):
            row = match.iloc[0]
        if row is not None:
            lists = lists_label(str(row["sources"]))
            exchange = str(row["exchange"])
    except Exception:
        pass
    try:
        reason, message = classify(fin)
        if reason != "ok":
            return StockResult(
                ticker=fin.ticker,
                name=fin.name,
                status="clear",
                reason=reason,
                message=message,
                lists=lists,
                exchange=exchange,
                financials=fin,
            )
        model = build_model(fin) if heavy else build_model(fin, heavy=False)
        return StockResult(
            ticker=fin.ticker,
            name=fin.name,
            status="ok",
            reason="ok",
            message="",
            lists=lists,
            exchange=exchange,
            financials=fin,
            model=model,
        )
    except Exception as exc:  # defensive: a clear message beats a crash
        return StockResult(
            ticker=fin.ticker,
            name=fin.name,
            status="clear",
            reason="error",
            message=(
                f"The forecast for {fin.name} ({fin.ticker}) could not be built from the "
                f"reported statements: {exc}"
            ),
            lists=lists,
            exchange=exchange,
            financials=fin,
        )


def analyse_ticker(ticker: str, heavy: bool = True) -> StockResult:
    """Fetch real financials and build the full stock model. Never raises."""
    ticker = normalise_ticker(ticker)
    try:
        fin = fetch_financials(ticker)
    except Exception as exc:
        try:
            row = pick_company(ticker)
            name = str(row["name"]) if row is not None else ticker
        except Exception:
            name = ticker
        return StockResult(
            ticker=ticker,
            name=name,
            status="clear",
            reason="fetch_error",
            message=(
                f"Yahoo Finance could not be reached for {name} ({ticker}): {exc}. "
                "Check the ticker or try again later."
            ),
            lists="",
            exchange="",
        )
    return analyse_financials(fin, heavy=heavy)


# ---------------------------------------------------------------------------
# Display tables, commentary and view checks live in a second file, loaded
# into this module's namespace (same shim pattern as fpa.py and app.py).
# ---------------------------------------------------------------------------


def _load(name: str) -> None:
    path = os.path.join(_HERE, name)
    with open(path, "r", encoding="utf-8") as handle:
        code = handle.read()
    exec(compile(code, path, "exec"), globals())


_load("_stock_views.py")
