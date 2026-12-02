"""Page 10: User Guide.
MODULE: 10_User_Guide
PURPOSE: Step-by-step guide to every page (Req 62.6), in English and Spanish. The text comes from
         src/user_guide.py (the same source as docs/user-guide.md); formulas stay in the EVM Guide page.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import streamlit as st  # noqa: E402
from app import chrome  # noqa: E402
from src import user_guide  # noqa: E402
from src.i18n import t  # noqa: E402
lang = chrome.page_setup("user_guide")
def _page() -> None:
    st.markdown(user_guide.text(lang, "intro"))
    st.caption(user_guide.text(lang, "lang_note"))
    for n, sec in enumerate(user_guide.sections(lang)):
        with st.expander(sec.title, expanded=n == 0):
            for i, step in enumerate(sec.steps, start=1):
                st.markdown(f"{i}. {step}")
            try:
                st.page_link(chrome.PAGE_PATHS[sec.key],
                             label=t("guide.go_page", lang, page=t(f"nav.{sec.key}", lang)),
                             icon=":material/arrow_forward:")
            except Exception:  # page not resolvable from this entry point
                st.caption(t(f"nav.{sec.key}", lang))
    st.markdown(f"**{user_guide.text(lang, 'formulas')}**")
    try:
        st.page_link(chrome.PAGE_PATHS["evm_guide"], label=t("guide.go_evm", lang), icon=":material/menu_book:")
    except Exception:
        st.caption(t("nav.evm_guide", lang))
with chrome.page_guard(lang):
    _page()
