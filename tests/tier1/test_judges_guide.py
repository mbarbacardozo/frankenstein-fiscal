"""For Judges guided mode: the bar on the pages a step opens, Next/Back/Finish, visited marks, sidebar exit."""
import pytest
from streamlit.testing.v1 import AppTest
from app import chrome, theme
from src import db, demo, i18n, judges
from tests.helpers import APP, PROFILE
JUDGES = str(APP / "pages" / "11_For_Judges.py")
PAGES = {s.index: str(APP / chrome.PAGE_PATHS[s.page_key]) for s in judges.STEPS[1:]}
@pytest.fixture(autouse=True)
def clean_registry():
    for sid in list(db._registry):
        db.close_store(sid)
    yield
    for sid in list(db._registry):
        db.close_store(sid)
def _app(path: str, lang: str = "en", *, step: int | None = None, query: bool = True, load: bool = True,
         state: dict | None = None) -> AppTest:
    at = AppTest.from_file(path, default_timeout=120)
    at.session_state["lang"] = lang
    at.session_state["profile"] = dict(PROFILE)
    for k, v in (state or {}).items():
        at.session_state[k] = v
    if step is not None:
        at.session_state[judges.GUIDE_KEY] = step
        if query:
            at.query_params[judges.QUERY_PARAM] = str(step)
    at.run()
    if load:
        demo.load_demo_portfolio(db.get_store(at.session_state["session_id"])[0])
        at.run()
    return at
@pytest.fixture
def switched(monkeypatch):
    """Records st.switch_page calls (AppTest cannot switch pages) and stops the script like the real call does."""
    import streamlit as st
    calls: list[tuple[str, dict | None]] = []
    def fake(page, *, query_params=None):
        calls.append((page, dict(query_params) if query_params else None))
        st.stop()
    monkeypatch.setattr(st, "switch_page", fake)
    return calls
def _bar(at: AppTest) -> bool:
    return any(b.key == "judge_bar_back" for b in at.button)
def _texts(at: AppTest) -> str:
    return " ".join(m.value for m in at.markdown)
# --- the bar shows only in guided mode ---------------------------------------------------------------------------
@pytest.mark.parametrize("step", range(2, 6))
def test_bar_shows_on_the_page_of_a_guided_step(step):
    at = _app(PAGES[step], step=step)
    assert not at.exception and _bar(at)
    title = next(s for s in judges.STEPS if s.index == step).key
    short = i18n.t(f"judges.bar_title_{title}", "en", project="P03", code="3.2", ticket="FF-10")
    assert f"Step {step} of 5 · {short}" in _texts(at) and "ff-judgebar-title" in _texts(at)
    assert len(short) <= 30
    labels = {b.key: b.label for b in at.button}
    assert labels["judge_bar_back"] == "← Back to For Judges"
    if step < 5:
        assert labels["judge_bar_next"] == "Next step →" and "judge_bar_finish" not in labels
    else:
        assert labels["judge_bar_finish"] == "Finish ✓" and "judge_bar_next" not in labels
def test_bar_is_in_spanish():
    at = _app(PAGES[2], "es", step=2)
    assert "Paso 2 de 5 · P03 en Control EVM" in _texts(at)
    assert {b.key: b.label for b in at.button}["judge_bar_next"] == "Siguiente paso →"
@pytest.mark.parametrize("step", range(2, 6))
def test_no_bar_when_opened_normally(step):
    assert not _bar(_app(PAGES[step]))
def test_sidebar_visit_ends_guided_mode():
    # a sidebar link opens the page without the URL parameter even though the session still remembers the step
    at = _app(PAGES[3], step=3, query=False)
    assert not _bar(at) and judges.GUIDE_KEY not in at.session_state
    # the same session on another page than the step's page: not guided either
    at = _app(PAGES[4], step=3)
    assert not _bar(at) and judges.GUIDE_KEY not in at.session_state
def test_rerun_keeps_the_bar():
    at = _app(PAGES[2], step=2)
    at.run()
    assert _bar(at)
def test_visited_marks_survive_the_sidebar_exit():
    at = _app(PAGES[3], step=3, query=False, state={judges.VISITED_KEY: [3]})
    assert at.session_state[judges.VISITED_KEY] == [3]
# --- Next, Back, Finish ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("step", range(2, 5))
def test_next_does_what_the_next_step_button_does(step, switched):
    at = _app(PAGES[step], step=step)
    at.button(key="judge_bar_next").click().run()
    nxt = judges.step_by_index(step + 1)
    ss = at.session_state
    assert ss[judges.GUIDE_KEY] == nxt.index and step + 1 in ss[judges.VISITED_KEY]
    assert switched == [(chrome.PAGE_PATHS[nxt.page_key], {judges.QUERY_PARAM: str(nxt.index)})]
    if nxt.key == "photo":
        assert ss[judges.INSPECTION_FOCUS_KEY] == "3.2"
    if nxt.key == "ticket":
        assert ss[judges.BOARD_FOCUS_KEY] == "FF-10"
    if nxt.key in ("evm", "photo", "ticket"):
        assert ss["selected_project"] == "P03"
def test_next_loads_the_demo_first_when_needed(switched):
    at = _app(PAGES[2], step=2, load=False)
    assert not db.list_projects(db.get_store(at.session_state["session_id"])[0])
    at.button(key="judge_bar_next").click().run()
    assert len(db.list_projects(db.get_store(at.session_state["session_id"])[0])) == 10
    assert at.session_state[judges.INSPECTION_FOCUS_KEY] == "3.2"
    assert switched[0][0] == chrome.PAGE_PATHS["visual_inspection"]
def test_prepare_matches_each_step_target():
    store, _ = db.get_store("jg")
    demo.load_demo_portfolio(store)
    for step in judges.STEPS:
        state: dict = {}
        assert judges.prepare(store, step, state) is None
        assert state.get("selected_project") == ("P03" if step.key in ("evm", "photo", "ticket") else None)
    state = {}
    judges.prepare(store, judges.STEPS[2], state)
    assert state[judges.INSPECTION_FOCUS_KEY] == "3.2"
    judges.prepare(store, judges.STEPS[3], state)
    assert state[judges.BOARD_FOCUS_KEY] == "FF-10"
def test_back_returns_to_for_judges_and_ends_guided_mode(switched):
    at = _app(PAGES[3], step=3)
    at.button(key="judge_bar_back").click().run()
    assert switched == [(chrome.PAGE_PATHS["judges"], None)]
    assert judges.GUIDE_KEY not in at.session_state
    at = _app(JUDGES, state={judges.VISITED_KEY: [2, 3]})
    assert not _bar(at)
def test_finish_marks_all_five_steps_done(switched):
    at = _app(PAGES[5], step=5)
    at.button(key="judge_bar_finish").click().run()
    assert switched == [(chrome.PAGE_PATHS["judges"], None)]
    assert at.session_state[judges.VISITED_KEY] == [1, 2, 3, 4, 5]
    assert judges.GUIDE_KEY not in at.session_state
    at = _app(JUDGES, state={judges.VISITED_KEY: [1, 2, 3, 4, 5]})
    marks = [m.value for m in at.markdown if m.value.startswith("**✓ ")]
    assert len(marks) == 5
# --- For Judges page: marks and highlight -----------------------------------------------------------------------
def test_judges_page_marks_visited_steps_and_highlights_the_next():
    at = _app(JUDGES, state={judges.VISITED_KEY: [2, 3]})
    heads = {m.value.split("·")[0].strip("* ✓ ").strip(): m.value for m in at.markdown if m.value.startswith("**") and "Step" in m.value}
    assert heads["Step 1"].startswith("**✓ ")          # demo loaded counts as step 1
    assert heads["Step 2"].startswith("**✓ ") and heads["Step 3"].startswith("**✓ ")
    assert not heads["Step 4"].startswith("**✓ ") and not heads["Step 5"].startswith("**✓ ")
    badges = [m.value for m in at.markdown if m.value.startswith("<span class='ff-judge-next'")]
    assert len(badges) == 1
def test_next_to_do_and_visited_rules():
    assert judges.next_to_do(set()) == 1 and judges.next_to_do({1, 2, 4}) == 3 and judges.next_to_do({1, 2, 3, 4, 5}) is None
    assert judges.visited_steps({}, True) == {1} and judges.visited_steps({}, False) == set()
def test_first_visit_from_the_judges_page_is_guided_and_marked(switched):
    at = _app(JUDGES)
    at.button(key="judge_step_evm").click().run()
    assert switched == [(chrome.PAGE_PATHS["evm_control"], {judges.QUERY_PARAM: "2"})]
    assert at.session_state[judges.GUIDE_KEY] == 2 and 2 in at.session_state[judges.VISITED_KEY]
# --- colors and layout ---------------------------------------------------------------------------------------------
def test_bar_css_uses_only_palette_colors_and_never_covers_on_a_phone():
    css = theme.css()
    block = css[css.index("st-key-ffjudgebar"):]
    assert "padding: 12px" in block and "font-size: 0.9rem; line-height: 1.4" in block
    assert "align-items: center" in block and "justify-content: center" in block
    assert theme.PALETTE["surface"] in block and theme.PALETTE["accent"] in block
    assert "position: static" in block[block.index("max-width: 640px"):][:200]
    assert theme.contrast_ratio(theme.PALETTE["text"], theme.PALETTE["surface"]) >= 4.5
    assert theme.contrast_ratio(theme.PALETTE["accent_text"], theme.PALETTE["accent"]) >= 4.5
