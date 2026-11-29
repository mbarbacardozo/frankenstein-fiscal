"""Unit tests for the duplicate-code rules of the CBS and WBS files.

Requirements: 1.29, 1.30, 1.31, 17.24
"""
import io

import pandas as pd
import pytest

from src import io as fio

pytestmark = pytest.mark.tier1

CBS_HEADER = "project_id,code,description,unit,quantity,unit_price,total\n"


def _cbs_text(project_lines):
    """project_lines: {project_id: [(code, description, unit, qty, price, total), ...]}"""
    lines = [CBS_HEADER]
    for pid, rows in project_lines.items():
        for code, desc, unit, qty, price, total in rows:
            lines.append(f"{pid},{code},{desc},{unit},{qty},{price},{total}\n")
    return "".join(lines)


def _project(item_codes):
    """One chapter, one sub-chapter and line items of 10 USD each."""
    n = len(item_codes)
    rows = [("1.", "Capitulo", "", "", "", 10.0 * n),
            ("1.1", "Subcapitulo", "", "", "", 10.0 * n)]
    rows += [(c, f"Item {c}", "m", 1, 10, 10.0) for c in item_codes]
    return rows


def _cbs_errors(text):
    with pytest.raises(fio.SchemaValidationError) as exc:
        fio.parse_cbs_file(io.StringIO(text), filename="cbs.csv")
    return exc.value.errors


def _wbs_row(pid, code, name="Paquete"):
    return dict(project_id=pid, wbs_code=code, wbs_name=name, budget="100",
                planned_start="2026-01-01", planned_finish="2026-02-01",
                percent_complete="0")


# ------------------------------------------------------------------- CBS

def test_duplicated_cost_item_code_in_one_project_is_rejected():
    text = _cbs_text({"P01": _project(["1.1.1", "1.1.2", "1.1.1"])})
    dup = [e for e in _cbs_errors(text) if "duplicate" in e.message]
    assert len(dup) == 1
    err = dup[0]
    assert err.column == "code"
    assert err.row == 6  # the first repeat (header is row 1)
    assert "'1.1.1'" in err.message and "'P01'" in err.message
    assert "rows 4, 6" in err.message


def test_every_duplicated_code_is_listed_with_all_rows():
    text = _cbs_text({"P01": _project(["1.1.1", "1.1.2", "1.1.1", "1.1.2", "1.1.1"])})
    dup = sorted((e for e in _cbs_errors(text) if "duplicate" in e.message),
                 key=lambda e: e.row)
    assert [e.row for e in dup] == [6, 7]
    assert "'1.1.1'" in dup[0].message and "rows 4, 6, 8" in dup[0].message
    assert "'1.1.2'" in dup[1].message and "rows 5, 7" in dup[1].message
    # the whole file is rejected, so the error text carries every duplicate
    text_all = str(fio.SchemaValidationError(dup))
    assert "1.1.1" in text_all and "1.1.2" in text_all


def test_same_cost_item_code_in_two_projects_is_accepted():
    text = _cbs_text({"P01": _project(["1.1.1", "1.1.2"]),
                      "P02": _project(["1.1.1", "1.1.2"])})
    rows = fio.parse_cbs_file(io.StringIO(text), filename="cbs.csv")
    assert sum(1 for r in rows if r.code == "1.1.1") == 2


# ------------------------------------------------------------------- WBS

def test_duplicated_wbs_code_in_one_project_is_rejected():
    df = pd.DataFrame([_wbs_row("P01", "1.1"), _wbs_row("P01", "1.2"),
                       _wbs_row("P01", "1.1", "Otro")])
    errs = fio.validate_wbs(df)
    assert len(errs) == 1
    err = errs[0]
    assert (err.row, err.column) == (4, "wbs_code")
    assert "'1.1'" in err.message and "'P01'" in err.message
    assert "rows 2, 4" in err.message


def test_every_duplicated_wbs_code_is_listed():
    df = pd.DataFrame([_wbs_row("P01", "1.1"), _wbs_row("P01", "1.2"),
                       _wbs_row("P01", "1.1"), _wbs_row("P01", "1.2"),
                       _wbs_row("P01", "1.1")])
    errs = fio.validate_wbs(df)
    assert [(e.row, e.column) for e in errs] == [(4, "wbs_code"), (5, "wbs_code")]
    assert "rows 2, 4, 6" in errs[0].message
    assert "rows 3, 5" in errs[1].message


def test_same_wbs_code_in_two_projects_is_accepted():
    df = pd.DataFrame([_wbs_row("P01", "1.1"), _wbs_row("P02", "1.1")])
    assert fio.validate_wbs(df) == []


def test_parse_wbs_file_rejects_the_whole_file_on_duplicates():
    text = ("project_id,wbs_code,wbs_name,budget,planned_start,planned_finish,percent_complete\n"
            "P01,1.1,A,100,2026-01-01,2026-02-01,0\n"
            "P01,1.1,B,100,2026-01-01,2026-02-01,0\n")
    with pytest.raises(fio.SchemaValidationError) as exc:
        fio.parse_wbs_file(io.StringIO(text), "wbs.csv")
    assert "duplicate wbs_code '1.1' in project 'P01' (rows 2, 3)" in str(exc.value)
