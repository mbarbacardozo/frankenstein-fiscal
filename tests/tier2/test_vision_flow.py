"""Task 12.2: analyze_photo stores evidence only and keeps the photo on failure (Req 20.8-20.11)."""
import pytest
from src import db, demo, llm, vision

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 20


@pytest.fixture
def ctx():
    store = db.get_store("t122")[0]
    demo.load_demo_portfolio(store)
    # P02 has no demo photo, so the store starts without photo checks
    p = next(p for p in db.list_projects(store) if p.project_id == "P02")
    wp = db.get_work_packages(store, p.id)[-1]
    assert db.get_photo_checks(store, p.id) == []
    yield store, p, wp
    db.close_store("t122")


def _run(store, wp, image=JPEG, **kw):
    return vision.analyze_photo(store, wp.id, image, reported_percent=wp.percent_complete,
                                wbs_code=wp.wbs_code, wbs_name=wp.wbs_name, photo_name="x.jpg", **kw)


def _fake(monkeypatch, progress, desc="trench"):
    monkeypatch.setattr(llm, "analyze_image", lambda img, prompt: llm.LLMVisionResult(
        visible_progress=progress, description=desc, model_id="m1", provider="gemini"))


def test_ok_result_is_stored_and_percent_unchanged(ctx, monkeypatch):
    store, p, wp = ctx
    _fake(monkeypatch, 5)
    check = _run(store, wp)
    assert check.ok and check.discrepancy == (wp.percent_complete - 5 > 15) and check.source == "llm"
    saved = db.get_photo_checks(store, p.id, work_package_id=wp.id)
    assert len(saved) == 1 and saved[0].visible_progress == 5 and saved[0].model_id == "m1"
    after = next(w for w in db.get_work_packages(store, p.id) if w.id == wp.id)
    assert after.percent_complete == wp.percent_complete


@pytest.mark.parametrize("value", [-1, 101, float("nan"), None, "abc"])
def test_out_of_range_result_is_discarded(ctx, monkeypatch, value):
    store, p, wp = ctx
    _fake(monkeypatch, value)
    check = _run(store, wp)
    assert check.status == "invalid" and check.visible_progress is None and check.message
    saved = db.get_photo_checks(store, p.id)
    assert len(saved) == 1 and saved[0].pending and saved[0].visible_progress is None
    assert saved[0].photo_data == JPEG


def test_unsupported_format_keeps_photo_and_never_calls_llm(ctx, monkeypatch):
    store, p, wp = ctx
    monkeypatch.setattr(llm, "analyze_image", lambda *a: pytest.fail("no call expected"))
    check = _run(store, wp, image=b"GIF89a....")
    assert check.status == "unsupported" and "JPG or PNG" in check.message
    saved = db.get_photo_checks(store, p.id)
    assert saved[0].pending and saved[0].photo_data == b"GIF89a...."


def test_llm_failure_keeps_photo_and_asks_to_retry(ctx, monkeypatch):
    store, p, wp = ctx
    def boom(img, prompt):
        raise llm.LLMCallError("down")
    monkeypatch.setattr(llm, "analyze_image", boom)
    check = _run(store, wp)
    assert check.status == "failed" and "retry" in check.message.lower()
    assert db.get_photo_checks(store, p.id)[0].pending


def test_demo_mode_uses_cache_without_a_live_call(ctx, monkeypatch):
    store, p, wp = ctx
    monkeypatch.setattr(llm, "analyze_image", lambda *a: pytest.fail("no live call in demo mode"))
    entry = {"visible_progress": 8, "description": "d", "provider": "gemini", "model_id": "m"}
    check = _run(store, wp, cache_entry=entry, demo_mode=True)
    assert check.ok and check.source == "cache" and check.discrepancy == (wp.percent_complete - 8 > 15)
    assert db.get_photo_checks(store, p.id)[0].source == "cache"


def test_demo_mode_without_cache_entry_gives_command_hint(ctx):
    store, p, wp = ctx
    check = _run(store, wp, demo_mode=True)
    assert check.status == "missing" and "generate_output_cache.py --section photo_checks" in check.message
    assert db.get_photo_checks(store, p.id) == []
