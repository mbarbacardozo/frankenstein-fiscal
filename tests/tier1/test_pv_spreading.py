"""Task 3.17: PV spreading and the Change_Order step, hand-computed.
Requirements: 7.12, 7.13, 7.18, 17.17, 17.21
"""
from datetime import date, timedelta
import pytest
from src import db, demo, detail
from src.evm import CostItemInput, SnapshotInput, WorkPackageInput, compute_project_metrics
from src.pv import ChangeOrderInput, fraction_at, project_pv, pv_series, spread_amount

START = date(2026, 1, 1)
FINISH = date(2026, 1, 10)            # 10 days, both ends inclusive
DAY5 = date(2026, 1, 5)
PKG = {"1.1": 1000.0}
RANGES = {"1.1": (START, FINISH)}


def _pv(on, dist, cos=(), unmatched=0.0, project=(START, FINISH)):
    return project_pv(on, PKG, RANGES, unmatched, project, list(cos), dist)


def test_linear_ten_day_line_gives_100_per_day():
    daily = spread_amount(1000.0, START, FINISH, "linear")
    assert len(daily) == 10
    assert all(v == pytest.approx(100.0) for v in daily.values())
    assert sum(daily.values()) == pytest.approx(1000.0)


@pytest.mark.parametrize("dist,expected", [("linear", 500.0), ("front_loaded", 750.0),
                                           ("back_loaded", 250.0), ("s_curve", 500.0)])
def test_cumulative_value_at_day_five(dist, expected):
    assert _pv(DAY5, dist).total == pytest.approx(expected)
    assert fraction_at(DAY5, START, FINISH, dist) * 1000 == pytest.approx(expected)


def test_nothing_before_start_and_everything_after_finish():
    for dist in ("linear", "front_loaded", "back_loaded", "s_curve"):
        assert _pv(START - timedelta(days=1), dist).total == 0
        assert _pv(FINISH + timedelta(days=30), dist).total == pytest.approx(1000.0)


def test_approved_change_order_steps_pv_by_its_full_amount_on_its_date():
    co = ChangeOrderInput(amount=500.0, date=DAY5, status="approved", wbs_code="1.1")
    before = _pv(DAY5 - timedelta(days=1), "linear", [co]).total        # day 4: 400
    on_day = _pv(DAY5, "linear", [co]).total
    assert before == pytest.approx(400.0)
    assert on_day == pytest.approx(500.0 + 500.0)                       # 500 calendarized + the full 500 (not 500 x 0.5)
    assert on_day - _pv(DAY5, "linear").total == pytest.approx(500.0)
    assert _pv(FINISH + timedelta(days=5), "linear", [co]).total == pytest.approx(1500.0)   # stays afterwards


def test_deductive_order_steps_pv_down_by_its_amount():
    co = ChangeOrderInput(amount=-200.0, date=DAY5, status="approved")
    assert _pv(DAY5, "linear", [co]).total == pytest.approx(500.0 - 200.0)
    assert _pv(DAY5 - timedelta(days=1), "linear", [co]).total == pytest.approx(400.0)
    assert _pv(FINISH + timedelta(days=1), "linear", [co]).total == pytest.approx(800.0)


def test_pending_change_order_never_counts():
    co = ChangeOrderInput(amount=500.0, date=START, status="pending")
    assert _pv(DAY5, "linear", [co]).total == pytest.approx(500.0)


def test_unmatched_item_spreads_over_the_project_duration():
    project = (date(2026, 1, 1), date(2026, 1, 20))                      # 20 days, wider than the package
    pv = _pv(date(2026, 1, 10), "linear", unmatched=2000.0, project=project)
    assert pv.unmatched == pytest.approx(1000.0)                         # 10 of 20 days
    assert pv.matched == pytest.approx(1000.0)
    series = dict(pv_series(START, date(2026, 1, 20), PKG, RANGES, 2000.0, project, []))
    assert series[date(2026, 1, 20)] == pytest.approx(3000.0)


def test_status_date_metrics_ignore_a_later_dated_and_a_pending_order():
    pkgs = [WorkPackageInput("1.1", 1000.0, START, FINISH, 40.0)]
    items = [CostItemInput(1000.0, "1.1")]
    snaps = [SnapshotInput("1.1", DAY5, 40.0, 450.0)]
    base = compute_project_metrics(pkgs, items, None, [], snaps, DAY5)
    later = ChangeOrderInput(300.0, date(2026, 3, 1), "approved", "1.1")
    pending = ChangeOrderInput(700.0, date(2026, 1, 2), "pending", "1.1")
    with_orders = compute_project_metrics(pkgs, items, None, [later, pending], snaps, DAY5)
    for name in ("bac", "pv", "ev", "ac", "cpi", "spi", "eac", "etc", "vac", "tcpi", "approved_total"):
        assert getattr(with_orders, name) == getattr(base, name), name
    assert with_orders.pending_total == 700.0 and base.pending_total == 0.0
    assert base.bac == 1000.0 and base.pv == pytest.approx(500.0) and base.ev == pytest.approx(400.0)


def test_chapter_rows_add_nothing_to_pv():
    """Only Cost_Items reach the PV: the budget split of the detail view equals the item totals."""
    store = db.get_store("t317")[0]
    try:
        demo.load_demo_portfolio(store)
        p = next(p for p in db.list_projects(store) if p.project_id == "P01")
        rows = db.get_cbs_rows(store, p.id)
        chapters = [r for r in rows if r.row_type == "chapter"]
        assert chapters and all(r.total > 0 for r in chapters)
        items_total = sum(r.total for r in rows if r.row_type == "item")
        split = detail.build_project_detail(store, p).split
        assert split.cbs_total == pytest.approx(items_total)
        assert sum(r.amount for r in db.get_cost_items(store, p.id)) == pytest.approx(items_total)
        assert split.cbs_total < items_total + sum(r.total for r in chapters)
    finally:
        db.close_store("t317")
