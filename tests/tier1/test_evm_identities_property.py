"""Property 12: EVM algebraic identities."""
from datetime import date

import pytest
from hypothesis import given, strategies as st

from src.evm import (
    CostItemInput,
    SnapshotInput,
    WorkPackageInput,
    compute_project_metrics,
)
from src.pv import ChangeOrderInput
from tests.strategies import change_orders, project_inputs, pv_distribution, snapshot_history


@st.composite
def evm_scenario(draw):
    """Engine inputs built from the shared strategies."""
    records, costs, status_date = draw(project_inputs())
    packages = [
        WorkPackageInput(r.wbs_code, r.budget, r.planned_start, r.planned_finish, r.percent_complete)
        for r in records
    ]
    codes = [p.code for p in packages]
    items = [
        CostItemInput(c.amount, draw(st.one_of(st.none(), st.sampled_from(codes))))
        for c in costs
    ]
    orders = [
        ChangeOrderInput(o.amount_usd, o.date, o.status, o.wbs_code)
        for o in draw(change_orders(status_date=status_date, wbs_codes=codes))
    ]
    snapshots = []
    for code in codes:
        if draw(st.booleans()):
            snapshots += [
                SnapshotInput(s.wbs_code, s.snapshot_date, s.actual_percent, s.actual_cost_usd)
                for s in draw(snapshot_history(wbs_code=code))
            ]
    return packages, items, None, orders, snapshots, status_date, draw(pv_distribution())


# Feature: frankenstein-fiscal-platform, Property 12: EVM algebraic identities
@given(evm_scenario())
def test_evm_identities(scenario):
    """**Validates: Requirements 7.9**"""
    m = compute_project_metrics(*scenario)
    for x in [m, *m.packages]:
        assert x.cv == pytest.approx(x.ev - x.ac)
        assert x.sv == pytest.approx(x.ev - x.pv)
        if x.eac is not None:
            assert x.vac == pytest.approx(x.bac - x.eac)
