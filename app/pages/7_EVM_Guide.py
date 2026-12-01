"""Page 7: EVM Guide.
MODULE: 7_EVM_Guide
PURPOSE: Every EVM term the app uses: definition in our own words, formula, how to read it and a worked example
         with the numbers the app calculates for the synthetic project P01. Ends with the official references.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import streamlit as st  # noqa: E402

from app import chrome  # noqa: E402
from src import guide  # noqa: E402
from src.i18n import t  # noqa: E402

lang = chrome.page_setup("evm_guide")


def _page() -> None:
    values = guide.example_values(lang)
    if values:
        st.markdown(t("guide.intro", lang, project=values["project"], date=values["date"]))
    else:
        st.info(t("guide.no_example", lang))
    focus = st.session_state.pop(guide.FOCUS_KEY, None)
    for term in guide.GUIDE_TERMS:
        texts = guide.term_texts(term, lang, values)
        with st.expander(texts["title"], expanded=(term == focus)):
            st.markdown(texts["def"])
            st.markdown(f"**{t('guide.label_formula', lang)}**")
            st.code(texts["formula"], language=None)
            st.markdown(f"**{t('guide.label_read', lang)}**")
            st.markdown(texts["read"])
            if values:
                st.markdown(f"**{t('guide.label_example', lang)}**")
                st.markdown(texts["example"])
    st.subheader(t("guide.refs_title", lang))
    st.caption(t("guide.refs_note", lang))
    for label_key, url in guide.REFERENCES:
        st.markdown(f"- [{t(label_key, lang)}]({url})")


with chrome.page_guard(lang):
    _page()
