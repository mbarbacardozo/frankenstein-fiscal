"""Unit tests for ISO_Date validation of WBS, Change_Order and Snapshot files.

Requirements: 1.24, 1.25, 1.26, 1.27, 1.28, 17.22, 25.14, 26.11
"""
import io
from datetime import date, datetime

import pandas as pd
import pytest

from src import io as fio
from src.models import WorkPackageRecord

pytestmark = pytest.mark.tier1

VALID = "2026-11-30"
# Each invalid text must be rejected; none may be read with a day/month guess.
INVALID = ["3/11/25", "03-11-2025", "2026-02-30"]

PKG = WorkPackageRecord("P01", "1.1", "Paquete", 1000.0,
                        date(2026, 1, 1), date(2026, 12, 31), 40.0)
PACKAGES = {"P01": {"1.1": PKG}}


def _wbs_row(**over):
    row = dict(project_id="P01", wbs_code="1.1", wbs_name="Paquete", budget="1000",
               planned_start="2026-01-01", planned_finish="2026-12-31",
               percent_complete="40")
    row.update(over)
    return row


def _co_row(**over):
    row = dict(project_id="P01", wbs_code="1.1", co_id="CO-1", description="x",
               amount_usd="100", status="approved", date=VALID)
    row.update(over)
    return row


def _snap_row(**over):
    row = dict(project_id="P01", wbs_code="1.1", snapshot_date=VALID,
               actual_percent="40", actual_cost_usd="500")
    row.update(over)
    return row


# (file kind, date column, row builder, validator)
CASES = [
    ("wbs", "planned_start", _wbs_row, lambda df: fio.validate_wbs(df)),
    ("wbs", "planned_finish", _wbs_row, lambda df: fio.validate_wbs(df)),
    ("co", "date", _co_row, lambda df: fio.validate_change_orders(df, PACKAGES)),
    ("snap", "snapshot_date", _snap_row, lambda df: fio.validate_snapshots(df, PACKAGES)),
]
IDS = [f"{k}-{c}" for k, c, _, _ in CASES]


def _date_errors(errs, column):
    return [e for e in errs if e.column == column]


@pytest.mark.parametrize("kind,column,build,validate", CASES, ids=IDS)
def test_valid_iso_date_is_accepted(kind, column, build, validate):
    value = "2026-01-01" if column == "planned_start" else VALID
    df = pd.DataFrame([build(**{column: value})], dtype=str)
    assert validate(df) == []


@pytest.mark.parametrize("bad", INVALID)
@pytest.mark.parametrize("kind,column,build,validate", CASES, ids=IDS)
def test_non_iso_or_impossible_date_is_rejected(kind, column, build, validate, bad):
    df = pd.DataFrame([build(**{column: bad})], dtype=str)
    errs = _date_errors(validate(df), column)
    assert len(errs) == 1
    err = errs[0]
    assert err.row == 2
    assert err.column == column
    assert "YYYY-MM-DD" in err.message
    assert bad in err.message


@pytest.mark.parametrize("kind,column,build,validate", CASES, ids=IDS)
def test_native_date_cell_is_accepted(kind, column, build, validate):
    value = datetime(2026, 1, 1) if column == "planned_start" else pd.Timestamp(2026, 11, 30)
    df = pd.DataFrame([build(**{column: value})], dtype=object)
    assert validate(df) == []


def test_no_day_month_inference_for_ambiguous_text():
    # "03/04/2026" could be 3 April or 4 March: it must be rejected, not guessed.
    d, err = fio.parse_iso_date("03/04/2026", 7, "date")
    assert d is None
    assert (err.row, err.column) == (7, "date")
    assert "YYYY-MM-DD" in err.message


def test_parse_iso_date_accepts_text_and_native_values():
    assert fio.parse_iso_date("2026-11-30", 2, "date") == (date(2026, 11, 30), None)
    assert fio.parse_iso_date(date(2026, 11, 30), 2, "date") == (date(2026, 11, 30), None)
    assert fio.parse_iso_date(datetime(2026, 11, 30, 8, 0), 2, "date") == (date(2026, 11, 30), None)
    assert fio.parse_iso_date(pd.Timestamp("2026-11-30"), 2, "date") == (date(2026, 11, 30), None)


def test_blank_date_is_reported_with_format():
    d, err = fio.parse_iso_date("", 4, "snapshot_date")
    assert d is None and err.row == 4 and "YYYY-MM-DD" in err.message


def test_date_order_check_runs_only_when_both_dates_parse():
    df = pd.DataFrame([_wbs_row(planned_start="3/11/25", planned_finish="2026-01-01")], dtype=str)
    errs = fio.validate_wbs(df)
    assert [e.column for e in errs] == ["planned_start"]


def _xlsx_bytes(rows):
    buf = io.BytesIO()
    pd.DataFrame(rows).to_excel(buf, index=False, engine="openpyxl")
    buf.seek(0)
    return buf


def test_xlsx_native_dates_are_parsed_and_printed_as_iso():
    rows = [_wbs_row(planned_start=datetime(2026, 1, 1), planned_finish=datetime(2026, 12, 31))]
    recs = fio.parse_wbs_file(_xlsx_bytes(rows), "wbs.xlsx")
    assert recs[0].planned_start == date(2026, 1, 1)
    assert "2026-01-01,2026-12-31" in fio.print_wbs(recs)


def test_xlsx_text_date_cell_is_not_converted():
    rows = [_co_row(date="3/11/25")]
    with pytest.raises(fio.SchemaValidationError) as exc:
        fio.parse_change_order_file(_xlsx_bytes(rows), PACKAGES, "co.xlsx")
    errs = _date_errors(exc.value.errors, "date")
    assert len(errs) == 1 and errs[0].row == 2 and "YYYY-MM-DD" in errs[0].message


def test_csv_snapshot_file_with_bad_date_is_rejected():
    text = ("project_id,wbs_code,snapshot_date,actual_percent,actual_cost_usd\n"
            "P01,1.1,30/11/2026,40,500\n")
    with pytest.raises(fio.SchemaValidationError) as exc:
        fio.parse_snapshot_file(io.StringIO(text), PACKAGES, "s.csv")
    err = _date_errors(exc.value.errors, "snapshot_date")[0]
    assert err.row == 2 and "YYYY-MM-DD" in err.message and "30/11/2026" in err.message
