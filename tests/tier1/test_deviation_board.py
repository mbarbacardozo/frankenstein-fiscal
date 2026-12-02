"""Tasks 23.2 to 23.8: Deviation Board logic (Requirements 55 to 59, Properties 53 to 57).
Pure tests: no Streamlit, no network, no live LLM. Unit values are computed by hand."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from hypothesis import given, strategies as st

from src import alerts, config, deviation_board as dvb, diagnosis
from tests.strategies import board_inputs, package_input


# --- helpers -----------------------------------------------------------------------------------------------------
def pkg(**kw) -> dvb.PackageInput:
    """A healthy package (BAC 1000, on plan, CPI 1.0) that tests bend one value at a time."""
    base = dict(project_id="P03", code="3.2", name="Pruebas hidrostaticas", bac=1000.0, pv=500.0, ev=500.0,
                ac=500.0, cpi=1.0, spi=1.0, eac=1000.0)
    base.update(kw)
    return dvb.PackageInput(**base)


def weak_items(project="P03", unmatched=20, review=14, total=1_234_567.0):
    n = unmatched + review
    amounts = [total - 1000.0 * (n - 1)] + [1000.0] * (n - 1)
    bands = ["unmatched"] * unmatched + ["review"] * review
    return tuple(dvb.MatchItemInput(project, f"1.1.{i}", f"Partida {i}", amounts[i - 1], 0.4, bands[i - 1])
                 for i in range(1, n + 1))


def one(inputs: dvb.BoardInputs) -> dvb.Ticket:
    tickets = dvb.detect_tickets(inputs)
    assert len(tickets) == 1
    return tickets[0]


def action_of(p: dvb.PackageInput) -> str:
    inputs = dvb.BoardInputs((p,), ())
    t = one(inputs)
    return dvb.propose_action(t, dvb.build_evidence(t, inputs))


def state_of(inputs: dvb.BoardInputs, index: int = 0) -> dvb.TicketState:
    return dvb.TicketState(dvb.detect_tickets(inputs)[index])


NOW = datetime(2026, 12, 2, 15, 0, tzinfo=timezone.utc)


# --- detection: thresholds at their exact values (Req 55.1) --------------------------------------------------------
@pytest.mark.parametrize("ev,expect", [
    (451.0, None),          # gap -4.9 points: nothing
    (450.0, "watch"),       # gap -5.0: Watch
    (401.0, "watch"),       # gap -9.9
    (400.0, "critical"),    # gap -10.0: Critical
])
def test_gap_thresholds_decide_the_severity(ev, expect):
    tickets = dvb.detect_tickets(dvb.BoardInputs((pkg(ev=ev),), ()))
    assert [t.severity for t in tickets] == ([expect] if expect else [])


@pytest.mark.parametrize("cpi,expect", [(0.95, None), (0.94, "watch"), (0.85, "watch"), (0.84, "critical")])
def test_index_thresholds_decide_the_severity(cpi, expect):
    tickets = dvb.detect_tickets(dvb.BoardInputs((pkg(cpi=cpi),), ()))
    assert [t.severity for t in tickets] == ([expect] if expect else [])


def test_eac_above_115_percent_of_bac_is_critical_and_equal_is_not():
    assert dvb.detect_tickets(dvb.BoardInputs((pkg(eac=1150.0),), ())) == ()
    assert one(dvb.BoardInputs((pkg(eac=1150.01),), ())).severity == "critical"


@pytest.mark.parametrize("ev,expect", [(599.0, False), (600.0, True)])
def test_ahead_of_plan_by_10_points_makes_a_verify_ticket(ev, expect):
    tickets = dvb.detect_tickets(dvb.BoardInputs((pkg(ev=ev),), ()))
    assert [t.severity for t in tickets] == (["verify"] if expect else [])


def test_a_package_without_budget_makes_no_ticket():
    assert dvb.detect_tickets(dvb.BoardInputs((pkg(bac=0.0, cpi=0.5),), ())) == ()


def test_thresholds_come_from_the_config(monkeypatch):
    monkeypatch.setattr(config, "ALERT_WATCH_GAP_POINTS", 20.0)
    monkeypatch.setattr(config, "ALERT_CRITICAL_GAP_POINTS", 30.0)
    assert dvb.detect_tickets(dvb.BoardInputs((pkg(ev=450.0),), ())) == ()


# --- one match ticket per project (Req 55.2) -------------------------------------------------------------------------
def test_a_project_with_29_weak_items_gets_one_match_ticket_with_counts_and_total():
    items = weak_items(unmatched=20, review=9, total=7_809_514.0)
    ticket = one(dvb.BoardInputs((), items))
    assert (ticket.kind, ticket.severity, ticket.code) == ("match", "match", "")
    assert dict(ticket.metrics) == {"unmatched": 20.0, "review": 9.0, "total_usd": 7_809_514.0}


def test_high_band_and_reassigned_items_do_not_count():
    items = (dvb.MatchItemInput("P01", "1.1.1", "a", 10.0, 0.9, "high"),
             dvb.MatchItemInput("P01", "1.1.2", "b", 10.0, 0.5, "review", manual=True),
             dvb.MatchItemInput("P01", "1.1.3", "c", 25.0, 0.5, "review"))
    ticket = one(dvb.BoardInputs((), items))
    assert dict(ticket.metrics) == {"unmatched": 0.0, "review": 1.0, "total_usd": 25.0}
    assert dvb.detect_tickets(dvb.BoardInputs((), items[:2])) == ()


def test_each_project_gets_its_own_match_ticket():
    items = weak_items("P02", 1, 1) + weak_items("P01", 2, 0)
    assert [(t.ticket_id, t.project_id) for t in dvb.detect_tickets(dvb.BoardInputs((), items))] == [
        ("FF-1", "P01"), ("FF-2", "P02")]


# --- titles (Req 55.3) -----------------------------------------------------------------------------------------------
def test_package_title_format_with_cpi_0_847():
    t = one(dvb.BoardInputs((pkg(cpi=0.847, spi=1.2),), ()))
    assert (t.severity, t.deviation_key, t.deviation_value) == ("critical", "cost_overrun", 18.0)
    assert dvb.build_title(replace(t, ticket_id="FF-12"), "en") == "FF-12 · P03 / 3.2 · cost overrun 18%"
    assert dvb.build_title(replace(t, ticket_id="FF-12"), "es") == "FF-12 · P03 / 3.2 · sobrecosto 18%"


def test_match_title_has_the_item_count_and_the_compact_total():
    t = one(dvb.BoardInputs((), weak_items(unmatched=20, review=14, total=1_234_567.0)))
    assert dvb.build_title(replace(t, ticket_id="FF-15"), "en") == \
        "FF-15 · P03 · 34 cost items need match review (USD 1.2M)"
    assert dvb.build_title(replace(t, ticket_id="FF-15"), "es") == \
        "FF-15 · P03 · 34 partidas requieren revisión de match (USD 1,2 M)"


@pytest.mark.parametrize("value,text", [(950.0, "USD 950"), (12_345.0, "USD 12.3K"), (7_809_514.0, "USD 7.8M")])
def test_compact_usd(value, text):
    assert dvb.compact_usd(value, "en") == text


def test_deviation_labels_follow_the_weaker_index_or_the_gap():
    slip = one(dvb.BoardInputs((pkg(ev=380.0, cpi=1.0, spi=0.8),), ()))        # gap -12 points
    assert (slip.deviation_key, slip.deviation_value) == ("schedule_slip", 12.0)
    index = one(dvb.BoardInputs((pkg(cpi=1.0, spi=0.9, ev=500.0),), ()))        # watch by SPI, gap 0
    assert (index.deviation_key, index.deviation_value) == ("schedule_index", 0.9)
    ahead = one(dvb.BoardInputs((pkg(ev=700.0),), ()))
    assert (ahead.severity, ahead.deviation_key, ahead.deviation_value) == ("verify", "ahead", 20.0)


def test_ids_follow_severity_then_project_then_code():
    packages = (pkg(project_id="P02", code="1.1", ev=700.0),                      # verify
                pkg(project_id="P02", code="1.2", cpi=0.9),                       # watch
                pkg(project_id="P01", code="2.1", cpi=0.8),                       # critical
                pkg(project_id="P01", code="1.1", cpi=0.7))                       # critical
    items = weak_items("P01", 1, 0)
    tickets = dvb.detect_tickets(dvb.BoardInputs(packages, items))
    assert [(t.ticket_id, t.project_id, t.code, t.severity) for t in tickets] == [
        ("FF-1", "P01", "1.1", "critical"), ("FF-2", "P01", "2.1", "critical"), ("FF-3", "P02", "1.2", "watch"),
        ("FF-4", "P02", "1.1", "verify"), ("FF-5", "P01", "", "match")]


# --- Proposed_Action: one case per rule (Req 57.3) ---------------------------------------------------------------------
def test_critical_with_eac_reason_gives_additional_budget():
    assert action_of(pkg(cpi=0.8, eac=1300.0)) == "cr_additional_budget"


def test_critical_with_only_the_gap_gives_rebaseline():
    assert action_of(pkg(ev=400.0, cpi=1.0, spi=0.9)) == "cr_rebaseline"


def test_critical_driven_by_spi_gives_rebaseline():
    assert action_of(pkg(cpi=1.0, spi=0.8)) == "cr_rebaseline"


def test_watch_gives_a_recovery_plan():
    assert action_of(pkg(cpi=0.9)) == "recovery_plan"


def test_only_ahead_of_plan_gives_verify_progress():
    assert action_of(pkg(ev=700.0, spi=1.4)) == "verify_progress"


def test_ahead_flag_with_a_critical_alert_keeps_the_critical_action():
    p = pkg(ev=700.0, cpi=0.8, eac=1300.0)
    inputs = dvb.BoardInputs((p,), ())
    t = one(inputs)
    ev = dvb.build_evidence(t, inputs)
    assert ev.ahead is True and ev.level == alerts.CRITICAL
    assert dvb.propose_action(t, ev) == "cr_additional_budget"


@pytest.mark.parametrize("kw", [dict(cpi=0.70, eac=1500.0), dict(cpi=0.9), dict(ev=400.0), dict(ev=700.0)])
def test_a_photo_discrepancy_forces_verify_progress_whatever_the_indices(kw):
    p = pkg(photo=dvb.PhotoInput(80.0, 0.0, True, "cache"), **kw)
    assert action_of(p) == "verify_progress"
    assert action_of(replace(p, photo=dvb.PhotoInput(80.0, 70.0, False, "cache"))) != "verify_progress" or \
        kw == dict(ev=700.0)


def test_the_flagged_photo_shows_reported_and_ai_estimated_progress_in_the_evidence():
    p = pkg(cpi=0.8, photo=dvb.PhotoInput(80.0, 0.0, True, "cache"))
    inputs = dvb.BoardInputs((p,), ())
    ev = dvb.build_evidence(one(inputs), inputs)
    assert (ev.photo.reported, ev.photo.visible, ev.photo.flagged) == (80.0, 0.0, True)


def test_a_weak_match_gives_fix_match_and_monitor_once_nothing_is_weak():
    items = weak_items("P03", 3, 2)
    t = one(dvb.BoardInputs((), items))
    assert dvb.propose_action(t, dvb.build_evidence(t, dvb.BoardInputs((), items))) == "fix_match"
    fixed = tuple(replace(i, manual=True) for i in items)
    assert dvb.propose_action(t, dvb.build_evidence(t, dvb.BoardInputs((), fixed))) == "monitor"


def test_a_package_that_recovered_gives_monitor():
    t = one(dvb.BoardInputs((pkg(cpi=0.8),), ()))
    healthy = dvb.BoardInputs((pkg(),), ())
    assert dvb.propose_action(t, dvb.build_evidence(t, healthy)) == "monitor"


# --- template text and numbers (Req 58) ------------------------------------------------------------------------------
@pytest.mark.parametrize("lang", ["en", "es"])
def test_the_template_text_only_quotes_evidence_numbers(lang):
    p = pkg(cpi=0.8, eac=1300.0, photo=dvb.PhotoInput(80.0, 0.0, True, "cache"),
            approved_total=50_000.0, approved_count=1)
    inputs = dvb.BoardInputs((p,), weak_items("P03", 2, 1))
    for t in dvb.detect_tickets(inputs):
        ev = dvb.build_evidence(t, inputs)
        action = dvb.propose_action(t, ev)
        text = dvb.template_text(t, ev, action, lang)
        assert diagnosis.validate_numbers(text, dvb.number_context(t, ev)), text
    assert "80%" in dvb.template_text(dvb.detect_tickets(inputs)[0], dvb.build_evidence(
        dvb.detect_tickets(inputs)[0], inputs), "verify_progress", "en")


# --- workflow (Req 56, 57.4, 59) ---------------------------------------------------------------------------------------
INPUTS = dvb.BoardInputs((pkg(cpi=0.8, eac=1300.0),), ())


def fresh() -> dvb.TicketState:
    return state_of(INPUTS)


def test_the_agent_path_detected_to_ready():
    s = dvb.apply_event(fresh(), "start", actor="agent")
    assert s.status == "in_analysis"
    s = dvb.analyse(s, INPUTS, "en")
    s = dvb.apply_event(s, "finish", actor="agent")
    assert s.status == "ready" and s.analysis.action == "cr_additional_budget"


@pytest.mark.parametrize("status,event,target", [(s, e, t) for (s, e), t in dvb.VALID_TRANSITIONS.items()])
def test_every_row_of_the_transition_table(status, event, target):
    analysed = dvb.analyse(fresh(), INPUTS, "en")
    human = event in dvb.HUMAN_MOVES or event.startswith("assign") or event in ("approve", "reject", "reopen")
    state = replace(analysed, status=status, assignee="human" if event in dvb.HUMAN_MOVES else
                    ("human" if event == "assign_agent" else "agent"))
    out = dvb.apply_event(state, event, actor="human" if human else "agent", inputs=INPUTS)
    assert out.status == target


@pytest.mark.parametrize("status,event", [(s, e) for s in dvb.STATUSES for e in dvb.EVENTS
                                          if (s, e) not in dvb.VALID_TRANSITIONS])
def test_every_missing_row_is_refused(status, event):
    state = replace(dvb.analyse(fresh(), INPUTS, "en"), status=status)
    for actor in ("agent", "human"):
        with pytest.raises(dvb.InvalidTransition):
            dvb.apply_event(state, event, actor=actor, inputs=INPUTS)


def test_the_agent_cannot_act_on_a_human_ticket_and_a_person_cannot_move_an_agent_ticket():
    human = dvb.apply_event(fresh(), "assign_human", actor="human")
    for event in ("start", "finish"):
        with pytest.raises(dvb.InvalidTransition):
            dvb.apply_event(human, event, actor="agent")
    with pytest.raises(dvb.InvalidTransition):
        dvb.apply_event(fresh(), "forward", actor="human")


def test_finish_without_an_analysis_is_refused():
    s = dvb.apply_event(fresh(), "start", actor="agent")
    with pytest.raises(dvb.InvalidTransition):
        dvb.apply_event(s, "finish", actor="agent")


def test_a_human_moves_a_ticket_to_ready_and_gets_the_template_analysis():
    s = dvb.apply_event(fresh(), "assign_human", actor="human")
    s = dvb.apply_event(s, "forward", actor="human", inputs=INPUTS)
    assert s.status == "in_analysis" and s.analysis is None
    s = dvb.apply_event(s, "forward", actor="human", inputs=INPUTS, lang="es")
    assert s.status == "ready"
    assert s.analysis.text_source == "template" and s.analysis.action == "cr_additional_budget"
    with pytest.raises(dvb.InvalidTransition):                       # no evidence available: refused
        dvb.apply_event(replace(s, status="in_analysis", analysis=None), "forward", actor="human")


def test_approve_records_decider_zone_comment_and_action():
    ready = dvb.apply_event(dvb.analyse(dvb.apply_event(fresh(), "start", actor="agent"), INPUTS, "en"),
                            "finish", actor="agent")
    new, rec = dvb.decide(ready, "approved", decider="Frankenstein Fiscal", at=NOW, comment="  ok  ")
    assert new.status == "approved"
    assert (rec.ticket_id, rec.decision, rec.decider, rec.comment) == ("FF-1", "approved", "Frankenstein Fiscal", "ok")
    assert rec.at.utcoffset() == timedelta(hours=-4) and rec.at.hour == 11          # America/La_Paz
    assert rec.action == "cr_additional_budget" and rec.text_source == "template"
    with pytest.raises(dvb.InvalidTransition):                                       # approved is final
        dvb.decide(new, "rejected", decider="x", at=NOW)


def test_reject_then_send_back_keeps_the_first_decision_in_the_log():
    ready = dvb.apply_event(dvb.analyse(dvb.apply_event(fresh(), "start", actor="agent"), INPUTS, "en"),
                            "finish", actor="agent")
    log = []
    s, rec = dvb.decide(ready, "rejected", decider="Ana", at=NOW, comment="no budget")
    log.append(rec)
    s = dvb.apply_event(s, "reopen", actor="human")
    assert s.status == "detected" and s.analysis is None
    assert log[0].decision == "rejected" and log[0].comment == "no budget"


def test_counts_per_column_and_resolved():
    ready = dvb.apply_event(dvb.analyse(dvb.apply_event(fresh(), "start", actor="agent"), INPUTS, "en"),
                            "finish", actor="agent")
    approved, _ = dvb.decide(ready, "approved", decider="x", at=NOW)
    out = dvb.counts([fresh(), ready, approved])
    assert (out["detected"], out["ready"], out["approved"], out["resolved"]) == (1, 1, 1, 1)


# --- explanation source: cache, live, template (Req 58.1, 58.2) ----------------------------------------------------------
def _entry(t, ev, proposed, text="Cached explanation.", **over):
    base = {"text": text, "action": proposed, "fingerprint": dvb.fingerprint(t, ev, proposed),
            "provider": "gemini", "model_id": "model-x"}
    base.update(over)
    return base


def _setup():
    state = fresh()
    ev = dvb.build_evidence(state.ticket, INPUTS)
    return state, ev, dvb.propose_action(state.ticket, ev)


def test_a_valid_cache_entry_is_used_and_labelled_cache():
    state, ev, action = _setup()
    cache = {dvb.cache_key(state.ticket): {"en": _entry(state.ticket, ev, action)}}
    out = dvb.analyse(state, INPUTS, "en", cache=cache)
    assert out.analysis.text == "Cached explanation." and out.analysis.text_source == "cache:gemini/model-x"


@pytest.mark.parametrize("over", [{"fingerprint": "stale"}, {"action": "monitor"}, {"provider": ""},
                                  {"text": "Cost is USD 999,999,999."}, {"text": ""}])
def test_a_stale_or_invalid_cache_entry_is_ignored(over):
    state, ev, action = _setup()
    cache = {dvb.cache_key(state.ticket): {"en": _entry(state.ticket, ev, action, **over)}}
    out = dvb.analyse(state, INPUTS, "en", cache=cache)
    assert out.analysis.text_source == "template"


def test_a_cache_entry_in_the_other_language_is_not_used():
    state, ev, action = _setup()
    cache = {dvb.cache_key(state.ticket): {"es": _entry(state.ticket, ev, action)}}
    assert dvb.analyse(state, INPUTS, "en", cache=cache).analysis.text_source == "template"


def test_the_live_text_is_used_when_the_numbers_pass():
    state, ev, action = _setup()
    live = lambda prompt: dvb.LlmText("CPI 0.80 and EAC USD 1,300 need a change request.", "gemini", "m")   # noqa: E731
    out = dvb.analyse(state, INPUTS, "en", llm_text=live)
    assert out.analysis.text_source == "ai:gemini/m" and "CPI 0.80" in out.analysis.text


def test_force_live_skips_the_cache():
    state, ev, action = _setup()
    cache = {dvb.cache_key(state.ticket): {"en": _entry(state.ticket, ev, action)}}
    live = lambda prompt: dvb.LlmText("Live text with CPI 0.80.", "gemini", "m")                             # noqa: E731
    assert dvb.analyse(state, INPUTS, "en", cache=cache, llm_text=live, force_live=True
                       ).analysis.text_source == "ai:gemini/m"
    assert dvb.analyse(state, INPUTS, "en", cache=cache, llm_text=live).analysis.text_source.startswith("cache:")


def _boom(prompt):
    raise RuntimeError("provider down")


@pytest.mark.parametrize("callable_", [
    lambda p: dvb.LlmText("EAC USD 5,000,000 is the new forecast.", "g", "m"),     # a number that is not in the evidence
    lambda p: dvb.LlmText("   ", "g", "m"),
    _boom])
def test_a_bad_live_reply_falls_back_to_the_template(callable_):
    state, _, _ = _setup()
    assert dvb.analyse(state, INPUTS, "en", llm_text=callable_).analysis.text_source == "template"


def test_the_prompt_has_no_profile_name_and_only_the_evidence():
    state, ev, action = _setup()
    prompt = dvb.explanation_prompt(state.ticket, ev, action, "en")
    assert "Tester" not in prompt and "USD 1,300" in prompt and "CPI 0.80" in prompt


# --- Properties --------------------------------------------------------------------------------------------------------
# Feature: frankenstein-fiscal-platform, Property 53: One ticket per alert and one match ticket per project
@given(board_inputs())
def test_property_53_one_ticket_per_alert_and_one_match_ticket_per_project(inputs):
    tickets = dvb.detect_tickets(inputs)
    packages = {(t.project_id, t.code): t for t in tickets if t.kind == "package"}
    matches = [t for t in tickets if t.kind == "match"]
    expected = set()
    for p in inputs.packages:
        gap = alerts.gap_points(p.ev, p.pv, p.bac)
        a = alerts.classify_alert(gap, p.cpi, p.spi, p.eac, p.bac)
        if a.level in (alerts.WATCH, alerts.CRITICAL) or a.verify_progress:
            expected.add((p.project_id, p.code))
    assert set(packages) == expected
    assert len([t for t in tickets if t.kind == "package"]) == len(expected)          # exactly one each
    weak = {}
    for i in inputs.items:
        if i.band in ("review", "unmatched") and not i.manual:
            weak.setdefault(i.project_id, []).append(i)
    assert sorted(t.project_id for t in matches) == sorted(weak)                      # one per project, none else
    for t in matches:
        items = weak[t.project_id]
        m = dict(t.metrics)
        assert m["unmatched"] + m["review"] == len(items)
        assert m["total_usd"] == pytest.approx(sum(i.amount for i in items))


# Feature: frankenstein-fiscal-platform, Property 54: Ticket ids are unique, ordered and stable
@given(board_inputs(), st.randoms(use_true_random=False))
def test_property_54_ids_are_unique_ordered_and_stable(inputs, rnd):
    tickets = dvb.detect_tickets(inputs)
    assert [t.ticket_id for t in tickets] == [f"FF-{n}" for n in range(1, len(tickets) + 1)]
    keys = [(dvb.SEVERITIES.index(t.severity), t.project_id, t.code) for t in tickets]
    assert keys == sorted(keys)
    assert tickets == dvb.detect_tickets(inputs)
    packages, items = list(inputs.packages), list(inputs.items)
    rnd.shuffle(packages)
    rnd.shuffle(items)
    assert dvb.detect_tickets(dvb.BoardInputs(tuple(packages), tuple(items))) == tickets


# Feature: frankenstein-fiscal-platform, Property 55: Only valid transitions
EVENTS_AND_ACTORS = st.tuples(st.sampled_from(dvb.EVENTS), st.sampled_from(["agent", "human"]))


@given(st.sampled_from(dvb.STATUSES), st.sampled_from(["agent", "human"]), st.booleans(),
       st.lists(EVENTS_AND_ACTORS, max_size=12))
def test_property_55_only_valid_transitions(status, assignee, analysed, steps):
    base = fresh()
    state = replace(dvb.analyse(base, INPUTS, "en") if analysed else base, status=status, assignee=assignee)
    for event, actor in steps:
        try:
            new = dvb.apply_event(state, event, actor=actor, inputs=INPUTS)
        except dvb.InvalidTransition:
            continue                                                    # refused: the old state stays as it is
        assert dvb.VALID_TRANSITIONS[(state.status, event)] == new.status
        if event in dvb.AGENT_EVENTS:
            assert actor == "agent" and state.assignee == "agent"
        if event in dvb.HUMAN_MOVES:
            assert actor == "human" and state.assignee == "human"
        if event in ("approve", "reject"):
            assert state.status == "ready"
        if state.status == "approved":
            raise AssertionError("an approved ticket must not move")
        if state.status == "rejected":
            assert new.status in ("detected", "rejected")
        state = new
    for decision in ("approved", "rejected"):
        try:
            new, _ = dvb.decide(state, decision, decider="x", at=NOW)
            assert state.status == "ready" and new.status == decision
        except dvb.InvalidTransition:
            assert state.status != "ready"


# Feature: frankenstein-fiscal-platform, Property 56: Proposed_Action is deterministic, total and photo-first
@given(package_input())
def test_property_56_the_action_is_deterministic_total_and_photo_first(p):
    inputs = dvb.BoardInputs((p,), ())
    tickets = dvb.detect_tickets(inputs)
    for t in tickets:
        ev = dvb.build_evidence(t, inputs)
        action = dvb.propose_action(t, ev)
        assert action in dvb.ACTIONS and action == dvb.propose_action(t, dvb.build_evidence(t, inputs))
        if p.photo is not None and p.photo.flagged:
            assert action == "verify_progress"
        elif ev.level == alerts.CRITICAL:
            assert action in ("cr_rebaseline", "cr_additional_budget")
        elif ev.level == alerts.WATCH:
            assert action == "recovery_plan"
        elif ev.level == alerts.VERIFY:
            assert action == "verify_progress"
        state = dvb.TicketState(t)
        for lang in ("en", "es"):
            for assignee in ("agent", "human"):
                got = dvb.analyse(replace(state, assignee=assignee), inputs, lang)
                assert got.analysis.action == action


@given(board_inputs(max_packages=0, max_items=10))
def test_property_56_a_weak_match_ticket_gives_fix_match(inputs):
    for t in dvb.detect_tickets(inputs):
        assert dvb.propose_action(t, dvb.build_evidence(t, inputs)) == "fix_match"


# Feature: frankenstein-fiscal-platform, Property 57: Explanation text never changes a number
REPLIES = st.one_of(
    st.just("Quotes CPI 0.80 and EAC USD 1,300."), st.just("Invents USD 7,777 and 33%."), st.just(""),
    st.text(max_size=60), st.integers(0, 10**7).map(lambda n: f"The amount is USD {n:,}."), st.just("EXC"))
CACHE_MODES = st.sampled_from(["none", "valid", "stale", "wrong_action", "bad_text"])


@given(REPLIES, CACHE_MODES, st.sampled_from(["en", "es"]), st.booleans())
def test_property_57_the_text_never_changes_a_number(reply, mode, lang, with_llm):
    state, ev, action = _setup()
    cache = None
    if mode != "none":
        over = {"valid": {}, "stale": {"fingerprint": "x"}, "wrong_action": {"action": "monitor"},
                "bad_text": {"text": "Costs USD 123,456,789."}}[mode]
        cache = {dvb.cache_key(state.ticket): {lang: _entry(state.ticket, ev, action, **over)}}

    def live(prompt):
        if reply == "EXC":
            raise RuntimeError("down")
        return dvb.LlmText(reply, "gemini", "m")

    baseline = dvb.analyse(state, INPUTS, lang)
    got = dvb.analyse(state, INPUTS, lang, cache=cache, llm_text=live if with_llm else None)
    assert got.ticket == baseline.ticket == state.ticket                              # facts untouched
    assert got.analysis.evidence == baseline.analysis.evidence                        # evidence untouched
    assert got.analysis.action == baseline.analysis.action == action                  # action untouched
    ctx = dvb.number_context(state.ticket, ev)
    source = got.analysis.text_source
    if source.startswith("cache:"):
        assert mode == "valid" and got.analysis.text == "Cached explanation."
    elif source.startswith("ai:"):
        assert with_llm and diagnosis.validate_numbers(got.analysis.text, ctx) and got.analysis.text.strip()
    else:
        assert source == "template" and got.analysis.text == dvb.template_text(state.ticket, ev, action, lang)
