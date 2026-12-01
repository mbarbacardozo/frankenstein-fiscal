"""Physical progress percent series, chart view and Demo_Portfolio separation (Req 32).
Requirements: 32.1-32.8
"""
from datetime import date, timedelta
from pathlib import Path
import pytest
from streamlit.testing.v1 import AppTest
from app import charts
from src import db, demo, detail, portfolio
from src.evm import WeeklyPoint
from src.progress_series import (GAP_AHEAD, GAP_BEHIND, GAP_ON_PLAN, PlannedPoint, gap_label_key,
                                 percent, percent_series)
START = date(2026, 1, 1)
STATUS = date(2026, 1, 22)
PLANNED = [PlannedPoint(START + timedelta(days=i), 1000.0 * (i + 1) / 31, 1000.0) for i in range(31)]
def _weekly(ev_ratio: float, ac_factor: float = 3.0):
    # AC is deliberately very different from EV, to prove it never reaches the percent series
    return [WeeklyPoint(START + timedelta(days=d), bac=1000.0, pv=0.0, ev=1000.0 * (d + 1) / 31 * ev_ratio,
                        ac=1000.0 * (d + 1) / 31 * ac_factor, cpi=None, spi=None)
            for d in (6, 13, 20, 27)]       # the last one is after the Status_Date
def test_percent_is_clamped_and_undefined_without_bac():
    assert percent(50.0, 200.0) == pytest.approx(25.0)
    assert percent(250.0, 100.0) == 100.0 and percent(-5.0, 100.0) == 0.0
    assert percent(10.0, 0.0) is None and percent(10.0, -1.0) is None
def test_planned_reaches_100_at_the_planned_finish():
    s = percent_series(_weekly(1.0), PLANNED, STATUS)
    assert s.planned[0][0] == START and s.planned[-1][0] == START + timedelta(days=30)
    assert s.planned[-1][1] == pytest.approx(100.0)
    assert all(a[1] <= b[1] for a, b in zip(s.planned, s.planned[1:]))
def test_actual_stops_at_the_status_date():
    s = percent_series(_weekly(1.0), PLANNED, STATUS)
    assert [d for d, _ in s.actual] == [START + timedelta(days=d) for d in (6, 13, 20)]
    assert all(d <= STATUS for d, _ in s.actual)
def test_actual_is_ev_over_bac_and_never_uses_ac():
    a = percent_series(_weekly(0.8, ac_factor=3.0), PLANNED, STATUS).actual
    b = percent_series(_weekly(0.8, ac_factor=0.1), PLANNED, STATUS).actual
    assert a == b
    assert a[0][1] == pytest.approx(1000.0 * 7 / 31 * 0.8 / 1000.0 * 100)
@pytest.mark.parametrize("ratio, key", [(0.8, GAP_BEHIND), (1.2, GAP_AHEAD), (1.0, GAP_ON_PLAN)])
def test_gap_sign_and_label(ratio, key):
    s = percent_series(_weekly(ratio), PLANNED, STATUS)
    assert s.gap_date == START + timedelta(days=20)
    assert gap_label_key(s.gap_points) == key
    planned_then = dict(s.planned)[s.gap_date]
    assert s.gap_points == pytest.approx(round(s.actual[-1][1] - planned_then, 1))
def test_gap_labels_use_one_decimal_and_on_plan_when_equal_at_one_decimal():
    assert gap_label_key(0.04) == GAP_ON_PLAN and gap_label_key(-0.04) == GAP_ON_PLAN
    assert gap_label_key(None) is None
    assert charts.gap_text(5.84, "en") == "ahead by 5.8 pts"
    assert charts.gap_text(-2.8, "en") == "behind by 2.8 pts"
    assert charts.gap_text(0.0, "en") == "on plan"
    assert charts.gap_text(-2.8, "es") == "atrasado por 2.8 pts"
def test_dates_without_budget_give_no_point():
    s = percent_series(_weekly(1.0), [PlannedPoint(START, 0.0, 0.0)], STATUS)
    assert s.planned == [] and s.gap_points is None
def test_figure_has_labels_axis_legend_and_no_ac():
    fig = charts.build_percent_figure(percent_series(_weekly(0.8), PLANNED, STATUS), STATUS).figure
    by_name = {t.name: t for t in fig.data}
    assert set(by_name) == {"Planned %", "Actual %"}
    actual = by_name["Actual %"]
    # Only the last point (the Status_Date) carries a text label; the tooltip shows every value.
    assert list(actual.text) == ["", "", f"{actual.y[-1]:.1f}%"]
    assert [x for x in by_name["Planned %"].text if x] != [] and len([x for x in by_name["Planned %"].text if x]) == 1
    assert "%{y:.1f}%" in actual.hovertemplate
    assert max(by_name["Planned %"].x) == START + timedelta(days=30)
    assert max(actual.x) <= STATUS
    assert tuple(fig.layout.yaxis.range) == (0, 100)
    assert any("behind by" in (a.text or "") for a in fig.layout.annotations)
    assert not any("AC" in (t.name or "").split() for t in fig.data)
def test_figure_needs_two_actual_points():
    s = percent_series(_weekly(1.0)[:1], PLANNED, STATUS)
    assert charts.build_percent_figure(s, STATUS).message_key == charts.MSG_NEED_SNAPSHOTS
# --- Demo_Portfolio: do the curves separate according to each project's SPI? (Req 32.8) -------------
@pytest.fixture
def demo_store():
    sid = "pct-demo"
    store = db.get_store(sid)[0]
    assert demo.load_demo_portfolio(store).ok
    yield store
    db.close_store(sid)
def test_demo_actual_curve_separates_from_planned_according_to_spi(demo_store):
    """Only reports mismatches; never changes project parameters or states."""
    mismatches, rows = [], []
    for p in db.list_projects(demo_store):
        m = portfolio.metrics_for_project(demo_store, p)
        d = detail.build_series_data(demo_store, p)
        s = percent_series(d.weekly, d.planned_daily, p.status_date)
        assert s.planned[-1][1] == pytest.approx(100.0, abs=0.1)
        assert s.gap_date == p.status_date
        rows.append((p.project_id, round(m.spi, 3), s.gap_points))
        if abs(m.spi - 1.0) >= 0.02:         # clearly ahead or behind: the gap must have the same sign
            if (m.spi < 1.0) != (s.gap_points < 0):
                mismatches.append((p.project_id, m.spi, s.gap_points))
    assert not mismatches, f"Actual % does not follow SPI: {mismatches} (all rows: {rows})"
# --- Page: view selector and tooltips --------------------------------------------------------------
PAGE = str(Path(__file__).resolve().parents[2] / "app" / "pages" / "3_EVM_Control.py")
def test_page_opens_on_physical_progress_and_switches_to_cost():
    at = AppTest.from_file(PAGE, default_timeout=60).run()
    store, _ = db.get_store(at.session_state["session_id"])
    demo.load_demo_portfolio(store)
    at.session_state["selected_project"] = "P06"
    at.run()
    assert not at.exception
    radio = next(r for r in at.radio if r.label == "Chart view")
    assert radio.options == ["Physical progress (%)", "Cost performance (USD)"]
    assert radio.value == "physical"
    assert "Planned % = PV / BAC" in radio.help and "EV below AC" in radio.help
    caps = " ".join(c.value for c in at.caption)
    assert "Physical progress weighted by budget (EV/BAC), per PMI EVM practice" in caps
    radio.set_value("cost").run()
    assert not at.exception
    assert "Physical progress weighted" not in " ".join(c.value for c in at.caption)
