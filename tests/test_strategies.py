"""Sanity checks for the shared strategies added in task 1.4."""
from __future__ import annotations

from datetime import date, timedelta

from hypothesis import given, strategies as st

from tests.strategies import (
    BOQ_DEFECTS,
    PV_DISTRIBUTIONS,
    abbreviation_text,
    boq_hierarchy,
    boq_hierarchy_with_defect,
    change_orders,
    inject_boq_defect,
    pv_distribution,
    scope_description,
    score_vector,
    snapshot_history,
)


@given(boq_hierarchy())
def test_boq_hierarchy_is_consistent(rows):
    by_code = {r.code: r for r in rows}
    assert len(by_code) == len(rows)
    for r in rows:
        if r.row_type == "item":
            assert abs(r.total - r.quantity * r.unit_price) <= 0.01
            assert r.amount is None or r.amount == r.total
        else:
            assert r.unit is None and r.quantity is None and r.unit_price is None
            kids = [k for k in rows if k.parent_code == r.code]
            assert kids and abs(r.total - sum(k.total for k in kids)) <= 0.01
        if r.parent_code:
            assert r.parent_code in by_code


@given(boq_hierarchy(), st.sampled_from(BOQ_DEFECTS), st.integers(0, 20))
def test_defect_injector_changes_rows_without_mutating_input(rows, defect, idx):
    before = [(r.code, r.total, r.unit, r.quantity, r.amount, r.parent_code) for r in rows]
    out = inject_boq_defect(rows, defect, idx)
    assert before == [(r.code, r.total, r.unit, r.quantity, r.amount, r.parent_code) for r in rows]
    assert out != rows


@given(boq_hierarchy_with_defect())
def test_defect_strategy_returns_known_defect(pair):
    _, defect = pair
    assert defect in BOQ_DEFECTS


@given(st.data())
def test_change_orders_cover_signs_and_bounds(data):
    sd = date(2026, 11, 30)
    orders = data.draw(change_orders(status_date=sd))
    assert len({o.co_id for o in orders}) == len(orders)
    for o in orders:
        assert o.amount_usd != 0 and o.status in ("approved", "pending")
        assert abs((o.date - sd).days) <= 365


@given(snapshot_history())
def test_snapshot_history_is_weekly_and_non_decreasing(snaps):
    for a, b in zip(snaps, snaps[1:]):
        assert b.snapshot_date - a.snapshot_date == timedelta(days=7)
        assert b.actual_percent >= a.actual_percent
        assert b.actual_cost_usd >= a.actual_cost_usd
    assert all(0 <= s.actual_percent <= 100 for s in snaps)


@given(scope_description(), pv_distribution(), abbreviation_text(), score_vector())
def test_simple_strategies(scope, dist, text, scores):
    assert isinstance(scope, str) and isinstance(text, str)
    assert dist in PV_DISTRIBUTIONS
    assert scores and all(0.0 <= s <= 1.0 for s in scores)
