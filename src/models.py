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
    scope_description: str = ""  # optional; empty string when absent


@dataclass
class CostItemRecord:
    project_id: str
    description: str
    amount: float
    id: Optional[int] = None


@dataclass
class CbsRow:
    """BOQ row: a Chapter_Row (row_type "chapter") or a Cost_Item ("item")."""
    project_id: str
    code: str                       # "N.", "N.N" or "N.N.N"
    parent_code: Optional[str]      # None for chapters
    row_type: Literal["chapter", "item"]
    description: str
    unit: Optional[str]             # None for chapters
    quantity: Optional[float]       # None for chapters
    unit_price: Optional[float]     # None for chapters
    total: float
    amount: Optional[float] = None  # absent or equal to total
    id: Optional[int] = None


@dataclass(frozen=True)
class Candidate:
    work_package_code: str
    score: float


@dataclass
class MatchRecord:
    cost_item_id: int
    work_package_code: Optional[str]
    score: float
    band: Band
    manual: bool = False
    candidates: tuple[Candidate, ...] = ()  # Top3_Candidates, descending score


@dataclass
class ChangeOrderRecord:
    project_id: str
    co_id: str
    wbs_code: str
    description: str
    amount_usd: float               # negative for a deductive order
    status: Literal["approved", "pending"]
    date: date
    id: Optional[int] = None


@dataclass
class SnapshotRecord:
    project_id: str
    wbs_code: str
    snapshot_date: date
    actual_percent: float
    actual_cost_usd: float          # cumulative
    id: Optional[int] = None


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
    tcpi_eac: Optional[float] = None   # (BAC - EV) / (EAC - AC)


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
    tcpi_eac: Optional[float] = None   # (BAC - EV) / (EAC - AC)
    packages: list[PackageMetrics] = field(default_factory=list)
    bac_original: float = 0.0
    approved_total: float = 0.0     # may be negative
    pending_total: float = 0.0
    pv_unmatched: float = 0.0       # PV of Unmatched Cost_Items, included in pv


@dataclass
class ProgressReportRecord:
    """One Progress_Report. Append-only: db.py has no update or delete for it (Req 22.2, 22.5)."""
    work_package_id: int
    report_date: date
    percent_complete: float
    comment: str = ""
    photo_path: Optional[str] = None  # original file name or repo-relative path, never absolute
    photo_data: Optional[bytes] = None  # uploaded photo kept in the session database
    reported_by: str = "Guest"
    reported_role: Optional[str] = None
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
    wbs_code: str = ""          # package the photo belongs to
@dataclass
class PhotoCheckRecord:
    """A stored photo check: linked to a Progress_Report, or to a Work_Package directly
    (inspection page). `pending` marks a check that failed and must be retried; it has no
    visible_progress, model or provider."""
    reported_percent: Optional[float] = None
    visible_progress: Optional[float] = None
    description: str = ""
    discrepancy_flagged: bool = False
    progress_report_id: Optional[int] = None
    work_package_id: Optional[int] = None
    model_id: Optional[str] = None
    provider: Optional[str] = None
    pending: bool = False
    source: str = "llm"                  # "llm" or "cache"
    photo_path: Optional[str] = None
    photo_data: Optional[bytes] = None
    id: Optional[int] = None
