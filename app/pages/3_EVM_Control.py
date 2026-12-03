"""Page 3: EVM control, project detail view.
MODULE: 3_EVM_Control
PURPOSE: Project metrics, package table, main variance driver, BAC_original
         split into matched and Unmatched amounts, diagnosis, S_Curve and the
         Change_Order list. Every visible string comes from the i18n_Dictionary.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.1
"""
import hashlib
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import streamlit as st  # noqa: E402
from app import charts, chrome, ui_helpers as ui  # noqa: E402
from app.session import current_store  # noqa: E402
from src import alerts, db, detail, diagnosis, evm, llm, portfolio  # noqa: E402
from src.i18n import t  # noqa: E402
UPLOAD_PAGE = "pages/1_Project_Upload.py"
lang = chrome.page_setup("evm_control")
store = current_store()

def _page() -> None:
    projects = db.list_projects(store)
    if not projects:
        chrome.empty_state(t("ev.no_projects", lang), lang, link_path=UPLOAD_PAGE)
        chrome.stop_page(lang)
    chrome.demo_label_if(projects, lang)
    chrome.kpi_bar(portfolio.portfolio_rows(store), lang)
    keys = [p.project_id for p in projects]
    wanted = st.session_state.get("selected_project")
    index = keys.index(wanted) if wanted in keys else 0
    by_key = {p.project_id: p for p in projects}
    choice = st.selectbox(t("common.project", lang), keys, index=index,
                          format_func=lambda k: f"{k} · {by_key[k].name}", key="detail_project")
    st.session_state["selected_project"] = choice
    view = detail.build_project_detail(store, by_key[choice])
    m = view.metrics
    st.subheader(f"{view.project.name}")
    st.markdown(
        f"{ui.state_icon(view.state)} **{ui.state_label(view.state, lang)}** · "
        f"{ui.project_type_label(view.project.type, lang)} · "
        f"{t('ev.status_line', lang, date=view.project.status_date.isoformat())} · "
        f"{t('common.usd_note', lang)}", help=ui.state_help(view.state, lang))

    chrome.alert_panel(alerts.alert_for_metrics(m), m, lang)
    # --- Project metrics ---------------------------------------------------------
    def _metric_row(items: list[tuple[str, object, str, str]]) -> None:
        for col, (label, value, kind, help_key) in zip(st.columns(len(items)), items):
            compact = "money_compact" if kind == "money" else kind
            full = ui.format_metric(value, kind) if kind == "money" else None  # type: ignore[arg-type]
            col.metric(label, ui.format_metric(value, compact),  # type: ignore[arg-type]
                       help=ui.metric_help(help_key, lang, full))

    _metric_row([(t("ev.bac_current", lang), m.bac, "money", "bac"), ("PV", m.pv, "money", "pv"),
                 ("EV", m.ev, "money", "ev"), ("AC", m.ac, "money", "ac")])
    _metric_row([("CV", m.cv, "money", "cv"), ("SV", m.sv, "money", "sv"),
                 ("CPI", m.cpi, "index", "cpi"), ("SPI", m.spi, "index", "spi")])
    row3 = [("EAC", m.eac, "money", "eac"), ("ETC", m.etc, "money", "etc"), ("VAC", m.vac, "money", "vac")]
    if evm.within_bac_achievable(m.bac, m.ac):
        _metric_row(row3 + [("TCPI", m.tcpi, "index", "tcpi")])
    else:   # AC >= BAC: the BAC-based TCPI is meaningless; show the EAC-based one
        _metric_row(row3)
        tc1, tc2, _tc3, _tc4 = st.columns(4)
        tc1.metric("TCPI", t("ev.tcpi_not_achievable", lang), help=ui.metric_help("tcpi_not_achievable", lang))
        tc2.metric(t("ev.tcpi_eac_label", lang), ui.format_metric(m.tcpi_eac, "index"),
                   help=ui.metric_help("tcpi_eac", lang))
    # --- Budget split --------------------------------------------------------------
    st.subheader(t("ev.split_header", lang))
    sp = view.split
    c1, c2, c3 = st.columns(3)
    c1.metric(t("ev.matched", lang), ui.format_metric(sp.matched, "money_compact"), help=ui.metric_help("matched", lang, ui.format_metric(sp.matched, "money")))
    c2.metric(t("ev.unmatched", lang), ui.format_metric(sp.unmatched, "money_compact"), help=ui.metric_help("unmatched", lang, ui.format_metric(sp.unmatched, "money")))
    c3.metric(t("ev.bac_original", lang), ui.format_metric(sp.bac_original, "money_compact"), help=ui.metric_help("bac_original", lang, ui.format_metric(sp.bac_original, "money")))
    if sp.unmatched > 0:
        st.caption(t("ev.unmatched_note", lang))
    if abs(sp.cbs_total - sp.bac_original) > 0.01:
        st.warning(t("ev.cbs_differs", lang, cbs=ui.format_metric(sp.cbs_total, "money"),
                     wbs=ui.format_metric(sp.bac_original, "money")))

    # --- Packages ------------------------------------------------------------------
    st.subheader(t("ev.packages_header", lang))
    if not view.packages:
        st.info(t("ev.no_packages", lang))
    else:
        chrome.wide_table([{
            t("ev.col_code", lang): r.code,
            t("ev.col_package", lang): r.name,
            t("ev.col_budget", lang): ui.format_metric(r.budget, "money"),
            t("ev.col_percent", lang): ui.format_metric(r.percent_complete, "percent"),
            "PV": ui.format_metric(r.pv, "money"),
            "EV": ui.format_metric(r.ev, "money"),
            "AC": ui.format_metric(r.ac, "money"),
            "CPI": ui.format_metric(r.cpi, "index"),
            "SPI": ui.format_metric(r.spi, "index"),
        } for r in view.packages], wrap=[t("ev.col_package", lang)])
        d = view.driver
        st.markdown(t("ev.driver", lang, code=d.code, name=d.name,
                      cv=ui.format_metric(d.cv, "money")))

    # --- Slots: the diagnosis comes before the S-curve --------------------------------
    diagnosis_slot = st.container()
    s_curve_slot = st.container()

    # --- Diagnosis ----------------------------------------------------------------------
    project = view.project
    context = diagnosis.context_for_project(store, project)
    # One result per project, language and data fingerprint, so reruns never repeat a live call.
    fingerprint = hashlib.sha1(json.dumps(context, sort_keys=True, default=str).encode()).hexdigest()[:12]
    diag_key = f"diagnosis::{project.project_id}::{lang}::{fingerprint}"
    with diagnosis_slot:
        st.subheader(t("ev.diag_header", lang))
        regenerate = st.button(t("ev.regenerate", lang), key=f"regen::{project.project_id}",
                               help=t("ev.regenerate_help", lang))
        previous = st.session_state.get(diag_key)
        if regenerate or previous is None:
            with st.spinner(t("ev.spinner", lang)):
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
        photo = context["percent"]
        if context.get("photo_discrepancy") and "photo_visible" in photo:
            st.caption(t("ev.photo_evidence", lang, code=(context.get("photo") or {}).get("code", ""),
                         reported=ui.format_metric(photo["photo_reported"], "percent"),
                         visible=ui.format_metric(photo["photo_visible"], "percent")))
        if result.source == "cache":
            who = f" ({result.provider} / {result.model_id})" if result.provider and result.model_id else ""
            st.caption(t("ev.diag_cached", lang, who=who))
        elif result.source == "llm":
            st.caption(t("ev.diag_live", lang, provider=result.provider, model=result.model_id))
        else:
            st.caption(t("ev.diag_template", lang))
        if result.notice and not regenerate:
            st.warning(result.message)
        st.caption(t("ev.calls_left", lang, n=llm.calls_remaining()))

    # --- S_Curve and Change_Orders ------------------------------------------------------
    data = detail.build_series_data(store, view.project)
    with s_curve_slot:
        st.subheader(t("chart.header", lang))
        chrome.progress_chart(data, view.project.status_date, lang, key="evm_progress")
        st.subheader(t("ev.co_header", lang))
        table = charts.change_order_table(data.orders, data.bac_original, view.project.status_date)
        k1, k2, k3, k4 = st.columns(4)
        k1.metric(t("ev.co_bac_original", lang), ui.format_metric(table.bac_original, "money_compact"), help=ui.metric_help("bac_original", lang, ui.format_metric(table.bac_original, "money")))
        k2.metric(t("ev.co_bac_current", lang), ui.format_metric(table.bac_current, "money_compact"), help=ui.metric_help("bac", lang, ui.format_metric(table.bac_current, "money")))
        k3.metric(t("ev.co_approved", lang), ui.format_metric(table.approved_total, "money_compact"), help=ui.metric_help("approved", lang, ui.format_metric(table.approved_total, "money")))
        k4.metric(t("ev.co_pending", lang), ui.format_metric(table.pending_total, "money_compact"), help=ui.metric_help("pending", lang, ui.format_metric(table.pending_total, "money")))
        if table.rows:
            flag_keys = {charts.FLAG_IN_EFFECT: "flag.in_effect", charts.FLAG_NOT_YET: "flag.not_yet",
                         charts.FLAG_NOT_COUNTED: "flag.not_counted"}
            chrome.wide_table([{
                "co_id": r["co_id"], "wbs_code": r["wbs_code"], "description": r["description"],
                "amount_usd": ui.format_metric(r["amount_usd"], "money"), "status": r["status"], "date": r["date"],
                "flag": t(flag_keys[r["flag"]], lang) if lang != "en" else r["flag"],
            } for r in table.rows], wrap=["description"])
            st.caption(t("ev.co_note", lang))
        else:
            st.caption(t("ev.co_none", lang))
with chrome.page_guard(lang):
    _page()
