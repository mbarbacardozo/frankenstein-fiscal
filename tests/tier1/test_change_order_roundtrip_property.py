"""Property 38: Change_Order round trip.

parse(print(records)) == records, and printing the parsed records gives the
same text, for additive and deductive, approved and pending orders.

Validates: Requirements 25.4, 25.5, 25.12
"""
import dataclasses
import io
from datetime import date

import pytest
from hypothesis import given, strategies as st

from src import io as fio
from src.models import WorkPackageRecord
from tests.strategies import change_orders

pytestmark = pytest.mark.tier1

CODES = ["1.1", "1.2", "1.3"]
# Large budgets so no generated approved order makes a budget negative.
PACKAGES = {"P01": {c: WorkPackageRecord("P01", c, f"Paquete {c}", 1e9,
                                         date(2026, 1, 1), date(2026, 12, 31), 0.0)
                    for c in CODES}}

_description = st.text(
    alphabet=st.characters(min_codepoint=32, max_codepoint=126), max_size=30
).map(str.strip)


@st.composite
def orders_with_text(draw):
    orders = draw(change_orders(wbs_codes=CODES))
    return [dataclasses.replace(o, description=draw(_description)) for o in orders]


def _parse(text):
    return fio.parse_change_order_file(io.StringIO(text), PACKAGES, "co.csv")


@given(orders_with_text())
def test_parse_print_round_trip(orders):
    text = fio.print_change_orders(orders)
    assert _parse(text) == orders


@given(orders_with_text())
def test_print_parse_print_is_stable(orders):
    text = fio.print_change_orders(orders)
    assert fio.print_change_orders(_parse(text)) == text
