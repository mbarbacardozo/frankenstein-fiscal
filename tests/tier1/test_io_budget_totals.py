"""Unit tests for the CBS/WBS budget-total check.

Requirements: 1.22, 1.23, 17.17
"""
from datetime import date

import pytest

from src import db
from src.io import BudgetTotalWarning, check_budget_totals
from src.models import CbsRow, WorkPackageRecord

pytestmark = pytest.mark.tier1


def _pkg(pid, code, budget):
    return WorkPackageRecord(pid, code, f"Paquete {code}", budget,
                             date(2026, 1, 1), date(2026, 6, 30), 0.0)


def _chapter(pid, code, total):
    return CbsRow(pid, code, None, "chapter", f"Capitulo {code}", None, None, None, total)


def _item(pid, code, parent, total):
    return CbsRow(pid, code, parent, "item", f"Item {code}", "m", 1.0, total, total)


def _cbs(pid, total):
    return [_chapter(pid, "1.", total), _item(pid, "1.1", "1.", total)]


def test_difference_of_two_cents_warns_with_both_totals_and_signed_difference():
    out = check_budget_totals(_cbs("P01", 1000.02), [_pkg("P01", "A", 1000.00)])
    assert len(out) == 1
    w = out[0]
    assert isinstance(w, BudgetTotalWarning)
    assert w.project_id == "P01"
    assert w.cbs_total == pytest.approx(1000.02)
    assert w.wbs_total == pytest.approx(1000.00)
    assert w.difference == pytest.approx(0.02)
    text = str(w)
    assert "P01" in text and "1000.02" in text and "1000.00" in text and "+0.02" in text


@pytest.mark.parametrize("cbs_total", [1000.00, 1000.01, 999.99])
def test_differences_up_to_one_cent_do_not_warn(cbs_total):
    assert check_budget_totals(_cbs("P01", cbs_total), [_pkg("P01", "A", 1000.00)]) == []


def test_cbs_larger_and_cbs_smaller_have_opposite_signs():
    cbs = _cbs("P01", 1500.0) + _cbs("P02", 400.0)
    pkgs = [_pkg("P01", "A", 1000.0), _pkg("P02", "A", 1000.0)]
    by_project = {w.project_id: w for w in check_budget_totals(cbs, pkgs)}
    assert by_project["P01"].difference == pytest.approx(500.0)
    assert by_project["P02"].difference == pytest.approx(-600.0)
    assert by_project["P02"].cbs_total == pytest.approx(400.0)
    assert by_project["P02"].wbs_total == pytest.approx(1000.0)


def test_chapter_rows_are_not_double_counted():
    cbs = [
        _chapter("P01", "1.", 300.0),
        _chapter("P01", "1.1", 300.0),
        _item("P01", "1.1.1", "1.1", 100.0),
        _item("P01", "1.1.2", "1.1", 200.0),
    ]
    assert check_budget_totals(cbs, [_pkg("P01", "A", 300.0)]) == []
    out = check_budget_totals(cbs, [_pkg("P01", "A", 100.0)])
    assert out[0].cbs_total == pytest.approx(300.0)


def test_totals_are_summed_over_packages_and_only_differing_projects_warn():
    cbs = _cbs("P01", 1000.0) + _cbs("P02", 50.0)
    pkgs = [_pkg("P01", "A", 400.0), _pkg("P01", "B", 600.0), _pkg("P02", "A", 80.0)]
    out = check_budget_totals(cbs, pkgs)
    assert [w.project_id for w in out] == ["P02"]


def test_storage_still_happens_when_a_warning_is_returned():
    store, _ = db.get_store("budget-check-session")
    try:
        pid = db.upsert_project(store, "P01", "Proyecto", "road", "2026-11-30")
        pkg = _pkg("P01", "A", 1000.0)
        cbs = _cbs("P01", 1000.02)
        warnings = check_budget_totals(cbs, [pkg])
        assert warnings  # the check reports the difference
        db.upsert_work_packages(store, pid, [{
            "wbs_code": pkg.wbs_code, "wbs_name": pkg.wbs_name, "budget": pkg.budget,
            "planned_start": pkg.planned_start, "planned_finish": pkg.planned_finish,
            "percent_complete": pkg.percent_complete}])
        db.upsert_cbs_rows(store, pid, cbs)
        assert len(db.get_work_packages(store, pid)) == 1
        assert len(db.get_cbs_rows(store, pid)) == 2
    finally:
        db.close_store("budget-check-session")
