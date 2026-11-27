"""Property 30: Session isolation.

**Property 30: Session isolation**
**Validates: Requirements 14.3, 14.4**
"""
from __future__ import annotations

import hashlib
import itertools
from datetime import date

import pytest
from hypothesis import given, strategies as st

from src import db
from src.models import MatchRecord
from tests import strategies as strat  # noqa: F401  (registers the Hypothesis profile)

_TABLES = ("projects", "work_packages", "cbs_rows", "matches", "match_candidates",
           "change_orders", "weekly_snapshots", "progress_reports", "photo_checks")
_counter = itertools.count()
_WP_ROWS = [
    {"wbs_code": "1.1", "wbs_name": "pipe", "budget": 100.0, "planned_start": date(2026, 1, 1),
     "planned_finish": date(2026, 6, 1), "percent_complete": 10.0},
    {"wbs_code": "1.2", "wbs_name": "valve", "budget": 200.0, "planned_start": date(2026, 2, 1),
     "planned_finish": date(2026, 7, 1), "percent_complete": 20.0},
]


def _dump(store: db.SessionStore) -> dict[str, list[tuple]]:
    with store.lock:
        return {
            t: store.conn.execute(f"SELECT * FROM {t} ORDER BY id").fetchall()
            for t in _TABLES
        }


def _bundle_fingerprint() -> tuple[str, str]:
    bundle = db.load_demo_bundle()
    root = db._REPO_ROOT / "data" / "synthetic"
    h = hashlib.sha256()
    for name in ("dataset.json", "projects.csv", "wbs.csv", "cbs.csv"):
        h.update((root / name).read_bytes())
    return repr(bundle), h.hexdigest()


def _apply(store: db.SessionStore, op: tuple) -> None:
    kind, n = op
    if kind == "upload":
        pid = db.upsert_project(store, f"U{n}", f"Upload {n}", "pipeline", date(2026, 11, 30))
        db.upsert_work_packages(store, pid, _WP_ROWS)
        db.upsert_cost_items(store, pid, [{"description": "pipe", "amount": 10.0 + n},
                                          {"description": "valve", "amount": 5.0}])
    elif kind == "demo":
        db.seed_demo(store, db.load_demo_bundle())
    elif kind == "reassign":
        for p in db.list_projects(store):
            items = db.get_cost_items(store, p.id)
            wps = db.get_work_packages(store, p.id)
            if items and wps:
                code = wps[n % len(wps)].wbs_code
                db.save_matches(store, [MatchRecord(cost_item_id=items[0].id,
                                                    work_package_code=code, score=0.9,
                                                    band="high", manual=True)])
                return
    elif kind == "progress":
        def _do(c):
            row = c.execute("SELECT id FROM work_packages ORDER BY id LIMIT 1").fetchone()
            if row:
                c.execute("INSERT INTO progress_reports (work_package_id, report_date, "
                          "percent_complete, comment) VALUES (?,?,?,?)",
                          (row[0], "2026-11-30", float(n % 101), "note"))
        db.run_in_transaction(store, _do)


_ops = st.lists(
    st.tuples(st.sampled_from(["upload", "demo", "reassign", "progress"]),
              st.integers(min_value=0, max_value=50)),
    max_size=8,
)


@given(ops_a=_ops, seed_b=_ops)
def test_property_30_session_isolation(ops_a, seed_b):
    n = next(_counter)
    a_id, b_id = f"iso-a-{n}", f"iso-b-{n}"
    try:
        store_a, _ = db.get_store(a_id)
        store_b, _ = db.get_store(b_id)
        assert store_a.conn is not store_b.conn
        assert store_a is not store_b

        for op in seed_b:
            _apply(store_b, op)
        before_b = _dump(store_b)
        before_bundle = _bundle_fingerprint()

        for op in ops_a:
            _apply(store_a, op)

        assert _dump(store_b) == before_b
        assert _bundle_fingerprint() == before_bundle
        assert db.get_store(a_id)[0].conn is not db.get_store(b_id)[0].conn
    finally:
        db.close_store(a_id)
        db.close_store(b_id)


def test_distinct_sessions_get_distinct_connections():
    a, _ = db.get_store("iso-fixed-a")
    b, _ = db.get_store("iso-fixed-b")
    try:
        assert a.conn is not b.conn
    finally:
        db.close_store("iso-fixed-a")
        db.close_store("iso-fixed-b")
