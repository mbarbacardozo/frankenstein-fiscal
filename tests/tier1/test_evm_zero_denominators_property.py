"""Property 14: No crash on zero denominators."""
from datetime import date

from hypothesis import given, strategies as st

from src.evm import (
    CostItemInput,
    SnapshotInput,
    WorkPackageInput,
    compute_package_metrics,
    compute_project_metrics,
)
from tests.tier1.test_evm_identities_property import evm_scenario


def _check_undefined(x):
    """Undefined_Metrics are None exactly in the zero-denominator cases."""
    # AC == 0: CPI, EAC, ETC, VAC undefined
    if x.ac == 0:
        assert x.cpi is None
        assert x.eac is None and x.etc is None and x.vac is None
    else:
        assert x.cpi is not None
    # CPI == 0: EAC, ETC, VAC undefined
    if x.cpi == 0:
        assert x.eac is None and x.etc is None and x.vac is None
    if x.cpi not in (None, 0):
        assert x.eac is not None and x.etc is not None and x.vac is not None
    # PV == 0: SPI undefined
    assert (x.spi is None) == (x.pv == 0)
    # BAC == AC: TCPI undefined
    assert (x.tcpi is None) == (x.bac == x.ac)


# Feature: frankenstein-fiscal-platform, Property 14: No crash on zero denominators
@given(evm_scenario())
def test_no_crash_and_exact_undefined_metrics(scenario):
    """**Validates: Requirements 8.1, 8.2, 8.3, 8.4, 8.8**"""
    m = compute_project_metrics(*scenario)
    for x in [m, *m.packages]:
        _check_undefined(x)


# Feature: frankenstein-fiscal-platform, Property 14: No crash on zero denominators
@given(
    budget=st.floats(min_value=1, max_value=1e9),
    percent=st.floats(min_value=0, max_value=100),
    cost_is_budget=st.booleans(),
    zero_pv=st.booleans(),
    zero_ac=st.booleans(),
)
def test_forced_zero_cases(budget, percent, cost_is_budget, zero_pv, zero_ac):
    """**Validates: Requirements 8.1, 8.2, 8.3, 8.4, 8.8**"""
    start, finish = date(2025, 1, 1), date(2025, 12, 31)
    status = date(2024, 12, 1) if zero_pv else date(2025, 6, 30)
    pkg = WorkPackageInput("1.1", budget, start, finish, percent)
    cost = 0.0 if zero_ac else (budget if cost_is_budget else budget / 3)
    snap = SnapshotInput("1.1", date(2024, 11, 1), percent, cost)
    pm = compute_package_metrics(pkg, budget, [], snap, status)
    _check_undefined(pm)
    if zero_pv:
        assert pm.pv == 0 and pm.spi is None
    if zero_ac:
        assert pm.cpi is None and pm.eac is None
    if cost_is_budget and not zero_ac:
        assert pm.tcpi is None
    pr = compute_project_metrics(
        [pkg], [CostItemInput(budget, "1.1")], None, [], [snap], status
    )
    _check_undefined(pr)


def test_zero_ev_with_positive_ac_gives_zero_cpi_and_undefined_eac():
    pkg = WorkPackageInput("1.1", 1000.0, date(2025, 1, 1), date(2025, 12, 31), 0.0)
    snap = SnapshotInput("1.1", date(2025, 5, 1), 0.0, 100.0)
    pm = compute_package_metrics(pkg, 1000.0, [], snap, date(2025, 6, 30))
    assert pm.cpi == 0
    assert pm.eac is None and pm.etc is None and pm.vac is None
