"""Large tables: filters, search, pagination, the candidates dialog, the wide-table helper and the top bar."""
import re
from pathlib import Path
import pytest
from hypothesis import given, strategies as st
from streamlit.testing.v1 import AppTest
from app import theme, ui_helpers as ui
from src import db, demo, match_view, table_view
from tests.helpers import _TableParser, wide_tables
APP = Path(__file__).resolve().parents[2] / "app"
PAGE = str(APP / "pages" / "2_Semantic_Match.py")
@pytest.fixture(autouse=True)
def clean_registry():
    for sid in list(db._registry):
        db.close_store(sid)
    yield
    for sid in list(db._registry):
        db.close_store(sid)
@pytest.fixture
def demo_store():
    store, _ = db.get_store("lt")
    demo.load_demo_portfolio(store)
    return store
def _page(lang: str = "en") -> AppTest:
    at = AppTest.from_file(PAGE, default_timeout=60)
    at.session_state["lang"] = lang
    at.run()
    store, _ = db.get_store(at.session_state["session_id"])
    demo.load_demo_portfolio(store)
    return at.run()
# --- filters (pure) -------------------------------------------------------------------------------------------
def test_each_filter_keeps_only_matching_rows(demo_store):
    rows = match_view.match_rows(demo_store)
    F = match_view.MatchFilters
    p01 = match_view.apply_filters(rows, F(project="P01"))
    assert p01 and {r.project_id for r in p01} == {"P01"} and len(p01) < len(rows)
    chapter = match_view.chapter_options(rows, "P01")[2]
    assert {r.chapter for r in match_view.apply_filters(rows, F(project="P01", chapter=chapter))} == {chapter}
    band = match_view.apply_filters(rows, F(bands=("review",)))
    assert band and {r.band for r in band} == {"review"}
    sc = match_view.apply_filters(rows, F(score_min=0.4, score_max=0.65))
    assert sc and all(0.4 <= r.score <= 0.65 for r in sc)
    big = match_view.apply_filters(rows, F(min_amount=200_000))
    assert big and all(r.amount >= 200_000 for r in big) and len(big) < len(rows)
    q = rows[0]
    assert q in match_view.apply_filters(rows, F(query=q.code.upper()))
    assert q in match_view.apply_filters(rows, F(query=q.description.upper()[:12]))
def test_manual_filter_yes_no(demo_store):
    rows = match_view.match_rows(demo_store, "P01")
    from src import matching
    target = rows[0]
    matching.reassign_match(demo_store, target.cost_item_id, match_view.reassign_options(demo_store, target.cost_item_id)[0][0])
    rows = match_view.match_rows(demo_store, "P01")
    yes = match_view.apply_filters(rows, match_view.MatchFilters(manual=True))
    no = match_view.apply_filters(rows, match_view.MatchFilters(manual=False))
    assert [r.cost_item_id for r in yes] == [target.cost_item_id]
    assert len(yes) + len(no) == len(rows) and not {r.cost_item_id for r in yes} & {r.cost_item_id for r in no}
def test_default_filters_change_nothing(demo_store):
    rows = match_view.match_rows(demo_store)
    assert match_view.apply_filters(rows, match_view.MatchFilters()) == rows
def test_candidate_rows_are_the_top3_with_bands(demo_store):
    row = match_view.match_rows(demo_store, "P01")[0]
    cands = match_view.candidate_rows(row)
    assert [c["rank"] for c in cands] == [1, 2, 3][:len(cands)]
    assert [(c["code"], c["score"]) for c in cands] == [(c, s) for c, _, s in row.candidates]
# --- search and pagination (pure) -----------------------------------------------------------------------------
@given(st.integers(0, 400), st.integers(-3, 40), st.integers(1, 60))
def test_pagination_bounds_are_always_valid(total, page, size):
    info = table_view.paginate(total, page, size)
    assert 1 <= info.page <= info.pages and 0 <= info.start <= info.end <= total
    assert info.end - info.start <= size
    assert (info.end - info.start) > 0 or total == 0
def test_pages_cover_every_row_once():
    items = list(range(306))
    seen, page = [], 1
    while True:
        chunk, info = table_view.page_slice(items, page)
        seen += chunk
        if not info.has_next:
            break
        page += 1
    assert seen == items and info.pages == 13
def test_range_label_values():
    info = table_view.paginate(306, 2)
    assert table_view.range_label_values(info) == {"first": 26, "last": 50, "total": 306}
    assert table_view.range_label_values(table_view.paginate(0)) == {"first": 0, "last": 0, "total": 0}
    assert table_view.range_label_values(table_view.paginate(306, 99))["last"] == 306
def test_a_new_signature_goes_back_to_page_one():
    state: dict = {}
    assert table_view.page_after_change(state, "k", ("a",)) == 1
    assert table_view.page_after_change(state, "k", ("a",), requested=4) == 4
    assert table_view.page_after_change(state, "k", ("a",)) == 4
    assert table_view.page_after_change(state, "k", ("b",)) == 1
def test_search_is_case_insensitive_over_every_field():
    rows = [{"A": "Soldadura API 5L", "B": "x"}, {"A": "Tendido", "B": "SOLD"}, {"A": "otro", "B": "y"}]
    assert len(table_view.search_dict_rows(rows, "soldadura")) == 1
    assert len(table_view.search_dict_rows(rows, "  SOLD ")) == 2
    assert table_view.search_dict_rows(rows, "") == rows
def test_large_threshold_is_more_than_25_rows():
    assert not table_view.is_large(25) and table_view.is_large(26)
# --- the helper keeps its escaping ----------------------------------------------------------------------------
def test_large_table_escapes_cells_and_action_targets():
    rows = [{"Code": "<b>1</b>$", "Text": "a&b"}]
    markup = ui.wide_table_html(rows, large=True, action_targets=["k'\"<x>"], action_header="Act", action_label="<go>")
    assert "ff-table-large" in markup and "data-ff-top" in markup and "ff-sticky" in markup
    inner = markup.split("<tbody>", 1)[1]
    assert "<b>" not in inner and "$" not in markup
    assert "data-ff-target='k&#x27;&quot;&lt;x&gt;'" in markup and "&lt;go&gt;" in markup
    parsed = _TableParser()
    parsed.feed(markup)
    assert parsed.rows[1][:2] == ["<b>1</b>$", "a&b"]
def test_default_table_is_unchanged_by_the_large_options():
    markup = ui.wide_table_html([{"A": "x"}])
    assert markup.startswith("<div class='ff-table-scroll'>") and "ff-sticky" not in markup
# --- the page ---------------------------------------------------------------------------------------------------
def test_page_opens_on_p01_with_25_rows_and_a_range_label():
    at = _page()
    assert not at.exception
    assert at.selectbox(key="match_project").value == "P01"
    assert "All" in at.selectbox(key="match_project").options
    table = wide_tables(at)[0]
    assert len(table) == 25 and table[0]["Code"] == "1.1.1"
    assert "Project" not in table[0]                              # one project: the column is redundant
    labels = " ".join(m.value for m in at.markdown)
    assert "Rows 1-25 of 32" in labels and "page 1 of 2" in labels
    assert at.button(key="match_items_prev").disabled and not at.button(key="match_items_next").disabled
def test_all_projects_shows_306_rows_in_13_pages_and_a_project_column():
    at = _page()
    at.selectbox(key="match_project").select("All").run()
    assert "Rows 1-25 of 306" in " ".join(m.value for m in at.markdown)
    assert "page 1 of 13" in " ".join(m.value for m in at.markdown)
    assert wide_tables(at)[0][0]["Project"] == "P01"
def test_next_page_and_filter_change_resets_to_page_one():
    at = _page()
    at.button(key="match_items_next").click().run()
    text = " ".join(m.value for m in at.markdown)
    assert "Rows 26-32 of 32" in text and len(wide_tables(at)[0]) == 7
    at.text_input(key="match_query").set_value("mov").run()
    text = " ".join(m.value for m in at.markdown)
    assert "Rows 1-" in text and "page 1 of 1" in text
    assert all("mov" in (r["Code"] + r["Description"]).lower() for r in wide_tables(at)[0])
def test_search_by_code_and_clear_filters():
    at = _page()
    at.text_input(key="match_query").set_value("2.1.1").run()
    assert [r["Code"] for r in wide_tables(at)[0]] == ["2.1.1"]
    at.button(key="match_clear").click().run()
    assert not at.exception
    assert at.text_input(key="match_query").value == "" and len(wide_tables(at)[0]) == 25
def test_filter_grid_has_every_filter_and_no_matches_message():
    at = _page()
    for key in ("match_project", "match_chapter", "match_manual"):
        assert at.selectbox(key=key)
    assert at.multiselect(key="match_bands") and at.slider(key="match_score") and at.number_input(key="match_amount")
    at.number_input(key="match_amount").set_value(10_000_000.0).run()
    assert not at.exception and any("No cost items match" in i.value for i in at.info)
def test_unmatched_table_follows_the_project_and_has_candidate_buttons():
    at = _page()
    tables = wide_tables(at)
    assert len(tables) == 2 and all(r["Candidates"] == "View candidates" for r in tables[1])
    assert any(b.key and b.key.startswith("ffhidden-match_unmatched-") for b in at.button)
def test_view_candidates_opens_the_dialog_with_scores_and_reassign():
    at = _page()
    store, _ = db.get_store(at.session_state["session_id"])
    first = next(b for b in at.button if b.key and b.key.startswith("ffhidden-match_items-"))
    item_id = int(first.key.rsplit("-", 1)[1])
    first.click().run()
    assert not at.exception
    row = next(r for r in match_view.match_rows(store) if r.cost_item_id == item_id)
    dialog_tables = [t for t in wide_tables(at) if t and "Package" in t[0] and "Score" in t[0] and len(t) <= 3]
    assert dialog_tables
    shown = [(c["Package"], c["Score"]) for c in dialog_tables[0]]
    assert shown == [(c, f"{s:.2f}") for c, _, s in row.candidates]
    assert at.selectbox(key=f"cand_pkg_{item_id}").options[0].split()[0] == row.candidates[0][0]
    # AppTest reruns the whole script on any widget change, which closes the dialog: press the row button,
    # choose the package and confirm in one run, as a user does inside the open dialog.
    option = at.selectbox(key=f"cand_pkg_{item_id}").options[1]
    first = next(b for b in at.button if b.key == f"ffhidden-match_items-{item_id}")
    first.click()
    at.selectbox(key=f"cand_pkg_{item_id}").set_value(option)
    at.button(key=f"cand_confirm_{item_id}").click()
    at.run()
    assert not at.exception
    after = next(r for r in match_view.match_rows(store) if r.cost_item_id == item_id)
    assert after.manual and after.wbs_code == option.split()[0]
def test_spanish_labels_and_no_english_left():
    at = _page("es")
    assert not at.exception
    labels = [s.label for s in at.selectbox] + [s.label for s in at.slider] + [b.label for b in at.button]
    for expected in ("Capítulo / etapa", "Rango de puntaje", "Limpiar filtros", "Anterior", "Siguiente"):
        assert expected in labels, expected
    assert "Filas 1-25 de 32" in " ".join(m.value for m in at.markdown)
    assert wide_tables(at)[0][0]["Candidatos"] == "Ver candidatos"
# --- every other large table -------------------------------------------------------------------------------------
def test_chrome_wide_table_pages_any_table_over_25_rows():
    source = (APP / "chrome.py").read_text(encoding="utf-8")
    assert "table_view.is_large(len(rows))" in source and "paged_table" in source
def test_large_table_css_has_sticky_header_first_column_and_fixed_height():
    css = theme.css()
    assert re.search(r"\.ff-table-large th \{[^}]*position: sticky; top: 0", css)
    assert "td.ff-sticky { position: sticky; left: 0" in css.replace("{{", "{")
    assert f"max-height: {theme.TABLE_MAX_HEIGHT_REM}rem" in css and ".ff-top-scroll" in css
    assert "overflow: auto" in css
def test_top_bar_puts_badges_on_their_own_line_and_clears_the_toolbar():
    css = theme.css()
    assert ".ff-topbar-meta { display: flex; flex-wrap: wrap; flex: 1 1 100%" in css
    assert f"padding-top: {theme.TOOLBAR_CLEARANCE_REM}rem" in css and theme.TOOLBAR_CLEARANCE_REM >= 3.75
