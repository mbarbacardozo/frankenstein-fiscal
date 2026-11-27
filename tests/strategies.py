"""Shared Hypothesis strategies and profile for all property tests."""
from __future__ import annotations

from datetime import date, timedelta

from hypothesis import HealthCheck, settings, strategies as st

from src.config import ABBREVIATIONS
from src.models import (
    CbsRow,
    ChangeOrderRecord,
    CostItemRecord,
    SnapshotRecord,
    WorkPackageRecord,
)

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


# ---------------------------------------------------------------------------
# Revised-requirements strategies (task 1.4)
# ---------------------------------------------------------------------------

PV_DISTRIBUTIONS = ("linear", "front_loaded", "back_loaded", "s_curve")


def scope_description() -> st.SearchStrategy[str]:
    """Scope_Description: empty, whitespace-only, or a short non-blank text."""
    non_blank = st.lists(st.sampled_from(_WORDS), min_size=1, max_size=8).map(" ".join)
    blank = st.sampled_from(["", " ", "   ", "\t"])
    return st.one_of(blank, non_blank, non_blank)


def pv_distribution() -> st.SearchStrategy[str]:
    """One of the supported PV_Distribution names."""
    return st.sampled_from(PV_DISTRIBUTIONS)


def _cents(value: int) -> float:
    return value / 100


@st.composite
def boq_hierarchy(draw, project_id: str = "P01", max_chapters: int = 3,
                  max_subchapters: int = 3, max_items: int = 4) -> list[CbsRow]:
    """Valid CBS rows: chapters ``N.``, sub-chapters ``N.N``, items ``N.N.N``.

    Each Cost_Item total equals quantity * unit_price (cent precision) and each
    chapter or sub-chapter total equals the sum of its direct children. Every
    parent precedes its children. ``amount`` is None or equal to ``total``.
    """
    rows: list[CbsRow] = []
    n_chapters = draw(st.integers(1, max_chapters))
    for c in range(1, n_chapters + 1):
        chapter_idx = len(rows)
        rows.append(None)  # placeholder, filled once the total is known
        chapter_cents = 0
        n_subs = draw(st.integers(1, max_subchapters))
        for s in range(1, n_subs + 1):
            sub_idx = len(rows)
            rows.append(None)
            sub_cents = 0
            for i in range(1, draw(st.integers(1, max_items)) + 1):
                qty = draw(st.integers(1, 1000))
                price_cents = draw(st.integers(0, 1_000_000))
                total_cents = qty * price_cents
                sub_cents += total_cents
                total = _cents(total_cents)
                rows.append(CbsRow(
                    project_id=project_id, code=f"{c}.{s}.{i}", parent_code=f"{c}.{s}",
                    row_type="item",
                    description=" ".join(draw(st.lists(st.sampled_from(_WORDS), min_size=1, max_size=4))),
                    unit=draw(st.sampled_from(["h", "day", "m3", "ton-km", "m", "u"])),
                    quantity=float(qty), unit_price=_cents(price_cents), total=total,
                    amount=draw(st.sampled_from([None, total])),
                ))
            chapter_cents += sub_cents
            rows[sub_idx] = CbsRow(
                project_id=project_id, code=f"{c}.{s}", parent_code=f"{c}.",
                row_type="chapter", description=f"Sub-chapter {c}.{s}",
                unit=None, quantity=None, unit_price=None, total=_cents(sub_cents),
            )
        rows[chapter_idx] = CbsRow(
            project_id=project_id, code=f"{c}.", parent_code=None,
            row_type="chapter", description=f"Chapter {c}",
            unit=None, quantity=None, unit_price=None, total=_cents(chapter_cents),
        )
    return rows


BOQ_DEFECTS = (
    "item_total", "chapter_total", "amount_mismatch", "duplicate_code",
    "missing_parent", "bad_code_format", "chapter_with_unit", "item_without_unit",
    "item_zero_quantity",
)


def inject_boq_defect(rows: list[CbsRow], defect: str, index: int = 0) -> list[CbsRow]:
    """Return a copy of ``rows`` with one defect of the named kind injected.

    ``index`` selects the target among the rows that can carry the defect (modulo
    their count). The input list and its records are never mutated.
    """
    from dataclasses import replace

    out = [replace(r) for r in rows]
    items = [i for i, r in enumerate(out) if r.row_type == "item"]
    chapters = [i for i, r in enumerate(out) if r.row_type == "chapter"]
    subs = [i for i, r in enumerate(out) if r.row_type == "chapter" and r.parent_code]
    if defect == "item_total":
        t = out[items[index % len(items)]]
        t.total = round(t.total + 1.0, 2)
        t.amount = None
    elif defect == "chapter_total":
        out[chapters[index % len(chapters)]].total += 1.0
    elif defect == "amount_mismatch":
        t = out[items[index % len(items)]]
        t.amount = round(t.total + 1.0, 2)
    elif defect == "duplicate_code":
        out[items[-1]].code = out[items[0]].code if len(items) > 1 else out[items[0]].code
        if len(items) == 1:
            out.append(replace(out[items[0]]))
    elif defect == "missing_parent":
        out[items[index % len(items)]].parent_code = "99.99"
    elif defect == "bad_code_format":
        out[items[index % len(items)]].code = "1-1-x"
    elif defect == "chapter_with_unit":
        out[chapters[index % len(chapters)]].unit = "m3"
    elif defect == "item_without_unit":
        out[items[index % len(items)]].unit = ""
    elif defect == "item_zero_quantity":
        out[items[index % len(items)]].quantity = 0.0
    else:
        raise ValueError(f"unknown defect {defect!r}")
    return out


@st.composite
def boq_hierarchy_with_defect(draw, project_id: str = "P01"):
    """Return (defective_rows, defect_name)."""
    rows = draw(boq_hierarchy(project_id=project_id))
    defect = draw(st.sampled_from(BOQ_DEFECTS))
    return inject_boq_defect(rows, defect, draw(st.integers(0, 50))), defect


@st.composite
def change_orders(draw, status_date: date | None = None, wbs_codes: list[str] | None = None,
                  project_id: str = "P01", max_orders: int = 6) -> list[ChangeOrderRecord]:
    """Change_Orders with unique ids; additive or deductive, approved or pending,
    dated before, on or after the Status_Date."""
    sd = status_date or draw(st.dates(min_value=date(2025, 1, 1), max_value=date(2028, 12, 31)))
    codes = wbs_codes or ["1.1", "1.2", "1.3"]
    n = draw(st.integers(0, max_orders))
    orders = []
    for k in range(n):
        magnitude = draw(st.integers(1, 5_000_000_00))
        sign = draw(st.sampled_from([1, -1]))
        orders.append(ChangeOrderRecord(
            project_id=project_id,
            co_id=f"CO-{k + 1:03d}",
            wbs_code=draw(st.sampled_from(codes)),
            description=draw(st.sampled_from(_WORDS)),
            amount_usd=sign * magnitude / 100,
            status=draw(st.sampled_from(["approved", "pending"])),
            date=sd + timedelta(days=draw(st.integers(-365, 365))),
        ))
    return orders


@st.composite
def snapshot_history(draw, project_id: str = "P01", wbs_code: str = "1.1",
                     start: date | None = None, max_weeks: int = 20) -> list[SnapshotRecord]:
    """Weekly Weekly_Snapshots (7-day steps) with non-decreasing percent and cumulative cost."""
    first = start or draw(st.dates(min_value=date(2024, 1, 1), max_value=date(2027, 12, 31)))
    n = draw(st.integers(1, max_weeks))
    pct, cost = 0.0, 0
    out = []
    for w in range(n):
        pct = min(100.0, pct + draw(st.integers(0, 2000)) / 100)
        cost += draw(st.integers(0, 1_000_000_00))
        out.append(SnapshotRecord(
            project_id=project_id, wbs_code=wbs_code,
            snapshot_date=first + timedelta(weeks=w),
            actual_percent=pct, actual_cost_usd=_cents(cost),
        ))
    return out


@st.composite
def abbreviation_text(draw) -> str:
    """Text mixing configured abbreviations (including case variants and the
    case-sensitive ``END``), plain words and punctuation."""
    abbrs = [e.abbr for e in ABBREVIATIONS]
    variants = abbrs + [a.lower() for a in abbrs] + [a.upper() for a in abbrs]
    token = st.one_of(st.sampled_from(variants), st.sampled_from(_WORDS),
                      st.sampled_from(["de", "y", "1.2", "-", "/"]))
    return " ".join(draw(st.lists(token, min_size=0, max_size=8)))


def score_vector(min_size: int = 1, max_size: int = 8) -> st.SearchStrategy[list[float]]:
    """Similarity scores in [0, 1], one per candidate Work_Package."""
    return st.lists(match_score(), min_size=min_size, max_size=max_size)
