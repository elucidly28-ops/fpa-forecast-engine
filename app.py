"""FP&A Forecasting and Scenario Engine - Streamlit page (loader)."""
import os
_HERE = os.path.dirname(os.path.abspath(__file__))
def _load(name):
    path = os.path.join(_HERE, name)
    with open(path, "r", encoding="utf-8") as f:
        code = f.read()
    exec(compile(code, path, "exec"), globals())
_load("_app_part1.py")
_load("_app_part2.py")
_load("_app_stock.py")
_load("_app_extensions.py")

import streamlit as _st  # noqa: E402

_st.markdown(
    '<div class="footer-note" style="margin-top:8px">Charts: '
    '<a href="https://www.tradingview.com/" target="_blank" rel="noopener noreferrer">'
    'Lightweight Charts by TradingView</a>.</div>',
    unsafe_allow_html=True,
)

_st.markdown(
    """<style>
[role="listbox"], div:has(> [role="listbox"]) {
  background-color: var(--fpa-surface-2) !important; color: var(--fpa-text) !important;
  border: 1px solid var(--fpa-border-strong) !important; border-radius: 12px !important;
  box-shadow: var(--fpa-shadow-hover) !important; max-height: min(360px, 64vh) !important;
  overflow-y: auto !important; overflow-x: hidden !important; padding: 4px !important; margin: 0 !important;
}
[role="option"] {
  background-color: transparent !important; color: var(--fpa-text) !important;
  white-space: normal !important; overflow: visible !important; text-overflow: clip !important;
  overflow-wrap: anywhere !important; line-height: 1.35 !important;
  height: auto !important; min-height: 38px !important; padding: 9px 11px !important;
  border-radius: 8px !important;
}
[role="option"] * {
  color: var(--fpa-text) !important; white-space: normal !important; overflow: visible !important;
  text-overflow: clip !important; overflow-wrap: anywhere !important;
}
[role="option"]:hover, [role="option"][aria-selected="true"] {
  background-color: var(--fpa-hover) !important; color: var(--fpa-text) !important;
}
</style>""",
    unsafe_allow_html=True,
)
