"""Task 14.2: the Site Report page shows the report and offers both downloads."""
from pathlib import Path
import pytest
from streamlit.testing.v1 import AppTest
from src import db, demo, i18n, report
from tests.helpers import PROFILE

PAGE = Path(__file__).resolve().parents[2] / "app" / "pages" / "6_Site_Report.py"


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


@pytest.mark.parametrize("lang", ["en", "es"])
def test_renders_title_tip_and_hint(lang):
    at = _open(lang)
    assert not at.exception
    assert at.title[0].value == i18n.t("nav.site_report", lang)
    assert any(i18n.t("tip.site_report", lang) in e.value for e in at.markdown)
    assert any(i18n.t("sr.hint", lang) == c.value for c in at.caption)


def test_generate_shows_sections_prepared_by_and_footer():
    at = _open()
    at.button(key="sr_generate").click().run()
    assert not at.exception
    text = "\n".join(m.value for m in at.markdown)
    for i, h in enumerate(report.HEADINGS["en"].values(), start=1):
        assert f"{i}. {h}" in text
    assert f"Prepared by {PROFILE['name']}" in text
    assert report.DEMO_FOOTER in text
    cached = i18n.t("sr.src_cache", "en", who="").strip()
    # either the shipped cached report or, when the cache is missing or stale, the template notice
    assert at.warning or any(c.value.startswith(cached) for c in at.caption)


def test_empty_state_without_projects():
    at = AppTest.from_file(str(PAGE), default_timeout=60)
    at.session_state["profile"] = dict(PROFILE)
    at.run()
    assert not at.exception and any(i18n.t("sr.no_projects", "en") == e.value for e in at.info)
