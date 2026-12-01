"""Variance alerts: thresholds, consistency with the Alive / Zombie / Flatline states, portfolio KPIs.
Hand-computed cases plus a property test that an alert is never softer than the project state.
"""
import pytest
from hypothesis import given, strategies as st

from src import alerts, config, db, demo, evm, portfolio
from src.alerts import CRITICAL, ON_TRACK, VERIFY, WATCH, classify_alert, gap_points


def test_gap_is_actual_minus_planned_percent_at_the_status_date():
    # EV 50, PV 60, BAC 200 -> actual 25%, planned 30%, gap -5.0 points
    assert gap_points(50, 60, 200) == -5.0
    assert gap_points(60, 50, 200) == 5.0
    assert gap_points(1, 1, 0) is None and gap_points(None, 1, 10) is None


@pytest.mark.parametrize("gap,expected", [
    (0.0, ON_TRACK), (-4.9, ON_TRACK), (3.0, ON_TRACK), (9.9, ON_TRACK),
    (-5.0, WATCH), (-9.9, WATCH),
    (-10.0, CRITICAL), (-25.0, CRITICAL),
    (10.0, VERIFY), (30.0, VERIFY),
])
def test_gap_thresholds_with_healthy_indices(gap, expected):
    assert classify_alert(gap, 1.0, 1.0, 100.0, 100.0).level == expected


@pytest.mark.parametrize("cpi,spi,expected", [
    (0.95, 0.95, ON_TRACK), (0.949, 1.0, WATCH), (1.0, 0.90, WATCH),
    (0.85, 0.85, WATCH), (0.849, 1.0, CRITICAL), (1.0, 0.5, CRITICAL),
])
def test_index_thresholds(cpi, spi, expected):
    assert classify_alert(0.0, cpi, spi, 100.0, 100.0).level == expected


def test_eac_above_the_limit_is_critical_and_below_it_is_not():
    assert classify_alert(0.0, 1.0, 1.0, 115.1, 100.0).level == CRITICAL
    assert classify_alert(0.0, 1.0, 1.0, 114.9, 100.0).level == ON_TRACK


def test_ahead_by_ten_points_asks_to_verify_and_keeps_the_flag_when_something_worse_applies():
    a = classify_alert(12.0, 1.0, 1.0, 100.0, 100.0)
    assert a.level == VERIFY and a.verify_progress and a.action_key == "verify"
    b = classify_alert(12.0, 0.80, 1.0, 100.0, 100.0)            # ahead of plan but CPI is critical
    assert b.level == CRITICAL and b.verify_progress
    assert "Verify that reported progress is not overstated" in alerts.action_text(b, "en")
    assert not classify_alert(9.9, 1.0, 1.0, 100.0, 100.0).verify_progress


def test_actions_match_the_wording_of_the_spec():
    assert alerts.action_text(classify_alert(-6.0, 1.0, 1.0, 100.0, 100.0)) == (
        "Investigate the cause and prepare a recovery plan (corrective action).")
    assert alerts.action_text(classify_alert(-12.0, 1.0, 1.0, 100.0, 100.0)) == (
        "Consider a change request (re-baseline or additional budget) through integrated change control.")
    assert alerts.action_text(classify_alert(0.0, 1.0, 1.0, 100.0, 100.0)) == ""


def test_undefined_inputs_are_undetermined_not_an_error():
    assert classify_alert(None, None, None, None, None).level == alerts.UNDETERMINED


def test_thresholds_follow_the_config(monkeypatch):
    monkeypatch.setattr(config, "ALERT_WATCH_GAP_POINTS", 2.0)
    assert classify_alert(-2.5, 1.0, 1.0, 100.0, 100.0).level == WATCH


def test_alert_limits_default_to_the_state_limits():
    assert config.ALERT_WATCH_INDEX == config.ALIVE_THRESHOLD
    assert config.ALERT_CRITICAL_INDEX == config.ZOMBIE_THRESHOLD
    assert config.ALERT_EAC_CRITICAL_RATIO == config.EAC_OVERRUN_RATIO


@given(st.one_of(st.none(), st.floats(0.0, 2.0)), st.one_of(st.none(), st.floats(0.0, 2.0)),
       st.one_of(st.none(), st.floats(0.0, 3.0)), st.one_of(st.none(), st.floats(-50.0, 50.0)))
def test_an_alert_is_never_softer_than_the_project_state(cpi, spi, eac_ratio, gap):
    bac = 100.0
    eac = None if eac_ratio is None else eac_ratio * bac
    state = evm.classify_state(cpi, spi, eac, bac)
    level = classify_alert(gap, cpi, spi, eac, bac).level
    if state == "flatline":
        assert level == CRITICAL
    if state == "zombie":
        assert level in (WATCH, CRITICAL)


def test_demo_portfolio_alerts_and_kpis():
    store = db.get_store("alerts-demo")[0]
    try:
        demo.load_demo_portfolio(store)
        rows = portfolio.portfolio_rows(store)
        kpis = portfolio.portfolio_kpis(rows)
        assert kpis.projects == 10 and sum(kpis.states.values()) == 10
        assert kpis.bac_total == pytest.approx(sum(r.bac for r in rows))
        assert kpis.critical_alerts == sum(r.alert.level == CRITICAL for r in rows)
        for r in rows:                                           # consistent with the state on real data
            if r.state == "flatline":
                assert r.alert.level == CRITICAL
            if r.state == "zombie":
                assert r.alert.level in (WATCH, CRITICAL)
            assert r.alert.gap_points == pytest.approx((r.ev - r.pv) / r.bac * 100, abs=0.06)
    finally:
        db.close_store("alerts-demo")
