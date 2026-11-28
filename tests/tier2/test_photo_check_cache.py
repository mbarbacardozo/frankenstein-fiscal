"""Unit tests for the Output_Cache photo checks (task 2.5, Req 20.12, 20.14).

Skipped while task 2.3 is on hold: the cache must hold real Bedrock vision
output. The AI Visible_Progress is never compared with the metadata
`visible_progress` (human ground truth).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from src import config

ROOT = Path(__file__).resolve().parents[2]
PHOTO_CHECKS = ROOT / config.CACHE_DIR / "photo_checks.json"

pytestmark = pytest.mark.skipif(
    not PHOTO_CHECKS.is_file(),
    reason="task 2.3 on hold: needs real Bedrock vision output",
)


def _entries() -> list[dict]:
    """Flatten {project_id: {wbs_code: entry}}, {project_id: [entry]} or a list."""
    data = json.loads(PHOTO_CHECKS.read_text(encoding="utf-8"))
    out: list[dict] = []

    def walk(node):
        if isinstance(node, dict) and "visible_progress" in node:
            out.append(node)
        elif isinstance(node, dict):
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(data)
    return out


def _get(entry: dict, *names):
    for n in names:
        if n in entry:
            return entry[n]
    return None


def test_cache_has_entries():
    assert _entries()


def test_ai_visible_progress_present_and_in_range():
    for e in _entries():
        v = e["visible_progress"]
        assert isinstance(v, (int, float)) and not isinstance(v, bool)
        assert 0 <= v <= 100


def test_entries_carry_model_id():
    for e in _entries():
        assert isinstance(e.get("model_id"), str) and e["model_id"].strip()


def test_discrepancy_flag_matches_rule():
    from src.vision import is_discrepancy  # task 12.2

    for e in _entries():
        reported = _get(e, "reported_percent", "reported_progress")
        flag = _get(e, "discrepancy", "discrepancy_flagged", "is_discrepancy")
        assert reported is not None and flag is not None
        expected = is_discrepancy(reported, e["visible_progress"], config.DISCREPANCY_MARGIN)
        assert bool(flag) == bool(expected)
