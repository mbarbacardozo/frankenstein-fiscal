"""Property 17: Classification monotonicity."""
from hypothesis import given, strategies as st

from src.evm import classify_state

SEVERITY = {"alive": 0, "zombie": 1, "flatline": 2}

_index = st.floats(min_value=0, max_value=10, allow_nan=False, allow_infinity=False)
_maybe_index = st.one_of(st.none(), _index)
_amount = st.floats(min_value=0, max_value=1e9, allow_nan=False, allow_infinity=False)
_bac = st.floats(min_value=0.01, max_value=1e9, allow_nan=False, allow_infinity=False)


def _worst(cpi, spi):
    defined = [v for v in (cpi, spi) if v is not None]
    return min(defined) if defined else None


# Feature: frankenstein-fiscal-platform, Property 17: Classification monotonicity
@given(_maybe_index, _maybe_index, _maybe_index, _maybe_index, st.one_of(st.none(), _amount), _bac)
def test_higher_min_index_is_not_more_severe(cpi1, spi1, cpi2, spi2, eac, bac):
    """**Validates: Requirements 9.10**"""
    w1, w2 = _worst(cpi1, spi1), _worst(cpi2, spi2)
    if w1 is None or w2 is None:
        return
    if w1 < w2:
        low, high = (cpi1, spi1), (cpi2, spi2)
    else:
        low, high = (cpi2, spi2), (cpi1, spi1)
    s_low = SEVERITY[classify_state(*low, eac, bac)]
    s_high = SEVERITY[classify_state(*high, eac, bac)]
    assert s_high <= s_low
