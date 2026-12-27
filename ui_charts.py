"""Charts and small HTML helpers for the FP&A Forecast Engine page."""

from __future__ import annotations

import html
import math
from typing import Any, Iterable, Sequence

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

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
    return f"{float(x) * 100:.{dec}f}%"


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
    parts = ['<div class="metric-grid">']
    for card in cards:
        tone = card.get("tone", "")
        value_cls = f"metric-value {tone}".strip()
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
# Chart theme
# ---------------------------------------------------------------------------


def apply_chart_theme(fig, dark: bool, *, height: int = 320, showlegend: bool = True):
    col = chart_colors(dark)
    fig.update_layout(
        template="plotly_dark" if dark else "plotly_white",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, sans-serif", color=col["text"], size=12),
        height=height,
        autosize=True,
        margin=dict(l=6, r=10, t=46 if showlegend else 24, b=6),
        hoverlabel=dict(
            bgcolor=col["hover_bg"],
            bordercolor=col["hover_border"],
            font=dict(color=col["text"], size=12, family="Inter, sans-serif"),
        ),
        showlegend=showlegend,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            x=0,
            font=dict(color=col["text"], size=11.5),
            bgcolor="rgba(0,0,0,0)",
        ),
        bargap=0.28,
        barmode="group",
    )
    fig.update_xaxes(
        tickfont=dict(color=col["axis"], size=11),
        title_font=dict(color=col["axis"], size=11.5),
        gridcolor=col["grid"],
        zerolinecolor=col["zeroline"],
        linecolor=col["grid"],
        showline=False,
        ticks="",
    )
    fig.update_yaxes(
        tickfont=dict(color=col["axis"], size=11),
        title_font=dict(color=col["axis"], size=11.5),
        gridcolor=col["grid"],
        zerolinecolor=col["zeroline"],
        linecolor=col["grid"],
        showline=False,
        ticks="",
    )
    for trace in fig.data:
        if getattr(trace, "textfont", None) is not None:
            try:
                trace.textfont = dict(color=col["text"], size=11.5)
            except Exception:
                pass
    for ann in fig.layout.annotations or []:
        try:
            if ann.font is None or ann.font.color is None:
                ann.font = dict(color=col["text"], size=11)
        except Exception:
            pass
    return fig


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------


def scenario_revenue_figure(runs: dict[str, pd.DataFrame], selected: str, dark: bool):
    col = chart_colors(dark)
    scenario_colors = {"Worst": col["worst"], "Base": col["base"], "Best": col["best"]}
    fig = go.Figure()
    months = list(runs[selected].index)
    x = [month_short(m) for m in months]
    for name, frame in runs.items():
        is_sel = name == selected
        fig.add_trace(
            go.Scatter(
                x=x,
                y=frame["Revenue"].to_numpy(),
                mode="lines+markers" if is_sel else "lines",
                name=name,
                line=dict(
                    color=scenario_colors.get(name, col["accent"]),
                    width=3.2 if is_sel else 2.0,
                    shape="spline",
                    smoothing=0.55,
                ),
                marker=dict(size=5) if is_sel else dict(size=2),
                opacity=1.0 if is_sel else 0.72,
                hovertemplate="%{x}<br>" + name + " revenue $%{y:,.0f}<extra></extra>",
            )
        )
    apply_chart_theme(fig, dark, height=340)
    fig.update_layout(hovermode="x unified", barmode=None)
    fig.update_yaxes(tickprefix="$", tickformat=",.0f")
    fig.update_xaxes(showgrid=False)
    return fig


def pnl_figure(frame: pd.DataFrame, dark: bool, name: str):
    col = chart_colors(dark)
    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.1,
        row_heights=[0.58, 0.42],
    )
    x = [month_label(m) for m in frame.index]
    fig.add_trace(
        go.Bar(
            x=x,
            y=frame["Revenue"].to_numpy(),
            name="Revenue",
            marker_color=col["base"],
            marker_line_width=0,
            hovertemplate="%{x}<br>Revenue $%{y:,.0f}<extra></extra>",
        ),
        row=1,
        col=1,
    )
    ebit_colors = [col["good"] if v >= 0 else col["bad"] for v in frame["EBIT"].to_numpy()]
    fig.add_trace(
        go.Bar(
            x=x,
            y=frame["EBIT"].to_numpy(),
            name="EBIT",
            marker_color=ebit_colors,
            marker_line_width=0,
            hovertemplate="%{x}<br>EBIT $%{y:,.0f}<extra></extra>",
        ),
        row=2,
        col=1,
    )
    apply_chart_theme(fig, dark, height=430, showlegend=False)
    fig.update_yaxes(tickprefix="$", tickformat=",.0f", row=1, col=1)
    fig.update_yaxes(tickprefix="$", tickformat=",.0f", row=2, col=1)
    fig.update_xaxes(showticklabels=False, row=1, col=1)
    fig.update_xaxes(tickangle=0, row=2, col=1)
    return fig


def summary_figure(summary: pd.DataFrame, dark: bool):
    col = chart_colors(dark)
    names = list(summary.index)
    rev_colors = {"Worst": col["worst"], "Base": col["base"], "Best": col["best"]}
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=names,
            y=summary["Revenue"].to_numpy(),
            name="Revenue",
            marker_color=[rev_colors.get(n, col["base"]) for n in names],
            marker_line_width=0,
            hovertemplate="%{x}<br>Revenue $%{y:,.0f}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            x=names,
            y=summary["EBIT"].to_numpy(),
            name="EBIT",
            marker_color=[col["good"] if v >= 0 else col["bad"] for v in summary["EBIT"].to_numpy()],
            marker_line_width=0,
            hovertemplate="%{x}<br>EBIT $%{y:,.0f}<extra></extra>",
        )
    )
    apply_chart_theme(fig, dark, height=300)
    fig.update_yaxes(tickprefix="$", tickformat=",.0f")
    fig.update_xaxes(showgrid=False)
    return fig


def tornado_figure(sens: pd.DataFrame, labels: dict[str, str], dark: bool):
    col = chart_colors(dark)
    keys = list(sens.index)
    friendly = [labels.get(k, k) for k in keys]
    down_col, up_col = str(sens.columns[0]), str(sens.columns[1])
    x_down = list(reversed(sens[down_col].to_numpy()))
    x_up = list(reversed(sens[up_col].to_numpy()))
    y = list(reversed(friendly))
    colors_down = [col["good"] if v >= 0 else col["bad"] for v in x_down]
    colors_up = [col["good"] if v >= 0 else col["bad"] for v in x_up]
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            y=y,
            x=x_down,
            name=down_col,
            orientation="h",
            marker_color=colors_down,
            marker_line_width=0,
            hovertemplate=f"{down_col}<br>%{{y}}: $%{{x:,.0f}}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            y=y,
            x=x_up,
            name=up_col,
            orientation="h",
            marker_color=colors_up,
            marker_line_width=0,
            hovertemplate=f"{up_col}<br>%{{y}}: $%{{x:,.0f}}<extra></extra>",
        )
    )
    apply_chart_theme(fig, dark, height=340)
    fig.update_layout(bargap=0.32, bargroupgap=0.08)
    fig.update_xaxes(tickprefix="$", tickformat=",.0f", zeroline=True, zerolinecolor=col["zeroline"])
    fig.update_yaxes(categoryorder="array", categoryarray=y, gridcolor="rgba(0,0,0,0)")
    return fig


def mc_figure(samples: np.ndarray, p10: float, p50: float, p90: float, dark: bool):
    col = chart_colors(dark)
    fig = go.Figure(
        go.Histogram(
            x=samples,
            nbinsx=44,
            marker_color=col["accent"],
            opacity=0.82,
            marker_line_width=0,
            hovertemplate="Annual EBIT %{x:$,.0f}<br>Runs %{y}<extra></extra>",
        )
    )
    for value, label, dash, color, y_off in (
        (p10, "P10", "dot", col["accent2"], 1.045),
        (p50, "P50", "solid", col["text"], 1.16),
        (p90, "P90", "dot", col["accent2"], 1.045),
    ):
        fig.add_vline(x=value, line_width=1.5, line_dash=dash, line_color=color)
        fig.add_annotation(
            x=value,
            y=y_off,
            yref="paper",
            text=f"{label} {money(value)}",
            showarrow=False,
            font=dict(color=col["text"], size=11, family="Inter, sans-serif"),
            bgcolor=col["hover_bg"],
            bordercolor=col["hover_border"],
            borderwidth=1,
            borderpad=3,
        )
    apply_chart_theme(fig, dark, height=360, showlegend=False)
    fig.update_layout(margin=dict(l=6, r=10, t=62, b=6))
    fig.update_xaxes(tickprefix="$", tickformat=",.0f", title_text="Annual EBIT (12 months)")
    fig.update_yaxes(title_text="Runs")
    return fig


def breakeven_figure(pnl: pd.DataFrame, be_customers: Sequence[float], dark: bool, turn_month: Any):
    col = chart_colors(dark)
    x = [month_label(m) for m in pnl.index]
    be_plot = [None if (v is None or not math.isfinite(v)) else float(v) for v in be_customers]
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=x,
            y=pnl["Customers"].to_numpy(),
            mode="lines",
            name="Base plan customers",
            line=dict(color=col["base"], width=3),
            hovertemplate="%{x}<br>Plan customers %{y:,.0f}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=x,
            y=be_plot,
            mode="lines",
            name="Customers needed to break even",
            line=dict(color=col["warn"], width=2.2, dash="dash"),
            hovertemplate="%{x}<br>Break-even customers %{y:,.0f}<extra></extra>",
        )
    )
    if turn_month is not None:
        label = month_label(turn_month)
        fig.add_vline(x=label, line_width=1.3, line_dash="dot", line_color=col["good"])
    apply_chart_theme(fig, dark, height=300)
    fig.update_yaxes(tickformat=",.0f", title_text="Customers")
    fig.update_xaxes(showgrid=False)
    return fig


def rolling_figure(rolling: pd.DataFrame, sources: Sequence[str], dark: bool):
    col = chart_colors(dark)
    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.1,
        row_heights=[0.56, 0.44],
    )
    x = [month_label(m) for m in rolling.index]
    bar_colors = [col["base"] if s == "Actual" else col["muted_bar"] for s in sources]
    fig.add_trace(
        go.Bar(
            x=x,
            y=rolling["Revenue"].to_numpy(),
            name="Revenue",
            marker_color=bar_colors,
            marker_line_width=0,
            hovertemplate="%{x}<br>Revenue $%{y:,.0f}<extra></extra>",
        ),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Bar(
            x=x,
            y=rolling["EBIT"].to_numpy(),
            name="EBIT",
            marker_color=bar_colors,
            marker_line_width=0,
            hovertemplate="%{x}<br>EBIT $%{y:,.0f}<extra></extra>",
        ),
        row=2,
        col=1,
    )
    apply_chart_theme(fig, dark, height=380, showlegend=False)
    fig.update_yaxes(tickprefix="$", tickformat=",.0f", row=1, col=1)
    fig.update_yaxes(tickprefix="$", tickformat=",.0f", row=2, col=1)
    fig.update_xaxes(showticklabels=False, row=1, col=1)
    return fig
