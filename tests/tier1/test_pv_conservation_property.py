"""Task 3.18. Property 34: PV distribution conservation.
Validates: Requirements 7.12, 7.16
"""
from datetime import date, timedelta
from hypothesis import given, strategies as st
from src.pv import DISTRIBUTIONS, fraction_at, project_pv, spread_amount

dates = st.dates(min_value=date(2024, 1, 1), max_value=date(2029, 12, 31))
totals = st.integers(-5_000_000_000, 5_000_000_000).map(lambda c: c / 100)     # either sign
dist = st.sampled_from(DISTRIBUTIONS)


@st.composite
def interval(draw):
    start = draw(dates)
    return start, start + timedelta(days=draw(st.integers(0, 400)))


@given(total=totals, span=interval(), d=dist)
def test_daily_amounts_sum_to_the_total_within_a_cent(total, span, d):
    start, finish = span
    daily = spread_amount(total, start, finish, d)
    assert len(daily) == (finish - start).days + 1
    assert abs(sum(daily.values()) - total) <= 0.01
    assert min(daily) == start and max(daily) == finish


@given(total=st.integers(0, 5_000_000_000).map(lambda c: c / 100), span=interval(), d=dist)
def test_a_positive_total_never_spreads_a_negative_day(total, span, d):
    assert all(v >= -1e-6 for v in spread_amount(total, *span, d).values())


@given(total=totals, span=interval(), d=dist)
def test_cumulative_daily_amounts_equal_fraction_at(total, span, d):
    start, finish = span
    daily = spread_amount(total, start, finish, d)
    running = 0.0
    for day in sorted(daily):
        running += daily[day]
        assert abs(running - total * fraction_at(day, start, finish, d)) <= 0.01


@given(total=totals, span=interval(), d=dist)
def test_pv_equals_the_total_on_and_after_the_finish(total, span, d):
    start, finish = span
    for on in (finish, finish + timedelta(days=45)):
        pv = project_pv(on, {"a": total}, {"a": span}, 0.0, span, [], d)
        assert abs(pv.total - total) <= 0.01
