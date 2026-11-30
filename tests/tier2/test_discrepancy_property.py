"""Task 12.3. Property 24: Discrepancy rule.
Validates: Requirements 20.4, 20.5, 20.13
"""
from hypothesis import given, strategies as st
from src import config
from src.vision import PhotoCheck, check_from_cache_entry, is_discrepancy

pct = st.integers(min_value=0, max_value=100).map(float)
margin = st.integers(min_value=0, max_value=40).map(float)


@given(reported=pct, visible=pct, m=margin)
def test_flag_iff_visible_is_more_than_margin_below_reported(reported, visible, m):
    assert is_discrepancy(reported, visible, m) == (reported - visible > m)


@given(reported=pct, visible=pct)
def test_default_margin_comes_from_config(reported, visible):
    assert is_discrepancy(reported, visible) == is_discrepancy(reported, visible, config.DISCREPANCY_MARGIN)


@given(visible=pct)
def test_exactly_at_the_margin_is_not_flagged(visible):
    reported = visible + config.DISCREPANCY_MARGIN
    assert not is_discrepancy(reported, visible)
    assert is_discrepancy(reported + 1, visible)


@given(reported=pct, visible=pct)
def test_a_photo_above_the_reported_percent_is_never_flagged(reported, visible):
    if visible >= reported:
        assert not is_discrepancy(reported, visible)


@given(reported=pct, visible=pct, stale=st.booleans())
def test_cached_flag_is_recomputed_from_the_ai_value(reported, visible, stale):
    entry = {"visible_progress": visible, "provider": "p", "model_id": "m",
             "discrepancy_flagged": stale, "description": "d"}
    check = check_from_cache_entry(entry, reported)
    assert check.ok and check.discrepancy == is_discrepancy(reported, visible)
    assert check.difference == reported - visible
    assert isinstance(check, PhotoCheck)
