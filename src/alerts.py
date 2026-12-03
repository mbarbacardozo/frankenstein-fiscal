"""Variance alerts (pure, no I/O).
MODULE: alerts
PURPOSE: Turn the gap between planned % and actual % at the Status_Date, plus CPI, SPI, EAC and BAC, into one
         alert level per project: On track, Watch, Critical, or Verify (actual ahead of plan). The limits are
         this app's control thresholds in src/config.py; they are configurable and are not PMI-mandated values.
         They reuse the Alive/Zombie/Flatline limits so an alert never contradicts the project state.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from src import config

ON_TRACK = "on_track"
WATCH = "watch"
CRITICAL = "critical"
VERIFY = "verify"                  # actual is ahead of plan by AHEAD points or more (and nothing worse applies)
UNDETERMINED = "undetermined"
LEVELS = (CRITICAL, WATCH, VERIFY, ON_TRACK, UNDETERMINED)      # most to least urgent


@dataclass(frozen=True)
class Alert:
    level: str
    gap_points: Optional[float]            # actual % - planned %, one decimal; negative means behind plan
    reasons: tuple[str, ...]               # i18n suffixes: gap_critical, index_critical, eac_critical, ...
    verify_progress: bool                  # True when actual is ahead of plan by AHEAD points or more

    @property
    def action_key(self) -> str:
        """Suffix of the i18n key "alert.action_<level>" (empty for On track and Undetermined)."""
        return self.level if self.level in (WATCH, CRITICAL, VERIFY) else ""


def gap_points(ev: Optional[float], pv: Optional[float], bac: Optional[float]) -> Optional[float]:
    """Actual % minus planned % at the Status_Date = (EV - PV) / BAC x 100, rounded to one decimal.
    The same value the physical progress chart shows at its last point. None when BAC is not above 0."""
    if ev is None or pv is None or bac is None or bac <= 0:
        return None
    return round((ev - pv) / bac * 100.0, 1)


def classify_alert(
    gap: Optional[float],
    cpi: Optional[float],
    spi: Optional[float],
    eac: Optional[float],
    bac: Optional[float],
) -> Alert:
    """Alert level from the gap (points) and CPI, SPI, EAC, BAC. Limits are read from src.config at call time.

    Critical: behind plan by CRITICAL points or more, or min(CPI, SPI) below the critical index, or EAC above
    the critical ratio times BAC. Watch: behind plan by WATCH points or more, or min(CPI, SPI) below the watch
    index. Verify: ahead of plan by AHEAD points or more and neither of the above. Otherwise On track.
    """
    indices = [v for v in (cpi, spi) if v is not None]
    worst = min(indices) if indices else None
    behind = -gap if gap is not None else None
    verify = gap is not None and gap >= config.ALERT_AHEAD_GAP_POINTS

    critical = []
    if behind is not None and behind >= config.ALERT_CRITICAL_GAP_POINTS:
        critical.append("gap_critical")
    if worst is not None and worst < config.ALERT_CRITICAL_INDEX:
        critical.append("index_critical")
    if eac is not None and bac is not None and bac > 0 and eac > config.ALERT_EAC_CRITICAL_RATIO * bac:
        critical.append("eac_critical")
    if critical:
        return Alert(CRITICAL, gap, tuple(critical), verify)

    watch = []
    if behind is not None and behind >= config.ALERT_WATCH_GAP_POINTS:
        watch.append("gap_watch")
    if worst is not None and worst < config.ALERT_WATCH_INDEX:
        watch.append("index_watch")
    if watch:
        return Alert(WATCH, gap, tuple(watch), verify)

    if verify:
        return Alert(VERIFY, gap, ("ahead",), True)
    if gap is None and worst is None:
        return Alert(UNDETERMINED, None, (), False)
    return Alert(ON_TRACK, gap, (), False)


def alert_for_metrics(m) -> Alert:
    """Alert of a project from its computed metrics (any object with bac, pv, ev, cpi, spi, eac)."""
    return classify_alert(gap_points(m.ev, m.pv, m.bac), m.cpi, m.spi, m.eac, m.bac)


def count_levels(alerts: list[Alert]) -> dict[str, int]:
    counts = {level: 0 for level in LEVELS}
    for a in alerts:
        counts[a.level] += 1
    return counts


# --- Texts (EN/ES from src/i18n.py) ---------------------------------------------------------------------

def level_label(level: str, lang: str = "en") -> str:
    from src.i18n import t
    return t(f"alert.level_{level if level in LEVELS else UNDETERMINED}", lang)


def threshold_values() -> dict[str, str]:
    """Config values formatted for the thresholds note."""
    return {"watch": f"{config.ALERT_WATCH_GAP_POINTS:g}", "crit": f"{config.ALERT_CRITICAL_GAP_POINTS:g}",
            "ahead": f"{config.ALERT_AHEAD_GAP_POINTS:g}", "widx": f"{config.ALERT_WATCH_INDEX:.2f}",
            "cidx": f"{config.ALERT_CRITICAL_INDEX:.2f}", "eac_limit": f"{config.ALERT_EAC_CRITICAL_RATIO:.2f}"}


def reason_texts(alert: Alert, cpi: Optional[float], spi: Optional[float], eac: Optional[float],
                 bac: Optional[float], lang: str = "en") -> list[str]:
    """One sentence per reason that fired, with the project's own numbers (formatted from computed values)."""
    from src.i18n import t
    fmt = lambda v: "n/d" if v is None else f"{v:.2f}"                      # noqa: E731
    gap = "n/d" if alert.gap_points is None else f"{abs(alert.gap_points):.1f}"
    ratio = "n/d" if not eac or not bac else f"{eac / bac:.2f}"
    limits = {"gap_critical": f"{config.ALERT_CRITICAL_GAP_POINTS:g}", "gap_watch": f"{config.ALERT_WATCH_GAP_POINTS:g}",
              "index_critical": f"{config.ALERT_CRITICAL_INDEX:.2f}", "index_watch": f"{config.ALERT_WATCH_INDEX:.2f}",
              "eac_critical": f"{config.ALERT_EAC_CRITICAL_RATIO:.2f}", "ahead": f"{config.ALERT_AHEAD_GAP_POINTS:g}"}
    out: list[str] = []
    for r in alert.reasons:
        if r.startswith("index_"):
            # Name only the metric(s) that breach the limit, never "CPI x or SPI y".
            limit = config.ALERT_CRITICAL_INDEX if r == "index_critical" else config.ALERT_WATCH_INDEX
            for name, value in (("CPI", cpi), ("SPI", spi)):
                if value is not None and value < limit:
                    out.append(t(f"alert.reason_{r}", lang, metric=name, value=fmt(value), limit=limits[r]))
            continue
        out.append(t(f"alert.reason_{r}", lang, gap=gap, ratio=ratio, limit=limits[r]))
    return out


def action_text(alert: Alert, lang: str = "en") -> str:
    """Recommended action. When the actual is ahead of plan, the verify sentence is added after the main one."""
    from src.i18n import t
    parts = [t(f"alert.action_{alert.action_key}", lang)] if alert.action_key else []
    if alert.verify_progress and alert.action_key != VERIFY:
        parts.append(t("alert.action_verify", lang))
    return " ".join(parts)
