"""Tasks 17.7, 17.8 and 17.9: untranslated text is detected (Requirement 36, Property 46)."""
import csv
import importlib.util
import json
import re
from pathlib import Path

import pytest
from hypothesis import given, strategies as st
from streamlit.testing.v1 import AppTest

from src import db, demo, detail, diagnosis, i18n, i18n_audit as audit, report
from tests.helpers import APP, PROFILE, wide_tables

ROOT = Path(__file__).resolve().parents[2]
SYN = ROOT / "data" / "synthetic"
CACHE = SYN / "cache"

# --- the detector -------------------------------------------------------------------------------------------

SPANISH_WORDS = ["avance", "costo", "paquete", "revisar", "informe", "obra", "ducto", "soldadura", "zanja",
                 "el", "los", "de", "con", "para", "por", "una", "semana", "cierre", "meta", "riesgo"]
ENGLISH_PHRASES = ["unmatched cost items", "the work is behind", "change orders pending", "cost variance"]
IDENTIFIERS = ["unmatched_total", "wbs_code", "help.ev", "sr.generate"]
ALLOWED = ["USD", "CPI", "SPI", "EAC", "BAC", "Flatline", "Zombie", "Alive", "P06", "Gemini"]


@given(st.lists(st.sampled_from(SPANISH_WORDS + ALLOWED), min_size=1, max_size=12))
def test_clean_spanish_with_allowed_terms_is_not_flagged(words):
    """Property 46 (negative half)."""
    assert audit.find_untranslated(" ".join(words), "es") == []


@given(st.lists(st.sampled_from(SPANISH_WORDS), min_size=0, max_size=6),
       st.lists(st.sampled_from(SPANISH_WORDS), min_size=0, max_size=6),
       st.sampled_from(ENGLISH_PHRASES + IDENTIFIERS))
def test_an_inserted_english_phrase_or_identifier_is_reported(before, after, inserted):
    """Property 46 (positive half)."""
    found = audit.find_untranslated(" ".join([*before, inserted, *after]), "es")
    assert inserted in found


def test_the_report_leak_is_flagged_and_correct_spanish_is_not():
    assert audit.find_untranslated("Analizar los 22 unmatched cost items para integrar USD 4.321.566.", "es") == [
        "unmatched cost items"]
    assert audit.find_untranslated("Conciliar los 17 unmatched_total que suman USD 1.635.100.", "es") == [
        "unmatched_total"]
    assert audit.find_untranslated(
        "El EAC es USD 5.600.996 frente a un BAC de USD 4.480.797; P06 está Flatline con CPI 0,80.", "es") == []


def test_raw_i18n_keys_are_flagged_in_both_languages():
    assert audit.find_untranslated("Muestra help.ev en pantalla", "es") == ["help.ev"]
    assert audit.find_untranslated("Click sr.generate to start", "en") == ["sr.generate"]


def test_code_spans_urls_placeholders_and_ignored_names_are_skipped():
    assert audit.find_untranslated("Columnas `wbs_code` y `unit_price` en https://example.com/the_page", "es") == []
    assert audit.find_untranslated("Hay {count} partidas", "es") == []
    assert audit.find_untranslated("Package Instalación de tubería ready", "en",
                                   ignore=["Instalación de tubería"]) == []


def test_spanish_words_in_an_english_text_are_flagged():
    assert audit.find_untranslated("The project is behind para el cierre", "en") == ["para el"]
    assert audit.find_untranslated("All clear: the plan is on schedule", "en") == []


def test_equal_texts_are_flagged_unless_they_are_names_or_acronyms():
    bad = {"x.a": {"en": "Open the report", "es": "Open the report"}}
    assert audit.audit_strings(bad)
    ok = {"x.b": {"en": "Alive", "es": "Alive"}, "x.c": {"en": "BAC original", "es": "BAC original"},
          "x.d": {"en": "{visible} visible", "es": "{visible} visible"}}
    assert audit.audit_strings(ok) == []


# --- the dictionary -----------------------------------------------------------------------------------------

def test_every_dictionary_entry_is_translated():
    assert audit.audit_strings(i18n.STRINGS) == []


# --- data names that stay in Spanish by design -----------------------------------------------------------------

def _spanish_names() -> list[str]:
    names: list[str] = []
    for file, columns in (("projects.csv", ("name",)), ("wbs.csv", ("wbs_name", "scope_description")),
                          ("cbs.csv", ("description",))):
        with (SYN / file).open(newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                names += [row[c] for c in columns if row.get(c)]
    return sorted(set(names), key=len, reverse=True)


NAMES = _spanish_names()


def _problems(text: str, lang: str) -> list[str]:
    return audit.find_untranslated(text, lang, ignore=NAMES)


# --- generated text: templates and prompts -----------------------------------------------------------------------

@pytest.fixture(scope="module")
def store():
    s = db.get_store("audit-module")[0]
    demo.load_demo_portfolio(s)
    yield s
    db.close_store("audit-module")


def test_spanish_templates_are_clean(store):
    for project in db.list_projects(store):
        data = report.collect_report_data(store, project)
        ctx = report.report_context(store, project, data)
        text = report.template_text(data, ctx, "es")
        body = report.compose_markdown(data, text, "es")
        assert _problems(diagnosis.template_diagnosis(ctx, "es"), "es") == [], project.project_id
        assert _problems(body, "es") == [], project.project_id


def test_spanish_prompt_facts_have_no_english_label_or_identifier(store):
    for project in db.list_projects(store):
        data = report.collect_report_data(store, project)
        ctx = report.report_context(store, project, data)
        facts = report.build_prompt(data, ctx, "es").split("Facts for project", 1)[1]
        assert _problems(facts, "es") == [], project.project_id
        assert "unmatched_total" not in facts and "Unmatched cost items" not in facts
        dprompt = diagnosis.build_prompt(ctx, "es").split("Facts (amounts in USD):", 1)[1]
        assert _problems(dprompt, "es") == [], project.project_id


def test_english_prompt_facts_have_no_raw_identifier(store):
    for project in db.list_projects(store):
        data = report.collect_report_data(store, project)
        ctx = report.report_context(store, project, data)
        facts = report.build_prompt(data, ctx, "en").split("Facts for project", 1)[1]
        assert not re.search(r"\b[a-z]+_[a-z_]+\b", facts), project.project_id


# --- the shipped Output_Cache ------------------------------------------------------------------------------------

def _cache_texts():
    diagnoses = json.loads((CACHE / "diagnoses.json").read_text(encoding="utf-8"))
    reports = json.loads((CACHE / "site_reports.json").read_text(encoding="utf-8"))
    for pid, by_lang in diagnoses.items():
        for lang, entry in by_lang.items():
            yield f"diagnoses {pid}/{lang}", lang, entry["text"]
    for pid, by_lang in reports.items():
        for lang, entry in by_lang.items():
            yield f"site_reports {pid}/{lang}", lang, entry["markdown"]


def test_the_output_cache_has_no_untranslated_text():
    found = {where: p for where, lang, text in _cache_texts() if (p := _problems(text, lang))}
    assert not found, "untranslated text in the Output_Cache: " + "; ".join(f"{k}: {v[:4]}" for k, v in found.items())


# --- rendered pages in Spanish ------------------------------------------------------------------------------------

PAGES = ("Home.py", "pages/0_Dashboard.py", "pages/1_Project_Upload.py", "pages/2_Semantic_Match.py",
         "pages/3_EVM_Control.py", "pages/4_Visual_Inspection.py", "pages/5_Progress_Report.py",
         "pages/6_Site_Report.py", "pages/7_EVM_Guide.py", "pages/8_The_Stitches.py")
_TAG = re.compile(r"<[^>]+>")


def _visible_text(at) -> list[str]:
    texts = []
    for m in at.markdown:
        if m.value.lstrip().startswith("<style"):
            continue
        texts.append(_TAG.sub(" ", m.value))
    for group in (at.caption, at.subheader, at.title, at.info, at.warning, at.success, at.error):
        texts += [e.value for e in group]
    texts += [b.label for b in at.button] + [m.label for m in at.metric] + [e.label for e in at.expander]
    texts += [e.label for e in at.selectbox] + [e.label for e in at.radio]
    for table in wide_tables(at):
        texts += [v for row in table for v in [*row.keys(), *row.values()]]
    return texts


@pytest.mark.parametrize("page", PAGES)
def test_spanish_pages_show_no_english(page):
    for sid in list(db._registry):
        db.close_store(sid)
    at = AppTest.from_file(str(APP / page), default_timeout=90)
    at.session_state["lang"] = "es"
    at.session_state["profile"] = dict(PROFILE)
    at.run()
    if "session_id" in at.session_state:
        s, _ = db.get_store(at.session_state["session_id"])
        demo.load_demo_portfolio(s)
        at.run()
    assert not at.exception, page
    problems = [p for text in _visible_text(at) for p in _problems(text, "es")]
    assert not problems, f"{page}: {problems[:6]}"
    for sid in list(db._registry):
        db.close_store(sid)


# --- task 17.9: the cache script regenerates only the entries that fail the audit ----------------------------------

def _script():
    spec = importlib.util.spec_from_file_location("gen_cache_audit_test", ROOT / "scripts" / "generate_output_cache.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_only_failing_audit_selects_exactly_the_flagged_entries_and_keeps_provenance(tmp_path):
    gen = _script()
    good = diagnosis.template_diagnosis
    s = db.get_store("audit-script")[0]
    try:
        demo.load_demo_portfolio(s)
        projects = [p for p in db.list_projects(s) if p.is_demo]
        data = {}
        for p in projects:
            ctx = diagnosis.context_for_project(s, p)
            data[p.project_id] = {lang: gen.make_entry(good(ctx, lang), "gemini", "gemini-test") for lang in ("es", "en")}
        bad_text = data["P01"]["es"]["text"] + " Analizar los unmatched cost items."
        data["P01"]["es"] = gen.make_entry(bad_text, "gemini", "gemini-test")
        gen.write_section("diagnoses", data, tmp_path)
        assert gen.audit_failures("diagnoses", ("es", "en"), tmp_path) == ["P01/es"]

        calls = []

        def fake(context, language, key):
            calls.append((key, language))
            return diagnosis.DiagnosisResult(good(context, language), "llm", provider="gemini", model_id="gemini-fixed")

        gen.generate_diagnoses(cache_dir=tmp_path, generate=fake, pause=0, out=lambda m: None,
                               only={"P01/es"}, force=True)
        assert calls == [("P01", "es")]
        back = json.loads((tmp_path / "diagnoses.json").read_text(encoding="utf-8"))
        assert back["P01"]["es"]["model_id"] == "gemini-fixed" and back["P01"]["es"]["provider"] == "gemini"
        assert back["P02"]["es"]["model_id"] == "gemini-test"            # untouched
        assert gen.audit_failures("diagnoses", ("es", "en"), tmp_path) == []
        assert db.entries_missing_provenance(back) == []
    finally:
        db.close_store("audit-script")
        db.close_store("output-cache-audit")
        db.close_store("output-cache-generator")


def test_a_translation_failure_is_not_cached_by_the_script(tmp_path):
    gen = _script()
    attempts = []

    def english_in_spanish(context, language, key):
        attempts.append((key, language))
        return diagnosis.DiagnosisResult(diagnosis.template_diagnosis(context, language) + " Review the unmatched items.",
                                         "llm", provider="gemini", model_id="m")

    with pytest.raises(gen.CacheError):
        gen.generate_diagnoses(languages=("es",), cache_dir=tmp_path, generate=english_in_spanish, pause=0,
                               out=lambda m: None, only={"P01/es"}, attempts=2)
    saved = json.loads((tmp_path / "diagnoses.json").read_text(encoding="utf-8")) if (
        tmp_path / "diagnoses.json").exists() else {}
    assert "es" not in saved.get("P01", {})
    assert attempts == [("P01", "es")] * 2
    db.close_store("output-cache-generator")
