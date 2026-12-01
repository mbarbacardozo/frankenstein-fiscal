"""Task 13.2: the Progress Report page saves a report, shows the state and the history."""
from datetime import date
from pathlib import Path
import pytest
from streamlit.testing.v1 import AppTest
from src import db, demo, i18n
from tests.helpers import PROFILE, wide_tables

PAGE = Path(__file__).resolve().parents[2] / "app" / "pages" / "5_Progress_Report.py"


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


def _save(at, lang="en"):
    next(b for b in at.button if b.label == i18n.t("pr.save", lang)).click().run()


@pytest.mark.parametrize("lang", ["en", "es"])
def test_renders_with_title_tip_and_form(lang):
    at = _open(lang)
    assert not at.exception
    assert at.title[0].value == i18n.t("nav.progress_report", lang)
    assert any(i18n.t("tip.progress_report", lang) in e.value for e in at.markdown)
    assert any(b.label == i18n.t("pr.save", lang) for b in at.button)


def test_save_shows_state_and_history_with_reporter():
    at = _open()
    at.number_input(key="pr_percent").set_value(88.0)
    at.text_area(key="pr_comment").set_value("Backfill started")
    _save(at)
    assert not at.exception and not at.error
    assert any("Report saved" in e.value for e in at.success)
    assert any("New project state" in e.value for e in at.markdown)
    assert wide_tables(at), "history table is shown"
    row = wide_tables(at)[-1][0]
    assert row[i18n.t("pr.col_comment", "en")] == "Backfill started"
    assert PROFILE["name"] in row[i18n.t("pr.col_by", "en")]
    assert not at.button  or all("delete" not in b.label.lower() for b in at.button)


def test_date_rule_error_shows_both_dates_and_stores_nothing():
    at = _open()
    at.date_input(key="pr_date").set_value(date(2026, 11, 30))
    at.number_input(key="pr_percent").set_value(50.0)
    _save(at)
    assert any("2026-11-30" in e.value and "after" in e.value for e in at.error)
    store = db.get_store(at.session_state["session_id"])[0]
    assert db.list_progress_reports(store) == []


def test_missing_percent_names_the_field():
    at = _open()
    _save(at)
    assert any("percent complete" in e.value for e in at.error)
