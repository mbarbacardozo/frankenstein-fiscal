"""EVM Guide content (no Streamlit).
MODULE: guide
PURPOSE: The ordered list of guide terms and the figures of the worked examples. The examples use the synthetic
         project P01 and the app's own calculation (the same functions as EVM Control), never numbers typed by
         hand. The explanatory texts live in src/i18n.py as guide.<term>.title / def / formula / read / example.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations

from functools import lru_cache
from typing import Optional

from src import alerts, config, db, demo, detail, evm
from src.i18n import t

EXAMPLE_PROJECT = "P01"
GUIDE_TERMS: tuple[str, ...] = (
    "bac", "pv", "ev", "ac", "cv", "sv", "cpi", "spi", "eac", "etc", "vac", "tcpi",
    "s_curve", "physical_progress", "change_corrective", "thresholds",
)
# Glossary term (src/glossary.py) -> guide term it links to.
GLOSSARY_TO_GUIDE: dict[str, str] = {
    **{name: name for name in GUIDE_TERMS},
    "state_alive": "thresholds", "state_zombie": "thresholds", "state_flatline": "thresholds",
}
REFERENCES: tuple[tuple[str, str], ...] = (
    ("guide.ref_pmi", "https://www.pmi.org/standards/earned-value-management"),
    ("guide.ref_gao_cost", "https://www.gao.gov/products/GAO-20-195G"),
    ("guide.ref_gao_schedule", "https://www.gao.gov/products/GAO-16-89G"),
)
FOCUS_KEY = "guide_focus"          # session_state key: guide term to open when the guide loads


def guide_term_for(glossary_name: str) -> Optional[str]:
    return GLOSSARY_TO_GUIDE.get(glossary_name)


@lru_cache(maxsize=1)
def _p01_numbers() -> dict:
    """Metrics of P01 from a private store loaded with the bundled demo data (computed once per process)."""
    sid = "evm-guide-example"
    store, _ = db.get_store(sid)
    try:
        if not demo.load_demo_portfolio(store).ok:
            return {}
        project = detail.find_project(store, EXAMPLE_PROJECT)
        if project is None:
            return {}
        view = detail.build_project_detail(store, project)
        return {"metrics": view.metrics, "state": view.state, "date": project.status_date}
    finally:
        db.close_store(sid)


def example_values(lang: str = "en") -> dict[str, str]:
    """Placeholders of the worked examples, formatted. Empty when the demo data is not available."""
    data = _p01_numbers()
    if not data:
        return {}
    m, state = data["metrics"], data["state"]
    money = lambda v: "n/d" if v is None else f"{v:,.0f}"                       # noqa: E731
    index = lambda v: "n/d" if v is None else f"{v:.2f}"                        # noqa: E731
    signed = lambda v: "n/d" if v is None else f"{v:+,.0f}"                     # noqa: E731
    pct = lambda v: "n/d" if not m.bac else f"{v / m.bac * 100:.1f}"            # noqa: E731
    alert = alerts.alert_for_metrics(m)
    worst = [v for v in (m.cpi, m.spi) if v is not None]
    cv_word = "on_budget" if round(m.cv) == 0 else ("under_budget" if m.cv > 0 else "over_budget")
    sv_word = "on_plan" if round(m.sv) == 0 else ("ahead" if m.sv > 0 else "behind")
    return {
        "project": EXAMPLE_PROJECT, "date": data["date"].isoformat(),
        "bac": money(m.bac), "bac_original": money(m.bac_original), "pv": money(m.pv), "ev": money(m.ev),
        "ac": money(m.ac), "cv": signed(m.cv), "sv": signed(m.sv), "cpi": index(m.cpi), "spi": index(m.spi),
        "eac": money(m.eac), "etc": money(m.etc), "vac": signed(m.vac), "tcpi": index(m.tcpi),
        "planned_pct": pct(m.pv), "actual_pct": pct(m.ev), "consumed_pct": pct(m.ac),
        "eac_ratio": "n/d" if not m.eac or not m.bac else f"{m.eac / m.bac:.2f}",
        "cv_state": t(f"guide.word_{cv_word}", lang), "sv_state": t(f"guide.word_{sv_word}", lang),
        "min_idx": index(min(worst)) if worst else "n/d",
        "state": t(f"state.{state}", lang), "alert": alerts.level_label(alert.level, lang),
        "gap": "n/d" if alert.gap_points is None else f"{alert.gap_points:+.1f}",
        "alive": f"{config.ALIVE_THRESHOLD:.2f}", "zombie": f"{config.ZOMBIE_THRESHOLD:.2f}",
        **alerts.threshold_values(),
    }


def term_texts(term: str, lang: str = "en", values: Optional[dict[str, str]] = None) -> dict[str, str]:
    """title, definition, formula, how to read it and worked example of one term."""
    values = example_values(lang) if values is None else values
    return {part: t(f"guide.{term}.{part}", lang, **values)
            for part in ("title", "def", "formula", "read", "example")}
