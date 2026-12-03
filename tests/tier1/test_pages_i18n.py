"""Task 9.3: Tier 1 pages use the i18n_Dictionary, the ghost tip and the demo label.
Requirements: 15.2, 15.5, 15.6, 15.8, 15.10-15.12, 28.2, 28.5, 30.8
"""
from pathlib import Path
import pytest
from streamlit.testing.v1 import AppTest
from app import chrome
from src import db, demo, i18n
from tests.helpers import PROFILE, wide_tables
APP = Path(__file__).resolve().parents[2] / "app"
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
def _run(page_key, lang="en", demo_loaded=True):
    at = AppTest.from_file(str(PAGES[page_key]), default_timeout=90)
    at.session_state["lang"] = lang
    at.session_state["profile"] = dict(PROFILE)
    at.run()
    if demo_loaded:
        store, _ = db.get_store(at.session_state["session_id"])
        demo.load_demo_portfolio(store)
        at.run()
    return at
def _texts(at):
    out = [e.value for e in at.markdown] + [e.value for e in at.caption] + \
          [e.value for e in at.subheader] + [e.value for e in at.title] + \
          [e.value for e in at.info] + [e.value for e in at.warning]
    out += [b.label for b in at.button] + [m.label for m in at.metric]
    return out
@pytest.mark.parametrize("page_key", list(PAGES))
def test_page_title_and_ghost_tip_in_english_by_default(page_key):
    at = _run(page_key)
    assert not at.exception
    assert at.title[0].value == i18n.t(f"nav.{page_key}", "en")
    tip = i18n.t(f"tip.{page_key}", "en")
    assert any(tip in e.value and "ff-tip" in e.value for e in at.markdown)
@pytest.mark.parametrize("page_key", list(PAGES))
def test_page_title_and_ghost_tip_in_spanish_after_the_toggle(page_key):
    at = _run(page_key, "es")
    assert not at.exception
    assert at.title[0].value == i18n.t(f"nav.{page_key}", "es")
    tip = i18n.t(f"tip.{page_key}", "es")
    assert any(tip in e.value for e in at.markdown)
@pytest.mark.parametrize("page_key", ["dashboard", "semantic_match", "evm_control"])
def test_synthetic_demo_label_is_shown_for_demo_data(page_key):
    at = _run(page_key)
    assert any(i18n.t("demo.label", "en") in c.value for c in at.caption)
    at_es = _run(page_key, "es")
    assert any(i18n.t("demo.label", "es") in c.value for c in at_es.caption)
@pytest.mark.parametrize("page_key", ["dashboard", "semantic_match", "evm_control"])
def test_no_demo_label_without_demo_data(page_key):
    at = _run(page_key, demo_loaded=False)
    assert not any(i18n.t("demo.label", "en") in c.value for c in at.caption)
def test_dashboard_in_spanish_translates_labels_but_keeps_spanish_synthetic_names():
    at = _run("dashboard", "es")
    cols = list(at.dataframe[0].value.columns)
    assert cols[:4] == ["Proyecto", "Nombre", "Tipo", "Estado"]
    assert "Vista de tabla" in [s.value for s in at.subheader]
    types = {str(v) for v in at.dataframe[0].value["Tipo"]}
    assert "Planta compresora" in types and "Compressor plant" not in types
    states = " ".join(str(v) for v in at.dataframe[0].value["Estado"])
    assert "Zombi" in states or "Vivo" in states or "Flatline" in states
    # synthetic project names stay as generated (Spanish) in both languages
    en_names = set(_run("dashboard", "en").dataframe[0].value["Name"])
    assert set(at.dataframe[0].value["Nombre"]) == en_names
def test_dashboard_in_english_uses_english_vocabulary_only():
    at = _run("dashboard")
    assert list(at.dataframe[0].value.columns)[:4] == ["Project", "Name", "Type", "State"]
    assert "Table view" in [s.value for s in at.subheader]
def test_upload_page_in_spanish():
    at = _run("project_upload", "es", demo_loaded=False)
    assert not at.exception
    assert [b.label for b in at.button if b.key == "load_demo"] == ["Cargar portafolio demo"]
    assert any(i18n.t("up.own_header", "es") == s.value for s in at.subheader)
    assert [u.label for u in at.get("file_uploader")][:2] == ["Archivo WBS", "Archivo CBS"]
def test_upload_page_demo_load_message_in_spanish():
    at = _run("project_upload", "es", demo_loaded=False)
    next(b for b in at.button if b.key == "load_demo").click().run()
    assert any("10 proyectos sintéticos" in s.value for s in at.success)
def test_match_page_in_spanish():
    at = _run("semantic_match", "es")
    assert not at.exception
    assert "Partidas de costo" in [s.value for s in at.subheader]
    assert "Cost items" not in [s.value for s in at.subheader]
    metrics = {m.label for m in at.metric}
    assert {"Confianza alta", "Revisar", "Sin asignar"} <= metrics
    header = wide_tables(at)[0][0]
    assert "Candidatos" in header and "Candidatos Top-3" not in header      # the Top-3 text moved to the dialog
def test_evm_page_in_spanish_keeps_acronyms_and_translates_labels():
    at = _run("evm_control", "es")
    at.session_state["selected_project"] = "P03"
    at.run()
    assert not at.exception
    labels = {m.label for m in at.metric}
    assert {"BAC (vigente)", "PV", "EV", "AC", "CPI", "SPI", "EAC", "Asignado a un paquete"} <= labels
    assert "Diagnóstico" in [s.value for s in at.subheader]
    assert "Avance del proyecto" in [s.value for s in at.subheader]
    fig = str(at.get("plotly_chart")[0].proto)
    assert "Planificado %" in fig and "Real %" in fig and "Fecha de corte" in fig
    next(r for r in at.radio if r.key == "evm_progress_view").set_value("cost").run()
    fig = str(at.get("plotly_chart")[0].proto)
    assert "valor planificado" in fig and "Fecha de corte" in fig
def test_empty_states_in_spanish_have_a_next_step():
    for key, text in (("dashboard", "hm.empty"), ("semantic_match", "mt.no_matches"),
                      ("evm_control", "ev.no_projects")):
        at = _run(key, "es", demo_loaded=False)
        assert any(i18n.t(text, "es") == i.value for i in at.info), key
def test_every_page_key_is_a_real_page_and_has_a_title_string():
    for key in PAGES:
        assert key in i18n.PAGE_KEYS and i18n.t(f"nav.{key}", "es")
    assert chrome.PAGE_PATHS["dashboard"] == "pages/0_Dashboard.py"
    assert chrome.PAGE_PATHS["welcome"] == "Home.py"
