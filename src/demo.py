"""Demo loader: copies the bundled Demo_Portfolio into a session store.

MODULE: demo
PURPOSE: One-click demo load (Req 2). Reads data/synthetic/ and its caches,
         never loads the Embedding_Model (Req 2.3, 19.3).
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from src import config, db

_REPO_ROOT = Path(__file__).resolve().parent.parent

MSG_MISSING_DATA = (
    "The demo data is not here yet. Run `python scripts/generate_synthetic.py` "
    "and load the demo again."
)
MSG_PHOTO_MISSING = (
    "A demo photo or its metadata entry is missing. The rest of the portfolio was "
    "loaded. Add the photo to `data/photos/` and list it in `data/photos/metadata.json`."
)


@dataclass
class DemoLoadResult:
    ok: bool
    projects_loaded: int = 0
    error: str = ""                 # message for the user when ok is False
    warnings: list[str] = field(default_factory=list)


def photo_warnings(root: Optional[Path] = None) -> list[str]:
    """Messages for a missing metadata file, entry or photo file (Req 2.8)."""
    base = (root or _REPO_ROOT) / config.PHOTOS_DIR
    meta = base / "metadata.json"
    try:
        entries = json.loads(meta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [MSG_PHOTO_MISSING]
    if not isinstance(entries, list) or not entries:
        return [MSG_PHOTO_MISSING]
    for e in entries:
        if (not isinstance(e, dict) or not e.get("file") or not e.get("project_id")
                or not e.get("wbs_code") or not (base / str(e["file"])).is_file()):
            return [MSG_PHOTO_MISSING]
    return []


def load_demo_portfolio(store: db.SessionStore) -> DemoLoadResult:
    """Replace the demo projects of this session with the bundled originals.

    Non-demo projects are kept (Req 2.5). Matches and Top3_Candidates come
    from the Embedding_Cache; the Embedding_Model is never loaded.
    """
    try:
        bundle = db.load_demo_bundle()
    except db.DemoDataMissingError:
        return DemoLoadResult(ok=False, error=MSG_MISSING_DATA)
    except (OSError, ValueError, KeyError):
        return DemoLoadResult(ok=False, error=MSG_MISSING_DATA)
    db.seed_demo(store, bundle)
    loaded = sum(1 for p in db.list_projects(store) if p.is_demo)
    return DemoLoadResult(ok=True, projects_loaded=loaded, warnings=photo_warnings())


def cached_output_provenance(section: str, *path: str) -> Optional[tuple[str, str]]:
    """(provider, model_id) of one Output_Cache entry, or None when the entry or the
    fields are missing. `section` is "diagnoses", "photo_checks" or "site_reports";
    `path` walks the nested keys, e.g. ("P03", "en"). The UI shows the pair next to
    the "Precomputed demo output" label (Req 13.9).
    """
    try:
        node: Any = db.load_demo_bundle().caches[section]
        for key in path:
            node = node[key]
    except (db.DemoDataMissingError, OSError, ValueError, KeyError, TypeError, IndexError):
        return None
    return db.output_provenance(node)
def demo_accuracy() -> Optional[dict[str, Any]]:
    """Measured accuracy figures of the bundled cache (accuracy.json), or None."""
    try:
        acc = db.load_demo_bundle().caches.get("accuracy")
    except (db.DemoDataMissingError, OSError, ValueError, KeyError):
        return None
    return dict(acc) if acc else None
