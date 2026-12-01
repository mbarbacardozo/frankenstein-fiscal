"""Page 8: The Stitches.
MODULE: 8_The_Stitches
PURPOSE: Shows the Frankenstein idea in one glance: the parts that were stitched together (semantic match, EVM
         engine, visual inspection, LLM reports, data store, Streamlit) and the data that crosses each stitch,
         with the technology of each part and a link to the page where it can be seen.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import streamlit as st  # noqa: E402

from app import chrome  # noqa: E402
from app.theme import PALETTE  # noqa: E402
from src import stitches  # noqa: E402
from src.i18n import t  # noqa: E402

lang = chrome.page_setup("stitches")


def _page() -> None:
    st.markdown(t("stitch.intro", lang))
    st.info(t("stitch.rule", lang))
    st.subheader(t("stitch.diagram_title", lang))
    st.graphviz_chart(stitches.to_dot(lang, PALETTE), width="stretch")
    st.subheader(t("stitch.parts_title", lang))
    for start in range(0, len(stitches.PARTS), 2):
        for col, part in zip(st.columns(2, gap="medium"), stitches.PARTS[start:start + 2]):
            with col, st.container(key=f"ffcard-stitch-{part.key}"):
                st.markdown(f"### {stitches.part_name(part.key, lang)}")
                st.write(stitches.part_description(part.key, lang))
                st.caption(f"{t('stitch.tech_label', lang)}: {stitches.tech_label(part.tech_key, lang)}")
                try:
                    st.page_link(chrome.PAGE_PATHS[part.page_key],
                                 label=f"{t('stitch.see_it', lang)} {t(f'nav.{part.page_key}', lang)}",
                                 icon=":material/arrow_forward:")
                except Exception:  # page not resolvable from this entry point
                    st.caption(f"{t('stitch.see_it', lang)} {t(f'nav.{part.page_key}', lang)}")


with chrome.page_guard(lang):
    _page()
