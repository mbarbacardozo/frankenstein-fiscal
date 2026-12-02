"""Deviation Board: tickets, proposed actions, workflow and decisions (pure, no I/O).
MODULE: deviation_board
PURPOSE: Turn detected deviations into Tickets that the agent "Fiscal Fantasma" analyses and a human approves or
         rejects. Detection reuses the variance-alert rules of src/alerts.py on Work_Package metrics; the
         Proposed_Action comes from fixed rules; the LLM (or the cache, or a template) only writes the explanation
         text and never sets a number. The clock, the cache and the LLM enter as arguments, so the module has no
         Streamlit, network or Data_Store access.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Any, Callable, Literal, Mapping, NamedTuple, Optional, Sequence

from src import alerts, config, db, diagnosis
from src.i18n import t

Kind = Literal["package", "match"]
Status = Literal["detected", "in_analysis", "ready", "approved", "rejected"]
Assignee = Literal["agent", "human"]
Action = Literal["recovery_plan", "cr_rebaseline", "cr_additional_budget", "verify_progress", "fix_match", "monitor"]

SEVERITIES: tuple[str, ...] = ("critical", "watch", "verify", "match")      # most to least urgent
ACTIONS: tuple[str, ...] = ("recovery_plan", "cr_rebaseline", "cr_additional_budget", "verify_progress",
                            "fix_match", "monitor")
STATUSES: tuple[str, ...] = ("detected", "in_analysis", "ready", "approved", "rejected")
WEAK_BANDS = ("unmatched", "review")
TOP_ITEMS = 5
SOURCE_TEMPLATE = "template"


# --- Inputs (built from the Data_Store by src/board_data.py) -------------------------------------------------
@dataclass(frozen=True)
class PhotoInput:
    reported: float          # reported % at the time of the check
    visible: float           # AI-estimated visible %
    flagged: bool            # discrepancy flag (the 15-point margin of Requirement 20)
    source: str = ""         # "cache" or "llm"


@dataclass(frozen=True)
class PackageInput:
    project_id: str
    code: str
    name: str
    bac: float
    pv: float
    ev: float
    ac: float
    cpi: Optional[float]
    spi: Optional[float]
    eac: Optional[float]
    approved_total: float = 0.0
    approved_count: int = 0
    pending_total: float = 0.0
    pending_count: int = 0
    photo: Optional[PhotoInput] = None
    items_assigned: int = 0          # Cost_Items assigned to this package
    items_weak: int = 0              # of those, in Review or Unmatched band
    min_score: Optional[float] = None


@dataclass(frozen=True)
class MatchItemInput:
    project_id: str
    code: str
    description: str
    amount: float
    score: float
    band: str                        # "high", "review" or "unmatched"
    manual: bool = False             # reassigned by the user: counts as matched


@dataclass(frozen=True)
class BoardInputs:
    packages: tuple[PackageInput, ...] = ()
    items: tuple[MatchItemInput, ...] = ()


# --- Records -------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Ticket:
    """Facts of one deviation. Never edited after detection."""
    ticket_id: str
    kind: Kind
    project_id: str
    code: str                                   # Work_Package code; "" for a match Ticket
    severity: str
    deviation_key: str                          # cost_overrun | schedule_slip | schedule_index | ahead | match_review
    deviation_value: Optional[float]
    metrics: tuple[tuple[str, Optional[float]], ...]

    def metric(self, name: str) -> Optional[float]:
        return dict(self.metrics).get(name)


@dataclass(frozen=True)
class Evidence:
    """Computed facts the analysis relies on, from the inputs at analysis time."""
    level: str                                  # alert level, or "match"
    reasons: tuple[str, ...] = ()
    ahead: bool = False
    gap: Optional[float] = None
    package: Optional[PackageInput] = None
    photo: Optional[PhotoInput] = None
    n_unmatched: int = 0
    n_review: int = 0
    total_usd: float = 0.0
    top_items: tuple[MatchItemInput, ...] = ()


class LlmText(NamedTuple):
    text: str
    provider: str
    model_id: str


@dataclass(frozen=True)
class Analysis:
    evidence: Evidence
    action: str
    lang: str
    text: str
    text_source: str                            # "cache:<provider>/<model>", "ai:<provider>/<model>" or "template"


@dataclass(frozen=True)
class Decision:
    ticket_id: str
    decision: Literal["approved", "rejected"]
    decider: str
    at: datetime
    comment: str
    action: Optional[str]
    text_source: Optional[str]


@dataclass(frozen=True)
class TicketState:
    ticket: Ticket
    status: str = "detected"
    assignee: str = "agent"
    analysis: Optional[Analysis] = None


class InvalidTransition(ValueError):
    """The move is not allowed from the current status, assignee or actor."""


# --- Detection -----------------------------------------------------------------------------------------------
def _round_half_up(x: float) -> int:
    return int(math.floor(x + 0.5))


def package_alert(p: PackageInput) -> tuple[Optional[float], alerts.Alert]:
    """Gap in points and the variance alert of one Work_Package, with the thresholds of src/config.py."""
    gap = alerts.gap_points(p.ev, p.pv, p.bac)
    return gap, alerts.classify_alert(gap, p.cpi, p.spi, p.eac, p.bac)


def deviation_of(level: str, cpi: Optional[float], spi: Optional[float],
                 gap: Optional[float]) -> tuple[str, Optional[float]]:
    """Deviation key and value of a package Ticket (see the design: label rules)."""
    if level in (alerts.WATCH, alerts.CRITICAL):
        cost_low = cpi is not None and cpi < config.ALERT_WATCH_INDEX
        if cost_low and (spi is None or cpi <= spi):
            return "cost_overrun", (float(_round_half_up((1.0 / cpi - 1.0) * 100.0)) if cpi and cpi > 0 else None)
        if gap is not None and gap < 0:
            return "schedule_slip", float(_round_half_up(-gap))
        if spi is not None and spi < config.ALERT_WATCH_INDEX:
            return "schedule_index", round(spi, 2)
        if cost_low:
            return "cost_overrun", (float(_round_half_up((1.0 / cpi - 1.0) * 100.0)) if cpi and cpi > 0 else None)
        return "schedule_index", (round(spi, 2) if spi is not None else None)
    return "ahead", (float(_round_half_up(gap)) if gap is not None else None)


def _weak(item: MatchItemInput) -> bool:
    return item.band in WEAK_BANDS and not item.manual


def detect_tickets(inputs: BoardInputs) -> tuple[Ticket, ...]:
    """One package Ticket per Work_Package with a Watch or Critical alert or the ahead flag, and ONE match Ticket
    per project that has Unmatched or Review Cost_Items not reassigned by the user. Ids FF-1..FF-N by severity,
    then project id, then code; the order of the inputs does not matter."""
    drafts: list[Ticket] = []
    for p in inputs.packages:
        if p.bac is None or p.bac <= 0:
            continue
        gap, alert = package_alert(p)
        if alert.level not in (alerts.WATCH, alerts.CRITICAL) and not alert.verify_progress:
            continue
        severity = alert.level if alert.level in (alerts.WATCH, alerts.CRITICAL) else "verify"
        key, value = deviation_of(alert.level, p.cpi, p.spi, gap)
        drafts.append(Ticket(
            "", "package", p.project_id, p.code, severity, key, value,
            (("bac", p.bac), ("pv", p.pv), ("ev", p.ev), ("ac", p.ac), ("cpi", p.cpi), ("spi", p.spi),
             ("eac", p.eac), ("gap", gap))))
    by_project: dict[str, list[MatchItemInput]] = {}
    for item in inputs.items:
        if _weak(item):
            by_project.setdefault(item.project_id, []).append(item)
    for project_id, weak in by_project.items():
        n_u = sum(1 for i in weak if i.band == "unmatched")
        n_r = sum(1 for i in weak if i.band == "review")
        drafts.append(Ticket(
            "", "match", project_id, "", "match", "match_review", float(n_u + n_r),
            (("unmatched", float(n_u)), ("review", float(n_r)), ("total_usd", float(sum(i.amount for i in weak))))))
    drafts.sort(key=lambda d: (SEVERITIES.index(d.severity), d.project_id, d.code, d.kind))
    return tuple(replace(d, ticket_id=f"FF-{n}") for n, d in enumerate(drafts, start=1))


# --- Titles and formatting -----------------------------------------------------------------------------------
def compact_usd(value: float, lang: str = "en") -> str:
    """"USD 1.2M", "USD 12.3K" or "USD 950" (Spanish: "USD 1,2 M")."""
    v = abs(float(value))
    sign = "-" if value < 0 else ""
    if v >= 1_000_000:
        body, unit = f"{v / 1_000_000:.1f}", "M"
    elif v >= 1_000:
        body, unit = f"{v / 1_000:.1f}", "K"
    else:
        body, unit = f"{v:.0f}", ""
    if lang == "es":
        body = body.replace(".", ",")
        return f"{sign}USD {body}{' ' + unit if unit else ''}"
    return f"{sign}USD {body}{unit}"


def _num(value: Optional[float], decimals: int = 0) -> str:
    if value is None:
        return "n/d"
    return f"{value:.{decimals}f}"


def deviation_text(ticket: Ticket, lang: str = "en") -> str:
    key = ticket.deviation_key
    v = ticket.deviation_value
    if key == "match_review":
        return t("board.dev.match_review", lang, n=int(v or 0),
                 amount=compact_usd(ticket.metric("total_usd") or 0.0, lang))
    decimals = 2 if key == "schedule_index" else 0
    return t(f"board.dev.{key}", lang, value=_num(v, decimals))


def build_title(ticket: Ticket, lang: str = "en") -> str:
    if ticket.kind == "match":
        return f"{ticket.ticket_id} · {ticket.project_id} · {deviation_text(ticket, lang)}"
    return f"{ticket.ticket_id} · {ticket.project_id} / {ticket.code} · {deviation_text(ticket, lang)}"


# --- Evidence and the Proposed_Action ------------------------------------------------------------------------
def build_evidence(ticket: Ticket, inputs: BoardInputs) -> Evidence:
    """Evidence from the current inputs (never from the stored ticket numbers)."""
    if ticket.kind == "match":
        weak = [i for i in inputs.items if i.project_id == ticket.project_id and _weak(i)]
        top = tuple(sorted(weak, key=lambda i: (-i.amount, i.code))[:TOP_ITEMS])
        return Evidence(
            level="match", n_unmatched=sum(1 for i in weak if i.band == "unmatched"),
            n_review=sum(1 for i in weak if i.band == "review"),
            total_usd=float(sum(i.amount for i in weak)), top_items=top)
    pkg = next((p for p in inputs.packages if p.project_id == ticket.project_id and p.code == ticket.code), None)
    if pkg is None:
        return Evidence(level=alerts.UNDETERMINED)
    gap, alert = package_alert(pkg)
    return Evidence(level=alert.level, reasons=alert.reasons, ahead=alert.verify_progress, gap=gap,
                    package=pkg, photo=pkg.photo)


def propose_action(ticket: Ticket, ev: Evidence) -> str:
    """Exactly one action of the fixed list; the first rule that applies wins (see the design table)."""
    if ticket.kind == "match":
        return "fix_match" if (ev.n_unmatched + ev.n_review) > 0 else "monitor"
    if ev.photo is not None and ev.photo.flagged:
        return "verify_progress"
    if ev.level == alerts.CRITICAL:
        cpi = ev.package.cpi if ev.package is not None else None
        cost = "eac_critical" in ev.reasons or (
            "index_critical" in ev.reasons and cpi is not None and cpi < config.ALERT_CRITICAL_INDEX)
        return "cr_additional_budget" if cost else "cr_rebaseline"
    if ev.level == alerts.WATCH:
        return "recovery_plan"
    if ev.level == alerts.VERIFY:
        return "verify_progress"
    return "monitor"


# --- Numbers the text may quote ------------------------------------------------------------------------------
def number_context(ticket: Ticket, ev: Evidence) -> dict[str, Any]:
    """Context for `diagnosis.validate_numbers`: every number of the facts the text may quote (USD, %, indices)."""
    money: dict[str, float] = {}
    percent: dict[str, float] = {}
    index: dict[str, float] = {}
    identifiers: list[str] = [ticket.project_id, ticket.code]
    p = ev.package
    if p is not None:
        for name, value in (("bac", p.bac), ("pv", p.pv), ("ev", p.ev), ("ac", p.ac), ("eac", p.eac),
                            ("approved", p.approved_total), ("pending", p.pending_total)):
            if value is not None:
                money[name] = value
        for name, value in (("cpi", p.cpi), ("spi", p.spi)):
            if value is not None:
                index[name] = value
        identifiers += [p.name, p.code]
    if ev.gap is not None:
        percent["gap"] = abs(ev.gap)
    if ticket.deviation_key in ("cost_overrun", "schedule_slip", "ahead") and ticket.deviation_value is not None:
        percent["deviation"] = ticket.deviation_value
    if ev.photo is not None:
        percent.update({"photo_reported": ev.photo.reported, "photo_visible": ev.photo.visible,
                        "photo_gap": abs(ev.photo.reported - ev.photo.visible)})
    if ticket.kind == "match":
        money["total_usd"] = ev.total_usd
        for item in ev.top_items:
            money[f"item_{item.code}"] = item.amount
            identifiers += [item.code, item.description]
    return {"money": money, "percent": percent, "index": index, "identifiers": [i for i in identifiers if i]}


def fingerprint(ticket: Ticket, ev: Evidence, action: str) -> str:
    """Hash of the facts, the evidence numbers and the action. A cached text is only valid for the same hash."""
    ctx = number_context(ticket, ev)
    payload = {
        "kind": ticket.kind, "project": ticket.project_id, "code": ticket.code, "severity": ticket.severity,
        "deviation": [ticket.deviation_key, ticket.deviation_value], "action": action, "level": ev.level,
        "reasons": list(ev.reasons), "ahead": ev.ahead,
        "photo": [ev.photo.reported, ev.photo.visible, ev.photo.flagged] if ev.photo else None,
        "counts": [ev.n_unmatched, ev.n_review],
        "ctx": {k: {n: round(float(v), 4) for n, v in sorted(ctx[k].items())} for k in ("money", "percent", "index")},
        "co": [ev.package.approved_count, ev.package.pending_count] if ev.package else None,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:24]


# --- Text: template, prompt, cache ---------------------------------------------------------------------------
def _facts(ticket: Ticket, ev: Evidence, lang: str) -> list[str]:
    out: list[str] = []
    p = ev.package
    if ticket.kind == "match":
        out.append(t("board.tpl.match", lang, project=ticket.project_id, n=ev.n_unmatched + ev.n_review,
                     unmatched=ev.n_unmatched, review=ev.n_review, total=diagnosis.fmt_money(ev.total_usd, lang)))
        return out
    if p is None:
        out.append(t("board.tpl.no_data", lang, project=ticket.project_id, code=ticket.code))
        return out
    fi = lambda v: "n/d" if v is None else diagnosis.fmt_index(v, lang)                     # noqa: E731
    fm = lambda v: "n/d" if v is None else diagnosis.fmt_money(v, lang)                     # noqa: E731
    out.append(t("board.tpl.pkg", lang, project=p.project_id, code=p.code, name=p.name,
                 cpi=fi(p.cpi), spi=fi(p.spi), eac=fm(p.eac), bac=fm(p.bac)))
    if ev.photo is not None:
        out.append(t("board.tpl.photo_flagged" if ev.photo.flagged else "board.tpl.photo_ok", lang,
                     visible=diagnosis.fmt_percent(ev.photo.visible),
                     reported=diagnosis.fmt_percent(ev.photo.reported)))
    if p.approved_count or p.pending_count:
        out.append(t("board.tpl.co", lang, approved=fm(p.approved_total), pending=fm(p.pending_total)))
    return out


def template_text(ticket: Ticket, ev: Evidence, action: str, lang: str = "en") -> str:
    """Deterministic explanation built only from the evidence."""
    parts = _facts(ticket, ev, lang)
    parts.append(t("board.tpl.action", lang, action=t(f"board.action.{action}", lang)))
    return " ".join(parts)


def explanation_prompt(ticket: Ticket, ev: Evidence, action: str, lang: str = "en") -> str:
    """Prompt with only the numbers of the evidence. No profile name, no credential."""
    lang_name = "Spanish" if lang == "es" else "English"
    facts = "\n".join(f"- {line}" for line in _facts(ticket, ev, lang))
    return (
        "You are a project controls analyst for oil and gas capital projects. Write ONE short paragraph "
        f"(at most 70 words) in {lang_name}, in management language, that explains why this deviation "
        "needs the proposed action.\n"
        "Rules:\n"
        "- Quote only the amounts, percentages and indices listed below, exactly as written. Do not compute, "
        "round, convert or invent any other number.\n"
        "- Do not change the proposed action; justify it.\n\n"
        f"Deviation: {deviation_text(ticket, lang)}\nFacts (amounts in USD):\n{facts}\n"
        f"Proposed action: {t(f'board.action.{action}', lang)}")


def cache_key(ticket: Ticket) -> str:
    return f"{ticket.project_id}/{ticket.code or 'match'}"


def cached_text(cache: Optional[Mapping[str, Any]], ticket: Ticket, ev: Evidence, action: str,
                lang: str) -> Optional[LlmText]:
    """A valid Board_Explanation_Cache entry for exactly these facts, action and language, or None."""
    try:
        entry = cache[cache_key(ticket)][lang]                   # type: ignore[index]
        prov = db.output_provenance(entry)
        text = " ".join(str(entry["text"]).split())
        if (prov is None or not text or entry["action"] != action
                or entry["fingerprint"] != fingerprint(ticket, ev, action)
                or not diagnosis.validate_numbers(text, number_context(ticket, ev))):
            return None
        return LlmText(text, prov[0], prov[1])
    except (KeyError, TypeError, AttributeError, IndexError):
        return None


def analyse(state: TicketState, inputs: BoardInputs, lang: str, *, cache: Optional[Mapping[str, Any]] = None,
            llm_text: Optional[Callable[[str], LlmText]] = None, force_live: bool = False) -> TicketState:
    """Attach the Analysis (evidence, action, text and its source). The status does not change here.
    Text order: valid cache entry, live LLM (validated), template. A live failure of any kind gives the template."""
    lang = "es" if lang == "es" else "en"
    ticket = state.ticket
    ev = build_evidence(ticket, inputs)
    action = propose_action(ticket, ev)
    text: Optional[str] = None
    source = SOURCE_TEMPLATE
    if not force_live:
        hit = cached_text(cache, ticket, ev, action, lang)
        if hit is not None:
            text, source = hit.text, f"cache:{hit.provider}/{hit.model_id}"
    if text is None and llm_text is not None:
        try:
            reply = llm_text(explanation_prompt(ticket, ev, action, lang))
            clean = " ".join(str(reply.text).split())
            if clean and diagnosis.validate_numbers(clean, number_context(ticket, ev)):
                text, source = clean, f"ai:{reply.provider}/{reply.model_id}"
        except Exception:  # noqa: BLE001 - any LLM failure (key, quota, network, shape) falls back to the template
            text = None
    if text is None:
        text, source = template_text(ticket, ev, action, lang), SOURCE_TEMPLATE
    return replace(state, analysis=Analysis(ev, action, lang, text, source))


# --- Workflow ------------------------------------------------------------------------------------------------
VALID_TRANSITIONS: dict[tuple[str, str], str] = {
    ("detected", "start"): "in_analysis",
    ("in_analysis", "start"): "in_analysis",
    ("in_analysis", "finish"): "ready",
    ("detected", "forward"): "in_analysis",
    ("in_analysis", "forward"): "ready",
    ("in_analysis", "back"): "detected",
    ("ready", "back"): "in_analysis",
    ("ready", "approve"): "approved",
    ("ready", "reject"): "rejected",
    ("rejected", "reopen"): "detected",
    ("detected", "assign_human"): "detected",
    ("in_analysis", "assign_human"): "in_analysis",
    ("ready", "assign_human"): "ready",
    ("detected", "assign_agent"): "detected",
    ("in_analysis", "assign_agent"): "in_analysis",
    ("ready", "assign_agent"): "ready",
}
EVENTS: tuple[str, ...] = ("start", "finish", "forward", "back", "approve", "reject", "reopen",
                           "assign_human", "assign_agent")
AGENT_EVENTS = ("start", "finish")
HUMAN_MOVES = ("forward", "back")


def apply_event(state: TicketState, event: str, *, actor: str, inputs: Optional[BoardInputs] = None,
                lang: str = "en") -> TicketState:
    """Apply one workflow event or raise InvalidTransition (the state is never changed on error).
    `actor` is "agent" or "human". A Human `forward` into Ready attaches the rule-based analysis with the template
    text when the Ticket has none (needs `inputs`)."""
    target = VALID_TRANSITIONS.get((state.status, event))
    if target is None:
        raise InvalidTransition(f"{event} is not allowed from {state.status}")
    if event in AGENT_EVENTS:
        if actor != "agent" or state.assignee != "agent":
            raise InvalidTransition("only the agent acts on a ticket assigned to the agent")
        if event == "finish" and state.analysis is None:
            raise InvalidTransition("the agent has no analysis to finish")
    elif event in HUMAN_MOVES:
        if actor != "human" or state.assignee != "human":
            raise InvalidTransition("a person moves only tickets assigned to Human")
    else:
        if actor != "human":
            raise InvalidTransition(f"{event} is a human decision")
        if event == "assign_human" and state.assignee != "agent":
            raise InvalidTransition("the ticket is already assigned to Human")
        if event == "assign_agent" and state.assignee != "human":
            raise InvalidTransition("the ticket is already assigned to the agent")
    new = state
    if event == "assign_human":
        new = replace(state, assignee="human")
    elif event == "assign_agent":
        new = replace(state, assignee="agent")
    if event == "forward" and target == "ready" and state.analysis is None:
        if inputs is None:
            raise InvalidTransition("a ticket needs its evidence before it is ready for review")
        new = analyse(state, inputs, lang)                       # no cache, no LLM: template text
    if target == "detected" and event != "assign_agent" and event != "assign_human":
        new = replace(new, analysis=None)
    return replace(new, status=target)


def _zone():
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(config.REPORT_TIMEZONE)
    except Exception:  # noqa: BLE001 - tz data missing: UTC, as the export does
        return timezone.utc


def decide(state: TicketState, decision: str, *, decider: str, at: datetime,
           comment: str = "") -> tuple[TicketState, Decision]:
    """Approve or reject a Ticket in Ready for review. Returns the new state and the Decision for the log."""
    if decision not in ("approved", "rejected"):
        raise InvalidTransition(f"unknown decision {decision!r}")
    new = apply_event(state, "approve" if decision == "approved" else "reject", actor="human")
    when = (at if at.tzinfo else at.replace(tzinfo=timezone.utc)).astimezone(_zone())
    a = state.analysis
    return new, Decision(state.ticket.ticket_id, decision, decider, when, (comment or "").strip(),
                         a.action if a else None, a.text_source if a else None)


def counts(states: Sequence[TicketState]) -> dict[str, int]:
    out = {s: 0 for s in STATUSES}
    for s in states:
        out[s.status] += 1
    out["resolved"] = out["approved"] + out["rejected"]
    return out


def source_kind(text_source: Optional[str]) -> str:
    """"cache", "ai" or "template" from a stored text source."""
    if not text_source or text_source == SOURCE_TEMPLATE:
        return SOURCE_TEMPLATE
    return text_source.split(":", 1)[0]


def source_model(text_source: Optional[str]) -> str:
    """"<provider>/<model>" of an AI source, "" for the template."""
    return text_source.split(":", 1)[1] if text_source and ":" in text_source else ""
