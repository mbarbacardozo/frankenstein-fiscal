"""Page 5: progress report form and report history.
MODULE: 5_Progress_Report
PURPOSE: Single-column field form (date, project, work package, percent, comment, optional photo).
         A saved report updates the package percent, appends a snapshot, recomputes the project state
         and runs the photo check. Report_History is append-only.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402
from app import chrome, ui_helpers as ui  # noqa: E402
from app.session import current_store  # noqa: E402
from src import config, db, progress  # noqa: E402
from src.i18n import t  # noqa: E402
UPLOAD_PAGE = "pages/1_Project_Upload.py"
lang = chrome.page_setup("progress_report")
store = current_store()
def _error_text(err: progress.FieldError) -> str:
    field_label = t(f"pr.f_{err.field}", lang)
    if err.code == progress.E_DATE_RULE:
        return t("pr.err_date", lang, date=err.report_date.isoformat(), latest=err.latest_date.isoformat())
    if err.code == progress.E_COMMENT_REQUIRED:
        return t("pr.err_comment", lang)
    return t("pr.err_range" if err.code == progress.E_RANGE else "pr.err_required", lang, field=field_label)
def _show_outcome(outcome: dict) -> None:
    st.success(t("pr.saved", lang, percent=ui.format_metric(outcome["percent"], "percent")))
    st.markdown(f"{ui.state_icon(outcome['state'])} " + t("pr.new_state", lang,
                state=ui.state_label(outcome["state"], lang)))
    if outcome["pending"]:
        st.warning(t("pr.photo_pending", lang))
    elif outcome["visible"] is not None:
        st.info(t("pr.photo_ok", lang, visible=ui.format_metric(outcome["visible"], "percent"),
                  reported=ui.format_metric(outcome["percent"], "percent")))
        if outcome["flagged"]:
            st.error(t("pr.photo_flag", lang, margin=f"{config.DISCREPANCY_MARGIN:g}"))
def _photo_text(check) -> str:
    if check is None:
        return t("pr.photo_none", lang)
    if check.pending:
        return t("pr.photo_pending_short", lang)
    visible = ui.format_metric(check.visible_progress, "percent")
    return t("pr.photo_flag_short" if check.discrepancy_flagged else "pr.photo_clear_short", lang,
             visible=visible)
def _page() -> None:
    projects = db.list_projects(store)
    if not projects:
        chrome.empty_state(t("pr.no_projects", lang), lang, link_path=UPLOAD_PAGE)
        chrome.stop_page(lang)
    chrome.demo_label_if(projects, lang)
    keys = [p.project_id for p in projects]
    by_key = {p.project_id: p for p in projects}
    wanted = st.session_state.get("selected_project")
    st.subheader(t("pr.form_header", lang))
    choice = st.selectbox(t("common.project", lang), keys, index=keys.index(wanted) if wanted in keys else 0,
                          format_func=lambda k: f"{k} · {by_key[k].name}", key="pr_project")
    project = by_key[choice]
    packages = progress.packages_of_project(db.get_work_packages(store, project.id), project.project_id)
    if not packages:
        st.info(t("pr.no_packages", lang))
        chrome.stop_page(lang)
    package = st.selectbox(t("pr.package", lang), packages, key=f"pr_package::{project.project_id}",
                           format_func=lambda w: f"{w.wbs_code} {w.wbs_name}")
    snapshots = db.get_snapshots(store, project.id)
    latest = progress.latest_snapshot_date(snapshots)
    st.caption(t("pr.current", lang, percent=ui.format_metric(package.percent_complete, "percent"),
                 latest=latest.isoformat() if latest else t("pr.no_snapshot", lang)))
    with st.form("progress_form", clear_on_submit=False, border=True):
        report_date = st.date_input(t("pr.date", lang), key="pr_date",
                                    value=progress.suggested_report_date(snapshots, project.status_date))
        percent = st.number_input(t("pr.percent", lang), min_value=0.0, max_value=100.0, step=0.5,
                                  value=None, placeholder="0-100", key="pr_percent")
        comment = st.text_area(t("pr.comment", lang), help=t("pr.comment_help", lang), key="pr_comment")
        photo = st.file_uploader(t("pr.photo", lang), key="pr_photo")
        submitted = st.form_submit_button(t("pr.save", lang), type="primary", width="stretch")
    if submitted:
        result = progress.submit_progress_report(
            store, project, package, report_date=report_date, percent=percent, comment=comment,
            photo=photo.getvalue() if photo is not None else None,
            photo_name=photo.name if photo is not None else None, profile=chrome.current_profile())
        if result.ok:
            check = result.photo_check
            st.session_state["pr_outcome"] = {
                "percent": float(percent), "state": result.state, "pending": result.photo_pending,
                "visible": check.visible_progress if check is not None and check.ok else None,
                "flagged": bool(check is not None and check.ok and check.discrepancy)}
            st.rerun()
        for err in result.errors:
            st.error(_error_text(err))
    outcome = st.session_state.pop("pr_outcome", None)
    if outcome is not None:
        _show_outcome(outcome)
    # --- Report_History: append-only, newest first -----------------------------------------------------
    st.subheader(t("pr.history", lang))
    entries = progress.report_history(store, project, package)
    if not entries:
        st.caption(t("pr.history_none", lang))
    else:
        st.dataframe(pd.DataFrame([{
            t("pr.col_date", lang): e.report.report_date.isoformat(),
            t("pr.col_project", lang): project.project_id,
            t("pr.col_package", lang): f"{e.package_code} {e.package_name}",
            t("pr.col_percent", lang): ui.format_metric(e.report.percent_complete, "percent"),
            t("pr.col_comment", lang): e.report.comment,
            t("pr.col_by", lang): e.report.reported_by + (
                f", {chrome.role_label(e.report.reported_role, lang)}" if e.report.reported_role else ""),
            t("pr.col_photo", lang): _photo_text(e.check),
        } for e in entries]), width="stretch", hide_index=True)
        st.caption(t("pr.history_note", lang))
with chrome.page_guard(lang):
    _page()
