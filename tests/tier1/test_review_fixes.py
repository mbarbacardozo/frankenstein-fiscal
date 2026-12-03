"""Live-review fixes: photo package in the diagnosis, EAC-based TCPI, single-metric alert reasons,
chat actions, and the For Judges package code before the portfolio is loaded."""
import json
from pathlib import Path
import pytest
from src import alerts, chat, db, demo, diagnosis, evm, judges
from src.i18n import t
ROOT = Path(__file__).resolve().parents[2]
@pytest.fixture(scope="module")
def store():
    s, _ = db.get_store("review-fixes")
    demo.load_demo_portfolio(s)
    yield s
    db.close_store("review-fixes")
@pytest.fixture(scope="module")
def p03(store):
    return next(p for p in db.list_projects(store) if p.project_id == "P03")
# --- 2. photo evidence ---------------------------------------------------------------------------------------
def test_p03_context_keeps_photo_package_apart_from_driver(store, p03):
    c = diagnosis.context_for_project(store, p03)
    assert c["photo"] == {"code": "3.2", "reported": 80.0, "visible": 0.0, "gap": 80.0}
    assert c["driver"]["code"] == "3.1"
    prompt = diagnosis.build_prompt(c, "en")
    assert "Photo evidence, package 3.2 only" in prompt and "never with the variance driver" in prompt
def test_photo_validator_requires_photo_package(store, p03):
    c = diagnosis.context_for_project(store, p03)
    assert diagnosis.validate_photo_package("Package 3.2 reports 80% but the photo shows 0%.", c)
    assert not diagnosis.validate_photo_package("The photo gap hits package 3.1 (98% reported vs 80%).", c)
    assert not diagnosis.validate_photo_package("The photo shows 0% against 80% reported.", c)    # no code
    assert not diagnosis.validate_photo_package("Photo of packages 3.1 and 3.2 shows 0%.", c)
    assert diagnosis.validate_photo_package("Package 3.1 drives the variance. Audit it.", c)      # no photo mention
def test_bad_llm_text_falls_back_to_template(store, p03, monkeypatch):
    c = diagnosis.context_for_project(store, p03)
    bad = ("Flatline, CPI 0.78. The photo gap of 80% in package 3.1 (reported 80%, visible 0%). "
           "Audit package 3.1.")
    monkeypatch.setattr(diagnosis.llm, "generate_text", lambda *a, **k: bad)
    r = diagnosis.generate_diagnosis(c, "en", project_key="P03", demo_mode=False)
    assert r.source == "template" and "package 3.2" in r.text
def test_shipped_diagnoses_cite_the_photo_with_its_package(store, p03):
    c = diagnosis.context_for_project(store, p03)
    data = json.loads((ROOT / "data/synthetic/cache/diagnoses.json").read_text(encoding="utf-8"))
    for lang in ("en", "es"):
        text = data["P03"][lang]["text"]
        assert diagnosis.validate_photo_package(text, c) and diagnosis.validate_numbers(text, c)
# --- 3. TCPI -------------------------------------------------------------------------------------------------
def test_tcpi_eac_hand_computed():
    assert evm.tcpi_eac(1000, 600, 1200, 1500) == pytest.approx(400 / 300)
    assert evm.tcpi_eac(1000, 600, 900, 900) is None and evm.tcpi_eac(1000, 600, 900, None) is None
    assert evm.within_bac_achievable(1000, 999) and not evm.within_bac_achievable(1000, 1000)
    assert not evm.within_bac_achievable(1000, 1200)
def test_tcpi_texts_exist_in_both_languages():
    for lang in ("en", "es"):
        assert t("ev.tcpi_not_achievable", lang) and t("help.tcpi_eac", lang) and t("help.tcpi_not_achievable", lang)
        assert "EAC - AC" in t("guide.tcpi.read", lang)
    assert t("ev.tcpi_not_achievable", "en") == "Not achievable within BAC"
# --- 4. alert reasons ----------------------------------------------------------------------------------------
def test_alert_reason_names_only_the_breaching_metric():
    a = alerts.classify_alert(1.0, 0.78, 1.01, 100.0, 100.0)
    assert alerts.reason_texts(a, 0.78, 1.01, 100.0, 100.0, "en") == ["CPI 0.78 is below 0.85 (Critical)."]
    es = alerts.reason_texts(a, 0.78, 1.01, 100.0, 100.0, "es")
    assert es == ["CPI 0.78 está por debajo de 0.85 (Crítico)."]
    both = alerts.classify_alert(0.0, 0.70, 0.60, 100.0, 100.0)
    texts = alerts.reason_texts(both, 0.70, 0.60, 100.0, 100.0, "en")
    assert texts == ["CPI 0.70 is below 0.85 (Critical).", "SPI 0.60 is below 0.85 (Critical)."]
    assert not any(" or " in x for x in texts)
# --- 5. chat -------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("lang,question", [("en", "What should I do about P03?"), ("es", "¿Qué debo hacer con P03?")])
def test_chat_action_includes_alert_action_and_photo_package(store, lang, question):
    ctx = chat.context_from_store(store, lang)
    a = chat.answer_question(question, ctx)
    assert a.intent == "action"
    p03 = ctx.project(3)
    assert p03.action and p03.action in a.text
    assert "3.2" in a.text and "80" in a.text
    assert "ACTIONS:" in ctx.text_for(question)
def test_chat_non_action_question_has_no_actions_block(store):
    ctx = chat.context_from_store(store, "en")
    assert "ACTIONS:" not in ctx.text_for("How is P03?")
def test_floating_popover_is_skipped_when_chat_opens():
    from streamlit.testing.v1 import AppTest
    from tests.helpers import home_app
    at = home_app()
    at.run()
    at.session_state["chat_open"] = True
    at.run()
    assert not at.exception
# --- 6. For Judges -------------------------------------------------------------------------------------------
def test_judges_photo_package_before_the_portfolio_is_loaded():
    empty, _ = db.get_store("review-empty")
    try:
        assert judges.display_package(empty) == "3.2"
    finally:
        db.close_store("review-empty")
