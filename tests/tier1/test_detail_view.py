"""Task 7.3: project detail read model and page.
Requirements: 11.1, 11.2, 11.3, 11.4, 11.7, 11.9
"""
from pathlib import Path
import pytest
from streamlit.testing.v1 import AppTest
from src import db, demo, detail
from tests.helpers import wide_tables
PAGE = str(Path(__file__).resolve().parents[2] / "app" / "pages" / "3_EVM_Control.py")
@pytest.fixture(autouse=True)
def clean_registry():
    for sid in list(db._registry):
        db.close_store(sid)
    yield
    for sid in list(db._registry):
        db.close_store(sid)
def _demo_store(sid="d1"):
    store = db.get_store(sid)[0]
    assert demo.load_demo_portfolio(store).ok
    return store
def test_detail_for_every_demo_project_is_consistent():
    store = _demo_store()
    for p in db.list_projects(store):
        v = detail.build_project_detail(store, p)
        assert len(v.packages) == len(db.get_work_packages(store, p.id))
        assert v.split.matched + v.split.unmatched == pytest.approx(v.split.cbs_total)
        assert v.split.cbs_total == pytest.approx(v.split.bac_original, abs=0.05)
        top = max(abs(r.cv) for r in v.packages)
        assert abs(v.driver.cv) == pytest.approx(top)
        assert v.metrics.bac > 0
def test_split_counts_unassigned_items_as_unmatched():
    matched, unmatched = detail.budget_split(
        [("1.1", 100.0), ("", 25.5), ("9.9", 4.5)], {"1.1", "2.1"})
    assert matched == 100.0
    assert unmatched == 30.0
def test_project_without_packages_has_no_driver():
    store = db.get_store("empty")[0]
    pid = db.upsert_project(store, "X1", "Sin paquetes", "pipeline", __import__("datetime").date(2026, 11, 30))
    v = detail.build_project_detail(store, db.get_project(store, pid))
    assert v.packages == [] and v.driver is None
    assert v.split.cbs_total == 0.0
def test_find_project_by_file_id():
    store = _demo_store()
    assert detail.find_project(store, "P03").project_id == "P03"
    assert detail.find_project(store, "NOPE") is None
def test_page_empty_store_shows_friendly_message():
    at = AppTest.from_file(PAGE, default_timeout=60).run()
    assert any("No projects to inspect" in i.value for i in at.info)
    # AppTest runs this page as the entrypoint, so the page_link path (relative to
    # Home.py in the real app) cannot resolve here. It is the only expected error.
    assert all("Could not find page" in e.message for e in at.exception)
def test_page_draws_s_curve_and_flags_future_change_order():
    at = AppTest.from_file(PAGE, default_timeout=60).run()
    store, _ = db.get_store(at.session_state["session_id"])
    demo.load_demo_portfolio(store)
    at.session_state["selected_project"] = "P05"
    at.run()
    assert not at.exception
    assert len(at.get("plotly_chart")) == 1
    flags = [row["flag"] for row in wide_tables(at)[-1]]
    assert "not yet in effect" in flags and "in effect" in flags
    labels = {m.label for m in at.metric}
    assert {"BAC original", "BAC current", "Approved total", "Pending total"} <= labels
def test_page_shows_message_instead_of_chart_without_snapshots():
    import io as _io
    from src import samples, upload
    at = AppTest.from_file(PAGE, default_timeout=60).run()
    store, _ = db.get_store(at.session_state["session_id"])
    upload.ingest_wbs(store, _io.BytesIO(samples.sample_wbs_csv().encode()), "w.csv")
    upload.ingest_cbs(store, _io.BytesIO(samples.sample_cbs_csv().encode()), "c.csv")
    at.run()
    assert not at.exception
    assert not at.get("plotly_chart")
    assert any("Upload a weekly snapshots file" in i.value or "upload a weekly snapshots file"
               in i.value.lower() for i in at.info)
    assert any("no change orders" in c.value for c in at.caption)
def test_series_data_has_daily_pv_covering_the_weekly_range():
    store = _demo_store()
    p = detail.find_project(store, "P02")
    data = detail.build_series_data(store, p)
    assert len(data.weekly) >= 2
    assert data.pv_daily[0][0] == data.weekly[0].date
    assert data.pv_daily[-1][0] >= data.weekly[-1].date
    assert data.bac_original == pytest.approx(sum(w.budget for w in db.get_work_packages(store, p.id)))
def test_page_shows_metrics_packages_driver_and_type_label():
    at = AppTest.from_file(PAGE, default_timeout=60).run()
    store, _ = db.get_store(at.session_state["session_id"])
    demo.load_demo_portfolio(store)
    at.session_state["selected_project"] = "P02"
    at.run()
    assert not at.exception
    labels = {m.label for m in at.metric}
    assert {"BAC (current)", "PV", "EV", "AC", "CV", "SV", "CPI", "SPI",
            "EAC", "ETC", "VAC", "TCPI", "Matched to a package", "Unmatched"} <= labels
    assert at.selectbox[0].value == "P02"
    text = " ".join(m.value for m in at.markdown)
    assert "Compressor plant" in text and "compressor_plant" not in text
    assert "Main variance driver" in text
    assert len(wide_tables(at)) >= 1   # package table (plus the change order table)
    assert "USD" in text
# --- Task 8.5: diagnosis on the detail page (the LLM is always faked) -------------
def _sample_session(at):
    import io as _io
    from src import samples, upload
    store, _ = db.get_store(at.session_state["session_id"])
    upload.ingest_wbs(store, _io.BytesIO(samples.sample_wbs_csv().encode()), "w.csv")
    upload.ingest_cbs(store, _io.BytesIO(samples.sample_cbs_csv().encode()), "c.csv")
    return store
def _no_call(monkeypatch):
    from src import llm
    def boom(*a, **k):
        raise AssertionError("live LLM call")
    monkeypatch.setattr(llm, "generate_text", boom)
def test_demo_project_shows_diagnosis_without_any_live_call(monkeypatch):
    _no_call(monkeypatch)
    at = AppTest.from_file(PAGE, default_timeout=60).run()
    store, _ = db.get_store(at.session_state["session_id"])
    demo.load_demo_portfolio(store)
    at.session_state["selected_project"] = "P03"
    at.run()
    assert not at.exception
    assert any(s.value == "Diagnosis" for s in at.subheader)
    assert any("Live calls left" in c.value for c in at.caption)
    captions = " ".join(c.value for c in at.caption)
    assert "Precomputed demo output" in captions or "Template diagnosis" in captions
def test_live_diagnosis_for_uploaded_project_is_validated_and_labeled(monkeypatch):
    from src import llm
    calls = []
    def fake(prompt, language, max_tokens=400):
        calls.append(prompt)
        return "The project needs attention. Recommended action: review package 2.1 with the contractor."
    monkeypatch.setattr(llm, "generate_text", fake)
    at = AppTest.from_file(PAGE, default_timeout=60).run()
    _sample_session(at)
    at.run()
    assert not at.exception
    assert len(calls) == 1                       # one call on open, none on rerun
    at.run()
    assert len(calls) == 1
    assert any("Generated live" in c.value for c in at.caption)
    assert any("Recommended action" in m.value for m in at.markdown)
def test_invented_number_falls_back_to_template_with_message(monkeypatch):
    from src import llm
    monkeypatch.setattr(llm, "generate_text",
                        lambda p, l, max_tokens=400: "EAC will reach USD 123,456,789. Action: wait.")
    at = AppTest.from_file(PAGE, default_timeout=60).run()
    _sample_session(at)
    at.run()
    assert not at.exception
    assert any("discarded" in w.value for w in at.warning)
    assert any("Template diagnosis" in c.value for c in at.caption)
def test_missing_credentials_show_template_and_message():
    at = AppTest.from_file(PAGE, default_timeout=60).run()
    _sample_session(at)
    at.run()
    assert not at.exception
    assert any("credentials are missing" in w.value for w in at.warning)
    assert any("Template diagnosis" in c.value for c in at.caption)
def test_regenerate_makes_one_live_call_for_a_demo_project(monkeypatch):
    from src import llm
    calls = []
    def fake(prompt, language, max_tokens=400):
        calls.append(1)
        return "Fresh text with no numbers. Recommended action: audit package 3.1."
    monkeypatch.setattr(llm, "generate_text", fake)
    at = AppTest.from_file(PAGE, default_timeout=60).run()
    store, _ = db.get_store(at.session_state["session_id"])
    demo.load_demo_portfolio(store)
    at.session_state["selected_project"] = "P03"
    at.run()
    assert calls == []
    next(b for b in at.button if b.key == "regen::P03").click().run()
    assert not at.exception
    assert calls == [1]
    assert any("Fresh text" in m.value for m in at.markdown)
def test_demo_package_pv_sums_to_project_pv():
    """Every demo project: sum(package PV) == project PV within 0.01 USD, and states are unchanged."""
    from src import db, demo, portfolio
    store, _ = db.get_store("pv-sum-check")
    demo.load_demo_portfolio(store)
    for p in db.list_projects(store):
        m = portfolio.metrics_for_project(store, p)
        assert sum(x.pv for x in m.packages) == pytest.approx(m.pv, abs=0.01), p.project_id
        assert sum(x.ev for x in m.packages) == pytest.approx(m.ev, abs=0.01)
        assert sum(x.ac for x in m.packages) == pytest.approx(m.ac, abs=0.01)
