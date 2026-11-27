"""Property 6: Parse-print round trip for File_Parser / File_Printer."""
import io

import pytest
from hypothesis import given, strategies as st

from src.io import parse_cbs_file, parse_wbs_file, print_cbs, print_wbs
from tests.strategies import cost_item, work_package

pytestmark = pytest.mark.tier1

_IDS = {"P01", "P02", "P03", "P04", "P05"}


def _csv(text: str) -> io.StringIO:
    return io.StringIO(text)


# Feature: frankenstein-fiscal-platform, Property 6: Parse-print round trip
# **Validates: Requirements 1.9, 1.10, 1.11**
@given(st.lists(work_package(), max_size=15))
def test_wbs_parse_print_round_trip(records):
    text = print_wbs(records)
    parsed = parse_wbs_file(_csv(text), filename="wbs.csv")
    assert parsed == records
    assert parse_wbs_file(_csv(print_wbs(parsed)), filename="wbs.csv") == parsed


# Feature: frankenstein-fiscal-platform, Property 6: Parse-print round trip
# **Validates: Requirements 1.9, 1.10, 1.11**
@given(st.lists(cost_item(), max_size=15))
def test_cbs_parse_print_round_trip(records):
    text = print_cbs(records)
    parsed = parse_cbs_file(_csv(text), _IDS, filename="cbs.csv")
    assert parsed == records
    assert parse_cbs_file(_csv(print_cbs(parsed)), _IDS, filename="cbs.csv") == parsed
