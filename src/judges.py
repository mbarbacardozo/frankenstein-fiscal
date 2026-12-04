"""For Judges: the two-minute guided path (pure, no Streamlit).
MODULE: judges
PURPOSE: The five steps of the guided path, the project they follow, the ticket and package to open (read from the
         computed data, never typed by hand) and the facts of the "What to look for" list. The measured accuracy
         comes from the shipped accuracy file and is reported as it is.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, MutableMapping, Mapping, Optional
from src import board_data, db, demo, deviation_board as dvb, ux
TARGET_PROJECT = "P03"            # the demo project with a Critical alert and a flagged photo
TESTS_CLAIM = "1,000+"            # checked against the collected tests by tests/tier1/test_judges.py
BOARD_FOCUS_KEY = "board_focus_ticket"          # read once by the Deviation Board page
INSPECTION_FOCUS_KEY = "vi_focus_package"       # read once by the Visual Inspection page
@dataclass(frozen=True)
class Step:
    index: int            # 1-based
    key: str              # i18n suffix: judges.step_<key>_title / _text / _btn
    page_key: str         # page the button opens ("" for the step that only loads the demo)
STEPS: tuple[Step, ...] = (
    Step(1, "load", ""),
    Step(2, "evm", "evm_control"),
    Step(3, "photo", "visual_inspection"),
    Step(4, "ticket", "deviation_board"),
    Step(5, "stitches", "stitches"),
)
LOOK_FOR: tuple[str, ...] = ("numbers", "ai_text", "accuracy", "tests", "spec")      # i18n suffix judges.look_<key>
def flagged_package(store: db.SessionStore, project_id: str = TARGET_PROJECT) -> Optional[str]:
    """Code of the package of the project whose latest photo check flags a discrepancy, or None."""
    project = next((p for p in db.list_projects(store) if p.project_id == project_id), None)
    if project is None:
        return None
    codes = {w.id: w.wbs_code for w in db.get_work_packages(store, project.id)}
    for check in db.get_photo_checks(store, project.id):                # newest first
        if not check.pending and check.discrepancy_flagged and check.work_package_id in codes:
            return codes[check.work_package_id]
    return None
def shipped_flagged_package(project_id: str = TARGET_PROJECT) -> Optional[str]:
    """Code of the flagged-photo package from the shipped photo-check cache (works before the portfolio is loaded)."""
    try:
        checks = db.load_demo_bundle().caches.get("photo_checks") or {}
        entries = checks.get(project_id) or {}
        return next((str(code) for code, e in entries.items() if e.get("discrepancy_flagged")), None)
    except (db.DemoDataMissingError, OSError, ValueError, KeyError, AttributeError):
        return None
def display_package(store: db.SessionStore, project_id: str = TARGET_PROJECT) -> str:
    """Package code to show in the step text: the stored check when loaded, else the shipped cache, else ""."""
    return flagged_package(store, project_id) or shipped_flagged_package(project_id) or ""
def verify_ticket(store: db.SessionStore, project_id: str = TARGET_PROJECT) -> Optional[str]:
    """Id of the project's ticket whose proposed action is "verify reported progress" (a flagged photo), or None."""
    inputs, tickets = board_data.build_board(store)
    for ticket in tickets:
        if ticket.project_id != project_id or ticket.kind != "package":
            continue
        if dvb.propose_action(ticket, dvb.build_evidence(ticket, inputs)) == "verify_progress":
            return ticket.ticket_id
    return None
def accuracy_values() -> Optional[Mapping[str, str]]:
    """Measured matcher accuracy as shown in the app (None when the file is not shipped). Not adjusted."""
    acc: Optional[Mapping[str, Any]] = demo.demo_accuracy()
    if not acc:
        return None
    return {"top3": f"{float(acc['top3']):.1%}", "top1": f"{float(acc['top1']):.1%}", "target": f"{float(acc['target']):.0%}",
            "n": str(int(acc.get("n", 0))), "name_top3": f"{float(acc.get('name_only_top3', 0.0)):.1%}",
            "met": "yes" if acc.get("meets_target", float(acc["top3"]) >= float(acc["target"])) else "no"}

# --- guided mode: the bar on the pages a For Judges button opens ---------------------------------------------------
GUIDE_KEY = "judge_guide_step"        # session: the step whose page was opened from For Judges (guided mode)
VISITED_KEY = "judge_visited"         # session: indexes of the steps already visited
QUERY_PARAM = "judge_step"            # URL: keeps the bar through a rerun; a sidebar link drops it (guided mode ends)
def step_by_index(index: int) -> Optional[Step]:
    return next((s for s in STEPS if s.index == index), None)
def next_step(step: Step) -> Optional[Step]:
    """The step after this one, None after the last."""
    return step_by_index(step.index + 1)
def visited_steps(state: Mapping[str, Any], demo_loaded: bool = False) -> set[int]:
    """Steps visited in this session; step 1 also counts when the demo portfolio is loaded."""
    done = {int(i) for i in state.get(VISITED_KEY, ())}
    return done | {1} if demo_loaded else done
def mark_visited(state: MutableMapping[str, Any], index: int) -> None:
    state[VISITED_KEY] = sorted({int(i) for i in state.get(VISITED_KEY, ())} | {index})
def next_to_do(visited: set[int]) -> Optional[int]:
    """Index of the first step not visited yet, None when all five are done."""
    return next((s.index for s in STEPS if s.index not in visited), None)
def guided_step(state: MutableMapping[str, Any], params: Mapping[str, Any], page_key: str) -> Optional[Step]:
    """The step to show the bar for on this page, or None. Guided mode needs the session step, the same URL
    parameter and the page of that step. Anything else (a sidebar link, another page) ends it."""
    step = step_by_index(int(state.get(GUIDE_KEY) or 0))
    if step is not None and str(params.get(QUERY_PARAM, "")) == str(step.index) and step.page_key == page_key:
        return step
    state.pop(GUIDE_KEY, None)
    return None
def prepare(store: db.SessionStore, step: Step, state: MutableMapping[str, Any]) -> Optional[str]:
    """Do what the button of a step does before opening its page: load the demo when missing, then set the
    project, package or ticket to show. Returns None when ready, else "demo_failed" or "no_target"."""
    if not ux.portfolio_status(db.list_projects(store)).demo:
        if not demo.load_demo_portfolio(store).ok:
            return "demo_failed"
    if step.key == "photo":
        code = flagged_package(store)
        if code is None:
            return "no_target"
        state[INSPECTION_FOCUS_KEY] = code
    elif step.key == "ticket":
        ticket_id = verify_ticket(store)
        if ticket_id is None:
            return "no_target"
        state[BOARD_FOCUS_KEY] = ticket_id
    if step.key in ("evm", "photo", "ticket"):
        state["selected_project"] = TARGET_PROJECT
        for stale in ("detail_project", "vi_project"):
            state.pop(stale, None)
    return None
def finish(state: MutableMapping[str, Any]) -> None:
    """End guided mode with all five steps marked done."""
    state[VISITED_KEY] = [s.index for s in STEPS]
    state.pop(GUIDE_KEY, None)
