"""Task 8.6: the diagnoses section of the Output_Cache script (no network, fake generator)
and the shipped diagnoses.json.
Requirements: 13.1, 13.7, 13.9
"""
import importlib.util
import json
from pathlib import Path
import pytest
from src import db, demo, detail, diagnosis as d
ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "generate_output_cache_diag_test", ROOT / "scripts" / "generate_output_cache.py")
gen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gen)
@pytest.fixture(autouse=True)
def clean_registry():
    for sid in list(db._registry):
        db.close_store(sid)
    yield
    for sid in list(db._registry):
        db.close_store(sid)
def _llm_result(context, language, key):
    return d.DiagnosisResult(d.template_diagnosis(context, language), "llm",
                             provider="gemini", model_id="gemini-test")
def _run(tmp_path, generate, **kw):
    return gen.generate_diagnoses(cache_dir=tmp_path, generate=generate, pause=0, out=lambda s: None, **kw)
def test_generates_es_and_en_for_the_ten_demo_projects(tmp_path):
    path = _run(tmp_path, _llm_result)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert len(data) == 10
    for entry_by_lang in data.values():
        assert set(entry_by_lang) == {"es", "en"}
        for e in entry_by_lang.values():
            assert e["provider"] == "gemini" and e["model_id"] == "gemini-test" and e["text"]
    assert db.entries_missing_provenance(data) == []
def test_template_fallback_is_never_cached_and_progress_is_saved(tmp_path):
    def flaky(context, language, key):
        if key == "P03" and language == "en":
            return d.DiagnosisResult("template", "template", notice="invalid_numbers", message="m")
        return _llm_result(context, language, key)
    with pytest.raises(gen.CacheError, match="P03/en"):
        _run(tmp_path, flaky)
    saved = json.loads((tmp_path / "diagnoses.json").read_text(encoding="utf-8"))
    assert "en" not in saved["P03"] and "es" in saved["P03"]
    assert len(saved) == 10
def test_fatal_notice_stops_at_once(tmp_path):
    calls = []
    def no_creds(context, language, key):
        calls.append(key)
        return d.DiagnosisResult("template", "template", notice="no_credentials", message="LLM credentials are missing.")
    with pytest.raises(gen.CacheError, match="no_credentials"):
        _run(tmp_path, no_creds)
    assert len(calls) == 1
def test_resume_keeps_existing_entries_and_force_regenerates(tmp_path):
    _run(tmp_path, _llm_result)
    calls = []
    def counting(context, language, key):
        calls.append((key, language))
        return _llm_result(context, language, key)
    _run(tmp_path, counting)
    assert calls == []                                   # everything already cached
    _run(tmp_path, counting, force=True)
    assert len(calls) == 20
def _failing(context, language, key):
    return d.DiagnosisResult("template", "template", notice="llm_failed", message="m")
def test_force_never_drops_existing_entries_when_calls_fail(tmp_path):
    _run(tmp_path, _llm_result)
    before = json.loads((tmp_path / "diagnoses.json").read_text(encoding="utf-8"))
    _run(tmp_path, _failing, force=True)            # every call fails: old entries count as done
    after = json.loads((tmp_path / "diagnoses.json").read_text(encoding="utf-8"))
    assert after == before
def test_stops_calling_after_consecutive_failures(tmp_path):
    calls = []
    def counting_fail(context, language, key):
        calls.append(key)
        return _failing(context, language, key)
    with pytest.raises(gen.CacheError):
        _run(tmp_path, counting_fail)
    assert len(calls) == gen.MAX_CONSECUTIVE_FAILURES * gen.ATTEMPTS
def test_transient_failure_is_retried(tmp_path):
    seen = {}
    def once_bad(context, language, key):
        seen[(key, language)] = seen.get((key, language), 0) + 1
        if key == "P01" and language == "es" and seen[(key, language)] == 1:
            return d.DiagnosisResult("template", "template", notice="llm_failed", message="m")
        return _llm_result(context, language, key)
    _run(tmp_path, once_bad)
    assert seen[("P01", "es")] == 2
# --- The shipped file (skipped until the real run has produced it) -------------------------
SHIPPED = ROOT / "data" / "synthetic" / "cache" / "diagnoses.json"
@pytest.mark.skipif(not SHIPPED.is_file(), reason="run scripts/generate_output_cache.py --section diagnoses")
def test_shipped_diagnoses_are_complete_validated_and_record_the_provider():
    data = json.loads(SHIPPED.read_text(encoding="utf-8"))
    store = db.get_store("shipped")[0]
    demo.load_demo_portfolio(store)
    projects = [p for p in db.list_projects(store) if p.is_demo]
    assert len(projects) == 10
    for p in projects:
        ctx = d.context_for_project(store, p)
        for lang in ("es", "en"):
            entry = data[p.project_id][lang]
            assert entry["provider"] and entry["model_id"]
            assert d.validate_numbers(entry["text"], ctx), (p.project_id, lang)
            assert len(entry["text"]) > 40
def test_demo_mode_serves_a_shipped_entry_with_its_provenance():
    if not SHIPPED.is_file():
        pytest.skip("diagnoses.json not generated yet")
    store = db.get_store("shipped2")[0]
    demo.load_demo_portfolio(store)
    p = detail.find_project(store, "P03")
    result = d.generate_diagnosis(d.context_for_project(store, p), "en", project_key="P03", demo_mode=True)
    assert result.source == "cache" and result.provider and result.model_id
# --- Resumable, rate-limit aware generation -------------------------------------------------
def test_quota_error_stops_cleanly_saves_progress_and_reports_remaining(tmp_path):
    calls = []
    def quota_after_three(context, language, key):
        calls.append((key, language))
        if len(calls) > 3:
            return d.DiagnosisResult("template", "template", notice="quota", message="429")
        return _llm_result(context, language, key)
    with pytest.raises(gen.QuotaReached, match="17 remain"):
        _run(tmp_path, quota_after_three)
    assert len(calls) == 4                              # no call after the quota error
    saved = json.loads((tmp_path / "diagnoses.json").read_text(encoding="utf-8"))
    assert sum(len(v) for v in saved.values()) == 3

def test_resume_generates_only_missing_pairs(tmp_path):
    def quota_after_three(context, language, key):
        if key != "P01" and not (key == "P02" and language == "es"):
            return d.DiagnosisResult("template", "template", notice="quota", message="429")
        return _llm_result(context, language, key)
    with pytest.raises(gen.QuotaReached):
        _run(tmp_path, quota_after_three)
    calls = []
    def counting(context, language, key):
        calls.append((key, language))
        return _llm_result(context, language, key)
    _run(tmp_path, counting)
    assert len(calls) == 17 and ("P01", "es") not in calls and ("P02", "es") not in calls

def test_entry_that_fails_validation_is_regenerated(tmp_path):
    _run(tmp_path, _llm_result)
    path = tmp_path / "diagnoses.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["P01"]["en"]["text"] = "Budget at completion is USD 999,999,999 and CPI is 7.77."
    path.write_text(json.dumps(data), encoding="utf-8")
    assert gen.pending_diagnoses(cache_dir=tmp_path) == ["P01/en"]
    calls = []
    def counting(context, language, key):
        calls.append((key, language))
        return _llm_result(context, language, key)
    _run(tmp_path, counting)
    assert calls == [("P01", "en")]

def test_calls_are_spaced_by_the_pause(tmp_path, monkeypatch):
    sleeps = []
    monkeypatch.setattr(gen.time, "sleep", sleeps.append)
    gen.generate_diagnoses(cache_dir=tmp_path, generate=_llm_result, out=lambda s: None)
    assert len(sleeps) == 19 and min(sleeps) >= 15
    assert gen.MIN_PAUSE_SECONDS >= 15

def test_cli_rejects_a_pause_below_the_minimum(capsys):
    assert gen.main(["--section", "diagnoses", "--pause", "5"]) == 2
    assert "at least" in capsys.readouterr().err

def test_status_lists_missing_pairs_without_calling_the_provider(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(gen, "CACHE_DIR", tmp_path)
    assert len(gen.pending_diagnoses(cache_dir=tmp_path)) == 20
