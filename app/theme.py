"""Fiscal Fantasma visual design: palette, CSS and Plotly template.
MODULE: theme
PURPOSE: One source of colors (PALETTE) for the CSS, the Streamlit config theme,
         the state colors and every Plotly chart (Req 30). The palette, the
         contrast function and the Plotly template have no Streamlit import, so
         they are unit-testable; `apply()` imports Streamlit lazily.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations
from types import MappingProxyType
from typing import Mapping
import plotly.graph_objects as go
import plotly.io as pio
# Original dark design: near-black charcoal page, dark purple cards with a subtle
# purple glow, pumpkin orange accent, toxic green / amber / crimson for the states.
PALETTE: Mapping[str, str] = MappingProxyType({
    "background": "#0F0D14",     # page, near-black charcoal
    "sidebar": "#151020",
    "surface": "#1F1533",       # card surface, dark purple
    "border": "#4A2F86",        # card border (purple, subtle)
    "glow": "#8B5CF6",          # glow color (used at low alpha)
    "accent": "#FF7A1A",        # pumpkin orange
    "accent_text": "#1A0F00",   # text on the accent color
    "text": "#F4EFFA",
    "muted": "#BFB5D1",
    "grid": "#3A2D57",          # chart grid lines, muted purple
    "alive": "#7CFF3F",         # toxic green
    "zombie": "#FFB020",        # amber
    "flatline": "#FF3B5C",      # crimson
    "undetermined": "#9A90AE",
    "series_pv": "#B79CFF",     # lilac: planned value
    "series_bac": "#C9C2D8",    # light grey: BAC
    "hardhat": "#FFD21F",       # mascot: yellow construction hard hat
})
FONT_STACK = '"Inter", "Segoe UI", system-ui, -apple-system, sans-serif'
BASE_FONT_PX = 16
CARD_RADIUS_PX = 16
CARD_PADDING_PX = 20
CARD_GAP_PX = 16
METRIC_LABEL_REM = 0.78      # metric card label: smaller than the default so it fits, and it wraps instead of clipping
TOPBAR_TOP_REM = 0          # Streamlit's header scrolls away (position: absolute), so the bar pins to the very top
METRIC_VALUE_REM = 1.4       # metric card value (the number): unchanged
def _luminance(color: str) -> float:
    h = color.lstrip("#")
    rgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
def contrast_ratio(foreground: str, background: str) -> float:
    """WCAG contrast ratio between two #RRGGBB colors (1 to 21)."""
    a, b = sorted((_luminance(foreground), _luminance(background)), reverse=True)
    return (a + 0.05) / (b + 0.05)
def rgba(color: str, alpha: float) -> str:
    h = color.lstrip("#")
    return f"rgba({int(h[0:2], 16)}, {int(h[2:4], 16)}, {int(h[4:6], 16)}, {alpha})"
def plotly_template() -> go.layout.Template:
    """Shared dark Plotly template built from the PALETTE."""
    axis = dict(gridcolor=PALETTE["grid"], zerolinecolor=PALETTE["grid"],
                linecolor=PALETTE["grid"], tickfont=dict(color=PALETTE["muted"]),
                title=dict(font=dict(color=PALETTE["muted"])))
    return go.layout.Template(layout=go.Layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor=rgba(PALETTE["surface"], 0.55),
        font=dict(family=FONT_STACK, size=14, color=PALETTE["text"]),
        xaxis=axis, yaxis=axis,
        legend=dict(font=dict(color=PALETTE["text"]), bgcolor="rgba(0,0,0,0)"),
        colorway=[PALETTE["series_pv"], PALETTE["alive"], PALETTE["accent"],
                  PALETTE["zombie"], PALETTE["flatline"]],
        hoverlabel=dict(bgcolor=PALETTE["surface"], font=dict(color=PALETTE["text"])),
    ))
def config_toml() -> str:
    """Text of `.streamlit/config.toml` (a test checks the file equals this)."""
    return (
        "[theme]\n"
        'base = "dark"\n'
        f'primaryColor = "{PALETTE["accent"]}"\n'
        f'backgroundColor = "{PALETTE["background"]}"\n'
        f'secondaryBackgroundColor = "{PALETTE["surface"]}"\n'
        f'textColor = "{PALETTE["text"]}"\n'
        'font = "sans serif"\n'
        "\n[client]\n"
        "showSidebarNavigation = false\n"
        'toolbarMode = "minimal"\n'
        "\n[browser]\n"
        "gatherUsageStats = false\n"
    )
def css() -> str:
    p = PALETTE
    glow = rgba(p["glow"], 0.25)
    border = rgba(p["glow"], 0.45)
    return f"""
<style>
html, body, .stApp, .stApp p, .stApp label, .stApp li, .stApp h1, .stApp h2, .stApp h3, .stApp h4,
.stApp input, .stApp textarea, .stApp button, .stApp a,
[data-testid="stMarkdownContainer"], [data-testid="stMetric"] *, [data-testid="stSidebar"] p {{ font-family: {FONT_STACK}; }}
/* Restore the icon font so Material icon names render as glyphs, not words */
[data-testid="stIconMaterial"], span[class*="material-symbols"], .material-icons {{
  font-family: "Material Symbols Rounded", "Material Icons" !important; }}
[data-testid="stMetricValue"] {{ font-size: {METRIC_VALUE_REM}rem; }}
[data-testid="stMetricValue"] > div {{ overflow: visible; text-overflow: clip; }}
.stApp {{ background: {p["background"]}; color: {p["text"]}; font-size: {BASE_FONT_PX}px; }}
[data-testid="stSidebar"] {{ background: {p["sidebar"]}; border-right: 1px solid {border}; }}
[data-testid="stHeader"] {{ background: transparent; }}
.block-container {{ padding-top: 2rem; padding-bottom: 3rem; max-width: 1280px; }}
h1, h2, h3, h4 {{ color: {p["text"]}; letter-spacing: -0.01em; }}
a {{ color: {p["accent"]}; }}
[data-testid="stCaptionContainer"], .stCaption {{ color: {p["muted"]}; }}
/* Cards */
.ff-card, div[class*="st-key-ffcard-"], [data-testid="stMetric"] {{
  background: {p["surface"]}; border: 1px solid {border}; border-radius: {CARD_RADIUS_PX}px;
  box-shadow: 0 0 18px {glow}; padding: {CARD_PADDING_PX}px; }}
div[class*="st-key-ffcard-"] {{ margin-bottom: {CARD_GAP_PX}px; gap: 0.6rem; }}
[data-testid="stMetric"] {{ padding: 14px 18px; }}
[data-testid="stMetricLabel"] {{ color: {p["muted"]}; font-size: {METRIC_LABEL_REM}rem; line-height: 1.2;
  min-height: 2.4em; align-items: flex-start; }}
[data-testid="stMetricLabel"] *, [data-testid="stMetricLabel"] p {{ white-space: normal !important;
  overflow: visible !important; text-overflow: clip !important; font-size: {METRIC_LABEL_REM}rem; line-height: 1.2; }}
/* Wide tables (chrome.wide_table): wrapped text, horizontal scroll, never a clipped cell */
.ff-table-scroll {{ overflow-x: auto; border: 1px solid {border}; border-radius: {CARD_RADIUS_PX}px;
  background: {p["surface"]}; margin-bottom: 1rem; }}
.ff-table-scroll table {{ border-collapse: collapse; width: 100%; font-size: 0.88rem; }}
.ff-table-scroll th {{ background: {rgba(p["glow"], 0.18)}; color: {p["text"]}; text-align: left;
  padding: 8px 12px; border-bottom: 1px solid {border}; white-space: nowrap; }}
.ff-table-scroll td {{ padding: 8px 12px; border-bottom: 1px solid {rgba(p["glow"], 0.18)}; vertical-align: top;
  white-space: nowrap; color: {p["text"]}; }}
.ff-table-scroll td.ff-wrap, .ff-table-scroll th.ff-wrap {{ white-space: normal; word-break: break-word;
  min-width: 16rem; }}
.ff-table-scroll tr:last-child td {{ border-bottom: 0; }}
[data-testid="stDataFrame"] {{ border-radius: {CARD_RADIUS_PX}px; overflow: hidden;
  border: 1px solid {border}; }}
[data-testid="stExpander"] {{ background: {p["surface"]}; border: 1px solid {border};
  border-radius: {CARD_RADIUS_PX}px; }}
/* Buttons */
.stButton > button[kind="primary"], .stDownloadButton > button[kind="primary"] {{
  background: {p["accent"]}; color: {p["accent_text"]}; border: 0; font-weight: 700;
  border-radius: 999px; }}
.stButton > button, .stDownloadButton > button {{ border-radius: 999px;
  border: 1px solid {border}; }}
.stButton > button:hover {{ border-color: {p["accent"]}; color: {p["accent"]}; }}
/* Header, avatar, ghost tip, footer */
.ff-header {{ display: flex; align-items: center; gap: 14px; margin-bottom: 0.5rem; }}
.ff-avatar {{ width: 44px; height: 44px; border-radius: 50%; display: inline-flex;
  align-items: center; justify-content: center; font-weight: 800; font-size: 1.05rem;
  color: {p["accent_text"]}; background: {p["accent"]}; box-shadow: 0 0 14px {glow}; }}
.ff-welcome {{ font-weight: 600; }}
.ff-role {{ color: {p["muted"]}; font-size: 0.9rem; }}
.ff-tip {{ background: {rgba(p["glow"], 0.12)}; border-left: 4px solid {p["accent"]};
  border-radius: 12px; padding: 10px 16px; color: {p["text"]}; margin: 0.25rem 0 1.25rem 0; }}
.ff-tip {{ display: flex; align-items: center; gap: 12px; }}
.ff-ghostrow {{ display: flex; align-items: center; gap: 12px; margin: 0.25rem 0 0.75rem 0; }}
.ff-mascot {{ flex: 0 0 auto; }}
.ff-hero {{ display: flex; flex-wrap: wrap; align-items: center; gap: 12px 24px; margin-bottom: 0.75rem; }}
.ff-hero > div {{ flex: 1 1 15rem; min-width: 0; }}
/* Never break inside a word: "Frankenstein" and "Fiscal" are two lines, and the size shrinks with the width */
.ff-hero .ff-hero-name {{ margin: 0; font-size: clamp(1.45rem, 1.1rem + 1.6vw, 2.6rem); line-height: 1.1;
  word-break: normal; overflow-wrap: normal; hyphens: none; white-space: normal; }}
.ff-hero .ff-hero-name span {{ display: block; white-space: nowrap; }}
div[class*="st-key-ffcard-enter"] .stButton button {{ white-space: normal; height: auto; min-height: 2.6rem; }}
div[class*="st-key-ffcard-enter"] .stButton button p {{ white-space: normal; overflow: visible; text-overflow: clip; }}
.ff-hero-tagline {{ color: {p["accent"]}; font-size: 1.25rem; font-weight: 600; margin-top: 6px; }}
div[class*="st-key-ffcard-module-"] {{ min-height: 11rem; }}
.ff-badges {{ display: flex; flex-wrap: wrap; gap: 8px; margin: -0.35rem 0 0.9rem 0; }}
.ff-badge {{ border: 1px solid {border}; background: {rgba(p["glow"], 0.14)}; color: {p["muted"]};
  border-radius: 999px; padding: 2px 11px; font-size: 0.78rem; white-space: nowrap; }}
.ff-footer {{ text-align: center; color: {p["muted"]}; font-size: 0.9rem; margin-top: 3rem;
  padding-top: 1rem; border-top: 1px solid {border}; }}
/* Board */
.ff-col-head {{ display: flex; justify-content: space-between; align-items: baseline;
  padding: 10px 16px; margin-bottom: {CARD_GAP_PX}px; border-radius: 12px;
  background: {p["surface"]}; border: 1px solid {border}; }}
.ff-col-title {{ font-weight: 700; font-size: 1.1rem; }}
.ff-col-count {{ font-size: 1.8rem; font-weight: 800; }}
.ff-card-title {{ font-weight: 700; font-size: 1.1rem; line-height: 1.3; }}
.ff-card-type {{ color: {p["muted"]}; font-size: 0.9rem; }}
.ff-bar {{ height: 10px; border-radius: 999px; background: {rgba(p["text"], 0.12)};
  overflow: hidden; margin: 6px 0 2px 0; }}
.ff-bar > span {{ display: block; height: 100%; border-radius: 999px; }}
.ff-bar-label {{ color: {p["muted"]}; font-size: 0.85rem; }}
.ff-stats {{ display: flex; justify-content: space-between; gap: 12px; margin-top: 8px; }}
.ff-stat-label {{ color: {p["muted"]}; font-size: 0.8rem; }}
.ff-stat-value {{ font-weight: 700; }}
/* Block 6 (Req 62): top bar, wrapping text, board cards, footer, narrow screens */
[data-testid="stElementContainer"]:has(.ff-topbar) {{ position: sticky; top: {TOPBAR_TOP_REM}rem; z-index: 990; background: {p["background"]};
  padding: 0.35rem 0 0.5rem 0; margin-bottom: 0.5rem; }}
.ff-topbar {{ display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.35rem 1rem;
  background: {p["surface"]}; border: 1px solid {border}; border-radius: 12px; padding: 0.45rem 0.9rem; }}
.ff-topbar-page {{ font-weight: 700; font-size: 1.05rem; overflow-wrap: anywhere; }}
.ff-topbar-meta {{ display: flex; flex-wrap: wrap; gap: 0.35rem 0.5rem; }}
.ff-pill {{ border: 1px solid {border}; border-radius: 999px; padding: 1px 10px; font-size: 0.8rem;
  color: {p["muted"]}; overflow-wrap: anywhere; }}
.ff-pill-on {{ border-color: {p["alive"]}; color: {p["alive"]}; }}
.ff-pill-off {{ border-color: {p["zombie"]}; color: {p["zombie"]}; }}
.stButton > button, .stDownloadButton > button, [data-testid="stPageLink"] a {{ height: auto; min-height: 2.5rem;
  white-space: normal; }}
.stButton > button p, .stDownloadButton > button p, [data-testid="stPageLink"] a p {{ white-space: normal;
  overflow: visible; text-overflow: clip; overflow-wrap: anywhere; text-align: center; }}
.ff-ticket-title {{ font-weight: 700; line-height: 1.3; margin-top: 4px; overflow-wrap: anywhere; }}
.ff-card-title, .ff-card-type, .ff-stat-value, .ff-stat-label {{ overflow-wrap: anywhere; }}
.ff-stats {{ flex-wrap: wrap; margin-bottom: 1rem; }}
.ff-stats > div {{ min-width: 3.2rem; }}
.st-key-fffooter {{ align-items: center; }}
.ff-footer a {{ white-space: nowrap; }}
@media (max-width: 640px) {{
  .block-container {{ padding-left: 1rem; padding-right: 1rem; }}
  .ff-topbar {{ padding: 0.4rem 0.7rem; }}
  .ff-topbar-page {{ font-size: 0.95rem; width: 100%; }}
  div[class*="st-key-ffcard-"] {{ padding: 14px; }}
  [data-testid="stMetricValue"] {{ font-size: 1.15rem; }}
}}
</style>
"""
def apply() -> None:
    """Inject the CSS and register the Plotly template as the default (call once per render)."""
    import streamlit as st
    st.markdown(css(), unsafe_allow_html=True)
    pio.templates["fiscal_fantasma"] = plotly_template()
    pio.templates.default = "fiscal_fantasma"
