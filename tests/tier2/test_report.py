"""Tasks 14.1, 14.3, 14.5, 14.6: the weekly site report, its numbers, fallback and export.
Requirements: 23.1-23.14, 24.1-24.6
"""
import importlib.util
import json
import re
from datetime import date
from pathlib import Path
import pytest
from src import db, demo, diagnosis, llm, profile, report
from src.models import PhotoCheckRecord

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def ctx():
    store = db.get_store("t14")[0]
    demo.load_demo_portfolio(store)
    p = next(p for p in db.list_projects(store) if p.project_id == "P03")
    yield store, p
    db.close_store("t14")


def _fake_llm(monkeypatch, text):
    monkeypatch.setattr(llm, "generate_text", lambda prompt, lang, max_tokens=0: text)
    monkeypatch.setattr(llm, "last_call_info", lambda: llm.LLMCallInfo("gemini", "m1"))


def _sections(md):
    return re.findall(r"^## (\d)\. (.+)$", md, re.M)


def test_sections_in_fixed_order_and_headings(ctx):
    store, p = ctx
    for lang in ("en", "es"):
        r = report.generate_site_report(store, p, lang)
        assert [(n, h) for n, h in _sections(r.markdown)] == [
            (str(i), report.HEADINGS[lang][k]) for i, k in enumerate(report.SECTIONS, start=1)]
    assert report.HEADINGS["es"]["general_status"] == "Estado general"
    assert report.HEADINGS["es"]["inspection_findings"] == "Hallazgos de inspección"


def test_period_is_seven_days_ending_on_status_date(ctx):
    store, p = ctx
    r = report.generate_site_report(store, p, "en")
    assert (r.period_start, r.period_end) == (date(2026, 11, 24), date(2026, 11, 30))
    assert r.file_stem == "site_report_P03_2026-11-24_2026-11-30"


def test_section_one_has_state_indices_and_the_four_amounts(ctx):
    store, p = ctx
    data = report.collect_report_data(store, p)
    md = report.generate_site_report(store, p, "en").markdown
    sec1 = md.split("## 1.")[1].split("## 2.")[0]
    for value in (data.bac_current, data.bac_original, data.approved_total, data.pending_total, data.eac):
        assert diagnosis.fmt_money(value, "en") in sec1
    assert "Flatline" in sec1 and diagnosis.fmt_index(data.cpi, "en") in sec1 and "SPI" in sec1


def test_section_two_lists_five_packages_by_absolute_cv(ctx):
    store, p = ctx
    data = report.collect_report_data(store, p)
    assert len(data.top_packages) == 5
    cvs = [abs(x.cv) for x in data.top_packages]
    assert cvs == sorted(cvs, reverse=True)


def test_empty_states_for_findings_and_unassigned(ctx):
    store, p = ctx
    p02 = next(q for q in db.list_projects(store) if q.project_id == "P02")   # no demo photo
    md = report.generate_site_report(store, p02, "en").markdown
    assert "No findings in this period." in md
    es = report.generate_site_report(store, p02, "es").markdown
    assert "Sin hallazgos en el periodo." in es
    data = report.collect_report_data(store, p02)
    if not data.unmatched:
        assert "No unassigned items." in md


def test_finding_is_listed_in_section_three(ctx):
    store, p = ctx
    wp = next(w for w in db.get_work_packages(store, p.id) if w.wbs_code == "3.2")
    db.save_photo_check(store, PhotoCheckRecord(reported_percent=80, visible_progress=5, discrepancy_flagged=True,
                                                work_package_id=wp.id, model_id="m", provider="p"))
    md = report.generate_site_report(store, p, "en").markdown
    sec3 = md.split("## 3.")[1].split("## 4.")[0]
    assert "3.2" in sec3 and "80%" in sec3 and "5%" in sec3


def test_prepared_by_added_after_validation_never_sent_to_llm(ctx, monkeypatch):
    store, p = ctx
    seen = []
    monkeypatch.setattr(llm, "generate_text", lambda prompt, lang, max_tokens=0: seen.append(prompt) or
                        "SUMMARY: The project is flatlining.\nACTIONS:\n- Audit package 3.1.")
    me = profile.Profile("Zelda Quill", "cost_controller")
    r = report.generate_site_report(store, p, "en", profile=me)
    assert r.source in ("llm", "template")
    assert "Prepared by Zelda Quill, Cost Controller" in r.markdown
    assert all("Zelda" not in s for s in seen)
    assert (r.reported_by, r.reported_role) == ("Zelda Quill", "cost_controller")
    guest = report.generate_site_report(store, p, "es")
    assert "Preparado por Guest" in guest.markdown


def test_demo_footer_only_in_demo_mode(ctx):
    store, p = ctx
    assert report.DEMO_FOOTER == "Generado con datos sintéticos"
    assert report.DEMO_FOOTER in report.generate_site_report(store, p, "en", demo_mode=True).markdown


def test_footer_absent_when_not_demo(ctx, monkeypatch):
    store, p = ctx
    _fake_llm(monkeypatch, "SUMMARY: ok.\nACTIONS:\n- Do one thing.")
    assert report.DEMO_FOOTER not in report.generate_site_report(store, p, "en", demo_mode=False).markdown


def test_at_most_three_actions(ctx, monkeypatch):
    store, p = ctx
    four = "SUMMARY: Fine.\nACTIONS:\n- a\n- b\n- c\n- d"
    assert report.parse_llm_text(four) is None
    assert len(report.parse_llm_text("SUMMARY: Fine.\nACTIONS:\n1. a\n2. b\n3. c").actions) == 3
    _fake_llm(monkeypatch, four)
    r = report.generate_site_report(store, p, "en", attempts=1)
    assert r.source == "template" and r.notice == "invalid_numbers"
    assert len(re.findall(r"^\d\. ", r.markdown.split("## 5.")[1], re.M)) <= 3


def test_valid_llm_text_is_used(ctx, monkeypatch):
    store, p = ctx
    _fake_llm(monkeypatch, "SUMMARY: CPI 0.78 means cost pressure.\nACTIONS:\n- Audit package 3.1.\n- Review pending orders.")
    r = report.generate_site_report(store, p, "en")
    assert r.source == "llm" and "cost pressure" in r.markdown and "Audit package 3.1." in r.markdown


def test_invented_number_falls_back_to_template(ctx, monkeypatch):
    store, p = ctx
    _fake_llm(monkeypatch, "SUMMARY: EAC will be USD 1,234,567.\nACTIONS:\n- Act.")
    r = report.generate_site_report(store, p, "en", attempts=1)
    assert r.source == "template" and "1,234,567" not in r.markdown and r.message


def test_wrong_change_order_amount_is_rejected(ctx):
    store, p = ctx
    data = report.collect_report_data(store, p)
    context = report.report_context(store, p, data)
    ok = report.ReportText(f"Approved change orders total {diagnosis.fmt_money(data.approved_total, 'en')}.", ["Act."])
    bad = report.ReportText("Approved change orders total USD 777,001.", ["Act."])
    assert report.validate_text(ok, context) and not report.validate_text(bad, context)
    for key in ("bac_current", "bac_original", "approved_total", "pending_total"):
        assert key in context["money"]


@pytest.mark.parametrize("exc", [llm.LLMRateLimitError("limit"), llm.LLMCallError("down"),
                                 llm.LLMCredentialsMissingError("no key")])
def test_llm_failure_gives_template_with_next_step(ctx, monkeypatch, exc):
    store, p = ctx
    def boom(*a, **k):
        raise exc
    monkeypatch.setattr(llm, "generate_text", boom)
    r = report.generate_site_report(store, p, "en")
    assert r.source == "template" and r.notice and r.message and "## 5." in r.markdown


def test_demo_mode_reads_cache_without_llm_call(ctx, monkeypatch):
    store, p = ctx
    monkeypatch.setattr(llm, "generate_text", lambda *a, **k: pytest.fail("no live call in demo mode"))
    cache = {"P03": {"en": {"summary": "CPI 0.78 is weak.", "actions": ["Audit package 3.1."],
                            "provider": "gemini", "model_id": "m"}}}
    r = report.generate_site_report(store, p, "en", demo_mode=True, cache=cache)
    assert r.source == "cache" and (r.provider, r.model_id) == ("gemini", "m")
    assert "CPI 0.78 is weak." in r.markdown and "Prepared by Guest" in r.markdown
    assert report.DEMO_FOOTER in r.markdown
    stale = {"P03": {"en": {"summary": "EAC is USD 5,555,555.", "actions": ["x"], "provider": "g", "model_id": "m"}}}
    assert report.generate_site_report(store, p, "en", demo_mode=True, cache=stale).notice == "stale_cache"
    assert report.generate_site_report(store, p, "en", demo_mode=True, cache={}).notice == "cache_missing"
    other = report.generate_site_report(store, p, "en", demo_mode=True, cache=cache, period_end=date(2026, 12, 7))
    assert other.notice == "period_not_cached"


# ---- export ------------------------------------------------------------------------------------------
def test_markdown_export_equals_displayed_text_and_html_has_every_section(ctx):
    store, p = ctx
    for lang in ("en", "es"):
        r = report.generate_site_report(store, p, lang, demo_mode=True)
        assert report.render_markdown(r) == r.markdown
        page = report.render_html(r)
        assert page.startswith("<!DOCTYPE html>") and "</html>" in page
        for n, h in enumerate(report.HEADINGS[lang].values(), start=1):
            assert f"{n}. {h}" in re.sub(r"<[^>]+>", "", page)
        assert report.DEMO_FOOTER in page
        for value in re.findall(r"USD [\d,.]+", r.markdown)[:10]:
            assert value in page


def test_html_escapes_markup():
    page = report.markdown_to_html_body("# T <script>\n\n- a & b\n")
    assert "<script>" not in page and "&lt;script&gt;" in page and "a &amp; b" in page


def test_file_names_use_project_id_and_period():
    assert report.file_stem("P 03/x", date(2026, 11, 24), date(2026, 11, 30)) == "site_report_P-03-x_2026-11-24_2026-11-30"


# ---- 14.3: site_reports section of the cache script ---------------------------------------------------
def _gen_module():
    spec = importlib.util.spec_from_file_location("gen_reports_test", ROOT / "scripts" / "generate_output_cache.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_cache_script_writes_resumable_validated_entries(tmp_path):
    gen = _gen_module()
    calls = []
    def fake(store, project, language):
        calls.append((project.project_id, language))
        data = report.collect_report_data(store, project)
        text = report.ReportText("The project needs attention.", ["Audit the largest package."])
        body = report.compose_markdown(data, text, language)
        return report.SiteReport(body, "llm", project.project_id, data.period_start, data.period_end, language,
                                 provider="gemini", model_id="m1", text=text, body=body)
    path = gen.generate_site_reports(languages=("en",), cache_dir=tmp_path, generate=fake, pause=0, out=lambda s: None)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert len(data) == 10 and len(calls) == 10
    entry = data["P03"]["en"]
    assert entry["provider"] == "gemini" and entry["model_id"] == "m1" and entry["period_end"] == "2026-11-30"
    assert "Prepared by" not in entry["markdown"] and report.DEMO_FOOTER not in entry["markdown"]
    assert db.entries_missing_provenance(data) == []
    gen.generate_site_reports(languages=("en",), cache_dir=tmp_path, generate=fake, pause=0, out=lambda s: None)
    assert len(calls) == 10                                  # resumed: nothing regenerated
    assert gen.pending_site_reports(("en",), tmp_path) == []
    assert len(gen.pending_site_reports(("es",), tmp_path)) == 10
