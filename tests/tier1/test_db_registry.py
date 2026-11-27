"""Unit tests for the session registry and Data_Store (src/db.py).

Requirements: 14.2, 14.4, 14.5, 19.10
"""
import pytest

from src import config, db
from src.models import MatchRecord


@pytest.fixture(autouse=True)
def clean_registry():
    for sid in list(db._registry):
        db.close_store(sid)
    yield
    for sid in list(db._registry):
        db.close_store(sid)


def _tables(store):
    return {r[0] for r in store.conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}


def _new_project(store, pid="P1"):
    return db.upsert_project(store, pid, "Name", "road", "2025-01-01")


def test_schema_created_on_first_access():
    store, created = db.get_store("s1")
    assert created is True
    assert {"projects", "work_packages", "cbs_rows", "matches",
            "progress_reports", "photo_checks"} <= _tables(store)
    again, created2 = db.get_store("s1")
    assert again is store and created2 is False


def test_rollback_keeps_earlier_data():
    store, _ = db.get_store("s1")
    pid = _new_project(store)
    db.upsert_cost_items(store, pid, [{"description": "a", "amount": 1}])

    def boom(conn):
        conn.execute("INSERT INTO cbs_rows (project_id, code, row_type, description, total) "
                     "VALUES (?,?,?,?,?)", (pid, "9.9.9", "item", "b", 2.0))
        raise RuntimeError("fail")

    with pytest.raises(RuntimeError):
        db.run_in_transaction(store, boom)
    items = db.get_cost_items(store, pid)
    assert [c.description for c in items] == ["a"]
    assert len(db.list_projects(store)) == 1


def test_failed_batch_rolls_back_all_rows():
    store, _ = db.get_store("s1")
    pid = _new_project(store)
    good = {"description": "a", "amount": 1}
    bad = {"description": "b"}  # missing amount -> KeyError
    with pytest.raises(KeyError):
        db.upsert_cost_items(store, pid, [good, bad])
    assert db.get_cost_items(store, pid) == []


def test_ttl_eviction_closes_store_and_new_access_is_empty(monkeypatch):
    monkeypatch.setattr(config, "SESSION_TTL_SECONDS", 10)
    store, _ = db.get_store("s1")
    _new_project(store)
    old_conn = store.conn
    assert db.evict_expired(now=store.last_access + 11) == 1
    assert db.active_session_count() == 0
    with pytest.raises(Exception):
        old_conn.execute("SELECT 1")  # closed
    fresh, created = db.get_store("s1")
    assert created is True and fresh is not store
    assert db.list_projects(fresh) == []


def test_registry_never_exceeds_max_sessions(monkeypatch):
    monkeypatch.setattr(config, "MAX_SESSIONS", 3)
    stores = []
    for i in range(8):
        s, _ = db.get_store(f"s{i}")
        stores.append(s)
        assert db.active_session_count() <= 3
    assert db.active_session_count() == 3
    # Oldest were evicted (LRU), newest remain.
    assert db.get_store("s7")[1] is False
    assert db.get_store("s0")[1] is True


def test_file_mode_cleans_temp_file(monkeypatch):
    monkeypatch.setattr(config, "SESSION_DB_MODE", "file")
    store, _ = db.get_store("file_s1")
    path = store.db_file
    assert path is not None and path.exists()
    db.close_store("file_s1")
    assert not path.exists()


def test_sessions_are_isolated_after_demo_load_and_reassign():
    bundle = db.load_demo_bundle()
    a, _ = db.get_store("a")
    b, _ = db.get_store("b")
    db.seed_demo(a, bundle)
    db.seed_demo(b, bundle)

    def snapshot(store):
        out = []
        for p in db.list_projects(store):
            out.append((p, db.get_work_packages(store, p.id),
                        db.get_cost_items(store, p.id), db.get_matches(store, p.id)))
        return out

    # Seed matches in both sessions so there is something to reassign.
    for store in (a, b):
        for p in db.list_projects(store):
            items = db.get_cost_items(store, p.id)
            wps = db.get_work_packages(store, p.id)
            db.save_matches(store, [
                MatchRecord(cost_item_id=i.id, work_package_code=wps[0].wbs_code,
                            score=0.9, band="high") for i in items])
    before_b = snapshot(b)
    assert before_b and any(x[3] for x in before_b)

    # Reassign in session a only.
    for p in db.list_projects(a):
        items = db.get_cost_items(a, p.id)
        wps = db.get_work_packages(a, p.id)
        target = wps[-1].wbs_code
        db.save_matches(a, [
            MatchRecord(cost_item_id=i.id, work_package_code=target,
                        score=1.0, band="high", manual=True) for i in items])
    changed = [m for p in db.list_projects(a) for m in db.get_matches(a, p.id)]
    assert changed and all(m.manual for m in changed)
    assert snapshot(b) == before_b


def test_seed_demo_keeps_non_demo_rows():
    bundle = db.load_demo_bundle()
    store, _ = db.get_store("s1")
    user_pid = db.upsert_project(store, "USER-1", "Mine", "road", "2025-01-01", is_demo=False)
    db.seed_demo(store, bundle)
    db.seed_demo(store, bundle)  # replaces demo rows, no duplicates
    projects = db.list_projects(store)
    assert sum(1 for p in projects if not p.is_demo) == 1
    assert sum(1 for p in projects if p.is_demo) == len(bundle.projects)
    assert db.get_project(store, user_pid).name == "Mine"
