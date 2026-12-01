"""Task 9.8: Ghost_Tips and the footer.
Requirements: 31.1-31.4, 15.2
"""
import re
from pathlib import Path
import pytest
from streamlit.testing.v1 import AppTest
from src import config, db, demo, i18n
from tests.helpers import APP, PROFILE
ROOT = APP.parent
PAGES = {
    "dashboard": APP / "pages" / "0_Dashboard.py",
    "project_upload": APP / "pages" / "1_Project_Upload.py",
    "semantic_match": APP / "pages" / "2_Semantic_Match.py",
    "evm_control": APP / "pages" / "3_EVM_Control.py",
}
@pytest.fixture(autouse=True)
def clean_registry():
    for sid in list(db._registry):
        db.close_store(sid)
    yield
    for sid in list(db._registry):
        db.close_store(sid)
@pytest.mark.parametrize("lang", i18n.LANGS)
@pytest.mark.parametrize("page_key", i18n.PAGE_KEYS)
def test_every_page_has_a_short_tip_without_digits(page_key, lang):
    tip = i18n.t(f"tip.{page_key}", lang)
    assert tip != f"tip.{page_key}"
    assert 0 < len(tip) <= 140
    assert not re.search(r"\d", tip)
def test_tips_exist_only_for_known_pages():
    keys = {k.split(".", 1)[1] for k in i18n.STRINGS if k.startswith("tip.")}
    assert keys == set(i18n.PAGE_KEYS)
def test_license_name_matches_the_license_file():
    text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert config.LICENSE_NAME == "AGPL-3.0"
    assert "AFFERO GENERAL PUBLIC LICENSE" in text and "Version 3" in text
def _run(page_key, lang, demo_loaded):
    at = AppTest.from_file(str(PAGES[page_key]), default_timeout=90)
    at.session_state["lang"] = lang
    at.session_state["profile"] = dict(PROFILE)
    at.run()
    if demo_loaded:
        store, _ = db.get_store(at.session_state["session_id"])
        demo.load_demo_portfolio(store)
        at.run()
    return at
def _footer(at):
    found = [m.value for m in at.markdown if m.value.startswith("<div class='ff-footer'>")]
    assert len(found) == 1
    return found[0]
@pytest.mark.parametrize("demo_loaded", [False, True])
@pytest.mark.parametrize("page_key", list(PAGES))
def test_footer_on_every_page_in_english(page_key, demo_loaded):
    footer = _footer(_run(page_key, "en", demo_loaded))
    assert "Built with Kiro" in footer and "AGPL-3.0" in footer
@pytest.mark.parametrize("page_key", list(PAGES))
def test_footer_in_spanish(page_key):
    footer = _footer(_run(page_key, "es", True))
    assert "Hecho con Kiro" in footer and "AGPL-3.0" in footer and "Built with" not in footer
def test_footer_also_shows_after_an_empty_state_stop():
    at = _run("evm_control", "en", False)          # no projects: the page calls st.stop()
    assert any("No projects to inspect" in i.value for i in at.info)
    assert "Built with Kiro" in _footer(at)
def test_footer_shows_after_a_friendly_error():
    def app():
        from app import chrome
        lang = chrome.page_setup("dashboard")
        with chrome.page_guard(lang):
            raise RuntimeError("boom")
    at = AppTest.from_function(app, default_timeout=30).run()
    assert at.error and "Built with Kiro" in _footer(at)
def test_footer_shows_on_the_profile_card_screen_too():
    at = AppTest.from_file(str(PAGES["dashboard"]), default_timeout=60).run()
    assert "Built with Kiro" in _footer(at)
def test_tip_is_the_first_block_after_the_title():
    at = _run("dashboard", "en", False)
    tips = [m.value for m in at.markdown if "ff-tip" in m.value and m.value.startswith("<div")]
    assert len(tips) == 1 and i18n.t("tip.dashboard", "en") in tips[0]
