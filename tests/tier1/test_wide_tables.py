"""Tasks 17.4 and 17.5: wide tables stay readable (Requirement 35, Property 47)."""
import ast
import html
import re
from pathlib import Path

import pytest
from hypothesis import given, strategies as st
from streamlit.testing.v1 import AppTest

from app import ui_helpers as ui
from src import alerts, db, demo, portfolio
from tests.helpers import APP, PROFILE, _TableParser, wide_tables

# Cell text may hold markup characters, quotes, dollar signs and non-ASCII letters.
text = st.text(alphabet=st.characters(blacklist_categories=("Cs", "Cc")) | st.sampled_from(list("<>&\"'$ ")),
               min_size=0, max_size=40)


@given(st.lists(st.lists(text, min_size=3, max_size=3), min_size=1, max_size=6))
def test_every_cell_is_escaped_once_and_nothing_is_added_or_lost(grid):
    """Property 47: Wide table cell fidelity."""
    columns = ["Alpha", "Beta", "Gamma"]
    rows = [dict(zip(columns, r)) for r in grid]
    markup = ui.wide_table_html(rows)
    parser = _TableParser()
    parser.feed(markup)
    header, *body = parser.rows
    assert header == columns
    assert len(body) == len(rows) and all(len(r) == 3 for r in body)
    assert [dict(zip(columns, r)) for r in body] == rows           # the parsed text equals the input
    inner = markup.split("<tbody>", 1)[1]
    tds = re.findall(r"<td(?: class='ff-wrap')?>(.*?)</td>", inner)
    assert len(tds) == 3 * len(rows)
    for td in tds:                                                 # no raw markup from a cell
        assert "<" not in td and ">" not in td and '"' not in td and "'" not in td
    flat = [c for r in rows for c in r.values()]
    assert tds == [html.escape(c, quote=True).replace("$", "&#36;") for c in flat]   # escaped exactly once
    assert "$" not in markup                                      # written as an entity, never read as a formula


def test_no_rows_draws_nothing():
    assert ui.wide_table_html([]) == ""


def test_long_columns_wrap_by_default_and_the_container_scrolls():
    rows = [{"Short": "ok", "Reason": "x" * 80}]
    markup = ui.wide_table_html(rows)
    assert markup.startswith("<div class='ff-table-scroll'>")
    assert "<th class='ff-wrap'>Reason</th>" in markup and "<th>Short</th>" in markup
    assert ui.wide_table_html(rows, wrap=["Short"]).count("ff-wrap") == 2 and "<th class='ff-wrap'>Short" in \
        ui.wide_table_html(rows, wrap=["Short"])


def test_numbers_and_units_are_left_as_given():
    rows = [{"Amount": "USD 1,234,567", "CPI": "0.95", "Pct": "78.3%"}]
    parsed = _TableParser()
    parsed.feed(ui.wide_table_html(rows))
    assert parsed.rows[1] == ["USD 1,234,567", "0.95", "78.3%"]


def test_header_tooltips_are_escaped():
    markup = ui.wide_table_html([{"Score": "0.5"}], help={"Score": "Higher > lower & 'closer'"})
    assert "title='Higher &gt; lower &amp; &#x27;closer&#x27;'" in markup


@pytest.mark.parametrize("lang", ("en", "es"))
def test_variance_alerts_table_shows_the_full_reason_text(lang):
    for sid in list(db._registry):
        db.close_store(sid)
    at = AppTest.from_file(str(APP / "pages" / "0_Dashboard.py"), default_timeout=90)
    at.session_state["lang"] = lang
    at.session_state["profile"] = dict(PROFILE)
    at.run()
    store, _ = db.get_store(at.session_state["session_id"])
    demo.load_demo_portfolio(store)
    at.run()
    assert not at.exception
    rows = [r for r in portfolio.portfolio_rows(store) if r.alert.level != alerts.ON_TRACK]
    table = wide_tables(at)[0]
    assert len(table) == len(rows)
    why = list(table[0])[-1]
    shown = {row["Project" if lang == "en" else "Proyecto"]: row[why] for row in table}
    for r in rows:
        assert shown[r.project_id] == " ".join(alerts.reason_texts(r.alert, r.cpi, r.spi, r.eac, r.bac, lang))
    db.close_store(at.session_state["session_id"])


def _table_calls() -> list[tuple[str, int, str]]:
    found = []
    for path in sorted(APP.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr in ("dataframe", "table", "data_editor")
                    and isinstance(node.func.value, ast.Name) and node.func.value.id == "st"):
                found.append((path.relative_to(APP).as_posix(), node.lineno, node.func.attr))
    return found


def test_only_the_portfolio_table_view_uses_a_streamlit_table():
    """Every other table goes through chrome.wide_table (Req 35.4)."""
    assert [(f, kind) for f, _, kind in _table_calls()] == [("pages/0_Dashboard.py", "dataframe")]


def test_table_view_sets_explicit_column_widths():
    source = (APP / "pages" / "0_Dashboard.py").read_text(encoding="utf-8")
    assert 'width="large"' in source and 'width="medium"' in source
