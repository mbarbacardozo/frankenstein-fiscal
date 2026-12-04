"""UX helpers: portfolio status for the top bar and the Welcome page, board paging (pure, no Streamlit).
MODULE: ux
PURPOSE: The small rules behind the Block 6 polish (Req 62): what the top bar says about the portfolio, which
         tickets a board column shows first, and how "Show more" widens a column. No I/O, no Streamlit import.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date
from typing import Optional, Sequence, TypeVar
from src.i18n import t
T = TypeVar("T")
MAX_PER_COLUMN = 8        # tickets shown per board column before "Show more"
SHOW_MORE_STEP = 8        # tickets added by each "Show more" press
GITHUB_URL = "https://github.com/mbarbacardozo/frankenstein-fiscal"
AUTHOR_NAME = "Montserrat Barba Cardozo"
@dataclass(frozen=True)
class PortfolioStatus:
    loaded: bool
    projects: int
    data_date: Optional[date]       # latest status date of the projects; None when nothing is loaded
    demo: bool                      # at least one project belongs to the synthetic demo portfolio
def portfolio_status(projects: Sequence[object]) -> PortfolioStatus:
    """Status of the session portfolio from its project records (attributes `status_date` and `is_demo`)."""
    if not projects:
        return PortfolioStatus(False, 0, None, False)
    dates = [p.status_date for p in projects if getattr(p, "status_date", None) is not None]  # type: ignore[attr-defined]
    return PortfolioStatus(True, len(projects), max(dates) if dates else None,
                           any(getattr(p, "is_demo", False) for p in projects))
def status_text(status: PortfolioStatus, lang: str) -> str:
    """One line for the top bar: "Portfolio loaded · 10 projects" or "No portfolio loaded"."""
    if not status.loaded:
        return t("topbar.not_loaded", lang)
    return t("topbar.loaded_one" if status.projects == 1 else "topbar.loaded", lang, n=status.projects)
def date_text(status: PortfolioStatus, lang: str) -> str:
    """"Data date 2026-11-30", or "Data date n/d" when nothing is loaded."""
    return t("topbar.date", lang, date=status.data_date.isoformat() if status.data_date else "n/d")
def welcome_status_text(status: PortfolioStatus, lang: str) -> str:
    """The Welcome page line: "Demo portfolio loaded (10 projects, data date 2026-11-30)"."""
    key = "welcome.demo_loaded" if status.demo else "welcome.portfolio_loaded"
    if status.projects == 1:
        key += "_one"
    return t(key, lang, n=status.projects, date=status.data_date.isoformat() if status.data_date else "n/d")
def board_sort_key(severity: str, ticket_id: str, severities: Sequence[str]) -> tuple[int, int]:
    """Most severe first, then the ticket number (FF-12 comes after FF-3)."""
    rank = severities.index(severity) if severity in severities else len(severities)
    digits = "".join(ch for ch in ticket_id if ch.isdigit())
    return rank, int(digits) if digits else 0
def visible_count(total: int, extra_pages: int = 0) -> int:
    """How many cards a column draws: 8, plus 8 per "Show more" press, never more than the total."""
    return max(0, min(total, MAX_PER_COLUMN + max(0, extra_pages) * SHOW_MORE_STEP))
def split_visible(items: Sequence[T], extra_pages: int = 0) -> tuple[list[T], int]:
    """(cards to draw, number of hidden cards). The input order is kept."""
    n = visible_count(len(items), extra_pages)
    return list(items[:n]), len(items) - n

def mascot_tip_key(page_key: str, project_ids: Sequence[str]) -> str:
    """i18n key of the mascot tip. The Visual Inspection tip names P03, so it needs P03 in the portfolio."""
    if page_key == "visual_inspection" and "P03" not in project_ids:
        return "mascot.tip.visual_inspection_generic"
    return f"mascot.tip.{page_key}"
