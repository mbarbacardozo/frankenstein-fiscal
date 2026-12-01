"""Task 19.5: the Excel export (Requirement 41)."""
import pytest

from app.theme import PALETTE
from src import db, export, i18n, report
from tests.tier2.export_helpers import demo_store, make_report, sheet_pairs, xlsx_workbook


@pytest.fixture(scope="module")
def store():
    s = demo_store("export-xlsx")
    yield s
    db.close_store("export-xlsx")


def _book(store, key="P06", lang="en"):
    rep = make_report(store, key, lang)
    return rep, xlsx_workbook(export.render_xlsx(rep, PALETTE))


@pytest.mark.parametrize("lang", ("en", "es"))
def test_summary_sheet_plus_one_sheet_per_section_in_the_report_language(store, lang):
    _, wb = _book(store, "P06", lang)
    expected = [i18n.t("export.sheet_summary", lang)] + [report.HEADINGS[lang][k] for k in report.SECTIONS[1:]]
    assert wb.sheetnames == expected
    assert all(len(name) <= 31 for name in wb.sheetnames)


def test_the_summary_sheet_holds_the_traceability_rows_and_the_computed_metrics(store):
    rep, wb = _book(store)
    pairs = sheet_pairs(wb["Summary"])
    for label, value in export.trace_rows(rep.trace):
        assert pairs[label] == value
    d = rep.data
    assert pairs["EAC (USD)"] == pytest.approx(d.eac) and pairs["BAC current (USD)"] == pytest.approx(d.bac_current)
    assert pairs["BAC original (USD)"] == pytest.approx(d.bac_original)
    assert pairs["Approved change orders (USD)"] == pytest.approx(d.approved_total)
    assert pairs["CPI"] == pytest.approx(d.cpi) and pairs["SPI"] == pytest.approx(d.spi)
    assert pairs["State"] == "Flatline"
    assert rep.text.summary in pairs                         # the narrative sits under its own header


def test_headers_are_filled_every_populated_cell_has_a_thin_border_and_columns_are_fitted(store):
    rep, wb = _book(store)
    border_hex = PALETTE["border"].lstrip("#").upper()
    for ws in wb:
        header_cells = [c for c in ws[1] if c.value is not None] if ws.title != "Summary" else [
            c for c in ws[4] if c.value is not None]
        assert header_cells
        for c in header_cells:
            assert c.fill.fill_type == "solid" and c.fill.start_color.rgb.endswith(border_hex), ws.title
            assert c.font.bold
        for row in ws.iter_rows():
            for c in row:
                if c.value is not None and not (ws.title == "Summary" and c.row <= 2):
                    sides = (c.border.left, c.border.right, c.border.top, c.border.bottom)
                    assert all(s.style == "thin" for s in sides), (ws.title, c.coordinate)
        for letter, dim in ws.column_dimensions.items():
            assert 10 <= dim.width <= 60, (ws.title, letter, dim.width)
    packages = wb["Progress by package"]
    longest = max(len(str(c.value)) for c in packages["B"] if c.value is not None)
    assert packages.column_dimensions["B"].width >= min(60, longest)


def test_money_cells_are_numbers_with_the_usd_format_and_percent_cells_are_percent(store):
    rep, wb = _book(store)
    packages = wb["Progress by package"]
    for row in range(2, 2 + len(rep.data.top_packages)):
        pkg = rep.data.top_packages[row - 2]
        cv, pct = packages.cell(row, 4), packages.cell(row, 3)
        assert isinstance(cv.value, (int, float)) and cv.number_format == export.MONEY_FORMAT
        assert cv.value == pytest.approx(pkg.cv)
        assert isinstance(pct.value, (int, float)) and pct.number_format == export.PERCENT_FORMAT
        assert pct.value * 100 == pytest.approx(pkg.percent, abs=1e-9)
    unassigned = wb["Unassigned items"]
    amounts = [unassigned.cell(r, 3).value for r in range(2, 2 + len(rep.data.unmatched))]
    assert all(isinstance(a, (int, float)) and not isinstance(a, bool) for a in amounts)   # numbers, not text
    assert sum(amounts) == pytest.approx(sum(u.amount for u in rep.data.unmatched))
    assert unassigned.cell(2, 3).number_format == export.MONEY_FORMAT
    summary = wb["Summary"]
    eac_cell = next(r[1] for r in summary.iter_rows() if r[0].value == "EAC (USD)")
    assert eac_cell.number_format == export.MONEY_FORMAT and isinstance(eac_cell.value, (int, float))
    cpi_cell = next(r[1] for r in summary.iter_rows() if r[0].value == "CPI")
    assert cpi_cell.number_format == export.INDEX_FORMAT


def test_findings_are_listed_and_an_empty_section_says_so(store):
    rep, wb = _book(store, "P03")
    ws = wb["Inspection findings"]
    assert rep.data.findings
    assert ws.cell(2, 1).value == rep.data.findings[0].code
    assert ws.cell(2, 3).value * 100 == pytest.approx(rep.data.findings[0].reported)
    _, none_wb = _book(store, "P06")
    assert none_wb["Inspection findings"].cell(2, 1).value == "No findings in this period."


def test_actions_are_numbered_and_limited(store):
    rep, wb = _book(store)
    ws = wb["Recommended actions"]
    actions = [ws.cell(r, 2).value for r in range(2, 2 + report.MAX_ACTIONS) if ws.cell(r, 2).value]
    assert actions == rep.text.actions[:report.MAX_ACTIONS]
    assert [ws.cell(r, 1).value for r in range(2, 2 + len(actions))] == list(range(1, len(actions) + 1))


def test_a_report_without_structured_data_is_refused():
    with pytest.raises(ValueError):
        export.render_xlsx(report.SiteReport("# x", "template", "P01", None, None, "en"), PALETTE)
