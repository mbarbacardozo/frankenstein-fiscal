"""Unit tests for the Schema_Validator, one per error type.

Validates: Requirements 1.4, 1.6, 1.7, 1.8, 1.12, 17.6
"""
import io

import pandas as pd
import pytest

from src.io import (
    FileFormatError,
    SchemaValidationError,
    parse_cbs_file,
    parse_wbs_file,
    validate_cbs,
    validate_wbs,
)


def _wbs_row(**over):
    row = {
        "project_id": "P01", "wbs_code": "1.1", "wbs_name": "Foundations",
        "budget": "1000", "planned_start": "2024-01-01",
        "planned_finish": "2024-02-01", "percent_complete": "50",
    }
    row.update(over)
    return row


def _wbs(*rows):
    return pd.DataFrame(list(rows))


def _cbs(*rows):
    return pd.DataFrame(list(rows))


def test_valid_wbs_has_no_errors():
    assert validate_wbs(_wbs(_wbs_row())) == []


def test_missing_column_is_reported_with_column_name():
    df = _wbs(_wbs_row()).drop(columns=["budget"])
    errs = validate_wbs(df)
    assert len(errs) == 1
    assert errs[0].column == "budget"
    assert "missing" in errs[0].message


def test_missing_cbs_column_is_reported():
    df = _cbs({"project_id": "P01", "description": "x"})
    errs = validate_cbs(df, {"P01"})
    assert [e.column for e in errs] == ["amount"]


def test_wrong_type_names_row_and_column():
    errs = validate_wbs(_wbs(_wbs_row(), _wbs_row(budget="abc")))
    assert len(errs) == 1
    assert (errs[0].row, errs[0].column) == (3, "budget")
    assert "wrong type" in errs[0].message


def test_wrong_date_type_is_reported():
    errs = validate_wbs(_wbs(_wbs_row(planned_start="not-a-date")))
    assert (errs[0].row, errs[0].column) == (2, "planned_start")
    assert "wrong type" in errs[0].message


@pytest.mark.parametrize("col,val", [
    ("percent_complete", "101"),
    ("percent_complete", "-1"),
    ("budget", "-0.01"),
])
def test_out_of_range_wbs_values(col, val):
    errs = validate_wbs(_wbs(_wbs_row(**{col: val})))
    assert len(errs) == 1
    assert (errs[0].row, errs[0].column) == (2, col)
    assert "out of range" in errs[0].message


def test_range_boundaries_are_accepted():
    df = _wbs(_wbs_row(percent_complete="0", budget="0"),
              _wbs_row(percent_complete="100"))
    assert validate_wbs(df) == []


def test_negative_cbs_amount_is_out_of_range():
    df = _cbs({"project_id": "P01", "description": "x", "amount": "-5"})
    errs = validate_cbs(df, {"P01"})
    assert (errs[0].row, errs[0].column) == (2, "amount")
    assert "out of range" in errs[0].message


def test_date_order_violation_names_row():
    errs = validate_wbs(_wbs(
        _wbs_row(),
        _wbs_row(planned_start="2024-03-01", planned_finish="2024-02-01"),
    ))
    assert len(errs) == 1
    assert (errs[0].row, errs[0].column) == (3, "planned_finish")
    assert "earlier" in errs[0].message


def test_equal_start_and_finish_is_valid():
    df = _wbs(_wbs_row(planned_start="2024-01-01", planned_finish="2024-01-01"))
    assert validate_wbs(df) == []


def test_unknown_project_id_is_reported():
    df = _cbs(
        {"project_id": "P01", "description": "x", "amount": "10"},
        {"project_id": "P99", "description": "y", "amount": "10"},
    )
    errs = validate_cbs(df, {"P01"})
    assert len(errs) == 1
    assert (errs[0].row, errs[0].column) == (3, "project_id")
    assert "P99" in errs[0].message


def test_all_errors_are_collected_not_just_first():
    errs = validate_wbs(_wbs(_wbs_row(budget="-1", percent_complete="200")))
    assert {e.column for e in errs} == {"budget", "percent_complete"}


def test_wrong_file_format_is_rejected_naming_accepted_formats():
    with pytest.raises(FileFormatError) as exc:
        parse_wbs_file(io.BytesIO(b"data"), filename="wbs.pdf")
    assert "CSV" in str(exc.value) and "xlsx" in str(exc.value)


def test_wrong_file_format_rejected_for_cbs():
    with pytest.raises(FileFormatError):
        parse_cbs_file(io.StringIO("a"), {"P01"}, filename="cbs.txt")


def test_invalid_file_content_raises_and_returns_no_records():
    csv_text = (
        "project_id,wbs_code,wbs_name,budget,planned_start,planned_finish,percent_complete\n"
        "P01,1.1,Foundations,1000,2024-01-01,2024-02-01,150\n"
    )
    with pytest.raises(SchemaValidationError) as exc:
        parse_wbs_file(io.StringIO(csv_text), filename="wbs.csv")
    assert exc.value.errors[0].column == "percent_complete"


def test_valid_csv_parses_to_records():
    csv_text = (
        "project_id,wbs_code,wbs_name,budget,planned_start,planned_finish,percent_complete\n"
        "P01,1.1,Foundations,1000,2024-01-01,2024-02-01,50\n"
    )
    recs = parse_wbs_file(io.StringIO(csv_text), filename="wbs.csv")
    assert len(recs) == 1 and recs[0].project_id == "P01"
