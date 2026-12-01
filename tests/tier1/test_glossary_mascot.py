"""Fiscal Fantasma mascot and the "Ask Fiscal Fantasma" glossary (Req 33).
Requirements: 33.1-33.5
"""
import re
from pathlib import Path
import pytest
from streamlit.testing.v1 import AppTest
from app import chrome, mascot, theme
from src import config, glossary, i18n
ROOT = Path(__file__).resolve().parents[2]
REQUIRED_TERMS = ("bac", "pv", "ev", "ac", "cv", "sv", "cpi", "spi", "eac", "etc", "vac", "tcpi",
                  "s_curve", "physical_progress", "state_alive", "state_zombie", "state_flatline",
                  "band_column", "top3")
@pytest.mark.parametrize("lang", ("en", "es"))
def test_glossary_covers_every_required_term_with_text(lang):
    entries = dict(glossary.glossary_entries(lang))
    assert len(entries) == len(glossary.GLOSSARY_TERMS)          # labels are unique
    for name in REQUIRED_TERMS:
        assert name in glossary.GLOSSARY_TERMS
        label, text = i18n.t(f"gl.{name}", lang), i18n.t(f"help.{name}", lang)
        assert label.strip() and label != f"gl.{name}", name
        assert text.strip() and text != f"help.{name}", name
        assert entries[label].strip()
    assert all("{" not in text for text in entries.values())     # every placeholder was filled
def test_glossary_has_both_languages_for_each_key():
    for name in glossary.GLOSSARY_TERMS:
        for key in (f"gl.{name}", f"help.{name}"):
            assert set(i18n.STRINGS[key]) == {"en", "es"} and all(i18n.STRINGS[key].values()), key
    assert glossary.glossary_entries("en") != glossary.glossary_entries("es")
def test_glossary_reuses_the_tooltip_texts():
    from app import ui_helpers as ui
    for lang in ("en", "es"):
        texts = dict(glossary.glossary_entries(lang))
        for name in ("bac", "cpi", "state_zombie", "band_column", "top3_column"):
            assert texts[i18n.t(f"gl.{name}", lang)] == ui.metric_help(name, lang)
def test_glossary_thresholds_come_from_the_config():
    texts = dict(glossary.glossary_entries("en"))
    assert f"{config.ZOMBIE_THRESHOLD:.2f}" in texts["Zombie"]
    assert f"{config.BAND_HIGH_LIMIT:.2f}" in texts["Confidence bands"]
def test_mascot_is_an_original_inline_svg_in_palette_colors():
    svg = mascot.mascot_svg(56)
    assert svg.startswith("<svg") and svg.endswith("</svg>")
    assert "<title>Fiscal Fantasma</title>" in svg and "role='img'" in svg
    colors = set(re.findall(r"#[0-9A-Fa-f]{6}", svg))
    assert colors and colors <= set(theme.PALETTE.values())
    assert theme.PALETTE["hardhat"] in colors                     # yellow hard hat
    assert "<image" not in svg and "href" not in svg              # nothing external
    assert "kiro" not in svg.lower()
    assert "<script" not in svg.lower()
def test_mascot_title_is_escaped():
    assert "<b>" not in mascot.mascot_svg(40, "<b>x</b>")
def test_hardhat_is_yellow():
    r, g, b = (int(theme.PALETTE["hardhat"][i:i + 2], 16) for i in (1, 3, 5))
    assert r > 200 and g > 180 and b < 80
@pytest.mark.parametrize("page", ("pages/0_Dashboard.py", "pages/3_EVM_Control.py", "pages/6_Site_Report.py"))
def test_pages_show_the_mascot_with_the_tip_and_the_help_panel(page):
    at = AppTest.from_file(str(ROOT / "app" / page), default_timeout=60).run()
    assert not at.exception
    html = " ".join(m.value for m in at.markdown)
    assert "class='ff-mascot'" in html
    assert "Ask Fiscal Fantasma" in [e.label.split(" ", 1)[-1] for e in at.sidebar.expander]
    inner = " ".join(m.value for m in at.sidebar.markdown)
    assert "ff-mascot" in inner
def test_help_panel_is_translated_when_spanish_is_selected():
    at = AppTest.from_file(str(ROOT / "app" / "pages" / "3_EVM_Control.py"), default_timeout=60)
    at.session_state["lang"] = "es"
    at.run()
    assert not at.exception
    assert any("Pregunta a Fiscal Fantasma" in e.label for e in at.sidebar.expander)
    box = next(b for b in at.sidebar.selectbox if b.key == "help_term")
    assert "Curva S" in box.options and "Avance físico" in box.options
    box.select("Curva S").run()
    assert any("Curva S:" in m.value for m in at.sidebar.markdown)
def test_help_panel_lists_every_term_and_explains_the_selected_one():
    at = AppTest.from_file(str(ROOT / "app" / "pages" / "3_EVM_Control.py"), default_timeout=60).run()
    box = next(b for b in at.sidebar.selectbox if b.key == "help_term")
    assert list(box.options) == [l for l, _ in glossary.glossary_entries("en")]
    box.select("CPI").run()
    assert any(m.value.startswith("CPI = EV / AC") for m in at.sidebar.markdown)

def test_empty_state_shows_the_mascot():
    at = AppTest.from_file(str(ROOT / "app" / "pages" / "3_EVM_Control.py"), default_timeout=60).run()
    assert not at.exception
    assert at.info                                                # no projects yet
    assert sum("ff-mascot" in m.value for m in at.markdown) >= 2  # tip + empty state
