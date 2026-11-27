"""Calendarized PV (pure, no I/O).

Budget amounts are spread over date intervals with a PV_Distribution. An
approved Change_Order counts in full as a step from its own date: it is never
multiplied by a distribution fraction and never spread; negative amounts are
allowed. Pending Change_Orders are ignored.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal, Mapping, Optional, Sequence

from src import config

Distribution = Literal["linear", "front_loaded", "back_loaded", "s_curve"]
DISTRIBUTIONS = ("linear", "front_loaded", "back_loaded", "s_curve")


@dataclass(frozen=True)
class ChangeOrderInput:
    amount: float                      # signed; negative for a deductive order
    date: date
    status: str = "approved"           # "approved" | "pending"
    wbs_code: Optional[str] = None


@dataclass(frozen=True)
class PvBreakdown:
    matched: float                     # calendarized matched Cost_Item totals
    unmatched: float                   # calendarized Unmatched totals
    change_orders: float               # sum of approved amounts dated on or before `on`
    total: float


def _resolve(dist: Optional[str]) -> str:
    dist = config.PV_DISTRIBUTION if dist is None else dist
    if dist not in DISTRIBUTIONS:
        raise ValueError(f"dist must be one of {DISTRIBUTIONS}, got {dist!r}")
    return dist


def cdf(t: float, dist: Optional[str] = None) -> float:
    """F(t) for the distribution; t is clamped to 0..1."""
    dist = _resolve(dist)
    t = min(1.0, max(0.0, t))
    if dist == "linear":
        return t
    if dist == "front_loaded":
        return 1 - (1 - t) ** 2
    if dist == "back_loaded":
        return t * t
    return 3 * t * t - 2 * t * t * t


def _days(start: date, finish: date) -> int:
    if finish < start:
        raise ValueError(f"finish {finish} is before start {start}")
    return (finish - start).days + 1


def fraction_at(d: date, start: date, finish: date, dist: Optional[str] = None) -> float:
    """0 before start, 1 after finish, else F(k/N) with k = days since start + 1."""
    n = _days(start, finish)
    if d < start:
        return 0.0
    if d > finish:
        return 1.0
    return cdf(((d - start).days + 1) / n, dist)


def spread_amount(
    total: float, start: date, finish: date, dist: Optional[str] = None
) -> dict[date, float]:
    """Daily amounts total * (F(k/N) - F((k-1)/N)); they sum to total (either sign)."""
    dist = _resolve(dist)
    n = _days(start, finish)
    return {
        start + timedelta(days=k - 1): total * (cdf(k / n, dist) - cdf((k - 1) / n, dist))
        for k in range(1, n + 1)
    }


def project_pv(
    on: date,
    package_totals: Mapping[str, float],
    package_dates: Mapping[str, tuple[date, date]],
    unmatched_total: float,
    project_dates: tuple[date, date],
    change_orders: Sequence[ChangeOrderInput],
    dist: Optional[str] = None,
) -> PvBreakdown:
    """PV at `on`: calendarized budget plus approved Change_Orders dated on or before `on`."""
    dist = _resolve(dist)
    matched = sum(
        total * fraction_at(on, *package_dates[code], dist)
        for code, total in package_totals.items()
    )
    unmatched = unmatched_total * fraction_at(on, *project_dates, dist)
    co = sum(c.amount for c in change_orders if c.status == "approved" and c.date <= on)
    return PvBreakdown(matched=matched, unmatched=unmatched, change_orders=co,
                       total=matched + unmatched + co)


def pv_series(
    start: date,
    end: date,
    package_totals: Mapping[str, float],
    package_dates: Mapping[str, tuple[date, date]],
    unmatched_total: float,
    project_dates: tuple[date, date],
    change_orders: Sequence[ChangeOrderInput],
    dist: Optional[str] = None,
) -> list[tuple[date, float]]:
    """Daily cumulative PV from start to end inclusive."""
    dist = _resolve(dist)
    if end < start:
        return []
    return [
        (d, project_pv(d, package_totals, package_dates, unmatched_total,
                       project_dates, change_orders, dist).total)
        for d in (start + timedelta(days=i) for i in range((end - start).days + 1))
    ]
