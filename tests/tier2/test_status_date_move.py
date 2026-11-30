"""Task 13.14: a saved Progress_Report moves the project Status_Date; all metrics follow it.
Requirements: 21.15, 21.16
"""
from datetime import date
import pytest
from src import db, demo, detail, portfolio, progress

ORIGINAL = date(2026, 11, 30)


@pytest.fixture
def ctx():
    store = db.get_store("t1314")[0]
    demo.load_demo_portfolio(store)
    p = next(p for p in db.list_projects(store) if p.project_id == "P03")
    yield store, p
    db.close_store("t1314")


def _wp(store, p, code="3.2"):
    return next(w for w in db.get_work_packages(store, p.id) if w.wbs_code == code)


def _status(store, p):
    return db.get_project(store, p.id).status_date


def test_status_date_moves_to_the_report_date(ctx):
    store, p = ctx
    assert _status(store, p) == ORIGINAL
    r = progress.submit_progress_report(store, p, _wp(store, p), report_date=date(2026, 12, 7), percent=90)
    assert r.ok and _status(store, p) == date(2026, 12, 7)
    other = next(q for q in db.list_projects(store) if q.project_id == "P01")
    assert _status(store, other) == ORIGINAL                       # only the reported project moves


def test_metrics_series_and_state_use_the_new_data_date(ctx):
    store, p = ctx
    wp = _wp(store, p)
    before = portfolio.metrics_for_project(store, p)
    last_cost = max((s for s in db.get_snapshots(store, p.id) if s.wbs_code == wp.wbs_code),
                    key=lambda s: s.snapshot_date).actual_cost_usd
    r = progress.submit_progress_report(store, p, wp, report_date=date(2026, 12, 7), percent=95)
    moved = db.get_project(store, p.id)
    after = portfolio.metrics_for_project(store, moved)
    assert after.pv > before.pv                                    # PV evaluated one week later
    assert after.ev > before.ev                                    # new percent
    assert after.ac == pytest.approx(before.ac)                    # cost carried forward, counted at the new date
    pkg = next(m for m in after.packages if m.code == wp.wbs_code)
    assert pkg.ac == pytest.approx(last_cost)
    view = detail.build_project_detail(store, moved)
    assert view.state == r.state and view.project.status_date == date(2026, 12, 7)
    series = detail.build_series_data(store, moved)
    assert series.weekly[-1].date == date(2026, 12, 7)             # the new snapshot reaches the S-curve
    last = series.weekly[-1]
    assert (last.pv, last.ev, last.ac) == pytest.approx((after.pv, after.ev, after.ac))   # one data date


def test_rejected_save_leaves_the_status_date_unchanged(ctx):
    store, p = ctx
    wp = _wp(store, p)
    bad_date = progress.submit_progress_report(store, p, wp, report_date=ORIGINAL, percent=90)
    bad_pct = progress.submit_progress_report(store, p, wp, report_date=date(2026, 12, 7), percent=150)
    no_comment = progress.submit_progress_report(store, p, wp, report_date=date(2026, 12, 7),
                                                 percent=wp.percent_complete - 1)
    assert not (bad_date.ok or bad_pct.ok or no_comment.ok)
    assert _status(store, p) == ORIGINAL


def test_status_date_never_moves_backwards(ctx):
    store, p = ctx
    assert db.advance_status_date(store, p.id, date(2026, 11, 1)) == ORIGINAL
    assert db.advance_status_date(store, p.id, ORIGINAL) == ORIGINAL
    assert db.advance_status_date(store, p.id, date(2026, 12, 20)) == date(2026, 12, 20)
    assert db.advance_status_date(store, p.id, date(2026, 12, 1)) == date(2026, 12, 20)
    assert _status(store, p) == date(2026, 12, 20)


def test_status_date_is_part_of_the_save_transaction(ctx, monkeypatch):
    store, p = ctx
    wp = _wp(store, p)
    def boom(*a, **k):
        raise RuntimeError("fail after the date moved")
    real = db.advance_status_date
    def move_then_fail(*a, **k):
        real(*a, **k)
        boom()
    monkeypatch.setattr(db, "advance_status_date", move_then_fail)
    with pytest.raises(RuntimeError):
        progress.submit_progress_report(store, p, wp, report_date=date(2026, 12, 7), percent=90)
    assert _status(store, p) == ORIGINAL
    assert db.list_progress_reports(store) == []
    assert _wp(store, p).percent_complete == wp.percent_complete


def test_second_report_keeps_moving_forward(ctx):
    store, p = ctx
    wp = _wp(store, p)
    for d in (date(2026, 12, 7), date(2026, 12, 14)):
        assert progress.submit_progress_report(store, p, wp, report_date=d, percent=90).ok
    assert _status(store, p) == date(2026, 12, 14)
