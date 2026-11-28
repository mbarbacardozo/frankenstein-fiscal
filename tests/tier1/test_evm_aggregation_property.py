"""Property 13: EV aggregation."""
import dataclasses

import pytest
from hypothesis import given

from src.evm import compute_project_metrics
from tests.tier1.test_evm_identities_property import evm_scenario


# Feature: frankenstein-fiscal-platform, Property 13: EV aggregation
@given(evm_scenario())
def test_project_ev_is_sum_of_package_ev(scenario):
    """**Validates: Requirements 7.10, 7.11**"""
    m = compute_project_metrics(*scenario)
    assert m.ev == pytest.approx(sum(p.ev for p in m.packages))


# Feature: frankenstein-fiscal-platform, Property 13: EV aggregation (all packages at 100%)
@given(evm_scenario())
def test_ev_equals_bac_when_all_packages_complete(scenario):
    """**Validates: Requirements 7.10, 7.11**"""
    packages, items, third, orders, _snapshots, status_date, dist = scenario
    done = [dataclasses.replace(p, percent_complete=100.0) for p in packages]
    # No snapshots: a snapshot would override the package percent complete.
    m = compute_project_metrics(done, items, third, orders, [], status_date, dist)
    assert m.ev == pytest.approx(sum(p.ev for p in m.packages))
    assert m.ev == pytest.approx(m.bac)
