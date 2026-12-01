"""Task 19.10: the four files of a Demo_Portfolio report open without errors and carry the whole Traceability_Block
(Requirement 44). Everything runs offline and without credentials."""
import pytest
from streamlit.testing.v1 import AppTest

from src import db, demo, export, i18n, profile, report
from tests.helpers import APP, PROFILE
from tests.tier2.export_helpers import all_formats, demo_store, make_report, unescape

PAGE = APP / "pages" / "6_Site_Report.py"


@pytest.fixture(scope="module")
def store():
    s = demo_store("export-verify")
    yield s
    db.close_store("export-verify")


@pytest.fixture(autouse=True)
def clean_pages():
    yield
    for sid in list(db._registry):
        if sid != "export-verify":
            db.close_store(sid)


@pytest.mark.parametrize("lang", ("en", "es"))
@pytest.mark.parametrize("key", ("P03", "P06"))
def test_each_format_contains_every_traceability_field(store, key, lang):
    rep = make_report(store, key, lang, profile=profile.Profile("Zelda Quill", "cost_controller"))
    texts = all_formats(rep)                                    # builds and reopens the xlsx and the docx
    rows = export.trace_rows(rep.trace)
    assert len(rows) == 8
    for label, value in rows:
        assert f"| {label} | {value} |" in texts["md"]
        for fmt in ("html", "xlsx", "docx"):
            body = unescape(texts[fmt]) if fmt == "html" else texts[fmt]
            assert label in body and value in body, (fmt, label)
    assert dict(rows)[i18n.t("export.generated_by", lang)] == "Zelda Quill"
    assert "Zelda" in texts["docx"] and "Zelda" in texts["xlsx"]


def test_guest_falls_back_to_the_app_name_in_all_four_files(store):
    for prof in (None, profile.GUEST):
        rep = make_report(store, "P06", profile=prof)
        for fmt, body in all_formats(rep).items():
            assert "Frankenstein Fiscal" in body and "Guest" not in body, fmt


def test_a_template_report_says_no_model_was_used_in_all_four_files(store):
    from datetime import date
    rep = make_report(store, "P06", period_end=date(2026, 12, 7))
    assert rep.source == "template"
    for fmt, body in all_formats(rep).items():
        assert "No AI model used (template report)" in unescape(body), fmt


def test_a_missing_commit_still_exports_all_four_files(store):
    rep = make_report(store, "P06", commit=None)
    for fmt, body in all_formats(rep).items():
        assert export.config.APP_VERSION in body, fmt
        assert "abc1234" not in body


def test_the_synthetic_label_is_in_every_file_for_the_demo_portfolio(store):
    for fmt, body in all_formats(make_report(store, "P03")).items():
        assert "Synthetic data" in body, fmt


# --- the page -----------------------------------------------------------------------------------------------------------

def _generated(lang="en"):
    at = AppTest.from_file(str(PAGE), default_timeout=90)
    at.session_state["lang"] = lang
    at.session_state["profile"] = dict(PROFILE)
    at.run()
    demo.load_demo_portfolio(db.get_store(at.session_state["session_id"])[0])
    at.run()
    at.button(key="sr_generate").click().run()
    return at


@pytest.mark.parametrize("lang", ("en", "es"))
def test_the_page_offers_four_downloads_in_both_languages(lang):
    at = _generated(lang)
    assert not at.exception and not at.error
    buttons = at.get("download_button")
    labels = [b.proto.label for b in buttons]
    assert labels == [i18n.t(k, lang) for k in ("sr.download_md", "sr.download_html", "sr.download_xlsx",
                                                   "sr.download_docx")]
    assert len(buttons) == 4
    text = " ".join(m.value for m in at.markdown)
    assert i18n.t("export.generated_by", lang) in text and "Tester" in text      # the profile name, not Guest


def test_a_failing_excel_builder_gives_a_friendly_message_and_keeps_markdown_and_html(monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("disk full /secret/path")
    monkeypatch.setattr(export, "render_xlsx", boom)
    at = _generated()
    assert not at.exception
    assert [b.proto.label for b in at.get("download_button")] == ["Download Markdown", "Download HTML"]
    assert any(i18n.t("sr.export_failed", "en") == w.value for w in at.warning)
    assert not any("secret/path" in e.value for e in at.error)               # no raw error text for the user


def test_files_are_named_with_the_project_id_and_the_period(store):
    rep = make_report(store, "P06")
    assert rep.file_stem == "site_report_P06_2026-11-24_2026-11-30"
    assert [f"{rep.file_stem}.{ext}" for ext in ("md", "html", "xlsx", "docx")][2:] == [
        "site_report_P06_2026-11-24_2026-11-30.xlsx", "site_report_P06_2026-11-24_2026-11-30.docx"]
    assert export.XLSX_MIME.endswith("spreadsheetml.sheet") and export.DOCX_MIME.endswith("wordprocessingml.document")
