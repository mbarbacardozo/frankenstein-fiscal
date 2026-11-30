"""Page 3: EVM control, project detail view.
MODULE: 3_Control_EVM
PURPOSE: Project metrics, package table, main variance driver and the
         BAC_original split into matched and Unmatched amounts. Slots for the
         S_Curve, the Change_Order list and the diagnosis are filled by later
         tasks (7.7, 8.5).
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
import hashlib
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402
from app import charts, ui_helpers as ui  # noqa: E402
from app.session import current_store  # noqa: E402
from src import db, detail, diagnosis, llm  # noqa: E402
UPLOAD_PAGE = "pages/1_Carga_de_proyecto.py"
st.set_page_config(page_title="EVM control", page_icon="📊", layout="wide")
store = current_store()
st.title("EVM control")
st.caption("Fiscal Fantasma: this is the autopsy table. Money in, progress out, and a verdict.")
projects = db.list_projects(store)
if not projects:
    st.info("No projects to inspect yet. Load the demo portfolio or upload your WBS and CBS.")
    st.page_link(UPLOAD_PAGE, label="Go to Project upload", icon="📥")
    st.stop()
keys = [p.project_id for p in projects]
wanted = st.session_state.get("selected_project")
index = keys.index(wanted) if wanted in keys else 0
by_key = {p.project_id: p for p in projects}
choice = st.selectbox("Project", keys, index=index,
                      format_func=lambda k: f"{k} · {by_key[k].name}", key="detail_project")
st.session_state["selected_project"] = choice
view = detail.build_project_detail(store, by_key[choice])
m = view.metrics
st.subheader(f"{view.project.name}")
st.markdown(
    f"{ui.state_icon(view.state)} **{ui.state_label(view.state)}** · "
    f"{ui.project_type_label(view.project.type)} · "
    f"Status date {view.project.status_date.isoformat()} · All amounts in USD")
# --- Project metrics ---------------------------------------------------------
def _metric_row(items: list[tuple[str, object, str]]) -> None:
    for col, (label, value, kind) in zip(st.columns(len(items)), items):
        col.metric(label, ui.format_metric(value, kind))  # type: ignore[arg-type]
_metric_row([("BAC (current)", m.bac, "money"), ("PV", m.pv, "money"),
             ("EV", m.ev, "money"), ("AC", m.ac, "money")])
_metric_row([("CV", m.cv, "money"), ("SV", m.sv, "money"),
             ("CPI", m.cpi, "index"), ("SPI", m.spi, "index")])
_metric_row([("EAC", m.eac, "money"), ("ETC", m.etc, "money"),
             ("VAC", m.vac, "money"), ("TCPI", m.tcpi, "index")])
# --- Budget split --------------------------------------------------------------
st.subheader("Budget: matched and Unmatched")
sp = view.split
c1, c2, c3 = st.columns(3)
c1.metric("Matched to a package", ui.format_metric(sp.matched, "money"))
c2.metric("Unmatched", ui.format_metric(sp.unmatched, "money"))
c3.metric("BAC original (WBS total)", ui.format_metric(sp.bac_original, "money"))
if sp.unmatched > 0:
    st.caption("Unmatched cost items still count in the project budget. "
               "Assign them on the Semantic match page.")
if abs(sp.cbs_total - sp.bac_original) > 0.01:
    st.warning(f"The CBS total ({ui.format_metric(sp.cbs_total, 'money')}) differs from the WBS total "
               f"({ui.format_metric(sp.bac_original, 'money')}).")
# --- Packages ------------------------------------------------------------------
st.subheader("Work packages")
if not view.packages:
    st.info("This project has no work packages. Upload its WBS file.")
else:
    st.dataframe(pd.DataFrame([{
        "Code": r.code,
        "Package": r.name,
        "Budget": ui.format_metric(r.budget, "money"),
        "% complete": ui.format_metric(r.percent_complete, "percent"),
        "PV": ui.format_metric(r.pv, "money"),
        "EV": ui.format_metric(r.ev, "money"),
        "AC": ui.format_metric(r.ac, "money"),
        "CPI": ui.format_metric(r.cpi, "index"),
        "SPI": ui.format_metric(r.spi, "index"),
    } for r in view.packages]), use_container_width=True, hide_index=True)
    d = view.driver
    st.markdown(f"**Main variance driver:** {d.code} {d.name} "
                f"(CV {ui.format_metric(d.cv, 'money')}).")
# --- Slots for later tasks ----------------------------------------------------
diagnosis_slot = st.container()        # diagnosis (task 8.5)
s_curve_slot = st.container()          # S_Curve chart and Change_Order list (task 7.7)
# --- Diagnosis (task 8.5) -------------------------------------------------------------
lang = st.session_state.get("lang", "en")
project = view.project
context = diagnosis.context_for_project(store, project)
# One result per project, language and data fingerprint, so reruns never repeat a live call.
fingerprint = hashlib.sha1(json.dumps(context, sort_keys=True, default=str).encode()).hexdigest()[:12]
diag_key = f"diagnosis::{project.project_id}::{lang}::{fingerprint}"
with diagnosis_slot:
    st.subheader("Diagnosis")
    regenerate = st.button("Regenerate", key=f"regen::{project.project_id}",
                           help="Ask the language model for a new diagnosis (uses one live call).")
    previous = st.session_state.get(diag_key)
    if regenerate or previous is None:
        with st.spinner("The Fiscal Fantasma is reading the numbers..."):
            result = diagnosis.generate_diagnosis(
                context, lang, project_key=project.project_id,
                demo_mode=project.is_demo, regenerate=regenerate)
        if regenerate and result.source == "template" and previous is not None:
            st.warning(result.message)            # keep the text already on screen
            result = previous
        else:
            st.session_state[diag_key] = result
    else:
        result = previous
    st.write(result.text)
    if result.source == "cache":
        who = f" ({result.provider} / {result.model_id})" if result.provider and result.model_id else ""
        st.caption(f"Precomputed demo output{who}")
    elif result.source == "llm":
        st.caption(f"Generated live ({result.provider} / {result.model_id}). Every number was "
                   "checked against the computed data.")
    else:
        st.caption("Template diagnosis, built only from the computed values.")
    if result.notice and not regenerate:
        st.warning(result.message)
    st.caption(f"Live calls left in this session: {llm.calls_remaining()}")
# --- S_Curve and Change_Orders (task 7.7) ------------------------------------------
data = detail.build_series_data(store, view.project)
with s_curve_slot:
    st.subheader("S-curve")
    if data.weekly:
        steps = charts.bac_step_points(data.bac_original, data.change_order_inputs,
                                       data.weekly[0].date, max(data.weekly[-1].date,
                                                                view.project.status_date))
    else:
        steps = []
    curve = charts.build_s_curve_figure(data.weekly, view.project.status_date, steps, data.pv_daily)
    if curve.figure is not None:
        st.plotly_chart(curve.figure, use_container_width=True)
    else:
        st.info(charts.MESSAGES[curve.message_key])
    st.subheader("Change orders")
    table = charts.change_order_table(data.orders, data.bac_original, view.project.status_date)
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("BAC original", ui.format_metric(table.bac_original, "money"))
    k2.metric("BAC current", ui.format_metric(table.bac_current, "money"))
    k3.metric("Approved total", ui.format_metric(table.approved_total, "money"))
    k4.metric("Pending total", ui.format_metric(table.pending_total, "money"))
    if table.rows:
        st.dataframe(pd.DataFrame([{
            "co_id": r["co_id"], "wbs_code": r["wbs_code"], "description": r["description"],
            "amount_usd": r["amount_usd"], "status": r["status"], "date": r["date"],
            "flag": r["flag"],
        } for r in table.rows]), use_container_width=True, hide_index=True)
        st.caption("Amounts in USD. Approved orders dated after the status date are not yet in effect; "
                   "pending orders are not counted.")
    else:
        st.caption("This project has no change orders, so BAC current equals BAC original.")
