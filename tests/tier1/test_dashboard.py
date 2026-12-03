"""Task 7.2: portfolio read model and the dashboard page.

Requirements: 10.1-10.8, 18.4
"""
from pathlib import Path

import pytest
from tests.helpers import home_app

from src import db, demo, matching, match_view, portfolio

HOME = str(Path(__file__).resolve().parents[2] / "app" / "Home.py")


@pytest.fixture(autouse=True)
def clean_registry():
    for sid in list(db._registry):
        db.close_store(sid)
    yield
    for sid in list(db._registry):
        db.close_store(sid)


def _home_with_demo():
    at = home_app(60).run()
    store, _ = db.get_store(at.session_state["session_id"])
    demo.load_demo_portfolio(store)
    return at.run(), store


def test_portfolio_rows_for_demo_portfolio():
    store, _ = db.get_store("pf")
    demo.load_demo_portfolio(store)
    rows = portfolio.portfolio_rows(store)
    assert len(rows) == 10
    counts = portfolio.state_counts(rows)
    assert counts["flatline"] >= 2 and counts["zombie"] >= 3 and counts["alive"] >= 1
    assert next(r for r in rows if r.project_id == "P03").state == "flatline"
    assert all(r.bac > 0 and r.eac is not None for r in rows)


def test_metrics_follow_stored_matches_on_every_read():
    """Metrics are read fresh; PV follows package budgets and baseline dates, so a reassignment leaves it unchanged."""
    store, _ = db.get_store("pf2")
    demo.load_demo_portfolio(store)
    p = next(p for p in db.list_projects(store) if p.project_id == "P01")
    before = portfolio.metrics_for_project(store, p)
    row = max(match_view.match_rows(store, "P01"), key=lambda r: 0 if r.manual else 1)
    other = [c for c, _ in match_view.reassign_options(store, row.cost_item_id)
             if c != row.wbs_code][-1]
    matching.reassign_match(store, row.cost_item_id, other)
    after = portfolio.metrics_for_project(store, p)
    assert after.pv == before.pv
    assert [p.pv for p in after.packages] == [p.pv for p in before.packages]


def test_empty_state_with_link_to_upload():
    at = home_app(30).run()
    assert not at.exception
    assert any("crypt is empty" in i.value for i in at.info)
    # The page runs alone here, so Streamlit cannot resolve the link and the page falls back to the plain label.
    assert at.get("page_link") or any("Go to Project Upload" in c.value for c in at.caption)


def test_dashboard_kpis_and_severity_ordered_table():
    at, store = _home_with_demo()
    assert not at.exception
    html = " ".join(m.value for m in at.markdown)
    for label in ("Alive", "Zombie", "Flatline"):
        assert label in html
    assert any("Status date:" in m.value and "2026-11-30" in m.value for m in at.markdown)
    df = at.dataframe[0].value
    assert list(df.columns) == ["Project", "Name", "Type", "State", "Alert", "CPI", "SPI", "EAC", "BAC"]
    assert len(df) == 10
    states = [s.split(" ", 1)[1] for s in df["State"]]
    order = {"Flatline": 0, "Zombie": 1, "Alive": 2, "Undetermined": 3}
    assert [order[s] for s in states] == sorted(order[s] for s in states)
    assert df["EAC"].str.startswith("USD").all() and df["BAC"].str.startswith("USD").all()
    flat = df[df["State"].str.contains("Flatline")]
    assert "P03" in set(flat["Project"])
    worst = [min(float(c), float(s)) for c, s in zip(flat["CPI"], flat["SPI"])]
    assert worst == sorted(worst)  # lowest min(CPI, SPI) first inside a state


def test_dashboard_recomputes_on_each_render():
    at, store = _home_with_demo()
    first = at.dataframe[0].value.copy()
    p = next(p for p in db.list_projects(store) if p.project_id == "P01")
    db.upsert_work_packages(store, p.id, [{
        "wbs_code": w.wbs_code, "wbs_name": w.wbs_name, "budget": w.budget * 2,
        "planned_start": w.planned_start, "planned_finish": w.planned_finish,
        "percent_complete": w.percent_complete} for w in db.get_work_packages(store, p.id)])
    second = at.run().dataframe[0].value
    assert second.loc[second["Project"] == "P01", "BAC"].iloc[0] != \
        first.loc[first["Project"] == "P01", "BAC"].iloc[0]
