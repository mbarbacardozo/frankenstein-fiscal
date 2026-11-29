"""The cache script and the live Matcher build embedding text through the same
functions, and those functions call the same normalizer.

Validates: Requirements 17.15, 19.13, 27.3
"""
import importlib.util
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pytest

import src.matching as matching
import src.normalizer as normalizer
from src.models import CbsRow, WorkPackageRecord

pytestmark = pytest.mark.tier1

ROOT = Path(__file__).resolve().parents[2]


def _load_cache_script():
    spec = importlib.util.spec_from_file_location(
        "generate_caches_under_test", ROOT / "scripts" / "generate_caches.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def spy(monkeypatch):
    """Replace the normalizer in both modules that reference it with one spy."""
    calls = []
    original = normalizer.normalize

    def spy_normalize(text, *args, **kwargs):
        calls.append(text)
        return original(text, *args, **kwargs)

    monkeypatch.setattr(normalizer, "normalize", spy_normalize)
    monkeypatch.setattr(matching, "normalize", spy_normalize)
    return calls, spy_normalize


def _fake_embed(texts):
    rng = np.random.default_rng(0)
    return rng.random((len(texts), 4))


def test_script_uses_the_matcher_text_functions():
    script = _load_cache_script()
    assert script.package_embedding_text is matching.package_embedding_text
    assert script.item_embedding_text is matching.item_embedding_text


def test_text_functions_call_the_normalizer(spy):
    calls, _ = spy
    assert matching.package_embedding_text("Sold. de tuberia", "Inst. de END") != ""
    assert calls == ["Sold. de tuberia", "Inst. de END"]
    calls.clear()
    matching.item_embedding_text("Mov. de tierra")
    assert calls == ["Mov. de tierra"]


def test_cache_script_and_live_matcher_normalize_the_same_inputs(spy):
    calls, spy_normalize = spy
    script = _load_cache_script()
    assert matching.normalize is spy_normalize is normalizer.normalize

    wbs = [{"project_id": "P01", "wbs_code": "W1", "wbs_name": "Sold. de linea",
            "scope_description": "Inst. y END"}]
    cbs = [{"project_id": "P01", "code": "1.1", "description": "Tub. 8 pulgadas",
            "unit": "m"}]
    script.build_matches(wbs, cbs, _fake_embed)
    script_calls = sorted(calls)
    calls.clear()

    package = WorkPackageRecord("P01", "W1", "Sold. de linea", 100.0,
                                date(2026, 1, 1), date(2026, 2, 1), 0.0,
                                scope_description="Inst. y END")
    item = CbsRow("P01", "1.1", "1.", "item", "Tub. 8 pulgadas", "m", 1.0, 1.0, 1.0, id=1)
    matching.match_with_embeddings([item], [package], _fake_embed)
    live_calls = sorted(calls)

    assert script_calls == live_calls
    assert script_calls  # the spy was actually reached
