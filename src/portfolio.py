"""Portfolio read model: EVM metrics of each session project, computed on read.

MODULE: portfolio
PURPOSE: Glue between the Data_Store and the pure EVM engine. Nothing is
         cached, so every render reflects reassignments, reports and uploads
         (Req 10.7, 18.4). The LLM is not involved.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Optional

from src import alerts, db, evm
from src.models import ProjectMetrics, ProjectRecord, ProjectState
from src.pv import ChangeOrderInput


@dataclass(frozen=True)
class PortfolioRow:
    id: int                      # internal project id
    project_id: str
    name: str
    type: str
    is_demo: bool
    state: ProjectState
    cpi: Optional[float]
    spi: Optional[float]
    eac: Optional[float]
    bac: float                   # BAC_current at the Status_Date
    status_date: date
    ev: Optional[float] = None   # earned value at the Status_Date (progress bar numerator)
    pv: Optional[float] = None   # planned value at the Status_Date
    alert: Optional[alerts.Alert] = None   # variance alert (gap planned vs actual %, CPI, SPI, EAC, BAC)


def metrics_for_project(store: db.SessionStore, project: ProjectRecord) -> ProjectMetrics:
    """EVM metrics of one project at its Status_Date, from stored data."""
    packages = [
        evm.WorkPackageInput(
            code=w.wbs_code, budget=w.budget, planned_start=w.planned_start,
            planned_finish=w.planned_finish, percent_complete=w.percent_complete)
        for w in db.get_work_packages(store, project.id)
    ]
    items = [evm.CostItemInput(amount=i.amount, item_id=str(i.id))
             for i in db.get_cost_items(store, project.id)]
    matches = {str(m.cost_item_id): m.work_package_code
               for m in db.get_matches(store, project.id)}
    orders = [ChangeOrderInput(amount=c.amount_usd, date=c.date, status=c.status,
                               wbs_code=c.wbs_code)
              for c in db.get_change_orders(store, project.id)]
    snapshots = [evm.SnapshotInput(s.wbs_code, s.snapshot_date, s.actual_percent,
                                   s.actual_cost_usd)
                 for s in db.get_snapshots(store, project.id)]
    return evm.compute_project_metrics(packages, items, matches, orders, snapshots,
                                       project.status_date)


def portfolio_rows(store: db.SessionStore) -> list[PortfolioRow]:
    """One row per project with its state and headline metrics (unsorted)."""
    rows: list[PortfolioRow] = []
    for p in db.list_projects(store):
        m = metrics_for_project(store, p)
        rows.append(PortfolioRow(
            id=p.id, project_id=p.project_id, name=p.name, type=p.type, is_demo=p.is_demo,
            state=evm.classify_state(m.cpi, m.spi, m.eac, m.bac),
            cpi=m.cpi, spi=m.spi, eac=m.eac, bac=m.bac, status_date=p.status_date,
            ev=m.ev, pv=m.pv,
            alert=alerts.alert_for_metrics(m)))
    return rows


def state_counts(rows: list[PortfolioRow]) -> dict[str, int]:
    counts = {"alive": 0, "zombie": 0, "flatline": 0, "undetermined": 0}
    for r in rows:
        counts[r.state] += 1
    return counts


@dataclass(frozen=True)
class PortfolioKpis:
    """Headline figures of the portfolio, from the same rows as the rest of the app."""
    projects: int
    states: dict[str, int]       # alive, zombie, flatline, undetermined
    critical_alerts: int
    bac_total: float             # sum of BAC_current in USD


def portfolio_kpis(rows: list[PortfolioRow]) -> PortfolioKpis:
    return PortfolioKpis(
        projects=len(rows), states=state_counts(rows),
        critical_alerts=sum(1 for r in rows if r.alert is not None and r.alert.level == alerts.CRITICAL),
        bac_total=sum(r.bac for r in rows))
