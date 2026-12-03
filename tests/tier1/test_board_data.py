"""Task 23.10: Data_Store glue of the Deviation Board and the demo tickets (Requirements 55.2, 55.4, 57.5, 57.6, 60.1)."""
import pytest

from src import board_data, db, demo, deviation_board as dvb, matching, match_view


@pytest.fixture()
def store():
    s = db.get_store("board-data")[0]
    assert demo.load_demo_portfolio(s).ok
    yield s
    db.close_store("board-data")


@pytest.fixture(scope="module")
def demo_board():
    s = db.get_store("board-data-module")[0]
    assert demo.load_demo_portfolio(s).ok
    inputs, tickets = board_data.build_board(s)
    yield s, inputs, tickets
    db.close_store("board-data-module")


def test_the_demo_gives_54_package_tickets_and_10_match_tickets(demo_board):
    _, _, tickets = demo_board
    assert sum(t.kind == "package" for t in tickets) == 54
    assert sum(t.kind == "match" for t in tickets) == 10                # one per project, not 289
    assert len(tickets) == 64
    assert [t.ticket_id for t in tickets] == [f"FF-{n}" for n in range(1, 65)]


def test_the_demo_gives_the_same_tickets_and_ids_on_every_load(demo_board):
    _, _, first = demo_board
    other = db.get_store("board-data-second")[0]
    try:
        demo.load_demo_portfolio(other)
        demo.load_demo_portfolio(other)                                # loading twice changes nothing
        _, second = board_data.build_board(other)
    finally:
        db.close_store("board-data-second")
    assert second == first


def test_the_match_tickets_hold_the_193_unmatched_and_96_review_items(demo_board):
    _, _, tickets = demo_board
    matches = [t for t in tickets if t.kind == "match"]
    assert sum(t.metric("unmatched") for t in matches) == 193
    assert sum(t.metric("review") for t in matches) == 96
    assert all(t.metric("total_usd") > 0 for t in matches)


def test_p03_package_3_2_proposes_verify_progress_because_of_the_photo(demo_board):
    _, inputs, tickets = demo_board
    ticket = next(t for t in tickets if (t.project_id, t.code) == ("P03", "3.2"))
    ev = dvb.build_evidence(ticket, inputs)
    assert ev.photo is not None and ev.photo.flagged
    assert (ev.photo.reported, ev.photo.visible) == (80.0, 0.0)           # reported 80% vs AI-estimated 0%
    assert dvb.propose_action(ticket, ev) == "verify_progress"
    assert ticket.severity == "critical"                                  # CPI and the alert would say change request


def test_every_demo_ticket_gets_an_action_from_the_fixed_list(demo_board):
    _, inputs, tickets = demo_board
    actions = {dvb.propose_action(t, dvb.build_evidence(t, inputs)) for t in tickets}
    assert actions <= set(dvb.ACTIONS)
    assert {"fix_match", "verify_progress", "recovery_plan"} <= actions


def test_the_inputs_hold_change_orders_and_match_confidence(demo_board):
    _, inputs, _ = demo_board
    assert any(p.approved_count or p.pending_count for p in inputs.packages)
    assert any(p.items_assigned for p in inputs.packages)
    assert len(inputs.items) >= 289 and any(i.band == "high" for i in inputs.items)


def test_load_count_changes_on_loads_and_not_on_progress_or_reassignments(store):
    first = board_data.portfolio_load_id(store)
    assert first >= 1
    project = db.list_projects(store)[0]
    wp = db.get_work_packages(store, project.id)[0]
    db.set_package_percent(store, wp.id, 50.0)                             # a progress report does not reset the board
    row = match_view.review_rows(match_view.match_rows(store, project.project_id))[0]
    matching.reassign_match(store, row.cost_item_id, wp.wbs_code)          # nor does a manual reassignment
    assert board_data.portfolio_load_id(store) == first
    demo.load_demo_portfolio(store)
    assert board_data.portfolio_load_id(store) == first + 1
    db.upsert_work_packages(store, project.id, [])
    assert board_data.portfolio_load_id(store) == first + 2


def test_a_reassigned_item_leaves_the_match_ticket_count(store):
    project = db.list_projects(store)[0]
    before = dvb.detect_tickets(board_data.build_inputs(store))
    match_t = next(t for t in before if t.kind == "match" and t.project_id == project.project_id)
    wp = db.get_work_packages(store, project.id)[0]
    row = match_view.review_rows(match_view.match_rows(store, project.project_id))[0]
    matching.reassign_match(store, row.cost_item_id, wp.wbs_code)
    after = dvb.detect_tickets(board_data.build_inputs(store))
    new_t = next(t for t in after if t.kind == "match" and t.project_id == project.project_id)
    assert new_t.metric("unmatched") + new_t.metric("review") == \
        match_t.metric("unmatched") + match_t.metric("review") - 1
