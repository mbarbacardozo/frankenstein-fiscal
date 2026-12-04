"""Fiscal Fantasma mascot: an original inline SVG (no Streamlit import).
MODULE: mascot
PURPOSE: A friendly ghost with a yellow construction hard hat, a reflective vest and an inspection
         clipboard. Drawn from scratch with basic shapes; every color comes from the Palette
         (Req 33.1). It does not use or imitate any logo or third-party character.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations

import html

from app.theme import PALETTE

MASCOT_TITLE = "Fiscal Fantasma"


def mascot_svg(size: int = 56, title: str = MASCOT_TITLE) -> str:
    """Inline SVG markup of the mascot, `size` px square, with an accessible title."""
    p = PALETTE
    label = html.escape(title, quote=True)
    return (
        f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64' width='{int(size)}' "
        f"height='{int(size)}' role='img' aria-label='{label}' class='ff-mascot'>"
        f"<title>{label}</title>"
        # body: rounded head, straight sides, wavy hem
        f"<path d='M12 56 V28 C12 15 21 8 32 8 C43 8 52 15 52 28 V56 L46 51 L40 56 L34 51 L28 56 "
        f"L22 51 Z' fill='{p['text']}' stroke='{p['glow']}' stroke-width='1.5' stroke-linejoin='round'/>"
        # reflective vest: two straps over the chest with silver stripes
        f"<path d='M16 36 L26 36 L28 52 L16 49 Z' fill='{p['alive']}'/>"
        f"<path d='M48 36 L38 36 L36 52 L48 49 Z' fill='{p['alive']}'/>"
        f"<rect x='16' y='41' width='11' height='2.4' fill='{p['series_bac']}'/>"
        f"<rect x='37' y='41' width='11' height='2.4' fill='{p['series_bac']}'/>"
        # hard hat: dome, brim and center ridge
        f"<path d='M15 22 C15 10 24 4 32 4 C40 4 49 10 49 22 Z' fill='{p['hardhat']}' "
        f"stroke='{p['background']}' stroke-width='1.2' stroke-linejoin='round'/>"
        f"<rect x='12' y='21' width='40' height='4' rx='2' fill='{p['hardhat']}' "
        f"stroke='{p['background']}' stroke-width='1.2'/>"
        f"<rect x='29.5' y='5' width='5' height='16' fill='{p['hardhat']}' stroke='{p['background']}' "
        f"stroke-width='1'/>"
        # face
        f"<ellipse cx='26' cy='32' rx='2.4' ry='3' fill='{p['background']}'/>"
        f"<ellipse cx='38' cy='32' rx='2.4' ry='3' fill='{p['background']}'/>"
        f"<path d='M27 38 Q32 42 37 38' fill='none' stroke='{p['background']}' stroke-width='1.8' "
        f"stroke-linecap='round'/>"
        # inspection clipboard held at the right
        f"<rect x='42' y='36' width='16' height='21' rx='2' fill='{p['accent']}' "
        f"stroke='{p['background']}' stroke-width='1.2'/>"
        f"<rect x='44.5' y='39' width='11' height='15' fill='{p['text']}'/>"
        f"<rect x='46' y='34.5' width='8' height='4' rx='1' fill='{p['series_bac']}' "
        f"stroke='{p['background']}' stroke-width='1'/>"
        f"<path d='M46 43 H54 M46 46.5 H54 M46 50 H51' stroke='{p['background']}' stroke-width='1.2' "
        f"stroke-linecap='round'/>"
        "</svg>")


# --- Floating Fiscal Fantasma (bottom-right corner) ---------------------------------------------------------
FLOAT_KEY = "ff-float"
FLOAT_SIZE_PX = 64
BUBBLE_CYCLE_SECONDS = 30
MASCOT_RIGHT_PX = 18
MASCOT_BOTTOM_PX = 16
STACK_GAP_PX = 24                  # space between the mascot and the bubble when it sits above it
POPOVER_KEY = "ff_float_pop"          # base key of the mascot popover; a counter is appended (see popover_key)
POPOVER_ROUND_KEY = "ff_float_pop_round"   # bumped each time the chat opens


def popover_key() -> str:
    """Key of the mascot popover in this run. Opening the chat bumps the round, so the browser gets a new popover
    widget that starts closed: an open popover would otherwise stay drawn above the chat dialog."""
    import streamlit as st
    return f"{POPOVER_KEY}_{st.session_state.get(POPOVER_ROUND_KEY, 0)}"
BUBBLE_MAX_WIDTH_PX = 260
BUBBLE_STACK_MAX_PX = 1099           # up to this width the bubble sits above the mascot instead of beside it


def floating_css() -> str:
    """CSS of the floating mascot: fixed bottom-right, gentle float, a tip bubble that appears now and then.
    Colors come from the PALETTE. Movement stops under prefers-reduced-motion; the bubble then shows on hover."""
    from urllib.parse import quote
    from app.theme import rgba
    p = PALETTE
    icon = quote(mascot_svg(FLOAT_SIZE_PX, MASCOT_TITLE), safe="")
    root = f".st-key-{FLOAT_KEY}"
    return f"""
<style>
{root} {{ position: fixed; right: {MASCOT_RIGHT_PX}px; bottom: {MASCOT_BOTTOM_PX}px; z-index: 1000; width: {FLOAT_SIZE_PX + 8}px;
  height: {FLOAT_SIZE_PX + 8}px; padding: 0; gap: 0; }}
{root} [data-testid="stPopover"] button {{ width: {FLOAT_SIZE_PX + 8}px; height: {FLOAT_SIZE_PX + 8}px;
  min-height: 0; padding: 0; border-radius: 50%; border: 1px solid {rgba(p["glow"], 0.55)};
  background: {p["surface"]} url("data:image/svg+xml;utf8,{icon}") center / {FLOAT_SIZE_PX}px no-repeat;
  box-shadow: 0 0 16px {rgba(p["glow"], 0.45)}; color: transparent; font-size: 0;
  animation: ff-float 5s ease-in-out infinite; }}
{root} [data-testid="stPopover"] button * {{ display: none; }}
{root} [data-testid="stPopover"] button:hover {{ border-color: {p["accent"]}; }}
/* The bubble is an overlay: it floats beside the mascot (to its left) and never takes layout space. */
{root} .ff-bubble {{ position: fixed; right: {MASCOT_RIGHT_PX + FLOAT_SIZE_PX + 8 + 12}px; bottom: {MASCOT_BOTTOM_PX + 8}px;
  width: max-content;
  max-width: {BUBBLE_MAX_WIDTH_PX}px; box-sizing: border-box;
  background: {p["surface"]}; color: {p["text"]}; border: 1px solid {rgba(p["glow"], 0.55)};
  border-radius: 14px 14px 4px 14px; padding: 9px 13px; font-size: 0.85rem; line-height: 1.35;
  box-shadow: 0 0 14px {rgba(p["glow"], 0.3)}; opacity: 0; visibility: hidden; pointer-events: none;
  animation: ff-bubble {BUBBLE_CYCLE_SECONDS}s ease-in-out 6s infinite; }}
@keyframes ff-float {{ 0%, 100% {{ transform: translateY(0); }} 50% {{ transform: translateY(-6px); }} }}
@keyframes ff-bubble {{ 0%, 2% {{ opacity: 0; visibility: hidden; }} 5%, 28% {{ opacity: 1; visibility: visible; }}
  32%, 100% {{ opacity: 0; visibility: hidden; }} }}
[data-testid="stPopoverBody"] {{ max-width: min(380px, 92vw); }}
/* Only the mascot itself keeps a small right gutter (as before); the bubble reserves no space. */
@media (min-width: 768px) {{ .block-container {{ padding-right: {FLOAT_SIZE_PX + 40}px; }} }}
/* Narrower screens (measured in a browser: below 1100px the For Judges links of the Welcome page reach the corner
   beside the mascot): the bubble moves above the mascot. It is never hidden and never takes layout space; pointer-events: none keeps links usable. */
@media (max-width: {BUBBLE_STACK_MAX_PX}px) {{
  {root} .ff-bubble {{ right: {MASCOT_RIGHT_PX}px; bottom: {MASCOT_BOTTOM_PX + FLOAT_SIZE_PX + 8 + STACK_GAP_PX}px; max-width: min({BUBBLE_MAX_WIDTH_PX}px, calc(100vw - 24px));
    border-radius: 14px 14px 4px 14px; font-size: 0.8rem; }} }}
@media (max-width: 767px) {{ {root} {{ right: 8px; bottom: 8px; }}
  {root} .ff-bubble {{ right: 8px; bottom: {8 + FLOAT_SIZE_PX + 8 + STACK_GAP_PX}px; }} }}
@media (prefers-reduced-motion: reduce) {{
  {root} [data-testid="stPopover"] button {{ animation: none; }}
  {root} .ff-bubble {{ animation: none; opacity: 0; visibility: hidden; }}
  {root}:hover .ff-bubble, {root}:focus-within .ff-bubble {{ opacity: 1; visibility: visible; }}
}}
</style>
"""


def bubble_html(tip: str) -> str:
    """The speech bubble markup for one tip (escaped)."""
    return f"<div class='ff-bubble' role='status'>{html.escape(tip)}</div>"


def render_floating(page_key: str, lang: str) -> None:
    """Draw the floating mascot: tip bubble for this page and, on click, the Ask Fiscal Fantasma glossary in place.
    The glossary entries link to the EVM Guide through a button, so the session is kept."""
    import streamlit as st
    from app.session import current_store
    from src import db, glossary, guide, ux
    from src.i18n import t
    st.markdown(floating_css(), unsafe_allow_html=True)
    try:
        loaded_ids = [p.project_id for p in db.list_projects(current_store())]
    except Exception:                              # a tip must never break a page
        loaded_ids = []
    with st.container(key=FLOAT_KEY):
        st.markdown(bubble_html(t(ux.mascot_tip_key(page_key, loaded_ids), lang)), unsafe_allow_html=True)
        # The mascot is the same kind of element in every run (a popover), so it never disappears. The chat buttons
        # bump its key (chat_ui._request_open), which gives a fresh, closed popover under the chat dialog.
        with st.popover("\U0001F47B", help=t("mascot.open", lang), key=popover_key()):
            st.markdown(f"**{t('help.panel_title', lang)}**")
            st.caption(t("help.panel_intro", lang))
            names = list(glossary.GLOSSARY_TERMS)
            entries = glossary.glossary_entries(lang)
            index = st.selectbox(t("help.panel_term", lang), range(len(names)),
                                 format_func=lambda i: entries[i][0], key="float_help_term")
            st.write(entries[index][1])
            from app import chat_ui
            chat_ui.chat_button("chat_open_float", lang)
            target = guide.guide_term_for(names[index])
            if target and page_key != "evm_guide" and st.button(t("mascot.read_more", lang), key="float_read_more"):
                st.session_state[guide.FOCUS_KEY] = target
                st.switch_page("pages/7_EVM_Guide.py")
