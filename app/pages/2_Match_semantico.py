"""Page 2: semantic match of cost items to work packages.

MODULE: 2_Match_semantico
PURPOSE: Show every Cost_Item with its package, Match_Score and band, filter
         by band and project, reassign low-confidence items, list the
         Unmatched items and retry matching.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from app.session import current_store, session_expired  # noqa: E402
from src import db, match_view, matching  # noqa: E402

st.set_page_config(page_title="Semantic match", page_icon="🧬", layout="wide")
store = current_store()

BAND_LABELS = {"high": "High", "review": "Review", "unmatched": "Unmatched"}

st.title("Semantic match")
st.caption("Fiscal Fantasma: each budget line finds its work package here. Low scores are shown honestly.")

if session_expired():
    st.warning("Your session expired and the ghosts swept the data away. "
               "Load the demo portfolio or upload your files again.")

projects = db.list_projects(store)
all_rows = match_view.match_rows(store)
if not projects or not all_rows:
    st.info("No matches yet. Load the demo portfolio or upload your WBS and CBS on the "
            "Project upload page, and the ghosts will get to work.")
    st.stop()

acc = match_view.accuracy_panel(store)
if acc is not None:
    with st.container(border=True, key="accuracy_panel"):
        st.markdown("**Matcher accuracy on the synthetic demo** "
                    f"({acc.n} cost items with known ground truth)")
        st.caption(f"Top-3 target: {acc.target:.0%} for both text compositions. "
                   "These are the measured figures, not adjusted.")
        left, right = st.columns(2)
        with left:
            st.markdown("**Name plus scope description**")
            st.caption("The package text is its name followed by its scope description.")
            a1, a2 = st.columns(2)
            a1.metric("Top-1 accuracy", f"{acc.top1:.1%}")
            a2.metric("Top-3 accuracy", f"{acc.top3:.1%}")
            st.caption("Top-3 meets the 85% target." if acc.meets_target
                       else "Top-3 is below the 85% target.")
        with right:
            st.markdown("**Name only**")
            st.caption("The package text is its name alone, with no scope description.")
            b1, b2 = st.columns(2)
            b1.metric("Top-1 accuracy (name only)", f"{acc.name_only_top1:.1%}")
            b2.metric("Top-3 accuracy (name only)", f"{acc.name_only_top3:.1%}")
            st.caption("Top-3 meets the 85% target." if acc.name_only_meets_target
                       else "Top-3 is below the 85% target.")

col_p, col_b = st.columns(2)
project_key = col_p.selectbox("Project", ["All"] + [p.project_id for p in projects], key="match_project")
bands = col_b.multiselect("Confidence band", list(BAND_LABELS), default=list(BAND_LABELS),
                          format_func=BAND_LABELS.get, key="match_bands")
scope = None if project_key == "All" else project_key
rows = match_view.filter_rows(all_rows, bands, scope)

counts = {b: sum(1 for r in match_view.filter_rows(all_rows, None, scope) if r.band == b)
          for b in BAND_LABELS}
m1, m2, m3 = st.columns(3)
m1.metric("High confidence", counts["high"])
m2.metric("Review", counts["review"])
m3.metric("Unmatched", counts["unmatched"])

st.subheader("Cost items")
if rows:
    st.dataframe(pd.DataFrame([{
        "Project": r.project_id, "Code": r.code, "Description": r.description,
        "Assigned package": r.assigned or "(none)", "Score": round(r.score, 2),
        "Band": BAND_LABELS[r.band], "Manual": "manual" if r.manual else "",
        "Top-3 candidates": r.candidates_text,
    } for r in rows]), use_container_width=True, hide_index=True)
else:
    st.info("No cost items in these filters. Widen the band filter.")

st.subheader("Unmatched items")
unmatched = match_view.unmatched_rows(match_view.filter_rows(all_rows, None, scope))
if unmatched:
    st.caption("These items stay in the project's actual cost. Assign them by hand below.")
    st.dataframe(pd.DataFrame([{
        "Project": r.project_id, "Code": r.code, "Description": r.description,
        "Score": round(r.score, 2), "Top-3 candidates": r.candidates_text} for r in unmatched]),
        use_container_width=True, hide_index=True)
else:
    st.success("Nothing unmatched here. The ghosts are satisfied.")

st.subheader("Reassign an item")
st.caption("Items in the Review or Unmatched band that nobody has assigned yet come first. "
           "The three best candidates are listed before the other packages of the same project.")
in_scope = match_view.filter_rows(all_rows, None, scope)
pending_review = match_view.review_rows(in_scope)
eligible = pending_review + [r for r in in_scope if r.band != "high" and r.manual]
if eligible:
    labels = {r.cost_item_id: f"{r.project_id} {r.code} {r.description}"
                              + (" (manual)" if r.manual else "") for r in eligible}
    item_id = st.selectbox("Cost item (Review or Unmatched)", list(labels),
                           format_func=labels.get, key="reassign_item")
    options = match_view.reassign_options(store, item_id)
    code = st.selectbox("Work package of the same project", [c for c, _ in options],
                        format_func=lambda c: f"{c} {dict(options)[c]}", key="reassign_wbs")
    if st.button("Confirm reassignment", key="reassign_confirm"):
        try:
            matching.reassign_match(store, item_id, code)
            st.success("Reassigned. Metrics are recomputed from the stored matches on the next view.")
            st.rerun()
        except matching.ReassignError as exc:
            st.error(str(exc))
else:
    st.info("Everything in view has high confidence. Nothing to reassign.")

st.subheader("Retry matching")
if st.button("Retry matching for this project", key="retry_matching",
             disabled=scope is None):
    outcome = match_view.retry_matching(store, scope)
    if outcome.pending:
        st.warning("Matching is still pending: "
                   + ("the demo cache is missing this project." if outcome.reason == "cache_missing"
                      else "the language model could not load. Try again in a moment."))
    else:
        st.success("Matching refreshed. Manual assignments were kept.")
        st.rerun()
if scope is None:
    st.caption("Pick a project to retry its matching.")
