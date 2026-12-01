"""Task 9.6: Session_Profile rules and the profile card, header and Guest skip.
Requirements: 29.1-29.9
"""
import pytest
from hypothesis import given, strategies as st
from streamlit.testing.v1 import AppTest
from app import chrome
from src import db, profile as pr
from tests.helpers import APP, HOME, home_app
@pytest.fixture(autouse=True)
def clean_registry():
    for sid in list(db._registry):
        db.close_store(sid)
    yield
    for sid in list(db._registry):
        db.close_store(sid)
# --- pure rules -----------------------------------------------------------------------------
def test_valid_profile_is_trimmed_and_collapsed():
    profile, fields = pr.validate_profile("  Ana   Maria \t", "cost_controller")
    assert fields == [] and profile == pr.Profile("Ana Maria", "cost_controller")
@pytest.mark.parametrize("name,role,expected", [
    ("", "project_manager", ["name"]),
    ("   ", "project_manager", ["name"]),
    ("x" * 31, "project_manager", ["name"]),
    ("Ana", None, ["role"]),
    ("Ana", "ceo", ["role"]),
    ("", None, ["name", "role"]),
    ("\x00\x07", "field_inspector", ["name"]),
])
def test_invalid_profiles_name_the_fields_to_fix(name, role, expected):
    profile, fields = pr.validate_profile(name, role)
    assert profile is None and fields == expected
def test_name_length_boundaries():
    assert pr.validate_profile("x" * 30, "field_inspector")[0] is not None
    assert pr.validate_profile("x" * 31, "field_inspector")[0] is None
def test_control_characters_are_removed():
    profile, _ = pr.validate_profile("An\x00a\nB", "field_inspector")
    assert profile.name == "An a B"
def test_the_three_roles():
    assert pr.ROLES == ("project_manager", "field_inspector", "cost_controller")
@pytest.mark.parametrize("name,expected", [
    ("Ana Maria Lopez", "AM"), ("guest", "G"), ("Guest", "G"), ("ana", "A"),
    ("  maria   jose ", "MJ"), ("<b>x</b>", "B"), ("!!! ???", "G"), ("", "G"),
    ("juan-carlos perez", "JP"),
])
def test_initials(name, expected):
    assert pr.initials(name) == expected
def test_reported_by_defaults_to_guest():
    assert pr.reported_by(None) == ("Guest", None)
    assert pr.reported_by(pr.GUEST) == ("Guest", None)
    assert pr.reported_by(pr.Profile("Ana", "field_inspector")) == ("Ana", "field_inspector")
def test_from_state_never_raises_on_bad_values():
    for bad in (None, 5, "x", [], {}, {"name": "A"}, {"name": "A", "role": "boss"},
                {"name": "x" * 99, "role": "project_manager"}):
        assert pr.from_state(bad) is None
    assert pr.from_state({"name": "Guest", "role": None}) == pr.GUEST
    assert pr.from_state(pr.to_state(pr.Profile("Ana", "cost_controller"))) == \
        pr.Profile("Ana", "cost_controller")
@given(st.text(max_size=80), st.sampled_from(list(pr.ROLES) + [None, "x"]))
def test_property_validation_and_initials(name, role):
    profile, fields = pr.validate_profile(name, role)
    cleaned = pr.clean_name(name)
    ok = 1 <= len(cleaned) <= 30 and role in pr.ROLES
    assert (profile is not None) == ok
    assert (not fields) == ok
    if profile:
        assert profile.name == cleaned == profile.name.strip()
        assert not any(ord(c) < 32 for c in profile.name)
    ini = pr.initials(name)
    assert 1 <= len(ini) <= 2
# --- profile card, header, skip -----------------------------------------------------------------
def _first_visit():
    at = home_app(profile=False).run()
    assert not at.exception
    return at
def test_first_visit_shows_an_optional_profile_card_and_never_blocks_the_dashboard():
    at = _first_visit()
    assert any("Who is haunting today?" in e.label for e in at.expander)
    assert at.text_input(key="profile_name").label == "Display name"
    role = at.selectbox(key="profile_role")
    assert role.value is None and role.options == ["Project Manager", "Field Inspector", "Cost Controller"]
    labels = [b.label for b in at.button]
    assert "Continue" in labels and "Skip as Guest" in labels
    assert at.info                                               # the dashboard body rendered: nothing is gated
    assert "profile" not in at.session_state
def test_skip_as_guest_is_one_click_and_shows_the_dashboard():
    at = _first_visit()
    next(b for b in at.button if b.label == "Skip as Guest").click().run()
    assert not at.exception
    assert at.session_state["profile"] == {"name": "Guest", "role": None}
    text = " ".join(m.value for m in at.markdown)
    assert "Welcome back, Guest" in text and ">G<" in text
    assert any("crypt is empty" in i.value for i in at.info)         # dashboard body rendered
def test_continue_with_valid_name_and_role_sets_the_profile():
    at = _first_visit()
    at.text_input(key="profile_name").set_value("Ana Maria Lopez")
    at.selectbox(key="profile_role").select("field_inspector")
    next(b for b in at.button if b.label == "Continue").click().run()
    assert at.session_state["profile"] == {"name": "Ana Maria Lopez", "role": "field_inspector"}
    text = " ".join(m.value for m in at.markdown)
    assert "Welcome back, Ana Maria Lopez" in text and ">AM<" in text and "Field Inspector" in text
@pytest.mark.parametrize("name,role,message", [
    ("", "project_manager", "Enter a display name"),
    ("Ana", None, "Choose a role"),
])
def test_continue_with_bad_input_explains_and_offers_skip(name, role, message):
    at = _first_visit()
    at.text_input(key="profile_name").set_value(name)
    if role:
        at.selectbox(key="profile_role").select(role)
    next(b for b in at.button if b.label == "Continue").click().run()
    assert "profile" not in at.session_state
    assert any(message in e.value and "Skip as Guest" in e.value for e in at.error)
def test_name_is_html_escaped_in_the_header():
    at = home_app(profile=False)
    at.session_state["profile"] = {"name": "<b>x</b>", "role": "cost_controller"}
    at.run()
    text = " ".join(m.value for m in at.markdown)
    assert "<b>x</b>" not in text and "&lt;b&gt;x&lt;/b&gt;" in text
def test_change_profile_returns_to_the_card():
    at = home_app().run()
    assert any("Welcome back, Tester" in m.value for m in at.markdown)
    next(b for b in at.button if b.key == "change_profile").click().run()
    assert "profile" not in at.session_state
    assert any("Who is haunting today?" in e.label for e in at.expander)
    assert at.info                                               # still not blocked
def test_header_in_spanish():
    at = home_app(lang="es").run()
    text = " ".join(m.value for m in at.markdown)
    assert "Bienvenido de nuevo, Tester" in text and "Gerente de proyecto" in text
def test_other_pages_work_without_a_profile_and_show_no_header():
    for path in ("pages/1_Project_Upload.py", "pages/2_Semantic_Match.py", "pages/3_EVM_Control.py"):
        at = AppTest.from_file(str(APP / path), default_timeout=60).run()
        assert not at.exception, path
        assert not any("Welcome back" in m.value for m in at.markdown)
        assert "profile" not in at.session_state
def test_other_pages_show_the_header_when_a_profile_exists():
    at = AppTest.from_file(str(APP / "pages" / "1_Project_Upload.py"), default_timeout=60)
    at.session_state["profile"] = {"name": "Ana", "role": "project_manager"}
    at.run()
    assert any("Welcome back, Ana" in m.value for m in at.markdown)
def test_current_profile_is_guest_when_nothing_was_chosen():
    def app():
        from app import chrome
        import streamlit as st
        st.write(chrome.current_profile().name)
    at = AppTest.from_function(app).run()
    assert at.markdown[0].value == "Guest"
def test_a_new_session_starts_without_a_profile_and_the_store_holds_none():
    a = home_app(profile=False).run()
    assert "profile" not in a.session_state
    store, _ = db.get_store(a.session_state["session_id"])
    tables = [r[0] for r in store.conn.execute("select name from sqlite_master where type='table'")] \
        if hasattr(store, "conn") else []
    assert not any("profile" in name.lower() for name in tables)
