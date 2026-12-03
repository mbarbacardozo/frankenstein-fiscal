"""Package PV comes from each package's own baseline curve, never above its budget."""
from datetime import timedelta
import pytest
from hypothesis import given
from src.evm import compute_project_metrics, current_budget, planned_series
from tests.tier1.test_evm_identities_property import evm_scenario
# Feature: baseline package PV
@given(evm_scenario())
def test_package_pv_within_zero_and_budget(scenario):
    packages, items, matches, orders, snapshots, status_date, dist = scenario
    m = compute_project_metrics(*scenario)
    for pkg, pm in zip(packages, m.packages):
        ceiling = max(current_budget(pkg, orders, status_date), 0.0)
        assert -1e-6 <= pm.pv <= ceiling + 1e-6, pkg.code
# Feature: baseline package PV
@given(evm_scenario())
def test_sum_of_package_pv_equals_project_pv(scenario):
    m = compute_project_metrics(*scenario)
    assert sum(p.pv for p in m.packages) == pytest.approx(m.pv, abs=0.01)
# Feature: baseline package PV
@given(evm_scenario())
def test_planned_s_curve_is_non_decreasing_and_ends_at_bac(scenario):
    packages, _items, _matches, _orders, _snaps, _status, dist = scenario
    if not packages:
        return
    start = min(p.planned_start for p in packages)
    end = max(p.planned_finish for p in packages)
    if (end - start).days > 1500:
        return
    series = planned_series(packages, [], start - timedelta(days=1), end + timedelta(days=1), dist)
    values = [v for _d, v in series]
    assert values[0] == pytest.approx(0.0, abs=1e-6)
    assert all(b >= a - 1e-6 for a, b in zip(values, values[1:]))
    assert values[-1] == pytest.approx(sum(p.budget for p in packages), rel=1e-9, abs=0.01)
