"""Tasks 18.9 and 18.11: README facts about Kiro and the "Value and market" section (Requirements 39 and 40)."""
import importlib.util
import json
import re
from pathlib import Path

import pytest

from src.matching import AccuracyReport

ROOT = Path(__file__).resolve().parents[2]
README = (ROOT / "README.md").read_text(encoding="utf-8")


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


facts = _load("readme_facts")
caches = _load("generate_caches")


# --- the computation, on a temporary repository -------------------------------------------------------------------

def _fake_repo(tmp_path):
    spec = tmp_path / ".kiro/specs/frankenstein-fiscal-platform"
    spec.mkdir(parents=True)
    (spec / "requirements.md").write_text("### Requirement 1: a\n### Requirement 2: b\n### Requirement 3: c\n", encoding="utf-8")
    (spec / "design.md").write_text("### Property 1: x\n### Property 2: y\ntext\n", encoding="utf-8")
    (spec / "tasks.md").write_text(
        "- [x] 1. one\n  - [x] 1.1 sub\n  - [ ] 1.2 sub\n- [ ]* 2. optional\n  - [ ]* 2.1 x\nplain - [x] not a task\n",
        encoding="utf-8")
    hooks = tmp_path / ".kiro/hooks"
    hooks.mkdir()
    (hooks / "a.kiro.hook").write_text(json.dumps({"name": "guard a", "description": "does A"}), encoding="utf-8")
    steer = tmp_path / ".kiro/steering"
    steer.mkdir()
    (steer / "tech.md").write_text("# Tech\ntext", encoding="utf-8")
    (steer / "other.md").write_text("# Other rules\ntext", encoding="utf-8")
    return tmp_path


def test_facts_are_computed_from_the_files(tmp_path):
    f = facts.facts(_fake_repo(tmp_path), tests=12)
    assert (f["requirements"], f["properties"], f["tasks_done"], f["tasks_total"], f["tests"]) == (3, 2, 2, 5, 12)
    assert f["hooks"] == [{"name": "guard a", "description": "does A"}]
    assert [s["file"] for s in f["steering"]] == ["other.md", "tech.md"]
    assert f["steering"][0]["title"] == "Other rules"            # unknown file: its own title


def test_the_block_lists_every_fact_and_the_test_command(tmp_path):
    block = facts.render_block(facts.facts(_fake_repo(tmp_path), tests=12))
    assert block.startswith(facts.START) and block.endswith(facts.END)
    for needle in ("3 requirements", "2 correctness properties", "2 of 5 tasks", "**guard a**: does A",
                   "12 collected", "python -m pytest -q", "`tech.md`"):
        assert needle in block, needle


def test_writing_the_block_changes_nothing_else(tmp_path):
    f = facts.facts(_fake_repo(tmp_path), tests=7)
    readme = tmp_path / "README.md"
    readme.write_text(f"before\n{facts.START}\nold\n{facts.END}\nafter\n", encoding="utf-8")
    facts.write_readme(readme, f)
    text = readme.read_text(encoding="utf-8")
    assert text.startswith("before\n") and text.endswith(f"{facts.END}\nafter\n") and "old" not in text
    assert facts.current_block(readme) == facts.render_block(f)


def test_a_readme_without_markers_is_refused(tmp_path):
    readme = tmp_path / "README.md"
    readme.write_text("no markers", encoding="utf-8")
    with pytest.raises(SystemExit):
        facts.write_readme(readme, facts.facts(_fake_repo(tmp_path), tests=1))


# --- the real README -------------------------------------------------------------------------------------------------------------

def test_the_readme_block_equals_the_computed_block():
    """No number in the block is typed by hand: after a change run `python scripts/readme_facts.py`."""
    computed = facts.render_block(facts.facts(ROOT))
    assert facts.current_block(ROOT / "README.md") == computed


def test_the_section_links_the_journey_and_the_kiro_folder():
    section = README[README.index("## How it was built with Kiro"):]
    section = section[:section.index("\n## ", 5)]
    assert "docs/kiro-journey.md" in section and "(.kiro/)" in section
    assert "i18n guard" in section and "secrets guard" in section and "python -m pytest -q" in section
    assert (ROOT / "docs" / "kiro-journey.md").is_file()


# --- Value and market -----------------------------------------------------------------------------------------------------------------

def _value_section() -> str:
    section = README[README.index("## Value and market"):]
    return section[:section.index("\n## ", 5)]


def _report() -> AccuracyReport:
    return AccuracyReport(**json.loads((ROOT / "data/synthetic/cache/accuracy.json").read_text(encoding="utf-8")))


def test_the_value_section_shows_both_percentages_and_their_difference_from_accuracy_json():
    rep = _report()
    section = _value_section()
    assert f"{rep.top3 * 100:.1f}%" in section and f"{rep.name_only_top3 * 100:.1f}%" in section
    assert f"{(rep.top3 - rep.name_only_top3) * 100:+.1f} points" in section
    assert "91.5%" in section and "60.5%" in section


def test_the_value_block_equals_what_the_script_writes():
    start, end = caches.VALUE_START, caches.VALUE_END
    assert README.count(start) == 1 and README.count(end) == 1
    block = README[README.index(start):README.index(end) + len(end)]
    assert block == caches.value_block(_report())


def test_the_value_section_is_a_comparison_not_a_pass_or_fail():
    section = _value_section()
    assert "NOT met" not in section and "not met" not in section.lower()
    assert "baseline" in section.lower()


def test_the_value_section_names_the_users_the_pain_and_the_synthetic_data():
    section = _value_section()
    for needle in ("inspectors", "project management offices", "Latin America", "energy and infrastructure",
                   "separate systems", "synthetic", "not from real projects"):
        assert needle in section, needle


def test_the_cache_script_rewrites_only_the_value_block(tmp_path):
    copy = tmp_path / "README.md"
    copy.write_text(README, encoding="utf-8")
    rep = AccuracyReport(n=10, top1=0.5, top3=0.8, target=0.85, meets_target=False,
                         name_only_top1=0.2, name_only_top3=0.4, name_only_meets_target=False)
    caches.write_value(rep, copy)
    after = copy.read_text(encoding="utf-8")
    assert "80.0%" in after and "40.0%" in after and "+40.0 points" in after
    assert after.split(caches.VALUE_END, 1)[1] == README.split(caches.VALUE_END, 1)[1]
    assert after.split(caches.VALUE_START, 1)[0] == README.split(caches.VALUE_START, 1)[0]
