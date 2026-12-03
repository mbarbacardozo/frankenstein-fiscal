"""Page 9: Deviation Board.
MODULE: 9_Deviation_Board
PURPOSE: Every detected deviation is a ticket. The agent "Fiscal Fantasma" gathers the evidence and proposes one
         action; a person approves or rejects it. Tickets, rules and texts come from src/deviation_board.py and
         src/board_data.py; this page only draws them and keeps the board in the session state.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
import html
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import streamlit as st  # noqa: E402

from app import chrome, ui_helpers as ui  # noqa: E402
from app.session import current_store, session_expired  # noqa: E402
from app.theme import PALETTE  # noqa: E402
from src import board_data, db, deviation_board as dvb, export, judges, llm, ux  # noqa: E402
from src.i18n import t  # noqa: E402

lang = chrome.page_setup("deviation_board")
store = current_store()
BOARD_KEY = "deviation_board"
COLUMNS = ("detected", "in_analysis", "ready")
LLM_MAX_TOKENS = 300


# --- Board state (session only) ------------------------------------------------------------------------------
def _board() -> dict:
    """The board of this session; created (or regenerated) when the portfolio was loaded again."""
    load_id = (store.session_id, board_data.portfolio_load_id(store))
    board = st.session_state.get(BOARD_KEY)
    if board is None or board["load_id"] != load_id:
        tickets = dvb.detect_tickets(board_data.build_inputs(store))
        board = {"load_id": load_id, "states": {tk.ticket_id: dvb.TicketState(tk) for tk in tickets},
                 "log": []}
        st.session_state[BOARD_KEY] = board
    return board


def _llm_closure():
    """Live text only with credentials and calls left in this session; otherwise None (cache, then template)."""
    if not (llm.has_credentials() and llm.calls_remaining() > 0):
        return None

    def _call(prompt: str) -> dvb.LlmText:
        text = llm.generate_text(prompt, lang, max_tokens=LLM_MAX_TOKENS)
        info = llm.last_call_info()
        return dvb.LlmText(text, info.provider if info else "", info.model_id if info else "")
    return _call


def _run_agent(board: dict, ticket_id: str, inputs: dvb.BoardInputs) -> None:
    state = dvb.apply_event(board["states"][ticket_id], "start", actor="agent")
    board["states"][ticket_id] = state                    # In analysis is kept even if the next step is interrupted
    state = dvb.analyse(state, inputs, lang, cache=board_data.explanation_cache(), llm_text=_llm_closure())
    board["states"][ticket_id] = dvb.apply_event(state, "finish", actor="agent")


def _refresh_text(board: dict, ticket_id: str, *, force_live: bool) -> None:
    state = board["states"][ticket_id]
    board["states"][ticket_id] = dvb.analyse(
        state, board_data.build_inputs(store), lang, cache=board_data.explanation_cache(),
        llm_text=_llm_closure(), force_live=force_live)


def _move(board: dict, ticket_id: str, event: str, actor: str = "human") -> None:
    state = board["states"][ticket_id]
    needs_inputs = event == "forward" and state.status == "in_analysis" and state.analysis is None
    try:
        board["states"][ticket_id] = dvb.apply_event(
            state, event, actor=actor, inputs=board_data.build_inputs(store) if needs_inputs else None, lang=lang)
    except dvb.InvalidTransition:
        st.warning(t("board.invalid_move", lang))


def _decide(board: dict, ticket_id: str, decision: str, comment: str) -> None:
    decider = export.generated_by(chrome.current_profile())
    try:
        new, record = dvb.decide(board["states"][ticket_id], decision, decider=decider,
                                 at=datetime.now(timezone.utc), comment=comment)
    except dvb.InvalidTransition:
        st.warning(t("board.invalid_move", lang))
        return
    board["states"][ticket_id] = new
    board["log"].append(record)


# --- Labels --------------------------------------------------------------------------------------------------
def _sev_color(severity: str) -> str:
    return PALETTE["accent"] if severity == "match" else ui.alert_color(severity)


def _sev_label(severity: str) -> str:
    return t("board.sev_match", lang) if severity == "match" else t(f"alert.level_{severity}", lang)


def _badge(severity: str) -> str:
    color = _sev_color(severity)
    return (f"<span style='border:1px solid {color};color:{color};border-radius:10px;padding:0 8px;"
            f"font-size:0.75rem'>{_sev_label(severity)}</span>")


def _source_label(source: str) -> str:
    kind = dvb.source_kind(source)
    label = t({"cache": "board.src_cache", "ai": "board.src_live"}.get(kind, "board.src_template"), lang)
    model = dvb.source_model(source)
    return f"{label} · {model}" if model else label


def _title(ticket: dvb.Ticket) -> str:
    return dvb.build_title(ticket, lang)


def _assignee_label(assignee: str) -> str:
    return t("board.assignee_human" if assignee == "human" else "board.assignee_agent", lang)


# --- Cards ---------------------------------------------------------------------------------------------------
def _card(board: dict, state: dvb.TicketState, scope: str) -> None:
    """One ticket card. Buttons are stacked at full width, so a label is never cut, in English or Spanish."""
    tid = state.ticket.ticket_id
    key = f"{scope}_{tid}"
    with st.container(border=True):
        st.markdown(f"{_badge(state.ticket.severity)}<div class='ff-ticket-title'>{html.escape(_title(state.ticket))}</div>",
                    unsafe_allow_html=True)
        action = f" · {t(f'board.action.{state.analysis.action}', lang)}" if state.analysis else ""
        st.caption(f"{_assignee_label(state.assignee)}{action}")
        if st.button(t("board.btn_details", lang), key=f"details_{key}", width="stretch"):
            _open_details(tid)
        if state.status not in COLUMNS:
            return
        human = state.assignee == "human"
        if not human and state.status in ("detected", "in_analysis"):
            if st.button(t("board.btn_run", lang), key=f"run_{key}", type="primary", width="stretch"):
                with st.spinner(t("board.analysing", lang)):
                    _run_agent(board, tid, board_data.build_inputs(store))
                st.rerun()
        if human and state.status in ("detected", "in_analysis"):
            if st.button(t("board.btn_forward", lang), key=f"fwd_{key}", width="stretch"):
                _move(board, tid, "forward")
                st.rerun()
        if human:
            if st.button(t("board.btn_hand", lang), key=f"hand_{key}", width="stretch"):
                _move(board, tid, "assign_agent")
                st.rerun()
            if state.status in ("in_analysis", "ready") and st.button(
                    t("board.btn_back", lang), key=f"back_{key}", width="stretch"):
                _move(board, tid, "back")
                st.rerun()
        elif st.button(t("board.btn_take", lang), key=f"take_{key}", width="stretch"):
            _move(board, tid, "assign_human")
            st.rerun()
def _column(board: dict, items: list, scope: str) -> None:
    """The cards of one column: most severe first, at most 8 until "Show more" is pressed."""
    more_key = f"board_more_{scope}"
    shown, hidden = ux.split_visible(items, st.session_state.get(more_key, 0))
    for s in shown:
        _card(board, s, scope)
    if hidden:
        st.caption(t("board.showing", lang, shown=len(shown), total=len(items)))
        if st.button(t("board.btn_more", lang, n=hidden), key=f"more_{scope}", width="stretch"):
            st.session_state[more_key] = st.session_state.get(more_key, 0) + 1
            st.rerun()
def _by_severity(states) -> list:
    return sorted(states, key=lambda s: ux.board_sort_key(s.ticket.severity, s.ticket.ticket_id, dvb.SEVERITIES))
# --- Detail panel --------------------------------------------------------------------------------------------
def _metric_cards(items: list[tuple[str, object, str]]) -> None:
    for col, (label, value, kind) in zip(st.columns(len(items)), items):
        col.metric(label, ui.format_metric(value, kind))      # type: ignore[arg-type]


def _evidence(state: dvb.TicketState) -> None:
    ticket = state.ticket
    analysis = state.analysis
    ev = analysis.evidence if analysis else None
    st.markdown(f"**{t('board.evidence', lang)}**")
    if ticket.kind == "match":
        n_u = int(ev.n_unmatched if ev else ticket.metric("unmatched") or 0)
        n_r = int(ev.n_review if ev else ticket.metric("review") or 0)
        total = ev.total_usd if ev else (ticket.metric("total_usd") or 0.0)
        _metric_cards([(t("band.unmatched", lang), n_u, "number"), (t("band.review", lang), n_r, "number"),
                       (t("board.ev_total", lang), total, "money_compact")])
        if ev and ev.top_items:
            st.caption(t("board.ev_top_items", lang))
            chrome.wide_table([{
                t("mt.col_code", lang): i.code, t("mt.col_description", lang): i.description,
                t("board.ev_amount", lang): ui.format_metric(i.amount, "money"),
                t("mt.col_score", lang): f"{i.score:.2f}", t("mt.col_band", lang): t(f"band.{i.band}", lang)}
                for i in ev.top_items], wrap=[t("mt.col_description", lang)])
        if st.button(t("board.btn_open_match", lang), key=f"open_match_{ticket.ticket_id}"):
            st.session_state["match_focus_project"] = ticket.project_id
            st.switch_page(chrome.PAGE_PATHS["semantic_match"])
        return
    p = ev.package if ev and ev.package else None
    m = dict(ticket.metrics)
    _metric_cards([("BAC", p.bac if p else m.get("bac"), "money_compact"),
                   ("PV", p.pv if p else m.get("pv"), "money_compact"),
                   ("EV", p.ev if p else m.get("ev"), "money_compact"),
                   ("AC", p.ac if p else m.get("ac"), "money_compact")])
    _metric_cards([("CPI", p.cpi if p else m.get("cpi"), "index"), ("SPI", p.spi if p else m.get("spi"), "index"),
                   ("EAC", p.eac if p else m.get("eac"), "money_compact"),
                   (t("board.ev_gap", lang), ev.gap if ev else m.get("gap"), "number")])
    if ev is not None:
        if ev.ahead:
            st.caption(t("board.ev_ahead_note", lang))
        if p is not None and (p.approved_count or p.pending_count):
            st.caption(t("board.ev_change_orders", lang, approved=ui.format_metric(p.approved_total, "money"),
                         na=p.approved_count, pending=ui.format_metric(p.pending_total, "money"), np=p.pending_count))
        if p is not None and p.items_assigned:
            st.caption(t("board.ev_match_conf", lang, n=p.items_assigned, weak=p.items_weak,
                         low=ui.format_metric(p.min_score, "index")))
        if ev.photo is not None:
            st.markdown(f"**{t('board.ev_photo', lang)}** "
                        f"{'🚩 ' + t('board.ev_flagged', lang) if ev.photo.flagged else t('board.ev_not_flagged', lang)}")
            _metric_cards([(t("board.ev_reported", lang), ev.photo.reported, "percent"),
                           (t("board.ev_ai_estimate", lang), ev.photo.visible, "percent"),
                           (t("board.ev_photo_gap", lang), ev.photo.reported - ev.photo.visible, "percent")])


def _decision_form(board: dict, state: dvb.TicketState) -> None:
    tid = state.ticket.ticket_id
    comment = st.text_input(t("board.comment", lang), key=f"comment_{tid}", placeholder=t("board.comment_hint", lang))
    ok, no = st.columns(2)
    if ok.button(t("board.btn_approve", lang), key=f"approve_{tid}", type="primary", width="stretch"):
        _decide(board, tid, "approved", comment)
        st.rerun()
    if no.button(t("board.btn_reject", lang), key=f"reject_{tid}", width="stretch"):
        _decide(board, tid, "rejected", comment)
        st.rerun()


def _detail(board: dict, state: dvb.TicketState) -> None:
    """Body of the details dialog: evidence, proposed action, rationale, text source and the decision buttons."""
    ticket = state.ticket
    tid = ticket.ticket_id
    st.markdown(f"{_badge(ticket.severity)} · {t(f'board.col_{state.status}', lang) if state.status in COLUMNS else t(f'board.{state.status}', lang)}"
                f" · {_assignee_label(state.assignee)}", unsafe_allow_html=True)
    _evidence(state)
    analysis = state.analysis
    if analysis is None:
        st.info(t("board.no_analysis", lang))
    else:
        st.markdown(f"**{t('board.proposed', lang)}:** {t(f'board.action.{analysis.action}', lang)}")
        st.write(t(f"board.rationale.{analysis.action}", lang))
        if analysis.lang == lang:
            st.markdown(f"**{t('board.explanation', lang)}**")
            st.write(analysis.text)
            st.caption(f"{t('board.source', lang)}: {_source_label(analysis.text_source)}")
        else:
            st.info(t("board.lang_hint", lang))
        if state.assignee == "agent":
            if analysis.lang != lang and st.button(t("board.btn_refresh", lang), key=f"refresh_{tid}", width="stretch"):
                _refresh_text(board, tid, force_live=False)
                st.rerun(scope="fragment")                        # stay in the dialog
            if _llm_closure() is not None and st.button(t("board.btn_regenerate", lang), key=f"regen_{tid}",
                                                         width="stretch"):
                with st.spinner(t("board.analysing", lang)):
                    _refresh_text(board, tid, force_live=True)
                st.rerun(scope="fragment")
    if state.status == "ready":
        _decision_form(board, state)
    elif state.status == "rejected":
        if st.button(t("board.btn_reopen", lang), key=f"reopen_{tid}", width="stretch"):
            _move(board, tid, "reopen")
            st.rerun()                                            # closes the dialog; the board changes
    elif state.status == "approved":
        st.success(t("board.final_note", lang))
def _open_details(ticket_id: str) -> None:
    """Open the ticket in a modal dialog over the board (nothing is drawn below the board)."""
    board = _board()
    title = _title(board["states"][ticket_id].ticket)
    @st.dialog(title, width="large")
    def _dialog() -> None:
        current = board["states"].get(ticket_id)
        if current is not None:
            _detail(board, current)
    _dialog()
# --- Page ----------------------------------------------------------------------------------------------------
def _page() -> None:
    if session_expired():
        st.warning(t("session.expired", lang))
    projects = db.list_projects(store)
    if not projects:
        chrome.empty_state(t("board.empty", lang), lang, link_path="pages/1_Project_Upload.py")
        chrome.stop_page(lang)
    chrome.demo_label_if(projects, lang)
    board = _board()
    states: dict = board["states"]
    if not states:
        st.success(t("board.no_tickets", lang))
        return
    st.caption(t("board.intro", lang))
    focus = st.session_state.pop(judges.BOARD_FOCUS_KEY, None)         # set by the For Judges page
    if focus in states:
        st.session_state["board_project"] = states[focus].ticket.project_id
        if states[focus].status == "detected" and states[focus].assignee == "agent":
            _run_agent(board, focus, board_data.build_inputs(store))    # evidence ready, so it can be approved
    keys = sorted({s.ticket.project_id for s in states.values()})
    scope = st.selectbox(t("common.project", lang), ["All"] + keys, key="board_project",
                         format_func=lambda k: t("common.all", lang) if k == "All" else k)
    ordered = [s for s in states.values() if scope == "All" or s.ticket.project_id == scope]
    totals = dvb.counts(ordered)
    cards = st.columns(4)
    cards[0].metric(t("board.col_detected", lang), totals["detected"])
    cards[1].metric(t("board.col_in_analysis", lang), totals["in_analysis"])
    cards[2].metric(t("board.col_ready", lang), totals["ready"])
    cards[3].metric(t("board.resolved", lang), totals["resolved"])
    queue = [s.ticket.ticket_id for s in ordered if s.status == "detected" and s.assignee == "agent"]
    if st.button(t("board.btn_all", lang, n=len(queue)), key="analyse_all", type="primary", disabled=not queue):
        inputs = board_data.build_inputs(store)
        bar = st.progress(0.0, text=t("board.analysing", lang))
        for n, tid in enumerate(queue, start=1):
            _run_agent(board, tid, inputs)
            bar.progress(n / len(queue), text=f"{t('board.analysing', lang)} {n}/{len(queue)}")
        st.rerun()
    for col, status in zip(st.columns(3), COLUMNS):
        items = _by_severity(s for s in ordered if s.status == status)
        with col:
            st.markdown(f"**{t(f'board.col_{status}', lang)} ({len(items)})**")
            with st.container(height=520):
                if not items:
                    st.caption(t("board.col_empty", lang))
                _column(board, items, status)
    resolved = [s for s in ordered if s.status in ("approved", "rejected")]
    with st.expander(f"{t('board.resolved', lang)} ({len(resolved)})", expanded=bool(resolved)):
        tabs = st.tabs([f"{t('board.approved', lang)} ({totals['approved']})",
                        f"{t('board.rejected', lang)} ({totals['rejected']})"])
        for tab, status in zip(tabs, ("approved", "rejected")):
            with tab:
                mine = [s for s in resolved if s.status == status]
                if not mine:
                    st.caption(t("board.col_empty", lang))
                _column(board, _by_severity(mine), status)
    st.subheader(t("board.log_title", lang))
    log = [d for d in board["log"] if scope == "All" or states[d.ticket_id].ticket.project_id == scope]
    if log:
        chrome.wide_table([{
            t("board.log_ticket", lang): _title(states[d.ticket_id].ticket),
            t("board.log_decision", lang): t(f"board.{d.decision}", lang),
            t("board.proposed", lang): t(f"board.action.{d.action}", lang) if d.action else "",
            t("board.log_decider", lang): d.decider,
            t("board.log_time", lang): d.at.strftime("%Y-%m-%d %H:%M %Z"),
            t("board.source", lang): _source_label(d.text_source or "template"),
            t("board.comment", lang): d.comment} for d in reversed(log)],
            wrap=[t("board.log_ticket", lang), t("board.comment", lang)])
    else:
        st.caption(t("board.log_empty", lang))
    if focus in states:                                       # opened from the For Judges page
        _open_details(focus)


with chrome.page_guard(lang):
    _page()
