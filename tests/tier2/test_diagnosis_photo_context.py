"""Task 12.5: the latest photo Discrepancy goes into the diagnosis context (Req 12.2, 20.7)."""
import pytest
from src import db, demo, diagnosis
from src.models import PhotoCheckRecord


@pytest.fixture
def ctx():
    store = db.get_store("t125")[0]
    demo.load_demo_portfolio(store)
    # P02 has no demo photo, so no cached photo check is seeded for it
    p = next(p for p in db.list_projects(store) if p.project_id == "P02")
    wps = db.get_work_packages(store, p.id)
    assert db.get_photo_checks(store, p.id) == [] and len(wps) >= 6
    yield store, p, wps
    db.close_store("t125")


def _check(store, wp, reported, visible, flagged):
    db.save_photo_check(store, PhotoCheckRecord(
        reported_percent=reported, visible_progress=visible, discrepancy_flagged=flagged,
        work_package_id=wp.id, model_id="m", provider="p", source="llm"))


def test_flagged_check_enters_the_context(ctx):
    store, p, wps = ctx
    _check(store, wps[5], 80, 5, True)
    info = diagnosis.latest_discrepancy(store, p)
    assert info.flagged and info.difference == 75
    c = diagnosis.context_for_project(store, p)
    assert c["photo_discrepancy"] is True
    assert c["percent"]["photo_reported"] == 80 and c["percent"]["photo_visible"] == 5
    assert c["percent"]["photo_gap"] == 75


def test_pending_checks_and_no_checks_give_no_discrepancy(ctx):
    store, p, wps = ctx
    assert diagnosis.latest_discrepancy(store, p) is None
    db.mark_photo_check_pending(store, work_package_id=wps[0].id, reported_percent=50)
    assert diagnosis.latest_discrepancy(store, p) is None
    assert diagnosis.context_for_project(store, p)["photo_discrepancy"] is False


def test_unflagged_latest_check_is_not_cited(ctx):
    store, p, wps = ctx
    _check(store, wps[0], 60, 58, False)
    c = diagnosis.context_for_project(store, p)
    assert c["photo_discrepancy"] is False and "photo_visible" not in c["percent"]


def test_newest_flagged_check_per_package_wins(ctx):
    store, p, wps = ctx
    _check(store, wps[1], 90, 10, True)
    _check(store, wps[1], 90, 85, False)     # the newer check of the same package clears it
    _check(store, wps[2], 70, 30, True)
    info = diagnosis.latest_discrepancy(store, p)
    assert (info.reported_percent, info.visible_progress) == (70, 30)


def test_cached_photo_checks_are_seeded_on_demo_load(tmp_path):
    from src import db as dbm
    store = dbm.get_store("t125b")[0]
    try:
        demo.load_demo_portfolio(store)
        n = sum(len(dbm.get_photo_checks(store, p.id)) for p in dbm.list_projects(store))
        cache = dbm.load_demo_bundle().caches.get("photo_checks") or {}
        assert n == sum(len(v) for v in cache.values())
    finally:
        dbm.close_store("t125b")
