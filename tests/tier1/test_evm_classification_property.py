"""Property 16: Classification totality and idempotence."""
from typing import get_args

from hypothesis import given, strategies as st

from src.evm import ProjectState, classify_state

STATES = set(get_args(ProjectState))

_index = st.one_of(
    st.none(),
    st.floats(min_value=0, max_value=10, allow_nan=False, allow_infinity=False),
)
_amount = st.floats(min_value=0, max_value=1e9, allow_nan=False, allow_infinity=False)
_bac = st.floats(min_value=0.01, max_value=1e9, allow_nan=False, allow_infinity=False)


# Feature: frankenstein-fiscal-platform, Property 16: Classification totality and idempotence
@given(_index, _index, st.one_of(st.none(), _amount), _bac)
def test_classification_total_and_idempotent(cpi, spi, eac, bac):
    """**Validates: Requirements 9.9, 9.11**"""
    first = classify_state(cpi, spi, eac, bac)
    second = classify_state(cpi, spi, eac, bac)
    assert first in STATES
    assert first == second
    if cpi is None and spi is None:
        assert first == "undetermined"
    else:
        assert first != "undetermined"
