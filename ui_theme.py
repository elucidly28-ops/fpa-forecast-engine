"""Theme CSS and Plotly styling for the FP&A Forecast Engine page.

Dark is the default; the light palette is the reference Equity Research
Terminal look (warm off-white page, cream sidebar, ink text, blue accent).
"""

from __future__ import annotations

FONT_STACK = 'Inter, -apple-system, "Segoe UI", "Helvetica Neue", Arial, sans-serif'

BASE_CSS = r"""<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
:root {
  --fpa-bg: #F7F4EF;
  --fpa-surface: #FFFFFF;
  --fpa-surface-2: #FAF7F2;
  --fpa-sidebar: #F1E9DE;
  --fpa-border: #E4DCD0;
  --fpa-border-strong: #C9BFB0;
  --fpa-text: #1F2A37;
  --fpa-muted: #5E6877;
  --fpa-faint: #8A93A0;
  --fpa-accent: #1F63AD;
  --fpa-accent-2: #2E7BC4;
  --fpa-accent-soft: rgba(31, 99, 173, 0.10);
  --fpa-good: #0F7A5A;
  --fpa-good-bg: rgba(15, 122, 90, 0.10);
  --fpa-bad: #B3261E;
  --fpa-bad-bg: rgba(179, 38, 30, 0.08);
  --fpa-warn: #9A6700;
  --fpa-warn-bg: rgba(154, 103, 0, 0.10);
  --fpa-shadow: 0 10px 30px rgba(37, 50, 71, 0.07);
  --fpa-shadow-hover: 0 16px 38px rgba(37, 50, 71, 0.12);
  --fpa-chip: #EFE9E1;
  --fpa-grid: #E8ECF1;
  --fpa-hover: #F7F3ED;
  --fpa-input: #FFFFFF;
  --fpa-track: #E3E6EA;
}
.stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {
  background-color: var(--fpa-bg) !important;
  color: var(--fpa-text) !important;
  font-family: Inter, -apple-system, "Segoe UI", "Helvetica Neue", Arial, sans-serif;
  font-variant-numeric: tabular-nums;
}
*, *::before, *::after { font-family: Inter, -apple-system, "Segoe UI", "Helvetica Neue", Arial, sans-serif !important; }
[data-testid="stIconMaterial"], .material-symbols-rounded, .material-symbols-outlined,
.material-symbols-sharp, [data-testid="stSidebarCollapsedControl"] *,
[data-testid="collapsedControl"] *, [data-testid="stExpandSidebarButton"] * {
  font-family: "Material Symbols Rounded", "Material Symbols Outlined", "Material Symbols Sharp" !important;
  font-weight: normal !important; font-style: normal !important;
  font-feature-settings: "liga" !important;
  -webkit-font-feature-settings: "liga" !important;
}
html { font-size: 14.5px !important; }
[data-testid="stMainBlockContainer"] { max-width: 1240px; margin-left: auto; margin-right: auto; padding: 1.1rem 1.7rem 3.2rem !important; min-width: 0 !important; overflow-x: clip; }
[data-testid="stMarkdownContainer"], [data-testid="stVerticalBlock"] { min-width: 0 !important; max-width: 100% !important; }
[data-testid="stHeader"] { background-color: transparent !important; }
[data-testid="stMainMenu"], [data-testid="stAppDeployButton"], [data-testid="stStatusWidget"] { display: none !important; }
/* Hide the collapsed-sidebar expand control: its material-icon glyph renders as a
   stray chevron glyph on top of page content at narrow widths. */
[data-testid="stExpandSidebarButton"], [data-testid="stSidebarCollapsedControl"],
[data-testid="collapsedControl"] {
  display: none !important;
  visibility: hidden !important;
  width: 0 !important; height: 0 !important;
  overflow: hidden !important;
  pointer-events: none !important;
}
footer { display: none !important; }
[data-testid="stSidebar"] { background-color: var(--fpa-sidebar) !important; border-right: 1px solid var(--fpa-border) !important; }
[data-testid="stSidebar"] > div, [data-testid="stSidebarContent"], [data-testid="stSidebar"] section, [data-testid="stSidebar"] [data-testid="stVerticalBlock"] { background-color: var(--fpa-sidebar) !important; }
[data-testid="stSidebar"]:not([data-collapsed="true"]) { min-width: 286px !important; max-width: 286px !important; }
[data-testid="stSidebar"] p, [data-testid="stSidebar"] li, [data-testid="stSidebar"] span, [data-testid="stSidebar"] label { color: var(--fpa-text) !important; }
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p, [data-testid="stSidebar"] small { color: var(--fpa-muted) !important; }
[data-testid="stSidebar"] h1, [data-testid="stSidebar"] h2, [data-testid="stSidebar"] h3 { color: var(--fpa-text) !important; }
[data-testid="stExpandSidebarButton"], [data-testid="stSidebarCollapsedControl"], [data-testid="collapsedControl"],
[data-testid="stExpandSidebarButton"] svg, [data-testid="stExpandSidebarButton"] *, [data-testid="stSidebarCollapsedControl"] *, [data-testid="collapsedControl"] * {
  background-color: transparent !important; color: var(--fpa-text) !important; fill: var(--fpa-text) !important;
}
h1, h2, h3, h4, [data-testid="stAppViewContainer"] h1, [data-testid="stAppViewContainer"] h2, [data-testid="stAppViewContainer"] h3 {
  font-family: Inter, -apple-system, "Segoe UI", "Helvetica Neue", Arial, sans-serif !important;
  color: var(--fpa-text) !important; letter-spacing: -0.015em;
}
p, li { color: var(--fpa-text); line-height: 1.55; }
a { color: var(--fpa-accent); text-decoration: none; transition: opacity 180ms ease-out; }
a:hover { text-decoration: underline; }
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p, .stCaption, small { color: var(--fpa-muted) !important; font-size: 12px; }
hr, [data-testid="stDivider"] { border-color: var(--fpa-border) !important; }

/* ---------- custom building blocks ---------- */
.brandbar { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; min-height: 44px; padding: 0 2px 12px; margin-bottom: 6px; border-bottom: 1px solid var(--fpa-border); }
.brand-left { display: flex; align-items: center; gap: 10px; min-width: 0; }
.brand-mark { display: inline-flex; align-items: center; flex: 0 0 auto; }
.brand-mark i { display: inline-block; width: 15px; height: 15px; border-radius: 50%; border: 2px solid var(--fpa-accent); }
.brand-mark i + i { margin-left: -6px; border-color: var(--fpa-good); }
.brand-word { font-size: 15.5px; font-weight: 700; letter-spacing: -0.02em; color: var(--fpa-text); white-space: nowrap; }
.brand-badge, .pill { display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px; border-radius: 999px; border: 1px solid var(--fpa-border); background: var(--fpa-surface); color: var(--fpa-muted); font-size: 11.5px; font-weight: 500; white-space: nowrap; }
.brand-badge { border-color: var(--fpa-accent-soft); color: var(--fpa-accent); background: var(--fpa-accent-soft); }

.hero { position: relative; overflow: hidden; padding: 26px 28px 24px; margin: 2px 0 14px; border: 1px solid var(--fpa-border); border-radius: 22px; background: linear-gradient(135deg, var(--fpa-surface) 0%, var(--fpa-surface-2) 62%, var(--fpa-accent-soft) 140%); box-shadow: var(--fpa-shadow); }
.hero::after { content: ""; position: absolute; right: -70px; top: -90px; width: 260px; height: 260px; border-radius: 50%; background: radial-gradient(circle, var(--fpa-accent-soft), transparent 68%); pointer-events: none; }
.hero-eyebrow { font-size: 11px; font-weight: 600; letter-spacing: 0.12em; text-transform: uppercase; color: var(--fpa-accent); margin-bottom: 8px; }
.hero-title { font-size: 32px; font-weight: 700; line-height: 1.12; letter-spacing: -0.03em; color: var(--fpa-text); margin: 0 0 8px; max-width: 24ch; }
.hero-sub { font-size: 14px; line-height: 1.6; color: var(--fpa-muted); max-width: 78ch; margin: 0; }
.hero-pills { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 14px; }

.metric-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(158px, 1fr)); gap: 11px; margin: 12px 0 4px; }
.metric-card { position: relative; min-width: 0; padding: 15px 16px 14px; border: 1px solid var(--fpa-border); border-radius: 16px; background: var(--fpa-surface); box-shadow: var(--fpa-shadow); transition: transform 200ms cubic-bezier(.22,.61,.36,1), box-shadow 200ms ease-out, border-color 200ms ease-out; animation: fpa-rise 260ms cubic-bezier(.22,.61,.36,1) both; }
.metric-card:hover { transform: translateY(-2px); border-color: var(--fpa-border-strong); box-shadow: var(--fpa-shadow-hover); }
.metric-card.accent { border-color: var(--fpa-accent); background: linear-gradient(160deg, var(--fpa-surface), var(--fpa-accent-soft)); }
.metric-label { font-size: 11px; font-weight: 600; letter-spacing: 0.04em; text-transform: uppercase; color: var(--fpa-muted); margin-bottom: 7px; overflow-wrap: anywhere; }
.metric-value { font-size: 24px; font-weight: 700; letter-spacing: -0.025em; line-height: 1.15; color: var(--fpa-text); font-variant-numeric: tabular-nums; white-space: normal; overflow: visible; text-overflow: clip; overflow-wrap: anywhere; }
.metric-value.neg { color: var(--fpa-bad); }
.metric-value.pos { color: var(--fpa-good); }
.metric-value.accent { color: var(--fpa-accent); }
.metric-sub { font-size: 11.5px; color: var(--fpa-muted); margin-top: 5px; line-height: 1.4; overflow-wrap: anywhere; }

.section-head { display: flex; align-items: flex-start; gap: 12px; margin: 30px 0 12px; }
.section-num { flex: 0 0 auto; display: inline-flex; align-items: center; justify-content: center; min-width: 34px; height: 34px; padding: 0 8px; border-radius: 11px; background: var(--fpa-accent-soft); color: var(--fpa-accent); font-size: 12.5px; font-weight: 700; letter-spacing: 0.02em; }
.section-title { font-size: 20px; font-weight: 700; letter-spacing: -0.02em; line-height: 1.2; color: var(--fpa-text); }
.section-desc { font-size: 13px; color: var(--fpa-muted); margin-top: 3px; line-height: 1.5; max-width: 90ch; }

[class*="st-key-panel_"] { background-color: var(--fpa-surface) !important; border: 1px solid var(--fpa-border) !important; border-radius: 18px !important; padding: 16px 18px !important; box-shadow: var(--fpa-shadow) !important; gap: 0.35rem !important; transition: border-color 200ms ease-out, box-shadow 200ms ease-out; }
[class*="st-key-panel_"]:hover { border-color: var(--fpa-border-strong) !important; }
[class*="st-key-panel_"] [data-testid="stVerticalBlock"] { gap: 0.35rem !important; }

.callout { padding: 11px 14px; border-radius: 13px; border: 1px solid var(--fpa-border); border-left-width: 3px; font-size: 12.8px; line-height: 1.55; color: var(--fpa-text); margin: 8px 0; overflow-wrap: anywhere; }
.callout strong { font-weight: 650; }
.callout.info { background: var(--fpa-accent-soft); border-left-color: var(--fpa-accent); }
.callout.warn { background: var(--fpa-warn-bg); border-left-color: var(--fpa-warn); border-color: var(--fpa-border); }
.callout.danger { background: var(--fpa-bad-bg); border-left-color: var(--fpa-bad); border-color: var(--fpa-border); }
.callout.ok { background: var(--fpa-good-bg); border-left-color: var(--fpa-good); border-color: var(--fpa-border); }
.callout .callout-title { font-weight: 650; display: block; margin-bottom: 2px; }

.commentary { padding: 16px 18px; border-radius: 16px; border: 1px solid var(--fpa-border); border-left: 3px solid var(--fpa-accent); background: var(--fpa-surface); font-size: 13.8px; line-height: 1.65; color: var(--fpa-text); margin: 10px 0; overflow-wrap: anywhere; }
.commentary .kicker { display: block; font-size: 11px; font-weight: 600; letter-spacing: 0.08em; text-transform: uppercase; color: var(--fpa-accent); margin-bottom: 5px; }

.table-wrap { width: 100%; max-width: 100%; overflow-x: auto; border: 1px solid var(--fpa-border); border-radius: 15px; background: var(--fpa-surface); margin: 8px 0 4px; -webkit-overflow-scrolling: touch; }
table.fpa-table { width: 100%; border-collapse: collapse; font-size: 12.8px; min-width: 560px; }
table.fpa-table.compact { min-width: 420px; }
table.fpa-table th { position: sticky; top: 0; background: var(--fpa-surface-2); color: var(--fpa-muted); font-size: 10.5px; font-weight: 600; letter-spacing: 0.05em; text-transform: uppercase; text-align: left; padding: 9px 11px; border-bottom: 1px solid var(--fpa-border); white-space: normal; overflow: visible; text-overflow: clip; overflow-wrap: anywhere; }
table.fpa-table td { padding: 8px 11px; border-bottom: 1px solid var(--fpa-grid); color: var(--fpa-text); white-space: nowrap; font-variant-numeric: tabular-nums; }
table.fpa-table tr:last-child td { border-bottom: none; }
table.fpa-table tbody tr { transition: background-color 150ms ease-out; }
table.fpa-table tbody tr:hover td { background: var(--fpa-hover); }
table.fpa-table th.num, table.fpa-table td.num { text-align: right; }
table.fpa-table td.neg, .neg { color: var(--fpa-bad) !important; }
table.fpa-table td.pos, .pos { color: var(--fpa-good) !important; }
table.fpa-table tr.total td { font-weight: 700; background: var(--fpa-surface-2); border-top: 1px solid var(--fpa-border); }
table.fpa-table tr.hl td { background: var(--fpa-accent-soft); }
.chip { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 600; line-height: 1.5; white-space: nowrap; }
.chip.good { background: var(--fpa-good-bg); color: var(--fpa-good); }
.chip.bad { background: var(--fpa-bad-bg); color: var(--fpa-bad); }
.chip.warn { background: var(--fpa-warn-bg); color: var(--fpa-warn); }
.chip.neutral { background: var(--fpa-chip); color: var(--fpa-muted); }
.chip.accent { background: var(--fpa-accent-soft); color: var(--fpa-accent); }

.subhead { font-size: 13px; font-weight: 650; color: var(--fpa-text); margin: 14px 0 4px; letter-spacing: -0.005em; }
.note { font-size: 12px; color: var(--fpa-muted); line-height: 1.55; margin: 6px 0; }

.watch-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 12px; margin-top: 10px; }
.watch-card { padding: 17px 18px; border: 1px solid var(--fpa-border); border-radius: 18px; background: var(--fpa-surface); box-shadow: var(--fpa-shadow); animation: fpa-rise 260ms cubic-bezier(.22,.61,.36,1) both; transition: transform 200ms cubic-bezier(.22,.61,.36,1), box-shadow 200ms ease-out; }
.watch-card:hover { transform: translateY(-2px); box-shadow: var(--fpa-shadow-hover); }
.watch-card h3 { font-size: 14.5px; font-weight: 700; margin: 0 0 8px; color: var(--fpa-text); letter-spacing: -0.01em; }
.watch-card ul { margin: 0; padding-left: 18px; }
.watch-card li { font-size: 12.6px; line-height: 1.55; color: var(--fpa-muted); margin-bottom: 7px; }
.watch-card li strong { color: var(--fpa-text); font-weight: 600; }
.watch-card li::marker { color: var(--fpa-accent); }

.footer-note { margin-top: 26px; padding-top: 14px; border-top: 1px solid var(--fpa-border); font-size: 12px; line-height: 1.6; color: var(--fpa-muted); }
.side-brand { display: flex; align-items: center; gap: 9px; margin: 2px 0 12px; }
.side-label { font-size: 10.5px; font-weight: 700; letter-spacing: 0.1em; text-transform: uppercase; color: var(--fpa-muted); margin: 6px 0 2px; }
.legend-row { display: flex; flex-wrap: wrap; gap: 8px; margin: 4px 0 2px; }
.legend-dot { display: inline-block; width: 9px; height: 9px; border-radius: 50%; margin-right: 5px; vertical-align: middle; }
.weights-list { display: flex; flex-wrap: wrap; gap: 6px; margin: 6px 0 0; }
.weight-pill { font-size: 11px; color: var(--fpa-muted); background: var(--fpa-chip); border-radius: 8px; padding: 3px 7px; white-space: nowrap; }

/* ---------- Streamlit widgets ---------- */
[data-testid="stWidgetLabel"] p, [data-testid="stSlider"] label p, [data-testid="stTextInput"] label p,
[data-testid="stNumberInput"] label p, [data-testid="stFileUploader"] label p, [data-testid="stRadio"] label p {
  font-size: 12.5px !important; font-weight: 500 !important; color: var(--fpa-muted) !important;
}
[data-testid="stWidgetLabel"] { background: transparent !important; border: none !important; padding: 0 !important; max-width: 100% !important; min-width: 0 !important; }
[data-testid="stWidgetLabel"] p { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
[data-testid="stTooltipIcon"] { background: var(--fpa-chip) !important; border-radius: 50% !important; width: 16px !important; height: 16px !important; display: inline-flex !important; align-items: center; justify-content: center; flex: 0 0 auto !important; }
[data-testid="stTooltipIcon"] svg, [data-testid="stTooltipIcon"] svg * { color: var(--fpa-muted) !important; fill: none !important; stroke: var(--fpa-muted) !important; width: 11px !important; height: 11px !important; }

[data-testid="stSlider"] { min-width: 140px !important; padding-bottom: 2px; }
[data-testid="stSlider"] [role="slider"] { background-color: var(--fpa-surface) !important; border: 1.5px solid var(--fpa-accent) !important; width: 15px !important; height: 15px !important; box-shadow: 0 0 0 3px var(--fpa-accent-soft) !important; transition: transform 160ms ease-out, box-shadow 160ms ease-out !important; }
[data-testid="stSlider"] [role="slider"]:hover, [data-testid="stSlider"] [role="slider"]:focus { transform: scale(1.12); box-shadow: 0 0 0 5px var(--fpa-accent-soft) !important; }
[data-testid="stSlider"] [role="group"] > div > div { background-image: none !important; background-color: var(--fpa-track) !important; }
[data-testid="stSliderThumbValue"] { background-color: var(--fpa-surface) !important; color: var(--fpa-text) !important; border: 1px solid var(--fpa-border) !important; font-size: 11.5px !important; border-radius: 8px !important; z-index: 1 !important; }
/* Hide a slider floating value pill while any dropdown list is open. */
body:has([data-baseweb="popover"]) [data-testid="stSliderThumbValue"] { display: none !important; }
body:has([role="listbox"]) [data-testid="stSliderThumbValue"] { display: none !important; }
[data-testid="stSliderTickBarMin"], [data-testid="stSliderTickBarMax"] { color: var(--fpa-faint) !important; font-size: 10.5px !important; }
[data-testid="stSlider"] input[type="range"] { background-color: transparent !important; }

[data-testid="stCheckbox"] label { color: var(--fpa-text) !important; max-width: 100% !important; }
[data-testid="stCheckbox"] label > div:first-of-type { flex: 0 0 auto !important; background-color: var(--fpa-input) !important; border: 1px solid var(--fpa-border-strong) !important; }
[data-testid="stCheckbox"] label[data-selected="true"] > div:first-of-type { background-color: var(--fpa-accent) !important; border-color: var(--fpa-accent) !important; }
[data-testid="stCheckbox"] label[data-selected="true"] > div:first-of-type div { background-color: var(--fpa-input) !important; }
[data-testid="stCheckbox"] label[data-selected="true"] > div:first-of-type svg { color: #FFFFFF !important; }

[data-testid="stRadio"] [data-testid="stRadioGroup"] { display: flex !important; flex-direction: row !important; flex-wrap: wrap !important; gap: 4px 16px !important; }
[data-testid="stRadioOption"] { background-color: transparent !important; }
[data-testid="stRadioOption"] [data-testid="stMarkdownContainer"] { background-color: transparent !important; border: none !important; padding: 0 !important; margin-left: 7px !important; }
[data-testid="stRadioOption"] p { white-space: nowrap !important; font-size: 13px !important; color: var(--fpa-text) !important; }
[data-testid="stRadio"] [data-testid="stRadioOption"] > div > div:first-of-type { flex: 0 0 auto !important; background-color: var(--fpa-input) !important; border: 1px solid var(--fpa-border-strong) !important; }
[data-testid="stRadio"] [data-testid="stRadioOption"][data-selected="true"] > div > div:first-of-type { border: 1.5px solid var(--fpa-accent) !important; background-color: var(--fpa-input) !important; }
[data-testid="stRadio"] [data-testid="stRadioOption"][data-selected="true"] > div > div:first-of-type > div { background-color: var(--fpa-accent) !important; }

[data-testid="stTextInput"] { width: 100% !important; }
[data-testid="stTextInput"] [data-testid="stTextInputRootElement"], [data-testid="stTextInput"] .react-aria-TextField,
[data-testid="stTextInput"] [data-baseweb="input"], [data-testid="stTextInput"] [data-baseweb="input-container"] {
  background-color: var(--fpa-input) !important; color: var(--fpa-text) !important; border: 1px solid var(--fpa-border-strong) !important; border-radius: 10px !important; width: 100% !important;
}
[data-testid="stTextInput"] input, [data-testid="stNumberInput"] input, [data-testid="stDateInput"] input {
  background-color: var(--fpa-input) !important; color: var(--fpa-text) !important; -webkit-text-fill-color: var(--fpa-text) !important;
  border: 1px solid var(--fpa-border-strong) !important; border-radius: 10px !important; height: 38px; font-size: 13px;
  transition: border-color 180ms ease-out, box-shadow 180ms ease-out !important;
}
[data-testid="stTextInput"] input { padding: 0 10px !important; width: 100% !important; }
[data-testid="stTextInput"] input:hover, [data-testid="stNumberInput"] input:hover { border-color: var(--fpa-accent) !important; box-shadow: 0 0 0 3px var(--fpa-accent-soft) !important; }
[data-testid="stTextInput"] input:focus, [data-testid="stNumberInput"] input:focus { border-color: var(--fpa-accent) !important; box-shadow: 0 0 0 3px var(--fpa-accent-soft) !important; outline: none !important; }
[data-testid="stNumberInput"] { min-width: 0 !important; }
[data-testid="stNumberInput"] [data-testid="stNumberInputContainer"] { background-color: var(--fpa-input) !important; border-radius: 10px !important; }
[data-testid="stNumberInput"] button { background-color: var(--fpa-surface-2) !important; border-color: var(--fpa-border) !important; color: var(--fpa-muted) !important; }
[data-testid="stNumberInput"] button svg, [data-testid="stNumberInput"] button * { color: var(--fpa-muted) !important; fill: var(--fpa-muted) !important; }
[data-testid="stNumberInput"] button:hover { border-color: var(--fpa-accent) !important; }

/* Dropdowns: dark option list, wrapped labels, never a white box. */
[data-testid="stSelectbox"] [data-baseweb="select"] > div,
[data-testid="stSelectbox"] [data-baseweb="select"] [role="combobox"] {
  background-color: var(--fpa-input) !important; color: var(--fpa-text) !important;
  border-color: var(--fpa-border-strong) !important; border-radius: 10px !important; min-height: 38px;
}
[data-testid="stSelectbox"] [data-baseweb="select"] * { color: var(--fpa-text) !important; }
[data-testid="stSelectbox"] [data-baseweb="select"] svg { color: var(--fpa-muted) !important; fill: var(--fpa-muted) !important; }
[data-baseweb="popover"] {
  background-color: var(--fpa-surface-2) !important; color: var(--fpa-text) !important;
  border: 1px solid var(--fpa-border-strong) !important; border-radius: 12px !important;
  box-shadow: var(--fpa-shadow-hover) !important; overflow: hidden !important;
}
[data-baseweb="popover"] [role="listbox"], [data-baseweb="popover"] ul {
  background-color: var(--fpa-surface-2) !important; color: var(--fpa-text) !important;
  max-height: min(360px, 64vh) !important; overflow-y: auto !important; overflow-x: hidden !important;
  padding: 4px !important; margin: 0 !important;
}
[data-baseweb="popover"] [role="option"], [data-baseweb="popover"] li {
  background-color: transparent !important; color: var(--fpa-text) !important;
  white-space: normal !important; overflow: visible !important; text-overflow: clip !important;
  overflow-wrap: anywhere !important; line-height: 1.35 !important;
  height: auto !important; min-height: 38px !important; padding: 9px 11px !important;
  border-radius: 8px !important;
}
[data-baseweb="popover"] [role="option"] *, [data-baseweb="popover"] li * {
  color: var(--fpa-text) !important; white-space: normal !important; overflow: visible !important;
  text-overflow: clip !important; overflow-wrap: anywhere !important;
}
[data-baseweb="popover"] [role="option"]:hover, [data-baseweb="popover"] [role="option"][aria-selected="true"],
[data-baseweb="popover"] li:hover, [data-baseweb="popover"] li[aria-selected="true"] {
  background-color: var(--fpa-hover) !important; color: var(--fpa-text) !important;
}

.stButton button, [data-testid^="stBaseButton-secondary"], [data-testid="stDownloadButton"] button, [data-testid="stFormSubmitButton"] button {
  border-radius: 11px !important; font-size: 12.5px !important; font-weight: 600 !important; min-height: 38px; padding: 0 16px !important;
  background-color: var(--fpa-surface) !important; border: 1px solid var(--fpa-border-strong) !important; color: var(--fpa-text) !important;
  transition: transform 180ms cubic-bezier(.22,.61,.36,1), box-shadow 180ms ease-out, border-color 180ms ease-out, background-color 180ms ease-out, color 180ms ease-out !important;
}
.stButton button:hover, [data-testid^="stBaseButton-secondary"]:hover, [data-testid="stDownloadButton"] button:hover {
  transform: translateY(-1px); border-color: var(--fpa-accent) !important; color: var(--fpa-accent) !important; box-shadow: 0 6px 16px var(--fpa-accent-soft) !important;
}
.stButton button:active, [data-testid^="stBaseButton"]:active { transform: translateY(1px) !important; box-shadow: none !important; }
[data-testid="stBaseButton-primary"], [data-testid^="stBaseButton-primary"] {
  background: linear-gradient(135deg, var(--fpa-accent) 0%, var(--fpa-accent-2) 100%) !important; border: 1px solid var(--fpa-accent) !important; color: #FFFFFF !important;
}
[data-testid="stBaseButton-primary"] *, [data-testid^="stBaseButton-primary"] * { color: #FFFFFF !important; }
[data-testid="stBaseButton-primary"]:hover, [data-testid^="stBaseButton-primary"]:hover {
  transform: translateY(-1px); color: #FFFFFF !important; box-shadow: 0 8px 20px var(--fpa-accent-soft) !important; filter: brightness(1.06);
}
[data-testid="stDownloadButton"] button { width: 100%; }

[data-testid="stFileUploader"] section, [data-testid="stFileUploaderDropzone"] {
  background-color: var(--fpa-input) !important; border: 1px dashed var(--fpa-border-strong) !important; border-radius: 13px !important; padding: 12px 14px !important;
}
[data-testid="stFileUploaderDropzone"] * { color: var(--fpa-muted) !important; }
[data-testid="stFileUploaderDropzone"] button { background-color: var(--fpa-surface) !important; color: var(--fpa-text) !important; border: 1px solid var(--fpa-border-strong) !important; border-radius: 10px !important; }
[data-testid="stFileUploaderFileName"], [data-testid="stFileUploaderFile"] * { color: var(--fpa-text) !important; }

[data-testid="stExpander"] { background-color: var(--fpa-surface) !important; border: 1px solid var(--fpa-border) !important; border-radius: 14px !important; box-shadow: none !important; }
[data-testid="stExpander"] summary, [data-testid="stExpander"] summary * { color: var(--fpa-text) !important; font-size: 13px !important; font-weight: 600 !important; }
[data-testid="stExpander"] summary:hover * { color: var(--fpa-accent) !important; }
[data-testid="stExpander"] summary svg, [data-testid="stExpander"] summary [data-testid="stIconMaterial"] { color: var(--fpa-muted) !important; fill: currentColor !important; }
[data-testid="stExpander"] [data-testid="stExpanderDetails"] { border-top: 1px solid var(--fpa-border); }

[data-testid="stPlotlyChart"], [data-testid="stVegaLiteChart"] { transition: none !important; }
[data-testid="stPlotlyChart"] { width: 100%; max-width: 100%; }

@keyframes fpa-rise { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: none; } }
.metric-card, .watch-card { animation: fpa-rise 260ms cubic-bezier(.22,.61,.36,1) both; }
.hero, .section-head { animation: fpa-rise 280ms cubic-bezier(.22,.61,.36,1) both; }
[data-testid="stVerticalBlock"] > [data-testid="stVerticalBlockBorderWrapper"] { animation: none; }

@media (max-width: 760px) {
  [data-testid="stMainBlockContainer"] { padding: 0.8rem 0.85rem 2.4rem !important; }
  [data-testid="stHorizontalBlock"] { flex-wrap: wrap !important; gap: 0.6rem !important; }
  [data-testid="stColumn"] { flex: 1 1 100% !important; width: 100% !important; min-width: 0 !important; }
  .hero { padding: 20px 18px 18px; border-radius: 18px; }
  .hero-title { font-size: 25px; max-width: none; }
  .metric-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 9px; }
  .metric-value { font-size: 21px; }
  .section-title { font-size: 18px; }
  .section-head { margin-top: 24px; gap: 10px; }
  [class*="st-key-panel_"] { padding: 13px 13px !important; border-radius: 16px !important; }
  table.fpa-table { font-size: 12px; }
  table.fpa-table th { white-space: normal; overflow-wrap: anywhere; }
  .brand-badge { font-size: 10.5px; white-space: normal; }
  .watch-grid { grid-template-columns: minmax(0, 1fr); }
  [data-testid="stSidebar"]:not([data-collapsed="true"]) { min-width: 290px !important; max-width: 290px !important; }
}
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation-duration: 0.01ms !important; transition-duration: 0.01ms !important; }
}
</style>"""

DARK_CSS = r"""<style>
:root, .stApp {
  --fpa-bg: #0B1016;
  --fpa-surface: #141B24;
  --fpa-surface-2: #18212C;
  --fpa-sidebar: #0F1620;
  --fpa-border: #243142;
  --fpa-border-strong: #35465C;
  --fpa-text: #E8EEF5;
  --fpa-muted: #9AA8BA;
  --fpa-faint: #748396;
  --fpa-accent: #6AA9E9;
  --fpa-accent-2: #8CC0F2;
  --fpa-accent-soft: rgba(106, 169, 233, 0.14);
  --fpa-good: #4AD2A0;
  --fpa-good-bg: rgba(74, 210, 160, 0.12);
  --fpa-bad: #FF8A7E;
  --fpa-bad-bg: rgba(255, 138, 126, 0.12);
  --fpa-warn: #F0C36A;
  --fpa-warn-bg: rgba(240, 195, 106, 0.12);
  --fpa-shadow: 0 14px 34px rgba(0, 0, 0, 0.35);
  --fpa-shadow-hover: 0 18px 42px rgba(0, 0, 0, 0.48);
  --fpa-chip: #1C2836;
  --fpa-grid: rgba(232, 238, 245, 0.09);
  --fpa-hover: #1B2634;
  --fpa-input: #0E151E;
  --fpa-track: #2D3B4E;
}
.callout.warn { border-color: var(--fpa-border); }
.callout.danger { border-color: var(--fpa-border); }
.callout.ok { border-color: var(--fpa-border); }
</style>"""

MOTION_OFF_CSS = """<style>
*, *::before, *::after { animation: none !important; transition-duration: 0.01ms !important; }
</style>"""

PLOT_CONFIG = {"displayModeBar": False, "displaylogo": False, "responsive": True}


def theme_css(dark: bool, motion: bool = True) -> str:
    css = BASE_CSS + (DARK_CSS if dark else "")
    if not motion:
        css += MOTION_OFF_CSS
    return css


def chart_colors(dark: bool) -> dict:
    if dark:
        return {
            "text": "#E8EEF5",
            "axis": "#9AA8BA",
            "grid": "rgba(232, 238, 245, 0.10)",
            "zeroline": "rgba(232, 238, 245, 0.30)",
            "hover_bg": "#141B24",
            "hover_border": "#35465C",
            "worst": "#8B98AA",
            "base": "#6AA9E9",
            "best": "#4AD2A0",
            "good": "#4AD2A0",
            "bad": "#FF8A7E",
            "warn": "#F0C36A",
            "accent": "#6AA9E9",
            "accent2": "#8CC0F2",
            "muted_bar": "#33465C",
        }
    return {
        "text": "#1F2A37",
        "axis": "#5E6877",
        "grid": "#E8ECF1",
        "zeroline": "#C9BFB0",
        "hover_bg": "#FFFFFF",
        "hover_border": "#E4DCD0",
        "worst": "#8A93A0",
        "base": "#1F63AD",
        "best": "#0F7A5A",
        "good": "#0F7A5A",
        "bad": "#B3261E",
        "warn": "#9A6700",
        "accent": "#1F63AD",
        "accent2": "#2E7BC4",
        "muted_bar": "#D8CFC2",
    }
