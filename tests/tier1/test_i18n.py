"""Task 9.2: i18n_Dictionary and the page shell (menu, language toggle, friendly errors).
Requirements: 15.4-15.7, 15.9-15.11, 28.1-28.7
"""
from pathlib import Path
import pytest
from streamlit.testing.v1 import AppTest
from app import chrome
from src import i18n
ROOT = Path(__file__).resolve().parents[2]
EN_MENU = ["Welcome", "For Judges", "Dashboard", "Project Upload", "Semantic Match", "EVM Control",
           "Visual Inspection", "Progress Report", "Site Report", "EVM Guide", "The Stitches", "Deviation Board", "User Guide"]
ES_MENU = ["Bienvenida", "Para jueces", "Panel", "Carga de proyecto", "Match semántico", "Control EVM",
           "Inspección visual", "Parte de avance", "Reporte de obra", "Guía EVM", "Las Costuras", "Tablero de Desviaciones", "Guía de usuario"]
def test_every_key_has_a_non_empty_english_and_spanish_string():
    assert i18n.STRINGS
    for key, entry in i18n.STRINGS.items():
        assert set(entry) == {"en", "es"}, key
        assert entry["en"].strip() and entry["es"].strip(), key
def test_menu_labels_in_both_languages_and_order():
    assert [i18n.t(f"nav.{k}", "en") for k in i18n.PAGE_KEYS] == EN_MENU
    assert [i18n.t(f"nav.{k}", "es") for k in i18n.PAGE_KEYS] == ES_MENU
def test_english_is_the_default_and_unknown_inputs_do_not_raise():
    assert i18n.DEFAULT_LANG == "en"
    assert i18n.t("nav.dashboard") == "Dashboard"
    assert i18n.t("nav.dashboard", "fr") == "Dashboard"
    assert i18n.t("nav.dashboard", None) == "Dashboard"
    assert i18n.t("no.such.key", "es") == "no.such.key"
def test_placeholders_are_filled_and_never_raise():
    i18n._add({"test.fill": ("Hello {name}", "Hola {name}")})
    try:
        assert i18n.t("test.fill", "es", name="Ana") == "Hola Ana"
        assert i18n.t("test.fill", "en") == "Hello {name}"
    finally:
        del i18n.STRINGS["test.fill"]
def test_duplicate_keys_are_rejected():
    with pytest.raises(ValueError):
        i18n._add({"nav.dashboard": ("a", "b")})
def test_nav_items_cover_the_ten_pages_in_order_with_icons():
    assert [i.page_key for i in chrome.NAV_ITEMS] == list(i18n.PAGE_KEYS)
    assert all(i.icon.startswith(":material/") for i in chrome.NAV_ITEMS)
def test_tier1_pages_exist_and_have_english_file_names():
    names = {i.path for i in chrome.visible_nav_items()}
    assert {"Home.py", "pages/0_Dashboard.py", "pages/1_Project_Upload.py", "pages/2_Semantic_Match.py",
            "pages/3_EVM_Control.py", "pages/7_EVM_Guide.py", "pages/8_The_Stitches.py"} <= names
    for item in chrome.visible_nav_items():
        assert chrome.page_exists(item)
    for path in (ROOT / "app" / "pages").glob("*.py"):
        assert not any(w in path.name for w in ("Carga", "semantico", "Control", "Inspeccion",
                                                 "Parte", "Reporte")) or path.name == "3_EVM_Control.py"
def _shell_app():
    from app import chrome
    lang = chrome.page_setup("dashboard")
    with chrome.page_guard(lang):
        import streamlit as st
        st.write("body")
def _sidebar_text(at):
    return " ".join(m.value for m in at.sidebar.markdown)
def test_sidebar_shows_english_menu_by_default_then_spanish_on_toggle():
    at = AppTest.from_function(_shell_app, default_timeout=30).run()
    assert not at.exception
    assert at.session_state["lang"] == "en"
    text = _sidebar_text(at)
    shown = [i for i in chrome.visible_nav_items()]
    for item in shown:
        assert i18n.t(f"nav.{item.page_key}", "en") in text
        assert i18n.t(f"nav.{item.page_key}", "es") not in text or \
            i18n.t(f"nav.{item.page_key}", "es") == i18n.t(f"nav.{item.page_key}", "en")
    at.sidebar.radio(key="lang_choice").set_value("es").run()
    assert at.session_state["lang"] == "es"
    text = _sidebar_text(at)
    for item in shown:
        assert i18n.t(f"nav.{item.page_key}", "es") in text
    assert at.title[0].value == "Panel"
    at.sidebar.radio(key="lang_choice").set_value("en").run()
    assert at.title[0].value == "Dashboard"
def test_menu_hides_pages_that_do_not_exist(monkeypatch):
    monkeypatch.setattr(chrome, "page_exists", lambda item: item.page_key in ("dashboard", "evm_control"))
    assert [i.page_key for i in chrome.visible_nav_items()] == ["dashboard", "evm_control"]
def _failing_app():
    from app import chrome
    lang = chrome.page_setup("evm_control")
    with chrome.page_guard(lang):
        raise RuntimeError("secret internal detail")
def test_unexpected_exception_shows_friendly_message_without_a_stack_trace():
    at = AppTest.from_function(_failing_app, default_timeout=30).run()
    assert not at.exception                              # handled, not raised to the user
    assert len(at.error) == 1
    msg = at.error[0].value
    assert i18n.t("error.title", "en") in msg and "Reload the page" in msg
    assert "secret internal detail" not in msg and "Traceback" not in msg
def _stopping_app():
    import streamlit as st
    from app import chrome
    lang = chrome.page_setup("dashboard")
    with chrome.page_guard(lang):
        st.write("before")
        st.stop()
def test_st_stop_passes_through_the_guard():
    at = AppTest.from_function(_stopping_app, default_timeout=30).run()
    assert not at.exception and not at.error
def _empty_app():
    from app import chrome
    lang = chrome.page_setup("semantic_match")
    chrome.empty_state("Nothing here yet. Load the demo.", lang, link_path="pages/1_Project_Upload.py")
def test_empty_state_shows_the_message_and_the_next_action():
    at = AppTest.from_function(_empty_app, default_timeout=30).run()
    assert not at.exception
    assert any("Load the demo" in i.value for i in at.info)
