"""Unit tests for evm.compute_weekly_series (task 3.16, Req 26.5, 26.6)."""
from datetime import date

import pytest

from src.evm import (
    CostItemInput, SnapshotInput, WorkPackageInput, compute_project_metrics, compute_weekly_series,
)
from src.pv import ChangeOrderInput

START, FINISH = date(2026, 1, 1), date(2026, 1, 10)
PACKAGES = [
    WorkPackageInput("A", 1000.0, START, FINISH, 100.0),
    WorkPackageInput("B", 500.0, START, FINISH, 50.0),
]
ITEMS = [CostItemInput(1000.0, "A"), CostItemInput(500.0, "B")]
ORDERS = [
    ChangeOrderInput(100.0, date(2026, 1, 8), "approved", "A"),
    ChangeOrderInput(50.0, date(2026, 1, 3), "pending", "A"),
    ChangeOrderInput(200.0, date(2026, 1, 20), "approved", "B"),  # after the Status_Date
]
SNAPSHOTS = [
    SnapshotInput("A", date(2026, 1, 5), 40.0, 300.0),
    SnapshotInput("A", date(2026, 1, 10), 100.0, 900.0),
    SnapshotInput("B", date(2026, 1, 10), 50.0, 200.0),
]


def _series():
    return compute_weekly_series(PACKAGES, ITEMS, None, ORDERS, SNAPSHOTS, FINISH, "linear")


def test_one_point_per_snapshot_date_in_order():
    assert [p.date for p in _series()] == [date(2026, 1, 5), date(2026, 1, 10)]


def test_package_without_snapshot_counts_zero_percent_and_cost():
    p = _series()[0]  # 2026-01-05: B has no snapshot yet; linear fraction 5/10
    assert p.bac == pytest.approx(1500.0)
    assert p.pv == pytest.approx(750.0)
    assert p.ev == pytest.approx(400.0)
    assert p.ac == pytest.approx(300.0)
    assert p.cpi == pytest.approx(400 / 300)
    assert p.spi == pytest.approx(400 / 750)


def test_budgets_and_bac_taken_at_each_date():
    p = _series()[1]  # 2026-01-10: approved +100 on A counts; pending and later order do not
    assert p.bac == pytest.approx(1600.0)
    assert p.pv == pytest.approx(1600.0)
    assert p.ev == pytest.approx(1100.0 + 250.0)
    assert p.ac == pytest.approx(1100.0)
    assert p.cpi == pytest.approx(1350 / 1100)
    assert p.spi == pytest.approx(1350 / 1600)


def test_last_point_matches_status_date_metrics():
    last = _series()[-1]
    m = compute_project_metrics(PACKAGES, ITEMS, None, ORDERS, SNAPSHOTS, FINISH, "linear")
    assert (last.bac, last.pv, last.ev, last.ac) == pytest.approx((m.bac, m.pv, m.ev, m.ac))


def test_no_snapshots_gives_empty_series_and_zero_ac():
    assert compute_weekly_series(PACKAGES, ITEMS, None, ORDERS, [], FINISH, "linear") == []
    m = compute_project_metrics(PACKAGES, ITEMS, None, ORDERS, [], FINISH, "linear")
    assert m.ac == 0.0 and m.cpi is None
