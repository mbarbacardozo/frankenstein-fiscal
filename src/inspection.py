"""Visual inspection service for page 4.
MODULE: inspection
PURPOSE: Demo photos of a project, the human ground truth of each (shown next to the AI value),
         and the call to `vision.analyze_photo`. No Streamlit import.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional
from src import db, vision
from src.models import PhotoCheckRecord, ProjectRecord, WorkPackageRecord
@dataclass(frozen=True)
class DemoPhoto:
    file: str
    path: Path
    project_id: str
    wbs_code: str
    description: str
    ground_truth: Optional[float]      # human visible_progress from the Photo_Metadata_File
    ai_generated: bool
    source: str
def demo_photos(project_id: Optional[str] = None) -> list[DemoPhoto]:
    """Demo_Photos listed in the Photo_Metadata_File whose image file exists."""
    out = []
    for m in vision.load_photo_metadata():
        if project_id is not None and str(m.get("project_id")) != project_id:
            continue
        path = vision.PHOTOS_DIR / str(m.get("file", ""))
        if not path.is_file():
            continue
        truth = vision.valid_progress(m.get("visible_progress"))
        out.append(DemoPhoto(str(m["file"]), path, str(m.get("project_id")), str(m.get("wbs_code")),
                             str(m.get("description", "")), truth, bool(m.get("ai_generated")),
                             str(m.get("source", ""))))
    return out
def photo_for_package(project_id: str, wbs_code: str) -> Optional[DemoPhoto]:
    return next((p for p in demo_photos(project_id) if p.wbs_code == wbs_code), None)
def run_check(store: Any, project: ProjectRecord, package: WorkPackageRecord, image: bytes, *,
              photo_name: str, demo_photo: Optional[DemoPhoto] = None,
              live: bool = False, language: str = "en") -> vision.PhotoCheck:
    """Analyze one photo. A Demo_Photo of a demo project reads the Output_Cache unless `live`."""
    use_cache = bool(demo_photo is not None and project.is_demo and not live)
    entry = vision.demo_cache_entry(project.project_id, package.wbs_code) if use_cache else None
    return vision.analyze_photo(
        store, package.id, image, reported_percent=package.percent_complete,
        wbs_code=package.wbs_code, wbs_name=package.wbs_name, scope=package.scope_description,
        photo_name=photo_name, cache_entry=entry, demo_mode=use_cache, language=language)
def package_checks(store: Any, project: ProjectRecord, package: WorkPackageRecord) -> list[PhotoCheckRecord]:
    """Stored checks of one package, newest first."""
    return db.get_photo_checks(store, project.id, work_package_id=package.id)

def shown_description(check: Any, project: ProjectRecord, package: WorkPackageRecord,
                      language: str) -> tuple[str, bool]:
    """(text, is_english_fallback) of a photo check description for the UI language.
    A cached check (PhotoCheck or stored record with source "cache") reads `description_es` from the
    Output_Cache; a live check keeps the language it was generated in (never marked as fallback)."""
    text = str(getattr(check, "description", "") or "")
    if language != "es" or getattr(check, "source", "") != "cache" or not text:
        return text, False
    entry = vision.demo_cache_entry(project.project_id, package.wbs_code)
    if not entry or str(entry.get("description", "")) != text:
        return text, False
    return vision.localized_description(entry, language)
