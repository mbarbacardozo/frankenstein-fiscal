"""EVM_Engine: pure, typed earned value functions (no file, DB or network access).

None in a metric means Undefined_Metric. Invalid inputs raise ValueError
naming the offending field; zero denominators never raise.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from datetime import date
from typing import Mapping, Optional, Sequence

from src import config
from src.pv import ChangeOrderInput, project_pv
from src.models import PackageMetrics, ProjectMetrics, ProjectState


@dataclass(frozen=True)
class WorkPackageInput:
    code: str
    budget: float
    planned_start: date
    planned_finish: date
    percent_complete: float


@dataclass(frozen=True)
class CostItemInput:
    amount: float
    package_code: Optional[str] = None  # None = Unmatched
    item_id: str = ""                   # key into the `matches` mapping (optional)


@dataclass(frozen=True)
class SnapshotInput:
    wbs_code: str
    snapshot_date: date
    actual_percent: float
    actual_cost_usd: float              # cumulative


def _check_non_negative(value: float, field: str) -> None:
    if value < 0:
        raise ValueError(f"{field} must be >= 0, got {value}")


def _validate_package(package: WorkPackageInput) -> None:
    _check_non_negative(package.budget, "budget")
    if not 0 <= package.percent_complete <= 100:
        raise ValueError(
            f"percent_complete must be between 0 and 100, got {package.percent_complete}"
        )


def _approved_sum(change_orders: Sequence[ChangeOrderInput], on: date, code: Optional[str] = None) -> float:
    """Sum of approved amounts dated on or before `on` (optionally for one wbs_code)."""
    return sum(
        co.amount
        for co in change_orders
        if co.status == "approved" and co.date <= on and (code is None or co.wbs_code == code)
    )


def bac_current(bac_original: float, change_orders: Sequence[ChangeOrderInput], on: date) -> float:
    """BAC_original plus approved Change_Orders dated on or before `on` (negative allowed)."""
    return bac_original + _approved_sum(change_orders, on)


def current_budget(package: WorkPackageInput, change_orders: Sequence[ChangeOrderInput], on: date) -> float:
    """Package budget plus approved Change_Orders of that package (wbs_code == code) dated on or before `on`."""
    return package.budget + _approved_sum(change_orders, on, package.code)


def _ratios(
    bac: float, pv: float, ev: float, ac: float
) -> tuple[Optional[float], Optional[float], Optional[float], Optional[float], Optional[float], Optional[float]]:
    """Return (cpi, spi, eac, etc, vac, tcpi); None for each Undefined_Metric."""
    cpi = ev / ac if ac != 0 else None
    spi = ev / pv if pv != 0 else None
    eac = bac / cpi if cpi not in (None, 0) else None
    etc = eac - ac if eac is not None else None
    vac = bac - eac if eac is not None else None
    tcpi = (bac - ev) / (bac - ac) if bac != ac else None
    return cpi, spi, eac, etc, vac, tcpi


def tcpi_eac(bac: float, ev: float, ac: float, eac: Optional[float]) -> Optional[float]:
    """EAC-based TCPI = (BAC - EV) / (EAC - AC); None when EAC is undefined or EAC equals AC."""
    if eac is None or eac == ac:
        return None
    return (bac - ev) / (eac - ac)


def within_bac_achievable(bac: float, ac: float) -> bool:
    """False once AC has reached BAC: the BAC-based TCPI is then negative or meaningless."""
    return ac < bac


def latest_snapshot_on_or_before(
    snapshots: Sequence[SnapshotInput], code: str, on: date
) -> Optional[SnapshotInput]:
    """Latest snapshot of package `code` dated on or before `on`, or None."""
    candidates = [s for s in snapshots if s.wbs_code == code and s.snapshot_date <= on]
    return max(candidates, key=lambda s: s.snapshot_date) if candidates else None


def _validate_snapshot(s: SnapshotInput) -> None:
    _check_non_negative(s.actual_cost_usd, "actual_cost_usd")
    if not 0 <= s.actual_percent <= 100:
        raise ValueError(f"actual_percent must be between 0 and 100, got {s.actual_percent}")


def _package_dates(packages: Sequence[WorkPackageInput], fallback: date) -> tuple[date, date]:
    if not packages:
        return fallback, fallback
    return min(p.planned_start for p in packages), max(p.planned_finish for p in packages)


def _package_metrics(
    package: WorkPackageInput,
    matched_total: float,
    change_orders: Sequence[ChangeOrderInput],
    ac: float,
    percent: float,
    on: date,
    dist: str,
) -> PackageMetrics:
    bac = current_budget(package, change_orders, on)
    own_orders = [c for c in change_orders if c.wbs_code == package.code]
    pv = project_pv(
        on, {package.code: matched_total}, {package.code: (package.planned_start, package.planned_finish)},
        0.0, (package.planned_start, package.planned_finish), own_orders, dist,
    ).total
    ev = bac * percent / 100
    cpi, spi, eac, etc, vac, tcpi = _ratios(bac, pv, ev, ac)
    return PackageMetrics(
        code=package.code, bac=bac, pv=pv, ev=ev, ac=ac, cv=ev - ac, sv=ev - pv,
        cpi=cpi, spi=spi, eac=eac, etc=etc, vac=vac, tcpi=tcpi, tcpi_eac=tcpi_eac(bac, ev, ac, eac),
    )


def compute_package_metrics(
    package: WorkPackageInput,
    matched_total: float,
    change_orders: Sequence[ChangeOrderInput],
    snapshot: Optional[SnapshotInput],
    status_date: date,
    dist: str = config.PV_DISTRIBUTION,
) -> PackageMetrics:
    """Package metrics at the Status_Date. AC comes from `snapshot` (0 when None)."""
    _validate_package(package)
    _check_non_negative(matched_total, "matched_total")
    if snapshot is not None:
        _validate_snapshot(snapshot)
    ac = snapshot.actual_cost_usd if snapshot is not None else 0.0
    return _package_metrics(package, matched_total, change_orders, ac,
                            package.percent_complete, status_date, dist)


def _matched_totals(
    packages: Sequence[WorkPackageInput],
    cost_items: Sequence[CostItemInput],
    matches: Optional[Mapping[str, Optional[str]]],
) -> tuple[dict[str, float], float]:
    """Cost_Item totals per known package and the Unmatched total.

    A Cost_Item with an `item_id` present in `matches` uses that code;
    otherwise its own `package_code`. Unknown codes count as Unmatched.
    """
    known = {p.code for p in packages}
    totals = {code: 0.0 for code in known}
    unmatched = 0.0
    for item in cost_items:
        _check_non_negative(item.amount, "amount")
        code = matches[item.item_id] if matches and item.item_id in matches else item.package_code
        if code in known:
            totals[code] += item.amount
        else:
            unmatched += item.amount
    return totals, unmatched


def _allocate_unassigned_pv(
    metrics: list[PackageMetrics], packages: Sequence[WorkPackageInput], extra_pv: float
) -> list[PackageMetrics]:
    """Spread the project PV that no package owns over the packages, so package PV sums to project PV.

    `extra_pv` is the Unmatched PV plus approved Change_Orders without a known package. It is
    shared pro rata to the package budget (equally when all budgets are 0). EV and AC are untouched.
    """
    if not metrics or extra_pv == 0:
        return metrics
    total_budget = sum(p.budget for p in packages)
    n = len(metrics)
    out = []
    for m, p in zip(metrics, packages):
        share = p.budget / total_budget if total_budget > 0 else 1 / n
        pv = m.pv + extra_pv * share
        spi = m.ev / pv if pv != 0 else None
        out.append(dataclasses.replace(m, pv=pv, sv=m.ev - pv, spi=spi))
    return out


def compute_project_metrics(
    packages: list[WorkPackageInput],
    cost_items: list[CostItemInput],
    matches: Optional[Mapping[str, Optional[str]]],
    change_orders: list[ChangeOrderInput],
    snapshots: list[SnapshotInput],
    status_date: date,
    dist: str = config.PV_DISTRIBUTION,
) -> ProjectMetrics:
    """Project metrics at the Status_Date (see design: EVM_Engine)."""
    for pkg in packages:
        _validate_package(pkg)
    for snap in snapshots:
        _validate_snapshot(snap)
    totals, unmatched_total = _matched_totals(packages, cost_items, matches)
    project_dates = _package_dates(packages, status_date)

    pkg_metrics = []
    for p in packages:
        snap = latest_snapshot_on_or_before(snapshots, p.code, status_date)
        pkg_metrics.append(compute_package_metrics(p, totals[p.code], change_orders, snap, status_date, dist))

    bac_original = sum(p.budget for p in packages)
    bac = bac_current(bac_original, change_orders, status_date)
    breakdown = project_pv(
        status_date, totals, {p.code: (p.planned_start, p.planned_finish) for p in packages},
        unmatched_total, project_dates, change_orders, dist,
    )
    pv = breakdown.total
    known = {p.code for p in packages}
    unassigned_co = sum(c.amount for c in change_orders if c.status == "approved"
                        and c.date <= status_date and c.wbs_code not in known)
    pkg_metrics = _allocate_unassigned_pv(pkg_metrics, packages, breakdown.unmatched + unassigned_co)
    ev = sum(m.ev for m in pkg_metrics)
    ac = sum(m.ac for m in pkg_metrics)
    cpi, spi, eac, etc, vac, tcpi = _ratios(bac, pv, ev, ac)
    return ProjectMetrics(
        bac=bac, pv=pv, ev=ev, ac=ac,
        ac_matched=ac, ac_unmatched=0.0,
        cv=ev - ac, sv=ev - pv,
        cpi=cpi, spi=spi, eac=eac, etc=etc, vac=vac, tcpi=tcpi, tcpi_eac=tcpi_eac(bac, ev, ac, eac),
        packages=pkg_metrics,
        bac_original=bac_original,
        approved_total=_approved_sum(change_orders, status_date),
        pending_total=sum(c.amount for c in change_orders if c.status == "pending"),
        pv_unmatched=breakdown.unmatched,
    )

@dataclass(frozen=True)
class WeeklyPoint:
    date: date
    bac: float
    pv: float
    ev: float
    ac: float
    cpi: Optional[float]
    spi: Optional[float]


def compute_weekly_series(
    packages: list[WorkPackageInput],
    cost_items: list[CostItemInput],
    matches: Optional[Mapping[str, Optional[str]]],
    change_orders: list[ChangeOrderInput],
    snapshots: list[SnapshotInput],
    status_date: date,
    dist: str = config.PV_DISTRIBUTION,
) -> list[WeeklyPoint]:
    """Project metrics at each snapshot date, in ascending date order.

    Per package: latest snapshot on or before the date (0 percent and 0 USD
    without one), current budget at that date, BAC_current at that date.
    Returns [] when the project has no snapshots (AC is 0 at the Status_Date).
    """
    for pkg in packages:
        _validate_package(pkg)
    for snap in snapshots:
        _validate_snapshot(snap)
    codes = {p.code for p in packages}
    dates = sorted({s.snapshot_date for s in snapshots if s.wbs_code in codes})
    if not dates:
        return []
    totals, unmatched_total = _matched_totals(packages, cost_items, matches)
    project_dates = _package_dates(packages, status_date)
    ranges = {p.code: (p.planned_start, p.planned_finish) for p in packages}
    bac_original = sum(p.budget for p in packages)

    series = []
    for d in dates:
        ev = ac = 0.0
        for p in packages:
            snap = latest_snapshot_on_or_before(snapshots, p.code, d)
            percent = snap.actual_percent if snap is not None else 0.0
            ac += snap.actual_cost_usd if snap is not None else 0.0
            ev += current_budget(p, change_orders, d) * percent / 100
        pv = project_pv(d, totals, ranges, unmatched_total, project_dates, change_orders, dist).total
        bac = bac_current(bac_original, change_orders, d)
        cpi, spi, *_ = _ratios(bac, pv, ev, ac)
        series.append(WeeklyPoint(d, bac, pv, ev, ac, cpi, spi))
    return series


def classify_state(
    cpi: Optional[float], spi: Optional[float], eac: Optional[float], bac: float
) -> ProjectState:
    """Classify a project from min(CPI, SPI) and EAC vs BAC.

    Thresholds are read from src.config at call time. A single defined index
    is used alone; both undefined gives "undetermined".
    """
    defined = [v for v in (cpi, spi) if v is not None]
    if not defined:
        return "undetermined"
    worst = min(defined)
    if eac is not None and eac > config.EAC_OVERRUN_RATIO * bac:
        return "flatline"
    if worst < config.ZOMBIE_THRESHOLD:
        return "flatline"
    if worst < config.ALIVE_THRESHOLD:
        return "zombie"
    return "alive"


def top_k_by_variance(packages: list[PackageMetrics], k: int) -> list[PackageMetrics]:
    """The k packages with the largest absolute CV (stable for ties), largest first."""
    if k <= 0:
        return []
    return sorted(packages, key=lambda m: abs(m.cv), reverse=True)[:k]


def main_variance_driver(packages: list[PackageMetrics]) -> PackageMetrics:
    """The package with the largest absolute CV. Raises ValueError if empty."""
    if not packages:
        raise ValueError("packages must not be empty")
    return top_k_by_variance(packages, 1)[0]
