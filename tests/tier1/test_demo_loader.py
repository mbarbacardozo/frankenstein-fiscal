"""Task 6.2: demo loader. Requirements: 2.2-2.8, 13.2, 13.3, 19.2, 19.3."""
import json
from datetime import date

import pytest

from src import db, demo


@pytest.fixture(autouse=True)
def clean_registry():
    for sid in list(db._registry):
        db.close_store(sid)
    yield
    for sid in list(db._registry):
        db.close_store(sid)


def _counts(store):
    return {t: store.conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in ("projects", "work_packages", "cbs_rows", "matches",
                      "match_candidates", "change_orders", "weekly_snapshots")}


def test_loads_ten_demo_projects_with_all_data():
    store, _ = db.get_store("d1")
    res = demo.load_demo_portfolio(store)
    assert res.ok and res.projects_loaded == 10
    projects = db.list_projects(store)
    assert len(projects) == 10 and all(p.is_demo for p in projects)
    assert all(p.status_date == date(2026, 11, 30) for p in projects)
    c = _counts(store)
    assert c["cbs_rows"] > 0 and c["change_orders"] > 0 and c["weekly_snapshots"] > 0
    assert c["match_candidates"] > 0


def test_every_cost_item_has_a_cached_match():
    store, _ = db.get_store("d2")
    demo.load_demo_portfolio(store)
    for p in db.list_projects(store):
        items = db.get_cost_items(store, p.id)
        matches = {m.cost_item_id for m in db.get_matches(store, p.id)}
        assert items and {i.id for i in items} == matches


def test_reload_replaces_demo_and_keeps_non_demo():
    store, _ = db.get_store("d3")
    other = db.upsert_project(store, "MINE", "Mine", "pipeline", "2026-11-30")
    demo.load_demo_portfolio(store)
    first = _counts(store)
    demo.load_demo_portfolio(store)
    assert _counts(store) == first
    assert any(p.project_id == "MINE" and not p.is_demo for p in db.list_projects(store))
    assert other is not None


def test_missing_data_returns_message(monkeypatch):
    def boom():
        raise db.DemoDataMissingError("x")
    monkeypatch.setattr(db, "load_demo_bundle", boom)
    store, _ = db.get_store("d4")
    res = demo.load_demo_portfolio(store)
    assert not res.ok and "generate_synthetic.py" in res.error
    assert db.list_projects(store) == []


def test_photo_warnings(tmp_path):
    assert demo.photo_warnings(tmp_path)  # no metadata file
    photos = tmp_path / "data" / "photos"
    photos.mkdir(parents=True)
    (photos / "metadata.json").write_text(json.dumps(
        [{"file": "a.jpg", "project_id": "P01", "wbs_code": "2.2"}]), encoding="utf-8")
    assert demo.photo_warnings(tmp_path)  # photo file missing
    (photos / "a.jpg").write_bytes(b"x")
    assert demo.photo_warnings(tmp_path) == []


def test_real_photos_present():
    assert demo.photo_warnings() == []


def test_accuracy_figures_available():
    acc = demo.demo_accuracy()
    assert acc and {"top1", "top3", "name_only_top1", "name_only_top3", "target"} <= set(acc)
