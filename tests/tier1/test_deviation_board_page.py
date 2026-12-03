"""Task 23.14: the Deviation Board page (Requirements 56 to 60). AppTest, no credentials, no network."""
import re

import pytest
from streamlit.testing.v1 import AppTest

from app import chrome
from src import board_data, db, demo, i18n, llm
from tests.helpers import APP, PROFILE, wide_tables

PAGE = APP / "pages" / "9_Deviation_Board.py"


@pytest.fixture(autouse=True)
def clean_registry():
    for sid in list(db._registry):
        db.close_store(sid)
    yield
    for sid in list(db._registry):
        db.close_store(sid)


def board(lang: str = "en", load_demo: bool = True) -> AppTest:
    at = AppTest.from_file(str(PAGE), default_timeout=120)
    at.session_state["lang"] = lang
    at.session_state["profile"] = dict(PROFILE)
    at.run()
    if load_demo:
        demo.load_demo_portfolio(db.get_store(at.session_state["session_id"])[0])
        at.run()
    return at


def metrics(at: AppTest) -> dict[str, int]:
    return {m.label: int(m.value) for m in at.metric if str(m.value).isdigit()}


def click(at: AppTest, key: str) -> None:
    next(b for b in at.button if b.key == key).click()
    at.run()


def dialog_action(at: AppTest, details_key: str, action_key: str, comment: tuple[str, str] | None = None) -> None:
    """Press a button inside the details dialog. In the browser the dialog reruns alone; AppTest reruns the whole
    script, so the Details button is pressed again in the same run to keep the dialog open."""
    reveal(at, details_key)
    click(at, details_key)
    if comment:
        next(t for t in at.text_input if t.key == comment[0]).set_value(comment[1])
    next(b for b in at.button if b.key == details_key).click()
    next(b for b in at.button if b.key == action_key).click()
    at.run()
def reveal(at: AppTest, key: str) -> None:
    """Press "Show more" of the Ready column until the card with this button key is drawn."""
    while not any(b.key == key for b in at.button):
        click(at, "more_ready")
def test_the_page_opens_directly_in_both_languages_with_64_tickets():
    for lang, labels in (("en", ("Detected", "In analysis", "Ready for review", "Resolved")),
                         ("es", ("Detectados", "En análisis", "Listos para revisión", "Resueltos"))):
        at = board(lang)
        assert not at.exception
        assert metrics(at) == dict(zip(labels, (64, 0, 0, 0)))


def test_the_empty_state_says_what_to_do_next():
    at = board(load_demo=False)
    assert not at.exception
    assert any("Load the demo or upload a project" in i.value for i in at.info)


def test_analyse_all_moves_every_ticket_to_ready_with_cached_text_and_no_llm_call():
    at = board()
    assert [b.label for b in at.button if b.key == "analyse_all"] == ["Analyse all (64)"]
    click(at, "analyse_all")
    assert not at.exception
    assert metrics(at) == {"Detected": 0, "In analysis": 0, "Ready for review": 64, "Resolved": 0}
    assert llm.calls_used() == 0
    state = at.session_state["deviation_board"]["states"]
    assert {s.analysis.text_source.split(":")[0] for s in state.values()} == {"cache"}


def test_the_p03_ticket_shows_reported_versus_ai_estimated_progress_and_verify_action():
    at = board()
    click(at, "analyse_all")
    reveal(at, "details_ready_FF-11")          # the ticket is not among the 8 most severe cards
    click(at, "details_ready_FF-11")
    text = " ".join([m.value for m in at.markdown] + [c.value for c in at.caption])
    assert "P03 / 3.2 · schedule slip 19 pts" in text
    assert "Verify reported progress (field inspection)" in text
    values = {m.label: m.value for m in at.metric}
    assert values["Reported progress"] == "80.0%" and values["AI-estimated progress"] == "0.0%"
    assert any("AI (cached)" in c.value for c in at.caption)


def test_approve_and_reject_with_a_comment_fill_the_log_and_the_resolved_counts():
    at = board()
    click(at, "analyse_all")
    dialog_action(at, "details_ready_FF-11", "approve_FF-11", comment=("comment_FF-11", "Inspection ordered"))
    dialog_action(at, "details_ready_FF-5", "reject_FF-5")
    m = metrics(at)
    assert (m["Ready for review"], m["Resolved"]) == (62, 2)
    log = wide_tables(at)[-1]
    assert [r["Decided by"] for r in log] == ["Tester", "Tester"]
    assert {r["Decision"] for r in log} == {"Approved", "Rejected"}
    assert any(r["Comment"] == "Inspection ordered" for r in log)
    assert all(re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2} .+", r["Date and time (Bolivia time)"]) for r in log)


def test_a_rejected_ticket_can_be_sent_back_to_detected():
    at = board()
    click(at, "analyse_all")
    dialog_action(at, "details_ready_FF-5", "reject_FF-5")
    dialog_action(at, "details_rejected_FF-5", "reopen_FF-5")
    m = metrics(at)
    assert (m["Detected"], m["Resolved"]) == (1, 0)
    assert len(at.session_state["deviation_board"]["log"]) == 1                   # the decision stays in the log


def test_a_human_ticket_moves_with_buttons_and_the_agent_never_touches_it():
    at = board()
    click(at, "take_detected_FF-1")
    click(at, "analyse_all")
    state = at.session_state["deviation_board"]["states"]
    assert state["FF-1"].assignee == "human" and state["FF-1"].status == "detected"      # Analyse all skipped it
    assert metrics(at)["Detected"] == 1
    click(at, "fwd_detected_FF-1")
    click(at, "fwd_in_analysis_FF-1")
    state = at.session_state["deviation_board"]["states"]["FF-1"]
    assert state.status == "ready" and state.analysis.text_source == "template"
    click(at, "back_ready_FF-1")
    assert at.session_state["deviation_board"]["states"]["FF-1"].status == "in_analysis"
    click(at, "hand_in_analysis_FF-1")
    assert at.session_state["deviation_board"]["states"]["FF-1"].assignee == "agent"


def test_a_match_ticket_opens_semantic_match_filtered_to_its_project():
    at = board()
    click(at, "analyse_all")
    ticket = next(s.ticket for s in at.session_state["deviation_board"]["states"].values()
                  if s.ticket.kind == "match" and s.ticket.project_id == "P03")
    reveal(at, f"details_ready_{ticket.ticket_id}")
    click(at, f"details_ready_{ticket.ticket_id}")
    assert any("29 cost items need match review" in m.value for m in at.markdown)
    dialog_action(at, f"details_ready_{ticket.ticket_id}", f"open_match_{ticket.ticket_id}")
    assert at.session_state["match_focus_project"] == "P03"


def test_semantic_match_applies_the_focus_project():
    at = AppTest.from_file(str(APP / "pages" / "2_Semantic_Match.py"), default_timeout=120)
    at.session_state["lang"] = "en"
    at.session_state["profile"] = dict(PROFILE)
    at.run()
    demo.load_demo_portfolio(db.get_store(at.session_state["session_id"])[0])
    at.session_state["match_focus_project"] = "P03"
    at.run()
    assert not at.exception
    assert next(s for s in at.selectbox if s.key == "match_project").value == "P03"
    assert "match_focus_project" not in at.session_state


def test_reloading_the_demo_regenerates_the_board_and_clears_decisions():
    at = board()
    click(at, "analyse_all")
    dialog_action(at, "details_ready_FF-5", "reject_FF-5")
    assert metrics(at)["Resolved"] == 1
    demo.load_demo_portfolio(db.get_store(at.session_state["session_id"])[0])
    at.run()
    assert metrics(at) == {"Detected": 64, "In analysis": 0, "Ready for review": 0, "Resolved": 0}
    assert at.session_state["deviation_board"]["log"] == []


def test_the_board_stays_the_same_when_the_page_is_rerun():
    at = board()
    click(at, "take_detected_FF-2")
    at.run()
    assert at.session_state["deviation_board"]["states"]["FF-2"].assignee == "human"


def test_the_page_has_the_badge_the_tip_and_no_hex_colors():
    at = board()
    assert any("ff-badges" in m.value for m in at.markdown)
    assert any(i18n.t("tip.deviation_board", "en") in m.value for m in at.markdown)
    source = PAGE.read_text(encoding="utf-8")
    assert not re.search(r"#[0-9a-fA-F]{6}\b", source)
    assert "use_container_width" not in source


def test_the_menu_has_the_page_and_the_welcome_page_has_its_card():
    assert "deviation_board" in [i.page_key for i in chrome.NAV_ITEMS]
    assert chrome.page_exists(next(i for i in chrome.NAV_ITEMS if i.page_key == "deviation_board"))
    welcome = AppTest.from_file(str(APP / "Home.py"), default_timeout=60)
    welcome.session_state["lang"] = "en"
    welcome.run()
    assert not welcome.exception
    assert any("Deviation Board" in m.value for m in welcome.markdown)
    assert board_data.portfolio_load_id is not None
