"""Threshold_Config: single source of truth for tunable values.

No secrets and no absolute paths live here. LLM credentials are read
elsewhere, only from environment variables or Streamlit secrets.
"""
from __future__ import annotations

from datetime import date

# --- Project_State thresholds (see design: classify_state) ---
ALIVE_THRESHOLD: float = 0.95      # min(CPI, SPI) >= this -> healthy side
ZOMBIE_THRESHOLD: float = 0.85     # below ALIVE but >= this -> zombie
EAC_OVERRUN_RATIO: float = 1.15    # EAC / BAC above this -> flatline

# --- Matcher confidence band limits ---
BAND_HIGH_LIMIT: float = 0.80      # score >= this -> "high"
BAND_REVIEW_LIMIT: float = 0.60    # score >= this (and < high) -> "review"; below -> "unmatched"

# --- Vision discrepancy margin (percentage points) ---
DISCREPANCY_MARGIN: float = 15.0

# --- Live LLM call protection ---
SESSION_RATE_LIMIT: int = 10       # max live LLM calls per session

# --- Session store ---
MAX_SESSIONS: int = 20
SESSION_TTL_SECONDS: int = 1800
SESSION_DB_MODE: str = "memory"    # "memory" (default) or "file"

# --- Embeddings (local, CPU, never a paid API) ---
EMBEDDING_MODEL_NAME: str = "paraphrase-multilingual-MiniLM-L12-v2"

# --- LLM provider (Amazon Bedrock, Converse API) ---
LLM_PROVIDER: str = "bedrock"
BEDROCK_TEXT_MODEL_ID: str = "anthropic.claude-3-haiku-20240307-v1:0"
BEDROCK_VISION_MODEL_ID: str = "anthropic.claude-3-haiku-20240307-v1:0"

# --- Dates ---
DEFAULT_STATUS_DATE: date = date(2026, 11, 30)

# --- Relative data locations (resolved by callers against the repo root) ---
SYNTHETIC_DIR: str = "data/synthetic"
CACHE_DIR: str = "data/synthetic/cache"
PHOTOS_DIR: str = "data/photos"
