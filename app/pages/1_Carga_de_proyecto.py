"""Page 1: project upload and demo load.

MODULE: 1_Carga_de_proyecto
PURPOSE: Upload WBS and CBS files (or load the demo portfolio), validate them,
         run the semantic matching and show the count per Confidence_Band.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import streamlit as st  # noqa: E402

from app.session import clear_session_expired, current_store, session_expired  # noqa: E402
from src import demo, samples, upload  # noqa: E402

st.set_page_config(page_title="Project upload", page_icon="📥", layout="wide")
store = current_store()

st.title("Project upload")
st.caption("Fiscal Fantasma: bring me your schedule and your budget, or load the demo and I will show you around.")

if session_expired():
    st.warning("Your session expired and the ghosts swept the data away. "
               "Load the demo portfolio or upload your files again.")

# --- Demo portfolio -------------------------------------------------------
st.subheader("Demo portfolio")
if st.button("Load demo portfolio", type="primary", key="load_demo"):
    result = demo.load_demo_portfolio(store)
    if result.ok:
        clear_session_expired()
        st.success(f"{result.projects_loaded} synthetic projects loaded. "
                   "Open the Dashboard to see who is alive.")
        for w in result.warnings:
            st.warning(w)
    else:
        st.error(result.error)

# --- Own files --------------------------------------------------------------
st.subheader("Your own files")
st.info("All amounts in USD.")
with st.expander("File schema"):
    st.markdown(
        "**WBS** (CSV or .xlsx): `project_id`, `wbs_code`, `wbs_name`, `budget`, "
        "`planned_start`, `planned_finish`, `percent_complete`. Optional: `scope_description`. "
        "Dates as `YYYY-MM-DD`.\n\n"
        "**CBS** (unit-price bill of quantities): `project_id`, `code` (`1.`, `1.1`, `1.1.1`), "
        "`description`, `unit`, `quantity`, `unit_price`, `total`. Chapters leave `unit`, "
        "`quantity` and `unit_price` empty."
    )

with st.expander("Change orders and weekly snapshots (optional)"):
    st.markdown(
        "**Change orders**: `project_id`, `wbs_code`, `co_id`, `description`, `amount_usd`, "
        "`status` (`approved` or `pending`), `date`. A negative `amount_usd` is a deductive order.\n\n"
        "**Weekly snapshots**: `project_id`, `wbs_code`, `snapshot_date`, `actual_percent` (0 to 100), "
        "`actual_cost_usd` (cumulative). The latest percent must equal the package `percent_complete`. "
        "Stored snapshots are never overwritten."
    )

st.markdown("**Want to try an upload first?** Download the synthetic sample files, "
            "then upload them below (WBS first, then CBS).")
dl1, dl2 = st.columns(2)
dl1.download_button("Download sample WBS file", data=samples.sample_wbs_csv(),
                    file_name=samples.SAMPLE_WBS_FILENAME, mime="text/csv", key="dl_sample_wbs")
dl2.download_button("Download sample CBS file", data=samples.sample_cbs_csv(),
                    file_name=samples.SAMPLE_CBS_FILENAME, mime="text/csv", key="dl_sample_cbs")
wbs_file = st.file_uploader("WBS file", type=["csv", "xlsx"], key="wbs_file")
cbs_file = st.file_uploader("CBS file", type=["csv", "xlsx"], key="cbs_file")
co_file = st.file_uploader("Change orders file (optional)", type=["csv", "xlsx"], key="co_file")
snap_file = st.file_uploader("Weekly snapshots file (optional)", type=["csv", "xlsx"], key="snap_file")


def _show_errors(label: str, res: upload.UploadResult) -> None:
    st.error(f"The {label} file was not stored. Fix these problems and upload it again:")
    for e in res.errors:
        st.write(f"- {e}")


if st.button("Validate and store", key="store_files"):
    if not any((wbs_file, cbs_file, co_file, snap_file)):
        st.info("Nothing to store yet. Pick a WBS file, a CBS file, or both.")
    stored_for_matching: list[str] = []
    failed = False
    if wbs_file is not None:
        res = upload.ingest_wbs(store, wbs_file, wbs_file.name)
        if res.ok:
            clear_session_expired()
            st.success(f"WBS stored: {res.rows} packages in {len(res.projects)} project(s).")
            for w in res.warnings:
                st.warning(w)
        else:
            failed = True
            _show_errors("WBS", res)
    if cbs_file is not None and not failed:
        res = upload.ingest_cbs(store, cbs_file, cbs_file.name)
        if res.ok:
            st.success(f"CBS stored: {res.rows} rows in {len(res.projects)} project(s).")
            for w in res.warnings:
                st.warning(w)
            stored_for_matching = res.projects
        else:
            _show_errors("CBS", res)
    if co_file is not None and not failed:
        res = upload.ingest_change_orders(store, co_file, co_file.name)
        if res.ok:
            st.success(f"Change orders stored: {res.rows} in {len(res.projects)} project(s).")
        else:
            _show_errors("change orders", res)
    if snap_file is not None and not failed:
        res = upload.ingest_snapshots(store, snap_file, snap_file.name)
        if res.ok:
            st.success(f"Weekly snapshots stored: {res.rows} in {len(res.projects)} project(s).")
        else:
            _show_errors("weekly snapshots", res)

    if stored_for_matching:
        bar = st.progress(0.0, text="Matching cost items to work packages...")
        run = upload.match_projects(
            store, stored_for_matching,
            lambda frac, key: bar.progress(frac, text=f"Matching project {key}..." if key else "Done."),
        )
        bar.empty()
        if run.pending:
            st.warning("The language model could not load, so matching is pending. "
                       "Your data is safe. Retry matching from the Semantic match page.")
        else:
            c1, c2, c3 = st.columns(3)
            c1.metric("High confidence", run.band_counts["high"])
            c2.metric("Review", run.band_counts["review"])
            c3.metric("Unmatched", run.band_counts["unmatched"])

for pid in upload.projects_without_packages(store):
    st.warning(f"Project {pid} has no work packages, so every cost item is unmatched. "
               "Upload its WBS file.")
