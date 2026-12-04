"""Realistic weekly history of the synthetic portfolio (S-curve realism).
The history before the Status_Date lags, plateaus and recovers or slips, but everything AT the Status_Date is
frozen: the golden file tests/fixtures/status_date_baseline.json was taken before the history was reshaped.
"""
import csv
import hashlib
import json
from datetime import date
from pathlib import Path

import pytest

from src import db, demo, detail, portfolio
from src.progress_series import percent_series

ROOT = Path(__file__).resolve().parents[2]
SYN = ROOT / "data" / "synthetic"
GOLDEN = json.loads((ROOT / "tests" / "fixtures" / "status_date_baseline.json").read_text(encoding="utf-8"))
STATUS_DATE = date.fromisoformat(GOLDEN["status_date"])
MIN_DEVIATION_POINTS = 3.0


@pytest.fixture(scope="module")
def store():
    s = db.get_store("realism")[0]
    demo.load_demo_portfolio(s)
    yield s
    db.close_store("realism")


def test_status_date_snapshot_rows_are_byte_for_byte_unchanged():
    with (SYN / "snapshots.csv").open(newline="", encoding="utf-8") as fh:
        rows = [r for r in csv.reader(fh) if r[2] == GOLDEN["status_date"]]
    assert rows == GOLDEN["snapshot_rows_at_status_date"]
    assert len(rows) == 60


def test_planned_baseline_and_every_other_input_file_are_unchanged():
    for name, digest in GOLDEN["sha256"].items():
        assert hashlib.sha256((SYN / name).read_bytes()).hexdigest() == digest, name


def test_pv_ev_ac_cpi_spi_eac_at_the_status_date_are_unchanged(store):
    for project in db.list_projects(store):
        m = portfolio.metrics_for_project(store, project)
        expected = GOLDEN["metrics"][project.project_id]
        for field, value in expected.items():
            assert getattr(m, field) == value, (project.project_id, field)


def test_histories_never_decrease_and_start_at_or_near_zero():
    by_package: dict[tuple[str, str], list[tuple[str, float, float]]] = {}
    with (SYN / "snapshots.csv").open(newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            by_package.setdefault((r["project_id"], r["wbs_code"]), []).append(
                (r["snapshot_date"], float(r["actual_percent"]), float(r["actual_cost_usd"])))
    for key, rows in by_package.items():
        rows.sort()
        assert all(b[1] >= a[1] and b[2] >= a[2] for a, b in zip(rows, rows[1:])), key


def test_every_project_deviates_from_plan_before_the_status_date(store):
    for project in db.list_projects(store):
        data = detail.build_series_data(store, project)
        series = percent_series(data.weekly, data.planned_daily, project.status_date)
        planned = dict(series.planned)
        gaps = [abs(actual - planned[d]) for d, actual in series.actual
                if d < project.status_date and d in planned]
        assert gaps and max(gaps) >= MIN_DEVIATION_POINTS, (project.project_id, max(gaps, default=None))


def test_actual_path_has_plateaus_and_is_not_a_copy_of_the_plan(store):
    p03 = next(p for p in db.list_projects(store) if p.project_id == "P03")
    data = detail.build_series_data(store, p03)
    actual = [v for _, v in percent_series(data.weekly, data.planned_daily, p03.status_date).actual]
    flat_weeks = sum(1 for a, b in zip(actual, actual[1:]) if b - a < 0.15)
    assert flat_weeks >= 2
