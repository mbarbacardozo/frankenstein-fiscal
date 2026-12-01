"""Task 2.8: generated Weekly_Snapshots, Change_Orders and precedence rules.
Requirements: 17.19, 3.18, 3.19, 3.21, 3.22
Reads data/synthetic/ only (the generator output); AC is taken from the real EVM engine.
"""
import csv
import json
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
import pytest
from src import db, demo, portfolio

ROOT = Path(__file__).resolve().parents[2]
SYN = ROOT / "data" / "synthetic"
STATUS_DATE = date(2026, 11, 30)
STAGE_ORDER = ["Engineering", "Procurement", "Civil", "Installation", "Welding_NDT", "Hydro_Test"]


def _csv(name):
    with (SYN / name).open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


@pytest.fixture(scope="module")
def wbs():
    return {(r["project_id"], r["wbs_code"]): r for r in _csv("wbs.csv")}


@pytest.fixture(scope="module")
def snapshots():
    out = defaultdict(list)
    for r in _csv("snapshots.csv"):
        out[(r["project_id"], r["wbs_code"])].append(
            (date.fromisoformat(r["snapshot_date"]), float(r["actual_percent"]), float(r["actual_cost_usd"])))
    return {k: sorted(v) for k, v in out.items()}


@pytest.fixture(scope="module")
def stages():
    return {(r["project_id"], r["wbs_code"]): r["stage"] for r in _csv("stages.csv")}


def test_every_package_has_a_snapshot_history(wbs, snapshots):
    assert set(snapshots) == set(wbs)


def test_weekly_snapshots_spaced_7_days_ending_on_the_status_date(snapshots):
    for key, rows in snapshots.items():
        assert len(rows) >= 4, key
        assert rows[-1][0] == STATUS_DATE, key
        assert all((b[0] - a[0]).days == 7 for a, b in zip(rows, rows[1:])), key


def test_history_starts_with_the_package_and_follows_its_planned_s_curve(wbs, snapshots):
    """The actual history comes from the baseline: it starts in the planned start week near 0 percent and
    stays within 12 points of the package's own planned percent (scaled to the reported final percent)."""
    from src.pv import fraction_at
    for key, rows in snapshots.items():
        start = date.fromisoformat(wbs[key]["planned_start"])
        finish = date.fromisoformat(wbs[key]["planned_finish"])
        final = float(wbs[key]["percent_complete"])
        plan_status = fraction_at(STATUS_DATE, start, finish)
        if plan_status <= 0.02:
            continue                                   # started work although the plan has barely begun
        assert 0 <= (rows[0][0] - start).days <= 6, key
        assert rows[0][1] <= 5.0, key
        for d, pct, _ in rows:
            expected = final * fraction_at(d, start, finish) / plan_status
            assert abs(pct - expected) <= 12.0, (key, d)
def test_percent_and_cost_never_decrease(snapshots):
    for key, rows in snapshots.items():
        assert all(b[1] >= a[1] and b[2] >= a[2] for a, b in zip(rows, rows[1:])), key
        assert all(0 <= r[1] <= 100 and r[2] >= 0 for r in rows), key


def test_last_percent_equals_package_percent_including_photo_linked(wbs, snapshots):
    photo = {(m["project_id"], m["wbs_code"]): float(m["reported_progress"])
             for m in json.loads((ROOT / "data" / "photos" / "metadata.json").read_text(encoding="utf-8"))}
    assert photo
    for key, rows in snapshots.items():
        assert rows[-1][1] == pytest.approx(float(wbs[key]["percent_complete"]), abs=0.05), key
    for key, reported in photo.items():
        assert snapshots[key][-1][1] == pytest.approx(reported, abs=0.05), key


def test_sum_of_last_costs_equals_the_project_ac(snapshots):
    store = db.get_store("t28")[0]
    try:
        demo.load_demo_portfolio(store)
        for project in db.list_projects(store):
            expected = sum(rows[-1][2] for (pid, _), rows in snapshots.items() if pid == project.project_id)
            assert portfolio.metrics_for_project(store, project).ac == pytest.approx(expected, abs=0.01)
    finally:
        db.close_store("t28")


def test_planned_dates_follow_the_construction_stage_order(wbs, stages):
    by_project = defaultdict(list)
    for key, stage in stages.items():
        by_project[key[0]].append((STAGE_ORDER.index(stage), key))
    for pid, items in by_project.items():
        for ra, a in items:
            for rb, b in items:
                if ra < rb:
                    assert wbs[a]["planned_start"] <= wbs[b]["planned_start"], (a, b)
                    assert wbs[a]["planned_finish"] <= wbs[b]["planned_finish"], (a, b)


def test_stage_file_uses_the_canonical_stage_order():
    for r in _csv("stages.csv"):
        assert STAGE_ORDER.index(r["stage"]) + 1 == int(r["stage_order"]), r


def test_percent_precedence_per_construction_stage(wbs, stages):
    by_project = defaultdict(list)
    for key, stage in stages.items():
        by_project[key[0]].append((STAGE_ORDER.index(stage), float(wbs[key]["percent_complete"]), key))
    for pid, items in by_project.items():
        for ra, pa, a in items:
            for rb, pb, b in items:
                if ra < rb:
                    assert pa >= pb, f"{a} ({STAGE_ORDER[ra]}) < {b} ({STAGE_ORDER[rb]})"


def test_hydro_test_does_not_exceed_installation(wbs, stages):
    for (pid, code), stage in stages.items():
        if stage != "Hydro_Test":
            continue
        installs = [float(wbs[k]["percent_complete"]) for k, s in stages.items() if k[0] == pid and s == "Installation"]
        if installs:
            assert float(wbs[(pid, code)]["percent_complete"]) <= max(installs)


def test_change_orders_cover_deductive_future_and_pending_cases(wbs):
    orders = _csv("change_orders.csv")
    approved = [o for o in orders if o["status"] == "approved"]
    assert any(float(o["amount_usd"]) < 0 for o in approved), "no approved deductive order"
    assert any(date.fromisoformat(o["date"]) > STATUS_DATE for o in approved), "no approved order after the Status_Date"
    assert {o["project_id"] for o in orders if o["status"] == "pending"}, "no project with pending orders"
    for o in orders:
        assert (o["project_id"], o["wbs_code"]) in wbs, o
        assert o["status"] in ("approved", "pending")
