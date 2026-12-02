"""Data_Store glue for the Deviation Board.
MODULE: board_data
PURPOSE: Read the session store and build the plain inputs of src/deviation_board.py (package metrics, change
         orders, photo checks, match rows), the Board_Explanation_Cache and the load counter. Nothing is cached and
         nothing is written, so every call reflects reassignments, reports and uploads. The LLM is not involved.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations

from typing import Any, Mapping, Optional

from src import db, deviation_board as dvb, match_view, portfolio


def portfolio_load_id(store: db.SessionStore) -> int:
    """Changes on every demo load and upload; the board is regenerated when it changes."""
    return int(getattr(store, "load_count", 0))


def explanation_cache() -> Optional[Mapping[str, Any]]:
    """The Board_Explanation_Cache of the Demo_Portfolio, or None when it is not shipped."""
    try:
        return db.load_demo_bundle().caches.get("board_explanations")
    except (db.DemoDataMissingError, OSError, ValueError, KeyError):
        return None


def build_inputs(store: db.SessionStore) -> dvb.BoardInputs:
    """Inputs of every project in the store, at each project's Status_Date."""
    packages: list[dvb.PackageInput] = []
    items: list[dvb.MatchItemInput] = []
    for project in db.list_projects(store):
        metrics = portfolio.metrics_for_project(store, project)
        wps = {w.wbs_code: w for w in db.get_work_packages(store, project.id)}
        amounts = {r.id: float(r.total) for r in db.get_cbs_rows(store, project.id) if r.row_type == "item"}
        rows = match_view.match_rows(store, project.project_id)
        orders = db.get_change_orders(store, project.id)
        latest_photo: dict[int, Any] = {}
        for check in db.get_photo_checks(store, project.id):               # newest first
            if not check.pending and check.visible_progress is not None and check.reported_percent is not None:
                latest_photo.setdefault(check.work_package_id, check)
        for pm in metrics.packages:
            wp = wps.get(pm.code)
            approved = [o for o in orders if o.wbs_code == pm.code and o.status == "approved"
                        and o.date <= project.status_date]
            pending = [o for o in orders if o.wbs_code == pm.code and o.status == "pending"]
            check = latest_photo.get(wp.id) if wp is not None else None
            mine = [r for r in rows if r.wbs_code == pm.code]
            weak = [r for r in mine if r.band in dvb.WEAK_BANDS and not r.manual]
            packages.append(dvb.PackageInput(
                project_id=project.project_id, code=pm.code, name=wp.wbs_name if wp else "",
                bac=pm.bac, pv=pm.pv, ev=pm.ev, ac=pm.ac, cpi=pm.cpi, spi=pm.spi, eac=pm.eac,
                approved_total=float(sum(o.amount_usd for o in approved)), approved_count=len(approved),
                pending_total=float(sum(o.amount_usd for o in pending)), pending_count=len(pending),
                photo=(dvb.PhotoInput(float(check.reported_percent), float(check.visible_progress),
                                      bool(check.discrepancy_flagged), str(check.source or ""))
                       if check is not None else None),
                items_assigned=len(mine), items_weak=len(weak),
                min_score=min((r.score for r in mine), default=None)))
        for r in rows:
            items.append(dvb.MatchItemInput(
                project_id=project.project_id, code=r.code, description=r.description,
                amount=amounts.get(r.cost_item_id, 0.0), score=r.score, band=str(r.band), manual=bool(r.manual)))
    return dvb.BoardInputs(tuple(packages), tuple(items))


def build_board(store: db.SessionStore) -> tuple[dvb.BoardInputs, tuple[dvb.Ticket, ...]]:
    """Inputs and the detected Tickets (ids FF-1..FF-N) of the loaded portfolio."""
    inputs = build_inputs(store)
    return inputs, dvb.detect_tickets(inputs)
