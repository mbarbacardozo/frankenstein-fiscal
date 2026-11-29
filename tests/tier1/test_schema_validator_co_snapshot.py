"""Unit tests for the Change_Order and Snapshot rules of the Schema_Validator (task 4.19).

Complements tests/tier1/test_io_change_orders_snapshots.py with precise per-rule checks
(error row, column and message content).

Validates: Requirements 25.2, 25.3, 25.12, 25.13, 26.2, 26.3
"""
from datetime import date

import pandas as pd
import pytest

from src.io import SNAPSHOT_COLUMNS, validate_change_orders, validate_snapshots
from src.models import WorkPackageRecord


def _pkg(project="P1", code="1.1", budget=1000.0, pct=50.0):
    return WorkPackageRecord(project, code, "n", budget, date(2026, 1, 1), date(2026, 2, 1), pct)


PKGS = {"P1": {"1.1": _pkg(), "1.2": _pkg(code="1.2", pct=0.0)}, "P2": {"1.1": _pkg("P2")}}


def _co(**over):
    row = dict(project_id="P1", wbs_code="1.1", co_id="C1", description="d",
               amount_usd="-100", status="approved", date="2026-01-10")
    row.update(over)
    return row


def _co_errs(*rows):
    return validate_change_orders(pd.DataFrame(list(rows)), PKGS)


def _snap_errs(*rows):
    return validate_snapshots(pd.DataFrame(list(rows), columns=SNAPSHOT_COLUMNS), PKGS)


# ---- Change_Order rules

def test_co_negative_amount_accepted_and_positive_accepted():
    assert _co_errs(_co(amount_usd="-100"), _co(co_id="C2", amount_usd="250.5")) == []


def test_co_bad_status_reported_on_status_column():
    errs = _co_errs(_co(status="rejected"))
    assert [(e.row, e.column) for e in errs] == [(2, "status")]


def test_co_duplicate_co_id_in_same_project_reported_on_second_row():
    errs = _co_errs(_co(), _co())
    dup = [e for e in errs if e.column == "co_id"]
    assert len(dup) == 1 and dup[0].row == 3 and "C1" in dup[0].message


def test_co_same_co_id_in_different_projects_is_allowed():
    assert _co_errs(_co(), _co(project_id="P2")) == []


def test_co_unknown_project_id():
    errs = _co_errs(_co(project_id="PX"))
    assert [(e.row, e.column) for e in errs] == [(2, "project_id")]


def test_co_unknown_wbs_code_names_the_code():
    errs = _co_errs(_co(wbs_code="9.9"))
    assert [(e.row, e.column) for e in errs] == [(2, "wbs_code")]
    assert "9.9" in errs[0].message


def test_co_negative_resulting_budget_is_rejected_but_zero_is_not():
    errs = _co_errs(_co(amount_usd="-1000.01"))
    assert len(errs) == 1 and errs[0].column == "wbs_code"
    assert "1.1" in errs[0].message and "below 0" in errs[0].message
    assert _co_errs(_co(amount_usd="-1000")) == []


def test_co_resulting_budget_sums_all_approved_orders_regardless_of_date():
    errs = _co_errs(_co(amount_usd="-600", date="2020-01-01"),
                    _co(co_id="C2", amount_usd="-600", date="2030-01-01"))
    assert any("below 0" in e.message for e in errs)


@pytest.mark.parametrize("value", ["not-a-date", "2026-13-40", ""])
def test_co_invalid_date(value):
    errs = _co_errs(_co(date=value))
    assert (2, "date") in [(e.row, e.column) for e in errs]


# ---- Snapshot rules

def _snap(d="2026-01-12", pct="50", cost="10", project="P1", code="1.1"):
    return (project, code, d, pct, cost)


def test_snapshot_valid_series_accepted_with_percent_bounds():
    assert _snap_errs(_snap("2026-01-05", "0"), _snap("2026-01-12", "50")) == []
    full = {"P1": {"1.1": _pkg(pct=100.0)}}
    df = pd.DataFrame([_snap(pct="100")], columns=SNAPSHOT_COLUMNS)
    assert validate_snapshots(df, full) == []


@pytest.mark.parametrize("pct", ["-0.1", "100.1"])
def test_snapshot_percent_out_of_range(pct):
    errs = _snap_errs(_snap(pct=pct))
    assert (2, "actual_percent") in [(e.row, e.column) for e in errs]


def test_snapshot_negative_cost():
    errs = _snap_errs(_snap(cost="-0.01"))
    assert [(e.row, e.column) for e in errs] == [(2, "actual_cost_usd")]


def test_snapshot_duplicate_wbs_code_and_date():
    errs = _snap_errs(_snap("2026-01-05", "20"), _snap("2026-01-05", "50"))
    dup = [e for e in errs if e.column == "snapshot_date"]
    assert len(dup) == 1 and dup[0].row == 3


def test_snapshot_same_date_for_different_wbs_codes_is_allowed():
    assert _snap_errs(_snap(), _snap(code="1.2", pct="0")) == []


def test_snapshot_last_percent_mismatch_lists_code_both_values_and_date():
    errs = _snap_errs(_snap("2026-01-05", "20"), _snap("2026-01-12", "40"))
    assert len(errs) == 1
    msg = errs[0].message
    assert "1.1" in msg and "40" in msg and "50" in msg and "2026-01-12" in msg


def test_snapshot_last_percent_uses_latest_date_not_file_order():
    assert _snap_errs(_snap("2026-01-12", "50"), _snap("2026-01-05", "20")) == []


def test_snapshot_unknown_project_id_and_wbs_code():
    assert [(e.row, e.column) for e in _snap_errs(_snap(project="PX"))] == [(2, "project_id")]
    errs = _snap_errs(_snap(code="9.9"))
    assert [(e.row, e.column) for e in errs] == [(2, "wbs_code")] and "9.9" in errs[0].message


@pytest.mark.parametrize("value", ["not-a-date", "2026-02-30", ""])
def test_snapshot_invalid_date(value):
    errs = _snap_errs(_snap(d=value))
    assert (2, "snapshot_date") in [(e.row, e.column) for e in errs]
