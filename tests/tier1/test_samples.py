"""Task 6.13: downloadable sample WBS and CBS files.
Requirements: 1.32, 1.33, 1.34
"""
import io as _io
import pytest
from src import db, io, samples, upload
@pytest.fixture(autouse=True)
def clean_registry():
    for sid in list(db._registry):
        db.close_store(sid)
    yield
    for sid in list(db._registry):
        db.close_store(sid)
def _file(text: str) -> _io.BytesIO:
    return _io.BytesIO(text.encode("utf-8"))
def test_sample_files_pass_the_schema_validator():
    wbs = io.parse_wbs_file(_file(samples.sample_wbs_csv()), "w.csv")
    cbs = io.parse_cbs_file(_file(samples.sample_cbs_csv()), None, "c.csv")
    assert len(wbs) == 4
    assert {r.project_id for r in wbs} == {r.project_id for r in cbs} == {samples.SAMPLE_PROJECT_ID}
    assert any(r.row_type == "chapter" for r in cbs) and any(r.row_type == "item" for r in cbs)
def test_sample_project_is_not_a_demo_project():
    demo_ids = {f"P{n:02d}" for n in range(1, 11)}
    assert samples.SAMPLE_PROJECT_ID not in demo_ids
def test_sample_totals_are_equal_so_no_budget_warning():
    wbs = io.parse_wbs_file(_file(samples.sample_wbs_csv()), "w.csv")
    cbs = io.parse_cbs_file(_file(samples.sample_cbs_csv()), None, "c.csv")
    wbs_total = sum(r.budget for r in wbs)
    cbs_total = sum(r.total for r in cbs if r.row_type == "item")
    assert abs(wbs_total - cbs_total) <= 0.01
def test_sample_files_ingest_into_a_fresh_store_without_warnings():
    store = db.get_store("samples")[0]
    res_w = upload.ingest_wbs(store, _file(samples.sample_wbs_csv()), samples.SAMPLE_WBS_FILENAME)
    res_c = upload.ingest_cbs(store, _file(samples.sample_cbs_csv()), samples.SAMPLE_CBS_FILENAME)
    assert res_w.ok, res_w.errors
    assert res_c.ok, res_c.errors
    assert res_w.rows == 4
    assert not res_w.warnings and not res_c.warnings


def test_sample_files_are_deterministic_and_use_printer_column_order():
    assert samples.sample_wbs_csv() == samples.sample_wbs_csv()
    assert samples.sample_cbs_csv() == samples.sample_cbs_csv()
    assert samples.sample_wbs_csv().splitlines()[0] == ",".join(io.WBS_PRINT_COLUMNS)
    assert samples.sample_cbs_csv().splitlines()[0] == ",".join(io.CBS_COLUMNS)
