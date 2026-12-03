"""Threshold_Config: single source of truth for tunable values.

No secrets and no absolute paths live here. LLM credentials are read
elsewhere, only from environment variables or Streamlit secrets.
"""
from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

# --- Project_State thresholds (see design: classify_state) ---
ALIVE_THRESHOLD: float = 0.95      # min(CPI, SPI) >= this -> healthy side
ZOMBIE_THRESHOLD: float = 0.85     # below ALIVE but >= this -> zombie
EAC_OVERRUN_RATIO: float = 1.15    # EAC / BAC above this -> flatline

# --- Variance alerts (src/alerts.py). Control thresholds of this app, configurable; not PMI-mandated values. ---
# Gap = actual % - planned % at the Status_Date, in percentage points (negative = behind plan).
ALERT_WATCH_GAP_POINTS: float = 5.0        # behind plan by this many points or more -> Watch
ALERT_CRITICAL_GAP_POINTS: float = 10.0    # behind plan by this many points or more -> Critical
ALERT_AHEAD_GAP_POINTS: float = 10.0       # ahead of plan by this many points or more -> verify reported progress
# The index limits and the EAC limit reuse the Project_State rules, so alerts never contradict the states:
# a Zombie is at least Watch (min(CPI, SPI) < ALIVE_THRESHOLD), a Flatline is always Critical
# (min(CPI, SPI) < ZOMBIE_THRESHOLD, or EAC above EAC_OVERRUN_RATIO x BAC).
ALERT_WATCH_INDEX: float = ALIVE_THRESHOLD
ALERT_CRITICAL_INDEX: float = ZOMBIE_THRESHOLD
ALERT_EAC_CRITICAL_RATIO: float = EAC_OVERRUN_RATIO

# --- Matcher confidence band limits ---
BAND_HIGH_LIMIT: float = 0.80      # score >= this -> "high"
BAND_REVIEW_LIMIT: float = 0.60    # score >= this (and < high) -> "review"; below -> "unmatched"

# --- Vision discrepancy margin (percentage points) ---
DISCREPANCY_MARGIN: float = 15.0

# --- Live LLM call protection ---
SESSION_RATE_LIMIT: int = 10       # max live LLM calls per session

# --- Fiscal Fantasma chat (spec task 20) ---
CHAT_ENABLED: bool = True          # False hides every chat entry point; nothing else changes
CHAT_MAX_QUESTION_CHARS: int = 300
CHAT_MAX_HISTORY_PAIRS: int = 6    # question/answer pairs kept in the session and sent to the LLM
CHAT_MAX_TOKENS: int = 350
# --- Footer: license name shown on every page (must match the LICENSE file) ---
LICENSE_NAME: str = "AGPL-3.0"
# --- Session store ---
MAX_SESSIONS: int = 20
SESSION_TTL_SECONDS: int = 1800
SESSION_DB_MODE: str = "memory"    # "memory" (default) or "file"

# --- Embeddings (local, CPU, never a paid API) ---
EMBEDDING_MODEL_NAME: str = "paraphrase-multilingual-MiniLM-L12-v2"

# --- LLM provider: "gemini" (default for now) or "bedrock" ---
# Override at run time with the LLM_PROVIDER environment variable or Streamlit secret.
LLM_PROVIDERS: tuple[str, ...] = ("bedrock", "gemini")
LLM_PROVIDER: str = "gemini"
# Amazon Bedrock (Converse API)
BEDROCK_TEXT_MODEL_ID: str = "amazon.nova-lite-v1:0"
BEDROCK_VISION_MODEL_ID: str = "amazon.nova-lite-v1:0"
BEDROCK_REGION_DEFAULT: str = "us-east-2"
# Google Gemini (google-genai SDK), multimodal Flash model for text and image input
# gemini-2.5-flash returned 404 NOT_FOUND for this API key on 2026-11-29; gemini-3.5-flash answers.
# 2026-11-30: gemini-3.5-flash free-tier quota exhausted (429); gemini-3.1-flash-lite answers and has its own quota.
GEMINI_TEXT_MODEL_ID: str = "gemini-3.1-flash-lite"
GEMINI_VISION_MODEL_ID: str = "gemini-3.1-flash-lite"
GEMINI_TIMEOUT_SECONDS: float = 60.0   # per request; the first failed run waited over 2 minutes
GEMINI_THINKING_BUDGET: int = 0       # thinking off: a thinking level made calls hit HTTP 504
DIAGNOSIS_MAX_TOKENS: int = 1024

# --- Exports (Req 43): version shown in the Traceability_Block and the time zone of the generation time ---
APP_VERSION: str = "1.0.0"
REPORT_TIMEZONE: str = "America/La_Paz"
# --- Dates ---
DEFAULT_STATUS_DATE: date = date(2026, 11, 30)

# --- Relative data locations (resolved by callers against the repo root) ---
SYNTHETIC_DIR: str = "data/synthetic"
CACHE_DIR: str = "data/synthetic/cache"
PHOTOS_DIR: str = "data/photos"

# --- Calendarized PV (see src/pv.py): linear | front_loaded | back_loaded | s_curve ---
PV_DISTRIBUTION: str = "s_curve"

# --- Matcher accuracy target (Top3_Accuracy). Reported, never lowered. ---
TOP3_ACCURACY_TARGET: float = 0.85


# --- Abbreviation list used by the Abbreviation_Normalizer ---
class ConfigError(ValueError):
    """Raised when the Threshold_Config holds an invalid value."""


@dataclass(frozen=True)
class AbbreviationEntry:
    abbr: str             # e.g. "Sold."
    expansion: str        # e.g. "soldadura"
    case_sensitive: bool  # True for "END"


ABBREVIATIONS: tuple[AbbreviationEntry, ...] = (
    AbbreviationEntry("Sold.", "soldadura", False),
    AbbreviationEntry("Mov.", "movimiento", False),
    AbbreviationEntry("Inst.", "instalacion", False),
    AbbreviationEntry("Tub.", "tuberia", False),
    AbbreviationEntry("END", "ensayos no destructivos", True),
    AbbreviationEntry("Ing.", "ingenieria", False),
)


def validate_abbreviations(entries: Sequence[AbbreviationEntry]) -> None:
    """Raise ConfigError naming the first entry whose expansion contains an
    abbreviation of the list as a whole token (keeps the normalizer idempotent)."""
    for entry in entries:
        for other in entries:
            flags = 0 if other.case_sensitive else re.IGNORECASE
            pattern = r"(?<!\w)" + re.escape(other.abbr) + r"(?!\w)"
            if re.search(pattern, entry.expansion, flags):
                raise ConfigError(
                    f"Abbreviation entry {entry.abbr!r}: its expansion "
                    f"{entry.expansion!r} contains the abbreviation {other.abbr!r}"
                )


validate_abbreviations(ABBREVIATIONS)
