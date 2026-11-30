"""Task 12.1: Progress_Report and photo check storage (append-only reports).
Requirements: 20.3, 21.4, 22.1, 22.2, 22.5
"""
from datetime import date
from pathlib import Path

import pytest

from src import db, demo
from src.models import PhotoCheckRecord, ProgressReportRecord


@pytest.fixture
def store():
    s = db.get_store("t121")[0]
    demo.load_demo_portfolio(s)
    yield s
    db.close_store("t121")


def _wp(store, key="P03", code="3.2"):
    p = next(p for p in db.list_projects(store) if p.project_id == key)
    return p, next(w for w in db.get_work_packages(store, p.id) if w.wbs_code == code)


def test_reports_are_appended_and_listed_newest_first(store):
    p, wp = _wp(store)
    ids = [db.save_progress_report(store, ProgressReportRecord(
        wp.id, date(2026, 12, d), 80 + d, f"c{d}", reported_by="Ana", reported_role="field_inspector"))
        for d in (1, 3, 2)]
    hist = db.list_progress_reports(store, p.id, wp.id)
    assert [r.report_date.day for r in hist] == [3, 2, 1]
    assert {r.id for r in hist} == set(ids)
    assert hist[0].reported_by == "Ana" and hist[0].reported_role == "field_inspector"
    other, _ = _wp(store, "P01", "2.2")
    assert db.list_progress_reports(store, other.id) == []


def test_guest_is_the_default_reporter(store):
    _, wp = _wp(store)
    db.save_progress_report(store, ProgressReportRecord(wp.id, date(2026, 12, 1), 81))
    r = db.list_progress_reports(store, work_package_id=wp.id)[0]
    assert (r.reported_by, r.reported_role) == ("Guest", None)


def test_no_update_or_delete_function_for_reports():
    names = [n for n in dir(db) if "report" in n.lower()]
    assert not [n for n in names if any(w in n.lower() for w in ("update", "delete", "remove", "edit"))]


def test_absolute_photo_paths_are_refused(store):
    _, wp = _wp(store)
    with pytest.raises(ValueError):
        db.save_progress_report(store, ProgressReportRecord(wp.id, date(2026, 12, 1), 81,
                                                            photo_path=str(Path.cwd().resolve() / "p.jpg")))


def test_photo_checks_linked_to_report_or_package_and_pending(store):
    p, wp = _wp(store)
    seeded = len(db.get_photo_checks(store, p.id))      # cached demo checks loaded with the portfolio
    rid = db.save_progress_report(store, ProgressReportRecord(wp.id, date(2026, 12, 1), 81,
                                                              photo_path="a.jpg", photo_data=b"\xff\xd8\xff"))
    db.save_photo_check(store, PhotoCheckRecord(reported_percent=81, visible_progress=10,
                                                description="trench", discrepancy_flagged=True,
                                                progress_report_id=rid, model_id="m", provider="gemini"))
    db.save_photo_check(store, PhotoCheckRecord(reported_percent=80, visible_progress=70,
                                                work_package_id=wp.id, model_id="m", provider="gemini",
                                                source="cache", photo_path="data/photos/P03_3.2.jpg"))
    db.mark_photo_check_pending(store, progress_report_id=rid, reported_percent=81)
    checks = db.get_photo_checks(store, p.id)
    assert len(checks) == seeded + 3 and all(c.work_package_id == wp.id for c in checks)
    assert checks[0].pending and checks[0].visible_progress is None
    assert [c.progress_report_id for c in db.get_photo_checks(store, progress_report_id=rid)] == [rid, rid]
    assert db.get_photo_checks(store, work_package_id=wp.id)[1].source == "cache"
    with pytest.raises(ValueError):
        db.save_photo_check(store, PhotoCheckRecord(visible_progress=1))
