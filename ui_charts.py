"""Charts and small HTML helpers for the FP&A Forecast Engine page."""

from __future__ import annotations

import calendar
import html
import math
from typing import Any, Iterable, Sequence

import numpy as np
import pandas as pd

from lw_charts import LWChart, build_chart
from ui_theme import chart_colors

MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------


def _bad(x: Any) -> bool:
    return x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x)))


def money(x: Any, dec: int = 0) -> str:
    if _bad(x):
        return "n/a"
    v = float(x)
    return f"{'-' if v < 0 else ''}${abs(v):,.{dec}f}"


def money_compact(x: Any, dec: int = 1) -> str:
    """Compact money for narrow cards: $355.7B, $170.5M, $1.2K. Never breaks a digit group."""
    if _bad(x):
        return "n/a"
    v = float(x)
    sign = "-" if v < 0 else ""
    a = abs(v)
    if a >= 1e9:
        return f"{sign}${a / 1e9:,.{dec}f}B"
    if a >= 1e6:
        return f"{sign}${a / 1e6:,.{dec}f}M"
    if a >= 1e3:
        return f"{sign}${a / 1e3:,.{dec}f}K"
    return money(x, 0)


def money_span(x: Any, dec: int = 0, *, positive_class: bool = False) -> str:
    """Money with a red class when negative (and optional green when positive)."""
    if _bad(x):
        return "n/a"
    v = float(x)
    text = money(v, dec)
    if v < 0:
        return f'<span class="neg">{text}</span>'
    if positive_class and v > 0:
        return f'<span class="pos">{text}</span>'
    return text


def signed_money(x: Any, dec: int = 0) -> str:
    if _bad(x):
        return "n/a"
    v = float(x)
    sign = "+" if v > 0 else ("-" if v < 0 else "")
    return f"{sign}${abs(v):,.{dec}f}"


def pct(x: Any, dec: int = 1) -> str:
    if _bad(x):
        return "n/a"
    v = float(x) * 100
    if round(v, dec) == 0:
        v = 0.0
    return f"{v:.{dec}f}%"


def pct_span(x: Any, dec: int = 1) -> str:
    if _bad(x):
        return "n/a"
    return f'{pct(x, dec)}' if float(x) >= 0 else f'<span class="neg">{pct(x, dec)}</span>'


def month_label(period: Any) -> str:
    try:
        return f"{MONTH_NAMES[period.month - 1]} {period.year}"
    except AttributeError:
        return str(period)


def month_short(period: Any) -> str:
    try:
        return MONTH_NAMES[period.month - 1]
    except AttributeError:
        return str(period)[-2:]


def chip(status: str) -> str:
    key = str(status).strip().lower()
    if key in ("favourable", "actual", "yes", "on track"):
        cls = "good" if key != "actual" else "accent"
    elif key in ("unfavourable", "no"):
        cls = "bad"
    elif key == "budget":
        cls = "neutral"
    elif key == "on budget":
        cls = "neutral"
    else:
        cls = "neutral"
    return f'<span class="chip {cls}">{status}</span>'


def callout_html(kind: str, body: str, title: str | None = None) -> str:
    head = f'<span class="callout-title">{title}</span>' if title else ""
    return f'<div class="callout {kind}">{head}{body}</div>'


def metric_grid(cards: Sequence[dict[str, str]]) -> str:
    parts = [
        '<style>.metric-value.wrap { white-space: normal; overflow: visible; '
        'text-overflow: clip; overflow-wrap: anywhere; }</style>',
        '<div class="metric-grid">',
    ]
    for card in cards:
        tone = card.get("tone", "")
        value_cls = f"metric-value {tone}".strip()
        value_text = str(card.get("value", ""))
        if card.get("wrap") or (
            " " in value_text and any(ch.isalpha() for ch in value_text) and len(value_text) > 12
        ):
            value_cls += " wrap"
        title = card.get("title") or card.get("tooltip")
        title_attr = f' title="{html.escape(str(title))}"' if title else ""
        parts.append(
            '<div class="metric-card">'
            f'<div class="metric-label">{card["label"]}</div>'
            f'<div class="{value_cls}"{title_attr}>{card["value"]}</div>'
            f'<div class="metric-sub">{card.get("sub", "")}</div>'
            "</div>"
        )
    parts.append("</div>")
    return "".join(parts)


def section_head_html(num: str, title: str, desc: str) -> str:
    return (
        '<div class="section-head">'
        f'<div class="section-num">{num}</div>'
        f'<div><div class="section-title">{title}</div>'
        f'<div class="section-desc">{desc}</div></div>'
        "</div>"
    )


def html_table(
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
    *,
    numeric_cols: Iterable[int] = (),
    row_classes: Sequence[str] | None = None,
    table_class: str = "",
) -> str:
    numeric = set(numeric_cols)
    head = "".join(
        f'<th class="{"num" if i in numeric else ""}">{h}</th>'
        for i, h in enumerate(headers)
    )
    body: list[str] = []
    for r_i, row in enumerate(rows):
        cls = row_classes[r_i] if row_classes is not None and r_i < len(row_classes) else ""
        cells = "".join(
            f'<td class="{"num" if c_i in numeric else ""}">{cell}</td>'
            for c_i, cell in enumerate(row)
        )
        body.append(f'<tr class="{cls}">{cells}</tr>')
    return (
        f'<div class="table-wrap"><table class="fpa-table {table_class}">'
        f"<thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table></div>"
    )


# ---------------------------------------------------------------------------
# Lightweight Charts helpers (pinned v5.4.0 standalone build)
# ---------------------------


def _month_axis(index: pd.PeriodIndex) -> tuple[list[int], list[str]]:
    times: list[int] = []
    labels: list[str] = []
    for p in index:
        times.append(int(pd.Period(p, freq="M").start_time.timestamp()))
        labels.append(MONTH_NAMES[p.month - 1])
    return times, labels


def _points(
    times: Sequence[int],
    values: Sequence[float],
    colors: Sequence[str] | None = None,
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for i, (t, v) in enumerate(zip(times, values)):
        pt: dict[str, Any] = {"time": t, "value": float(v)}
        if colors is not None:
            pt["color"] = colors[i]
        out.append(pt)
    return out


def _chart_colors_for_series(values: Sequence[float], col: dict[str, str]) -> list[str]:
    return [col["pos"] if float(v) >= 0 else col["neg"] for v in values]


def scenario_revenue_figure(runs: dict[str, pd.DataFrame], selected: str, dark: bool) -> LWChart:
    col = chart_colors(dark)
    worst = runs["Worst"]
    base = runs["Base"]
    best = runs["Best"]
    times, labels = _month_axis(base.index)
    price_format = "money"
    series = [
        {
            "type": "line",
            "color": col["worst"],
            "line_width": 2,
            "line_style": "dashed",
            "data": _points(times, worst["Revenue"].to_numpy()),
        },
        {
            "type": "line",
            "color": col["base"],
            "line_width": 2,
            "data": _points(times, base["Revenue"].to_numpy()),
        },
        {
            "type": "line",
            "color": col["best"],
            "line_width": 2,
            "line_style": "dashed",
            "data": _points(times, best["Revenue"].to_numpy()),
        },
    ]
    pane = {
        "show_time": True,
        "show_grid_x": False,
        "price_format": price_format,
        "time_labels": labels,
        "series": series,
        "height": 1,
    }
    legend = [
        {"label": "Worst", "color": col["worst"]},
        {"label": "Base", "color": col["base"]},
        {"label": "Best", "color": col["best"]},
    ]
    return build_chart({"panes": [pane], "legend": legend}, dark=dark, height=360)


def pnl_figure(pnl: pd.DataFrame, dark: bool, scenario: str) -> LWChart:
    col = chart_colors(dark)
    times, labels = _month_axis(pnl.index)
    revenue_colors = [col["base"] for _ in pnl["Revenue"]]
    ebit_colors = _chart_colors_for_series(pnl["EBIT"], col)
    tax_colors = [col["muted_bar"] for _ in pnl["Tax"]]
    panes = [
        {
            "title": "Monthly revenue",
            "show_time": False,
            "show_grid_x": False,
            "price_format": "money",
            "time_labels": labels,
            "series": [
                {
                    "type": "histogram",
                    "color": col["base"],
                    "data": _points(times, pnl["Revenue"].to_numpy(), revenue_colors),
                }
            ],
            "height": 0.34,
        },
        {
            "title": "Monthly EBIT",
            "show_time": False,
            "show_grid_x": False,
            "price_format": "money",
            "time_labels": labels,
            "series": [
                {
                    "type": "histogram",
                    "color": col["base"],
                    "data": _points(times, pnl["EBIT"].to_numpy(), ebit_colors),
                }
            ],
            "height": 0.33,
        },
        {
            "title": "Monthly tax",
            "show_time": True,
            "show_grid_x": False,
            "price_format": "money",
            "time_labels": labels,
            "series": [
                {
                    "type": "histogram",
                    "color": col["muted_bar"],
                    "data": _points(times, pnl["Tax"].to_numpy(), tax_colors),
                }
            ],
            "height": 0.33,
        },
    ]
    return build_chart({"panes": panes}, dark=dark, height=420)


def summary_figure(summary: pd.DataFrame, dark: bool) -> LWChart:
    col = chart_colors(dark)
    times, labels = _month_axis(summary.index)
    panes = [
        {
            "title": "Revenue by scenario",
            "show_time": True,
            "show_grid_x": False,
            "price_format": "money",
            "time_labels": labels,
            "series": [
                {
                    "type": "histogram",
                    "color": col["base"],
                    "data": _points(times, summary["Revenue"].to_numpy()),
                }
            ],
            "height": 1,
        }
    ]
    return build_chart({"panes": panes}, dark=dark, height=260)


def tornado_figure(sens: pd.DataFrame, labels: dict[str, str], dark: bool) -> LWChart:
    col = chart_colors(dark)
    items = list(sens.index)
    times = list(range(len(items)))
    values = [float(sens.loc[i, "swing"]) for i in items]
    colors = [col["pos"] if v >= 0 else col["neg"] for v in values]
    panes = [
        {
            "title": "Sensitivity swing",
            "show_time": False,
            "show_grid_x": False,
            "price_format": "money",
            "time_labels": [labels.get(i, i) for i in items],
            "series": [
                {
                    "type": "histogram",
                    "color": col["base"],
                    "data": _points(times, values, colors),
                }
            ],
            "height": 1,
        }
    ]
    return build_chart({"panes": panes}, dark=dark, height=300)


def mc_figure(samples: np.ndarray, p10: float, p50: float, p90: float, dark: bool) -> LWChart:
    col = chart_colors(dark)
    series = [
        {
            "type": "line",
            "color": col["base"],
            "line_width": 2,
            "data": _points(list(range(len(samples))), samples.tolist()),
        }
    ]
    pane = {
        "show_time": False,
        "show_grid_x": False,
        "price_format": "money",
        "time_labels": [str(i) for i in range(len(samples))],
        "series": series,
        "height": 1,
    }
    return build_chart({"panes": [pane]}, dark=dark, height=280)


def breakeven_figure(
    pnl: pd.DataFrame,
    be_customers: Sequence[float],
    dark: bool,
    turn_month: Any,
) -> LWChart:
    return _breakeven_chart(
        pnl.index,
        pnl["Customers"].to_numpy(),
        be_customers,
        dark,
        turn_month,
        "Base plan customers",
        "Customers needed to break even",
        price_format="count",
        height=300,
    )


def breakeven_revenue_figure(
    pnl: pd.DataFrame,
    be_revenue: Sequence[float | None],
    dark: bool,
    turn_month: Any,
) -> LWChart:
    return _breakeven_chart(
        pnl.index,
        pnl["Revenue"].to_numpy(),
        be_revenue,
        dark,
        turn_month,
        "Base plan revenue",
        "Revenue needed to break even",
        price_format="money",
        height=300,
    )


def rolling_figure(rolling: pd.DataFrame, sources: Sequence[str], dark: bool) -> LWChart:
    col = chart_colors(dark)
    times, labels = _month_axis(rolling.index)
    bar_colors = [col["base"] if s == "Actual" else col["muted_bar"] for s in sources]
    panes = [
        {
            "title": "Monthly revenue",
            "show_time": False,
            "show_grid_x": False,
            "price_format": "money",
            "time_labels": labels,
            "series": [
                {
                    "type": "histogram",
                    "color": col["base"],
                    "data": _points(times, rolling["Revenue"].to_numpy(), bar_colors),
                }
            ],
            "height": 0.56,
        },
        {
            "title": "Monthly EBIT",
            "show_time": True,
            "show_grid_x": False,
            "price_format": "money",
            "time_labels": labels,
            "series": [
                {
                    "type": "histogram",
                    "color": col["base"],
                    "data": _points(times, rolling["EBIT"].to_numpy(), bar_colors),
                }
            ],
            "height": 0.44,
        },
    ]
    legend = [
        {"label": "Actual months", "color": col["base"]},
        {"label": "Budget months", "color": col["muted_bar"]},
    ]
    return build_chart({"panes": panes, "legend": legend}, dark=dark, height=390)
