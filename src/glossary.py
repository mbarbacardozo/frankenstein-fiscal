"""EVM glossary for the "Ask Fiscal Fantasma" help panel (pure, no Streamlit).
MODULE: glossary
PURPOSE: One ordered list of terms. Each entry reuses the tooltip text (i18n key `help.<name>`), so the
         panel and the metric tooltips never drift apart (Req 33.3, 33.4).
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations

from src import config
from src.i18n import t

# Term names; label key is `gl.<name>` and text key is `help.<name>`.
GLOSSARY_TERMS: tuple[str, ...] = (
    "bac", "pv", "ev", "ac", "cv", "sv", "cpi", "spi", "eac", "etc", "vac", "tcpi",
    "s_curve", "physical_progress", "state_alive", "state_zombie", "state_flatline",
    "band_column", "top3_column", "top3",
)


def threshold_values() -> dict[str, str]:
    """Threshold_Config values formatted once for the tooltip texts."""
    return {"alive": f"{config.ALIVE_THRESHOLD:.2f}", "zombie": f"{config.ZOMBIE_THRESHOLD:.2f}",
            "eac": f"{config.EAC_OVERRUN_RATIO:.2f}", "high": f"{config.BAND_HIGH_LIMIT:.2f}",
            "review": f"{config.BAND_REVIEW_LIMIT:.2f}", "target": f"{config.TOP3_ACCURACY_TARGET:.0%}"}


def glossary_entries(lang: str = "en") -> list[tuple[str, str]]:
    """(label, explanation) for every glossary term, in `lang`, thresholds taken from the config."""
    values = threshold_values()
    return [(t(f"gl.{name}", lang), t(f"help.{name}", lang, **values)) for name in GLOSSARY_TERMS]
