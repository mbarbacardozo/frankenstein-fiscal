"""Tasks 6.3 and 6.9: upload service (src/upload.py).

Requirements: 1.4, 1.7, 1.12, 1.20, 1.22, 1.23, 4.6-4.9, 25.1-25.4, 26.1-26.3
"""
import io as _io
from pathlib import Path

import numpy as np
import pytest

from src import db, matching, upload

SYN = Path(__file__).resolve().parents[2] / "data" / "synthetic"


@pytest.fixture(autouse=True)
def clean_registry():
    for sid in list(db._registry):
        db.close_store(sid)
    yield
    for sid in list(db._registry):
        db.close_store(sid)


def _store(sid="u1"):
    return db.get_store(sid)[0]


def _fake_model(monkeypatch):
    class M:
        def encode(self, texts, **kw):
            rng = np.random.default_rng(abs(hash(tuple(texts))) % 2**32)
            return rng.normal(size=(len(texts), 8))
    monkeypatch.setattr(matching, "load_embedding_model", lambda: M())


def _csv(text):
    return _io.BytesIO(text.encode("utf-8"))


WBS = ("project_id,wbs_code,wbs_name,budget,planned_start,planned_finish,percent_complete\n"
       "U1,1.1,Excavacion,1000,2026-01-01,2026-06-30,50\n"
       "U1,2.1,Soldadura,2000,2026-03-01,2026-09-30,20\n")
CBS = ("project_id,code,description,unit,quantity,unit_price,total\n"
       "U1,1.,Cap,,,,3000\n"
       "U1,1.1,Sub,,,,3000\n"
       "U1,1.1.1,Excavadora 155 HP,h,10,100,1000\n"
       "U1,1.1.2,Sold. de tuberia,h,20,100,2000\n")


def test_full_synthetic_files_are_accepted():
    s = _store()
    r = upload.ingest_wbs(s, str(SYN / "wbs.csv"))
    assert r.ok and len(r.projects) == 10
    assert upload.ingest_cbs(s, str(SYN / "cbs.csv")).ok
    assert upload.ingest_change_orders(s, str(SYN / "change_orders.csv")).ok
    assert upload.ingest_snapshots(s, str(SYN / "snapshots.csv")).ok
    # Negative amounts are stored.
    assert any(c.amount_usd < 0 for p in db.list_projects(s)
               for c in db.get_change_orders(s, p.id))


def test_scope_description_optional_in_upload():
    s = _store()
    r = upload.ingest_wbs(s, _csv(WBS), "wbs.csv")  # no scope_description column
    assert r.ok and r.rows == 2
    wp = db.get_work_packages(s, db.list_projects(s)[0].id)
    assert wp[0].scope_description == ""


def test_invalid_file_stores_nothing_and_lists_all_errors():
    s = _store()
    bad = WBS.replace("1000,2026-01-01,2026-06-30,50", "abc,2026-06-30,2026-01-01,150")
    r = upload.ingest_wbs(s, _csv(bad), "wbs.csv")
    assert not r.ok and len(r.errors) >= 2
    assert db.list_projects(s) == []


def test_unsupported_format_names_accepted_formats():
    r = upload.ingest_wbs(_store(), _csv("x"), "wbs.txt")
    assert not r.ok and "CSV" in r.errors[0] and "xlsx" in r.errors[0]


def test_cbs_requires_wbs_first():
    r = upload.ingest_cbs(_store(), _csv(CBS), "cbs.csv")
    assert not r.ok and "WBS" in r.errors[0]


def test_budget_mismatch_warns_but_stores():
    s = _store()
    upload.ingest_wbs(s, _csv(WBS), "wbs.csv")
    ok = upload.ingest_cbs(s, _csv(CBS), "cbs.csv")
    assert ok.ok and ok.warnings == []  # 3000 == 3000
    off = CBS.replace("U1,1.,Cap,,,,3000", "U1,1.,Cap,,,,3500").replace(
        "U1,1.1,Sub,,,,3000", "U1,1.1,Sub,,,,3500").replace(
        "U1,1.1.2,Sold. de tuberia,h,20,100,2000", "U1,1.1.2,Sold. de tuberia,h,25,100,2500")
    r = upload.ingest_cbs(s, _csv(off), "cbs.csv")
    assert r.ok and len(r.warnings) == 1 and "500.00" in r.warnings[0]
    assert len(db.get_cost_items(s, db.list_projects(s)[0].id)) == 2


def test_demo_project_ids_are_protected():
    s = _store()
    from src import demo
    demo.load_demo_portfolio(s)
    r = upload.ingest_wbs(s, _csv(WBS.replace("U1", "P01")), "wbs.csv")
    assert not r.ok and "demo portfolio" in r.errors[0]


def test_change_orders_and_snapshots_validated_against_wbs():
    s = _store()
    upload.ingest_wbs(s, _csv(WBS), "wbs.csv")
    co = ("project_id,wbs_code,co_id,description,amount_usd,status,date\n"
          "U1,1.1,CO-1,deductive,-200,approved,2026-05-01\n")
    assert upload.ingest_change_orders(s, _csv(co), "co.csv").ok
    bad = co.replace("1.1,CO-1", "9.9,CO-1")
    r = upload.ingest_change_orders(s, _csv(bad), "co.csv")
    assert not r.ok and "wbs_code" in r.errors[0]
    snap = ("project_id,wbs_code,snapshot_date,actual_percent,actual_cost_usd\n"
            "U1,1.1,2026-04-01,20,100\nU1,1.1,2026-04-08,50,400\n")
    assert upload.ingest_snapshots(s, _csv(snap), "s.csv").ok
    again = upload.ingest_snapshots(s, _csv(snap), "s.csv")
    assert not again.ok and "never" in again.errors[0]


def test_matching_after_cbs_reports_bands_and_progress(monkeypatch):
    _fake_model(monkeypatch)
    s = _store()
    upload.ingest_wbs(s, _csv(WBS), "wbs.csv")
    upload.ingest_cbs(s, _csv(CBS), "cbs.csv")
    seen = []
    res = upload.match_projects(s, ["U1"], lambda f, k: seen.append((f, k)))
    assert not res.pending and sum(res.band_counts.values()) == 2
    assert seen[0] == (0.0, "U1") and seen[-1][0] == 1.0


def test_model_failure_keeps_data_and_marks_pending(monkeypatch):
    def boom():
        raise RuntimeError("no weights")
    monkeypatch.setattr(matching, "load_embedding_model", boom)
    s = _store()
    upload.ingest_wbs(s, _csv(WBS), "wbs.csv")
    upload.ingest_cbs(s, _csv(CBS), "cbs.csv")
    res = upload.match_projects(s, ["U1"])
    assert res.pending and res.reason == "model_unavailable"
    assert len(db.get_cost_items(s, db.list_projects(s)[0].id)) == 2


def test_project_without_packages_listed():
    s = _store()
    db.upsert_project(s, "EMPTY", "Empty", "uploaded", "2026-11-30")
    assert upload.projects_without_packages(s) == ["EMPTY"]
