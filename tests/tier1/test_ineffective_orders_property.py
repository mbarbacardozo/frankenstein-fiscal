"""Task 3.21. Property 37: ineffective Change_Orders leave Status_Date metrics unchanged.
Validates: Requirements 7.18, 25.7, 25.11
"""
from datetime import date, timedelta
from hypothesis import given, settings, strategies as st
from src.evm import CostItemInput, SnapshotInput, WorkPackageInput, compute_project_metrics
from src.pv import DISTRIBUTIONS, ChangeOrderInput

STATUS = date(2026, 6, 30)
FIELDS = ("bac", "pv", "ev", "ac", "cv", "sv", "cpi", "spi", "eac", "etc", "vac", "tcpi",
          "bac_original", "approved_total", "pv_unmatched")
PKG_FIELDS = ("bac", "pv", "ev", "ac", "cv", "sv", "cpi", "spi", "eac", "etc", "vac", "tcpi")


@st.composite
def project(draw):
    n = draw(st.integers(1, 4))
    packages, snaps, items = [], [], []
    for i in range(n):
        start = date(2026, 1, 1) + timedelta(days=draw(st.integers(0, 150)))
        code = f"1.{i + 1}"
        packages.append(WorkPackageInput(code, draw(st.integers(1, 100_000_000)) / 100, start,
                                         start + timedelta(days=draw(st.integers(0, 200))),
                                         draw(st.integers(0, 10_000)) / 100))
        snaps.append(SnapshotInput(code, STATUS - timedelta(days=draw(st.integers(0, 20))),
                                   draw(st.integers(0, 10_000)) / 100, draw(st.integers(0, 50_000_000)) / 100))
        items.append(CostItemInput(draw(st.integers(0, 20_000_000)) / 100, draw(st.sampled_from([code, None]))))
    effective = [ChangeOrderInput(draw(st.integers(-5_000_000, 5_000_000)) / 100,
                                  STATUS - timedelta(days=draw(st.integers(0, 120))), "approved",
                                  draw(st.sampled_from([p.code for p in packages])))
                 for _ in range(draw(st.integers(0, 3)))]
    return packages, items, snaps, effective, draw(st.sampled_from(DISTRIBUTIONS))


@st.composite
def ineffective(draw, codes):
    out = []
    for _ in range(draw(st.integers(1, 5))):
        pending = draw(st.booleans())
        when = STATUS + timedelta(days=draw(st.integers(1, 300))) if not pending else \
            STATUS + timedelta(days=draw(st.integers(-200, 300)))
        out.append(ChangeOrderInput(draw(st.integers(-20_000_000, 20_000_000)) / 100, when,
                                    "pending" if pending else "approved", draw(st.sampled_from(codes))))
    return out


@settings(max_examples=80, deadline=None)
@given(data=st.data(), p=project())
def test_pending_and_later_dated_orders_change_no_metric(data, p):
    packages, items, snaps, effective, dist = p
    extra = data.draw(ineffective([x.code for x in packages]))
    base = compute_project_metrics(packages, items, None, effective, snaps, STATUS, dist)
    changed = compute_project_metrics(packages, items, None, [*effective, *extra], snaps, STATUS, dist)
    for name in FIELDS:
        assert getattr(changed, name) == getattr(base, name), name
    for a, b in zip(base.packages, changed.packages):
        for name in PKG_FIELDS:
            assert getattr(a, name) == getattr(b, name), (a.code, name)
    assert changed.pending_total == base.pending_total + sum(c.amount for c in extra if c.status == "pending")
