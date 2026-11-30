"""Task 9.7: Portfolio_Board, Project_Card and the Table_View on the Dashboard.
Requirements: 10.1-10.4, 10.9-10.11
"""
from dataclasses import dataclass
from typing import Optional
import pytest
from hypothesis import given, strategies as st
from app import ui_helpers as ui
from src import db, demo, portfolio
from tests.helpers import home_app
@pytest.fixture(autouse=True)
def clean_registry():
    for sid in list(db._registry):
        db.close_store(sid)
    yield
    for sid in list(db._registry):
        db.close_store(sid)
@dataclass
class Row:
    name: str
    state: str
    cpi: Optional[float] = None
    spi: Optional[float] = None
# --- pure helpers ------------------------------------------------------------------------------
@pytest.mark.parametrize("ev,bac,expected", [
    (50.0, 200.0, 0.25), (0.0, 100.0, 0.0), (100.0, 100.0, 1.0), (150.0, 100.0, 1.0),
    (-5.0, 100.0, 0.0), (None, 100.0, None), (10.0, 0.0, None), (10.0, -1.0, None), (10.0, None, None),
])
def test_progress_fraction(ev, bac, expected):
    assert ui.progress_fraction(ev, bac) == expected
def test_board_columns_groups_each_row_once_in_severity_order():
    rows = [Row("a", "alive", 1.2, 1.1), Row("z2", "zombie", 0.9, 0.95), Row("f", "flatline", 0.5, 0.6),
            Row("z1", "zombie", 0.86, 0.9), Row("u", "undetermined"), Row("odd", "???")]
    g = ui.board_columns(rows)
    assert list(g) == ["alive", "zombie", "flatline", "undetermined"]
    assert [r.name for r in g["zombie"]] == ["z1", "z2"]          # lower min(CPI, SPI) first
    assert [r.name for r in g["undetermined"]] == ["u", "odd"]
    assert sum(len(v) for v in g.values()) == len(rows)
def test_board_states_order():
    assert ui.BOARD_STATES == ("alive", "zombie", "flatline")
@given(st.lists(st.tuples(st.sampled_from(["alive", "zombie", "flatline", "undetermined", "x"]),
                          st.one_of(st.none(), st.floats(0, 3)), st.one_of(st.none(), st.floats(0, 3)))))
def test_property_board_columns_partition(items):
    rows = [Row(str(i), s, c, p) for i, (s, c, p) in enumerate(items)]
    g = ui.board_columns(rows)
    assert sum(len(v) for v in g.values()) == len(rows)
    assert {r.name for v in g.values() for r in v} == {r.name for r in rows}
    for state in ui.BOARD_STATES:
        assert all(r.state == state for r in g[state])
@given(st.one_of(st.none(), st.floats(-1e9, 1e9)), st.one_of(st.none(), st.floats(-1e9, 1e9)))
def test_property_progress_fraction_range(ev, bac):
    f = ui.progress_fraction(ev, bac)
    assert f is None or 0.0 <= f <= 1.0
    if ev is None or bac is None or bac <= 0:
        assert f is None
# --- the page ----------------------------------------------------------------------------------
def _with_demo(lang="en"):
    at = home_app(lang=lang).run()
    store, _ = db.get_store(at.session_state["session_id"])
    demo.load_demo_portfolio(store)
    return at.run(), store
def test_demo_portfolio_shows_ten_cards_in_the_right_columns():
    at, store = _with_demo()
    assert not at.exception
    rows = portfolio.portfolio_rows(store)
    assert len(rows) == 10
    view_buttons = [b for b in at.button if b.key and b.key.startswith("view::")]
    assert len(view_buttons) == 10
    assert {b.key.split("::")[1] for b in view_buttons} == {r.project_id for r in rows}
    assert all(b.label == "View details" for b in view_buttons)
    heads = [m.value for m in at.markdown if m.value.startswith("<div class='ff-col-head'")]
    assert len(heads) == 3
    for head, state in zip(heads, ui.BOARD_STATES):
        count = sum(1 for r in rows if r.state == state)
        assert ui.state_label(state) in head and f"ff-col-count'>{count}<" in head
        assert ui.state_color(state) in head
def test_each_card_shows_name_type_progress_cpi_spi_and_eac():
    at, store = _with_demo()
    rows = {r.project_id: r for r in portfolio.portfolio_rows(store)}
    cards = [m.value for m in at.markdown if m.value.startswith("<div class='ff-card-title'")]
    assert len(cards) == 10
    p03 = next(c for c in cards if "P03" in c)
    r = rows["P03"]
    assert r.name in p03 and ui.project_type_label(r.type) in p03 and "compressor_plant" not in p03
    frac = ui.progress_fraction(r.ev, r.bac)
    assert f"{frac * 100:.1f}%" in p03 and f"width:{round(frac * 100, 1)}%" in p03
    assert ui.format_metric(r.cpi, "index") in p03 and ui.format_metric(r.spi, "index") in p03
    assert ui.format_metric(r.eac, "money_compact") in p03
    assert "role='progressbar'" in p03
def test_cards_use_the_state_color_of_their_column():
    at, store = _with_demo()
    for r in portfolio.portfolio_rows(store):
        card = next(m.value for m in at.markdown if m.value.startswith("<div class='ff-card-title'") and f"{r.project_id} ·" in m.value)
        assert f"background:{ui.state_color(r.state)}" in card
def test_table_view_comes_after_the_board_and_matches_it():
    at, store = _with_demo()
    assert "Table view" in [s.value for s in at.subheader]
    df = at.dataframe[0].value
    rows = {r.project_id: r for r in portfolio.portfolio_rows(store)}
    assert set(df["Project"]) == set(rows)
    for _, line in df.iterrows():
        r = rows[line["Project"]]
        assert ui.state_label(r.state) in line["State"]
        assert line["CPI"] == ui.format_metric(r.cpi, "index")
        assert line["EAC"] == ui.format_metric(r.eac, "money")
    states = [ui.state_label(r.state) for r in ui.sort_by_severity(list(rows.values()))]
    assert [s.split(" ", 1)[1] for s in df["State"]] == states      # severity order
def test_view_details_selects_the_project(monkeypatch):
    at, _ = _with_demo()
    button = next(b for b in at.button if b.key == "view::P03")
    button.click().run()
    assert at.session_state["selected_project"] == "P03"
def test_board_in_spanish():
    at, _ = _with_demo("es")
    assert any(b.label == "Ver detalle" for b in at.button)
    heads = " ".join(m.value for m in at.markdown if m.value.startswith("<div class='ff-col-head'"))
    assert "Vivo" in heads and "Zombi" in heads and "Flatline" in heads
    cards = " ".join(m.value for m in at.markdown if m.value.startswith("<div class='ff-card-title'"))
    assert "Avance (EV / BAC)" in cards
def _card_app():
    from dataclasses import dataclass
    from datetime import date
    from app import chrome
    from src.portfolio import PortfolioRow
    row = PortfolioRow(id=1, project_id="X1", name="<script>alert(1)</script>", type="well_pad",
                       is_demo=False, state="zombie", cpi=0.9, spi=None, eac=None, bac=0.0,
                       status_date=date(2026, 11, 30), ev=10.0)
    chrome.project_card(row, "en", "pages/3_EVM_Control.py")
def test_card_escapes_the_name_and_shows_n_d_for_undefined_values():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_function(_card_app, default_timeout=30).run()
    assert not at.exception
    html = at.markdown[0].value
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert html.count("n/d") >= 3                    # SPI, EAC and the progress bar (BAC is 0)
    assert "width:0.0%" in html
    assert "Well pad" in html
