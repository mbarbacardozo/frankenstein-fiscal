"""Tasks 13.1, 13.8, 13.10, 13.11, 13.12: progress report rules and save transaction.
Requirements: 17.20, 21.1, 21.3-21.14, 26.4
"""
from dataclasses import fields
from datetime import date
import pytest
from src import db, demo, profile, progress, vision
from src.models import SnapshotRecord

D = date


@pytest.fixture
def ctx():
    store = db.get_store("t13")[0]
    demo.load_demo_portfolio(store)
    p = next(p for p in db.list_projects(store) if p.project_id == "P03")
    yield store, p
    db.close_store("t13")


def _wp(store, p, code="3.2"):
    return next(w for w in db.get_work_packages(store, p.id) if w.wbs_code == code)


def _snap(code, d, cost=1.0):
    return SnapshotRecord("P", code, d, 10.0, cost)


# ---- 13.12: report date rule -------------------------------------------------------------------
def test_date_equal_to_latest_is_rejected():
    err = progress.validate_report_date(D(2026, 11, 30), [_snap("1.1", D(2026, 11, 30))])
    assert err is not None and err.field == "date"


def test_earlier_date_is_rejected_and_next_day_accepted():
    snaps = [_snap("1.1", D(2026, 11, 30))]
    assert progress.validate_report_date(D(2026, 11, 1), snaps) is not None
    assert progress.validate_report_date(D(2026, 12, 1), snaps) is None


def test_latest_is_taken_over_all_packages_of_the_project():
    snaps = [_snap("1.1", D(2026, 11, 20)), _snap("2.1", D(2026, 11, 30))]
    # later than the latest of package 1.1 but not than the project's latest
    assert progress.validate_report_date(D(2026, 11, 25), snaps) is not None


def test_project_without_snapshots_accepts_any_date():
    assert progress.validate_report_date(D(1999, 1, 1), []) is None


def test_error_message_shows_both_dates():
    err = progress.validate_report_date(D(2026, 11, 29), [_snap("1.1", D(2026, 11, 30))])
    assert "2026-11-29" in err.message and "2026-11-30" in err.message
    assert (err.report_date, err.latest_date) == (D(2026, 11, 29), D(2026, 11, 30))


def test_rejected_save_stores_nothing(ctx):
    store, p = ctx
    wp = _wp(store, p)
    reports, snaps = db.list_progress_reports(store), db.get_snapshots(store, p.id)
    result = progress.submit_progress_report(store, p, wp, report_date=D(2026, 11, 30), percent=90, comment="x")
    assert not result.ok and result.errors[0].code == progress.E_DATE_RULE
    assert db.list_progress_reports(store) == reports
    assert db.get_snapshots(store, p.id) == snaps
    assert _wp(store, p).percent_complete == wp.percent_complete


# ---- 13.1: field validation ---------------------------------------------------------------------
def test_validation_names_the_bad_field():
    names = lambda *a: [e.field for e in progress.validate_form(*a)]  # noqa: E731
    assert names(D(2026, 12, 1), "P03", "3.2", 50, "", 40) == []
    assert names(None, "P03", "3.2", 50, "", 40) == ["date"]
    assert names(D(2026, 12, 1), "", "3.2", 50, "", 40) == ["project"]
    assert names(D(2026, 12, 1), "P03", None, 50, "", 40) == ["work_package"]
    assert names(D(2026, 12, 1), "P03", "3.2", None, "", 40) == ["percent"]
    assert names(D(2026, 12, 1), "P03", "3.2", 101, "", 40) == ["percent"]
    assert names(D(2026, 12, 1), "P03", "3.2", -1, "", 40) == ["percent"]
    assert names(D(2026, 12, 1), "P03", "3.2", float("nan"), "", 40) == ["percent"]


def test_decrease_requires_a_comment():
    assert progress.decrease_needs_comment(30, 40, "  ")
    assert not progress.decrease_needs_comment(30, 40, "rework after rain")
    assert not progress.decrease_needs_comment(40, 40, "")
    assert not progress.decrease_needs_comment(50, 40, "")


def test_packages_filtered_by_project(ctx):
    store, p = ctx
    other = next(q for q in db.list_projects(store) if q.project_id == "P01")
    mixed = db.get_work_packages(store, p.id) + db.get_work_packages(store, other.id)
    assert {w.project_id for w in progress.packages_of_project(mixed, "P03")} == {"P03"}


def test_decrease_without_comment_is_rejected_and_stores_nothing(ctx):
    store, p = ctx
    wp = _wp(store, p)
    result = progress.submit_progress_report(store, p, wp, report_date=D(2026, 12, 7), percent=wp.percent_complete - 5)
    assert [e.field for e in result.errors] == ["comment"]
    assert db.list_progress_reports(store) == []


# ---- 13.8 / 13.10: snapshot appended with cost carried forward ------------------------------------
def test_save_appends_snapshot_and_updates_percent_and_state(ctx):
    store, p = ctx
    wp = _wp(store, p)
    before = db.get_snapshots(store, p.id)
    last = max((s for s in before if s.wbs_code == wp.wbs_code), key=lambda s: s.snapshot_date)
    result = progress.submit_progress_report(
        store, p, wp, report_date=D(2026, 12, 7), percent=85.5, comment=" ok ",
        profile=profile.Profile("Ana", "field_inspector"))
    assert result.ok and result.state in ("alive", "zombie", "flatline", "undetermined")
    after = db.get_snapshots(store, p.id)
    assert len(after) == len(before) + 1 and after[:-1] == before      # earlier snapshots untouched
    new = after[-1]
    assert (new.wbs_code, new.snapshot_date, new.actual_percent) == (wp.wbs_code, D(2026, 12, 7), 85.5)
    assert new.actual_cost_usd == last.actual_cost_usd                   # carried forward
    assert _wp(store, p).percent_complete == 85.5
    [report] = db.list_progress_reports(store, p.id, wp.id)
    assert (report.reported_by, report.reported_role, report.comment) == ("Ana", "field_inspector", "ok")


def test_package_without_earlier_snapshot_carries_zero():
    assert progress.carried_cost([_snap("1.1", D(2026, 11, 1), 50.0)], "2.2", D(2026, 12, 1)) == 0.0
    assert progress.carried_cost([_snap("1.1", D(2026, 11, 1), 50.0)], "1.1", D(2026, 12, 1)) == 50.0


def test_guest_is_recorded_without_a_profile(ctx):
    store, p = ctx
    wp = _wp(store, p)
    progress.submit_progress_report(store, p, wp, report_date=D(2026, 12, 7), percent=wp.percent_complete)
    r = db.list_progress_reports(store, p.id)[0]
    assert (r.reported_by, r.reported_role) == ("Guest", None)


def test_form_payload_has_no_cost_field():
    import inspect
    params = inspect.signature(progress.submit_progress_report).parameters
    assert not [n for n in params if "cost" in n.lower()]
    assert not [f.name for f in fields(progress.FieldError) if "cost" in f.name]


# ---- photo flow with a mocked vision call -----------------------------------------------------------
def test_photo_failure_keeps_report_and_marks_check_pending(ctx):
    store, p = ctx
    wp = _wp(store, p)
    def broken(*a, **k):
        raise RuntimeError("vision down")
    result = progress.submit_progress_report(store, p, wp, report_date=D(2026, 12, 7), percent=90,
                                             photo=b"\xff\xd8\xff0", photo_name="a/b.jpg", analyze=broken)
    assert result.ok and result.photo_pending
    [report] = db.list_progress_reports(store, p.id)
    assert report.photo_path == "b.jpg"
    [check] = db.get_photo_checks(store, p.id, progress_report_id=report.id)
    assert check.pending and check.photo_data == b"\xff\xd8\xff0"
    assert _wp(store, p).percent_complete == 90


def test_photo_result_is_stored_with_the_report(ctx, monkeypatch):
    from src import llm
    store, p = ctx
    wp = _wp(store, p)
    monkeypatch.setattr(llm, "analyze_image", lambda i, q: llm.LLMVisionResult(
        visible_progress=20, description="trench", model_id="m", provider="gemini"))
    result = progress.submit_progress_report(store, p, wp, report_date=D(2026, 12, 7), percent=90,
                                             photo=b"\xff\xd8\xff0", photo_name="s.jpg")
    assert result.photo_check.ok and result.photo_check.discrepancy and not result.photo_pending
    entry = progress.report_history(store, p, wp)[0]
    assert entry.check.visible_progress == 20 and entry.check.discrepancy_flagged
    assert _wp(store, p).percent_complete == 90        # the photo never changes the reported value


def test_history_has_no_edit_api():
    assert not [n for n in dir(progress) if any(w in n.lower() for w in ("delete", "edit", "update"))]
