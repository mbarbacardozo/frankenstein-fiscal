"""Shared helpers of the export tests: a fixed clock, demo reports and a way to read every format back."""
import io
import re
from datetime import datetime, timezone

from app.theme import PALETTE
from src import db, demo, detail, export, report

NOW = datetime(2026, 12, 1, 14, 5, tzinfo=timezone.utc)          # 10:05 in America/La_Paz (UTC-04:00)


def demo_store(name="export-tests"):
    store = db.get_store(name)[0]
    demo.load_demo_portfolio(store)
    return store


def make_report(store, project_key="P06", lang="en", **kw):
    project = detail.find_project(store, project_key)
    kw.setdefault("demo_mode", True)
    kw.setdefault("now", NOW)
    kw.setdefault("commit", "abc1234")
    return report.generate_site_report(store, project, lang, **kw)


def xlsx_workbook(blob: bytes):
    from openpyxl import load_workbook
    return load_workbook(io.BytesIO(blob))


def docx_document(blob: bytes):
    from docx import Document
    return Document(io.BytesIO(blob))


def sheet_pairs(ws) -> dict[str, object]:
    """Column A to column B of a sheet, for the label / value tables of the Summary sheet."""
    return {str(r[0].value): r[1].value for r in ws.iter_rows(min_row=1) if r[0].value is not None and len(r) > 1}


def docx_text(doc) -> str:
    parts = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            parts += [c.text for c in row.cells]
    for section in doc.sections:
        parts += [p.text for p in section.header.paragraphs] + [p.text for p in section.footer.paragraphs]
    return "\n".join(parts)


def all_formats(rep) -> dict[str, str]:
    """Readable text of the four formats of one report."""
    doc = docx_document(export.render_docx(rep, PALETTE))
    wb = xlsx_workbook(export.render_xlsx(rep, PALETTE))
    xlsx = "\n".join(str(c.value) for ws in wb for row in ws.iter_rows() for c in row if c.value is not None)
    return {"md": report.render_markdown(rep), "html": report.render_html(rep), "xlsx": xlsx,
            "docx": docx_text(doc)}


def unescape(text: str) -> str:
    import html
    return html.unescape(re.sub(r"<[^>]+>", " ", text))
