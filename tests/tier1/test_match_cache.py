"""Unit tests for the Embedding_Cache and match cache (task 2.5).

Requirements: 17.11, 19.12, 4.3, 4.5. The accuracy figures are cross-checked
against ground_truth.csv; Top3 below the target is an expected failure that
reports the measured value (spec A9), the target is never lowered.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from src import config
from src.matching import band_for_score

ROOT = Path(__file__).resolve().parents[2]
SYN = ROOT / config.SYNTHETIC_DIR
CACHE = ROOT / config.CACHE_DIR


def _csv(name: str) -> list[dict]:
    with open(SYN / name, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


@pytest.fixture(scope="module")
def matches() -> dict:
    return json.loads((CACHE / "matches.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def items() -> list[tuple[str, str]]:
    """(project_id, code) of every Cost_Item (Chapter_Rows have an empty unit)."""
    return [(r["project_id"], r["code"]) for r in _csv("cbs.csv") if r["unit"].strip()]


@pytest.fixture(scope="module")
def packages() -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for r in _csv("wbs.csv"):
        out.setdefault(r["project_id"], set()).add(r["wbs_code"])
    return out


def test_embedding_cache_files_exist():
    assert (CACHE / "embeddings.npz").is_file()
    assert (CACHE / "matches.json").is_file()


def test_one_record_per_cost_item(matches, items):
    cached = [(p, r["code"]) for p, recs in matches.items() for r in recs]
    assert len(cached) == len(set(cached)), "duplicate match records"
    assert sorted(cached) == sorted(items)


def test_candidates_descending_with_top1_first(matches, packages):
    for pid, recs in matches.items():
        for r in recs:
            cands = r["candidates"]
            where = f"{pid}/{r['code']}"
            assert 1 <= len(cands) <= min(3, len(packages[pid])), where
            scores = [c["score"] for c in cands]
            assert scores == sorted(scores, reverse=True), where
            assert len({c["work_package_code"] for c in cands}) == len(cands), where
            assert all(c["work_package_code"] in packages[pid] for c in cands), where
            # first candidate is the top-1; its score is the Match_Score
            assert cands[0]["score"] == r["score"], where
            if r["work_package_code"] is not None:
                assert cands[0]["work_package_code"] == r["work_package_code"], where


def test_cached_band_equals_band_for_score(matches):
    for pid, recs in matches.items():
        for r in recs:
            assert r["band"] == band_for_score(r["score"]), f"{pid}/{r['code']}"
            # an Unmatched record carries no package code
            assert (r["work_package_code"] is None) == (r["band"] == "unmatched")


def _recompute() -> tuple[int, float, float]:
    truth = {(r["project_id"], r["code"]): r["wbs_code"] for r in _csv("ground_truth.csv")}
    m = json.loads((CACHE / "matches.json").read_text(encoding="utf-8"))
    cands = {(p, r["code"]): [c["work_package_code"] for c in r["candidates"][:3]]
             for p, recs in m.items() for r in recs}
    keys = [k for k in truth if k in cands]
    n = len(keys)
    top1 = sum(1 for k in keys if cands[k] and cands[k][0] == truth[k]) / n
    top3 = sum(1 for k in keys if truth[k] in cands[k]) / n
    return n, top1, top3


def test_ground_truth_covers_cached_items(matches):
    truth = {(r["project_id"], r["code"]) for r in _csv("ground_truth.csv")}
    cached = {(p, r["code"]) for p, recs in matches.items() for r in recs}
    assert cached == truth


def test_accuracy_json_matches_recomputation():
    acc = json.loads((CACHE / "accuracy.json").read_text(encoding="utf-8"))
    n, top1, top3 = _recompute()
    assert acc["n"] == n
    assert acc["top1"] == pytest.approx(top1, abs=1e-9)
    assert acc["top3"] == pytest.approx(top3, abs=1e-9)
    assert acc["target"] == config.TOP3_ACCURACY_TARGET
    assert acc["meets_target"] == (top3 >= config.TOP3_ACCURACY_TARGET)


def test_top3_meets_target_reported_honestly():
    n, top1, top3 = _recompute()
    if top3 < config.TOP3_ACCURACY_TARGET:
        pytest.xfail(f"measured Top3 {top3:.4f} (Top1 {top1:.4f}, n={n}) is below "
                     f"the {config.TOP3_ACCURACY_TARGET:.2f} target (spec A9)")
    assert top3 >= config.TOP3_ACCURACY_TARGET
