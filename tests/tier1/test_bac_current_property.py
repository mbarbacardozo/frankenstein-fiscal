"""Task 3.20. Property 36: BAC_current by date.
Validates: Requirements 25.6, 25.8, 25.11
"""
from datetime import date, timedelta
from hypothesis import given, strategies as st
from src.evm import bac_current
from src.pv import ChangeOrderInput

BASE = date(2026, 6, 1)
cents = st.integers(-50_000_000, 50_000_000).map(lambda c: c / 100)
orders = st.lists(st.builds(
    ChangeOrderInput, amount=cents, date=st.integers(-200, 200).map(lambda d: BASE + timedelta(days=d)),
    status=st.sampled_from(["approved", "pending"]), wbs_code=st.sampled_from(["1.1", "1.2"])), max_size=8)
original = st.integers(0, 500_000_000).map(lambda c: c / 100)
on = st.integers(-250, 250).map(lambda d: BASE + timedelta(days=d))


@given(o=original, cos=orders, d=on)
def test_bac_is_original_plus_approved_orders_dated_on_or_before_the_date(o, cos, d):
    expected = o + sum(c.amount for c in cos if c.status == "approved" and c.date <= d)
    assert abs(bac_current(o, cos, d) - expected) <= 1e-6


@given(o=original, d=on)
def test_without_orders_bac_current_equals_bac_original(o, d):
    assert bac_current(o, [], d) == o


@given(o=original, cos=orders, d=on)
def test_pending_and_later_dated_orders_are_ignored(o, cos, d):
    effective = [c for c in cos if c.status == "approved" and c.date <= d]
    assert abs(bac_current(o, cos, d) - bac_current(o, effective, d)) <= 1e-6


@given(o=original, cos=orders, d=on)
def test_a_deductive_order_lowers_and_an_additive_order_raises(o, cos, d):
    base = bac_current(o, cos, d)
    down = ChangeOrderInput(-1000.0, d, "approved", "1.1")
    up = ChangeOrderInput(1000.0, d, "approved", "1.1")
    assert abs(bac_current(o, [*cos, down], d) - (base - 1000.0)) <= 1e-6
    assert abs(bac_current(o, [*cos, up], d) - (base + 1000.0)) <= 1e-6


@given(o=original, cos=orders, d1=on, d2=on)
def test_only_the_orders_between_two_dates_explain_the_change(o, cos, d1, d2):
    lo, hi = sorted([d1, d2])
    between = sum(c.amount for c in cos if c.status == "approved" and lo < c.date <= hi)
    assert abs((bac_current(o, cos, hi) - bac_current(o, cos, lo)) - between) <= 1e-6
