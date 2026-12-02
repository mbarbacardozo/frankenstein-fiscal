"""Page 2: semantic match of cost items to work packages.
MODULE: 2_Semantic_Match
PURPOSE: Show every Cost_Item with its package, Match_Score and band, filter
         by band and project, reassign low-confidence items, list the
         Unmatched items and retry matching.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.1
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import streamlit as st  # noqa: E402
from app import chrome, ui_helpers as ui  # noqa: E402
from app.session import current_store, session_expired  # noqa: E402
from src import db, match_view, matching  # noqa: E402
from src.i18n import t  # noqa: E402
lang = chrome.page_setup("semantic_match")
store = current_store()
BAND_LABELS = {"high": t("band.high_short", lang), "review": t("band.review", lang),
               "unmatched": t("band.unmatched", lang)}
with chrome.page_guard(lang):
    if session_expired():
        st.warning(t("session.expired", lang))
    projects = db.list_projects(store)
    all_rows = match_view.match_rows(store)
    if not projects or not all_rows:
        chrome.empty_state(t("mt.no_matches", lang), lang, link_path="pages/1_Project_Upload.py")
        chrome.stop_page(lang)
    chrome.demo_label_if(projects, lang)
    acc = match_view.accuracy_panel(store)
    if acc is not None:
        with st.container(border=True, key="accuracy_panel"):
            st.markdown(f"**{t('mt.acc_title', lang)}** {t('mt.acc_items', lang, n=acc.n)}")
            st.caption(t("mt.acc_target", lang, target=f"{acc.target:.0%}"))
            target = f"{acc.target:.0%}"
            # One row per kind of element, so the two columns always line up whatever the text length.
            titles, helps, metrics, notes = (st.columns(2) for _ in range(4))
            titles[0].markdown(f"**{t('mt.acc_scope_title', lang)}**")
            titles[1].markdown(f"**{t('mt.acc_name_title', lang)}**")
            helps[0].caption(t("mt.acc_scope_help", lang))
            helps[1].caption(t("mt.acc_name_help", lang))
            for col, top1, top3 in ((metrics[0], acc.top1, acc.top3),
                                    (metrics[1], acc.name_only_top1, acc.name_only_top3)):
                m_top1, m_top3 = col.columns(2)
                m_top1.metric(t("mt.top1", lang), f"{top1:.1%}", help=ui.metric_help("top1", lang))
                m_top3.metric(t("mt.top3", lang), f"{top3:.1%}", help=ui.metric_help("top3", lang))
            notes[0].caption(t("mt.meets" if acc.meets_target else "mt.below", lang, target=target))
            notes[1].caption(t("mt.baseline", lang))        # a comparison, not a pass or fail (Req 4.20)
    focus = st.session_state.pop("match_focus_project", None)      # set by the Deviation Board link
    if focus in [p.project_id for p in projects]:
        st.session_state["match_project"] = focus
    col_p, col_b = st.columns(2)
    project_key = col_p.selectbox(t("common.project", lang),
                                  ["All"] + [p.project_id for p in projects], key="match_project",
                                  format_func=lambda k: t("common.all", lang) if k == "All" else k)
    bands = col_b.multiselect(t("mt.band_filter", lang), list(BAND_LABELS),
                              default=list(BAND_LABELS), format_func=BAND_LABELS.get,
                              key="match_bands")
    scope = None if project_key == "All" else project_key
    rows = match_view.filter_rows(all_rows, bands, scope)
    counts = {b: sum(1 for r in match_view.filter_rows(all_rows, None, scope) if r.band == b)
              for b in BAND_LABELS}
    m1, m2, m3 = st.columns(3)
    m1.metric(t("band.high", lang), counts["high"], help=ui.metric_help("band_high", lang))
    m2.metric(t("band.review", lang), counts["review"], help=ui.metric_help("band_review", lang))
    m3.metric(t("band.unmatched", lang), counts["unmatched"], help=ui.metric_help("band_unmatched", lang))
    st.subheader(t("mt.cost_items", lang))
    if rows:
        chrome.wide_table([{
            t("mt.col_project", lang): r.project_id, t("mt.col_code", lang): r.code,
            t("mt.col_description", lang): r.description,
            t("mt.col_assigned", lang): r.assigned or t("common.none", lang),
            t("mt.col_score", lang): f"{r.score:.2f}",
            t("mt.col_band", lang): BAND_LABELS[r.band],
            t("mt.col_manual", lang): t("mt.manual", lang) if r.manual else "",
            t("mt.col_top3", lang): r.candidates_text,
        } for r in rows], wrap=[t("mt.col_description", lang), t("mt.col_top3", lang)], help={
            t("mt.col_score", lang): ui.metric_help("score_column", lang),
            t("mt.col_band", lang): ui.metric_help("band_column", lang),
            t("mt.col_top3", lang): ui.metric_help("top3_column", lang)})
    else:
        st.info(t("mt.no_rows", lang))
    st.subheader(t("mt.unmatched_header", lang))
    unmatched = match_view.unmatched_rows(match_view.filter_rows(all_rows, None, scope))
    if unmatched:
        st.caption(t("mt.unmatched_help", lang))
        chrome.wide_table([{
            t("mt.col_project", lang): r.project_id, t("mt.col_code", lang): r.code,
            t("mt.col_description", lang): r.description,
            t("mt.col_score", lang): f"{r.score:.2f}",
            t("mt.col_top3", lang): r.candidates_text} for r in unmatched],
            wrap=[t("mt.col_description", lang), t("mt.col_top3", lang)])
    else:
        st.success(t("mt.unmatched_none", lang))
    st.subheader(t("mt.reassign_header", lang))
    st.caption(t("mt.reassign_help", lang))
    in_scope = match_view.filter_rows(all_rows, None, scope)
    pending_review = match_view.review_rows(in_scope)
    eligible = pending_review + [r for r in in_scope if r.band != "high" and r.manual]
    if eligible:
        labels = {r.cost_item_id: f"{r.project_id} {r.code} {r.description}"
                                  + (t("mt.manual_suffix", lang) if r.manual else "")
                  for r in eligible}
        item_id = st.selectbox(t("mt.reassign_item", lang), list(labels),
                               format_func=labels.get, key="reassign_item")
        options = match_view.reassign_options(store, item_id)
        code = st.selectbox(t("mt.reassign_pkg", lang), [c for c, _ in options],
                            format_func=lambda c: f"{c} {dict(options)[c]}", key="reassign_wbs")
        if st.button(t("mt.reassign_btn", lang), key="reassign_confirm"):
            try:
                matching.reassign_match(store, item_id, code)
                st.success(t("mt.reassign_ok", lang))
                st.rerun()
            except matching.ReassignError as exc:
                st.error(str(exc))
    else:
        st.info(t("mt.reassign_none", lang))
    st.subheader(t("mt.retry_header", lang))
    if st.button(t("mt.retry_btn", lang), key="retry_matching", disabled=scope is None):
        outcome = match_view.retry_matching(store, scope)
        if outcome.pending:
            st.warning(t("mt.retry_pending_cache" if outcome.reason == "cache_missing"
                         else "mt.retry_pending_model", lang))
        else:
            st.success(t("mt.retry_ok", lang))
            st.rerun()
    if scope is None:
        st.caption(t("mt.retry_pick", lang))
