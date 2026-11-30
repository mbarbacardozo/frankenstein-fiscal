"""Sample files for testing uploads.
MODULE: samples
PURPOSE: Build a small synthetic WBS file and CBS file (one flowline project)
         that pass the Schema_Validator, so visitors can try the upload page
         without preparing files (Req 1.32-1.34). Nothing is stored in the
         repository; the files are written by the File_Printer on demand.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations
from datetime import date
from src import io
from src.models import CbsRow, WorkPackageRecord
SAMPLE_PROJECT_ID = "SAMPLE-01"
SAMPLE_WBS_FILENAME = "sample_wbs.csv"
SAMPLE_CBS_FILENAME = "sample_cbs.csv"
# (code, description) of chapters and sub-chapters.
_CHAPTERS: tuple[tuple[str, str], ...] = (
    ("1.", "Actividades preliminares"),
    ("1.1", "Movilizacion y topografia"),
    ("2.", "Obras civiles"),
    ("2.1", "Movimiento de tierras"),
    ("3.", "Tendido de linea"),
    ("3.1", "Soldadura y montaje de tuberia"),
    ("3.2", "Pruebas y puesta en marcha"),
)
# (code, description, unit, quantity, unit_price) of Cost_Items.
_ITEMS: tuple[tuple[str, str, str, float, float], ...] = (
    ("1.1.1", "Camion hidrogrua 5 Tn", "hora", 40.0, 38.5),
    ("1.1.2", "Cuadrilla topografia", "dia", 5.0, 210.0),
    ("2.1.1", "Excavadora 155 HP", "hora", 120.0, 85.0),
    ("2.1.2", "Camion volqueta 12 m3", "hora", 150.0, 48.0),
    ("2.1.3", "Material de relleno", "m3", 600.0, 11.5),
    ("3.1.1", "Soldadura de tuberia 8in API 5L", "junta", 90.0, 145.0),
    ("3.1.2", "END radiografia de soldaduras", "junta", 90.0, 38.0),
    ("3.2.1", "Prueba hidrostatica de linea", "dia", 3.0, 1200.0),
)
# (wbs_code, name, scope, cost sub-chapter, start, finish, percent complete)
_PACKAGES: tuple[tuple[str, str, str, str, date, date, float], ...] = (
    ("1.1", "Movilizacion y topografia", "Movilizacion de equipos y levantamiento topografico del trazo.",
     "1.1", date(2026, 3, 2), date(2026, 3, 27), 100.0),
    ("2.1", "Movimiento de tierras", "Excavacion de zanja, transporte y relleno del tramo.",
     "2.1", date(2026, 3, 30), date(2026, 6, 12), 60.0),
    ("3.1", "Tendido y soldadura", "Tendido, soldadura y ensayos no destructivos de la linea de flujo.",
     "3.1", date(2026, 6, 1), date(2026, 8, 28), 30.0),
    ("3.2", "Pruebas hidrostaticas", "Prueba hidrostatica y puesta en marcha de la linea.",
     "3.2", date(2026, 8, 31), date(2026, 9, 18), 0.0),
)
def _item_total(quantity: float, unit_price: float) -> float:
    return round(quantity * unit_price, 2)
def _cbs_rows() -> list[CbsRow]:
    """Cost_Items plus Chapter_Rows whose totals are the sums of their children."""
    items = [
        CbsRow(project_id=SAMPLE_PROJECT_ID, code=c, parent_code=io._parent_of(c), row_type="item",
               description=d, unit=u, quantity=q, unit_price=p, total=_item_total(q, p))
        for c, d, u, q, p in _ITEMS
    ]
    rows: list[CbsRow] = []
    for code, desc in _CHAPTERS:
        prefix = code if code.endswith(".") else code + "."  # items under "1." or "1.1"
        total = round(sum(i.total for i in items if i.code.startswith(prefix)), 2)
        rows.append(CbsRow(project_id=SAMPLE_PROJECT_ID, code=code, parent_code=io._parent_of(code),
                           row_type="chapter", description=desc, unit=None, quantity=None,
                           unit_price=None, total=total))
    return rows + items
def _wbs_records() -> list[WorkPackageRecord]:
    items = _cbs_rows()
    sub_totals = {r.code: r.total for r in items if r.row_type == "chapter"}
    return [
        WorkPackageRecord(project_id=SAMPLE_PROJECT_ID, wbs_code=code, wbs_name=name,
                          budget=sub_totals[sub], planned_start=start, planned_finish=finish,
                          percent_complete=pct, scope_description=scope)
        for code, name, scope, sub, start, finish, pct in _PACKAGES
    ]
def sample_wbs_csv() -> str:
    """Sample WBS_File text (one project, 4 Work_Packages), written by the File_Printer."""
    return io.print_wbs(_wbs_records())
def sample_cbs_csv() -> str:
    """Sample CBS_File text (BOQ with chapters and Cost_Items), written by the File_Printer."""
    return io.print_cbs(_cbs_rows())
