"""Tasks 18.2 and 18.4: The Stitches page and the technology badges (Requirement 37)."""
import re

import pytest
from streamlit.testing.v1 import AppTest

from app import chrome, theme
from src import config, db, demo, i18n, stitches
from tests.helpers import APP, PROFILE

PAGE = APP / "pages" / "8_The_Stitches.py"
COLORS = {"surface": "#111111", "border": "#222222", "text": "#333333", "accent": "#444444"}


@pytest.fixture(autouse=True)
def clean_registry():
    for sid in list(db._registry):
        db.close_store(sid)
    yield
    for sid in list(db._registry):
        db.close_store(sid)


# --- the data definition ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("lang", i18n.LANGS)
def test_every_part_and_flow_has_text_in_both_languages(lang):
    for part in stitches.PARTS:
        for text in (stitches.part_name(part.key, lang), stitches.part_description(part.key, lang),
                     stitches.tech_label(part.tech_key, lang), stitches.badge_label(part.tech_key, lang)):
            assert text and not text.startswith(("stitch.", "badge.")), (part.key, lang)
            assert "{" not in text
    for flow in stitches.FLOWS:
        text = stitches.flow_label(flow, lang)
        assert text and not text.startswith("stitch.") and "{" not in text


def test_flows_connect_known_parts_and_every_part_is_used():
    keys = {p.key for p in stitches.PARTS}
    assert all(f.src in keys and f.dst in keys and f.src != f.dst for f in stitches.FLOWS)
    assert keys <= {f.src for f in stitches.FLOWS} | {f.dst for f in stitches.FLOWS}
    assert {"nlp_match", "evm_engine", "vision", "llm_reports", "data_store", "streamlit_ui"} <= keys


def test_every_part_points_to_a_real_page_and_every_page_has_a_badge():
    nav_keys = {i.page_key for i in chrome.NAV_ITEMS}
    assert {p.page_key for p in stitches.PARTS} <= nav_keys
    assert set(stitches.PAGE_TECH) == nav_keys == set(i18n.PAGE_KEYS)
    for page, techs in stitches.PAGE_TECH.items():
        assert techs, page


@pytest.mark.parametrize("lang", i18n.LANGS)
def test_badge_texts_contain_no_number(lang):
    for techs in stitches.PAGE_TECH.values():
        for tech in techs:
            assert not re.search(r"\d", stitches.badge_label(tech, lang)), (tech, lang)


@pytest.mark.parametrize("lang", i18n.LANGS)
def test_the_dot_text_holds_every_part_and_arrow_label(lang):
    dot = stitches.to_dot(lang, COLORS)
    assert dot.startswith("digraph stitches {") and dot.rstrip().endswith("}")
    assert dot.count("{") == dot.count("}")
    for part in stitches.PARTS:
        assert f"  {part.key} [label=" in dot
        assert stitches.part_name(part.key, lang) in dot
    for flow in stitches.FLOWS:
        assert f"{flow.src} -> {flow.dst}" in dot and stitches.flow_label(flow, lang) in dot
    for hexcolor in COLORS.values():
        assert hexcolor in dot                                    # the colors come from the caller (the Palette)


def test_technology_names_follow_the_configuration(monkeypatch):
    names = stitches.technology_names()
    assert names["provider"] == "Gemini"
    assert names["text_model"] == config.GEMINI_TEXT_MODEL_ID
    assert names["vision_model"] == config.GEMINI_VISION_MODEL_ID
    assert names["embedding_model"] == config.EMBEDDING_MODEL_NAME
    assert config.GEMINI_VISION_MODEL_ID in stitches.tech_label("vision", "en")
    monkeypatch.setattr(config, "LLM_PROVIDER", "bedrock")
    names = stitches.technology_names()
    assert names["provider"] == "Amazon Bedrock"
    assert names["text_model"] == config.BEDROCK_TEXT_MODEL_ID
    assert config.BEDROCK_TEXT_MODEL_ID in stitches.tech_label("llm", "es")
    assert config.GEMINI_TEXT_MODEL_ID not in stitches.to_dot("en", COLORS)


# --- the page and the badges ---------------------------------------------------------------------------------------

def _run(page, lang="en"):
    at = AppTest.from_file(str(page), default_timeout=90)
    at.session_state["lang"] = lang
    at.session_state["profile"] = dict(PROFILE)
    at.run()
    return at


@pytest.mark.parametrize("lang", i18n.LANGS)
def test_the_page_opens_directly_and_draws_the_diagram_and_a_card_per_part(lang):
    at = _run(PAGE, lang)
    assert not at.exception and not at.error
    charts = at.get("graphviz_chart")
    assert len(charts) == 1
    spec = str(charts[0].proto)
    for part in stitches.PARTS:
        assert stitches.part_name(part.key, lang) in spec.replace("\\n", " ").replace("\\\\n", " ") or part.key in spec
    cards = [m.value for m in at.markdown if m.value.startswith("### ") and "Frankenstein" not in m.value]   # not the sidebar brand
    assert cards == [f"### {stitches.part_name(p.key, lang)}" for p in stitches.PARTS]
    assert i18n.t("stitch.rule", lang) in [i.value for i in at.info]


def test_the_page_states_the_configured_models_only():
    at = _run(PAGE)
    text = " ".join(c.value for c in at.caption)
    assert config.GEMINI_TEXT_MODEL_ID in text and "Bedrock" not in text


def test_the_menu_lists_the_page_and_the_title_is_translated():
    en = _run(PAGE, "en")
    es = _run(PAGE, "es")
    assert [t.value for t in en.title] == ["The Stitches"] and [t.value for t in es.title] == ["Las Costuras"]
    side = " ".join(m.value for m in en.sidebar.markdown) + " ".join(str(x.proto) for x in en.sidebar.get("page_link"))
    assert "The Stitches" in side


@pytest.mark.parametrize("item", chrome.NAV_ITEMS, ids=lambda i: i.page_key)
def test_every_page_shows_its_technology_badges(item):
    at = AppTest.from_file(str(APP / item.path), default_timeout=90)
    at.session_state["lang"] = "en"
    at.session_state["profile"] = dict(PROFILE)
    at.run()
    if "session_id" in at.session_state and item.page_key not in ("welcome", "evm_guide", "stitches"):
        demo.load_demo_portfolio(db.get_store(at.session_state["session_id"])[0])
        at.run()
    assert not at.exception
    html = " ".join(m.value for m in at.markdown)
    for label in stitches.page_badges(item.page_key, "en"):
        assert f"<span class='ff-badge'>{label}</span>" in html, (item.page_key, label)


def test_badge_css_uses_the_palette_only():
    css = theme.css()
    assert ".ff-badge" in css
    assert set(re.findall(r"#[0-9A-Fa-f]{6}\b", css)) <= set(theme.PALETTE.values())


# --- readability of the diagram (visual fix) ------------------------------------------------------------------------

@pytest.mark.parametrize("lang", i18n.LANGS)
def test_the_diagram_runs_top_to_bottom_with_large_text(lang):
    dot = stitches.to_dot(lang, COLORS)
    assert "rankdir=TB" in dot and "rankdir=LR" not in dot
    node_pt = int(re.search(r'node \[[^\]]*fontsize="(\d+)"', dot).group(1))
    edge_pt = int(re.search(r'edge \[[^\]]*fontsize="(\d+)"', dot).group(1))
    assert node_pt >= 16 and edge_pt >= 14
    assert (node_pt, edge_pt) == (stitches.NODE_FONT_PT, stitches.EDGE_FONT_PT)


def test_the_diagram_uses_the_full_container_width():
    source = (APP / "pages" / "8_The_Stitches.py").read_text(encoding="utf-8")
    assert "st.graphviz_chart(stitches.to_dot(lang, PALETTE), width=\"stretch\")" in source
