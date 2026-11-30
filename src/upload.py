"""Upload service: validate, store and match user files.

MODULE: upload
PURPOSE: Logic behind the upload page. Files are validated before anything is
         written (Req 1.4); every function returns messages instead of raising,
         so the page only renders them.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from src import config, db, io, matching

UPLOAD_PROJECT_TYPE = "uploaded"

MSG_DEMO_ID = ("Project id '{pid}' belongs to the demo portfolio. Use another project id "
               "for your own project.")
MSG_NO_WBS = "Upload the WBS file first. The CBS, Change_Orders and snapshots refer to its projects."
MSG_DUPLICATE_SNAPSHOTS = ("Some snapshots for these dates are already stored. Snapshots are never "
                           "overwritten; upload only new dates.")


@dataclass
class UploadResult:
    ok: bool
    errors: list[str] = field(default_factory=list)      # one line per problem
    projects: list[str] = field(default_factory=list)    # project ids stored
    rows: int = 0
    warnings: list[str] = field(default_factory=list)    # non-blocking (budget totals)


def format_errors(errors: list[io.ValidationError]) -> list[str]:
    return [io._format_error(e) for e in errors]


def packages_by_project(store: db.SessionStore) -> io.PackagesByProject:
    """Known Work_Packages of the session, keyed by project id then wbs_code."""
    out: io.PackagesByProject = {}
    for p in db.list_projects(store):
        out[p.project_id] = {w.wbs_code: w for w in db.get_work_packages(store, p.id)}
    return out


def _project_ids(store: db.SessionStore) -> dict[str, int]:
    return {p.project_id: p.id for p in db.list_projects(store)}


def _demo_ids(store: db.SessionStore) -> set[str]:
    return {p.project_id for p in db.list_projects(store) if p.is_demo}


def _read_failure(exc: Exception) -> UploadResult:
    if isinstance(exc, io.SchemaValidationError):
        return UploadResult(False, format_errors(exc.errors))
    return UploadResult(False, [str(exc)])  # FileFormatError: message names accepted formats


def _demo_collisions(store: db.SessionStore, keys: set[str]) -> list[str]:
    return [MSG_DEMO_ID.format(pid=k) for k in sorted(keys & _demo_ids(store))]


def ingest_wbs(store: db.SessionStore, file: Any, filename: Optional[str] = None) -> UploadResult:
    """Validate a WBS file and store its projects and Work_Packages."""
    try:
        records = io.parse_wbs_file(file, filename)
    except (io.SchemaValidationError, io.FileFormatError) as exc:
        return _read_failure(exc)
    keys = {r.project_id for r in records}
    clash = _demo_collisions(store, keys)
    if clash:
        return UploadResult(False, clash)
    existing = _project_ids(store)
    for key in sorted(keys):
        if key not in existing:
            existing[key] = db.upsert_project(
                store, key, key, UPLOAD_PROJECT_TYPE, config.DEFAULT_STATUS_DATE, False)
    for key in sorted(keys):
        rows = [{
            "wbs_code": r.wbs_code, "wbs_name": r.wbs_name,
            "scope_description": r.scope_description, "budget": r.budget,
            "planned_start": r.planned_start, "planned_finish": r.planned_finish,
            "percent_complete": r.percent_complete,
        } for r in records if r.project_id == key]
        db.upsert_work_packages(store, existing[key], rows)
    return UploadResult(True, projects=sorted(keys), rows=len(records),
                        warnings=budget_warnings(store, keys))


def ingest_cbs(store: db.SessionStore, file: Any, filename: Optional[str] = None) -> UploadResult:
    """Validate a CBS (BOQ) file and store it per project. Matching runs separately."""
    known = set(_project_ids(store))
    if not known:
        return UploadResult(False, [MSG_NO_WBS])
    try:
        rows = io.parse_cbs_file(file, known, filename)
    except (io.SchemaValidationError, io.FileFormatError) as exc:
        return _read_failure(exc)
    keys = {r.project_id for r in rows}
    clash = _demo_collisions(store, keys)
    if clash:
        return UploadResult(False, clash)
    ids = _project_ids(store)
    for key in sorted(keys):
        db.upsert_cbs_rows(store, ids[key], [r for r in rows if r.project_id == key])
    return UploadResult(True, projects=sorted(keys), rows=len(rows),
                        warnings=budget_warnings(store, keys))


def ingest_change_orders(store: db.SessionStore, file: Any,
                         filename: Optional[str] = None) -> UploadResult:
    """Validate Change_Orders (negative amounts allowed) and store them per project."""
    pbp = packages_by_project(store)
    if not pbp:
        return UploadResult(False, [MSG_NO_WBS])
    try:
        records = io.parse_change_order_file(file, pbp, filename)
    except (io.SchemaValidationError, io.FileFormatError) as exc:
        return _read_failure(exc)
    keys = {r.project_id for r in records}
    clash = _demo_collisions(store, keys)
    if clash:
        return UploadResult(False, clash)
    ids = _project_ids(store)
    for key in sorted(keys):
        db.save_change_orders(store, ids[key], [r for r in records if r.project_id == key])
    return UploadResult(True, projects=sorted(keys), rows=len(records))


def ingest_snapshots(store: db.SessionStore, file: Any,
                     filename: Optional[str] = None) -> UploadResult:
    """Validate Weekly_Snapshots and store them. Existing snapshots are never changed."""
    pbp = packages_by_project(store)
    if not pbp:
        return UploadResult(False, [MSG_NO_WBS])
    try:
        records = io.parse_snapshot_file(file, pbp, filename)
    except (io.SchemaValidationError, io.FileFormatError) as exc:
        return _read_failure(exc)
    keys = {r.project_id for r in records}
    clash = _demo_collisions(store, keys)
    if clash:
        return UploadResult(False, clash)
    ids = _project_ids(store)
    try:
        for key in sorted(keys):
            db.save_snapshots(store, ids[key], [r for r in records if r.project_id == key])
    except sqlite3.IntegrityError:
        return UploadResult(False, [MSG_DUPLICATE_SNAPSHOTS])
    return UploadResult(True, projects=sorted(keys), rows=len(records))


def budget_warnings(store: db.SessionStore, keys: set[str]) -> list[str]:
    """Non-blocking CBS_Total vs WBS_Total warnings for the given projects (Req 1.22)."""
    cbs, wbs = [], []
    for p in db.list_projects(store):
        if p.project_id in keys:
            cbs += db.get_cbs_rows(store, p.id)
            wbs += db.get_work_packages(store, p.id)
    # A project without CBS yet has nothing to compare.
    with_cbs = {r.project_id for r in cbs}
    wbs = [w for w in wbs if w.project_id in with_cbs]
    return [str(w) for w in io.check_budget_totals(cbs, wbs)]


def projects_without_packages(store: db.SessionStore) -> list[str]:
    """Own (non-demo) projects that have no Work_Packages (Req 4.9)."""
    return [p.project_id for p in db.list_projects(store)
            if not p.is_demo and not db.get_work_packages(store, p.id)]


@dataclass
class MatchRunResult:
    pending: bool = False
    reason: str = ""
    band_counts: dict[str, int] = field(default_factory=lambda: {"high": 0, "review": 0, "unmatched": 0})


def match_projects(store: db.SessionStore, project_keys: list[str],
                   progress: Optional[Callable[[float, str], None]] = None) -> MatchRunResult:
    """Run live matching for the given projects; report progress per project.

    The Embedding_Model is loaded lazily inside `matching` and only when a
    project has both Cost_Items and Work_Packages. A load failure leaves
    matching pending and keeps the data (Req 19.5).
    """
    ids = _project_ids(store)
    keys = [k for k in project_keys if k in ids]
    result = MatchRunResult()
    for i, key in enumerate(keys):
        if progress:
            progress(i / max(1, len(keys)), key)
        outcome = matching.run_matching(store, ids[key], use_cache=False)
        if outcome.pending:
            result.pending, result.reason = True, outcome.reason
    if progress:
        progress(1.0, "")
    result.band_counts = band_counts(store, keys)
    return result


def band_counts(store: db.SessionStore, project_keys: list[str]) -> dict[str, int]:
    """Count of matched Cost_Items per Confidence_Band for the projects."""
    counts = {"high": 0, "review": 0, "unmatched": 0}
    ids = _project_ids(store)
    for key in project_keys:
        if key in ids:
            for m in db.get_matches(store, ids[key]):
                counts[m.band] += 1
    return counts
