"""The guided demo: five manual steps, as a pure state machine (no Streamlit).
MODULE: tour
PURPOSE: "Watch demo" walks through Dashboard, Alerts, Match, Report and the Deviation Board in about a minute. The steps, the page and
         project of each step and the state transitions live here so they can be tested without Streamlit. The
         tour is optional and manual: it moves only on Back, Next and Exit, with no timer (Req 38).
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Optional, Sequence

from src import alerts
from src.i18n import t

STATE_KEY = "tour"                 # st.session_state key; the value is {"step": 1..TOTAL}
ACTIONS = ("start", "next", "back", "exit")
SEVERITY = ("flatline", "zombie", "alive", "undetermined")


@dataclass(frozen=True)
class TourStep:
    index: int                     # 1-based
    page_key: str                  # nav key of the page of this step
    project_id: Optional[str]      # project to open on that page, or None
    text_key: str                  # i18n key of the one-sentence banner text


def _rank(row: Any) -> tuple[int, float]:
    state = getattr(row, "state", "undetermined")
    rank = SEVERITY.index(state) if state in SEVERITY else len(SEVERITY)
    worst = [v for v in (getattr(row, "cpi", None), getattr(row, "spi", None)) if v is not None]
    return rank, min(worst) if worst else float("inf")


def target_project(rows: Sequence[Any]) -> Optional[Any]:
    """The first Critical project in Severity_Order; without a Critical one, the first project; None when empty."""
    if not rows:
        return None
    ordered = sorted(rows, key=_rank)
    critical = [r for r in ordered if getattr(getattr(r, "alert", None), "level", None) == alerts.CRITICAL]
    return (critical or ordered)[0]


def tour_steps(rows: Sequence[Any]) -> tuple[TourStep, ...]:
    """The five steps in order. Steps 2, 4 and 5 open the target project, chosen from the data."""
    target = target_project(rows)
    pid = target.project_id if target is not None else None
    return (
        TourStep(1, "dashboard", None, "tour.step_1"),
        TourStep(2, "evm_control", pid, "tour.step_2"),
        TourStep(3, "semantic_match", None, "tour.step_3"),
        TourStep(4, "site_report", pid, "tour.step_4"),
        TourStep(5, "deviation_board", pid, "tour.step_5"),
    )


TOTAL = 5


def advance(state: Optional[Mapping[str, int]], action: str, steps: Sequence[TourStep] = ()) -> Optional[dict[str, int]]:
    """Next tour state. `None` means no tour. start opens step 1; next moves on and ends the tour after the last
    step; back never goes before step 1; exit clears the tour. Any action on no tour except start gives no tour."""
    total = len(steps) or TOTAL
    if action == "start":
        return {"step": 1}
    if action == "exit" or state is None or action not in ACTIONS:
        return None
    step = int(state.get("step", 1))
    if action == "next":
        return {"step": step + 1} if step < total else None
    if action == "back":
        return {"step": max(1, step - 1)}
    return None


def current_step(state: Optional[Mapping[str, int]], steps: Sequence[TourStep]) -> Optional[TourStep]:
    if state is None:
        return None
    index = int(state.get("step", 0))
    return steps[index - 1] if 1 <= index <= len(steps) else None


def banner_values(step: TourStep, rows: Sequence[Any], lang: str = "en") -> dict[str, str]:
    """Placeholders of the banner sentence, read from the data (never typed by hand)."""
    critical = sum(1 for r in rows if getattr(getattr(r, "alert", None), "level", None) == alerts.CRITICAL)
    target = target_project(rows)
    level = alerts.level_label(target.alert.level, lang) if target is not None and target.alert else ""
    return {"projects": str(len(rows)), "critical": str(critical), "project": step.project_id or "",
            "level": level}


def banner_text(step: TourStep, rows: Sequence[Any], lang: str = "en") -> str:
    return t(step.text_key, lang, **banner_values(step, rows, lang))
