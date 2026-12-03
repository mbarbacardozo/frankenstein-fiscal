"""For Judges page: the five steps, their targets, both languages, the links and the claims it makes."""
import re
import subprocess
import sys
from pathlib import Path
import pytest
from streamlit.testing.v1 import AppTest
from app import chrome
from src import db, demo, i18n, judges
from tests.helpers import APP, PROFILE, wide_tables
ROOT = Path(__file__).resolve().parents[2]
JUDGES = str(APP / "pages" / "11_For_Judges.py")
BOARD = str(APP / "pages" / "9_Deviation_Board.py")
INSPECTION = str(APP / "pages" / "4_Visual_Inspection.py")
@pytest.fixture(autouse=True)
def clean_registry():
    for sid in list(db._registry):
        db.close_store(sid)
    yield
    for sid in list(db._registry):
        db.close_store(sid)
def _app(path: str, lang: str = "en", loaded: bool = True) -> AppTest:
    at = AppTest.from_file(path, default_timeout=90)
    at.session_state["lang"] = lang
    at.session_state["profile"] = dict(PROFILE)
    at.run()
    if loaded:
        store, _ = db.get_store(at.session_state["session_id"])
        demo.load_demo_portfolio(store)
        at.run()
    return at
def _store(at: AppTest):
    return db.get_store(at.session_state["session_id"])[0]
# --- steps and targets ---------------------------------------------------------------------------------------
def test_five_steps_in_the_requested_order():
    assert [(s.index, s.key, s.page_key) for s in judges.STEPS] == [
        (1, "load", ""), (2, "evm", "evm_control"), (3, "photo", "visual_inspection"),
        (4, "ticket", "deviation_board"), (5, "stitches", "stitches")]
    assert judges.TARGET_PROJECT == "P03"
def test_targets_are_read_from_the_data():
    store, _ = db.get_store("jt")
    demo.load_demo_portfolio(store)
    assert judges.flagged_package(store) == "3.2"
    ticket = judges.verify_ticket(store)
    assert ticket is not None
    from src import board_data, deviation_board as dvb
    inputs, tickets = board_data.build_board(store)
    found = next(t for t in tickets if t.ticket_id == ticket)
    assert found.project_id == "P03" and found.code == "3.2"
    assert dvb.propose_action(found, dvb.build_evidence(found, inputs)) == "verify_progress"
    assert judges.flagged_package(store, "P01") is None or judges.flagged_package(store, "P01") != "9.9"
def test_targets_are_none_without_a_portfolio():
    store, _ = db.get_store("jt-empty")
    assert judges.flagged_package(store) is None and judges.verify_ticket(store) is None
# --- the page ---------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("lang", i18n.LANGS)
def test_page_shows_five_steps_one_button_each_and_the_look_for_list(lang):
    at = _app(JUDGES, lang, loaded=False)
    assert not at.exception
    assert at.title[0].value == i18n.t("nav.judges", lang)
    keys = [b.key for b in at.button if b.key and b.key.startswith("judge_step_")]
    assert keys == [f"judge_step_{s.key}" for s in judges.STEPS]
    bullets = [m.value for m in at.markdown if m.value.startswith("- ")]
    assert len(bullets) == 5
    assert any("1,000+" in b or "1.000" in b for b in bullets)
    assert any("Kiro" in b for b in bullets)
def test_look_for_list_reports_the_measured_accuracy_as_it_is():
    at = _app(JUDGES)
    acc = demo.demo_accuracy()
    bullet = next(m.value for m in at.markdown if m.value.startswith("- **Measured accuracy"))
    assert f"{acc['top3']:.1%}" in bullet and f"{acc['target']:.0%}" in bullet
    assert f"{acc['name_only_top3']:.1%}" in bullet and str(acc["n"]) in bullet
def test_step_one_loads_the_demo_and_the_other_steps_name_the_targets():
    at = _app(JUDGES, loaded=False)
    assert not any(db.list_projects(_store(at)))
    at.button(key="judge_step_load").click().run()
    assert len(db.list_projects(_store(at))) == 10
    assert any("Demo portfolio loaded (10 projects)" in s.value for s in at.success)
    labels = {b.key: b.label for b in at.button}
    assert labels["judge_step_evm"] == "Open P03 in EVM Control"
    assert labels["judge_step_ticket"] == "Open ticket FF-10 on the Deviation Board"
    assert "judge_step_load" not in labels
def test_step_two_selects_p03_even_when_the_demo_was_not_loaded():
    at = _app(JUDGES, loaded=False)
    at.button(key="judge_step_evm").click().run()
    assert len(db.list_projects(_store(at))) == 10
    assert at.session_state["selected_project"] == "P03"
def test_step_three_and_four_leave_the_focus_for_their_pages():
    at = _app(JUDGES)
    at.button(key="judge_step_photo").click().run()
    assert at.session_state[judges.INSPECTION_FOCUS_KEY] == "3.2" and at.session_state["selected_project"] == "P03"
    at = _app(JUDGES)
    at.button(key="judge_step_ticket").click().run()
    assert at.session_state[judges.BOARD_FOCUS_KEY] == "FF-10" and at.session_state["selected_project"] == "P03"
def test_every_step_button_targets_an_existing_page():
    for step in judges.STEPS[1:]:
        assert (APP / chrome.PAGE_PATHS[step.page_key]).is_file()
def test_page_is_reachable_by_its_own_url_and_is_in_the_menu():
    assert (APP / "pages" / "11_For_Judges.py").is_file()           # Streamlit serves it at /For_Judges
    assert chrome.PAGE_PATHS["judges"] == "pages/11_For_Judges.py"
    assert "judges" in i18n.PAGE_KEYS and "judges" in {i.page_key for i in chrome.visible_nav_items()}
# --- the pages the steps open ------------------------------------------------------------------------------------
def test_inspection_opens_on_the_flagged_p03_package_with_the_discrepancy():
    at = AppTest.from_file(INSPECTION, default_timeout=90)
    at.session_state["lang"] = "en"
    at.run()
    demo.load_demo_portfolio(_store(at))
    at.session_state["selected_project"] = "P03"
    at.session_state[judges.INSPECTION_FOCUS_KEY] = "3.2"
    at.run()
    assert not at.exception
    assert at.selectbox(key="vi_project").value == "P03"
    assert at.selectbox(key="vi_package").value.wbs_code == "3.2"
    history = wide_tables(at)[-1]
    assert history and history[0]["Reported %"] == "80.0%" and history[0]["Visible % (AI)"] == "0.0%"
    assert history[0]["Discrepancy"] == "Yes"
def test_board_opens_the_ticket_ready_to_approve_and_approving_records_it():
    at = AppTest.from_file(BOARD, default_timeout=120)
    at.session_state["lang"] = "en"
    at.run()
    demo.load_demo_portfolio(_store(at))
    at.session_state[judges.BOARD_FOCUS_KEY] = "FF-10"
    at.run()
    assert not at.exception
    assert at.selectbox(key="board_project").value == "P03"
    board = at.session_state["deviation_board"]
    assert board["states"]["FF-10"].status == "ready"
    assert board["states"]["FF-10"].analysis.action == "verify_progress"
    assert any(b.key == "approve_FF-10" for b in at.button)                     # the dialog is open
    at.session_state[judges.BOARD_FOCUS_KEY] = "FF-10"
    at.button(key="approve_FF-10").click()
    at.run()
    assert at.session_state["deviation_board"]["states"]["FF-10"].status == "approved"
def test_board_without_a_focus_is_unchanged():
    at = AppTest.from_file(BOARD, default_timeout=120)
    at.run()
    demo.load_demo_portfolio(_store(at))
    at.run()
    assert not at.exception and at.selectbox(key="board_project").value == "All"
    assert not any(b.key == "approve_FF-10" for b in at.button)
# --- links ---------------------------------------------------------------------------------------------------------
def test_welcome_and_footer_link_to_the_page():
    assert 'chrome.PAGE_PATHS["judges"]' in (APP / "Home.py").read_text(encoding="utf-8")
    source = (APP / "chrome.py").read_text(encoding="utf-8")
    assert 'st.page_link(PAGE_PATHS["judges"]' in source
    for lang in i18n.LANGS:
        at = _app(str(APP / "pages" / "0_Dashboard.py"), lang)
        assert any(c.value == i18n.t("footer.judges", lang) for c in at.caption)      # AppTest page-link fallback
# --- claims and texts -----------------------------------------------------------------------------------------------
def test_the_thousand_tests_claim_is_true():
    out = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", "tests"],
                         cwd=ROOT, capture_output=True, text=True, timeout=600).stdout
    collected = len([line for line in out.splitlines() if "::" in line])
    assert collected >= 1000 and judges.TESTS_CLAIM == "1,000+"
def test_judges_strings_have_both_languages_with_the_same_placeholders():
    keys = [k for k in i18n.STRINGS if k.startswith("judges.")]
    assert len(keys) >= 20
    for k in keys:
        en, es = i18n.STRINGS[k]["en"], i18n.STRINGS[k]["es"]
        assert en != es and re.findall(r"\{(\w+)\}", en) == re.findall(r"\{(\w+)\}", es), k
def test_spanish_page_has_no_english_left():
    from src import i18n_audit
    at = _app(JUDGES, "es")
    texts = [re.sub(r"<[^>]+>", " ", m.value) for m in at.markdown if not m.value.lstrip().startswith("<style")] \
        + [b.label for b in at.button] + [c.value for c in at.caption]
    left = [x for x in texts if i18n_audit.find_untranslated(re.sub(r"[*]", "", x), "es",
                                                              ignore=("FF", "Fiscal Fantasma", "Kiro", "P03", "FF-10", "Top-3",
                                                                      "CPI", "SPI", "EAC", "BAC", "Flatline"))]
    assert left == [], left
