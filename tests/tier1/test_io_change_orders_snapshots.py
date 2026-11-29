"""Smoke and round-trip tests for Change_Order and Snapshot parsing/printing (task 4.15)."""
from __future__ import annotations

import io
from datetime import date
from pathlib import Path

import pandas as pd
import pytest
from hypothesis import given, settings, strategies as st

from src import io as fio
from src.models import ChangeOrderRecord, SnapshotRecord, WorkPackageRecord

ROOT = Path(__file__).resolve().parents[2]
SYN = ROOT / "data" / "synthetic"


def _pkg(budget=1000.0, pct=50.0):
    return WorkPackageRecord("P1", "1.1", "n", budget, date(2026, 1, 1), date(2026, 2, 1), pct)


PKGS = {"P1": {"1.1": _pkg()}}


def _co_df(**over):
    row = dict(project_id="P1", wbs_code="1.1", co_id="C1", description="d",
               amount_usd="-100", status="approved", date="2026-01-10")
    row.update(over)
    return pd.DataFrame([row])


def _msgs(errs):
    return [(e.row, e.column) for e in errs]


def test_change_order_negative_amount_accepted():
    assert fio.validate_change_orders(_co_df(), PKGS) == []


@pytest.mark.parametrize("over,col", [
    ({"status": "done"}, "status"),
    ({"amount_usd": "abc"}, "amount_usd"),
    ({"date": "not-a-date"}, "date"),
    ({"wbs_code": "9.9"}, "wbs_code"),
    ({"project_id": "PX"}, "project_id"),
])
def test_change_order_field_errors(over, col):
    assert (2, col) in _msgs(fio.validate_change_orders(_co_df(**over), PKGS))


def test_change_order_duplicate_id_and_negative_budget():
    df = pd.concat([_co_df(), _co_df()], ignore_index=True)
    assert (3, "co_id") in _msgs(fio.validate_change_orders(df, PKGS))
    errs = fio.validate_change_orders(_co_df(amount_usd="-1000.01"), PKGS)
    assert any("1.1" in e.message and "1000.00" in e.message for e in errs)
    assert fio.validate_change_orders(_co_df(amount_usd="-1000.01", status="pending"), PKGS) == []


def _snap_df(rows):
    return pd.DataFrame(rows, columns=fio.SNAPSHOT_COLUMNS)


def test_snapshot_rules():
    ok = _snap_df([("P1", "1.1", "2026-01-05", "20", "10"), ("P1", "1.1", "2026-01-12", "50", "20")])
    assert fio.validate_snapshots(ok, PKGS) == []
    bad = _snap_df([("P1", "1.1", "2026-01-05", "120", "-1"), ("P1", "1.1", "2026-01-05", "50", "1")])
    cols = _msgs(fio.validate_snapshots(bad, PKGS))
    assert (2, "actual_percent") in cols and (2, "actual_cost_usd") in cols and (3, "snapshot_date") in cols
    mismatch = fio.validate_snapshots(_snap_df([("P1", "1.1", "2026-01-12", "40", "5")]), PKGS)
    assert len(mismatch) == 1 and "1.1" in mismatch[0].message and "40" in mismatch[0].message \
        and "50" in mismatch[0].message and "2026-01-12" in mismatch[0].message


def test_demo_files_validate():
    wbs = fio.parse_wbs_file(SYN / "wbs.csv")
    by = {}
    for p in wbs:
        by.setdefault(p.project_id, {})[p.wbs_code] = p
    assert fio.parse_change_order_file(SYN / "change_orders.csv", by)
    assert fio.parse_snapshot_file(SYN / "snapshots.csv", by)


def test_xlsx_round_trip(tmp_path):
    pytest.importorskip("openpyxl")
    rec = [ChangeOrderRecord("P1", "C1", "1.1", "d", -5.5, "approved", date(2026, 1, 2))]
    path = tmp_path / "co.xlsx"
    pd.read_csv(io.StringIO(fio.print_change_orders(rec)), dtype=str).to_excel(path, index=False)
    assert fio.parse_change_order_file(path, PKGS) == rec


@settings(max_examples=50, deadline=None)
@given(
    st.lists(st.tuples(st.floats(-1e3, 1e3, allow_nan=False), st.sampled_from(["approved", "pending"]),
                       st.dates(date(2020, 1, 1), date(2030, 1, 1)), st.text("abc,\"", max_size=8)),
             max_size=6),
    st.lists(st.tuples(st.dates(date(2020, 1, 1), date(2030, 1, 1)), st.floats(0, 100),
                       st.floats(0, 1e6)), max_size=6, unique_by=lambda t: t[0]),
)
def test_round_trip(cos, snaps):
    """**Validates: Requirements 25.4, 25.5**"""
    pk = {"P1": {"1.1": _pkg(budget=1e9, pct=snaps[-1][1] if snaps else 0.0)}}
    co_recs = [ChangeOrderRecord("P1", f"C{i}", "1.1", d, a, s, dt) for i, (a, s, dt, d) in enumerate(cos)]
    got = fio.parse_change_order_file(io.StringIO(fio.print_change_orders(co_recs)), pk, "x.csv")
    assert got == co_recs
    ordered = sorted(snaps, key=lambda t: t[0])
    pk["P1"]["1.1"].percent_complete = ordered[-1][1] if ordered else 0.0
    s_recs = [SnapshotRecord("P1", "1.1", d, p, c) for d, p, c in ordered]
    if s_recs:
        got = fio.parse_snapshot_file(io.StringIO(fio.print_snapshots(s_recs)), pk, "x.csv")
        assert got == s_recs
