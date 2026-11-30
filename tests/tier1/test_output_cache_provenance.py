"""Task 8.12: provider and model_id are recorded in every Output_Cache entry.
Requirements: 13.9, 20.12, 20.14
"""
import importlib.util
import json
from pathlib import Path
import pytest
from src import db, demo
ROOT = Path(__file__).resolve().parents[2]
def _script():
    spec = importlib.util.spec_from_file_location(
        "generate_output_cache_under_test", ROOT / "scripts" / "generate_output_cache.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
gen = _script()
def test_make_entry_requires_provider_and_model():
    ok = gen.make_entry("Texto.", "gemini", "gemini-2.5-flash")
    assert ok == {"text": "Texto.", "provider": "gemini", "model_id": "gemini-2.5-flash"}
    for provider, model in ((None, "m"), ("p", None), ("", "m"), ("p", "")):
        with pytest.raises(gen.CacheError):
            gen.make_entry("Texto.", provider, model)
    with pytest.raises(gen.CacheError):
        gen.make_entry("   ", "gemini", "gemini-2.5-flash")
def test_write_section_refuses_entries_without_provenance(tmp_path):
    bad = {"P01": {"es": {"text": "x", "provider": "gemini"}, "en": gen.make_entry("y", "g", "m")}}
    with pytest.raises(gen.CacheError, match="P01/es"):
        gen.write_section("diagnoses", bad, tmp_path)
    assert not (tmp_path / "diagnoses.json").exists()
def test_write_section_writes_valid_entries_and_keeps_fields(tmp_path):
    data = {"P01": {lang: gen.make_entry(f"t {lang}", "gemini", "gemini-2.5-flash") for lang in ("es", "en")}}
    path = gen.write_section("diagnoses", data, tmp_path)
    back = json.loads(path.read_text(encoding="utf-8"))
    assert back == data
    assert db.entries_missing_provenance(back) == []
def test_write_section_rejects_unknown_section(tmp_path):
    with pytest.raises(gen.CacheError):
        gen.write_section("nope", {}, tmp_path)
def test_entries_missing_provenance_covers_all_three_cache_layouts():
    entry = {"provider": "gemini", "model_id": "m"}
    diagnoses = {"P01": {"es": {"text": "a", **entry}, "en": {"text": "b"}}}
    photos = {"P03": {"3.1": {"visible_progress": 40, "description": "d", **entry}}}
    photos_bad = {"P03": [{"visible_progress": 40, "provider": "gemini"}]}
    reports = {"P01": {"en": {"markdown": "# r", "model_id": "m"}}}
    assert db.entries_missing_provenance(diagnoses) == ["P01/en"]
    assert db.entries_missing_provenance(photos) == []
    assert db.entries_missing_provenance(photos_bad) == ["P03[0]"]
    assert db.entries_missing_provenance(reports) == ["P01/en"]
    assert db.entries_missing_provenance({}) == []
def test_every_section_is_implemented_and_status_needs_no_network(capsys):
    """site_reports was the last section left (task 14.3); each one now answers --status."""
    assert set(gen.SECTIONS) == set(gen.SECTION_FILES) == set(gen.PENDING)
    assert gen.main(["--section", "site_reports", "--status"]) == 0
    assert "site reports" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        gen.main(["--section", "no_such_section"])
def test_loader_exposes_provenance_of_cached_entries(monkeypatch):
    entry = {"text": "t", "provider": "gemini", "model_id": "gemini-2.5-flash"}
    frozen = db._freeze({"P03": {"en": entry}})
    bundle = db.load_demo_bundle()
    fake = type(bundle)(status_date=bundle.status_date, projects=bundle.projects,
                        work_packages=bundle.work_packages, cost_items=bundle.cost_items,
                        caches={"diagnoses": frozen})
    monkeypatch.setattr(db, "_bundle", fake)
    assert demo.cached_output_provenance("diagnoses", "P03", "en") == ("gemini", "gemini-2.5-flash")
    assert demo.cached_output_provenance("diagnoses", "P03", "es") is None
    assert demo.cached_output_provenance("photo_checks", "P03") is None
def test_every_shipped_cache_entry_records_provider_and_model():
    caches = db.load_demo_bundle().caches
    for section in ("diagnoses", "photo_checks", "site_reports"):
        if section in caches:
            assert db.entries_missing_provenance(caches[section]) == [], section
