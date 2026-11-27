"""Matcher: assigns each Cost_Item to a Work_Package (CBS -> WBS).

The core works on in-memory records, so it does not touch the Data_Store.
Callers read records through `src/db.py` and save the returned MatchRecords.

Two paths:
- cache path (demo projects): reads matches.json from the Embedding_Cache and
  never imports sentence_transformers (Req 19.2).
- live path (user uploads): lazy, CPU-only Embedding_Model (Req 19.4, 19.5).
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Optional, Sequence

from src import config
from src.models import Band, CostItemRecord, MatchRecord, WorkPackageRecord

logger = logging.getLogger(__name__)

MATCHES_FILE = "matches.json"


@dataclass
class MatchOutcome:
    """Result of a matching run. `pending` means no matches were produced."""
    records: list[MatchRecord] = field(default_factory=list)
    pending: bool = False
    reason: str = ""  # "", "cache_missing" or "model_unavailable"


def band_for_score(score: float) -> Band:
    """Map a Match_Score to a Confidence_Band using Threshold_Config."""
    if score >= config.BAND_HIGH_LIMIT:
        return "high"
    if score >= config.BAND_REVIEW_LIMIT:
        return "review"
    return "unmatched"


def _unmatched(cost_item_id: int) -> MatchRecord:
    return MatchRecord(cost_item_id=cost_item_id, work_package_code=None,
                       score=0.0, band="unmatched", manual=False)


def _merge_manual(computed: list[MatchRecord],
                  existing: Optional[Iterable[MatchRecord]]) -> list[MatchRecord]:
    """Replace computed rows by existing manual rows (Req 6.4)."""
    manual = {m.cost_item_id: m for m in (existing or []) if m.manual}
    if not manual:
        return computed
    return [manual.get(r.cost_item_id, r) for r in computed]


def match_with_embeddings(
    cost_items: Sequence[CostItemRecord],
    packages: Sequence[WorkPackageRecord],
    embed: Callable[[list[str]], "object"],
    existing: Optional[Iterable[MatchRecord]] = None,
) -> list[MatchRecord]:
    """Cosine top-1 matcher. `embed` maps texts to a 2-D array of vectors.

    Returns exactly one MatchRecord per Cost_Item. With no packages every
    item is Unmatched and `embed` is not called (Req 4.9).
    """
    if not cost_items:
        return []
    if not packages:
        return _merge_manual([_unmatched(c.id) for c in cost_items], existing)

    import numpy as np

    pkg_vecs = np.asarray(embed([p.wbs_name for p in packages]), dtype=float)
    item_vecs = np.asarray(embed([c.description for c in cost_items]), dtype=float)

    def _norm(m):
        n = np.linalg.norm(m, axis=1, keepdims=True)
        n[n == 0] = 1.0
        return m / n

    sims = _norm(item_vecs) @ _norm(pkg_vecs).T
    out: list[MatchRecord] = []
    for i, item in enumerate(cost_items):
        j = int(np.argmax(sims[i]))
        score = float(min(1.0, max(0.0, sims[i, j])))
        band = band_for_score(score)
        code = packages[j].wbs_code if band != "unmatched" else None
        out.append(MatchRecord(item.id, code, score, band, False))
    return _merge_manual(out, existing)


def match_from_cache(
    project_key: str,
    cost_items: Sequence[CostItemRecord],
    packages: Sequence[WorkPackageRecord],
    cache_dir: str | Path | None = None,
    existing: Optional[Iterable[MatchRecord]] = None,
) -> MatchOutcome:
    """Read matches for a demo project from the Embedding_Cache.

    Expected matches.json: {project_id: [{"cost_item_id"?, "description"?,
    "work_package_code", "score", "band"?}, ...]}. Entries are linked to
    Cost_Items by cost_item_id, else by description. If the project entry is
    missing or does not cover every Cost_Item, matching is pending (Req 19.9).
    Never imports sentence_transformers.
    """
    path = Path(cache_dir or config.CACHE_DIR) / MATCHES_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        entries = data[project_key]
    except (OSError, ValueError, KeyError, TypeError):
        return MatchOutcome(pending=True, reason="cache_missing")
    if not isinstance(entries, list):
        return MatchOutcome(pending=True, reason="cache_missing")

    by_id = {e["cost_item_id"]: e for e in entries
             if isinstance(e, dict) and e.get("cost_item_id") is not None}
    by_desc = {e["description"]: e for e in entries
               if isinstance(e, dict) and e.get("description") is not None}
    valid_codes = {p.wbs_code for p in packages}

    out: list[MatchRecord] = []
    for item in cost_items:
        e = by_id.get(item.id) or by_desc.get(item.description)
        if e is None:
            return MatchOutcome(pending=True, reason="cache_missing")
        try:
            score = float(min(1.0, max(0.0, float(e.get("score", 0.0)))))
        except (TypeError, ValueError):
            return MatchOutcome(pending=True, reason="cache_missing")
        code = e.get("work_package_code")
        band = band_for_score(score)
        if band == "unmatched" or code not in valid_codes:
            code, band = None, "unmatched"
        out.append(MatchRecord(item.id, code, score, band, False))
    return MatchOutcome(records=_merge_manual(out, existing))


def load_embedding_model():
    """Lazy CPU Embedding_Model, cached for the process via st.cache_resource.

    Imports sentence_transformers and streamlit only when called (Req 19.4).
    """
    import streamlit as st

    @st.cache_resource(show_spinner=False)
    def _load(name: str):
        from sentence_transformers import SentenceTransformer
        return SentenceTransformer(name, device="cpu")

    return _load(config.EMBEDDING_MODEL_NAME)


def match_live(
    cost_items: Sequence[CostItemRecord],
    packages: Sequence[WorkPackageRecord],
    existing: Optional[Iterable[MatchRecord]] = None,
    model_loader: Callable[[], object] = load_embedding_model,
) -> MatchOutcome:
    """Live matching for user uploads. A load failure yields a pending state."""
    if not cost_items or not packages:
        # No model needed: nothing to embed or nothing to match against.
        return MatchOutcome(records=match_with_embeddings(
            cost_items, packages, embed=lambda t: [], existing=existing))
    try:
        model = model_loader()
    except Exception:  # model download/load problems must not crash the page
        logger.exception("Embedding_Model failed to load")
        return MatchOutcome(pending=True, reason="model_unavailable")

    def embed(texts: list[str]):
        return model.encode(texts, normalize_embeddings=True, show_progress_bar=False)

    try:
        return MatchOutcome(records=match_with_embeddings(
            cost_items, packages, embed, existing))
    except Exception:
        logger.exception("Embedding failed")
        return MatchOutcome(pending=True, reason="model_unavailable")


def match_records(
    project_key: str,
    cost_items: Sequence[CostItemRecord],
    packages: Sequence[WorkPackageRecord],
    use_cache: bool,
    existing: Optional[Iterable[MatchRecord]] = None,
    cache_dir: str | Path | None = None,
) -> MatchOutcome:
    """Dispatch to the cache path (demo) or the live path (uploads)."""
    if use_cache:
        if not packages:
            return MatchOutcome(records=[_unmatched(c.id) for c in cost_items])
        return match_from_cache(project_key, cost_items, packages, cache_dir, existing)
    return match_live(cost_items, packages, existing)
