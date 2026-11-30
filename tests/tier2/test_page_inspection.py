"""Task 12.4: the Visual Inspection page renders in EN and ES and shows the check result."""
from pathlib import Path
import pytest
from streamlit.testing.v1 import AppTest
from src import db, demo, i18n, llm
from tests.helpers import PROFILE

PAGE = Path(__file__).resolve().parents[2] / "app" / "pages" / "4_Visual_Inspection.py"


@pytest.fixture(autouse=True)
def clean_registry():
    for sid in list(db._registry):
        db.close_store(sid)
    yield
    for sid in list(db._registry):
        db.close_store(sid)


def _open(lang="en"):
    at = AppTest.from_file(str(PAGE), default_timeout=90)
    at.session_state["lang"] = lang
    at.session_state["profile"] = dict(PROFILE)
    at.run()
    demo.load_demo_portfolio(db.get_store(at.session_state["session_id"])[0])
    at.run()
    return at


def _select_p03(at):
    at.selectbox(key="vi_project").select("P03").run()
    pkg = next(w for w in at.selectbox(key="vi_package").options if "3.2 " in w)
    at.selectbox(key="vi_package").select_index(at.selectbox(key="vi_package").options.index(pkg)).run()
    assert at.radio(key="vi_source::P03::3.2").value == "demo"


@pytest.mark.parametrize("lang", ["en", "es"])
def test_page_renders_with_title_and_tip(lang):
    at = _open(lang)
    assert not at.exception
    assert at.title[0].value == i18n.t("nav.visual_inspection", lang)
    assert any(i18n.t("tip.visual_inspection", lang) in e.value for e in at.markdown)


def test_empty_state_without_projects():
    at = AppTest.from_file(str(PAGE), default_timeout=60)
    at.session_state["profile"] = dict(PROFILE)
    at.run()
    assert not at.exception
    assert any(i18n.t("vi.no_projects", "en") == e.value for e in at.info)


def test_live_check_of_the_demo_photo_shows_ai_and_human_values(monkeypatch):
    monkeypatch.setattr(llm, "analyze_image", lambda img, prompt: llm.LLMVisionResult(
        visible_progress=10, description="open trench", model_id="m1", provider="gemini"))
    at = _open()
    _select_p03(at)
    at.checkbox(key="vi_live").check().run()
    at.button(key="vi_analyze").click().run()
    assert not at.exception
    labels = {m.label: m.value for m in at.metric}
    assert labels[i18n.t("vi.visible_ai", "en")] == "10.0%"
    assert labels[i18n.t("vi.visible_truth", "en")] == "5.0%"
    assert labels[i18n.t("vi.reported", "en")] == "80.0%"
    assert any("Discrepancy" in e.value for e in at.error)
    assert any(i18n.t("demo.label", "en") in c.value for c in at.caption)


def test_failed_check_shows_a_retry_message(monkeypatch):
    def boom(img, prompt):
        raise llm.LLMCallError("down")
    monkeypatch.setattr(llm, "analyze_image", boom)
    at = _open()
    _select_p03(at)
    at.checkbox(key="vi_live").check().run()
    at.button(key="vi_analyze").click().run()
    assert any(i18n.t("vi.msg_failed", "en") == w.value for w in at.warning)
