"""Task 8.9: the diagnosis context carries BAC and Change_Order totals.
Requirements: 12.2, 12.5, 12.6, 17.8, 25.10
"""
from dataclasses import replace
import pytest
from src import db, demo, detail, diagnosis as d
@pytest.fixture(autouse=True)
def clean_registry():
    for sid in list(db._registry):
        db.close_store(sid)
    yield
    for sid in list(db._registry):
        db.close_store(sid)
@pytest.fixture
def store():
    s = db.get_store("ctx")[0]
    assert demo.load_demo_portfolio(s).ok
    return s
def _context(store, key):
    return d.context_for_project(store, detail.find_project(store, key))
def _metrics(store, key):
    p = detail.find_project(store, key)
    return detail.build_project_detail(store, p).metrics
def test_context_holds_totals_computed_by_the_engine(store):
    for key in ("P02", "P05", "P08", "P01"):
        money = _context(store, key)["money"]
        m = _metrics(store, key)
        assert money["bac_current"] == pytest.approx(m.bac)
        assert money["bac_original"] == pytest.approx(m.bac_original)
        assert money["approved_total"] == pytest.approx(m.approved_total)
        assert money["pending_total"] == pytest.approx(m.pending_total)
def test_demo_change_order_totals_match_the_dataset(store):
    p05 = _context(store, "P05")["money"]
    assert p05["approved_total"] == pytest.approx(99_400.0)     # the 2027 order is not in effect
    assert p05["bac_current"] == pytest.approx(p05["bac_original"] + 99_400.0)
    p08 = _context(store, "P08")["money"]
    assert p08["pending_total"] == pytest.approx(91_000.0)
    assert p08["approved_total"] == 0.0
    assert p08["bac_current"] == pytest.approx(p08["bac_original"])
    p02 = _context(store, "P02")["money"]
    assert p02["approved_total"] == pytest.approx(39_000.0)     # +125,500 and -86,500
def test_text_quoting_the_totals_passes(store):
    ctx = _context(store, "P05")
    text = (f"BAC is {d.fmt_money(ctx['money']['bac_current'], 'en')}, original "
            f"{d.fmt_money(ctx['money']['bac_original'], 'en')}, with approved change orders of "
            f"{d.fmt_money(ctx['money']['approved_total'], 'en')}.")
    assert d.validate_numbers(text, ctx)
def test_text_quoting_a_different_change_order_amount_fails(store):
    ctx = _context(store, "P05")
    # 171,000 is the amount of a Change_Order dated after the Status_Date: not a context value.
    assert not d.validate_numbers("An approved order of USD 171,000 is coming.", ctx)
    assert not d.validate_numbers("Approved change orders total USD 99,000.", ctx)
    pend = _context(store, "P08")
    assert d.validate_numbers("Pending change orders total USD 91,000.", pend)
    assert not d.validate_numbers("The pending order of USD 45,000 is the problem.", pend)
def test_negative_approved_total_passes_when_written_as_absolute_amount(store):
    m = replace(_metrics(store, "P02"), approved_total=-40_000.0)
    ctx = d.build_context(m, "zombie", None)
    assert ctx["money"]["approved_total"] == -40_000.0
    assert d.validate_numbers("Approved change orders mean a reduction of USD 40,000.", ctx)
    assert d.validate_numbers("Approved change orders total -USD 40,000.", ctx)
    assert d.validate_numbers("Approved change orders total USD 40.000 en reducción.", ctx)
    assert not d.validate_numbers("A reduction of USD 41,000.", ctx)
def test_prompt_lists_totals_only_when_there_are_change_orders(store):
    with_co = d.build_prompt(_context(store, "P05"), "en")
    assert "BAC original" in with_co and "Approved change orders total" in with_co
    assert "Pending change orders total" not in with_co          # pending total is 0 for P05
    without = d.build_prompt(_context(store, "P01"), "en")
    assert "BAC original" in without
    assert "Approved change orders total" not in without and "Pending change orders total" not in without
    assert "Pending change orders total" in d.build_prompt(_context(store, "P08"), "en")
def test_template_mentions_totals_in_both_languages_and_validates(store):
    for key in ("P02", "P05", "P08"):
        ctx = _context(store, key)
        en, es = d.template_diagnosis(ctx, "en"), d.template_diagnosis(ctx, "es")
        assert "change orders" in en and "órdenes de cambio" in es
        assert d.validate_numbers(en, ctx) and d.validate_numbers(es, ctx)
    ctx_none = _context(store, "P01")
    assert "change orders" not in d.template_diagnosis(ctx_none, "en")
def test_undefined_metrics_are_dropped_but_totals_stay(store):
    m = replace(_metrics(store, "P05"), cpi=None, eac=None)
    ctx = d.build_context(m, "undetermined", None)
    assert "cpi" not in ctx["index"] and "eac" not in ctx["money"]
    assert ctx["money"]["bac_original"] == pytest.approx(m.bac_original)
