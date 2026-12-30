"""Reusable Lightweight Charts panels for the FP&A Forecast Engine page.

Every chart in the app is drawn with TradingView Lightweight Charts v5.4.0 from
one pinned standalone CDN build. If the library fails to load, the panel shows
a clear text message instead of a blank box.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

LW_VERSION = "5.4.0"
LW_CDN = (
    f"https://cdn.jsdelivr.net/npm/lightweight-charts@{LW_VERSION}"
    "/dist/lightweight-charts.standalone.production.js"
)

_THEME = {
    True: {
        "bg": "#141B24",
        "surface2": "#18212C",
        "border": "#243142",
        "text": "#E8EEF5",
        "axis": "#9AA8BA",
        "grid": "rgba(232, 238, 245, 0.09)",
        "crosshair": "rgba(232, 238, 245, 0.30)",
        "accent": "#6AA9E9",
    },
    False: {
        "bg": "#FFFFFF",
        "surface2": "#FAF7F2",
        "border": "#E4DCD0",
        "text": "#1F2A37",
        "axis": "#5E6877",
        "grid": "#E8ECF1",
        "crosshair": "#C9BFB0",
        "accent": "#1F63AD",
    },
}


@dataclass
class LWChart:
    """A chart panel ready to draw in Streamlit."""

    html: str
    height: int
    spec: dict[str, Any]

    def render(self) -> None:
        import streamlit as st

        st.iframe(self.html, width="stretch", height=self.height)


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"), allow_nan=False)


_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  html, body { margin: 0; padding: 0; width: 100%; height: 100%; overflow: hidden; }
  body { font-family: Inter, -apple-system, "Segoe UI", Arial, sans-serif; }
  #lw-wrap { position: relative; width: 100%; height: 100%; box-sizing: border-box; overflow: hidden;
    display: flex; flex-direction: column; }
  #lw-loading, #lw-fallback {
    position: absolute; inset: 0; display: flex; align-items: center; justify-content: center;
    text-align: center; padding: 16px; font-size: 12.5px; line-height: 1.5;
  }
  #lw-fallback { display: none; color: #FF8A7E; }
  #lw-legend { flex: 0 0 auto; display: flex; flex-wrap: wrap; gap: 4px 14px; align-items: center;
    padding: 5px 12px 1px; font-size: 11.5px; }
  .lw-legend-item { display: inline-flex; align-items: center; gap: 6px; white-space: nowrap; }
  .lw-legend-dot { width: 9px; height: 9px; border-radius: 50%; display: inline-block; }
  #lw-panes { display: none; flex: 1 1 auto; min-height: 0; flex-direction: column; gap: 14px; width: 100%;
    box-sizing: border-box; padding: 0 4px 4px; }
  .lw-pane { position: relative; min-height: 0; width: 100%; }
  .lw-chart-host { position: absolute; inset: 0; }
  .lw-pane-title { position: absolute; z-index: 3; left: 12px; top: 4px; font-size: 10.5px;
    font-weight: 600; letter-spacing: 0.04em; text-transform: uppercase; pointer-events: none; }
  .lw-empty { position: absolute; inset: 0; z-index: 4; display: flex; align-items: center;
    justify-content: center; font-size: 12px; pointer-events: none; }
</style>
</head>
<body>
<div id="lw-wrap" data-lw-chart="1">
  <div id="lw-loading">Loading chart...</div>
  <div id="lw-fallback" role="alert" data-lw-fallback="1"></div>
  <div id="lw-legend"></div>
  <div id="lw-panes"></div>
</div>
<script src="__CDN__" onerror="window.__lwcFailed=true"></script>
<script>
(function () {
  var theme = __THEME_JSON__;
  var spec = __SPEC_JSON__;
  var version = "__VERSION__";
  var wrap = document.getElementById("lw-wrap");
  var loading = document.getElementById("lw-loading");
  var fallback = document.getElementById("lw-fallback");
  var legend = document.getElementById("lw-legend");
  var panesHost = document.getElementById("lw-panes");
  document.documentElement.style.background = theme.bg;
  document.body.style.background = theme.bg;
  wrap.style.background = theme.bg;
  loading.style.color = theme.axis;
  function fail(message) {
    loading.style.display = "none";
    panesHost.style.display = "none";
    legend.style.display = "none";
    fallback.style.display = "flex";
    fallback.textContent = message;
    wrap.dataset.lwChartError = "1";
  }
  if (window.__lwcFailed || !window.LightweightCharts ||
      typeof window.LightweightCharts.createChart !== "function") {
    fail("Chart could not load: Lightweight Charts " + version +
      " did not load from the CDN. Check the network connection and reload.");
    return;
  }
  var LC = window.LightweightCharts;
  function fitPadded(chart, count, labelLen) {
    try {
      if (count <= 0) return;
      var width = chart.timeScale().width() || 300;
      if (width < 80) width = 300;
      var need = Math.max(16, labelLen * 6.6) / 2 + 4;
      var pad = 1;
      while (pad < 12) {
        var span = Math.max(1, count - 1 + 2 * pad);
        if (pad * width / span >= need) break;
        pad++;
      }
      chart.timeScale().setVisibleLogicalRange({ from: -pad, to: count - 1 + pad });
    } catch (e) {}
  }
  function compactMoney(v) {
    if (v === null || v === undefined || !isFinite(v)) return "n/a";
    var sign = v < 0 ? "-" : "";
    var a = Math.abs(v);
    if (a >= 1e9) return sign + "$" + (a / 1e9).toFixed(1) + "B";
    if (a >= 1e6) return sign + "$" + (a / 1e6).toFixed(1) + "M";
    if (a >= 1e3) return sign + "$" + (a / 1e3).toFixed(1) + "K";
    return sign + "$" + a.toFixed(0);
  }
  function formatBy(kind, v) {
    if (v === null || v === undefined || !isFinite(v)) return "n/a";
    if (kind === "money") return compactMoney(v);
    if (kind === "percent") return (v * 100).toFixed(1) + "%";
    if (kind === "count") return Math.round(v).toLocaleString("en-US");
    if (Math.abs(v) >= 1000) return Math.round(v).toLocaleString("en-US");
    return Number(v.toFixed(2)).toString();
  }
  function buildOptions(pane) {
    var labels = pane.time_labels || {};
    var timeScale = {
      borderColor: theme.border,
      timeVisible: false,
      secondsVisible: false,
      rightOffset: 0,
      barSpacing: pane.bar_spacing || 6,
      minBarSpacing: 0.5,
      tickMarkFormatter: function (time) {
        var key = String(time);
        if (Object.prototype.hasOwnProperty.call(labels, key)) return labels[key];
        return "";
      }
    };
    if (pane.show_time === false) timeScale.visible = false;
    return {
      width: 400,
      height: 200,
      layout: {
        background: {
          type: (LC.ColorType && LC.ColorType.Solid) ? LC.ColorType.Solid : "solid",
          color: theme.bg
        },
        textColor: theme.text,
        fontFamily: 'Inter, -apple-system, "Segoe UI", Arial, sans-serif',
        fontSize: 11,
        attributionLogo: false
      },
      grid: {
        vertLines: { color: theme.grid, visible: pane.show_grid_x !== false },
        horzLines: { color: theme.grid }
      },
      rightPriceScale: {
        borderColor: theme.border,
        entireTextOnly: true,
        scaleMargins: { top: pane.title ? 0.30 : 0.20, bottom: 0.14 }
      },
      leftPriceScale: { visible: false },
      timeScale: timeScale,
      crosshair: {
        mode: (LC.CrosshairMode && LC.CrosshairMode.Normal !== undefined) ? LC.CrosshairMode.Normal : 0,
        vertLine: {
          color: theme.crosshair, width: 1,
          style: (LC.LineStyle && LC.LineStyle.Dashed) ? LC.LineStyle.Dashed : 2,
          labelBackgroundColor: theme.surface2
        },
        horzLine: {
          color: theme.crosshair, width: 1,
          style: (LC.LineStyle && LC.LineStyle.Dashed) ? LC.LineStyle.Dashed : 2,
          labelBackgroundColor: theme.surface2
        }
      },
      localization: {
        priceFormatter: function (p) { return formatBy(pane.price_format || "money", p); },
        timeFormatter: function (time) {
          var key = String(time);
          if (Object.prototype.hasOwnProperty.call(labels, key)) return labels[key];
          return "";
        }
      },
      handleScroll: {
        mouseWheel: false, pressedMouseMove: true,
        horzTouchDrag: true, vertTouchDrag: false
      },
      handleScale: {
        axisPressedMouseMove: false, mouseWheel: false, pinch: false
      }
    };
  }
  try {
    if (spec.legend && spec.legend.length) {
      spec.legend.forEach(function (item) {
        var el = document.createElement("span");
        el.className = "lw-legend-item";
        el.style.color = theme.axis;
        var dot = document.createElement("span");
        dot.className = "lw-legend-dot";
        dot.style.background = item.color || theme.accent;
        el.appendChild(dot);
        el.appendChild(document.createTextNode(item.label || ""));
        legend.appendChild(el);
      });
    } else {
      legend.style.display = "none";
      panesHost.classList.add("no-legend");
    }
    var entries = [];
    (spec.panes || []).forEach(function (pane) {
      var paneEl = document.createElement("div");
      paneEl.className = "lw-pane";
      paneEl.style.flex = String(pane.height || 1);
      if (pane.title) {
        var title = document.createElement("div");
        title.className = "lw-pane-title";
        title.style.color = theme.axis;
        title.textContent = pane.title;
        paneEl.appendChild(title);
      }
      var host = document.createElement("div");
      host.className = "lw-chart-host";
      paneEl.appendChild(host);
      panesHost.appendChild(paneEl);
      var chart = LC.createChart(host, buildOptions(pane));
      var paneHasData = false;
      var maxLen = 0;
      var maxLabelLen = 3;
      if (pane.time_labels) {
        Object.keys(pane.time_labels).forEach(function (k) {
          var n = String(pane.time_labels[k] || "").length;
          if (n > maxLabelLen) maxLabelLen = n;
        });
      }
      (pane.series || []).forEach(function (s) {
        var data = (s.data || []).map(function (pt) {
          var out = { time: pt.time, value: pt.value };
          if (pt.color) out.color = pt.color;
          return out;
        }).filter(function (pt) {
          return pt && pt.time !== null && pt.time !== undefined &&
            typeof pt.value === "number" && isFinite(pt.value);
        });
        if (!data.length) return;
        paneHasData = true;
        if (data.length > maxLen) maxLen = data.length;
        var def = s.type === "histogram" ? LC.HistogramSeries : LC.LineSeries;
        var opts = {
          color: s.color || theme.accent,
          priceFormat: {
            type: "custom",
            formatter: function (p) { return formatBy(pane.price_format || "money", p); },
            minMove: 0.01
          },
          priceLineVisible: false,
          lastValueVisible: false,
          crosshairMarkerVisible: true
        };
        if (s.type === "histogram") {
          opts.base = 0;
        } else {
          opts.lineWidth = s.line_width || 2;
          if (s.line_style === "dashed") opts.lineStyle = LC.LineStyle.Dashed;
          else if (s.line_style === "dotted") opts.lineStyle = LC.LineStyle.Dotted;
          else opts.lineStyle = LC.LineStyle.Solid;
        }
        var series = chart.addSeries(def, opts);
        series.setData(data);
        if (s.markers && s.markers.length) {
          if (typeof LC.createSeriesMarkers === "function") {
            LC.createSeriesMarkers(series, s.markers);
          } else if (typeof series.setMarkers === "function") {
            series.setMarkers(s.markers);
          }
        }
      });
      if (!paneHasData) {
        var empty = document.createElement("div");
        empty.className = "lw-empty";
        empty.style.color = theme.axis;
        empty.textContent = "No data to chart";
        paneEl.appendChild(empty);
      }
      entries.push({ chart: chart, host: host, count: maxLen, labelLen: maxLabelLen });
    });
    function resizeAll() {
      entries.forEach(function (item) {
        var w = Math.max(120, item.host.clientWidth);
        var h = Math.max(60, item.host.clientHeight);
        item.chart.resize(w, h);
      });
    }
    function finish() {
      panesHost.style.display = "flex";
      resizeAll();
      entries.forEach(function (item) {
        fitPadded(item.chart, item.count, item.labelLen);
      });
      loading.style.display = "none";
      wrap.dataset.lwChartReady = "1";
    }
    if (window.requestAnimationFrame) window.requestAnimationFrame(finish);
    else finish();
    if (window.ResizeObserver) {
      var ro = new ResizeObserver(function () { resizeAll(); });
      ro.observe(wrap);
    }
  } catch (err) {
    fail("Chart could not draw: " + (err && err.message ? err.message : String(err)));
  }
})();
</script>
</body>
</html>
"""


def chart_html(spec: dict[str, Any], *, dark: bool, height: int) -> str:
    """Return the standalone HTML for one Lightweight Charts panel."""
    theme = _THEME[bool(dark)]
    return (
        _TEMPLATE.replace("__CDN__", LW_CDN)
        .replace("__THEME_JSON__", _json(theme))
        .replace("__SPEC_JSON__", _json(spec))
        .replace("__VERSION__", LW_VERSION)
    )


def build_chart(spec: dict[str, Any], *, dark: bool, height: int) -> LWChart:
    """Build a chart panel object from a spec dictionary."""
    return LWChart(html=chart_html(spec, dark=dark, height=height), height=int(height), spec=spec)
