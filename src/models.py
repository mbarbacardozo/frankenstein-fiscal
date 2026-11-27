"""Shared record types used across modules. None in a metric = Undefined_Metric."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Literal, Optional

Band = Literal["high", "review", "unmatched"]
ProjectState = Literal["alive", "zombie", "flatline", "undetermined"]


@dataclass
class ProjectRecord:
    project_id: str
    name: str
    type: str
    status_date: date
    is_demo: bool = False
    id: Optional[int] = None


@dataclass
class WorkPackageRecord:
    project_id: str
    wbs_code: str
    wbs_name: str
    budget: float
    planned_start: date
    planned_finish: date
    percent_complete: float
    id: Optional[int] = None


@dataclass
class CostItemRecord:
    project_id: str
    description: str
    amount: float
    id: Optional[int] = None


@dataclass
class MatchRecord:
    cost_item_id: int
    work_package_code: Optional[str]
    score: float
    band: Band
    manual: bool = False


@dataclass
class PackageMetrics:
    code: str
    bac: float
    pv: float
    ev: float
    ac: float
    cv: float
    sv: float
    cpi: Optional[float] = None
    spi: Optional[float] = None
    eac: Optional[float] = None
    etc: Optional[float] = None
    vac: Optional[float] = None
    tcpi: Optional[float] = None


@dataclass
class ProjectMetrics:
    bac: float
    pv: float
    ev: float
    ac: float
    ac_matched: float
    ac_unmatched: float
    cv: float
    sv: float
    cpi: Optional[float] = None
    spi: Optional[float] = None
    eac: Optional[float] = None
    etc: Optional[float] = None
    vac: Optional[float] = None
    tcpi: Optional[float] = None
    packages: list[PackageMetrics] = field(default_factory=list)


@dataclass
class ProgressReportRecord:
    work_package_id: int
    report_date: date
    percent_complete: float
    comment: str = ""
    photo_path: Optional[str] = None  # relative path only
    id: Optional[int] = None


@dataclass
class VisionResult:
    visible_progress: float
    description: str


@dataclass
class DiscrepancyInfo:
    reported_percent: float
    visible_progress: float
    difference: float
    flagged: bool


@dataclass
class PhotoCheckRecord:
    visible_progress: float
    description: str
    discrepancy_flagged: bool
    progress_report_id: Optional[int] = None
    work_package_id: Optional[int] = None
    id: Optional[int] = None
