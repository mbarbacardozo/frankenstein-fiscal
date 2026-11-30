"""Task 3.19. Property 35: cumulative PV steps with Change_Orders and converges to BAC_current.
Validates: Requirements 7.14, 7.15, 7.17
"""
from datetime import date, timedelta
from hypothesis import given, settings, strategies as st
from src.evm import bac_current
from src.pv import DISTRIBUTIONS, ChangeOrderInput, fraction_at, project_pv, spread_amount

BASE = date(2026, 1, 1)
TOL = 0.05


@st.composite
def scenario(draw):
    n = draw(st.integers(1, 4))
    ranges, totals = {}, {}
    for i in range(n):
        start = BASE + timedelta(days=draw(st.integers(0, 60)))
        ranges[f"p{i}"] = (start, start + timedelta(days=draw(st.integers(0, 120))))
        totals[f"p{i}"] = draw(st.integers(0, 100_000_000)) / 100
    unmatched = draw(st.integers(0, 10_000_000)) / 100
    project = (min(r[0] for r in ranges.values()), max(r[1] for r in ranges.values()))
    orders = [ChangeOrderInput(
        amount=draw(st.integers(-20_000_000, 20_000_000)) / 100,
        date=BASE + timedelta(days=draw(st.integers(-30, 260))),
        status=draw(st.sampled_from(["approved", "approved", "pending"])),
        wbs_code=draw(st.sampled_from(list(ranges)))) for _ in range(draw(st.integers(0, 5)))]
    return ranges, totals, unmatched, project, orders, draw(st.sampled_from(DISTRIBUTIONS))


def _pv(on, s):
    ranges, totals, unmatched, project, orders, dist = s
    return project_pv(on, totals, ranges, unmatched, project, orders, dist).total


def _reference(on, s):
    """Independent PV: day-by-day cumulative spread plus approved orders on or before `on`."""
    ranges, totals, unmatched, project, orders, dist = s
    total = 0.0
    for code, amount in totals.items():
        total += sum(v for d, v in spread_amount(amount, *ranges[code], dist).items() if d <= on)
    total += sum(v for d, v in spread_amount(unmatched, *project, dist).items() if d <= on)
    return total + sum(o.amount for o in orders if o.status == "approved" and o.date <= on)


@settings(max_examples=60, deadline=None)
@given(s=scenario(), offset=st.integers(-10, 300))
def test_pv_is_calendarized_budget_plus_approved_orders_on_or_before_the_date(s, offset):
    on = BASE + timedelta(days=offset)
    assert abs(_pv(on, s) - _reference(on, s)) <= TOL


@settings(max_examples=60, deadline=None)
@given(s=scenario(), a=st.integers(-10, 300), b=st.integers(-10, 300))
def test_pv_increase_is_bounded_below_by_the_deductive_orders_in_the_interval(s, a, b):
    d1, d2 = BASE + timedelta(days=min(a, b)), BASE + timedelta(days=max(a, b))
    orders = s[4]
    deductive = sum(o.amount for o in orders if o.status == "approved" and o.amount < 0 and d1 < o.date <= d2)
    assert _pv(d2, s) - _pv(d1, s) >= deductive - TOL
    if not any(o.status == "approved" and o.amount < 0 for o in orders):
        assert _pv(d2, s) >= _pv(d1, s) - TOL            # monotonic without deductive orders


@settings(max_examples=60, deadline=None)
@given(s=scenario(), extra=st.integers(0, 200))
def test_pv_converges_to_bac_current_on_and_after_the_latest_planned_finish(s, extra):
    ranges, totals, unmatched, project, orders, dist = s
    finish = max(project[1], *(r[1] for r in ranges.values()))
    on = finish + timedelta(days=extra)
    bac_original = sum(totals.values()) + unmatched
    assert abs(_pv(on, s) - bac_current(bac_original, orders, on)) <= TOL


@settings(max_examples=40, deadline=None)
@given(s=scenario())
def test_an_order_is_added_in_full_never_scaled_by_the_distribution(s):
    ranges, totals, unmatched, project, orders, dist = s
    co = ChangeOrderInput(amount=1234.56, date=BASE + timedelta(days=10), status="approved", wbs_code=next(iter(ranges)))
    with_co = project_pv(co.date, totals, ranges, unmatched, project, [*orders, co], dist).total
    without = project_pv(co.date, totals, ranges, unmatched, project, orders, dist).total
    assert abs((with_co - without) - 1234.56) <= TOL
    assert fraction_at(co.date, *project, dist) <= 1.0
