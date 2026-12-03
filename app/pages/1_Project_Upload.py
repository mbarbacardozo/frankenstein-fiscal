"""Page 1: project upload and demo load.
MODULE: 1_Project_Upload
PURPOSE: Upload WBS and CBS files (or load the demo portfolio), validate them,
         run the semantic matching and show the count per Confidence_Band.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.1
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import streamlit as st  # noqa: E402
from app import chrome, ui_helpers as ui  # noqa: E402
from app.session import clear_session_expired, current_store, session_expired  # noqa: E402
from src import demo, samples, upload  # noqa: E402
from src.i18n import t  # noqa: E402
lang = chrome.page_setup("project_upload")
store = current_store()
with chrome.page_guard(lang):
    if session_expired():
        st.warning(t("session.expired", lang))
    # --- Demo portfolio -------------------------------------------------------
    st.subheader(t("up.demo_header", lang))
    if st.button(t("common.load_demo", lang), type="primary", key="load_demo"):
        result = demo.load_demo_portfolio(store)
        if result.ok:
            clear_session_expired()
            st.success(t("up.demo_loaded", lang, n=result.projects_loaded))
            for w in result.warnings:
                st.warning(w)
        else:
            st.error(result.error)
    # --- Own files --------------------------------------------------------------
    st.subheader(t("up.own_header", lang))
    st.info(t("common.usd_note", lang))
    with st.expander(t("up.schema_title", lang)):
        st.markdown(t("up.schema_body", lang))
    with st.expander(t("up.co_title", lang)):
        st.markdown(t("up.co_body", lang))
    st.markdown(t("up.try_first", lang))
    dl1, dl2 = st.columns(2)
    dl1.download_button(t("up.dl_wbs", lang), data=samples.sample_wbs_csv(),
                        file_name=samples.SAMPLE_WBS_FILENAME, mime="text/csv", key="dl_sample_wbs")
    dl2.download_button(t("up.dl_cbs", lang), data=samples.sample_cbs_csv(),
                        file_name=samples.SAMPLE_CBS_FILENAME, mime="text/csv", key="dl_sample_cbs")
    wbs_file = st.file_uploader(t("up.file_wbs", lang), type=["csv", "xlsx"], key="wbs_file")
    cbs_file = st.file_uploader(t("up.file_cbs", lang), type=["csv", "xlsx"], key="cbs_file")
    co_file = st.file_uploader(t("up.file_co", lang), type=["csv", "xlsx"], key="co_file")
    snap_file = st.file_uploader(t("up.file_snap", lang), type=["csv", "xlsx"], key="snap_file")

    def _show_errors(label_key: str, res: upload.UploadResult) -> None:
        st.error(t("up.not_stored", lang, label=t(label_key, lang)))
        for e in res.errors:
            st.write(f"- {e}")

    if st.button(t("up.store_btn", lang), key="store_files"):
        if not any((wbs_file, cbs_file, co_file, snap_file)):
            st.info(t("up.nothing", lang))
        stored_for_matching: list[str] = []
        failed = False
        if wbs_file is not None:
            res = upload.ingest_wbs(store, wbs_file, wbs_file.name)
            if res.ok:
                clear_session_expired()
                st.success(t("up.wbs_ok", lang, rows=res.rows, n=len(res.projects)))
                for w in res.warnings:
                    st.warning(w)
            else:
                failed = True
                _show_errors("up.label_wbs", res)
        if cbs_file is not None and not failed:
            res = upload.ingest_cbs(store, cbs_file, cbs_file.name)
            if res.ok:
                st.success(t("up.cbs_ok", lang, rows=res.rows, n=len(res.projects)))
                for w in res.warnings:
                    st.warning(w)
                stored_for_matching = res.projects
            else:
                _show_errors("up.label_cbs", res)
        if co_file is not None and not failed:
            res = upload.ingest_change_orders(store, co_file, co_file.name)
            if res.ok:
                st.success(t("up.co_ok", lang, rows=res.rows, n=len(res.projects)))
            else:
                _show_errors("up.label_co", res)
        if snap_file is not None and not failed:
            res = upload.ingest_snapshots(store, snap_file, snap_file.name)
            if res.ok:
                st.success(t("up.snap_ok", lang, rows=res.rows, n=len(res.projects)))
            else:
                _show_errors("up.label_snap", res)
        if stored_for_matching:
            bar = st.progress(0.0, text=t("up.matching", lang))
            run = upload.match_projects(
                store, stored_for_matching,
                lambda frac, key: bar.progress(
                    frac, text=t("up.matching_key", lang, item=key) if key else t("up.matching_done", lang)),
            )
            bar.empty()
            if run.pending:
                st.warning(t("up.pending", lang))
            else:
                c1, c2, c3 = st.columns(3)
                c1.metric(t("band.high", lang), run.band_counts["high"], help=ui.metric_help("band_high", lang))
                c2.metric(t("band.review", lang), run.band_counts["review"], help=ui.metric_help("band_review", lang))
                c3.metric(t("band.unmatched", lang), run.band_counts["unmatched"], help=ui.metric_help("band_unmatched", lang))
    for pid in upload.projects_without_packages(store):
        st.warning(t("up.no_packages", lang, pid=pid))
