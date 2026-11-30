"""Task 2.3: the photo_checks section of the Output_Cache script (no network, fake vision call).
Requirements: 13.1, 20.12, 20.14, 20.15
"""
import importlib.util
import json
from pathlib import Path

import pytest

from src import db, vision

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "generate_output_cache_photo_test", ROOT / "scripts" / "generate_output_cache.py")
gen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gen)
METADATA = {(m["project_id"], m["wbs_code"]): m for m in vision.load_photo_metadata()}


@pytest.fixture(autouse=True)
def clean_registry():
    for sid in list(db._registry):
        db.close_store(sid)
    yield
    for sid in list(db._registry):
        db.close_store(sid)


def _ai(value):
    def analyze(image, target):
        assert image and target["path"].is_file()
        return vision.PhotoCheck("ok", target["reported_percent"], value(target), "AI says so",
                                 vision.is_discrepancy(target["reported_percent"], value(target)),
                                 provider="gemini", model_id="gemini-vision-test", source="llm")
    return analyze


def _run(tmp_path, analyze, **kw):
    return gen.generate_photo_checks(cache_dir=tmp_path, analyze=analyze, pause=0,
                                     out=lambda s: None, **kw)


def test_one_entry_per_demo_photo_with_provenance_and_label(tmp_path):
    data = json.loads(_run(tmp_path, _ai(lambda t: 42.0)).read_text(encoding="utf-8"))
    keys = {(p, c) for p, by in data.items() for c in by}
    assert keys == set(METADATA)
    assert db.entries_missing_provenance(data) == []
    for (p, c), e in ((k, data[k[0]][k[1]]) for k in keys):
        assert e["label"] == "Synthetic demo scenario"
        assert e["reported_percent"] == METADATA[(p, c)]["reported_progress"]
        assert e["discrepancy_flagged"] == vision.is_discrepancy(e["reported_percent"], 42.0)


def test_cached_value_is_the_model_output_never_the_metadata_value(tmp_path):
    # the fake model answers metadata + 1 so a copy of the metadata value would be detected
    def value(t):
        return float(METADATA[(t["project_id"], t["wbs_code"])]["visible_progress"]) + 1
    data = json.loads(_run(tmp_path, _ai(value)).read_text(encoding="utf-8"))
    for (p, c), meta in METADATA.items():
        assert data[p][c]["visible_progress"] == meta["visible_progress"] + 1


def test_resume_skips_valid_entries_and_force_redoes_them(tmp_path):
    _run(tmp_path, _ai(lambda t: 10.0))
    calls = []
    def counting(image, target):
        calls.append(target["wbs_code"])
        return _ai(lambda t: 10.0)(image, target)
    _run(tmp_path, counting)
    assert calls == []
    _run(tmp_path, counting, force=True)
    assert len(calls) == len(METADATA)
    assert gen.pending_photo_checks(cache_dir=tmp_path) == []


def test_quota_stops_cleanly_and_keeps_finished_entries(tmp_path):
    seen = []
    def quota_after_one(image, target):
        seen.append(target)
        if len(seen) > 1:
            return vision.PhotoCheck("rate_limit", target["reported_percent"], message="quota")
        return _ai(lambda t: 50.0)(image, target)
    with pytest.raises(gen.QuotaReached, match="1 of 4"):
        _run(tmp_path, quota_after_one)
    data = json.loads((tmp_path / "photo_checks.json").read_text(encoding="utf-8"))
    assert sum(len(v) for v in data.values()) == 1 and len(seen) == 2


def test_invalid_result_is_never_cached(tmp_path):
    def bad(image, target):
        return vision.PhotoCheck("invalid", target["reported_percent"], message="retry")
    with pytest.raises(gen.CacheError, match="No valid photo check"):
        _run(tmp_path, bad, attempts=1)
    data = json.loads((tmp_path / "photo_checks.json").read_text(encoding="utf-8"))
    assert data == {}


def test_status_flag_lists_missing_photo_checks_without_network(capsys):
    assert gen.main(["--section", "photo_checks", "--status"]) == 0
    assert "photo checks missing" in capsys.readouterr().out


def test_pause_below_the_minimum_is_refused():
    assert gen.main(["--section", "photo_checks", "--pause", "1"]) == 2
