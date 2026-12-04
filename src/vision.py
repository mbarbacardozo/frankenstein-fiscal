"""Vision_Analyzer: field photo against reported progress.

MODULE: vision
PURPOSE: The discrepancy rule (Req 20.4, 20.5, 20.13), the vision prompt and the
         photo check of one Work_Package, live through `llm.analyze_image` or from
         the Output_Cache in Demo_Mode. A photo result is evidence only: nothing
         here changes a percent complete or a cost value (Req 20.8).
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Mapping, Optional

from src import config

ROOT = Path(__file__).resolve().parent.parent
PHOTOS_DIR = ROOT / config.PHOTOS_DIR
METADATA_FILE = PHOTOS_DIR / "metadata.json"
SUPPORTED_FORMATS = ("jpeg", "png")
DEMO_LABEL = "Synthetic demo scenario"


def is_discrepancy(reported_percent: float, visible_progress: float,
                   margin: float = config.DISCREPANCY_MARGIN) -> bool:
    """True when the visible progress is more than `margin` points below the reported percent."""
    return (float(reported_percent) - float(visible_progress)) > float(margin)


def valid_progress(value: Any) -> Optional[float]:
    """The value as a float when it is a number from 0 to 100, else None (Req 20.11)."""
    if isinstance(value, bool):
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if v != v or v < 0 or v > 100:
        return None
    return v


def image_format(data: bytes) -> Optional[str]:
    """"jpeg" or "png" from the file signature; None for anything else (Req 20.10)."""
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    return None


def build_prompt(wbs_code: str, wbs_name: str, scope: str = "", language: str = "en") -> str:
    """Vision instruction. The reported percent is never sent, so it cannot anchor the estimate.
    `language` ("en" or "es") only sets the language of the one-sentence description."""
    scope_line = f" Scope: {scope}." if scope else ""
    lang_line = (" Write the description in Spanish." if language == "es"
                 else " Write the description in English.")
    return (
        "You are a construction inspector for an oil and gas capital project. Look at this field "
        f"photo of work package {wbs_code} \"{wbs_name}\".{scope_line} Describe in one sentence "
        "the progress you can see (for example: open trench without pipe, pipe laid, welds "
        "visible, backfill done) and estimate the visible percent complete of this work package "
        "from 0 to 100, judging only what the photo shows." + lang_line
    )


def load_photo_metadata(path: Path = METADATA_FILE) -> list[dict]:
    """The Photo_Metadata_File as a list of dicts; empty when the file is missing or malformed."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [dict(d) for d in data if isinstance(d, dict)] if isinstance(data, list) else []


@dataclass
class PhotoCheck:
    """Result of one photo check. `status` "ok" carries a valid AI Visible_Progress."""

    status: Literal["ok", "invalid", "unsupported", "failed", "rate_limit", "no_credentials", "missing"]
    reported_percent: Optional[float] = None
    visible_progress: Optional[float] = None
    description: str = ""
    discrepancy: bool = False
    provider: Optional[str] = None
    model_id: Optional[str] = None
    source: Literal["llm", "cache", "none"] = "none"
    message: str = ""

    @property
    def ok(self) -> bool:
        return self.status == "ok"

    @property
    def difference(self) -> Optional[float]:
        """Reported minus visible, in percentage points."""
        if self.reported_percent is None or self.visible_progress is None:
            return None
        return self.reported_percent - self.visible_progress


MSG_RETRY = "The photo check did not give a usable result. Try again in a moment."
MSG_UNSUPPORTED = "This photo format is not supported. Upload a JPG or PNG file and try again."
MSG_FAILED = "The photo check service did not answer. The photo is kept; retry the check later."
MSG_RATE_LIMIT = "The live call limit for this session was reached. The photo is kept; retry in a new session."
MSG_NO_CREDENTIALS = "Live photo checks need LLM credentials. The photo is kept; demo photos use the cached result."
MSG_CACHE_MISSING = ("The precomputed photo check is missing. Run "
                     "`python scripts/generate_output_cache.py --section photo_checks` to create it.")


def check_photo_live(image_bytes: bytes, reported_percent: float, wbs_code: str, wbs_name: str,
                     scope: str = "", margin: float = config.DISCREPANCY_MARGIN,
                     language: str = "en") -> PhotoCheck:
    """One live vision call. Never raises for provider or format problems; never writes anything."""
    from src import llm

    reported = float(reported_percent)
    if image_format(image_bytes) is None:
        return PhotoCheck("unsupported", reported, message=MSG_UNSUPPORTED)
    try:
        result = llm.analyze_image(image_bytes, build_prompt(wbs_code, wbs_name, scope, language))
    except llm.LLMRateLimitError:
        return PhotoCheck("rate_limit", reported, message=MSG_RATE_LIMIT)
    except llm.LLMCredentialsMissingError:
        return PhotoCheck("no_credentials", reported, message=MSG_NO_CREDENTIALS)
    except llm.LLMQuotaError:
        return PhotoCheck("rate_limit", reported, message=llm.MSG_QUOTA)
    except llm.LLMCallError:
        return PhotoCheck("failed", reported, message=MSG_FAILED)
    except llm.LLMError:
        return PhotoCheck("failed", reported, message=MSG_FAILED)
    visible = valid_progress(result.visible_progress)
    if visible is None:
        return PhotoCheck("invalid", reported, message=MSG_RETRY)
    return PhotoCheck("ok", reported, visible, result.description,
                      is_discrepancy(reported, visible, margin),
                      provider=result.provider, model_id=result.model_id, source="llm")


def localized_description(entry: Optional[Mapping[str, Any]], language: str) -> tuple[str, bool]:
    """(description, is_english_fallback) of one cache entry for the UI language.
    Spanish uses `description_es` when present; otherwise the English text is returned with True."""
    if not entry:
        return "", False
    english = str(entry.get("description", ""))
    if language == "es":
        spanish = str(entry.get("description_es") or "").strip()
        if spanish:
            return spanish, False
        return english, bool(english)
    return english, False
def check_from_cache_entry(entry: Optional[Mapping[str, Any]], reported_percent: float,
                           margin: float = config.DISCREPANCY_MARGIN) -> PhotoCheck:
    """Photo check from one Output_Cache entry. The flag is recomputed from the AI value."""
    reported = float(reported_percent)
    if not entry:
        return PhotoCheck("missing", reported, message=MSG_CACHE_MISSING)
    visible = valid_progress(entry.get("visible_progress"))
    if visible is None or not entry.get("model_id") or not entry.get("provider"):
        return PhotoCheck("missing", reported, message=MSG_CACHE_MISSING)
    return PhotoCheck("ok", reported, visible, str(entry.get("description", "")),
                      is_discrepancy(reported, visible, margin), provider=str(entry["provider"]),
                      model_id=str(entry["model_id"]), source="cache")
def demo_cache_entry(project_key: str, wbs_code: str) -> Optional[Mapping[str, Any]]:
    """Output_Cache photo check of a Demo_Photo, or None when the cache has no entry."""
    from src import db
    try:
        caches = db.load_demo_bundle().caches
    except FileNotFoundError:
        return None
    section = caches.get("photo_checks") or {}
    try:
        entry = section[project_key][wbs_code]
    except (KeyError, TypeError):
        return None
    return entry if hasattr(entry, "get") else None
def analyze_photo(store: Any, work_package_id: int, image_bytes: bytes, *,
                  reported_percent: float, wbs_code: str, wbs_name: str, scope: str = "",
                  photo_name: Optional[str] = None, progress_report_id: Optional[int] = None,
                  cache_entry: Optional[Mapping[str, Any]] = None, demo_mode: bool = False,
                  margin: float = config.DISCREPANCY_MARGIN, language: str = "en") -> PhotoCheck:
    """Check one photo of a Work_Package and store the result as a photo check.
    Demo_Mode with a cache entry reads the Output_Cache (no live call). Otherwise one live call
    runs. A valid result is stored with its provider and model id; an unsupported format,
    an out-of-range answer or a provider failure is stored as a pending check that keeps the
    photo, and the returned `message` says how to retry. Percent complete and costs are never
    touched here (Req 20.8).
    """
    from src import db
    from src.models import PhotoCheckRecord
    if demo_mode and cache_entry is not None:
        check = check_from_cache_entry(cache_entry, reported_percent, margin)
    elif demo_mode:
        check = PhotoCheck("missing", float(reported_percent), message=MSG_CACHE_MISSING)
    else:
        check = check_photo_live(image_bytes, reported_percent, wbs_code, wbs_name, scope, margin, language)
    common = dict(progress_report_id=progress_report_id,
                  work_package_id=None if progress_report_id is not None else work_package_id,
                  photo_path=photo_name, photo_data=image_bytes)
    if check.ok:
        db.save_photo_check(store, PhotoCheckRecord(
            reported_percent=check.reported_percent, visible_progress=check.visible_progress,
            description=check.description, discrepancy_flagged=check.discrepancy,
            model_id=check.model_id, provider=check.provider, source=check.source, **common))
    elif check.status in ("unsupported", "invalid", "failed", "rate_limit", "no_credentials"):
        db.mark_photo_check_pending(store, reported_percent=check.reported_percent, **common)
    return check
