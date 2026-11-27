"""Shared Hypothesis strategies and profile for all property tests."""
from __future__ import annotations

from datetime import date, timedelta

from hypothesis import HealthCheck, settings, strategies as st

from src.models import CostItemRecord, WorkPackageRecord

# 100 examples, no deadline; no network access is used anywhere in these strategies.
settings.register_profile(
    "frankenstein",
    max_examples=100,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.load_profile("frankenstein")

_PROJECT_IDS = ["P01", "P02", "P03", "P04", "P05"]
_WORDS = ["pipe", "valve", "weld", "trench", "cable", "pump", "tank", "coating",
          "survey", "install", "test", "foundation", "flowline", "compressor"]


def percent() -> st.SearchStrategy[float]:
    """Percent complete in [0, 100]."""
    return st.floats(min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False)


def money() -> st.SearchStrategy[float]:
    """Non-negative USD amount with cent precision."""
    return st.integers(min_value=0, max_value=100_000_000_00).map(lambda c: c / 100)


def positive_money() -> st.SearchStrategy[float]:
    return st.integers(min_value=1, max_value=100_000_000_00).map(lambda c: c / 100)


@st.composite
def date_pair(draw) -> tuple[date, date]:
    """(planned_start, planned_finish) with start strictly before finish."""
    start = draw(st.dates(min_value=date(2024, 1, 1), max_value=date(2028, 12, 31)))
    days = draw(st.integers(min_value=1, max_value=900))
    return start, start + timedelta(days=days)


@st.composite
def work_package(draw, project_id: str | None = None, code: str | None = None) -> WorkPackageRecord:
    start, finish = draw(date_pair())
    pid = project_id or draw(st.sampled_from(_PROJECT_IDS))
    wbs = code or "{}.{}".format(draw(st.integers(1, 9)), draw(st.integers(1, 9)))
    return WorkPackageRecord(
        project_id=pid,
        wbs_code=wbs,
        wbs_name=" ".join(draw(st.lists(st.sampled_from(_WORDS), min_size=1, max_size=3))),
        budget=draw(positive_money()),
        planned_start=start,
        planned_finish=finish,
        percent_complete=draw(percent()),
    )


@st.composite
def cost_item(draw, project_id: str | None = None) -> CostItemRecord:
    return CostItemRecord(
        project_id=project_id or draw(st.sampled_from(_PROJECT_IDS)),
        description=" ".join(draw(st.lists(st.sampled_from(_WORDS), min_size=1, max_size=5))),
        amount=draw(money()),
    )


@st.composite
def project_inputs(draw, max_packages: int = 6, max_costs: int = 10, project_id: str = "P01"):
    """Return (work_packages, cost_items, status_date) with unique WBS codes."""
    n = draw(st.integers(min_value=1, max_value=max_packages))
    packages = [draw(work_package(project_id=project_id, code=f"1.{i + 1}")) for i in range(n)]
    costs = draw(st.lists(cost_item(project_id=project_id), max_size=max_costs))
    status_date = draw(st.dates(min_value=date(2024, 1, 1), max_value=date(2029, 12, 31)))
    return packages, costs, status_date


def match_score() -> st.SearchStrategy[float]:
    """Similarity score in [0, 1]."""
    return st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False)
