"""Page 2: semantic match of cost items to work packages.
MODULE: 2_Semantic_Match
PURPOSE: Show every Cost_Item with its package, Match_Score and band, filter
         by band and project, reassign low-confidence items, list the
         Unmatched items and retry matching.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.1
"""
import sys
from dataclasses import replace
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
    project_ids = [p.project_id for p in projects]
    if st.session_state.get("match_project") not in ["All", *project_ids]:
        st.session_state["match_project"] = project_ids[0]          # default: the first project, not all of them
    if "match_bands" not in st.session_state:
        st.session_state["match_bands"] = list(BAND_LABELS)
    scope_now = None if st.session_state["match_project"] == "All" else st.session_state["match_project"]
    chapters = ["All", *match_view.chapter_options(all_rows, scope_now)]
    if st.session_state.get("match_chapter") not in chapters:
        st.session_state["match_chapter"] = "All"
    manual_options = {"any": t("mt.f_any", lang), "yes": t("mt.f_yes", lang), "no": t("mt.f_no", lang)}

    FILTER_DEFAULTS = {"match_bands": list(BAND_LABELS), "match_chapter": "All", "match_score": (0.0, 1.0),
                       "match_amount": 0.0, "match_manual": "any", "match_query": ""}

    def clear_filters() -> None:
        for key, value in FILTER_DEFAULTS.items():
            st.session_state[key] = value
        st.session_state["match_project"] = project_ids[0]

    with st.container(key="ffgrid"):
        c1, c2, c3 = st.columns(3)
        project_key = c1.selectbox(t("common.project", lang), ["All", *project_ids], key="match_project",
                                   format_func=lambda k: t("common.all", lang) if k == "All" else k)
        bands = c2.multiselect(t("mt.band_filter", lang), list(BAND_LABELS), format_func=BAND_LABELS.get,
                               key="match_bands")
        chapter = c3.selectbox(t("mt.f_chapter", lang), chapters, key="match_chapter",
                               format_func=lambda c: t("mt.f_all_chapters", lang) if c == "All" else c)
        c4, c5, c6 = st.columns(3)
        score_range = c4.slider(t("mt.f_score", lang), 0.0, 1.0, FILTER_DEFAULTS["match_score"], 0.01,
                                key="match_score")
        min_amount = c5.number_input(t("mt.f_amount", lang), min_value=0.0, step=1000.0, key="match_amount")
        manual = c6.selectbox(t("mt.f_manual", lang), list(manual_options), key="match_manual",
                              format_func=manual_options.get)
        c7, c8 = st.columns([2, 1], vertical_alignment="bottom")
        query = c7.text_input(t("mt.f_search", lang), key="match_query", placeholder=t("mt.f_search_ph", lang))
        c8.button(t("mt.f_clear", lang), key="match_clear", on_click=clear_filters, width="stretch")
    scope = None if project_key == "All" else project_key
    filters = match_view.MatchFilters(
        project=scope, bands=tuple(bands), chapter=None if chapter == "All" else chapter,
        score_min=score_range[0], score_max=score_range[1], min_amount=float(min_amount),
        manual={"any": None, "yes": True, "no": False}[manual], query=query)
    rows = match_view.apply_filters(all_rows, filters)
    counts = {b: sum(1 for r in match_view.filter_rows(all_rows, None, scope) if r.band == b)
              for b in BAND_LABELS}
    m1, m2, m3 = st.columns(3)
    m1.metric(t("band.high", lang), counts["high"], help=ui.metric_help("band_high", lang))
    m2.metric(t("band.review", lang), counts["review"], help=ui.metric_help("band_review", lang))
    m3.metric(t("band.unmatched", lang), counts["unmatched"], help=ui.metric_help("band_unmatched", lang))

    @st.dialog(t("mt.view_cand", lang), width="large")
    def candidates_dialog(item_id: int) -> None:
        """Top-3 candidates of one cost item with their scores, and the reassign action."""
        row = next((r for r in match_view.match_rows(store) if r.cost_item_id == item_id), None)
        if row is None:
            st.info(t("mt.no_rows", lang))
            return
        st.markdown(f"**{t('mt.cand_title', lang, code=row.code)}**")
        st.caption(f"{row.project_id} · {row.description}")
        st.caption(t("mt.cand_current", lang, assigned=row.assigned or t("common.none", lang),
                     score=f"{row.score:.2f}", band=BAND_LABELS[row.band]))
        cands = match_view.candidate_rows(row)
        chrome.wide_table([{
            t("mt.cand_col_rank", lang): c["rank"], t("mt.cand_col_code", lang): c["code"],
            t("mt.cand_col_name", lang): c["name"], t("mt.cand_col_score", lang): f"{c['score']:.2f}",
            t("mt.cand_col_band", lang): BAND_LABELS[c["band"]]} for c in cands],
            wrap=[t("mt.cand_col_name", lang)])
        options = match_view.reassign_options(store, item_id)
        names = dict(options)
        pick = st.selectbox(t("mt.cand_reassign_pkg", lang), [c for c, _ in options], key=f"cand_pkg_{item_id}",
                            format_func=lambda c: f"{c} {names[c]}")
        if st.button(t("mt.reassign_btn", lang), key=f"cand_confirm_{item_id}", type="primary"):
            try:
                matching.reassign_match(store, item_id, pick)
                st.rerun()
            except matching.ReassignError as exc:
                st.error(str(exc))

    def candidate_table(table_rows, key: str, columns, wrap) -> None:
        """One page of rows with a "View candidates" button per row (a hidden Streamlit button per row)."""
        info = chrome.pager(key, len(table_rows), lang, filters)
        page_rows = table_rows[info.start:info.end]
        targets = [f"ffhidden-{key}-{r.cost_item_id}" for r in page_rows]
        chrome.large_table([columns(r) for r in page_rows], lang, wrap=wrap, action_targets=targets,
                           action_header=t("mt.col_cand", lang), action_label=t("mt.view_cand", lang))
        with st.container(key=f"ffhidden-{key}"):
            for r, target in zip(page_rows, targets):
                if st.button(t("mt.view_cand", lang), key=target):
                    candidates_dialog(r.cost_item_id)

    def project_col(r) -> dict:
        return {t("mt.col_project", lang): r.project_id} if scope is None else {}

    st.subheader(t("mt.cost_items", lang))
    if rows:
        candidate_table(rows, "match_items", lambda r: {
            t("mt.col_code", lang): r.code, **project_col(r),
            t("mt.col_description", lang): r.description,
            t("mt.col_assigned", lang): r.assigned or t("common.none", lang),
            t("mt.col_score", lang): f"{r.score:.2f}",
            t("mt.col_band", lang): BAND_LABELS[r.band],
            t("mt.col_amount", lang): f"{r.amount:,.0f}",
            t("mt.col_manual", lang): t("mt.manual", lang) if r.manual else "",
        }, [t("mt.col_description", lang), t("mt.col_assigned", lang)])
    else:
        st.info(t("mt.no_rows", lang))
    st.subheader(t("mt.unmatched_header", lang))
    unmatched = match_view.unmatched_rows(match_view.apply_filters(
        all_rows, replace(filters, bands=(), manual=None)))
    if unmatched:
        st.caption(t("mt.unmatched_help", lang))
        candidate_table(unmatched, "match_unmatched", lambda r: {
            t("mt.col_code", lang): r.code, **project_col(r),
            t("mt.col_description", lang): r.description,
            t("mt.col_score", lang): f"{r.score:.2f}",
            t("mt.col_amount", lang): f"{r.amount:,.0f}",
        }, [t("mt.col_description", lang)])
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
