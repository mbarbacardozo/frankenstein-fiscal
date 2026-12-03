"""Page 11: For Judges.
MODULE: 11_For_Judges
PURPOSE: A two-minute guided path with one button per step (load the demo, open P03 in EVM Control, see its photo
         discrepancy, approve its "verify reported progress" ticket, open The Stitches) and a short "What to look
         for" list. The project, package and ticket are read from the computed data (src/judges.py).
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import streamlit as st  # noqa: E402
from app import chrome  # noqa: E402
from app.session import clear_session_expired, current_store  # noqa: E402
from src import db, demo, judges, ux  # noqa: E402
from src.i18n import t  # noqa: E402
lang = chrome.page_setup("judges")
store = current_store()
PROJECT = judges.TARGET_PROJECT
def _demo_ready() -> bool:
    """The demo portfolio is loaded (loaded now when it was missing). False, with a message, when loading fails."""
    if ux.portfolio_status(db.list_projects(store)).demo:
        return True
    result = demo.load_demo_portfolio(store)
    if not result.ok:
        st.error(t("judges.demo_failed", lang))
        return False
    clear_session_expired()
    return True
def _go(step: judges.Step) -> None:
    """Open the page of one step on the right project, package or ticket."""
    if not _demo_ready():
        return
    if step.key == "photo":
        code = judges.flagged_package(store)
        if code is None:
            st.warning(t("judges.no_target", lang, project=PROJECT))
            return
        st.session_state[judges.INSPECTION_FOCUS_KEY] = code
    elif step.key == "ticket":
        ticket_id = judges.verify_ticket(store)
        if ticket_id is None:
            st.warning(t("judges.no_target", lang, project=PROJECT))
            return
        st.session_state[judges.BOARD_FOCUS_KEY] = ticket_id
    if step.key in ("evm", "photo", "ticket"):
        st.session_state["selected_project"] = PROJECT
        for stale in ("detail_project", "vi_project"):
            st.session_state.pop(stale, None)
    st.switch_page(chrome.PAGE_PATHS[step.page_key])
def _values(step: judges.Step) -> dict[str, str]:
    """Placeholders of a step text; the package and the ticket come from the data when the demo is loaded."""
    values = {"project": PROJECT, "code": "", "ticket": ""}
    if ux.portfolio_status(db.list_projects(store)).demo:
        values["code"] = judges.flagged_package(store) or ""
        values["ticket"] = judges.verify_ticket(store) or ""
    return values
def _page() -> None:
    st.markdown(t("judges.intro", lang))
    st.subheader(t("judges.path_title", lang))
    status = ux.portfolio_status(db.list_projects(store))
    for step in judges.STEPS:
        v = _values(step)
        with st.container(key=f"ffcard-judge-{step.index}"):
            st.markdown(f"**{t('judges.step_label', lang, n=step.index)} · {t(f'judges.step_{step.key}_title', lang, **v)}**")
            st.caption(t(f"judges.step_{step.key}_text", lang, **v))
            no_id = step.key == "ticket" and not v["ticket"]
            label = t(f"judges.step_{step.key}_btn{'_noid' if no_id else ''}", lang, **v)
            if step.key == "load":
                if status.demo:
                    st.success(t("judges.step_load_done", lang, n=status.projects), icon=":material/check_circle:")
                elif st.button(label, key=f"judge_step_{step.key}", type="primary", width="stretch"):
                    if _demo_ready():
                        st.rerun()
            elif st.button(label, key=f"judge_step_{step.key}", width="stretch"):
                _go(step)
    st.subheader(t("judges.look_title", lang))
    acc = judges.accuracy_values()
    for key in judges.LOOK_FOR:
        if key == "accuracy":
            st.markdown("- " + (t("judges.look_accuracy", lang, **acc) if acc else t("judges.look_accuracy_none", lang)))
        else:
            st.markdown("- " + t(f"judges.look_{key}", lang))
with chrome.page_guard(lang):
    _page()
