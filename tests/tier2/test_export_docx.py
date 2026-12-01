"""Task 19.7: the Word export (Requirement 42)."""
import pytest

from app.theme import PALETTE
from src import db, diagnosis, export, i18n, report
from tests.tier2.export_helpers import demo_store, docx_document, docx_text, make_report


@pytest.fixture(scope="module")
def store():
    s = demo_store("export-docx")
    yield s
    db.close_store("export-docx")


def _doc(store, key="P06", lang="en"):
    rep = make_report(store, key, lang)
    return rep, docx_document(export.render_docx(rep, PALETTE))


@pytest.mark.parametrize("lang", ("en", "es"))
def test_styled_title_and_one_heading_per_section_in_order(store, lang):
    rep, doc = _doc(store, "P06", lang)
    title = [p.text for p in doc.paragraphs if p.style.name == "Title"]
    assert title == [f"{i18n.t('export.report_title', lang)}: {rep.data.project_name} ({rep.data.project_key})"]
    headings = [p.text for p in doc.paragraphs if p.style.name == "Heading 1"]
    assert headings == [f"{i}. {report.HEADINGS[lang][k]}" for i, k in enumerate(report.SECTIONS, start=1)]


def test_the_traceability_table_follows_the_title(store):
    rep, doc = _doc(store)
    first = doc.tables[0]
    assert [c.text for c in first.rows[0].cells] == ["Field", "Value"]
    assert [(r.cells[0].text, r.cells[1].text) for r in first.rows[1:]] == export.trace_rows(rep.trace)
    body = [child.tag.split("}")[1] for child in doc.element.body]
    assert body.index("tbl") > 1 and body[0] == "p"                      # title and period come first


def test_tables_have_visible_borders_and_a_filled_header(store):
    _, doc = _doc(store)
    assert len(doc.tables) >= 4
    for table in doc.tables:
        assert table.style.name == "Table Grid"
        shade = table.rows[0].cells[0]._tc.xpath(".//w:shd")
        assert shade and shade[0].get(
            "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}fill") == PALETTE["border"].lstrip("#").upper()


def test_the_same_computed_values_and_text_as_the_displayed_report(store):
    rep, doc = _doc(store)
    text = docx_text(doc)
    d = rep.data
    for value in (d.eac, d.bac_current, d.bac_original, d.approved_total, d.pending_total):
        assert diagnosis.fmt_money(value, "en") in text
    assert diagnosis.fmt_index(d.cpi, "en") in text and diagnosis.fmt_index(d.spi, "en") in text
    assert rep.text.summary in text
    for p in d.top_packages:
        assert p.code in text and diagnosis.fmt_money(p.cv, "en") in text
    for u in d.unmatched:
        assert u.code in text
    numbered = [p.text for p in doc.paragraphs if p.style.name == "List Number"]
    assert numbered == rep.text.actions[:report.MAX_ACTIONS]


def test_header_and_footer(store):
    rep, doc = _doc(store)
    section = doc.sections[0]
    assert section.header.paragraphs[0].text == f"Frankenstein Fiscal · {rep.trace.scope_label}"
    footer = section.footer.paragraphs[0]
    assert "2026-12-01 10:05 (America/La_Paz" in footer.text and "Synthetic data" in footer.text
    assert "Page" in footer.text
    assert "PAGE" in footer._p.xml and "fldChar" in footer._p.xml           # a real page-number field


def test_a_non_synthetic_report_has_no_synthetic_label_in_the_footer(store):
    rep = make_report(store, "P06")
    from dataclasses import replace
    plain = replace(rep, trace=replace(rep.trace, synthetic=False))
    doc = docx_document(export.render_docx(plain, PALETTE))
    assert "Synthetic data" not in doc.sections[0].footer.paragraphs[0].text


def test_properties_name_the_author_and_a_report_without_data_is_refused(store):
    rep, doc = _doc(store)
    assert doc.core_properties.author == "Frankenstein Fiscal"
    with pytest.raises(ValueError):
        export.render_docx(report.SiteReport("# x", "template", "P01", None, None, "en"), PALETTE)
