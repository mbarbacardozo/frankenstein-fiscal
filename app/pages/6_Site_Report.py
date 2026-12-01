"""Page 6: weekly site report and export.
MODULE: 6_Site_Report
PURPOSE: Pick a project and a 7-day period, show the structured report (from the Output_Cache in demo
         mode, from the model otherwise, or from the template when the model is not available) and
         download it as Markdown, HTML, Excel or Word, each with its Traceability_Block. The model writes only the text; numbers are computed.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import streamlit as st  # noqa: E402
from app import chrome  # noqa: E402
from app.session import current_store  # noqa: E402
from app.theme import PALETTE  # noqa: E402
from src import db, detail, export, llm, report  # noqa: E402
from src.i18n import t  # noqa: E402
UPLOAD_PAGE = "pages/1_Project_Upload.py"
lang = chrome.page_setup("site_report")
store = current_store()
def _page() -> None:
    projects = db.list_projects(store)
    if not projects:
        chrome.empty_state(t("sr.no_projects", lang), lang, link_path=UPLOAD_PAGE)
        chrome.stop_page(lang)
    chrome.demo_label_if(projects, lang)
    keys = [p.project_id for p in projects]
    by_key = {p.project_id: p for p in projects}
    wanted = st.session_state.get("selected_project")
    col_p, col_d = st.columns(2)
    choice = col_p.selectbox(t("common.project", lang), keys, index=keys.index(wanted) if wanted in keys else 0,
                             format_func=lambda k: f"{k} · {by_key[k].name}", key="sr_project")
    project = by_key[choice]
    period_end = col_d.date_input(t("sr.period_end", lang), value=project.status_date,
                                  key=f"sr_period::{project.project_id}", help=t("sr.period_help", lang))
    st.subheader(t("chart.header", lang))
    chrome.progress_chart(detail.build_series_data(store, project), project.status_date, lang,
                          key="sr_progress")
    key = f"sr_report::{project.project_id}::{lang}::{period_end.isoformat()}"
    go = st.button(t("sr.generate", lang), type="primary", key="sr_generate")
    regen = project.is_demo and st.button(t("sr.regenerate", lang), key="sr_regenerate")
    if project.is_demo:
        st.caption(t("sr.calls_left", lang, n=llm.calls_remaining()))
    if go or regen:
        with st.spinner(t("sr.spinner", lang)):
            st.session_state[key] = report.generate_site_report(
                store, project, lang, period_end=period_end, demo_mode=project.is_demo,
                regenerate=bool(regen), profile=chrome.current_profile())
    shown = st.session_state.get(key)
    if shown is None:
        st.caption(t("sr.hint", lang))
        return
    if shown.notice:
        st.warning(shown.message)
    st.markdown(shown.markdown)
    if shown.source == "cache":
        who = f" ({shown.provider} / {shown.model_id})" if shown.provider and shown.model_id else ""
        st.caption(t("sr.src_cache", lang, who=who))
    elif shown.source == "llm":
        st.caption(t("sr.src_llm", lang, provider=shown.provider, model=shown.model_id))
    else:
        st.caption(t("sr.src_template", lang))
    d1, d2, d3, d4 = st.columns(4)
    d1.download_button(t("sr.download_md", lang), report.render_markdown(shown),
                       file_name=f"{shown.file_stem}.md", mime="text/markdown", key="sr_dl_md",
                       width="stretch")
    d2.download_button(t("sr.download_html", lang), report.render_html(shown),
                       file_name=f"{shown.file_stem}.html", mime="text/html", key="sr_dl_html",
                       width="stretch")
    try:                                      # Excel and Word are built from the computed data, never from the text
        xlsx = export.render_xlsx(shown, PALETTE)
        docx = export.render_docx(shown, PALETTE)
    except Exception as exc:  # noqa: BLE001 - Markdown and HTML keep working
        chrome.friendly_error(exc, lang)
        st.warning(t("sr.export_failed", lang))
        return
    d3.download_button(t("sr.download_xlsx", lang), xlsx, file_name=f"{shown.file_stem}.xlsx",
                       mime=export.XLSX_MIME, key="sr_dl_xlsx", width="stretch")
    d4.download_button(t("sr.download_docx", lang), docx, file_name=f"{shown.file_stem}.docx",
                       mime=export.DOCX_MIME, key="sr_dl_docx", width="stretch")
with chrome.page_guard(lang):
    _page()
