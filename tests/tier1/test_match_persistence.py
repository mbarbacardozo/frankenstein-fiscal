"""Task 6.1: run_matching persistence and reassign_match.

Requirements: 4.1, 4.4, 6.1, 6.2, 6.3, 6.5, 6.6
"""
import numpy as np
import pytest

from src import db, matching
from src.models import CbsRow


@pytest.fixture(autouse=True)
def clean_registry():
    for sid in list(db._registry):
        db.close_store(sid)
    yield
    for sid in list(db._registry):
        db.close_store(sid)


def _item(key, code, desc, total=100.0):
    return CbsRow(project_id=key, code=code, parent_code="1.", row_type="item",
                  description=desc, unit="h", quantity=1.0, unit_price=total, total=total)


def _setup(sid="s1"):
    store, _ = db.get_store(sid)
    pid = db.upsert_project(store, "PA", "A", "pipeline", "2026-11-30")
    qid = db.upsert_project(store, "PB", "B", "pipeline", "2026-11-30")
    wp = lambda code, name: {"wbs_code": code, "wbs_name": name, "budget": 1000.0,
                             "planned_start": "2026-01-01", "planned_finish": "2026-06-30",
                             "percent_complete": 10.0}
    db.upsert_work_packages(store, pid, [wp("1.1", "excavacion"), wp("2.1", "soldadura")])
    db.upsert_work_packages(store, qid, [wp("9.9", "otro proyecto")])
    db.upsert_cbs_rows(store, pid, [
        CbsRow(project_id="PA", code="1.", parent_code=None, row_type="chapter",
               description="Cap", unit=None, quantity=None, unit_price=None, total=200.0),
        _item("PA", "1.1.1", "excavacion zanja"),
        _item("PA", "1.1.2", "soldadura tuberia"),
    ])
    return store, pid, qid


def _fake_loader():
    class M:
        def encode(self, texts, **kw):
            return np.array([[1.0, 0.0] if ("excav" in t or "zanja" in t) else [0.0, 1.0]
                             for t in texts])
    return lambda: M()


def test_run_matching_live_saves_one_record_per_item_with_candidates():
    store, pid, _ = _setup()
    out = matching.run_matching(store, pid, use_cache=False, model_loader=_fake_loader())
    assert not out.pending
    saved = db.get_matches(store, pid)
    assert len(saved) == 2  # chapter row skipped
    assert all(1 <= len(m.candidates) <= 3 for m in saved)
    by_item = {m.cost_item_id: m for m in saved}
    items = db.get_cost_items(store, pid)
    assert by_item[items[0].id].work_package_code == "1.1"
    assert by_item[items[1].id].work_package_code == "2.1"


def test_run_matching_pending_writes_nothing():
    store, pid, _ = _setup()

    def boom():
        raise RuntimeError("no model")

    out = matching.run_matching(store, pid, use_cache=False, model_loader=boom)
    assert out.pending and out.reason == "model_unavailable"
    assert db.get_matches(store, pid) == []


def test_run_matching_cache_pending_when_project_missing():
    store, pid, _ = _setup()
    out = matching.run_matching(store, pid, use_cache=True)
    assert out.pending and out.reason == "cache_missing"


def test_manual_match_survives_rerun():
    store, pid, _ = _setup()
    matching.run_matching(store, pid, False, _fake_loader())
    item = db.get_cost_items(store, pid)[0]
    matching.reassign_match(store, item.id, "2.1")
    matching.run_matching(store, pid, False, _fake_loader())
    m = next(m for m in db.get_matches(store, pid) if m.cost_item_id == item.id)
    assert m.manual and m.work_package_code == "2.1"


def test_reassign_sets_manual_keeps_candidates_and_single_package():
    store, pid, _ = _setup()
    matching.run_matching(store, pid, False, _fake_loader())
    item = db.get_cost_items(store, pid)[0]
    before = next(m for m in db.get_matches(store, pid) if m.cost_item_id == item.id)
    rec = matching.reassign_match(store, item.id, "2.1")
    after = [m for m in db.get_matches(store, pid) if m.cost_item_id == item.id]
    assert len(after) == 1
    assert rec.manual and after[0].manual and after[0].work_package_code == "2.1"
    assert after[0].candidates == before.candidates
    assert after[0].score == before.score


def test_reassign_without_prior_match_works():
    store, pid, _ = _setup()
    item = db.get_cost_items(store, pid)[0]
    rec = matching.reassign_match(store, item.id, "1.1")
    assert rec.manual and rec.work_package_code == "1.1"


def test_reassign_to_other_project_rejected_and_unchanged():
    store, pid, _ = _setup()
    matching.run_matching(store, pid, False, _fake_loader())
    item = db.get_cost_items(store, pid)[0]
    before = db.get_matches(store, pid)
    with pytest.raises(matching.ReassignError) as e:
        matching.reassign_match(store, item.id, "9.9")
    assert e.value.reason == "other_project"
    assert db.get_matches(store, pid) == before


def test_reassign_unknown_item_and_chapter_rejected():
    store, pid, _ = _setup()
    chapter = next(r for r in db.get_cbs_rows(store, pid) if r.row_type == "chapter")
    for bad in (99999, chapter.id):
        with pytest.raises(matching.ReassignError) as e:
            matching.reassign_match(store, bad, "1.1")
        assert e.value.reason == "unknown_item"
