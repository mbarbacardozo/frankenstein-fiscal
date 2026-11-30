"""Progress report rules and the save transaction.
MODULE: progress
PURPOSE: Field validation, the report date rule, and `submit_progress_report`: one transaction that
         appends the Progress_Report, updates the package percent, appends a Weekly_Snapshot
         (cost carried forward) and moves the project Status_Date to the report date; then the
         optional photo check. EVM is recomputed on read.
         No Streamlit import.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations
import math
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Callable, Iterable, Optional, Sequence
from src import db, detail, vision
from src import profile as profile_rules
from src.models import (ProgressReportRecord, ProjectRecord, SnapshotRecord, WorkPackageRecord)
# Field names used in error messages and by the page.
FIELD_DATE, FIELD_PROJECT, FIELD_PACKAGE = "date", "project", "work_package"
FIELD_PERCENT, FIELD_COMMENT = "percent", "comment"
# Error codes (the page maps them to i18n strings).
E_REQUIRED, E_RANGE, E_COMMENT_REQUIRED, E_DATE_RULE = "required", "range", "comment_required", "date_rule"
@dataclass(frozen=True)
class FieldError:
    """One rejected field. `message` is English; the page shows its own translation of `code`."""
    field: str
    code: str
    message: str
    report_date: Optional[date] = None      # E_DATE_RULE only
    latest_date: Optional[date] = None      # E_DATE_RULE only
# --- pure predicates -----------------------------------------------------------------------
def is_valid_percent(value: Any) -> bool:
    """A real number from 0 to 100 (booleans, NaN and infinity are not)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value) and 0 <= value <= 100
def decrease_needs_comment(new_percent: float, current_percent: float, comment: Optional[str]) -> bool:
    """True when the save must be rejected: the percent goes down and the comment is blank."""
    return float(new_percent) < float(current_percent) and not (comment or "").strip()
def packages_of_project(packages: Iterable[WorkPackageRecord], project_key: str) -> list[WorkPackageRecord]:
    """Work_Packages of one project only (Req 21.3)."""
    return [w for w in packages if w.project_id == project_key]
def latest_snapshot_date(project_snapshots: Sequence[SnapshotRecord]) -> Optional[date]:
    """Latest Weekly_Snapshot date over all packages of the project."""
    return max((s.snapshot_date for s in project_snapshots), default=None)
def validate_report_date(report_date: date, project_snapshots: Sequence[SnapshotRecord]) -> Optional[FieldError]:
    """None when accepted. A date on or before the latest project snapshot date is rejected (Req 21.12, 21.13)."""
    latest = latest_snapshot_date(project_snapshots)
    if latest is None or report_date > latest:
        return None
    return FieldError(
        FIELD_DATE, E_DATE_RULE,
        f"The report date {report_date.isoformat()} is on or before the latest snapshot date of this "
        f"project ({latest.isoformat()}). Choose a date after {latest.isoformat()}.",
        report_date=report_date, latest_date=latest)
def suggested_report_date(project_snapshots: Sequence[SnapshotRecord], fallback: date) -> date:
    """Next weekly date after the latest snapshot, or `fallback` when there is none."""
    latest = latest_snapshot_date(project_snapshots)
    return fallback if latest is None else latest + timedelta(days=7)
def validate_form(report_date: Any, project: Any, package: Any, percent: Any, comment: Any,
                  current_percent: Optional[float] = None) -> list[FieldError]:
    """Field errors in form order; empty when the form is valid. Names every bad field (Req 21.8, 21.9)."""
    errors: list[FieldError] = []
    if not isinstance(report_date, date):
        errors.append(FieldError(FIELD_DATE, E_REQUIRED, "The date is required."))
    if project in (None, ""):
        errors.append(FieldError(FIELD_PROJECT, E_REQUIRED, "The project is required."))
    if package in (None, ""):
        errors.append(FieldError(FIELD_PACKAGE, E_REQUIRED, "The work package is required."))
    if percent is None or (isinstance(percent, str) and not percent.strip()):
        errors.append(FieldError(FIELD_PERCENT, E_REQUIRED, "The percent complete is required."))
    elif not is_valid_percent(percent):
        errors.append(FieldError(FIELD_PERCENT, E_RANGE, "The percent complete must be a number from 0 to 100."))
    elif current_percent is not None and decrease_needs_comment(percent, current_percent, comment):
        errors.append(FieldError(FIELD_COMMENT, E_COMMENT_REQUIRED,
                                 "The percent went down: add a comment that explains the decrease."))
    return errors
# --- save ----------------------------------------------------------------------------------
@dataclass
class SubmitResult:
    """Outcome of a save. `errors` non-empty means nothing was stored."""
    errors: list[FieldError] = field(default_factory=list)
    report_id: Optional[int] = None
    state: Optional[str] = None
    photo_check: Optional[vision.PhotoCheck] = None
    photo_pending: bool = False
    @property
    def ok(self) -> bool:
        return not self.errors
def carried_cost(project_snapshots: Sequence[SnapshotRecord], wbs_code: str, on_or_before: date) -> float:
    """`actual_cost_usd` of the latest snapshot of the package at or before the date; 0 without one."""
    own = [s for s in project_snapshots if s.wbs_code == wbs_code and s.snapshot_date <= on_or_before]
    return max(own, key=lambda s: (s.snapshot_date, s.id or 0)).actual_cost_usd if own else 0.0
def submit_progress_report(
    store: db.SessionStore, project: ProjectRecord, package: WorkPackageRecord, *,
    report_date: Any, percent: Any, comment: str = "",
    photo: Optional[bytes] = None, photo_name: Optional[str] = None,
    profile: Optional[profile_rules.Profile] = None,
    analyze: Callable[..., vision.PhotoCheck] = vision.analyze_photo,
) -> SubmitResult:
    """Validate, then store the report, the new percent and the snapshot in one transaction.
    The report date rule runs first, so a rejected save stores nothing. The photo check runs after the
    commit; if it fails, the report stays and the check is marked pending (Req 21.10).
    """
    snapshots = db.get_snapshots(store, project.id)
    errors: list[FieldError] = []
    if isinstance(report_date, date):
        date_error = validate_report_date(report_date, snapshots)
        if date_error is not None:
            return SubmitResult(errors=[date_error])
    errors = validate_form(report_date, project.project_id, package.wbs_code, percent, comment,
                           package.percent_complete)
    if errors:
        return SubmitResult(errors=errors)
    value = float(percent)
    name, role = profile_rules.reported_by(profile)
    cost = carried_cost(snapshots, package.wbs_code, report_date)
    safe_name = None if photo_name is None else str(photo_name).replace("\\", "/").split("/")[-1]
    def _do(_conn: Any) -> int:
        report_id = db.save_progress_report(store, ProgressReportRecord(
            work_package_id=package.id, report_date=report_date, percent_complete=value,
            comment=(comment or "").strip(), photo_path=safe_name if photo else None,
            photo_data=photo, reported_by=name, reported_role=role))
        db.set_package_percent(store, package.id, value)
        db.append_snapshot(store, SnapshotRecord(project.project_id, package.wbs_code, report_date,
                                                 value, cost))
        db.advance_status_date(store, project.id, report_date)     # one data date (Req 21.15)
        return report_id
    report_id = db.run_in_transaction(store, _do)
    result = SubmitResult(report_id=report_id)
    if photo:
        try:
            check = analyze(
                store, package.id, photo, reported_percent=value, wbs_code=package.wbs_code,
                wbs_name=package.wbs_name, scope=package.scope_description, photo_name=safe_name,
                progress_report_id=report_id)
            result.photo_check = check
            result.photo_pending = not check.ok
        except Exception:                      # noqa: BLE001 - the report is already saved; keep it
            db.mark_photo_check_pending(store, progress_report_id=report_id, reported_percent=value,
                                        photo_path=safe_name, photo_data=photo)
            result.photo_pending = True
    project = db.get_project(store, project.id)                   # fresh Status_Date for the recompute
    result.state = detail.build_project_detail(store, project).state
    return result
@dataclass(frozen=True)
class HistoryEntry:
    report: ProgressReportRecord
    package_code: str
    package_name: str
    check: Optional[Any] = None          # newest PhotoCheckRecord of the report, if any
def report_history(store: db.SessionStore, project: ProjectRecord,
                   package: Optional[WorkPackageRecord] = None) -> list[HistoryEntry]:
    """Report_History of a project (and optionally one package), newest first. Read only (Req 22.3-22.5)."""
    packages = {w.id: w for w in db.get_work_packages(store, project.id)}
    checks: dict[int, Any] = {}
    for c in db.get_photo_checks(store, project.id):                  # newest first
        if c.progress_report_id is not None:
            checks.setdefault(c.progress_report_id, c)
    reports = db.list_progress_reports(store, project.id, package.id if package else None)
    return [HistoryEntry(r, packages[r.work_package_id].wbs_code, packages[r.work_package_id].wbs_name,
                         checks.get(r.id)) for r in reports if r.work_package_id in packages]
