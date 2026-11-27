"""Unit tests for Confidence_Band limits (Req 5.1, 5.2, 5.3, 17.5)."""
import pytest

from src.matching import band_for_score


@pytest.mark.parametrize(
    "score,expected",
    [
        (0.80, "high"),
        (0.7999, "review"),
        (0.60, "review"),
        (0.5999, "unmatched"),
        (0, "unmatched"),
        (1, "high"),
    ],
)
def test_band_limits(score, expected):
    assert band_for_score(score) == expected
