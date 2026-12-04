"""Project detail read model.
MODULE: detail
PURPOSE: Everything the detail page shows for one project, computed from the
         session store on every call: metrics, package rows, main variance
         driver and the matched/Unmatched budget split (Req 11.1-11.4). The
         page only renders this; the LLM is not involved.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import date
from typing import Optional
from src import db, evm, portfolio
from src.progress_series import PlannedPoint
from src.models import (ChangeOrderRecord, PackageMetrics, ProjectMetrics, ProjectRecord,
                        ProjectState)
from src.pv import ChangeOrderInput
@dataclass(frozen=True)
class PackageRow:
    code: str
    name: str
    budget: float                # current budget at the Status_Date
    percent_complete: float
    pv: float
    ev: float
    ac: float
    cv: float
    cpi: Optional[float]
    spi: Optional[float]
@dataclass(frozen=True)
class BudgetSplit:
    """Cost_Item totals split by assignment. matched + unmatched = cbs_total."""
    matched: float
    unmatched: float
    cbs_total: float
    bac_original: float          # sum of Work_Package budgets (WBS_Total)
@dataclass
class ProjectDetail:
    project: ProjectRecord
    metrics: ProjectMetrics
    state: ProjectState
    packages: list[PackageRow] = field(default_factory=list)
    driver: Optional[PackageRow] = None   # package with the largest absolute CV
    split: Optional[BudgetSplit] = None
def budget_split(item_totals: list[tuple[str, float]], known_codes: set[str]) -> tuple[float, float]:
    """Return (matched, unmatched) from (assigned code or "", total) pairs."""
    matched = sum(t for code, t in item_totals if code in known_codes)
    unmatched = sum(t for code, t in item_totals if code not in known_codes)
    return matched, unmatched
def _row(m: PackageMetrics, names: dict[str, str], percents: dict[str, float]) -> PackageRow:
    return PackageRow(
        code=m.code, name=names.get(m.code, ""), budget=m.bac,
        percent_complete=percents.get(m.code, 0.0), pv=m.pv, ev=m.ev, ac=m.ac, cv=m.cv,
        cpi=m.cpi, spi=m.spi)
def find_project(store: db.SessionStore, project_key: str) -> Optional[ProjectRecord]:
    """Project of this session by its file `project_id` (e.g. "P03"), or None."""
    for p in db.list_projects(store):
        if p.project_id == project_key:
            return p
    return None
PHOTO_OK, PHOTO_DISCREPANCY, PHOTO_PENDING = "ok", "discrepancy", "pending"
@dataclass(frozen=True)
class ReportMarker:
    """A Progress_Report saved in this session, as a point on the chart (no I/O, no text)."""
    date: date
    wbs_code: str
    percent: float                          # reported percent of the package
    comment: str
    photo: Optional[str] = None             # None (no photo), PHOTO_OK, PHOTO_DISCREPANCY or PHOTO_PENDING
    visible_percent: Optional[float] = None
@dataclass
class SeriesData:
    """Inputs of the S_Curve: weekly points, daily PV and the project's Change_Orders."""
    weekly: list[evm.WeeklyPoint]
    pv_daily: list[tuple[date, float]]
    orders: list[ChangeOrderRecord]
    change_order_inputs: list[ChangeOrderInput]
    bac_original: float
    # Daily PV and BAC_current from the project start to the planned finish (Req 32.2).
    planned_daily: list[PlannedPoint] = field(default_factory=list)
    reports: list[ReportMarker] = field(default_factory=list)
def build_series_data(store: db.SessionStore, project: ProjectRecord) -> SeriesData:
    """Weekly series (EV, AC, PV at snapshot dates) and daily PV for the S_Curve."""
    wps = db.get_work_packages(store, project.id)
    packages = [evm.WorkPackageInput(w.wbs_code, w.budget, w.planned_start, w.planned_finish,
                                     w.percent_complete) for w in wps]
    items = db.get_cost_items(store, project.id)
    cost_inputs = [evm.CostItemInput(amount=i.amount, item_id=str(i.id)) for i in items]
    matches = {str(m.cost_item_id): m.work_package_code for m in db.get_matches(store, project.id)}
    orders = db.get_change_orders(store, project.id)
    order_inputs = [ChangeOrderInput(amount=c.amount_usd, date=c.date, status=c.status,
                                     wbs_code=c.wbs_code) for c in orders]
    snaps = [evm.SnapshotInput(s.wbs_code, s.snapshot_date, s.actual_percent, s.actual_cost_usd)
             for s in db.get_snapshots(store, project.id)]
    weekly = evm.compute_weekly_series(packages, cost_inputs, matches, order_inputs, snaps,
                                       project.status_date)
    pv_daily: list[tuple[date, float]] = []
    planned_daily: list[PlannedPoint] = []
    if len(weekly) >= 2:
        project_dates = (min(p.planned_start for p in packages), max(p.planned_finish for p in packages))
        pv_daily = evm.planned_series(packages, order_inputs, weekly[0].date,
                                      max(weekly[-1].date, project.status_date))
        bac_original = sum(p.budget for p in packages)
        planned_end = max(project_dates[1], weekly[-1].date, project.status_date)
        planned_daily = [
            PlannedPoint(d, v, evm.bac_current(bac_original, order_inputs, d))
            for d, v in evm.planned_series(packages, order_inputs, project_dates[0], planned_end)]
    return SeriesData(weekly=weekly, pv_daily=pv_daily, orders=orders,
                      change_order_inputs=order_inputs,
                      bac_original=sum(p.budget for p in packages), planned_daily=planned_daily,
                      reports=report_markers(store, project, packages=wps))
def report_markers(store: db.SessionStore, project: ProjectRecord, packages=None) -> list[ReportMarker]:
    """Progress_Reports of the project (saved on the Progress Report page), oldest first, with their photo check."""
    wps = packages if packages is not None else db.get_work_packages(store, project.id)
    codes = {w.id: w.wbs_code for w in wps}
    checks: dict[int, object] = {}
    for c in db.get_photo_checks(store, project.id):               # newest first
        if c.progress_report_id is not None:
            checks.setdefault(c.progress_report_id, c)
    out = []
    for r in db.list_progress_reports(store, project.id):
        if r.work_package_id not in codes:
            continue
        check = checks.get(r.id)
        photo = visible = None
        if check is not None:
            if check.pending:
                photo = PHOTO_PENDING
            else:
                photo = PHOTO_DISCREPANCY if check.discrepancy_flagged else PHOTO_OK
                visible = check.visible_progress
        elif r.photo_path:                                          # photo attached, check not stored
            photo = PHOTO_PENDING
        out.append(ReportMarker(r.report_date, codes[r.work_package_id], r.percent_complete,
                                r.comment or "", photo, visible))
    return sorted(out, key=lambda m: (m.date, m.wbs_code))
def build_project_detail(store: db.SessionStore, project: ProjectRecord) -> ProjectDetail:
    """Metrics, package rows, variance driver and budget split of one project."""
    metrics = portfolio.metrics_for_project(store, project)
    wps = db.get_work_packages(store, project.id)
    names = {w.wbs_code: w.wbs_name for w in wps}
    percents = {w.wbs_code: w.percent_complete for w in wps}
    rows = [_row(m, names, percents) for m in metrics.packages]
    driver = None
    if metrics.packages:
        top = evm.main_variance_driver(metrics.packages)
        driver = next(r for r in rows if r.code == top.code)
    items = db.get_cost_items(store, project.id)
    assigned = {m.cost_item_id: m.work_package_code for m in db.get_matches(store, project.id)}
    pairs = [(assigned.get(i.id) or "", i.amount) for i in items]
    matched, unmatched = budget_split(pairs, set(names))
    split = BudgetSplit(matched=matched, unmatched=unmatched, cbs_total=matched + unmatched,
                        bac_original=metrics.bac_original)
    return ProjectDetail(
        project=project, metrics=metrics,
        state=evm.classify_state(metrics.cpi, metrics.spi, metrics.eac, metrics.bac),
        packages=rows, driver=driver, split=split)
