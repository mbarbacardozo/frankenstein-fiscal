"""Property 9: Confidence band boundaries."""
from hypothesis import given

from src import config
from src.matching import band_for_score
from tests.strategies import match_score


# Feature: frankenstein-fiscal-platform, Property 9: Confidence band boundaries
@given(match_score())
def test_band_boundaries(score):
    """**Validates: Requirements 5.1, 5.2, 5.3, 5.4**"""
    band = band_for_score(score)
    assert (band == "high") == (score >= config.BAND_HIGH_LIMIT)
    assert (band == "review") == (config.BAND_REVIEW_LIMIT <= score < config.BAND_HIGH_LIMIT)
    assert (band == "unmatched") == (score < config.BAND_REVIEW_LIMIT)
