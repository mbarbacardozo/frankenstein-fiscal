"""Property 6 (reworked): parse-print round trip for optional scope and BOQ hierarchies.

Extends tests/tier1/test_io_roundtrip.py (task 4.2) without editing it.
"""
import io
from dataclasses import replace

import pytest
from hypothesis import given, strategies as st

from src.io import parse_cbs_file, parse_wbs_file, print_cbs, print_wbs
from tests.strategies import boq_hierarchy, scope_description, work_package

pytestmark = pytest.mark.tier1


def _csv(text: str) -> io.StringIO:
    return io.StringIO(text)


@st.composite
def _wbs_with_scope(draw):
    # wbs_code is unique per project (Req 1.30)
    records = draw(st.lists(work_package(), max_size=10,
                            unique_by=lambda r: (r.project_id, r.wbs_code)))
    with_scope = draw(st.booleans())
    if not with_scope:
        return records
    return [replace(r, scope_description=draw(scope_description())) for r in records]


def _normalized(records):
    """A blank scope is stored as the empty string."""
    return [replace(r, scope_description=(r.scope_description or "")
                    if (r.scope_description or "").strip() else "") for r in records]


# Feature: frankenstein-fiscal-platform, Property 6: Parse-print round trip
# **Validates: Requirements 1.9, 1.10, 1.11, 1.19, 1.20, 1.21**
@given(_wbs_with_scope())
def test_wbs_round_trip_with_and_without_scope(records):
    expected = _normalized(records)
    parsed = parse_wbs_file(_csv(print_wbs(records)), filename="wbs.csv")
    assert parsed == expected
    assert parse_wbs_file(_csv(print_wbs(parsed)), filename="wbs.csv") == parsed


# Feature: frankenstein-fiscal-platform, Property 6: Parse-print round trip
# **Validates: Requirements 1.9, 1.10, 1.11, 1.19, 1.20, 1.21**
@given(boq_hierarchy())
def test_cbs_hierarchy_round_trip(rows):
    # The parser stores amount equal to total (Req 1.18); everything else is preserved.
    expected = [replace(r, amount=r.total) for r in rows]
    parsed = parse_cbs_file(_csv(print_cbs(rows)), {"P01"}, filename="cbs.csv")
    assert parsed == expected
    assert any(r.row_type == "chapter" for r in parsed)
    assert parse_cbs_file(_csv(print_cbs(parsed)), {"P01"}, filename="cbs.csv") == parsed


def test_wbs_file_without_scope_column_parses_with_empty_scope():
    text = (
        "project_id,wbs_code,wbs_name,budget,planned_start,planned_finish,percent_complete\n"
        "P01,1.1,pipe,100.0,2025-01-01,2025-02-01,10.0\n"
    )
    parsed = parse_wbs_file(_csv(text), filename="wbs.csv")
    assert parsed[0].scope_description == ""
    assert parse_wbs_file(_csv(print_wbs(parsed)), filename="wbs.csv") == parsed
