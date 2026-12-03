"""Shared UI helpers (no Streamlit import, so they are unit-testable).

MODULE: ui_helpers
PURPOSE: Metric formatting, Project_State colors and labels, severity order.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations

import html
from typing import Any, Mapping, Optional, Sequence, TypeVar
from app.theme import PALETTE
from src import glossary
from src.i18n import t

UNDEFINED = "n/d"

# Project_State -> display label and color (shared by every page).
STATE_LABELS: dict[str, str] = {
    "alive": "Alive",
    "zombie": "Zombie",
    "flatline": "Flatline",
    "undetermined": "Undetermined",
}
STATE_COLORS: dict[str, str] = {
    state: PALETTE[state] for state in ("alive", "zombie", "flatline", "undetermined")
}
STATE_ICONS: dict[str, str] = {
    "alive": "🟢",
    "zombie": "🟠",
    "flatline": "🔴",
    "undetermined": "⚪",
}
SEVERITY_ORDER: tuple[str, ...] = ("flatline", "zombie", "alive", "undetermined")


def format_metric(value: Optional[float], kind: str = "number") -> str:
    """Format a metric for display; None is an Undefined_Metric and shows "n/d".

    kind: "money" (USD, no decimals, thousands separator), "money_compact" ($6.84M, $104.7K), "index" (2 decimals,
    for CPI, SPI, TCPI), "percent" (1 decimal) or "number" (2 decimals).
    """
    if value is None:
        return UNDEFINED
    if kind == "money":
        sign = "-" if value < 0 else ""
        return f"{sign}USD {abs(value):,.0f}"
    if kind == "money_compact":
        sign = "-" if value < 0 else ""
        a = abs(value)
        for limit, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
            if a >= limit:
                return f"{sign}${a / limit:,.2f}{suffix}" if suffix != "K" else f"{sign}${a / limit:,.1f}{suffix}"
        return f"{sign}${a:,.0f}"
    if kind == "index":
        return f"{value:.2f}"
    if kind == "percent":
        return f"{value:.1f}%"
    return f"{value:,.2f}"


# Project type identifier -> human-readable label (Req 10.9, 11.9).
PROJECT_TYPE_LABELS: dict[str, str] = {
    "pipeline": "Pipeline",
    "flowline": "Flowline",
    "compressor_plant": "Compressor plant",
    "separation_battery": "Separation battery",
    "well_pad": "Well pad",
}
def project_type_label(type_id: str, lang: str = "en") -> str:
    """Human-readable label for a project type identifier (English by default).
    Unknown identifiers get underscores replaced by spaces and a capital first letter.
    """
    known = PROJECT_TYPE_LABELS.get(type_id)
    if known is not None:
        return t(f"type.{type_id}", lang)
    text = str(type_id).replace("_", " ").strip()
    return text[:1].upper() + text[1:]
def show_load_demo_button(project_count: int) -> bool:
    """The Home empty-state button is shown only when the session has no projects (Req 2.9, 2.10)."""
    return project_count == 0
def state_label(state: str, lang: str = "en") -> str:
    key = state if state in STATE_LABELS else "undetermined"
    return t(f"state.{key}", lang)


def state_color(state: str) -> str:
    return STATE_COLORS.get(state, STATE_COLORS["undetermined"])


def state_icon(state: str) -> str:
    return STATE_ICONS.get(state, STATE_ICONS["undetermined"])


ALERT_COLORS: dict[str, str] = {
    "on_track": PALETTE["alive"], "watch": PALETTE["zombie"], "critical": PALETTE["flatline"],
    "verify": PALETTE["series_pv"], "undetermined": PALETTE["undetermined"],
}
ALERT_ICONS: dict[str, str] = {"on_track": "🟢", "watch": "🟠", "critical": "🔴", "verify": "🔎", "undetermined": "⚪"}
def alert_color(level: str) -> str:
    return ALERT_COLORS.get(level, ALERT_COLORS["undetermined"])
def alert_icon(level: str) -> str:
    return ALERT_ICONS.get(level, ALERT_ICONS["undetermined"])
def worst_index(cpi: Optional[float], spi: Optional[float]) -> Optional[float]:
    """min(CPI, SPI) over the defined indices, or None when both are undefined."""
    defined = [v for v in (cpi, spi) if v is not None]
    return min(defined) if defined else None


T = TypeVar("T")


def sort_by_severity(items: Sequence[T]) -> list[T]:
    """Flatline, Zombie, Alive, Undetermined; inside a state, lower min(CPI, SPI)
    first (undefined last). Items need `state`, `cpi` and `spi` attributes.
    The sort is stable, so equal items keep their input order."""
    def key(item: Any) -> tuple[int, float]:
        state = getattr(item, "state", "undetermined")
        rank = SEVERITY_ORDER.index(state) if state in SEVERITY_ORDER else len(SEVERITY_ORDER)
        worst = worst_index(getattr(item, "cpi", None), getattr(item, "spi", None))
        return rank, float("inf") if worst is None else worst
    return sorted(items, key=key)

def progress_fraction(ev: Optional[float], bac: Optional[float]) -> Optional[float]:
    """EV / BAC_current clamped to 0..1, or None when EV is undefined or BAC is not positive (Req 10.3)."""
    if ev is None or bac is None or bac <= 0:
        return None
    return min(1.0, max(0.0, ev / bac))
BOARD_STATES: tuple[str, ...] = ("alive", "zombie", "flatline")
def board_columns(rows: Sequence[T]) -> dict[str, list[T]]:
    """Group rows by state for the Portfolio_Board (Req 10.1, 10.2).
    Keys: alive, zombie, flatline and undetermined; each list is in Severity_Order.
    Any state outside the three known ones counts as undetermined, so every row appears once."""
    groups: dict[str, list[T]] = {s: [] for s in (*BOARD_STATES, "undetermined")}
    for item in sort_by_severity(rows):
        state = getattr(item, "state", "undetermined")
        groups[state if state in BOARD_STATES else "undetermined"].append(item)
    return groups


def _threshold_values() -> dict[str, str]:
    """Threshold_Config values for the tooltips (shared with the glossary)."""
    return glossary.threshold_values()


def metric_help(name: str, lang: str = "en", full_value: Optional[str] = None) -> str:
    """Tooltip for a metric, state or band: a plain-words explanation, plus the full value when given.
    `name` is the suffix of an i18n "help.<name>" key (bac, cpi, state_zombie, band_review, top3, ...)."""
    text = t(f"help.{name}", lang, **_threshold_values())
    if full_value:
        text += "\n\n" + t("help.full_value", lang, value=full_value)
    return text


def state_help(state: str, lang: str = "en") -> str:
    """Tooltip that explains one Project_State and its thresholds."""
    return metric_help(f"state_{state if state in STATE_LABELS else 'undetermined'}", lang)

WRAP_AFTER_CHARS = 28            # a column whose longest cell is longer than this wraps its text


def _cell(value: Any) -> str:
    """One escaped cell. `$` is written as an entity so Markdown never reads two of them as a formula."""
    return html.escape("" if value is None else str(value), quote=True).replace("$", "&#36;")


def wide_table_html(rows: Sequence[Mapping[str, Any]], wrap: Optional[Sequence[str]] = None,
                    help: Optional[Mapping[str, str]] = None, *, large: bool = False,
                    action_targets: Optional[Sequence[str]] = None, action_header: str = "",
                    action_label: str = "") -> str:
    """Read-only HTML table inside a horizontally scrollable container (Req 35). Pure and escaped.
    `rows` are already formatted (no value or unit is changed here). `wrap` names the columns whose text wraps;
    by default every column whose longest cell has more than WRAP_AFTER_CHARS characters wraps. `help` maps a
    column name to the tooltip of its header. Returns "" for no rows.
    `large=True` adds the large-table treatment (CSS only: fixed height, sticky header and sticky first column;
    `data-ff-top` asks the page script for a scrollbar above the table). `action_targets` adds a last column with
    one button per row; the button carries the widget key of the Streamlit button it triggers (escaped)."""
    if not rows:
        return ""
    columns = list(rows[0].keys())
    wrapped = set(wrap) if wrap is not None else {
        c for c in columns if max(len(str(r.get(c, ""))) for r in rows) > WRAP_AFTER_CHARS}
    def cls(c: str) -> str:
        names = (["ff-wrap"] if c in wrapped else []) + (["ff-sticky"] if large and c == columns[0] else [])
        return f" class='{' '.join(names)}'" if names else ""
    head = "".join(f"<th{cls(c)}{_title(help, c)}>{_cell(c)}</th>" for c in columns)
    has_actions = bool(action_targets) and len(action_targets) == len(rows)
    if has_actions:
        head += f"<th>{_cell(action_header)}</th>"
    body = "".join(
        "<tr>" + "".join(f"<td{cls(c)}>{_cell(r.get(c, ''))}</td>" for c in columns)
        + (f"<td><button type='button' class='ff-cand' data-ff-target='{_cell(action_targets[n])}'>"
           f"{_cell(action_label)}</button></td>" if has_actions else "") + "</tr>"
        for n, r in enumerate(rows))
    attrs = "class='ff-table-scroll ff-table-large' data-ff-top='1'" if large else "class='ff-table-scroll'"
    return f"<div {attrs}><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"
def _title(help: Optional[Mapping[str, str]], column: str) -> str:
    return f" title='{_cell(help[column])}'" if help and column in help else ""
