"""Threshold boundary tests for classify_state (Req 9.8, 9.12)."""
import math

import pytest

from src import config
from src.evm import classify_state

BAC = 1000.0
EAC_OK = BAC  # well under the overrun limit


def test_min_index_exactly_at_alive_threshold_is_alive():
    assert classify_state(0.95, 1.20, EAC_OK, BAC) == "alive"
    assert classify_state(1.20, 0.95, EAC_OK, BAC) == "alive"


def test_min_index_just_below_alive_threshold_is_zombie():
    assert classify_state(math.nextafter(0.95, 0), 1.20, EAC_OK, BAC) == "zombie"


def test_min_index_exactly_at_zombie_threshold_is_zombie():
    assert classify_state(0.85, 1.0, EAC_OK, BAC) == "zombie"
    assert classify_state(1.0, 0.85, EAC_OK, BAC) == "zombie"


def test_min_index_just_below_zombie_threshold_is_flatline():
    assert classify_state(math.nextafter(0.85, 0), 1.0, EAC_OK, BAC) == "flatline"


def test_eac_exactly_at_limit_is_not_flatline():
    limit = config.EAC_OVERRUN_RATIO * BAC
    assert classify_state(1.0, 1.0, limit, BAC) == "alive"


def test_eac_just_above_limit_is_flatline():
    limit = config.EAC_OVERRUN_RATIO * BAC
    assert classify_state(1.0, 1.0, math.nextafter(limit, math.inf), BAC) == "flatline"


def test_changed_alive_threshold_is_honoured(monkeypatch):
    assert classify_state(0.90, 0.90, EAC_OK, BAC) == "zombie"
    monkeypatch.setattr(config, "ALIVE_THRESHOLD", 0.90)
    assert classify_state(0.90, 0.90, EAC_OK, BAC) == "alive"


def test_changed_zombie_and_eac_thresholds_are_honoured(monkeypatch):
    monkeypatch.setattr(config, "ZOMBIE_THRESHOLD", 0.70)
    assert classify_state(0.75, 0.80, EAC_OK, BAC) == "zombie"
    monkeypatch.setattr(config, "EAC_OVERRUN_RATIO", 1.05)
    assert classify_state(1.0, 1.0, 1.10 * BAC, BAC) == "flatline"
