"""Property 31: Abbreviation normalizer idempotence.

Validates: Requirements 27.1, 27.6
"""
import pytest
from hypothesis import given, strategies as st

from src.normalizer import normalize
from tests.strategies import abbreviation_text

pytestmark = pytest.mark.tier1


@given(abbreviation_text())
def test_normalize_is_idempotent(text):
    once = normalize(text)
    assert normalize(once) == once


@given(st.text(max_size=60))
def test_normalize_is_idempotent_on_arbitrary_text(text):
    once = normalize(text)
    assert normalize(once) == once
