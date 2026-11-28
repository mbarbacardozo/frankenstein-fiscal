"""Unit tests for the reworked Schema_Validator: BOQ hierarchy rules, optional WBS scope
and the flat-CBS-schema replacements (rework of task 4.3).

Change_Order and Snapshot rules are not covered here: they wait for task 4.15.

Validates: Requirements 1.4, 1.14, 1.15, 1.16, 1.17, 1.18, 1.20, 17.6, 17.16
"""
import io

import pandas as pd
import pytest

from src.io import SchemaValidationError, parse_wbs_file, validate_cbs

WBS_HEADER = "project_id,wbs_code,wbs_name,budget,planned_start,planned_finish,percent_complete"


def _boq(**over):
    """A valid two-level BOQ: chapter 1., sub-chapter 1.1 and two line items."""
    rows = [
        _r("1.", "Chapter", total="150"),
        _r("1.1", "Sub-chapter", total="150"),
        _r("1.1.1", "Item A", unit="m", quantity="10", unit_price="5", total="50"),
        _r("1.1.2", "Item B", unit="u", quantity="1", unit_price="100", total="100"),
    ]
    for key, val in over.items():  # key like "1.1.1:total"
        code, col = key.split(":")
        for r in rows:
            if r["code"] == code:
                r[col] = val
    return rows


def _r(code, description, unit="", quantity="", unit_price="", total="0"):
    return {
        "project_id": "P01", "code": code, "description": description, "unit": unit,
        "quantity": quantity, "unit_price": unit_price, "total": total,
    }


def _validate(rows):
    return validate_cbs(pd.DataFrame(rows), {"P01"})


def _has(errs, column, text):
    return any(e.column == column and text in e.message for e in errs)


def test_valid_boq_has_no_errors():
    assert _validate(_boq()) == []


# ---- replacements for the removed flat-CBS tests

def test_missing_cbs_column_is_reported():
    df = pd.DataFrame(_boq()).drop(columns=["unit_price"])
    errs = validate_cbs(df, {"P01"})
    assert [e.column for e in errs] == ["unit_price"]
    assert "missing" in errs[0].message


def test_negative_cbs_total_is_out_of_range():
    errs = _validate(_boq(**{"1.1.1:total": "-5"}))
    assert any(e.row == 4 and e.column == "total" and "out of range" in e.message for e in errs)


def test_unknown_project_id_is_reported():
    rows = _boq()
    rows[3]["project_id"] = "P99"
    errs = _validate(rows)
    assert any(e.row == 5 and e.column == "project_id" and "P99" in e.message for e in errs)


# ---- BOQ hierarchy rules

@pytest.mark.parametrize("code", ["1", "A.1", "1.1.1.1", "1..1"])
def test_bad_code_form_is_reported(code):
    rows = _boq()
    rows.append(_r(code, "Bad", unit="m", quantity="1", unit_price="1", total="1"))
    errs = _validate(rows)
    assert any(e.row == 6 and e.column == "code" and "invalid code" in e.message for e in errs)


def test_duplicate_code_is_reported():
    rows = _boq()
    rows.append(_r("1.1.2", "Dup", unit="u", quantity="1", unit_price="1", total="1"))
    assert _has(_validate(rows), "code", "duplicate code '1.1.2'")


def test_missing_parent_is_reported():
    rows = [r for r in _boq() if r["code"] != "1.1"]
    assert _has(_validate(rows), "code", "parent code '1.1'")


def test_cost_item_total_must_equal_quantity_times_unit_price():
    errs = _validate(_boq(**{"1.1.1:total": "60"}))
    e = next(e for e in errs if e.row == 4 and e.column == "total" and "quantity x unit_price" in e.message)
    assert "60.00" in e.message and "50.00" in e.message  # stated and expected totals


def test_item_total_within_tolerance_is_accepted():
    rows = _boq(**{"1.1.1:total": "50.01"})
    rows[1]["total"] = rows[0]["total"] = "150.01"
    assert _validate(rows) == []


def test_chapter_total_must_equal_sum_of_children():
    errs = _validate(_boq(**{"1.1:total": "140"}))
    e = next(e for e in errs if e.row == 3 and e.column == "total" and "sum of its direct children" in e.message)
    assert "140.00" in e.message and "150.00" in e.message


def test_amount_must_equal_total():
    rows = _boq()
    for r in rows:
        r["amount"] = r["total"]
    assert _validate(rows) == []
    rows[2]["amount"] = "49"
    errs = _validate(rows)
    assert any(e.row == 4 and e.column == "amount" and "differs from total" in e.message for e in errs)


@pytest.mark.parametrize("col,val", [("unit", "m"), ("quantity", "2"), ("unit_price", "3")])
def test_chapter_row_must_have_empty_unit_quantity_and_unit_price(col, val):
    errs = _validate(_boq(**{f"1.:{col}": val}))
    assert _has(errs, col, "chapter row must have an empty")


def test_cost_item_requires_unit():
    assert _has(_validate(_boq(**{"1.1.1:unit": ""})), "unit", "required for a cost item")


def test_cost_item_quantity_must_be_greater_than_zero():
    errs = _validate(_boq(**{"1.1.1:quantity": "0", "1.1.1:total": "0", "1.1:total": "100", "1.:total": "100"}))
    assert _has(errs, "quantity", "greater than 0")


def test_cost_item_requires_unit_price():
    assert _has(_validate(_boq(**{"1.1.1:unit_price": ""})), "unit_price", "required for a cost item")


def test_all_boq_errors_are_collected():
    errs = _validate(_boq(**{"1.1.1:total": "60", "1.1:total": "140"}))
    assert len([e for e in errs if e.column == "total"]) >= 2


# ---- WBS without scope_description

def test_wbs_without_scope_column_is_accepted_and_stored_empty():
    csv_text = f"{WBS_HEADER}\nP01,1.1,Foundations,1000,2024-01-01,2024-02-01,50\n"
    recs = parse_wbs_file(io.StringIO(csv_text), filename="wbs.csv")
    assert recs[0].scope_description == ""


def test_wbs_with_empty_scope_value_is_accepted_and_stored_empty():
    csv_text = (
        "project_id,wbs_code,wbs_name,scope_description,budget,planned_start,planned_finish,percent_complete\n"
        "P01,1.1,Foundations,,1000,2024-01-01,2024-02-01,50\n"
    )
    recs = parse_wbs_file(io.StringIO(csv_text), filename="wbs.csv")
    assert recs[0].scope_description == ""


def test_wbs_scope_text_is_kept():
    csv_text = (
        "project_id,wbs_code,wbs_name,scope_description,budget,planned_start,planned_finish,percent_complete\n"
        "P01,1.1,Foundations,Piles and slab,1000,2024-01-01,2024-02-01,50\n"
    )
    recs = parse_wbs_file(io.StringIO(csv_text), filename="wbs.csv")
    assert recs[0].scope_description == "Piles and slab"


def test_wbs_scope_does_not_mask_other_errors():
    csv_text = f"{WBS_HEADER}\nP01,1.1,Foundations,-1,2024-01-01,2024-02-01,50\n"
    with pytest.raises(SchemaValidationError) as exc:
        parse_wbs_file(io.StringIO(csv_text), filename="wbs.csv")
    assert exc.value.errors[0].column == "budget"
