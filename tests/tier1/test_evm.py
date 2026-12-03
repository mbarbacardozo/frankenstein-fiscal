"""Unit tests for the EVM engine (task 3.3). Expected values are hand-computed.

Base package: budget 1000, planned 2026-01-01..2026-01-10 (10 days, linear),
so the PV fraction on 2026-01-05 is 5/10.
"""
from datetime import date

import pytest

from src.evm import (
    CostItemInput, SnapshotInput, WorkPackageInput, classify_state, compute_package_metrics,
    compute_project_metrics, compute_weekly_series, main_variance_driver, top_k_by_variance,
)
from src.models import PackageMetrics
from src.pv import ChangeOrderInput

START, FINISH, STATUS = date(2026, 1, 1), date(2026, 1, 10), date(2026, 1, 5)
PKG = WorkPackageInput("A", 1000.0, START, FINISH, 40.0)


def _snap(cost, pct=40.0, d=STATUS, code="A"):
    return SnapshotInput(code, d, pct, cost)


# ---------- package metrics ----------

def test_package_metrics_all_defined():
    m = compute_package_metrics(PKG, 1000.0, [], _snap(500.0), STATUS, "linear")
    assert (m.bac, m.pv, m.ev, m.ac) == pytest.approx((1000, 500, 400, 500))
    assert (m.cv, m.sv) == pytest.approx((-100, -100))
    assert (m.cpi, m.spi) == pytest.approx((0.8, 0.8))
    assert (m.eac, m.etc, m.vac, m.tcpi) == pytest.approx((1250, 750, -250, 1.2))


def test_package_without_snapshot_has_zero_ac_and_undefined_cost_metrics():
    m = compute_package_metrics(PKG, 1000.0, [], None, STATUS, "linear")
    assert m.ac == 0.0
    assert m.cpi is None and m.eac is None and m.etc is None and m.vac is None
    assert m.tcpi == pytest.approx(600 / 1000)
    assert m.spi == pytest.approx(0.8)


def test_package_spi_undefined_when_pv_is_zero():
    m = compute_package_metrics(PKG, 1000.0, [], _snap(100.0), date(2025, 12, 31), "linear")
    assert m.pv == 0.0 and m.spi is None
    assert m.cpi == pytest.approx(400 / 100)


def test_package_tcpi_undefined_when_bac_equals_ac():
    m = compute_package_metrics(PKG, 1000.0, [], _snap(1000.0), STATUS, "linear")
    assert m.tcpi is None
    assert m.cpi == pytest.approx(0.4)


def test_package_zero_percent_gives_zero_cpi_and_undefined_eac():
    pkg = WorkPackageInput("A", 1000.0, START, FINISH, 0.0)
    m = compute_package_metrics(pkg, 1000.0, [], _snap(100.0, 0.0), STATUS, "linear")
    assert m.cpi == 0.0
    assert m.eac is None and m.etc is None and m.vac is None
    assert m.tcpi == pytest.approx(1000 / 900)


def test_package_deductive_and_future_change_orders():
    orders = [
        ChangeOrderInput(-200.0, date(2026, 1, 3), "approved", "A"),   # deductive, counts
        ChangeOrderInput(300.0, date(2026, 1, 9), "approved", "A"),    # future, ignored
        ChangeOrderInput(50.0, date(2026, 1, 2), "pending", "A"),      # pending, ignored
        ChangeOrderInput(999.0, date(2026, 1, 2), "approved", "B"),    # other package, ignored
    ]
    m = compute_package_metrics(PKG, 1000.0, orders, _snap(500.0), STATUS, "linear")
    assert m.bac == pytest.approx(800)
    assert m.pv == pytest.approx(500 - 200)
    assert m.ev == pytest.approx(320)
    assert m.cpi == pytest.approx(320 / 500)


@pytest.mark.parametrize("pkg, field", [
    (WorkPackageInput("A", -1.0, START, FINISH, 10.0), "budget"),
    (WorkPackageInput("A", 1.0, START, FINISH, 100.1), "percent_complete"),
    (WorkPackageInput("A", 1.0, START, FINISH, -0.1), "percent_complete"),
])
def test_package_invalid_input_names_field(pkg, field):
    with pytest.raises(ValueError, match=field):
        compute_package_metrics(pkg, 0.0, [], None, STATUS, "linear")


def test_package_invalid_matched_total_and_snapshot():
    with pytest.raises(ValueError, match="matched_total"):
        compute_package_metrics(PKG, -1.0, [], None, STATUS, "linear")
    with pytest.raises(ValueError, match="actual_cost_usd"):
        compute_package_metrics(PKG, 0.0, [], _snap(-1.0), STATUS, "linear")
    with pytest.raises(ValueError, match="actual_percent"):
        compute_package_metrics(PKG, 0.0, [], _snap(1.0, 101.0), STATUS, "linear")


# ---------- project metrics ----------

PACKAGES = [PKG, WorkPackageInput("B", 500.0, START, FINISH, 50.0)]
ITEMS = [CostItemInput(1000.0, "A"), CostItemInput(500.0, "B"), CostItemInput(200.0, None)]
ORDERS = [
    ChangeOrderInput(-200.0, date(2026, 1, 3), "approved", "A"),
    ChangeOrderInput(300.0, date(2026, 1, 9), "approved", "B"),   # after the Status_Date
    ChangeOrderInput(50.0, date(2026, 1, 2), "pending", "A"),
]
SNAPSHOTS = [
    SnapshotInput("A", date(2026, 1, 5), 40.0, 500.0),
    SnapshotInput("A", date(2026, 1, 10), 100.0, 900.0),   # after the Status_Date, ignored
    SnapshotInput("B", date(2026, 1, 4), 50.0, 200.0),
]


def test_project_metrics_hand_computed():
    m = compute_project_metrics(PACKAGES, ITEMS, None, ORDERS, SNAPSHOTS, STATUS, "linear")
    assert m.bac_original == pytest.approx(1500)
    assert m.bac == pytest.approx(1300)
    assert m.approved_total == pytest.approx(-200)
    assert m.pending_total == pytest.approx(50)
    assert m.pv_unmatched == 0.0               # PV comes from package budgets, not cost items
    assert m.pv == pytest.approx(500 + 250 - 200)
    assert m.ev == pytest.approx(320 + 250)
    assert m.ac == pytest.approx(700)          # latest snapshot on or before the Status_Date
    assert (m.cv, m.sv) == pytest.approx((570 - 700, 570 - 550))
    assert m.cpi == pytest.approx(570 / 700)
    assert m.spi == pytest.approx(570 / 550)
    assert m.eac == pytest.approx(1300 * 700 / 570)
    assert m.etc == pytest.approx(m.eac - 700)
    assert m.vac == pytest.approx(1300 - m.eac)
    assert m.tcpi == pytest.approx(730 / 600)
    assert [p.code for p in m.packages] == ["A", "B"]


def test_project_ev_is_sum_of_package_ev():
    m = compute_project_metrics(PACKAGES, ITEMS, None, ORDERS, SNAPSHOTS, STATUS, "linear")
    assert m.ev == pytest.approx(sum(p.ev for p in m.packages))
    assert m.ac == pytest.approx(sum(p.ac for p in m.packages))


def test_project_matches_mapping_overrides_item_code_and_unknown_is_unmatched():
    items = [CostItemInput(100.0, "A", "x"), CostItemInput(200.0, "Z")]
    m = compute_project_metrics(PACKAGES, items, {"x": "B"}, [], [], STATUS, "linear")
    # PV follows package budgets (1000 and 500, fraction 0.5), whatever the cost items match to
    assert m.pv == pytest.approx(500 + 250)
    assert m.pv_unmatched == 0.0


def test_project_without_snapshots_has_zero_ac_and_undefined_ratios():
    m = compute_project_metrics(PACKAGES, [], None, [], [], STATUS, "linear")
    assert m.ac == 0.0
    assert m.cpi is None and m.eac is None and m.etc is None and m.vac is None
    assert m.tcpi == pytest.approx((1500 - 650) / 1500)


def test_project_empty_has_all_undefined_and_zero_totals():
    m = compute_project_metrics([], [], None, [], [], STATUS, "linear")
    assert (m.bac, m.pv, m.ev, m.ac) == (0.0, 0.0, 0.0, 0.0)
    assert m.cpi is None and m.spi is None and m.eac is None and m.tcpi is None


def test_project_negative_bac_after_deduction_does_not_raise():
    pkgs = [WorkPackageInput("A", 100.0, START, FINISH, 0.0)]
    orders = [ChangeOrderInput(-150.0, date(2026, 1, 2), "approved", "A")]
    m = compute_project_metrics(pkgs, [], None, orders, [], STATUS, "linear")
    assert m.bac == pytest.approx(-50)


def test_project_invalid_inputs_name_the_field():
    with pytest.raises(ValueError, match="amount"):
        compute_project_metrics(PACKAGES, [CostItemInput(-1.0, "A")], None, [], [], STATUS, "linear")
    with pytest.raises(ValueError, match="budget"):
        compute_project_metrics([WorkPackageInput("A", -5.0, START, FINISH, 0.0)],
                                [], None, [], [], STATUS, "linear")
    with pytest.raises(ValueError, match="actual_cost_usd"):
        compute_project_metrics(PACKAGES, [], None, [], [_snap(-1.0)], STATUS, "linear")
    with pytest.raises(ValueError, match="percent_complete"):
        compute_project_metrics([WorkPackageInput("A", 1.0, START, FINISH, 101.0)],
                                [], None, [], [], STATUS, "linear")


# ---------- weekly series with a deductive Change_Order ----------

def test_weekly_series_deductive_change_order():
    pkgs = [WorkPackageInput("A", 1000.0, START, FINISH, 60.0)]
    items = [CostItemInput(1000.0, "A")]
    orders = [ChangeOrderInput(-100.0, date(2026, 1, 4), "approved", "A")]
    snaps = [SnapshotInput("A", date(2026, 1, 3), 30.0, 200.0),
             SnapshotInput("A", date(2026, 1, 7), 60.0, 500.0)]
    first, second = compute_weekly_series(pkgs, items, None, orders, snaps, date(2026, 1, 7), "linear")
    assert (first.bac, first.pv, first.ev, first.ac) == pytest.approx((1000, 300, 300, 200))
    assert (first.cpi, first.spi) == pytest.approx((1.5, 1.0))
    assert (second.bac, second.pv, second.ev, second.ac) == pytest.approx((900, 600, 540, 500))
    assert (second.cpi, second.spi) == pytest.approx((1.08, 0.9))


# ---------- classification ----------

@pytest.mark.parametrize("cpi, spi, eac, expected", [
    (1.0, 1.0, 1000.0, "alive"),
    (1.0, 0.9, 1000.0, "zombie"),
    (0.9, 1.0, 1000.0, "zombie"),
    (1.0, 0.5, 1000.0, "flatline"),
    (1.0, 1.0, 1200.0, "flatline"),   # EAC above 1.15 x BAC
    (None, 1.0, None, "alive"),
    (0.9, None, None, "zombie"),
    (None, None, None, "undetermined"),
])
def test_classify_state(cpi, spi, eac, expected):
    assert classify_state(cpi, spi, eac, 1000.0) == expected


# ---------- variance selection ----------

def _pm(code, cv):
    return PackageMetrics(code=code, bac=0, pv=0, ev=0, ac=0, cv=cv, sv=0)


def test_main_variance_driver_uses_absolute_cv():
    pk = [_pm("A", 50.0), _pm("B", -120.0), _pm("C", 100.0)]
    assert main_variance_driver(pk).code == "B"


def test_main_variance_driver_empty_raises():
    with pytest.raises(ValueError, match="packages"):
        main_variance_driver([])


def test_top_k_by_variance_order_and_bounds():
    pk = [_pm("A", 50.0), _pm("B", -120.0), _pm("C", 100.0), _pm("D", -10.0)]
    assert [m.code for m in top_k_by_variance(pk, 2)] == ["B", "C"]
    assert [m.code for m in top_k_by_variance(pk, 10)] == ["B", "C", "A", "D"]
    assert top_k_by_variance(pk, 0) == []
    assert top_k_by_variance([], 3) == []


def test_top_k_ties_are_stable():
    pk = [_pm("A", 10.0), _pm("B", -10.0), _pm("C", 10.0)]
    assert [m.code for m in top_k_by_variance(pk, 3)] == ["A", "B", "C"]
