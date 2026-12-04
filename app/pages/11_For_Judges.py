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
def _values(step: judges.Step) -> dict[str, str]:
    """Placeholders of a step text; the package and the ticket come from the data when the demo is loaded."""
    values = {"project": PROJECT, "code": judges.display_package(store), "ticket": ""}
    if ux.portfolio_status(db.list_projects(store)).demo:
        values["ticket"] = judges.verify_ticket(store) or ""
    return values
def _page() -> None:
    st.markdown(t("judges.intro", lang))
    st.subheader(t("judges.path_title", lang))
    status = ux.portfolio_status(db.list_projects(store))
    done = judges.visited_steps(st.session_state, status.demo)
    upcoming = judges.next_to_do(done)
    for step in judges.STEPS:
        v = _values(step)
        mark = "✓ " if step.index in done else ""
        card = "ffcard-judgenext" if step.index == upcoming else "ffcard-judge"
        with st.container(key=f"{card}-{step.index}"):
            if step.index == upcoming:
                st.markdown(f"<span class='ff-judge-next'>{t('judges.next_badge', lang)}</span>", unsafe_allow_html=True)
            st.markdown(f"**{mark}{t('judges.step_label', lang, n=step.index)} · {t(f'judges.step_{step.key}_title', lang, **v)}**")
            st.caption(t(f"judges.step_{step.key}_text", lang, **v))
            no_id = step.key == "ticket" and not v["ticket"]
            label = t(f"judges.step_{step.key}_btn{'_noid' if no_id else ''}", lang, **v)
            if step.key == "load":
                if status.demo:
                    judges.mark_visited(st.session_state, 1)
                    st.success(t("judges.step_load_done", lang, n=status.projects), icon=":material/check_circle:")
                elif st.button(label, key=f"judge_step_{step.key}", type="primary", width="stretch"):
                    if _demo_ready():
                        judges.mark_visited(st.session_state, 1)
                        st.rerun()
            elif st.button(label, key=f"judge_step_{step.key}", width="stretch"):
                chrome.open_judge_step(step, store, lang)
    st.subheader(t("judges.look_title", lang))
    acc = judges.accuracy_values()
    for key in judges.LOOK_FOR:
        if key == "accuracy":
            st.markdown("- " + (t("judges.look_accuracy", lang, **acc) if acc else t("judges.look_accuracy_none", lang)))
        else:
            st.markdown("- " + t(f"judges.look_{key}", lang))
with chrome.page_guard(lang):
    _page()
