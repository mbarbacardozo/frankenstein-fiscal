"""Home: portfolio dashboard.

MODULE: Home
PURPOSE: KPI cards per Project_State, a severity-ordered project list and the
         entry to the project detail view. Metrics are recomputed from the
         session store on every render.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from app import ui_helpers as ui  # noqa: E402
from app.session import clear_session_expired, current_store, session_expired  # noqa: E402
from src import demo, portfolio  # noqa: E402

PAGES = Path(__file__).resolve().parent / "pages"
UPLOAD_PAGE = "pages/1_Carga_de_proyecto.py"
DETAIL_PAGE = "pages/3_Control_EVM.py"

st.set_page_config(page_title="Frankenstein Fiscal", page_icon="🧟", layout="wide")
store = current_store()

st.title("Frankenstein Fiscal")
st.caption("Fiscal Fantasma: here is who is alive, who is a zombie and who is flatlining.")

if session_expired():
    st.warning("Your session expired and the ghosts swept the data away. "
               "Load the demo portfolio or upload your files again.")

rows = portfolio.portfolio_rows(store)  # recomputed on every render

if ui.show_load_demo_button(len(rows)):
    if st.button("Load demo portfolio", type="primary", key="home_load_demo",
                 use_container_width=True):
        result = demo.load_demo_portfolio(store)
        if result.ok:
            clear_session_expired()
            st.rerun()
        else:
            st.error(result.error)
if not rows:
    st.info("The crypt is empty. Load the demo portfolio or upload your own WBS and CBS "
            "to wake up some projects.")
    st.page_link(UPLOAD_PAGE, label="Go to Project upload", icon="📥")
    st.stop()

counts = portfolio.state_counts(rows)
status_dates = sorted({r.status_date for r in rows})
st.markdown(f"**Status date:** {status_dates[-1].isoformat()}"
            + (" (projects have different status dates)" if len(status_dates) > 1 else ""))

cols = st.columns(3)
for col, state in zip(cols, ("alive", "zombie", "flatline")):
    with col:
        st.markdown(
            f"<div style='border-left:6px solid {ui.state_color(state)};padding:8px 14px;"
            f"background:rgba(255,255,255,0.04);border-radius:6px'>"
            f"<div style='font-size:0.9rem;opacity:0.8'>{ui.state_icon(state)} "
            f"{ui.state_label(state)}</div>"
            f"<div style='font-size:2.2rem;font-weight:700'>{counts[state]}</div></div>",
            unsafe_allow_html=True)
if counts["undetermined"]:
    st.caption(f"{counts['undetermined']} project(s) are undetermined: not enough data for CPI or SPI.")

st.subheader("Projects")
ordered = ui.sort_by_severity(rows)
table = pd.DataFrame([{
    "Project": r.project_id,
    "Name": r.name,
    "Type": ui.project_type_label(r.type),
    "State": f"{ui.state_icon(r.state)} {ui.state_label(r.state)}",
    "CPI": ui.format_metric(r.cpi, "index"),
    "SPI": ui.format_metric(r.spi, "index"),
    "EAC": ui.format_metric(r.eac, "money"),
    "BAC": ui.format_metric(r.bac, "money"),
} for r in ordered])

event = st.dataframe(table, use_container_width=True, hide_index=True,
                     on_select="rerun", selection_mode="single-row", key="project_table")
selected = event.selection.rows if event is not None else []
if selected:
    chosen = ordered[selected[0]]
    st.session_state["selected_project"] = chosen.project_id
    if (PAGES / "3_Control_EVM.py").is_file():
        st.switch_page(DETAIL_PAGE)
    else:
        st.info(f"Selected {chosen.project_id}. The detail view is not built yet.")
else:
    st.caption("Select a row to open the project detail view.")
