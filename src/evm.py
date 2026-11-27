"""EVM_Engine: pure, typed earned value functions (no file, DB or network access).

None in a metric means Undefined_Metric. Invalid inputs raise ValueError
naming the offending field; zero denominators never raise.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Optional

from src import config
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


def _check_non_negative(value: float, field: str) -> None:
    if value < 0:
        raise ValueError(f"{field} must be >= 0, got {value}")


def _validate_package(package: WorkPackageInput) -> None:
    _check_non_negative(package.budget, "budget")
    if not 0 <= package.percent_complete <= 100:
        raise ValueError(
            f"percent_complete must be between 0 and 100, got {package.percent_complete}"
        )


def _planned_fraction(start: date, finish: date, status_date: date) -> float:
    """Elapsed fraction of the planned interval at status_date, clamped to 0..1."""
    total = (finish - start).days
    if total <= 0:
        return 1.0 if status_date >= start else 0.0
    elapsed = (status_date - start).days
    return min(1.0, max(0.0, elapsed / total))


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


def compute_package_metrics(
    package: WorkPackageInput, ac: float, status_date: date
) -> PackageMetrics:
    """Metrics for one Work_Package given its matched AC."""
    _validate_package(package)
    _check_non_negative(ac, "ac")
    bac = package.budget
    pv = bac * _planned_fraction(package.planned_start, package.planned_finish, status_date)
    ev = bac * package.percent_complete / 100
    cpi, spi, eac, etc, vac, tcpi = _ratios(bac, pv, ev, ac)
    return PackageMetrics(
        code=package.code, bac=bac, pv=pv, ev=ev, ac=ac,
        cv=ev - ac, sv=ev - pv,
        cpi=cpi, spi=spi, eac=eac, etc=etc, vac=vac, tcpi=tcpi,
    )


def compute_project_metrics(
    packages: list[WorkPackageInput],
    cost_items: list[CostItemInput],
    status_date: date,
) -> ProjectMetrics:
    """Project metrics. Unmatched AC (and AC matched to unknown codes) counts in project AC only."""
    for pkg in packages:
        _validate_package(pkg)
    for item in cost_items:
        _check_non_negative(item.amount, "amount")

    known = {p.code for p in packages}
    ac_by_code: dict[str, float] = {code: 0.0 for code in known}
    ac_unmatched = 0.0
    for item in cost_items:
        if item.package_code in known:
            ac_by_code[item.package_code] += item.amount
        else:
            ac_unmatched += item.amount

    pkg_metrics = [
        compute_package_metrics(p, ac_by_code[p.code], status_date) for p in packages
    ]
    bac = sum(m.bac for m in pkg_metrics)
    pv = sum(m.pv for m in pkg_metrics)
    ev = sum(m.ev for m in pkg_metrics)
    ac_matched = sum(m.ac for m in pkg_metrics)
    ac = ac_matched + ac_unmatched
    cpi, spi, eac, etc, vac, tcpi = _ratios(bac, pv, ev, ac)
    return ProjectMetrics(
        bac=bac, pv=pv, ev=ev, ac=ac,
        ac_matched=ac_matched, ac_unmatched=ac_unmatched,
        cv=ev - ac, sv=ev - pv,
        cpi=cpi, spi=spi, eac=eac, etc=etc, vac=vac, tcpi=tcpi,
        packages=pkg_metrics,
    )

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
