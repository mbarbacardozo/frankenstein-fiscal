"""Task 25.7: UX polish pass (Requirement 62). AppTest, no credentials, no network."""
import re
from datetime import date
from pathlib import Path
from types import SimpleNamespace
import pytest
from streamlit.testing.v1 import AppTest
from app import chrome
from src import db, demo, i18n, i18n_audit, ux, user_guide
from tests.helpers import APP, PROFILE
ROOT = Path(__file__).resolve().parents[2]
PAGE_FILES = {i.page_key: APP / i.path for i in chrome.NAV_ITEMS}
@pytest.fixture(autouse=True)
def clean_registry():
    for sid in list(db._registry):
        db.close_store(sid)
    yield
    for sid in list(db._registry):
        db.close_store(sid)
def run(page_key: str, lang: str = "en", demo_loaded: bool = False) -> AppTest:
    at = AppTest.from_file(str(PAGE_FILES[page_key]), default_timeout=120)
    at.session_state["lang"] = lang
    at.session_state["profile"] = dict(PROFILE)
    at.run()
    if demo_loaded:
        demo.load_demo_portfolio(db.get_store(at.session_state["session_id"])[0])
        at.run()
    return at
def html_of(at: AppTest) -> str:
    return " ".join(m.value for m in at.markdown)
# --- pure helpers ---------------------------------------------------------------------------------------------
def test_portfolio_status_counts_projects_and_takes_the_latest_date():
    assert ux.portfolio_status([]) == ux.PortfolioStatus(False, 0, None, False)
    rows = [SimpleNamespace(status_date=date(2026, 11, 23), is_demo=True),
            SimpleNamespace(status_date=date(2026, 11, 30), is_demo=False)]
    st_ = ux.portfolio_status(rows)
    assert (st_.loaded, st_.projects, st_.data_date, st_.demo) == (True, 2, date(2026, 11, 30), True)
    assert ux.welcome_status_text(ux.PortfolioStatus(True, 10, date(2026, 11, 30), True), "en") == \
        "Demo portfolio loaded (10 projects, data date 2026-11-30)"
    assert ux.welcome_status_text(ux.PortfolioStatus(True, 10, date(2026, 11, 30), True), "es") == \
        "Portafolio demo cargado (10 proyectos, fecha de datos 2026-11-30)"
@pytest.mark.parametrize("total,pages,expected", [(0, 0, 0), (5, 0, 5), (8, 0, 8), (30, 0, 8), (30, 1, 16), (30, 9, 30)])
def test_visible_count_caps_at_eight_and_grows_by_eight(total, pages, expected):
    assert ux.visible_count(total, pages) == expected
    shown, hidden = ux.split_visible(list(range(total)), pages)
    assert len(shown) == expected and hidden == total - expected
def test_board_sort_puts_critical_first_and_numbers_ids_numerically():
    sev = ("critical", "watch", "verify", "match")
    items = [("watch", "FF-2"), ("match", "FF-1"), ("critical", "FF-12"), ("critical", "FF-3")]
    assert sorted(items, key=lambda x: ux.board_sort_key(x[0], x[1], sev)) == [
        ("critical", "FF-3"), ("critical", "FF-12"), ("watch", "FF-2"), ("match", "FF-1")]
# --- 1. Welcome -----------------------------------------------------------------------------------------------
def test_welcome_offers_the_load_button_then_shows_the_loaded_state():
    at = run("welcome")
    assert any(b.label == "Load demo portfolio" for b in at.button)
    assert "No portfolio loaded" in html_of(at)
    next(b for b in at.button if b.key == "welcome_load_demo").click()
    at.run()
    assert not at.exception
    assert any("Demo portfolio loaded (10 projects, data date 2026-11-30)" in s.value for s in at.success)
    assert not any(b.key == "welcome_load_demo" for b in at.button)
    assert "Portfolio loaded · 10 projects" in html_of(at)
def test_start_demo_loads_the_demo_when_missing_and_opens_the_dashboard():
    at = run("welcome")
    next(b for b in at.button if b.key == "start_demo").click()
    at.run()
    assert not at.exception
    store = db.get_store(at.session_state["session_id"])[0]
    assert len(db.list_projects(store)) == 10
# --- 2. Top bar -----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("lang", i18n.LANGS)
@pytest.mark.parametrize("page_key", list(PAGE_FILES))
def test_every_page_has_the_top_bar_with_name_status_and_date(page_key, lang):
    at = run(page_key, lang, demo_loaded=True)
    assert not at.exception
    bars = [m.value for m in at.markdown if "ff-topbar" in m.value and "<style>" not in m.value]
    assert len(bars) == 1
    bar = bars[0]
    assert i18n.t(f"nav.{page_key}", lang) in bar
    assert i18n.t("topbar.loaded", lang, n=10) in bar and "2026-11-30" in bar
def test_top_bar_says_when_nothing_is_loaded_and_the_css_pins_and_wraps_it():
    bar = next(m.value for m in run("dashboard").markdown if "class='ff-topbar'" in m.value)
    assert "No portfolio loaded" in bar and "n/d" in bar
    from app import theme
    css = theme.css()
    assert "position: sticky" in css and ".ff-topbar {" in css and "flex-wrap: wrap" in css
    assert "@media (max-width: 640px)" in css
# --- 3 and 4. Deviation Board ---------------------------------------------------------------------------------
def board(lang: str = "en") -> AppTest:
    at = run("deviation_board", lang, demo_loaded=True)
    return at
def card_keys(at: AppTest, scope: str) -> list[str]:
    return [b.key for b in at.button if b.key and b.key.startswith(f"details_{scope}_")]
def test_each_column_shows_at_most_eight_cards_most_severe_first_and_keeps_the_count():
    at = board()
    assert [m.value for m in at.metric][:1] == ["56"]
    keys = card_keys(at, "detected")
    assert len(keys) == 8
    states = at.session_state["deviation_board"]["states"]
    order = [states[k.rsplit("_", 1)[1]].ticket.severity for k in keys]
    sev = ("critical", "watch", "verify", "match")
    assert order == sorted(order, key=sev.index)
    assert any(c.value == "Showing 8 of 56, most severe first" for c in at.caption)
    more = next(b for b in at.button if b.key == "more_detected")
    assert more.label == "Show more (48)"
    more.click()
    at.run()
    assert len(card_keys(at, "detected")) == 16
    assert [m.value for m in at.metric][:1] == ["56"]
def test_details_open_in_a_dialog_with_evidence_source_and_decision_buttons():
    at = board()
    next(b for b in at.button if b.key == "analyse_all").click()
    at.run()
    while not any(b.key == "details_ready_FF-10" for b in at.button):     # beyond the 8 most severe cards
        next(b for b in at.button if b.key == "more_ready").click()
        at.run()
    next(b for b in at.button if b.key == "details_ready_FF-10").click()
    at.run()
    assert not at.exception
    assert any(b.key == "approve_FF-10" for b in at.button) and any(b.key == "reject_FF-10" for b in at.button)
    assert any("Proposed action" in m.value for m in at.markdown)
    assert any(c.value.startswith("Source: AI (cached)") for c in at.caption)
    source = (APP / "pages" / "9_Deviation_Board.py").read_text(encoding="utf-8")
    assert "@st.dialog" in source and "ffcard-board-detail" not in source and 'board.get("selected")' not in source
def test_a_ticket_not_ready_has_no_decision_buttons_in_the_dialog():
    at = board()
    next(b for b in at.button if b.key == "details_detected_FF-1").click()
    at.run()
    assert not any(b.key in ("approve_FF-1", "reject_FF-1") for b in at.button)
    assert any(i.value for i in at.info)                      # "No analysis yet"
@pytest.mark.parametrize("lang", i18n.LANGS)
def test_card_buttons_are_short_stacked_and_full_width(lang):
    for key in ("btn_details", "btn_run", "btn_take", "btn_hand", "btn_forward", "btn_back"):
        assert len(i18n.t(f"board.{key}", lang)) <= 16, (key, lang)
    source = (APP / "pages" / "9_Deviation_Board.py").read_text(encoding="utf-8")
    card = source[source.index("def _card("):source.index("def _column(")]
    assert "st.columns" not in card and card.count('width="stretch"') >= 5
# --- 5. Responsive text and Spanish leftovers -----------------------------------------------------------------
def test_dashboard_card_leaves_room_between_the_values_and_the_button():
    from app import theme
    css = theme.css()
    assert ".ff-stats {" in css and "margin-bottom: 1rem" in css and "flex-wrap: wrap" in css
    assert "white-space: normal" in css and "overflow-wrap: anywhere" in css
@pytest.mark.parametrize("page_key", ["deviation_board", "semantic_match"])
def test_the_all_option_reads_todos_in_spanish(page_key):
    at = run(page_key, "es", demo_loaded=True)
    options = [o for s in at.selectbox for o in s.options]
    assert "Todos" in options and "All" not in options
@pytest.mark.parametrize("page_key", ["welcome", "dashboard", "deviation_board", "user_guide", "evm_control"])
def test_no_english_left_in_the_spanish_view(page_key):
    at = run(page_key, "es", demo_loaded=True)
    texts = [re.sub(r"<[^>]+>", " ", e.value) for e in at.markdown if "<style>" not in e.value] + \
            [e.value for e in at.caption] + [b.label for b in at.button] + \
            [o for s in at.selectbox for o in s.options] + [m.label for m in at.metric]
    left = [x for x in texts if i18n_audit.find_untranslated(x, "es", ignore=_ignore())]
    assert left == [], left
def _ignore():
    return ("FF", "Fiscal Fantasma", "Kiro", "GitHub", "Montserrat Barba Cardozo")
# --- 6. User Guide --------------------------------------------------------------------------------------------
def test_user_guide_page_lists_every_step_in_both_languages_and_links_the_evm_guide():
    for lang in i18n.LANGS:
        at = run("user_guide", lang)
        assert not at.exception
        assert at.title[0].value == i18n.t("nav.user_guide", lang)
        assert [e.label for e in at.expander if e.label[0].isdigit()] == [s.title for s in user_guide.sections(lang)]
        assert any(user_guide.text(lang, "formulas") in m.value for m in at.markdown)
        assert any(c.value == i18n.t("nav.evm_guide", lang) for c in at.caption)      # page-link fallback in AppTest
    assert 'chrome.PAGE_PATHS["evm_guide"]' in (APP / "pages" / "10_User_Guide.py").read_text(encoding="utf-8")
def test_user_guide_covers_each_requested_topic_and_names_real_buttons():
    en = user_guide.markdown("en")
    for word in ("Load demo portfolio", "Dashboard", "Semantic Match", "EVM Control", "Visual Inspection",
                 "Deviation Board", "Site Report", "EVM Guide"):
        assert word in en, word
    for lang in i18n.LANGS:
        text = user_guide.markdown(lang)
        for key in ("common.load_demo", "board.btn_details", "board.btn_run", "board.btn_approve",
                    "board.btn_reject", "board.view", "nav.evm_guide"):
            assert i18n.t(key, lang) in text, (key, lang)
        assert i18n.t("board.btn_more", lang, n="").split("(")[0].strip() in text
def test_docs_user_guide_matches_the_page_content_and_the_readme_links_it():
    doc = (ROOT / "docs" / "user-guide.md").read_text(encoding="utf-8")
    assert doc == user_guide.document()
    assert "docs/user-guide.md" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert "(.+)" not in doc
def test_user_guide_text_has_no_english_in_spanish():
    for sec in user_guide.sections("es"):
        for line in (sec.title, *sec.steps):
            found = i18n_audit.find_untranslated(line.replace("*", ""), "es", ignore=("Alive", "Zombie", "Flatline"))
            assert found == [], (line, found)
# --- 7. Footer ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("lang,built", [("en", "Built with Kiro by Montserrat Barba Cardozo"),
                                        ("es", "Hecho con Kiro por Montserrat Barba Cardozo")])
@pytest.mark.parametrize("page_key", ["welcome", "dashboard", "user_guide", "deviation_board"])
def test_footer_has_author_license_and_both_links(page_key, lang, built):
    at = run(page_key, lang, demo_loaded=page_key != "welcome")
    footer = next(m.value for m in at.markdown if m.value.startswith("<div class='ff-footer'>"))
    assert built in footer and "AGPL-3.0" in footer
    assert f"href='{ux.GITHUB_URL}'" in footer
    # AppTest cannot resolve page links from a single page file, so the footer falls back to a caption
    if page_key != "welcome":                      # the entry page resolves page links, the others fall back to a caption
        assert any(c.value == i18n.t("footer.guide", lang) for c in at.caption)
    assert 'st.page_link(PAGE_PATHS["user_guide"]' in (APP / "chrome.py").read_text(encoding="utf-8")


@pytest.mark.parametrize("n,en,es", [(1, "Portfolio loaded · 1 project", "Portafolio cargado · 1 proyecto"),
                                     (2, "Portfolio loaded · 2 projects", "Portafolio cargado · 2 proyectos"),
                                     (10, "Portfolio loaded · 10 projects", "Portafolio cargado · 10 proyectos")])
def test_top_bar_status_uses_the_singular_for_one_project(n, en, es):
    status = ux.PortfolioStatus(True, n, date(2026, 11, 30), False)
    assert ux.status_text(status, "en") == en and ux.status_text(status, "es") == es


def test_welcome_status_uses_the_singular_for_one_project():
    status = ux.PortfolioStatus(True, 1, date(2026, 11, 30), True)
    assert ux.welcome_status_text(status, "en") == "Demo portfolio loaded (1 project, data date 2026-11-30)"
    assert ux.welcome_status_text(status, "es") == "Portafolio demo cargado (1 proyecto, fecha de datos 2026-11-30)"
