"""Photo check descriptions follow the UI language; cached numbers never change.
MODULE: test_photo_description_language
PURPOSE: Language of live prompts, Spanish cache descriptions, "(EN)" fallback, byte-identical numbers.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations
import importlib.util
import json
import shutil
from pathlib import Path
import pytest
from src import config, db, inspection, llm, vision
from src.models import PhotoCheckRecord, ProjectRecord
ROOT = Path(__file__).resolve().parents[2]
REAL_CACHE = ROOT / config.CACHE_DIR / "photo_checks.json"
NEW_KEYS = ("description_es", "description_es_provider", "description_es_model_id")
NUMBER_KEYS = ("visible_progress", "reported_percent", "discrepancy_flagged", "model_id", "provider")
spec = importlib.util.spec_from_file_location("gen_photo_lang", ROOT / "scripts" / "generate_output_cache.py")
gen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gen)
EN, ES = "The trench is empty.", "La zanja está vacía."
ENTRY = {"description": EN, "description_es": ES, "visible_progress": 0.0, "reported_percent": 80.0,
         "discrepancy_flagged": True, "provider": "gemini", "model_id": "vision-x"}
PROJECT = ProjectRecord(id=1, project_id="P03", name="n", type="pipeline", status_date=None, is_demo=True)


class _Pkg:
    wbs_code = "3.2"


def _cached(description: str = EN):
    return vision.check_from_cache_entry({**ENTRY, "description": description}, 80.0)


def _use_entry(monkeypatch, entry):
    monkeypatch.setattr(vision, "demo_cache_entry", lambda *_: entry)


def test_prompt_asks_for_the_ui_language_only():
    es, en = vision.build_prompt("3.2", "Tendido", language="es"), vision.build_prompt("3.2", "Tendido", language="en")
    assert "in Spanish" in es and "in English" in en
    assert es.replace("Spanish", "English") == en            # nothing else in the prompt changes
    assert vision.build_prompt("3.2", "Tendido") == en


@pytest.mark.parametrize("lang,word", [("es", "in Spanish"), ("en", "in English")])
def test_live_check_sends_the_language_and_keeps_the_numbers(monkeypatch, lang, word):
    seen = []

    def fake(image, prompt):
        seen.append(prompt)
        return llm.LLMVisionResult(30.0, "text", "m", "p")
    monkeypatch.setattr(llm, "analyze_image", fake)
    check = vision.check_photo_live(b"\xff\xd8\xff\x00", 60.0, "3.2", "Tendido", language=lang)
    assert word in seen[0]
    assert (check.visible_progress, check.discrepancy) == (30.0, True)


def test_cached_description_follows_ui_language(monkeypatch):
    _use_entry(monkeypatch, ENTRY)
    check = _cached()
    assert inspection.shown_description(check, PROJECT, _Pkg, "es") == (ES, False)
    assert inspection.shown_description(check, PROJECT, _Pkg, "en") == (EN, False)


def test_missing_translation_falls_back_to_english_with_flag(monkeypatch):
    _use_entry(monkeypatch, {k: v for k, v in ENTRY.items() if k != "description_es"})
    assert inspection.shown_description(_cached(), PROJECT, _Pkg, "es") == (EN, True)
    _use_entry(monkeypatch, {**ENTRY, "description_es": "  "})
    assert inspection.shown_description(_cached(), PROJECT, _Pkg, "es") == (EN, True)


def test_history_record_uses_the_same_rule(monkeypatch):
    _use_entry(monkeypatch, ENTRY)
    record = PhotoCheckRecord(description=EN, source="cache")
    assert inspection.shown_description(record, PROJECT, _Pkg, "es") == (ES, False)
    live = PhotoCheckRecord(description="Zanja abierta.", source="llm")
    assert inspection.shown_description(live, PROJECT, _Pkg, "es") == ("Zanja abierta.", False)


def test_en_label_is_translated_text():
    from src.i18n import t
    assert t("vi.en_label", "es") == "(EN)"


def test_shipped_cache_has_spanish_with_own_model_id():
    data = json.loads(REAL_CACHE.read_text(encoding="utf-8"))
    for by in data.values():
        for entry in by.values():
            assert entry["description_es"].strip() and entry["description_es"] != entry["description"]
            assert entry["description_es_model_id"] and entry["description_es_provider"]


def _translate(text):
    return f"ES: {text}", "gemini", "text-model"


def test_generation_leaves_every_cached_number_byte_identical(tmp_path):
    original = REAL_CACHE.read_text(encoding="utf-8")
    stripped = json.loads(original)
    for by in stripped.values():
        for entry in by.values():
            for k in NEW_KEYS:
                entry.pop(k, None)
    (tmp_path / "photo_checks.json").write_text(
        json.dumps(stripped, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    before = json.loads((tmp_path / "photo_checks.json").read_text(encoding="utf-8"))
    gen.generate_photo_descriptions(cache_dir=tmp_path, translate=_translate, pause=0, out=lambda s: None)
    after_text = (tmp_path / "photo_checks.json").read_text(encoding="utf-8")
    after = json.loads(after_text)
    for p, by in before.items():
        for c, entry in by.items():
            for k, v in entry.items():                    # every original field, serialized identically
                assert json.dumps(after[p][c][k]) == json.dumps(v)
            assert set(after[p][c]) - set(entry) == set(NEW_KEYS)
            assert after[p][c]["description_es_model_id"] == "text-model"
    for p, by in after.items():                            # removing the new keys restores the file
        for entry in by.values():
            for k in NEW_KEYS:
                entry.pop(k)
    assert json.dumps(after, ensure_ascii=False, indent=2, sort_keys=True) + "\n" == json.dumps(
        before, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def test_generation_is_resumable_and_status_lists_pending(tmp_path):
    shutil.copy(REAL_CACHE, tmp_path / "photo_checks.json")
    data = json.loads((tmp_path / "photo_checks.json").read_text(encoding="utf-8"))
    for p, by in data.items():
        for c, entry in by.items():
            if (p, c) != ("P01", "2.2"):
                for k in NEW_KEYS:
                    entry.pop(k, None)
    data["P01"]["2.2"]["description_es"] = "ya traducido"
    data["P01"]["2.2"]["description_es_model_id"] = "keep"
    data["P01"]["2.2"]["description_es_provider"] = "keep"
    (tmp_path / "photo_checks.json").write_text(json.dumps(data), encoding="utf-8")
    assert "P01/2.2" not in gen.pending_photo_descriptions(tmp_path)
    calls = []
    gen.generate_photo_descriptions(cache_dir=tmp_path, pause=0, out=lambda s: None,
                                    translate=lambda t: calls.append(t) or _translate(t))
    after = json.loads((tmp_path / "photo_checks.json").read_text(encoding="utf-8"))
    assert gen.pending_photo_descriptions(tmp_path) == []
    assert len(calls) == sum(len(v) for v in after.values()) - 1      # the finished entry is not translated again
    assert after["P01"]["2.2"]["description_es"] == "ya traducido"
