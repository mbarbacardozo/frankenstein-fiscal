"""Physical progress percent series (pure, no I/O).
MODULE: progress_series
PURPOSE: Planned % = cumulative PV / BAC_current by date, Actual % = EV / BAC_current at each
         Weekly_Snapshot date up to the Status_Date, and the gap between them in points
         (Req 32.2, 32.4, 32.5). AC never enters this module: budget spent is not progress.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date
from typing import Optional, Sequence

from src.evm import WeeklyPoint

GAP_AHEAD = "ahead"
GAP_BEHIND = "behind"
GAP_ON_PLAN = "on_plan"


@dataclass(frozen=True)
class PlannedPoint:
    """Cumulative PV and BAC_current on one date (input of the Planned % line)."""
    date: date
    pv: float
    bac: float


@dataclass(frozen=True)
class PercentSeries:
    planned: list[tuple[date, float]]        # daily, 0..100
    actual: list[tuple[date, float]]         # weekly, 0..100, never after the Status_Date
    gap_points: Optional[float]              # actual - planned at gap_date, one decimal
    gap_date: Optional[date]


def percent(numerator: float, bac: float) -> Optional[float]:
    """numerator / bac as a percent clamped to 0..100; None when bac is not above 0."""
    if bac <= 0:
        return None
    return min(100.0, max(0.0, numerator / bac * 100.0))


def gap_label_key(gap_points: Optional[float]) -> Optional[str]:
    """"ahead", "behind" or "on_plan" (equal at one decimal); None when there is no gap."""
    if gap_points is None:
        return None
    rounded = round(gap_points, 1)
    if rounded > 0:
        return GAP_AHEAD
    if rounded < 0:
        return GAP_BEHIND
    return GAP_ON_PLAN


def percent_series(
    weekly: Sequence[WeeklyPoint],
    planned_daily: Sequence[PlannedPoint],
    status_date: date,
) -> PercentSeries:
    """Planned % (all `planned_daily` dates) and Actual % (weekly points on or before `status_date`).

    The gap compares the last Actual % point with Planned % on the same date.
    """
    planned = [(p.date, v) for p in planned_daily
               if (v := percent(p.pv, p.bac)) is not None]
    actual = [(w.date, v) for w in weekly
              if w.date <= status_date and (v := percent(w.ev, w.bac)) is not None]
    gap: Optional[float] = None
    gap_date: Optional[date] = None
    if actual:
        gap_date, last = actual[-1]
        planned_then = dict(planned).get(gap_date)
        if planned_then is not None:
            gap = round(last - planned_then, 1)
    return PercentSeries(planned=planned, actual=actual, gap_points=gap, gap_date=gap_date)
