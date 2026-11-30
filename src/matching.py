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
from typing import Callable, Iterable, Mapping, Optional, Sequence

from src import config
from src.models import Band, Candidate, CbsRow, MatchRecord, WorkPackageRecord
from src.normalizer import normalize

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


def package_embedding_text(name: str, scope_description: Optional[str]) -> str:
    """Embedding input of a Work_Package: normalized name, then normalized scope.

    The name alone is used when the scope is missing or blank. The only place
    that builds package embedding input (shared with scripts/generate_caches.py).
    """
    text = normalize(name or "")
    scope = normalize(scope_description or "")
    return f"{text}. {scope}" if scope else text


def item_embedding_text(description: str) -> str:
    """Embedding input of a Cost_Item: its normalized description."""
    return normalize(description or "")


def top_candidates(scores: Sequence[float], codes: Sequence[str],
                   k: int = 3) -> tuple[Candidate, ...]:
    """Top-k candidates by descending score (ties keep input order)."""
    order = sorted(range(len(codes)), key=lambda i: (-scores[i], i))[:k]
    return tuple(Candidate(codes[i], float(min(1.0, max(0.0, scores[i])))) for i in order)


@dataclass(frozen=True)
class AccuracyReport:
    n: int
    top1: float                   # share with top-1 == Ground_Truth (name plus scope)
    top3: float                   # share with Ground_Truth in the Top3_Candidates
    target: float                 # config.TOP3_ACCURACY_TARGET (0.85)
    meets_target: bool            # top3 >= target
    name_only_top1: float         # same measures, package text = normalized name only
    name_only_top3: float
    name_only_meets_target: bool  # name_only_top3 >= target


def _top1_top3(matches: Mapping[str, MatchRecord],
               ground_truth: Mapping[str, str]) -> tuple[int, float, float]:
    """(n, Top1, Top3) over keys present in both mappings; 0.0 when n is 0."""
    keys = [k for k in ground_truth if k in matches]
    n = len(keys)
    if n == 0:
        return 0, 0.0, 0.0
    hit1 = hit3 = 0
    for k in keys:
        truth = ground_truth[k]
        codes = [c.work_package_code for c in matches[k].candidates[:3]]
        if codes and codes[0] == truth:
            hit1 += 1
        if truth in codes:
            hit3 += 1
    return n, hit1 / n, hit3 / n


def compute_accuracy(matches: Mapping[str, MatchRecord],
                     ground_truth: Mapping[str, str],
                     name_only_matches: Mapping[str, MatchRecord]) -> AccuracyReport:
    """Top1 and Top3 against the ground truth, over keys present in both.

    `matches` use name plus scope package texts; `name_only_matches` come from
    matching against `package_embedding_text(name, None)`. The single accuracy
    implementation (cache script, Match page and tests call it).
    """
    target = config.TOP3_ACCURACY_TARGET
    n, top1, top3 = _top1_top3(matches, ground_truth)
    _, no_top1, no_top3 = _top1_top3(name_only_matches, ground_truth)
    return AccuracyReport(
        n=n, top1=top1, top3=top3, target=target,
        meets_target=n > 0 and top3 >= target,
        name_only_top1=no_top1, name_only_top3=no_top3,
        name_only_meets_target=n > 0 and no_top3 >= target,
    )


def _unmatched(cost_item_id: int, candidates: tuple[Candidate, ...] = ()) -> MatchRecord:
    return MatchRecord(cost_item_id=cost_item_id, work_package_code=None,
                       score=0.0, band="unmatched", manual=False,
                       candidates=candidates)


def _only_items(rows: Sequence) -> list:
    """Skip Chapter_Rows; plain CostItemRecords have no row_type and are items."""
    return [r for r in rows if getattr(r, "row_type", "item") == "item"]


def _merge_manual(computed: list[MatchRecord],
                  existing: Optional[Iterable[MatchRecord]]) -> list[MatchRecord]:
    """Replace computed rows by existing manual rows (Req 6.4)."""
    manual = {m.cost_item_id: m for m in (existing or []) if m.manual}
    if not manual:
        return computed
    return [manual.get(r.cost_item_id, r) for r in computed]


def _record_from_candidates(item_id: int,
                            cands: tuple[Candidate, ...]) -> MatchRecord:
    """One MatchRecord from Top3_Candidates; the top-1 is masked when Unmatched."""
    if not cands:
        return _unmatched(item_id)
    score = cands[0].score
    band = band_for_score(score)
    code = cands[0].work_package_code if band != "unmatched" else None
    return MatchRecord(item_id, code, score, band, False, cands)


def match_with_embeddings(
    cost_items: Sequence[CbsRow],
    packages: Sequence[WorkPackageRecord],
    embed: Callable[[list[str]], "object"],
    existing: Optional[Iterable[MatchRecord]] = None,
) -> list[MatchRecord]:
    """Cosine top-3 matcher. `embed` maps texts to a 2-D array of vectors.

    Returns exactly one MatchRecord per Cost_Item (Chapter_Rows are skipped),
    with Top3_Candidates. With no packages every item is Unmatched and `embed`
    is not called (Req 4.9).
    """
    items = _only_items(cost_items)
    if not items:
        return []
    if not packages:
        return _merge_manual([_unmatched(c.id) for c in items], existing)

    import numpy as np

    pkg_vecs = np.asarray(embed([package_embedding_text(p.wbs_name, p.scope_description)
                                 for p in packages]), dtype=float)
    item_vecs = np.asarray(embed([item_embedding_text(c.description) for c in items]),
                           dtype=float)

    def _norm(m):
        n = np.linalg.norm(m, axis=1, keepdims=True)
        n[n == 0] = 1.0
        return m / n

    sims = _norm(item_vecs) @ _norm(pkg_vecs).T
    codes = [p.wbs_code for p in packages]
    out = [_record_from_candidates(item.id, top_candidates(sims[i].tolist(), codes, 3))
           for i, item in enumerate(items)]
    return _merge_manual(out, existing)


def match_from_cache(
    project_key: str,
    cost_items: Sequence[CbsRow],
    packages: Sequence[WorkPackageRecord],
    cache_dir: str | Path | None = None,
    existing: Optional[Iterable[MatchRecord]] = None,
) -> MatchOutcome:
    """Read matches for a demo project from the Embedding_Cache.

    Expected matches.json: {project_id: [{"code", "description"?,
    "work_package_code", "score", "band"?, "candidates": [{"work_package_code",
    "score"}, ...]}, ...]}. Entries are linked to Cost_Items by cost_item_id,
    else by code, else by description. If the project entry is missing or does
    not cover every Cost_Item, matching is pending (Req 19.9). Entries without
    `candidates` fall back to a single candidate from the top-1 fields.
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

    dicts = [e for e in entries if isinstance(e, dict)]
    by_id = {e["cost_item_id"]: e for e in dicts if e.get("cost_item_id") is not None}
    by_code = {e["code"]: e for e in dicts if e.get("code") is not None}
    by_desc = {e["description"]: e for e in dicts if e.get("description") is not None}
    valid_codes = {p.wbs_code for p in packages}

    out: list[MatchRecord] = []
    for item in _only_items(cost_items):
        e = (by_id.get(item.id) or by_code.get(getattr(item, "code", None))
             or by_desc.get(item.description))
        if e is None:
            return MatchOutcome(pending=True, reason="cache_missing")
        try:
            raw = e.get("candidates")
            if not raw:
                raw = [{"work_package_code": e.get("work_package_code"),
                        "score": e.get("score", 0.0)}] if e.get("work_package_code") else []
            cands = tuple(
                Candidate(k["work_package_code"], float(min(1.0, max(0.0, float(k["score"])))))
                for k in raw if k["work_package_code"] in valid_codes)[:3]
        except (TypeError, ValueError, KeyError):
            return MatchOutcome(pending=True, reason="cache_missing")
        out.append(_record_from_candidates(item.id, cands))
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
    cost_items: Sequence[CbsRow],
    packages: Sequence[WorkPackageRecord],
    existing: Optional[Iterable[MatchRecord]] = None,
    model_loader: Optional[Callable[[], object]] = None,
) -> MatchOutcome:
    """Live matching for user uploads. A load failure yields a pending state.

    `model_loader` defaults to `load_embedding_model`, looked up at call time.
    """
    if not _only_items(cost_items) or not packages:
        # No model needed: nothing to embed or nothing to match against.
        return MatchOutcome(records=match_with_embeddings(
            cost_items, packages, embed=lambda t: [], existing=existing))
    try:
        model = (model_loader or load_embedding_model)()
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
    cost_items: Sequence[CbsRow],
    packages: Sequence[WorkPackageRecord],
    use_cache: bool,
    existing: Optional[Iterable[MatchRecord]] = None,
    cache_dir: str | Path | None = None,
) -> MatchOutcome:
    """Dispatch to the cache path (demo) or the live path (uploads)."""
    if use_cache:
        if not packages:
            return MatchOutcome(records=[_unmatched(c.id) for c in _only_items(cost_items)])
        return match_from_cache(project_key, cost_items, packages, cache_dir, existing)
    return match_live(cost_items, packages, existing)


# --- Persistence wiring (task 6.1) -----------------------------------------

class ReassignError(ValueError):
    """A manual reassignment was rejected. `reason` is a stable code for the UI:
    "unknown_item" or "other_project"."""

    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason


def run_matching(store, project_id: int, use_cache: bool,
                 model_loader: Optional[Callable[[], object]] = None) -> MatchOutcome:
    """Match every Cost_Item of a project and save the result in one transaction.

    `project_id` is the internal id. Manual matches are kept (Req 6.4). When
    the outcome is pending nothing is written. `model_loader` only replaces
    the Embedding_Model loader on the live path (tests).
    """
    from src import db

    project = db.get_project(store, project_id)
    rows = db.get_cbs_rows(store, project_id)
    packages = db.get_work_packages(store, project_id)
    existing = db.get_matches(store, project_id)
    if use_cache or model_loader is None:
        outcome = match_records(project.project_id, rows, packages, use_cache, existing)
    else:
        outcome = match_live(rows, packages, existing, model_loader)
    if not outcome.pending:
        db.save_matches(store, outcome.records)
    return outcome


def reassign_match(store, cost_item_id: int, wbs_code: str) -> MatchRecord:
    """Assign a Cost_Item to a Work_Package of its own project and mark it manual.

    Raises ReassignError for an unknown Cost_Item or a package of another
    project (Req 6.6). The score and band of the model are kept, Top3_Candidates
    are left unchanged, and the item keeps exactly one package (Req 6.8).
    """
    from src import db

    project_id = db.get_cost_item_project(store, cost_item_id)
    if project_id is None:
        raise ReassignError("unknown_item", "Cost item not found.")
    codes = {p.wbs_code for p in db.get_work_packages(store, project_id)}
    if wbs_code not in codes:
        raise ReassignError("other_project",
                            "Pick a work package of the same project as the cost item.")
    prior = next((m for m in db.get_matches(store, project_id)
                  if m.cost_item_id == cost_item_id), None)
    record = MatchRecord(
        cost_item_id=cost_item_id, work_package_code=wbs_code,
        score=prior.score if prior else 0.0,
        band=prior.band if prior else "unmatched",
        manual=True, candidates=(),
    )
    db.save_matches(store, [record])
    return record

