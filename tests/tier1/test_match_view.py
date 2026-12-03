"""Tasks 6.4, 6.10, 6.11: match view helpers and the Semantic match page."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src import db, demo, match_view, matching
from tests.helpers import wide_tables

PAGE = str(Path(__file__).resolve().parents[2] / "app" / "pages" / "2_Semantic_Match.py")


@pytest.fixture(autouse=True)
def clean_registry():
    for sid in list(db._registry):
        db.close_store(sid)
    yield
    for sid in list(db._registry):
        db.close_store(sid)


@pytest.fixture
def demo_store():
    store, _ = db.get_store("mv")
    demo.load_demo_portfolio(store)
    return store


def test_rows_cover_every_cost_item_with_candidates(demo_store):
    rows = match_view.match_rows(demo_store)
    items = sum(len(db.get_cost_items(demo_store, p.id)) for p in db.list_projects(demo_store))
    assert len(rows) == items
    assert all(1 <= len(r.candidates) <= 3 for r in rows)
    assert all(r.candidates[0][2] >= r.candidates[-1][2] for r in rows)


def test_filters_and_unmatched_list(demo_store):
    rows = match_view.match_rows(demo_store)
    only = match_view.filter_rows(rows, ["review"], "P01")
    assert only and all(r.band == "review" and r.project_id == "P01" for r in only)
    assert len(match_view.filter_rows(rows, [], None)) == len(rows)
    un = match_view.unmatched_rows(rows)
    assert un and all(r.band == "unmatched" and not r.manual for r in un)


def test_options_candidates_first_then_same_project_only(demo_store):
    p = next(p for p in db.list_projects(demo_store) if p.project_id == "P01")
    row = next(r for r in match_view.match_rows(demo_store, "P01"))
    opts = match_view.reassign_options(demo_store, row.cost_item_id)
    codes = [c for c, _ in opts]
    assert codes[:len(row.candidates)] == [c[0] for c in row.candidates]
    assert set(codes) == {w.wbs_code for w in db.get_work_packages(demo_store, p.id)}
    assert len(codes) == len(set(codes))
    assert match_view.reassign_options(demo_store, 10**9) == []


def test_reassigned_item_leaves_unmatched_list_and_is_manual(demo_store):
    un = match_view.unmatched_rows(match_view.match_rows(demo_store))[0]
    code = match_view.reassign_options(demo_store, un.cost_item_id)[0][0]
    matching.reassign_match(demo_store, un.cost_item_id, code)
    rows = match_view.match_rows(demo_store, un.project_id)
    after = next(r for r in rows if r.cost_item_id == un.cost_item_id)
    assert after.manual and after.wbs_code == code
    assert un.cost_item_id not in {r.cost_item_id for r in match_view.unmatched_rows(rows)}
    assert un.cost_item_id not in {r.cost_item_id for r in match_view.review_rows(rows)}


def test_retry_matching_demo_keeps_manual(demo_store):
    un = match_view.unmatched_rows(match_view.match_rows(demo_store))[0]
    code = match_view.reassign_options(demo_store, un.cost_item_id)[0][0]
    matching.reassign_match(demo_store, un.cost_item_id, code)
    out = match_view.retry_matching(demo_store, un.project_id)
    assert not out.pending
    after = next(r for r in match_view.match_rows(demo_store, un.project_id)
                 if r.cost_item_id == un.cost_item_id)
    assert after.manual and after.wbs_code == code


def test_accuracy_panel_only_in_demo_mode(demo_store):
    panel = match_view.accuracy_panel(demo_store)
    acc = demo.demo_accuracy()
    assert panel.top1 == acc["top1"] and panel.top3 == acc["top3"]
    assert panel.target == 0.85 and panel.meets_target == acc["meets_target"]
    empty, _ = db.get_store("no-demo")
    assert match_view.accuracy_panel(empty) is None


def test_accuracy_panel_carries_name_only_pair(demo_store):
    panel = match_view.accuracy_panel(demo_store)
    acc = demo.demo_accuracy()
    assert panel.name_only_top1 == acc["name_only_top1"]
    assert panel.name_only_top3 == acc["name_only_top3"]
    assert panel.name_only_meets_target == acc["name_only_meets_target"]


def test_accuracy_panel_shown_even_when_target_not_met(demo_store, monkeypatch):
    low = {"n": 10, "top1": 0.3, "top3": 0.5, "target": 0.85, "meets_target": False,
           "name_only_top1": 0.2, "name_only_top3": 0.4, "name_only_meets_target": False}
    monkeypatch.setattr(demo, "demo_accuracy", lambda: low)
    panel = match_view.accuracy_panel(demo_store)
    assert panel is not None and not panel.meets_target and panel.top3 == 0.5


# --- page ------------------------------------------------------------------

def _page_with_demo():
    at = AppTest.from_file(PAGE, default_timeout=60).run()
    store, _ = db.get_store(at.session_state["session_id"])
    demo.load_demo_portfolio(store)
    return at.run()


def test_page_empty_state():
    at = AppTest.from_file(PAGE, default_timeout=30).run()
    assert not at.exception
    assert any("No matches yet" in i.value for i in at.info)


def test_page_shows_accuracy_panel_and_no_top3_column():
    at = _page_with_demo()
    assert not at.exception
    acc = demo.demo_accuracy()
    # Both columns use the same short labels; the order is: scope description (Top-1, Top-3), name only (Top-1, Top-3).
    shown = [(m.label, m.value) for m in at.metric if m.label in ("Top-1 accuracy", "Top-3 accuracy")][:4]
    assert shown == [("Top-1 accuracy", f"{acc['top1']:.1%}"), ("Top-3 accuracy", f"{acc['top3']:.1%}"),
                     ("Top-1 accuracy", f"{acc['name_only_top1']:.1%}"),
                     ("Top-3 accuracy", f"{acc['name_only_top3']:.1%}")]
    captions = " ".join(c.value for c in at.caption)
    assert "Name plus scope description" in " ".join(m.value for m in at.markdown)
    assert "Name only" in " ".join(m.value for m in at.markdown)
    assert "85%" in captions
    # The main pair keeps its pass or fail wording; the name-only pair is a baseline for comparison.
    assert (acc["top3"] < 0.85) == ("Top-3 is below the 85% target." in captions)
    assert captions.count("Top-3 meets the 85% target.") + captions.count("Top-3 is below the 85% target.") == 1
    assert "Baseline (comparison)." in captions and "NOT met" not in captions
    first = wide_tables(at)[0][0]
    assert "Top-3 candidates" not in first and first["Candidates"] == "View candidates"


def test_baseline_label_is_translated():
    at = AppTest.from_file(PAGE, default_timeout=60)
    at.session_state["lang"] = "es"
    at.run()
    store, _ = db.get_store(at.session_state["session_id"])
    demo.load_demo_portfolio(store)
    at.run()
    captions = " ".join(c.value for c in at.caption)
    assert "Línea base (comparación)." in captions and "Baseline" not in captions


def test_page_shows_top3_column_for_reassign_order():
    at = _page_with_demo()
    store, _ = db.get_store(at.session_state["session_id"])
    item_id = at.selectbox(key="reassign_item").value
    row = next(r for r in match_view.match_rows(store) if r.cost_item_id == item_id)
    first = at.selectbox(key="reassign_wbs").options[0].split()[0]
    assert first == row.candidates[0][0]


def test_page_shows_table_filters_and_reassign_control():
    at = _page_with_demo()
    assert not at.exception
    assert len(wide_tables(at)) >= 1
    assert [s.label for s in at.selectbox if s.key == "match_project"]
    assert at.multiselect(key="match_bands").value == ["high", "review", "unmatched"]
    assert at.selectbox(key="match_project").value == "P01"            # opens on the first project
    at.selectbox(key="match_project").select("P01").run()
    assert not at.exception
    store, _ = db.get_store(at.session_state["session_id"])
    p = next(p for p in db.list_projects(store) if p.project_id == "P01")
    packages = {w.wbs_code for w in db.get_work_packages(store, p.id)}
    # Reassign options only list packages of the selected project.
    assert {o.split()[0] for o in at.selectbox(key="reassign_wbs").options} == packages
    item_id = at.selectbox(key="reassign_item").value
    at.button(key="reassign_confirm").click().run()
    assert not at.exception
    after = next(m for m in db.get_matches(store, p.id) if m.cost_item_id == item_id)
    assert after.manual
