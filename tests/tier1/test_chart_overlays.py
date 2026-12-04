"""Change-order lines and field-report markers on the progress charts (physical and cost views)."""
from datetime import date

import pytest

from app import charts, mascot
from src import db, demo, detail, progress
from src.detail import ReportMarker
from src.progress_series import percent_series

STATUS = date(2026, 11, 30)


@pytest.fixture()
def store():
    s = db.get_store("overlays")[0]
    demo.load_demo_portfolio(s)
    yield s
    db.close_store("overlays")


def _p03(store):
    return detail.find_project(store, "P03")


def _figures(store, project, lang="en"):
    data = detail.build_series_data(store, project)
    pct = charts.build_percent_figure(percent_series(data.weekly, data.planned_daily, project.status_date),
                                      project.status_date, lang, orders=data.orders, reports=data.reports).figure
    steps = charts.bac_step_points(data.bac_original, data.change_order_inputs, data.weekly[0].date,
                                   max(data.weekly[-1].date, project.status_date))
    cost = charts.build_s_curve_figure(data.weekly, project.status_date, steps, data.pv_daily, lang=lang,
                                       orders=data.orders, reports=data.reports).figure
    return pct, cost


def _co_lines(fig):
    return [s for s in fig.layout.shapes if (s.name or "").startswith("co_")]


def test_label_format_en_and_es():
    assert charts.change_order_label("CO-001", 90600.0, "en") == "CO-001 +USD 90.6K"
    assert charts.change_order_label("CO-001", 90600.0, "es") == "CO-001 +USD 90,6K"
    assert charts.change_order_label("CO-002", -86500.0, "en") == "CO-002 -USD 86.5K"
    assert charts.change_order_label("CO-003", 1250000.0, "en") == "CO-003 +USD 1.25M"


@pytest.mark.parametrize("lang,label", (("en", "CO-001 +USD 90.6K"), ("es", "CO-001 +USD 90,6K")))
def test_p03_draws_its_approved_order_as_a_dashed_line_in_both_views(store, lang, label):
    for fig in _figures(store, _p03(store), lang):
        lines = _co_lines(fig)
        assert [(l.x0, l.line.dash) for l in lines] == [("2026-07-01", "dash")]
        assert label in [a.text for a in fig.layout.annotations]


def test_pending_and_future_orders_are_not_drawn(store):
    orders = db.get_change_orders(store, _p03(store).id)
    from dataclasses import replace
    pending = replace(orders[0], status="pending", co_id="CO-900")
    future = replace(orders[0], date=date(2027, 1, 15), co_id="CO-901")
    assert charts.orders_in_effect([pending, future], STATUS) == []
    for project_key, expected in (("P02", 2), ("P01", 0)):
        project = detail.find_project(store, project_key)
        for fig in _figures(store, project):
            assert len(_co_lines(fig)) == expected, project_key


def test_a_field_report_becomes_a_marker_with_a_tooltip(store):
    project = _p03(store)
    package = next(p for p in db.get_work_packages(store, project.id) if p.percent_complete <= 98)
    result = progress.submit_progress_report(
        store, project, package, report_date=date(2026, 12, 7), percent=package.percent_complete + 2,
        comment="Welding crew back after rain <b>delay</b>")
    assert result.ok
    pct, cost = _figures(store, detail.find_project(store, "P03"))
    for fig in (pct, cost):
        marker = next(tr for tr in fig.data if tr.name == "Field reports")
        assert list(marker.x) == ["2026-12-07"]
        text = marker.hovertext[0]
        assert f"Package {package.wbs_code}: reported {package.percent_complete + 2:.1f}%" in text
        assert "Welding crew back after rain &lt;b&gt;delay&lt;/b&gt;" in text
        assert "Photo check" not in text
    data = detail.build_series_data(store, detail.find_project(store, "P03"))
    actual = dict(percent_series(data.weekly, data.planned_daily, date(2026, 12, 7)).actual)
    assert pct.data[-1].y[0] == pytest.approx(actual[date(2026, 12, 7)])


def test_no_reports_means_no_marker_trace(store):
    for fig in _figures(store, _p03(store)):
        assert all(tr.name != "Field reports" for tr in fig.data)


def test_tooltip_photo_results_and_es():
    base = dict(date=date(2026, 12, 7), wbs_code="3.2", percent=80.0, comment="")
    flag = charts.report_tooltip(ReportMarker(**base, photo=detail.PHOTO_DISCREPANCY, visible_percent=5.0))
    assert "DISCREPANCY, visible 5% against 80% reported" in flag
    assert "consistent" in charts.report_tooltip(ReportMarker(**base, photo=detail.PHOTO_OK, visible_percent=78.0))
    assert "pending" in charts.report_tooltip(ReportMarker(**base, photo=detail.PHOTO_PENDING))
    assert "Parte de campo 2026-12-07" in charts.report_tooltip(ReportMarker(**base), "es")


MASCOT_PAGES = ("app/Home.py", "app/pages/3_EVM_Control.py", "app/pages/9_Deviation_Board.py")


def _mascot_app(path: str):
    from pathlib import Path
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(Path(__file__).resolve().parents[2] / path), default_timeout=60)
    at.session_state["lang"] = "en"
    at.session_state["profile"] = {"name": "T", "role": "project_manager"}
    return at.run()


def _mascot_on_screen(at, round_: int) -> bool:
    """The floating mascot is the only popover of a page, keyed for the current round, with its chat entry inside."""
    if at.exception or len(at.get("popover")) != 1:
        return False
    current = at.session_state[mascot.POPOVER_ROUND_KEY] if mascot.POPOVER_ROUND_KEY in at.session_state else 0
    return current == round_ and any(b.key == "chat_open_float" for b in at.button)


def _dialog_open(at) -> bool:
    return any(b.key == "chat_sample_0" for b in at.button)


@pytest.mark.parametrize("path", MASCOT_PAGES)
@pytest.mark.parametrize("entry", ("chat_open_float", "chat_open_sidebar"))
def test_the_floating_mascot_survives_opening_and_closing_the_chat(path, entry, monkeypatch):
    from src import config
    monkeypatch.setattr(config, "CHAT_ENABLED", True)
    at = _mascot_app(path)
    assert _mascot_on_screen(at, 0)
    for n in (1, 2):                                            # twice in the same session
        at.button(key=entry).click().run()
        # a fresh (closed) popover under the dialog: same element type, new key, never removed
        assert _dialog_open(at) and _mascot_on_screen(at, n)
        at.run()                                                # closing the dialog reruns the page (on_dismiss)
        assert not _dialog_open(at) and _mascot_on_screen(at, n)
        at.run()                                                # and any later rerun keeps it
        assert not _dialog_open(at) and _mascot_on_screen(at, n)


def test_the_chat_closes_the_popover_and_the_dialog_reruns_on_dismiss():
    import inspect
    from app import chat_ui
    assert "ff_float_placeholder" not in inspect.getsource(mascot.render_floating)     # no stand-in element
    assert 'on_dismiss="rerun"' in inspect.getsource(chat_ui.chat_dialog)
    import streamlit as st
    from unittest import mock
    state = {}
    with mock.patch.object(st, "session_state", state):
        assert mascot.popover_key() == f"{mascot.POPOVER_KEY}_0"
        chat_ui._request_open()
        assert mascot.popover_key() == f"{mascot.POPOVER_KEY}_1"            # a new, closed popover in the next run
        chat_ui._request_open()
    assert state == {mascot.POPOVER_ROUND_KEY: 2, chat_ui.OPEN_KEY: True}
