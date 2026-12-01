"""Task 10.4: README accuracy block, schemas, budget rule and known limitations.
Requirements: 4.10, 4.13, 4.16, 4.17, 4.18, 1.20, 25.1, 26.1
"""
import importlib.util
import json
import re
from pathlib import Path
from src import config
from src.matching import AccuracyReport
ROOT = Path(__file__).resolve().parents[2]
README = (ROOT / "README.md").read_text(encoding="utf-8")
START, END = "<!-- ACCURACY:START -->", "<!-- ACCURACY:END -->"
def _script():
    spec = importlib.util.spec_from_file_location("gen_caches_readme_test", ROOT / "scripts" / "generate_caches.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
def _report() -> AccuracyReport:
    acc = json.loads((ROOT / "data/synthetic/cache/accuracy.json").read_text(encoding="utf-8"))
    return AccuracyReport(**acc)
def _block() -> str:
    assert README.count(START) == 1 and README.count(END) == 1
    return README[README.index(START):README.index(END) + len(END)]
def test_accuracy_block_shows_the_measured_figures_the_target_and_the_date():
    block = _block()
    rep = _report()
    assert f"{rep.top1 * 100:.1f}%" in block and f"{rep.top3 * 100:.1f}%" in block
    assert f"{rep.name_only_top1 * 100:.1f}%" in block and f"{rep.name_only_top3 * 100:.1f}%" in block
    assert "target 85%" in block and config.TOP3_ACCURACY_TARGET == 0.85
    assert re.search(r"Last cache run: \d{4}-\d{2}-\d{2}", block)
def test_the_block_equals_what_the_cache_script_would_write():
    gen = _script()
    date_text = re.search(r"Last cache run: (\d{4}-\d{2}-\d{2})", _block()).group(1)
    assert _block() == gen.readme_block(_report(), date_text)
def test_a_main_pair_below_the_target_is_reported_as_not_met():
    block = _block()
    rep = _report()
    assert ("NOT met" in block) == (not rep.meets_target)


def test_the_name_only_pair_is_a_baseline_comparison_never_a_pass_or_fail():
    """Decision of 2026-12-01 (Req 4.17, 4.20): label it, keep the measured values, no pass or fail wording."""
    block = _block()
    rep = _report()
    baseline = block[block.index("Baseline (comparison)"):]
    assert f"{rep.name_only_top1 * 100:.1f}%" in baseline and f"{rep.name_only_top3 * 100:.1f}%" in baseline
    assert "NOT met" not in baseline and "met)" not in baseline and "target" not in baseline.split("Last cache run")[0]
    assert "NOT met" not in README.split("## File schemas")[0].split("## Matcher accuracy")[1]
def test_the_cache_script_rewrites_only_the_block_and_keeps_the_sections_after_it(tmp_path, monkeypatch):
    gen = _script()
    copy = tmp_path / "README.md"
    copy.write_text(README, encoding="utf-8")
    monkeypatch.setattr(gen, "README", copy)
    gen.write_readme(_report(), "2030-01-01")
    after = copy.read_text(encoding="utf-8")
    assert "Last cache run: 2030-01-01" in after
    assert after.split(END, 1)[1] == README.split(END, 1)[1]
    assert after.split(START, 1)[0] == README.split(START, 1)[0]
def test_shortfall_procedure_is_documented():
    for needle in ("If the Top-3 target is not met", "scope_description", "abbreviation list",
                   "Never lower the 85 percent target"):
        assert needle in README, needle
def test_optional_scope_description_and_file_schemas_are_documented():
    section = README[README.index("## File schemas"):]
    assert "scope_description` is optional" in section
    for column in ("co_id", "amount_usd", "status", "snapshot_date", "actual_percent", "actual_cost_usd",
                   "project_id", "wbs_code", "unit_price"):
        assert column in section, column
    assert "may be negative" in section and "deductive" in section
def test_bac_current_rule_and_full_amount_step_are_documented():
    section = README[README.index("### Current budget and change orders"):README.index("## Known limitations")]
    assert "BAC_current" in section and "on or before" in section
    assert "in full" in section and "planned value" in section
    assert "Pending orders" in section
def test_known_limitations_cover_one_package_per_item_and_honest_scores():
    section = README[README.index("## Known limitations"):]
    assert "One work package per cost item" in section
    assert "many-to-many" in section and "out of scope" in section and "no cost is split" in section
    assert "0.4 and 0.65" in section
    for band in ("0.80", "0.60"):
        assert band in section
    assert config.BAND_HIGH_LIMIT == 0.80 and config.BAND_REVIEW_LIMIT == 0.60
