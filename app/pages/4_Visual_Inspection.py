"""Page 4: visual inspection.
MODULE: 4_Visual_Inspection
PURPOSE: Compare a field photo with the reported progress of a Work_Package. Shows the
         reported percent, the AI Visible_Progress, the human expert value of demo photos,
         the difference and the Discrepancy flag. A photo check is evidence only.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import streamlit as st  # noqa: E402
from app import chrome, ui_helpers as ui  # noqa: E402
from app.session import current_store  # noqa: E402
from src import config, db, inspection, judges, llm, vision  # noqa: E402
from src.i18n import t  # noqa: E402
UPLOAD_PAGE = "pages/1_Project_Upload.py"
lang = chrome.page_setup("visual_inspection")
store = current_store()
STATUS_MESSAGES = {"unsupported": "vi.msg_unsupported", "invalid": "vi.msg_retry", "failed": "vi.msg_failed",
                   "rate_limit": "vi.msg_rate_limit", "no_credentials": "vi.msg_no_credentials",
                   "missing": "vi.msg_missing"}
def _show_result(check: vision.PhotoCheck, truth, demo_label: bool, project, package) -> None:
    if not check.ok:
        st.warning(t(STATUS_MESSAGES.get(check.status, "vi.msg_retry"), lang))
        return
    margin = f"{config.DISCREPANCY_MARGIN:g}"
    cols = st.columns(4 if truth is not None else 3)
    cols[0].metric(t("vi.reported", lang), ui.format_metric(check.reported_percent, "percent"))
    cols[1].metric(t("vi.visible_ai", lang), ui.format_metric(check.visible_progress, "percent"))
    cols[2].metric(t("vi.difference", lang),
                   t("vi.points", lang, n=f"{check.difference:+.1f}"))
    if truth is not None:
        cols[3].metric(t("vi.visible_truth", lang), ui.format_metric(truth, "percent"))
    if check.discrepancy:
        st.error(t("vi.discrepancy", lang, margin=margin))
    else:
        st.success(t("vi.consistent", lang, margin=margin))
    text, fallback = inspection.shown_description(check, project, package, lang)
    if text:
        st.write(t("vi.description", lang, text=text + (f" {t('vi.en_label', lang)}" if fallback else "")))
    source = t("vi.src_cache" if check.source == "cache" else "vi.src_llm", lang)
    st.caption(t("vi.model", lang, provider=check.provider, model=check.model_id, source=source))
    if truth is not None:
        st.caption(t("vi.truth_note", lang))
    if demo_label:
        chrome.demo_label(lang)
    st.caption(t("vi.evidence", lang))
def _page() -> None:
    projects = db.list_projects(store)
    if not projects:
        chrome.empty_state(t("vi.no_projects", lang), lang, link_path=UPLOAD_PAGE)
        chrome.stop_page(lang)
    chrome.demo_label_if(projects, lang)
    keys = [p.project_id for p in projects]
    by_key = {p.project_id: p for p in projects}
    wanted = st.session_state.get("selected_project")
    if st.session_state.get(judges.INSPECTION_FOCUS_KEY) is not None:
        st.session_state.pop("vi_project", None)                       # open the project chosen by the For Judges page
    col_p, col_w = st.columns(2)
    choice = col_p.selectbox(t("common.project", lang), keys,
                             index=keys.index(wanted) if wanted in keys else 0,
                             format_func=lambda k: f"{k} · {by_key[k].name}", key="vi_project")
    project = by_key[choice]
    packages = db.get_work_packages(store, project.id)
    if not packages:
        st.info(t("vi.no_packages", lang))
        chrome.stop_page(lang)
    with_photo = {p.wbs_code for p in inspection.demo_photos(project.project_id)} if project.is_demo else set()
    focus_code = st.session_state.pop(judges.INSPECTION_FOCUS_KEY, None)    # set by the For Judges page
    if focus_code is not None:
        st.session_state.pop("vi_package", None)
    package = col_w.selectbox(
        t("vi.package", lang), packages, key="vi_package",
        index=next((i for i, w in enumerate(packages) if w.wbs_code == focus_code), 0),
        format_func=lambda w: f"{'📷 ' if w.wbs_code in with_photo else ''}{w.wbs_code} {w.wbs_name} "
                              f"({ui.format_metric(w.percent_complete, 'percent')})")
    demo_photo = inspection.photo_for_package(project.project_id, package.wbs_code) if project.is_demo else None
    options = ["upload"] + (["demo"] if demo_photo else [])
    source = st.radio(t("vi.source", lang), options, horizontal=True, key=f"vi_source::{project.project_id}::{package.wbs_code}",
                      index=options.index("demo") if demo_photo else 0,
                      format_func=lambda o: t("vi.source_demo" if o == "demo" else "vi.source_upload", lang))
    image, name, photo = None, None, None
    if source == "demo" and demo_photo:
        image, name, photo = demo_photo.path.read_bytes(), demo_photo.file, demo_photo
    else:
        if project.is_demo and not demo_photo:
            st.caption(t("vi.no_demo_photo", lang))
        upload = st.file_uploader(t("vi.upload", lang), key="vi_upload")   # any type: unsupported ones get a message
        if upload is not None:
            image, name = upload.getvalue(), Path(upload.name).name
    if image is not None and vision.image_format(image) is not None:
        st.image(image, width="stretch")
    live = False
    if photo is not None:
        live = st.checkbox(t("vi.live", lang), key="vi_live")
    if live or photo is None:
        st.caption(t("vi.calls_left", lang, n=llm.calls_remaining()))
    result_key = f"vi_result::{project.project_id}::{package.wbs_code}"
    if st.button(t("vi.analyze", lang), type="primary", key="vi_analyze", disabled=image is None):
        with st.spinner(t("vi.spinner", lang)):
            st.session_state[result_key] = (inspection.run_check(
                store, project, package, image, photo_name=name, demo_photo=photo, live=live, language=lang), photo)
    shown = st.session_state.get(result_key)
    if shown is not None:
        check, used_photo = shown
        _show_result(check, used_photo.ground_truth if used_photo else None,
                     demo_label=project.is_demo and used_photo is not None, project=project, package=package)
    st.subheader(t("vi.history", lang))
    checks = inspection.package_checks(store, project, package)
    if not checks:
        st.caption(t("vi.history_none", lang))
    else:
        yes, no = t("vi.yes", lang), t("vi.no", lang)

        def _desc(c) -> str:
            text, fallback = inspection.shown_description(c, project, package, lang)
            return text + (f" {t('vi.en_label', lang)}" if fallback else "")
        chrome.wide_table([{
            t("vi.col_reported", lang): ui.format_metric(c.reported_percent, "percent"),
            t("vi.col_visible", lang): ui.format_metric(c.visible_progress, "percent"),
            t("vi.col_flag", lang): "" if c.pending else (yes if c.discrepancy_flagged else no),
            t("vi.col_status", lang): t("vi.pending" if c.pending else "vi.done", lang),
            t("vi.col_source", lang): f"{c.provider or ''} {c.model_id or ''}".strip() or "-",
            t("vi.col_description", lang): _desc(c),
        } for c in checks], wrap=[t("vi.col_description", lang)])
with chrome.page_guard(lang):
    _page()
