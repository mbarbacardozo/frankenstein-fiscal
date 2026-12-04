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
    # Night scene (sky gradient, stars, moon, hill silhouettes, fog); see `sky_css` and `scene_svg`
    "sky_top": "#1E0B45",       # deep purple
    "sky_mid": "#150F36",
    "sky_bottom": "#0A1636",    # midnight blue
    "star": "#F4EFFA",
    "moon": "#EDE7FA",
    "hill": "#06040C",          # silhouettes: hill, pumpjack, drilling rig
    "fog": "#8FA3D9",
})
# Night scene tuning. Alphas are kept low so text stays readable over the moon and the fog (a test composes them).
MOON_ALPHA = 0.4             # the moon disc over the sky
MOON_GLOW_ALPHA = 0.16       # centre of the halo
FOG_ALPHA = 0.16             # strongest fog, at the bottom edge
STARS_QUIET = (26, 0.42)     # (count, alpha) of the stars on every page: sparse and very subtle
STARS_WELCOME = (46, 0.85)   # per star layer on the Welcome page (two layers, twinkling)
FONT_STACK = '"Inter", "Segoe UI", system-ui, -apple-system, sans-serif'
BASE_FONT_PX = 16
CARD_RADIUS_PX = 16
CARD_PADDING_PX = 20
CARD_GAP_PX = 16
METRIC_LABEL_REM = 0.78      # metric card label: smaller than the default so it fits, and it wraps instead of clipping
TOPBAR_TOP_REM = 0          # Streamlit's header scrolls away (position: absolute), so the bar pins to the very top
JUDGE_BAR_TOP_REM = 4.6      # the For Judges bar pins below the two-row top bar
TABLE_MAX_HEIGHT_REM = 28    # large tables: about 12 visible rows (header included), then the container scrolls
TOOLBAR_CLEARANCE_REM = 4.25  # top padding of the page: the Streamlit toolbar (Share) sits above the top bar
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
def _star_layers(count: int, alpha: float, seed: int) -> str:
    """CSS background layers: `count` one-pixel stars at fixed pseudo-random places (the same on every render)."""
    import random
    rng = random.Random(seed)
    color = rgba(PALETTE["star"], alpha)
    return ", ".join(
        f"radial-gradient(circle at {rng.uniform(1, 99):.1f}% {rng.uniform(1, 80):.1f}%, {color} 0, {color} 1px, "
        f"transparent 1.7px)" for _ in range(count))
def sky_css() -> str:
    """Gradient sky and sparse stars fixed behind every page. Content, cards and charts keep their own surfaces."""
    p = PALETTE
    count, alpha = STARS_QUIET
    return f"""
html {{ background: {p["background"]} linear-gradient(180deg, {p["sky_top"]} 0%, {p["sky_mid"]} 55%, {p["sky_bottom"]} 100%) fixed;
  min-height: 100%; }}
body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"], [data-testid="stBottom"] {{
  background: transparent !important; }}
body::before {{ content: ""; position: fixed; inset: 0; z-index: -1; pointer-events: none;
  background: {_star_layers(count, alpha, 7)}; }}"""
def welcome_scene_css() -> str:
    """Welcome page only: twinkling stars, a glowing moon, low fog and the silhouettes of a pumpjack and a drilling rig."""
    from urllib.parse import quote
    count, alpha = STARS_WELCOME
    svg = quote(scene_svg(), safe="")
    return f"""
<style>
body::before {{ background: {_star_layers(count, alpha, 7)}; animation: ff-twinkle 7s ease-in-out infinite; }}
html::before {{ content: ""; position: fixed; inset: 0; z-index: -1; pointer-events: none;
  background: {_star_layers(count, alpha, 23)}; animation: ff-twinkle 9s ease-in-out -4s infinite; }}
body::after {{ content: ""; position: fixed; inset: 0; z-index: -1; pointer-events: none;
  background: url("data:image/svg+xml;utf8,{svg}") center bottom / cover no-repeat; }}
.ff-hero {{ background: radial-gradient(ellipse at center, {rgba(PALETTE["background"], 0.72)} 0%, {rgba(PALETTE["background"], 0.55)} 55%, transparent 80%); }}
@keyframes ff-twinkle {{ 0%, 100% {{ opacity: 0.35; }} 50% {{ opacity: 1; }} }}
@media (prefers-reduced-motion: reduce) {{
  body::before, html::before {{ animation: none; opacity: 0.7; }}
}}
</style>
"""
def scene_svg() -> str:
    """The Welcome scene as one SVG (1600 x 900, anchored to the bottom): moon, halo, hill, rig, pumpjack, fog.
    Drawn from basic shapes; every color comes from the PALETTE. No external image or third-party design."""
    p = PALETTE
    hill = p["hill"]
    stroke = f"stroke='{hill}' stroke-linecap='round' stroke-linejoin='round' fill='none'"
    rungs = "".join(f"<path d='M{762 - (760 - y) * 0.1:.1f} {y} H{778 + (760 - y) * 0.1:.1f}' {stroke} stroke-width='3'/>"
                    for y in range(540, 760, 36))
    braces = "".join(
        f"<path d='M{762 - (760 - y) * 0.1:.1f} {y} L{778 + (760 - y - 36) * 0.1:.1f} {y + 36}' {stroke} stroke-width='2.5'/>"
        for y in range(540, 720, 36))
    return (
        "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 1600 900' preserveAspectRatio='xMidYMax slice'>"
        "<defs>"
        f"<radialGradient id='halo'><stop offset='0' stop-color='{p['moon']}' stop-opacity='{MOON_GLOW_ALPHA}'/>"
        f"<stop offset='1' stop-color='{p['moon']}' stop-opacity='0'/></radialGradient>"
        f"<linearGradient id='fog' x1='0' y1='0' x2='0' y2='1'><stop offset='0' stop-color='{p['fog']}' stop-opacity='0'/>"
        f"<stop offset='1' stop-color='{p['fog']}' stop-opacity='{FOG_ALPHA}'/></linearGradient>"
        "</defs>"
        # moon: halo, disc, a few soft craters
        "<circle cx='850' cy='520' r='330' fill='url(#halo)'/>"
        f"<circle cx='850' cy='520' r='95' fill='{p['moon']}' fill-opacity='{MOON_ALPHA}'/>"
        f"<circle cx='822' cy='498' r='15' fill='{p['sky_mid']}' fill-opacity='0.22'/>"
        f"<circle cx='880' cy='550' r='22' fill='{p['sky_mid']}' fill-opacity='0.18'/>"
        f"<circle cx='868' cy='482' r='8' fill='{p['sky_mid']}' fill-opacity='0.2'/>"
        # hill
        f"<path d='M0 842 C260 806 480 772 760 762 C1010 754 1270 792 1600 826 L1600 900 L0 900 Z' fill='{hill}'/>"
        # drilling rig: lattice derrick, crown block, substructure, guy lines
        f"<path d='M730 760 L762 520 H778 L810 760' {stroke} stroke-width='4'/>"
        f"{rungs}{braces}"
        f"<rect x='752' y='504' width='36' height='16' rx='2' fill='{hill}'/>"
        f"<rect x='722' y='752' width='96' height='14' fill='{hill}'/>"
        f"<rect x='700' y='738' width='40' height='16' fill='{hill}'/>"
        f"<path d='M770 504 L640 770 M770 504 L910 770' {stroke} stroke-width='1.6'/>"
        # pumpjack: samson post, rocking beam with horse head, counterweight, crank, rod, wellhead
        "<g transform='translate(-100 0)'>"
        f"<path d='M1030 776 L1062 692 L1094 776' {stroke} stroke-width='6'/>"
        f"<path d='M980 700 Q996 676 1024 684 L1150 706 L1152 724 L1028 704 Q1000 712 980 700 Z' fill='{hill}'/>"
        f"<circle cx='1062' cy='692' r='9' fill='{hill}'/>"
        f"<path d='M1150 716 L1132 764' {stroke} stroke-width='5'/>"
        f"<circle cx='1128' cy='772' r='26' fill='{hill}'/>"
        f"<rect x='1152' y='700' width='26' height='34' rx='3' fill='{hill}'/>"
        f"<path d='M992 706 V770' {stroke} stroke-width='3'/>"
        f"<rect x='978' y='768' width='28' height='10' fill='{hill}'/>"
        "</g>"
        # low fog over the foot of the hill
        "<rect x='0' y='690' width='1600' height='210' fill='url(#fog)'/>"
        f"<ellipse cx='500' cy='820' rx='520' ry='34' fill='{p['fog']}' fill-opacity='{FOG_ALPHA / 2:.3f}'/>"
        f"<ellipse cx='1250' cy='840' rx='480' ry='30' fill='{p['fog']}' fill-opacity='{FOG_ALPHA / 2:.3f}'/>"
        "</svg>")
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
.stApp {{ color: {p["text"]}; font-size: {BASE_FONT_PX}px; }}
{sky_css()}
[data-testid="stSidebar"] {{ background: {p["sidebar"]}; border-right: 1px solid {border}; }}
[data-testid="stHeader"] {{ background: transparent; }}
.block-container {{ padding-top: {TOOLBAR_CLEARANCE_REM}rem; padding-bottom: 3rem; max-width: 1280px; }}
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
/* Large tables (more than 25 rows): fixed height, sticky header row and first column, scrollbar above and below */
.ff-table-large {{ max-height: {TABLE_MAX_HEIGHT_REM}rem; overflow: auto; margin-bottom: 0.5rem; }}
.ff-table-large th {{ position: sticky; top: 0; z-index: 3; background-color: {p["surface"]};
  background-image: linear-gradient({rgba(p["glow"], 0.18)}, {rgba(p["glow"], 0.18)}); }}
.ff-table-large td.ff-sticky {{ position: sticky; left: 0; z-index: 2; background: {p["surface"]};
  box-shadow: 1px 0 0 {border}; font-weight: 600; }}
.ff-table-large th.ff-sticky {{ left: 0; z-index: 4; }}
.ff-top-scroll {{ overflow-x: auto; overflow-y: hidden; height: 14px; border: 1px solid {border};
  border-bottom: 0; border-radius: {CARD_RADIUS_PX}px {CARD_RADIUS_PX}px 0 0; background: {p["surface"]}; }}
.ff-top-scroll > div {{ height: 1px; }}
.ff-table-large .ff-cand {{ background: transparent; color: {p["accent"]}; border: 1px solid {border};
  border-radius: 999px; padding: 2px 12px; cursor: pointer; white-space: nowrap; font-size: 0.82rem; }}
.ff-table-large .ff-cand:hover {{ border-color: {p["accent"]}; }}
.ff-pager-label {{ text-align: center; color: {p["muted"]}; font-size: 0.9rem; }}
div[class*="st-key-ffhidden"] {{ display: none; }}
/* Fiscal Fantasma chat */
.st-key-ffchatlog {{ max-height: 22rem; overflow-y: auto; padding-right: 0.25rem; }}
.ff-chat-row {{ display: flex; gap: 10px; margin: 0 0 0.7rem 0; align-items: flex-start; }}
.ff-chat-user {{ flex-direction: row-reverse; }}
.ff-chat-avatar {{ flex: 0 0 auto; }}
.ff-chat-you {{ flex: 0 0 auto; color: {p["muted"]}; font-size: 0.75rem; padding-top: 6px; }}
.ff-chat-msg {{ background: {p["surface"]}; border: 1px solid {border}; border-radius: 14px; padding: 8px 12px;
  max-width: 85%; overflow-wrap: anywhere; line-height: 1.4; }}
.ff-chat-user .ff-chat-msg {{ background: {rgba(p["glow"], 0.18)}; }}
.ff-chat-badge {{ display: inline-block; margin-top: 6px; border: 1px solid {border}; border-radius: 999px;
  padding: 0 8px; font-size: 0.72rem; color: {p["muted"]}; }}
/* Filter grid: three per row on a laptop, one column on a narrow screen */
div[class*="st-key-ffgrid"] [data-testid="stHorizontalBlock"] {{ flex-wrap: wrap; }}
div[class*="st-key-ffgrid"] [data-testid="stColumn"] {{ min-width: min(100%, 14rem); }}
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
[data-testid="stElementContainer"]:has(.ff-topbar) {{ position: sticky; top: {TOPBAR_TOP_REM}rem; z-index: 990; background: transparent;
  padding: 0.35rem 0 0.5rem 0; margin-bottom: 0.5rem; }}
.ff-topbar {{ display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.35rem 1rem;
  background: {p["surface"]}; border: 1px solid {border}; border-radius: 12px; padding: 0.45rem 0.9rem; }}
.ff-topbar-page {{ font-weight: 700; font-size: 1.05rem; overflow-wrap: anywhere; }}
.ff-topbar-page {{ flex: 1 1 100%; }}
.ff-topbar-meta {{ display: flex; flex-wrap: wrap; flex: 1 1 100%; gap: 0.35rem 0.5rem; }}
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
/* For Judges guided bar: sticky under the top bar on wide screens, in the page flow on a phone (never covers content) */
div[class*="st-key-ffjudgebar"] {{ position: sticky; top: {JUDGE_BAR_TOP_REM}rem; z-index: 980; background: {p["surface"]};
  border: 1px solid {p["accent"]}; border-radius: 12px; padding: 12px 0.9rem; margin-bottom: 0.75rem;
  box-sizing: border-box; }}
div[class*="st-key-ffjudgebar"] {{ height: auto !important; min-height: 0; overflow: visible; }}
div[class*="st-key-ffjudgebar"] p {{ overflow-wrap: anywhere; word-break: normal; margin: 0; }}
div[class*="st-key-ffjudgebar"] .ff-judgebar-title {{ font-size: 0.9rem; line-height: 1.4; font-weight: 700;
  color: {p["text"]}; padding: 2px 0; }}
div[class*="st-key-ffjudgebar"] [data-testid="stHorizontalBlock"] {{ align-items: center; }}
div[class*="st-key-ffjudgebar"] [data-testid="stColumn"] {{ display: flex; flex-direction: column; justify-content: center; }}
div[class*="st-key-ffjudgebar"] [data-testid="stElementContainer"] {{ margin: 0; }}
/* Streamlit pulls markdown up with margin-bottom: -16px; in the bar that made the title overflow its column, so the
   text sat below the buttons and against the bottom border. */
div[class*="st-key-ffjudgebar"] [data-testid="stMarkdownContainer"] {{ margin-bottom: 0 !important; }}
div[class*="st-key-ffjudgebar"] .stButton > button {{ min-height: 2.25rem; padding-top: 0.3rem; padding-bottom: 0.3rem; }}
div[class*="st-key-ffjudgebar"] .stButton > button p {{ font-size: 0.9rem; line-height: 1.4; }}
/* The bar grows with its content: the title wraps inside its own column and the buttons drop under it when tight */
div[class*="st-key-ffjudgebar"] [data-testid="stHorizontalBlock"] {{ flex-wrap: wrap; row-gap: 0.4rem; height: auto; }}
div[class*="st-key-ffjudgebar"] [data-testid="stColumn"] {{ height: auto; }}
div[class*="st-key-ffjudgebar"] [data-testid="stColumn"]:first-child {{ flex: 1 1 20rem !important; min-width: min(20rem, 100%) !important; width: auto !important; }}
div[class*="st-key-ffjudgebar"] [data-testid="stColumn"]:not(:first-child) {{ flex: 1 1 9rem !important; min-width: min(9rem, 100%) !important; width: auto !important; }}
div[class*="st-key-ffcard-judgenext"] {{ border-color: {p["accent"]}; }}
.ff-judge-next {{ color: {p["accent"]}; font-weight: 700; font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.04em; }}
@media (max-width: 640px) {{
  div[class*="st-key-ffjudgebar"] {{ position: static; }}
  .block-container {{ padding-left: 1rem; padding-right: 1rem; }}
  .ff-topbar {{ padding: 0.4rem 0.7rem; }}
  .ff-topbar-page {{ font-size: 0.95rem; width: 100%; }}
  div[class*="st-key-ffcard-"] {{ padding: 14px; }}
  [data-testid="stMetricValue"] {{ font-size: 1.15rem; }}
}}
</style>
"""
def apply(welcome: bool = False) -> None:
    """Inject the CSS and register the Plotly template as the default (call once per render).
    `welcome=True` adds the night scene of the Welcome page."""
    import streamlit as st
    st.markdown(css(), unsafe_allow_html=True)
    if welcome:
        st.markdown(welcome_scene_css(), unsafe_allow_html=True)
    pio.templates["fiscal_fantasma"] = plotly_template()
    pio.templates.default = "fiscal_fantasma"
