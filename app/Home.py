"""Home: the Welcome page.
MODULE: Home
PURPOSE: First screen of the app. It never gates anything: no login, no form, no required click. The sidebar
         menu with every module is visible from the first second and every module is one click away. "Start demo"
         is an optional shortcut that loads the synthetic portfolio and opens the Dashboard.
AUTHOR: Frankenstein Fiscal team
VERSION: 2.0
"""
import html
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamlit as st  # noqa: E402

from app import chrome  # noqa: E402
from app.mascot import mascot_svg  # noqa: E402
from app.session import current_store  # noqa: E402
from app.session import clear_session_expired  # noqa: E402
from src import db, demo, ux  # noqa: E402
from src.i18n import t  # noqa: E402

lang = chrome.page_setup("welcome", show_title=False)
store = current_store()

# (page key, material icon) of the module cards, in the order of the menu.
MODULES = (
    ("project_upload", ":material/upload_file:"),
    ("semantic_match", ":material/hub:"),
    ("evm_control", ":material/monitoring:"),
    ("visual_inspection", ":material/photo_camera:"),
    ("progress_report", ":material/edit_note:"),
    ("site_report", ":material/description:"),
    ("deviation_board", ":material/view_kanban:"),
)


def _page() -> None:
    # One word per line, so the browser never has to break inside "Frankenstein" (Req 47.2)
    name_lines = "".join(f"<span>{html.escape(word)}</span>" for word in t("app.name", lang).split())
    left, right = st.columns([1.2, 1], gap="large", vertical_alignment="center")
    with left:
        st.markdown(f"<div class='ff-hero'>{mascot_svg(150, t('app.name', lang))}"
                    f"<div><h1 class='ff-hero-name'>{name_lines}</h1>"
                    f"<div class='ff-hero-tagline'>{t('welcome.tagline', lang)}</div></div></div>",
                    unsafe_allow_html=True)
        st.markdown(t("welcome.subtitle", lang))
    with right:
        with st.container(key="ffcard-enter"):
            st.subheader(t("welcome.enter_title", lang))
            st.write(t("welcome.enter_text", lang))
            status = ux.portfolio_status(db.list_projects(store))
            if status.demo:
                st.success(ux.welcome_status_text(status, lang), icon=":material/check_circle:")
            elif st.button(t("common.load_demo", lang), key="welcome_load_demo", width="stretch"):
                result = demo.load_demo_portfolio(store)
                if result.ok:
                    clear_session_expired()
                    st.rerun()                                  # the top bar and this card show the new state
                else:
                    st.error(result.error)
            # One button per row at full width, so no label is ever cut ("Watch demo · ≈ 60 s" in EN and ES)
            if st.button(t("welcome.start_demo", lang), type="primary", key="start_demo", width="stretch"):
                result = demo.load_demo_portfolio(store) if not status.demo else None   # load only when missing
                if result is None or result.ok:
                    clear_session_expired()
                    st.switch_page(chrome.PAGE_PATHS["dashboard"])
                else:
                    st.error(result.error)
            if st.button(f"{t('tour.watch', lang)} · {t('tour.label', lang)}", key="watch_demo",
                         width="stretch"):
                if chrome.start_tour(store):                  # optional, manual guided demo
                    st.switch_page(chrome.PAGE_PATHS["dashboard"])
                else:
                    st.error(t("tour.no_demo", lang))
            st.page_link(chrome.PAGE_PATHS["judges"], label=t("welcome.judges", lang), icon=":material/gavel:")
            st.caption(t("welcome.note", lang))
    st.subheader(t("welcome.modules_title", lang))
    for start in range(0, len(MODULES), 3):
        for col, (key, icon) in zip(st.columns(3, gap="medium"), MODULES[start:start + 3]):
            with col, st.container(key=f"ffcard-module-{key}"):
                st.markdown(f"### {icon} {t(f'nav.{key}', lang)}")
                st.write(t(f"welcome.mod_{key}", lang))
                st.page_link(chrome.PAGE_PATHS[key], label=t("welcome.open", lang), icon=":material/arrow_forward:")


with chrome.page_guard(lang):
    _page()
