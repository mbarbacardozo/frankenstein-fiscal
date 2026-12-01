"""Task 17.2: KPI and metric card labels stay readable (Requirement 34).
The truncation came from the default metric label CSS, so the CSS is checked as text, and the labels are checked
as strings in both languages and on the real pages.
"""
import re

import pytest
from streamlit.testing.v1 import AppTest

from app import theme, ui_helpers as ui
from src import db, demo, i18n
from tests.helpers import APP, PROFILE

MAX_LABEL_CHARS = 28


def _rule(css: str, selector: str) -> str:
    """Body of the first CSS rule whose selector list ends with `selector`."""
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
        if m.group(1).strip().endswith(selector):
            return m.group(2)
    raise AssertionError(f"no CSS rule for {selector}")


def test_metric_label_rule_wraps_and_never_clips():
    css = theme.css()
    label = _rule(css, '[data-testid="stMetricLabel"] p')
    assert "white-space: normal" in label
    assert "text-overflow: clip" in label and "overflow: visible" in label
    assert "ellipsis" not in css.split('[data-testid="stMetricLabel"]', 1)[1].split("/* Wide tables")[0]


def test_label_font_is_smaller_than_the_default_and_than_the_value():
    assert theme.METRIC_LABEL_REM <= 0.8
    assert theme.METRIC_LABEL_REM < theme.METRIC_VALUE_REM
    css = theme.css()
    assert f"font-size: {theme.METRIC_LABEL_REM}rem" in _rule(css, '[data-testid="stMetricLabel"]')


def test_the_number_keeps_its_size():
    assert theme.METRIC_VALUE_REM == 1.4
    assert f"font-size: {theme.METRIC_VALUE_REM}rem" in _rule(theme.css(), '[data-testid="stMetricValue"]')


def test_label_box_reserves_two_lines_so_the_values_line_up():
    body = _rule(theme.css(), '[data-testid="stMetricLabel"]')
    assert "min-height: 2.4em" in body


def _kpi_labels(lang: str) -> list[str]:
    states = [f"{ui.state_icon(s)} {ui.state_label(s, lang)}" for s in ui.BOARD_STATES]
    return [i18n.t("kpi.projects", lang), *states, f"🚨 {i18n.t('kpi.critical', lang)}", i18n.t("kpi.bac", lang)]


@pytest.mark.parametrize("lang", i18n.LANGS)
def test_every_kpi_label_fits_in_two_lines(lang):
    for label in _kpi_labels(lang):
        assert len(label) <= MAX_LABEL_CHARS, (lang, label)


@pytest.mark.parametrize("lang", i18n.LANGS)
@pytest.mark.parametrize("page", ("pages/0_Dashboard.py", "pages/3_EVM_Control.py"))
def test_pages_show_the_six_full_labels(page, lang):
    for sid in list(db._registry):
        db.close_store(sid)
    at = AppTest.from_file(str(APP / page), default_timeout=90)
    at.session_state["lang"] = lang
    at.session_state["profile"] = dict(PROFILE)
    at.run()
    store, _ = db.get_store(at.session_state["session_id"])
    demo.load_demo_portfolio(store)
    at.run()
    assert not at.exception
    shown = {m.label for m in at.metric}
    assert set(_kpi_labels(lang)) <= shown
    db.close_store(at.session_state["session_id"])
