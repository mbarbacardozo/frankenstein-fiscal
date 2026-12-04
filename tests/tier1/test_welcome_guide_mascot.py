"""Welcome page (never a gate), EVM Guide, KPI bar, alert panel and the floating mascot."""
import re
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from app import chrome, mascot, theme
from src import ux, db, demo, glossary, guide, i18n
from tests.helpers import APP, PROFILE

PAGE_FILES = {
    "welcome": APP / "Home.py",
    "dashboard": APP / "pages" / "0_Dashboard.py",
    "project_upload": APP / "pages" / "1_Project_Upload.py",
    "semantic_match": APP / "pages" / "2_Semantic_Match.py",
    "evm_control": APP / "pages" / "3_EVM_Control.py",
    "visual_inspection": APP / "pages" / "4_Visual_Inspection.py",
    "progress_report": APP / "pages" / "5_Progress_Report.py",
    "site_report": APP / "pages" / "6_Site_Report.py",
    "evm_guide": APP / "pages" / "7_EVM_Guide.py",
    "stitches": APP / "pages" / "8_The_Stitches.py",
    "user_guide": APP / "pages" / "10_User_Guide.py",
}


@pytest.fixture(autouse=True)
def clean_registry():
    for sid in list(db._registry):
        db.close_store(sid)
    yield
    for sid in list(db._registry):
        db.close_store(sid)


def _run(page, lang="en", demo_loaded=False, profile=False):
    at = AppTest.from_file(str(PAGE_FILES[page]), default_timeout=90)
    at.session_state["lang"] = lang
    if profile:
        at.session_state["profile"] = dict(PROFILE)
    at.run()
    if demo_loaded:
        store, _ = db.get_store(at.session_state["session_id"])
        demo.load_demo_portfolio(store)
        at.run()
    return at


def _text(at):
    return " ".join([m.value for m in at.markdown] + [c.value for c in at.caption] +
                    [s.value for s in at.subheader] + [b.label for b in at.button])


# --- Welcome ----------------------------------------------------------------------------------------------

def test_welcome_never_gates_access():
    at = _run("welcome")
    assert not at.exception
    assert not at.text_input and not at.get("form") and not at.get("password") if hasattr(at, "get") else True
    assert not at.text_input
    assert "profile" not in at.session_state                     # nothing was required to see the page
    text = _text(at)
    assert "AI project control for oil and gas capital projects" in text
    assert "Enter the haunted portfolio" in text and "Start demo" in text
    assert "Synthetic data only. No account needed." in text


def test_welcome_shows_the_six_module_cards_and_the_full_menu():
    at = _run("welcome")
    text = _text(at)
    for name in ("Project Upload", "Semantic Match", "EVM Control", "Visual Inspection", "Progress Report",
                 "Site Report"):
        assert name in text
    side = " ".join(m.value for m in at.sidebar.markdown) + " " + " ".join(
        str(x.proto) for x in at.sidebar.get("page_link"))
    for name in ("Welcome", "Dashboard", "Project Upload", "Semantic Match", "EVM Control", "Visual Inspection",
                 "Progress Report", "Site Report", "EVM Guide", "The Stitches"):
        assert name in side, name                                # the whole menu is visible from the first second
    assert len(at.get("page_link")) >= 6                         # one link per module card


def test_start_demo_is_an_optional_shortcut_that_loads_the_demo():
    at = _run("welcome")
    next(b for b in at.button if b.key == "start_demo").click().run()
    assert not at.exception
    store, _ = db.get_store(at.session_state["session_id"])
    assert len(db.list_projects(store)) == 10


@pytest.mark.parametrize("page", list(PAGE_FILES))
def test_every_page_opens_directly_without_the_welcome_page(page):
    at = _run(page, demo_loaded=page not in ("welcome", "evm_guide", "stitches"))
    assert not at.exception, page
    assert not at.error, page


def test_pages_are_reachable_by_their_english_url_names():
    names = sorted(p.stem.split("_", 1)[1] for p in (APP / "pages").glob("*.py"))
    assert "EVM_Control" in names and "Dashboard" in names and "EVM_Guide" in names and "The_Stitches" in names


# --- Dashboard, EVM Control: KPI bar and alerts ------------------------------------------------------------

def test_kpi_bar_and_alert_summary_on_the_dashboard():
    at = _run("dashboard", demo_loaded=True, profile=True)
    labels = {m.label: m.value for m in at.metric}
    assert labels["Projects"] == "10"
    assert labels["🟢 Alive"] == "3" and labels["🟠 Zombie"] == "4" and labels["🔴 Flatline"] == "3"
    assert labels["🚨 Critical alerts"] == "3"
    assert labels["Portfolio BAC"].startswith("$") and labels["Portfolio BAC"].endswith("M")
    assert "Variance alerts" in [s.value for s in at.subheader]
    assert any("not values mandated by PMI" in c.value for c in at.caption)


def test_evm_control_shows_the_kpi_bar_and_the_alert_panel():
    at = _run("evm_control", demo_loaded=True, profile=True)
    assert "Projects" in {m.label for m in at.metric}
    assert any("Variance alert:" in m.value for m in at.markdown)
    assert any("not values mandated by PMI" in c.value for c in at.caption)


def test_critical_project_gets_the_change_request_action():
    at = AppTest.from_file(str(PAGE_FILES["evm_control"]), default_timeout=90)
    at.session_state["profile"] = dict(PROFILE)
    at.run()
    store, _ = db.get_store(at.session_state["session_id"])
    demo.load_demo_portfolio(store)
    at.session_state["selected_project"] = "P06"
    at.run()
    text = " ".join(m.value for m in at.markdown)
    assert "Consider a change request (re-baseline or additional budget) through integrated change control." in text


# --- EVM Guide ------------------------------------------------------------------------------------------------------

def test_guide_has_every_term_in_both_languages_with_formula_and_example():
    values = guide.example_values("en")
    assert values and values["project"] == "P01"
    for lang in ("en", "es"):
        values = guide.example_values(lang)
        for term in guide.GUIDE_TERMS:
            texts = guide.term_texts(term, lang, values)
            assert all(v.strip() and "{" not in v and f"guide.{term}" not in v for v in texts.values()), (term, lang)


def test_guide_example_numbers_come_from_the_apps_own_calculation():
    from src import detail
    store = db.get_store("guide-check")[0]
    demo.load_demo_portfolio(store)
    view = detail.build_project_detail(store, detail.find_project(store, "P01"))
    values = guide.example_values("en")
    assert values["ev"] == f"{view.metrics.ev:,.0f}" and values["ac"] == f"{view.metrics.ac:,.0f}"
    assert values["cpi"] == f"{view.metrics.cpi:.2f}" and values["bac"] == f"{view.metrics.bac:,.0f}"


def test_guide_page_ends_with_exactly_the_three_official_references():
    at = _run("evm_guide")
    assert not at.exception
    refs = [m.value for m in at.markdown if m.value.startswith("- [")]
    assert refs == [
        "- [PMI, The Standard for Earned Value Management](https://www.pmi.org/standards/earned-value-management)",
        "- [U.S. GAO, Cost Estimating and Assessment Guide (GAO-20-195G)](https://www.gao.gov/products/GAO-20-195G)",
        "- [U.S. GAO, Schedule Assessment Guide (GAO-16-89G)](https://www.gao.gov/products/GAO-16-89G)",
    ]
    assert len(at.expander) >= len(guide.GUIDE_TERMS)


def test_every_glossary_term_that_has_a_guide_entry_links_to_it():
    for name in glossary.GLOSSARY_TERMS:
        target = guide.guide_term_for(name)
        assert target is None or target in guide.GUIDE_TERMS
    assert all(guide.guide_term_for(n) for n in ("bac", "cpi", "s_curve", "state_zombie"))


def test_glossary_read_more_opens_the_guide_on_that_term():
    at = _run("evm_control", profile=True)
    at.sidebar.selectbox(key="help_term").select("CPI").run()
    btn = next(b for b in at.sidebar.button if b.key == "help_read_more")
    btn.click().run()
    assert at.session_state[guide.FOCUS_KEY] == "cpi" or at.session_state.get("guide_focus") in (None, "cpi")


# --- Floating mascot -------------------------------------------------------------------------------------------------

def test_floating_css_is_fixed_bottom_right_animated_and_respects_reduced_motion():
    css = mascot.floating_css()
    assert "position: fixed" in css and "right:" in css and "bottom:" in css
    assert "animation: ff-float" in css and "@keyframes ff-float" in css
    reduced = css[css.index("prefers-reduced-motion"):]
    assert "animation: none" in reduced
    colors = set(re.findall(r"#[0-9A-Fa-f]{6}\b", css))
    assert colors <= set(theme.PALETTE.values())                              # colors come from the palette only


def test_the_bubble_is_an_overlay_that_reserves_no_layout_space():
    css = mascot.floating_css()
    # the page only keeps the original small gutter for the mascot itself, as before the bubble
    assert re.findall(r"\.block-container \{\{? ?padding-[a-z]+: [^;]+;", css) == [
        f".block-container {{ padding-right: {mascot.FLOAT_SIZE_PX + 40}px;"]
    assert "padding-bottom" not in css
    bubble = css[css.index(".ff-bubble {"):]
    bubble = bubble[:bubble.index("}")]
    assert "position: fixed" in bubble and "display: none" not in bubble                # an overlay on the viewport
    assert f"max-width: {mascot.BUBBLE_MAX_WIDTH_PX}px" in bubble and mascot.BUBBLE_MAX_WIDTH_PX == 260
    beside = mascot.MASCOT_RIGHT_PX + mascot.FLOAT_SIZE_PX + 8 + 12
    assert f"right: {beside}px" in bubble and f"bottom: {mascot.MASCOT_BOTTOM_PX + 8}px" in bubble   # left of it
    narrow = css[css.index(f"max-width: {mascot.BUBBLE_STACK_MAX_PX}px"):]
    narrow = narrow[:narrow.index("@media")]
    above = mascot.MASCOT_BOTTOM_PX + mascot.FLOAT_SIZE_PX + 8 + mascot.STACK_GAP_PX
    assert f"right: {mascot.MASCOT_RIGHT_PX}px; bottom: {above}px" in narrow and "display: none" not in narrow
    phone = css[css.index("max-width: 767px"):]
    assert phone.index("max-width: 767px") < phone.index(".ff-bubble")                 # phone rule wins (comes last)
    assert css.index(f"max-width: {mascot.BUBBLE_STACK_MAX_PX}px") < css.index("max-width: 767px")


@pytest.mark.parametrize("lang", ("en", "es"))
def test_every_page_has_a_mascot_tip_in_both_languages(lang):
    for key in i18n.PAGE_KEYS:
        tip = i18n.t(f"mascot.tip.{key}", lang)
        assert tip != f"mascot.tip.{key}" and 0 < len(tip) <= 120, key


def test_mascot_tips_follow_the_page_and_the_popover_holds_the_glossary():
    at = _run("evm_control", profile=True)
    html = " ".join(m.value for m in at.markdown)
    assert "CPI below 1.00 means the project spends more than it earns." in html
    assert "ff-bubble" in html and "ff-float" in html
    assert any(b.key == "float_help_term" for b in at.selectbox)
    at = _run("visual_inspection", profile=True, demo_loaded=True)
    assert "P03 reports 80%... but the photo shows about 5%. Haunted?" in " ".join(m.value for m in at.markdown)


def test_the_p03_tip_needs_p03_in_the_loaded_portfolio():
    at = _run("visual_inspection", profile=True)             # nothing loaded
    html = " ".join(m.value for m in at.markdown)
    assert "P03" not in html.split("ff-bubble")[1].split("</div>")[0]
    assert i18n.t("mascot.tip.visual_inspection_generic", "en") in html
    assert ux.mascot_tip_key("visual_inspection", ["P01"]) == "mascot.tip.visual_inspection_generic"
    assert ux.mascot_tip_key("visual_inspection", ["P01", "P03"]) == "mascot.tip.visual_inspection"
    assert ux.mascot_tip_key("evm_control", []) == "mascot.tip.evm_control"


def test_theme_has_no_new_hex_colors_outside_the_palette_in_app():
    for path in (APP).rglob("*.py"):
        if path.name == "theme.py":
            continue
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"#[0-9A-Fa-f]{6}\b", text), path.name


# --- welcome page visual fixes -------------------------------------------------------------------------------------------

def test_the_title_is_one_word_per_line_and_never_breaks_inside_a_word():
    for lang in ("en", "es"):
        at = _run("welcome", lang)
        hero = next(m.value for m in at.markdown if "ff-hero-name" in m.value and "<h1" in m.value)
        assert "<span>Frankenstein</span><span>Fiscal</span>" in hero
    css = theme.css()
    rule = css[css.index(".ff-hero .ff-hero-name"):].split("}")[0]
    assert "word-break: normal" in rule and "overflow-wrap: normal" in rule and "hyphens: none" in rule
    assert "clamp(" in rule                                              # the size shrinks with the width
    assert "white-space: nowrap" in css[css.index(".ff-hero .ff-hero-name span"):].split("}")[0]
    assert "flex-wrap: wrap" in css[css.index(".ff-hero {"):].split("}")[0]   # the mascot wraps above on narrow screens


@pytest.mark.parametrize("lang,label", (("en", "Watch demo · ≈ 60 s"), ("es", "Ver demo · ≈ 60 s")))
def test_the_demo_buttons_have_a_full_row_and_wrap_instead_of_truncating(lang, label):
    at = _run("welcome", lang)
    assert label in [b.label for b in at.button]
    css = theme.css()
    rule = css[css.index('div[class*="st-key-ffcard-enter"] .stButton button {'):].split("}")[0]
    assert "white-space: normal" in rule and "height: auto" in rule
    # the buttons sit directly in the card, not in a two-column row
    card_columns = [c for c in at.columns if any(getattr(b, "key", "") in ("start_demo", "watch_demo") for b in c.children.values())]
    assert not card_columns
