"""Tasks 18.6 and 18.7: the guided demo (Requirement 38, Property 50)."""
import re

import pytest
from hypothesis import given, strategies as st
from streamlit.testing.v1 import AppTest

from app import chrome
from src import alerts, db, demo, i18n, portfolio, tour
from tests.helpers import APP, PROFILE

WELCOME = APP / "Home.py"
PAGES = {
    "dashboard": APP / "pages" / "0_Dashboard.py",
    "evm_control": APP / "pages" / "3_EVM_Control.py",
    "semantic_match": APP / "pages" / "2_Semantic_Match.py",
    "site_report": APP / "pages" / "6_Site_Report.py",
    "deviation_board": APP / "pages" / "9_Deviation_Board.py",
}
ORDER = ["dashboard", "evm_control", "semantic_match", "site_report", "deviation_board"]


@pytest.fixture(autouse=True)
def clean_registry():
    for sid in list(db._registry):
        db.close_store(sid)
    yield
    for sid in list(db._registry):
        db.close_store(sid)


@pytest.fixture(scope="module")
def rows():
    store = db.get_store("tour-rows")[0]
    demo.load_demo_portfolio(store)
    yield portfolio.portfolio_rows(store)
    db.close_store("tour-rows")


# --- the state machine (Property 50) -----------------------------------------------------------------------------------

class _Row:
    def __init__(self, pid, state, cpi, level):
        self.project_id, self.state, self.cpi, self.spi = pid, state, cpi, cpi
        self.alert = alerts.Alert(level, 0.0, (), False)


STEPS = tour.tour_steps([_Row("PX", "flatline", 0.7, alerts.CRITICAL)])


@given(st.lists(st.sampled_from(tour.ACTIONS), max_size=40))
def test_the_step_stays_in_range_and_follows_the_page_order(actions):
    """Property 50: Tour state machine."""
    state = None
    for action in actions:
        before = state
        state = tour.advance(state, action, STEPS)
        if action == "exit":
            assert state is None
        if state is not None:
            assert 1 <= state["step"] <= 5
            assert STEPS[state["step"] - 1].page_key == ORDER[state["step"] - 1]
        if action == "back" and before is not None:
            assert state["step"] == max(1, before["step"] - 1)
        if action == "next" and before is not None:
            assert state is None if before["step"] == 5 else state["step"] == before["step"] + 1
        if action in ("next", "back") and before is None:
            assert state is None                       # without a tour only "start" does something


def test_start_opens_step_one_and_the_last_next_ends_the_tour():
    state = tour.advance(None, "start", STEPS)
    assert state == {"step": 1}
    for expected in (2, 3, 4, 5):
        state = tour.advance(state, "next", STEPS)
        assert state == {"step": expected}
    assert tour.advance(state, "next", STEPS) is None
    assert tour.advance({"step": 1}, "back", STEPS) == {"step": 1}


def test_steps_are_dashboard_alerts_match_report_board_in_that_order(rows):
    steps = tour.tour_steps(rows)
    assert [s.page_key for s in steps] == ORDER
    assert [s.index for s in steps] == [1, 2, 3, 4, 5]
    assert steps[0].project_id is None and steps[2].project_id is None


def test_the_alert_step_targets_the_first_critical_project_of_the_data(rows):
    critical = [r for r in rows if r.alert.level == alerts.CRITICAL]
    assert critical
    ordered = sorted(critical, key=tour._rank)
    steps = tour.tour_steps(rows)
    assert steps[1].project_id == steps[3].project_id == steps[4].project_id == ordered[0].project_id
    # nothing is hard-coded: with no Critical project the first project in severity order is used
    calm = [_Row("A1", "alive", 1.0, alerts.ON_TRACK), _Row("A2", "zombie", 0.9, alerts.WATCH)]
    assert tour.tour_steps(calm)[1].project_id == "A2"
    assert tour.tour_steps([])[1].project_id is None


@pytest.mark.parametrize("lang", i18n.LANGS)
def test_each_sentence_has_at_most_140_characters_and_takes_numbers_from_the_data(rows, lang):
    steps = tour.tour_steps(rows)
    critical = sum(r.alert.level == alerts.CRITICAL for r in rows)
    for step in steps:
        text = tour.banner_text(step, rows, lang)
        assert 0 < len(text) <= 140, (step.index, len(text))
        assert "{" not in text and not text.startswith("tour.")
    assert f"{len(rows)} " in tour.banner_text(steps[0], rows, lang) and f"{critical} " in tour.banner_text(steps[0], rows, lang)
    assert steps[1].project_id in tour.banner_text(steps[1], rows, lang)
    assert steps[3].project_id in tour.banner_text(steps[3], rows, lang)
    for step in steps[2:3]:
        assert not re.search(r"\d", tour.banner_text(step, rows, lang))      # the Match sentence states no number


def test_the_tour_is_manual_with_no_timer():
    for path in (APP.parent / "src" / "tour.py", APP / "chrome.py", WELCOME):
        source = path.read_text(encoding="utf-8")
        for forbidden in ("run_every", "time.sleep", "st_autorefresh", "setInterval", "st.fragment"):
            assert forbidden not in source, (path.name, forbidden)


# --- the pages ---------------------------------------------------------------------------------------------------------------

def _welcome(lang="en"):
    at = AppTest.from_file(str(WELCOME), default_timeout=90)
    at.session_state["lang"] = lang
    at.run()
    return at


@pytest.mark.parametrize("lang,label", (("en", "Watch demo · ≈ 60 s"), ("es", "Ver demo · ≈ 60 s")))
def test_welcome_has_the_watch_demo_button_with_the_time_label(lang, label):
    at = _welcome(lang)
    assert label in [b.label for b in at.button]
    assert [b.label for b in at.button if b.key == "start_demo"]          # Start demo is still there


def test_welcome_still_has_no_form_and_no_gate_with_the_tour_button():
    at = _welcome()
    assert not at.text_input and not at.exception
    assert "tour" not in at.session_state and "profile" not in at.session_state


def test_watch_demo_loads_the_ten_projects_and_opens_step_one():
    at = _welcome()
    next(b for b in at.button if b.key == "watch_demo").click().run()
    store, _ = db.get_store(at.session_state["session_id"])
    assert len(db.list_projects(store)) == 10
    assert at.session_state["tour"] == {"step": 1}


def _page(page_key, state, lang="en"):
    at = AppTest.from_file(str(PAGES[page_key]), default_timeout=90)
    at.session_state["lang"] = lang
    at.session_state["profile"] = dict(PROFILE)
    at.run()
    store, _ = db.get_store(at.session_state["session_id"])
    demo.load_demo_portfolio(store)
    if state is not None:
        at.session_state["tour"] = state
    at.run()
    return at, store


def _banner(at):
    return [m.value for m in at.markdown if "≈ 60 s" in m.value]


@pytest.mark.parametrize("step,page_key", [(1, "dashboard"), (2, "evm_control"), (3, "semantic_match"),
                                           (4, "site_report"), (5, "deviation_board")])
@pytest.mark.parametrize("lang", i18n.LANGS)
def test_the_banner_shows_on_the_page_of_its_step_with_the_label_and_the_sentence(step, page_key, lang):
    at, store = _page(page_key, {"step": step}, lang)
    assert not at.exception
    rows = portfolio.portfolio_rows(store)
    expected = tour.banner_text(tour.tour_steps(rows)[step - 1], rows, lang)
    shown = " ".join(m.value for m in at.markdown)
    assert i18n.t("tour.step_of", lang, n=step, total=5) in shown and "≈ 60 s" in shown
    assert expected in shown
    keys = {b.key for b in at.button}
    assert {"tour_back", "tour_next", "tour_exit"} <= keys
    assert next(b for b in at.button if b.key == "tour_back").disabled == (step == 1)
    assert next(b for b in at.button if b.key == "tour_next").label == i18n.t(
        "tour.finish" if step == 5 else "tour.next", lang)


def test_no_banner_without_a_tour_or_on_another_pages_step():
    at, _ = _page("evm_control", None)
    assert not _banner(at) and not any(b.key == "tour_next" for b in at.button)       # a direct URL
    at, _ = _page("evm_control", {"step": 1})                                          # step 1 belongs to the Dashboard
    assert not _banner(at)


def test_exit_clears_the_tour_and_the_banner_disappears():
    at, _ = _page("dashboard", {"step": 1})
    next(b for b in at.button if b.key == "tour_exit").click().run()
    assert "tour" not in at.session_state
    assert not _banner(at)


def test_finishing_the_last_step_clears_the_tour():
    at, _ = _page("deviation_board", {"step": 5})
    next(b for b in at.button if b.key == "tour_next").click().run()
    assert "tour" not in at.session_state and not _banner(at)


def test_next_moves_to_the_following_step_and_opens_its_project():
    at, store = _page("dashboard", {"step": 1})
    next(b for b in at.button if b.key == "tour_next").click().run()
    assert at.session_state["tour"] == {"step": 2}
    assert at.session_state["selected_project"] == tour.tour_steps(portfolio.portfolio_rows(store))[1].project_id


def test_the_sidebar_menu_stays_available_during_the_tour():
    at, _ = _page("dashboard", {"step": 1})
    side = " ".join(m.value for m in at.sidebar.markdown) + " ".join(str(x.proto) for x in at.sidebar.get("page_link"))
    for name in ("Welcome", "Dashboard", "EVM Control", "Semantic Match", "Site Report"):
        assert name in side
