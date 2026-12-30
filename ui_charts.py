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
# ---------------------------------------------------------------------------


def _month_ts(year: int, month: int) -> int:
    return int(calendar.timegm((int(year), int(month), 1, 0, 0, 0)))


def _period_ts(period: Any) -> int:
    try:
        return _month_ts(period.year, period.month)
    except AttributeError:
        ts = pd.Timestamp(period)
        return _month_ts(ts.year, ts.month)


def _rgba(hex_color: str, alpha: float) -> str:
    text = str(hex_color).lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    try:
        r, g, b = int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16)
    except (ValueError, IndexError):
        return str(hex_color)
    return f"rgba({r}, {g}, {b}, {alpha})"


def _points(times: Sequence[int], values: Any, colors: Sequence[str] | None = None) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    vals = list(values)
    for i, (ts, raw) in enumerate(zip(times, vals)):
        if _bad(raw):
            continue
        try:
            value = float(raw)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(value):
            continue
        item: dict[str, Any] = {"time": int(ts), "value": round(value, 4)}
        if colors is not None and i < len(colors):
            item["color"] = colors[i]
        out.append(item)
    return out


def _month_axis(index: Any) -> tuple[list[int], dict[str, str]]:
    months = list(index)
    times = [_period_ts(m) for m in months]
    labels = {str(ts): month_short(m) for ts, m in zip(times, months)}
    return times, labels


# ---------------------------------------------------------------------------
# Chart panels
# ---------------------------------------------------------------------------


def scenario_revenue_figure(runs: dict[str, pd.DataFrame], selected: str, dark: bool) -> LWChart:
    col = chart_colors(dark)
    scenario_colors = {"Worst": col["worst"], "Base": col["base"], "Best": col["best"]}
    months = list(runs[selected].index)
    times = [_period_ts(m) for m in months]
    labels = {str(ts): month_short(m) for ts, m in zip(times, months)}
    series = []
    legend = []
    for name, frame in runs.items():
        is_selected = name == selected
        base_color = scenario_colors.get(name, col["accent"])
        series.append(
            {
                "type": "line",
                "color": base_color if is_selected else _rgba(base_color, 0.72),
                "line_width": 3 if is_selected else 2,
                "data": _points(times, frame["Revenue"].to_numpy()),
            }
        )
        legend.append(
            {
                "label": f"{name}{' (selected)' if is_selected else ''}",
                "color": base_color,
            }
        )
    pane = {
        "show_time": True,
        "price_format": "money",
        "time_labels": labels,
        "series": series,
        "height": 1,
    }
    return build_chart({"panes": [pane], "legend": legend}, dark=dark, height=360)


def pnl_figure(frame: pd.DataFrame, dark: bool, name: str) -> LWChart:
    col = chart_colors(dark)
    times, labels = _month_axis(frame.index)
    revenue = frame["Revenue"].to_numpy()
    ebit = frame["EBIT"].to_numpy()
    ebit_colors = [col["good"] if v >= 0 else col["bad"] for v in ebit]
    panes = [
        {
            "title": f"{name} · Revenue",
            "show_time": False,
            "show_grid_x": False,
            "price_format": "money",
            "time_labels": labels,
            "series": [
                {
                    "type": "histogram",
                    "color": col["base"],
                    "data": _points(times, revenue),
                }
            ],
            "height": 0.58,
        },
        {
            "title": f"{name} · EBIT (green above zero, red below)",
            "show_time": True,
            "show_grid_x": False,
            "price_format": "money",
            "time_labels": labels,
            "series": [
                {
                    "type": "histogram",
                    "color": col["good"],
                    "data": _points(times, ebit, ebit_colors),
                }
            ],
            "height": 0.42,
        },
    ]
    return build_chart({"panes": panes, "legend": []}, dark=dark, height=440)


def summary_figure(summary: pd.DataFrame, dark: bool) -> LWChart:
    col = chart_colors(dark)
    names = list(summary.index)
    times = [_month_ts(2027, i + 1) for i in range(len(names))]
    labels = {str(ts): str(name) for ts, name in zip(times, names)}
    rev_colors_map = {"Worst": col["worst"], "Base": col["base"], "Best": col["best"]}
    rev_colors = [rev_colors_map.get(n, col["base"]) for n in names]
    ebit_values = summary["EBIT"].to_numpy()
    ebit_colors = [col["good"] if v >= 0 else col["bad"] for v in ebit_values]
    panes = [
        {
            "title": "Annual revenue by scenario",
            "show_time": False,
            "show_grid_x": False,
            "price_format": "money",
            "time_labels": labels,
            "bar_spacing": 60,
            "series": [
                {
                    "type": "histogram",
                    "color": col["base"],
                    "data": _points(times, summary["Revenue"].to_numpy(), rev_colors),
                }
            ],
            "height": 0.52,
        },
        {
            "title": "Annual EBIT by scenario (green above zero, red below)",
            "show_time": True,
            "show_grid_x": False,
            "price_format": "money",
            "time_labels": labels,
            "bar_spacing": 60,
            "series": [
                {
                    "type": "histogram",
                    "color": col["good"],
                    "data": _points(times, ebit_values, ebit_colors),
                }
            ],
            "height": 0.48,
        },
    ]
    return build_chart({"panes": panes, "legend": []}, dark=dark, height=340)


def tornado_figure(sens: pd.DataFrame, labels: dict[str, str], dark: bool) -> LWChart:
    col = chart_colors(dark)
    keys = list(sens.index)
    friendly = [labels.get(k, k) for k in keys]
    down_col, up_col = str(sens.columns[0]), str(sens.columns[1])
    times = [_month_ts(2027, i + 1) for i in range(len(keys))]
    time_labels = {str(ts): name for ts, name in zip(times, friendly)}
    down_values = sens[down_col].to_numpy()
    up_values = sens[up_col].to_numpy()
    down_colors = [col["good"] if v >= 0 else col["bad"] for v in down_values]
    up_colors = [col["good"] if v >= 0 else col["bad"] for v in up_values]
    series = [
        {
            "type": "histogram",
            "color": col["bad"],
            "data": _points(times, down_values, down_colors),
        },
        {
            "type": "histogram",
            "color": col["good"],
            "data": _points(times, up_values, up_colors),
        },
    ]
    pane = {
        "title": "Change in annual EBIT",
        "show_time": True,
        "show_grid_x": False,
        "price_format": "money",
        "time_labels": time_labels,
        "bar_spacing": 48,
        "series": series,
        "height": 1,
    }
    legend = [
        {"label": down_col, "color": col["bad"]},
        {"label": up_col, "color": col["good"]},
    ]
    return build_chart({"panes": [pane], "legend": legend}, dark=dark, height=360)


def mc_figure(samples: np.ndarray, p10: float, p50: float, p90: float, dark: bool) -> LWChart:
    col = chart_colors(dark)
    arr = np.asarray(samples, dtype=float)
    arr = arr[np.isfinite(arr)]
    if len(arr) == 0:
        arr = np.array([0.0])
    counts, edges = np.histogram(arr, bins=44)
    centers = (edges[:-1] + edges[1:]) / 2.0
    periods = pd.period_range("2027-01", periods=len(counts), freq="M")
    times = [_period_ts(p) for p in periods]
    labels = {str(ts): money_compact(center) for ts, center in zip(times, centers)}
    data = [{"time": int(ts), "value": int(count)} for ts, count in zip(times, counts)]
    markers = []
    for value, label, color in (
        (p10, "P10", col["accent2"]),
        (p50, "P50", col["text"]),
        (p90, "P90", col["accent2"]),
    ):
        idx = int(np.argmin(np.abs(centers - value)))
        markers.append(
            {
                "time": int(times[idx]),
                "position": "aboveBar",
                "color": color,
                "shape": "arrowDown",
                "text": label,
            }
        )
    pane = {
        "show_time": True,
        "show_grid_x": False,
        "price_format": "count",
        "time_labels": labels,
        "bar_spacing": 8,
        "series": [
            {
                "type": "histogram",
                "color": _rgba(col["accent"], 0.82),
                "data": data,
                "markers": markers,
            }
        ],
        "height": 1,
    }
    legend = [{"label": "Annual EBIT bins · markers show P10 / P50 / P90", "color": col["accent"]}]
    return build_chart({"panes": [pane], "legend": legend}, dark=dark, height=360)


def _breakeven_chart(
    index: Any,
    base_values: Any,
    be_values: Sequence[float | None],
    dark: bool,
    turn_month: Any,
    base_name: str,
    be_name: str,
    *,
    price_format: str,
    height: int = 300,
) -> LWChart:
    col = chart_colors(dark)
    times, labels = _month_axis(index)
    markers = []
    if turn_month is not None:
        try:
            turn_ts = _period_ts(turn_month)
            markers.append(
                {
                    "time": int(turn_ts),
                    "position": "aboveBar",
                    "color": col["good"],
                    "shape": "circle",
                    "text": "Turn",
                }
            )
        except Exception:
            markers = []
    series = [
        {
            "type": "line",
            "color": col["base"],
            "line_width": 3,
            "data": _points(times, base_values),
            "markers": markers,
        },
        {
            "type": "line",
            "color": col["warn"],
            "line_width": 2,
            "line_style": "dashed",
            "data": _points(times, be_values),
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
        {"label": base_name, "color": col["base"]},
        {"label": be_name, "color": col["warn"]},
    ]
    return build_chart({"panes": [pane], "legend": legend}, dark=dark, height=height)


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
