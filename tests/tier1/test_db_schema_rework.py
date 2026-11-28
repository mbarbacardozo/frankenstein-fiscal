"""Unit tests for the reworked Data_Store schema (task 5.6).

Covers the CBS_ROW, MATCH_CANDIDATE, CHANGE_ORDER and WEEKLY_SNAPSHOT tables,
multi-table rollback, snapshot immutability, demo seeding and session isolation.

Requirements: 14.1, 14.2, 14.4, 14.5, 26.4
"""
import dataclasses
import inspect
import re
import sqlite3
from datetime import date

import pytest

from src import db
from src.models import (
    Candidate,
    CbsRow,
    ChangeOrderRecord,
    MatchRecord,
    SnapshotRecord,
)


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


def _project(store, key="P1"):
    return db.upsert_project(store, key, "Name", "road", "2025-01-01")


def _cbs(key="P1"):
    return [
        CbsRow(project_id=key, code="1.", parent_code=None, row_type="chapter",
               description="Chapter", unit=None, quantity=None, unit_price=None, total=10.0),
        CbsRow(project_id=key, code="1.1.1", parent_code="1.", row_type="item",
               description="Item", unit="m", quantity=2.0, unit_price=5.0, total=10.0),
    ]


def _co(key="P1", co_id="CO-1", amount=-50.0):
    return ChangeOrderRecord(project_id=key, co_id=co_id, wbs_code="1.1", description="d",
                             amount_usd=amount, status="approved", date=date(2025, 1, 5))


def _snap(key="P1", d=date(2025, 1, 6), pct=10.0, cost=100.0):
    return SnapshotRecord(project_id=key, wbs_code="1.1", snapshot_date=d,
                          actual_percent=pct, actual_cost_usd=cost)


def _counts(store):
    return {t: store.conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in ("cbs_rows", "matches", "match_candidates",
                      "change_orders", "weekly_snapshots")}


def test_new_tables_exist_on_first_access():
    store, created = db.get_store("s1")
    assert created is True
    assert {"cbs_rows", "matches", "match_candidates", "change_orders",
            "weekly_snapshots"} <= _tables(store)
    cols = {r[1] for r in store.conn.execute("PRAGMA table_info(work_packages)")}
    assert "scope_description" in cols
    cols = {r[1] for r in store.conn.execute("PRAGMA table_info(photo_checks)")}
    assert "model_id" in cols


def test_change_order_amount_is_signed_and_round_trips():
    store, _ = db.get_store("s1")
    pid = _project(store)
    db.save_change_orders(store, pid, [_co(amount=-50.0), _co(co_id="CO-2", amount=75.5)])
    got = db.get_change_orders(store, pid)
    assert [(c.co_id, c.amount_usd) for c in got] == [("CO-1", -50.0), ("CO-2", 75.5)]


def test_failed_multi_table_write_rolls_back_everything():
    store, _ = db.get_store("s1")
    pid = _project(store)
    db.upsert_cbs_rows(store, pid, _cbs())
    db.save_change_orders(store, pid, [_co()])
    db.save_snapshots(store, pid, [_snap()])
    before = _counts(store)
    items = db.get_cost_items(store, pid)

    def write_all_then_fail(conn):
        # Nested calls join this transaction.
        db.save_change_orders(store, pid, [_co(co_id="CO-9")])
        db.save_snapshots(store, pid, [_snap(d=date(2025, 1, 13))])
        db.save_matches(store, [MatchRecord(
            cost_item_id=items[0].id, work_package_code="1.1", score=0.9, band="high",
            candidates=(Candidate("1.1", 0.9),))])
        db.upsert_cbs_rows(store, pid, [])
        raise RuntimeError("fail")

    with pytest.raises(RuntimeError):
        db.run_in_transaction(store, write_all_then_fail)
    assert _counts(store) == before
    assert [c.co_id for c in db.get_change_orders(store, pid)] == ["CO-1"]
    assert len(db.get_snapshots(store, pid)) == 1


def test_duplicate_snapshot_fails_and_leaves_first_unchanged():
    store, _ = db.get_store("s1")
    pid = _project(store)
    db.save_snapshots(store, pid, [_snap(pct=10.0, cost=100.0)])
    with pytest.raises(sqlite3.IntegrityError):
        db.append_snapshot(store, _snap(pct=99.0, cost=999.0))
    with pytest.raises(sqlite3.IntegrityError):
        db.save_snapshots(store, pid, [_snap(d=date(2025, 2, 1)), _snap(pct=50.0)])
    got = db.get_snapshots(store, pid)
    assert [(s.actual_percent, s.actual_cost_usd) for s in got] == [(10.0, 100.0)]


def test_append_snapshot_adds_a_row_and_unknown_project_fails():
    store, _ = db.get_store("s1")
    pid = _project(store)
    db.append_snapshot(store, _snap(d=date(2025, 1, 6)))
    db.append_snapshot(store, _snap(d=date(2025, 1, 13)))
    assert [s.snapshot_date for s in db.get_snapshots(store, pid)] == [
        date(2025, 1, 6), date(2025, 1, 13)]
    with pytest.raises(KeyError):
        db.append_snapshot(store, _snap(key="NOPE"))
    assert len(db.get_snapshots(store, pid)) == 2


def test_no_function_updates_or_deletes_a_snapshot():
    # No public function offers update or delete for snapshots.
    names = [n for n, f in inspect.getmembers(db, inspect.isfunction)
             if f.__module__ == db.__name__ and not n.startswith("_")]
    forbidden = re.compile(r"(update|delete|remove|clear|edit|replace).*snapshot|"
                           r"snapshot.*(update|delete|remove|clear|edit|replace)")
    assert [n for n in names if forbidden.search(n)] == []

    # In the code, only the project purge used by seed_demo touches the table
    # with DELETE, and nothing issues UPDATE on it.
    src = inspect.getsource(db)
    assert not re.search(r"UPDATE\s+weekly_snapshots", src, re.I)
    for m in re.finditer(r"DELETE\s+FROM\s+weekly_snapshots", src, re.I):
        enclosing = src.rfind("\ndef ", 0, m.start())
        assert src[enclosing:].startswith("\ndef _purge_project")


def test_save_matches_stores_ranked_candidates_and_manual_keeps_them():
    store, _ = db.get_store("s1")
    pid = _project(store)
    db.upsert_cbs_rows(store, pid, _cbs())
    item = db.get_cost_items(store, pid)[0]
    assert [i.description for i in db.get_cost_items(store, pid)] == ["Item"]  # no chapter
    cands = (Candidate("1.1", 0.9), Candidate("1.2", 0.5), Candidate("2.1", 0.2))
    db.save_matches(store, [MatchRecord(item.id, "1.1", 0.9, "high", candidates=cands)])
    db.save_matches(store, [MatchRecord(item.id, "1.2", 1.0, "high", manual=True)])
    (m,) = db.get_matches(store, pid)
    assert m.manual and m.work_package_code == "1.2" and m.candidates == cands


def _demo_bundle_with_extras():
    base = db.load_demo_bundle()
    key = base.projects[0]["project_id"]
    wp = next(w["wbs_code"] for w in base.work_packages if w["project_id"] == key)
    return key, dataclasses.replace(
        base,
        change_orders=({"project_id": key, "co_id": "CO-1", "wbs_code": wp,
                        "description": "x", "amount_usd": "-1000.0",
                        "status": "approved", "date": "2026-05-01"},),
        snapshots=({"project_id": key, "wbs_code": wp, "snapshot_date": "2026-05-04",
                    "actual_percent": "10.0", "actual_cost_usd": "5000.0"},
                   {"project_id": key, "wbs_code": wp, "snapshot_date": "2026-05-11",
                    "actual_percent": "20.0", "actual_cost_usd": "9000.0"}),
    )


def test_seed_demo_copies_cbs_candidates_change_orders_and_snapshots():
    key, bundle = _demo_bundle_with_extras()
    store, _ = db.get_store("s1")
    db.seed_demo(store, bundle)
    pid = next(p.id for p in db.list_projects(store) if p.project_id == key)

    expected_rows = [r for r in bundle.cost_items if r["project_id"] == key]
    rows = db.get_cbs_rows(store, pid)
    assert len(rows) == len(expected_rows)
    assert {r.row_type for r in rows} == {"chapter", "item"}
    assert [r.code for r in rows] == [r["code"] for r in expected_rows]
    items = db.get_cost_items(store, pid)
    assert len(items) == sum(1 for r in rows if r.row_type == "item")

    matches = db.get_matches(store, pid)
    assert matches and any(m.candidates for m in matches)
    assert all(len(m.candidates) <= 3 for m in matches)

    (co,) = db.get_change_orders(store, pid)
    assert (co.co_id, co.amount_usd, co.date) == ("CO-1", -1000.0, date(2026, 5, 1))
    snaps = db.get_snapshots(store, pid)
    assert [s.actual_cost_usd for s in snaps] == [5000.0, 9000.0]

    # Seeding again replaces demo rows without duplicating them.
    before = _counts(store)
    db.seed_demo(store, bundle)
    assert _counts(store) == before


def test_second_session_unchanged_after_new_table_writes():
    key, bundle = _demo_bundle_with_extras()
    a, _ = db.get_store("a")
    b, _ = db.get_store("b")
    db.seed_demo(a, bundle)
    db.seed_demo(b, bundle)

    def state(store):
        out = []
        for p in db.list_projects(store):
            out.append((p, db.get_cbs_rows(store, p.id), db.get_matches(store, p.id),
                        db.get_change_orders(store, p.id), db.get_snapshots(store, p.id)))
        return out

    before_b = state(b)
    assert before_b

    pid = next(p.id for p in db.list_projects(a) if p.project_id == key)
    items = db.get_cost_items(a, pid)
    db.save_matches(a, [MatchRecord(items[0].id, "9.9", 1.0, "high", manual=True,
                                    candidates=(Candidate("9.9", 1.0),))])
    db.save_change_orders(a, pid, [_co(key=key, co_id="CO-NEW", amount=5.0)])
    db.append_snapshot(a, _snap(key=key, d=date(2030, 1, 1)))
    db.upsert_cbs_rows(a, pid, _cbs(key))

    assert state(b) == before_b
    assert [c.co_id for c in db.get_change_orders(a, pid)] == ["CO-NEW"]
