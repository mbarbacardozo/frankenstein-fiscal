"""Task 7.1: UI helpers. Requirements: 8.5, 10.2, 10.8, 11.7, 15.3."""
from dataclasses import dataclass
from typing import Optional

from app import ui_helpers as ui


@dataclass
class Row:
    name: str
    state: str
    cpi: Optional[float]
    spi: Optional[float]


def test_format_metric_undefined_is_nd():
    for kind in ("money", "index", "percent", "number"):
        assert ui.format_metric(None, kind) == "n/d"


def test_format_metric_values_and_usd_label():
    assert ui.format_metric(1234567.4, "money") == "USD 1,234,567"
    assert ui.format_metric(-86500.0, "money") == "-USD 86,500"
    assert ui.format_metric(0.0, "money") == "USD 0"
    assert ui.format_metric(0.0, "index") == "0.00"
    assert ui.format_metric(0.9534, "index") == "0.95"
    assert ui.format_metric(42.25, "percent") == "42.2%"
    assert ui.format_metric(1500.5) == "1,500.50"


def test_state_labels_and_colors_cover_all_states_and_are_distinct():
    states = ("alive", "zombie", "flatline", "undetermined")
    assert [ui.state_label(s) for s in states] == ["Alive", "Zombie", "Flatline", "Undetermined"]
    assert len({ui.state_color(s) for s in states}) == 4
    assert ui.state_label("???") == "Undetermined"
    assert ui.state_color("???") == ui.STATE_COLORS["undetermined"]


def test_sort_by_severity_state_then_lowest_index():
    rows = [
        Row("a", "alive", 1.2, 1.0),
        Row("u", "undetermined", None, None),
        Row("z2", "zombie", 0.94, 0.99),
        Row("f2", "flatline", 0.80, 0.84),
        Row("z1", "zombie", 0.90, 1.1),
        Row("f1", "flatline", 0.50, 0.9),
        Row("a2", "alive", 0.97, 1.5),
    ]
    assert [r.name for r in ui.sort_by_severity(rows)] == ["f1", "f2", "z1", "z2", "a2", "a", "u"]


def test_sort_uses_defined_index_when_one_is_undefined_and_is_stable():
    rows = [Row("x", "zombie", None, 0.9), Row("y", "zombie", 0.88, None),
            Row("p", "zombie", 0.9, 0.9), Row("q", "zombie", 0.9, 0.9)]
    assert [r.name for r in ui.sort_by_severity(rows)] == ["y", "x", "p", "q"]


def test_sort_empty():
    assert ui.sort_by_severity([]) == []


def test_format_metric_money_compact():
    assert ui.format_metric(6839000.0, "money_compact") == "$6.84M"
    assert ui.format_metric(104700.0, "money_compact") == "$104.7K"
    assert ui.format_metric(-86500.0, "money_compact") == "-$86.5K"
    assert ui.format_metric(950.0, "money_compact") == "$950"
    assert ui.format_metric(None, "money_compact") == "n/d"
