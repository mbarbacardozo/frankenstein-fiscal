"""Task 13.3. Property 28: Report history append-only growth.
Validates: Requirements 22.2, 22.6
"""
from datetime import date, timedelta
from itertools import count
import pytest
from hypothesis import HealthCheck, given, settings, strategies as st
from src import db, demo, progress

_days = count(1)


@pytest.fixture(scope="module")
def world():
    store = db.get_store("t133")[0]
    demo.load_demo_portfolio(store)
    yield store
    db.close_store("t133")


def _all(store):
    return db.list_progress_reports(store)


@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(steps=st.lists(st.tuples(st.integers(0, 9), st.integers(0, 40), st.integers(0, 100)),
                      min_size=0, max_size=6))
def test_history_grows_by_n_and_keeps_earlier_reports(world, steps):
    store = world
    projects = db.list_projects(store)
    before = [(r.id, r.work_package_id, r.report_date, r.percent_complete, r.comment, r.reported_by)
              for r in _all(store)]
    saved = 0
    for p_idx, w_idx, percent in steps:
        project = projects[p_idx]
        packages = db.get_work_packages(store, project.id)
        package = packages[w_idx % len(packages)]
        latest = progress.latest_snapshot_date(db.get_snapshots(store, project.id))
        when = (latest or date(2026, 11, 30)) + timedelta(days=next(_days) % 3 + 1)
        result = progress.submit_progress_report(store, project, package, report_date=when,
                                                 percent=float(percent), comment="site visit")
        assert result.ok
        saved += 1
    after = [(r.id, r.work_package_id, r.report_date, r.percent_complete, r.comment, r.reported_by)
             for r in _all(store)]
    assert len(after) == len(before) + saved
    assert set(before) <= set(after)
    # the history of any one package is a subset of the whole and ordered newest first
    for project in projects[:2]:
        entries = progress.report_history(store, project)
        dates = [e.report.report_date for e in entries]
        assert dates == sorted(dates, reverse=True)
