"""Page 0: portfolio dashboard.
MODULE: 0_Dashboard
PURPOSE: The Dashboard: KPI counts per Project_State, a severity-ordered project
         table and the entry to the project detail view. Metrics are recomputed
         from the session store on every render.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.1
"""
import html
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402
from app import chrome, ui_helpers as ui  # noqa: E402
from app.session import clear_session_expired, current_store, session_expired  # noqa: E402
from src import alerts, demo, portfolio  # noqa: E402
from src.i18n import t  # noqa: E402
UPLOAD_PAGE = "pages/1_Project_Upload.py"
DETAIL_PAGE = "pages/3_EVM_Control.py"
lang = chrome.page_setup("dashboard")
store = current_store()
def _page() -> None:
    chrome.profile_gate(lang)          # first visit: pick a name and role, or skip as Guest
    if session_expired():
        st.warning(t("session.expired", lang))
    rows = portfolio.portfolio_rows(store)  # recomputed on every render
    if ui.show_load_demo_button(len(rows)):
        if st.button(t("common.load_demo", lang), type="primary", key="home_load_demo",
                     width="stretch"):
            result = demo.load_demo_portfolio(store)
            if result.ok:
                clear_session_expired()
                st.rerun()
            else:
                st.error(result.error)
    if not rows:
        chrome.empty_state(t("hm.empty", lang), lang, link_path=UPLOAD_PAGE)
        chrome.stop_page(lang)
    chrome.demo_label_if(rows, lang)
    chrome.kpi_bar(rows, lang)
    status_dates = sorted({r.status_date for r in rows})
    st.markdown(t("hm.status_date", lang, date=status_dates[-1].isoformat())
                + (t("hm.status_mixed", lang) if len(status_dates) > 1 else ""))
    groups = ui.board_columns(rows)
    # Portfolio_Board: one column per state, one card per project (Req 10.1-10.4).
    for col, state in zip(st.columns(3, gap="medium"), ui.BOARD_STATES):
        with col:
            st.markdown(
                f"<div class='ff-col-head' style='border-top:4px solid {ui.state_color(state)}' "
                f"title='{html.escape(ui.state_help(state, lang), quote=True)}'>"
                f"<span class='ff-col-title'>{ui.state_icon(state)} {ui.state_label(state, lang)}</span>"
                f"<span class='ff-col-count'>{len(groups[state])}</span></div>",
                unsafe_allow_html=True)
            for row in groups[state]:
                chrome.project_card(row, lang, DETAIL_PAGE)
            if not groups[state]:
                st.caption(t("board.empty_col", lang))
    if groups["undetermined"]:
        st.subheader(f"{ui.state_icon('undetermined')} {t('board.undetermined', lang)}")
        st.caption(t("board.undetermined_help", lang))
        undetermined = groups["undetermined"]
        for start in range(0, len(undetermined), 3):
            for col, row in zip(st.columns(3, gap="medium"), undetermined[start:start + 3]):
                with col:
                    chrome.project_card(row, lang, DETAIL_PAGE)
    st.subheader(t("hm.table_header", lang))
    ordered = ui.sort_by_severity(rows)
    table = pd.DataFrame([{
        t("hm.col_project", lang): r.project_id,
        t("hm.col_name", lang): r.name,
        t("hm.col_type", lang): ui.project_type_label(r.type, lang),
        t("hm.col_state", lang): f"{ui.state_icon(r.state)} {ui.state_label(r.state, lang)}",
        t("alert.col_alert", lang): f"{ui.alert_icon(r.alert.level)} {alerts.level_label(r.alert.level, lang)}",
        "CPI": ui.format_metric(r.cpi, "index"),
        "SPI": ui.format_metric(r.spi, "index"),
        "EAC": ui.format_metric(r.eac, "money"),
        "BAC": ui.format_metric(r.bac, "money"),
    } for r in ordered])
    column_help = {t("hm.col_state", lang): ui.metric_help("state_column", lang),
                   t("alert.col_alert", lang): t("alert.help_level", lang),
                   "CPI": ui.metric_help("cpi", lang), "SPI": ui.metric_help("spi", lang),
                   "EAC": ui.metric_help("eac", lang), "BAC": ui.metric_help("bac", lang)}
    event = st.dataframe(table, width="stretch", hide_index=True,
                         column_config={**{t("hm.col_name", lang): st.column_config.TextColumn(width="large"),
                                           t("hm.col_type", lang): st.column_config.TextColumn(width="medium")},
                                        **{k: st.column_config.TextColumn(help=v, width="medium")
                                           for k, v in column_help.items()}},
                         on_select="rerun", selection_mode="single-row", key="project_table")
    selected = event.selection.rows if event is not None else []
    if selected:
        st.session_state["selected_project"] = ordered[selected[0]].project_id
        st.switch_page(DETAIL_PAGE)
    else:
        st.caption(t("hm.select_hint", lang))
    chrome.alert_summary(rows, lang)       # after the table: the table stays the first data frame of the page
with chrome.page_guard(lang):
    _page()
