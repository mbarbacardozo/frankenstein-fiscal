"""Task 7.10: project type labels and the Home empty-state button.
Requirements: 2.9, 2.10, 10.9, 11.9
"""
from pathlib import Path
import pytest
from streamlit.testing.v1 import AppTest
from app import ui_helpers as ui
from src import db, demo
HOME = str(Path(__file__).resolve().parents[2] / "app" / "Home.py")
@pytest.fixture(autouse=True)
def clean_registry():
    for sid in list(db._registry):
        db.close_store(sid)
    yield
    for sid in list(db._registry):
        db.close_store(sid)
def test_known_types_use_the_glossary_labels():
    assert ui.project_type_label("compressor_plant") == "Compressor plant"
    assert ui.project_type_label("separation_battery") == "Separation battery"
    assert ui.project_type_label("pipeline") == "Pipeline"
    assert ui.project_type_label("flowline") == "Flowline"
    assert ui.project_type_label("well_pad") == "Well pad"
def test_unknown_type_is_humanized():
    assert ui.project_type_label("tank_farm") == "Tank farm"
    assert ui.project_type_label("") == ""
def test_demo_types_never_show_an_underscore():
    types = {"pipeline", "compressor_plant", "flowline", "separation_battery"}
    assert all("_" not in ui.project_type_label(t) for t in types)
def test_button_condition_only_for_empty_store():
    assert ui.show_load_demo_button(0) is True
    assert ui.show_load_demo_button(1) is False
    assert ui.show_load_demo_button(10) is False
def test_home_shows_button_when_empty_and_loads_dashboard_in_one_click():
    at = AppTest.from_file(HOME, default_timeout=60).run()
    assert not at.exception
    buttons = [b for b in at.button if b.key == "home_load_demo"]
    assert [b.label for b in buttons] == ["Load demo portfolio"]
    buttons[0].click().run()
    assert not at.exception
    assert not [b for b in at.button if b.key == "home_load_demo"]
    types = [str(v) for v in at.dataframe[0].value["Type"]]
    assert "Compressor plant" in types
    assert not any("_" in t for t in types)
def test_home_hides_button_when_projects_exist():
    at = AppTest.from_file(HOME, default_timeout=60).run()
    store, _ = db.get_store(at.session_state["session_id"])
    demo.load_demo_portfolio(store)
    at.run()
    assert not [b for b in at.button if b.key == "home_load_demo"]
