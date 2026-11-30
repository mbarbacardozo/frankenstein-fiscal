"""Task 9.1: Fiscal_Fantasma palette, config theme and S_Curve styling.
Requirements: 15.1, 15.3, 30.1-30.4, 30.6, 30.7
"""
import re
import tomllib
from datetime import date
from pathlib import Path
import pytest
from app import charts, theme, ui_helpers as ui
from src.evm import WeeklyPoint
ROOT = Path(__file__).resolve().parents[2]
P = theme.PALETTE
TEXT_COLORS = ("text", "muted", "alive", "zombie", "flatline", "undetermined", "accent",
               "series_pv", "series_bac")
def test_contrast_function_matches_known_values():
    assert theme.contrast_ratio("#000000", "#FFFFFF") == pytest.approx(21.0)
    assert theme.contrast_ratio("#777777", "#777777") == pytest.approx(1.0)
@pytest.mark.parametrize("name", TEXT_COLORS)
@pytest.mark.parametrize("surface", ("surface", "background"))
def test_text_and_state_colors_are_readable(name, surface):
    assert theme.contrast_ratio(P[name], P[surface]) >= 4.5
def test_button_text_is_readable_on_the_accent():
    assert theme.contrast_ratio(P["accent_text"], P["accent"]) >= 4.5
def test_palette_is_immutable_hex():
    with pytest.raises(TypeError):
        P["accent"] = "#000000"          # type: ignore[index]
    assert all(re.fullmatch(r"#[0-9A-F]{6}", v) for v in P.values())
def test_page_is_near_black_and_cards_are_purple():
    r, g, b = (int(P["background"][i:i + 2], 16) for i in (1, 3, 5))
    assert max(r, g, b) < 40
    sr, sg, sb = (int(P["surface"][i:i + 2], 16) for i in (1, 3, 5))
    assert sb > sg and sr > sg                       # purple: red and blue above green
def test_state_colors_come_from_the_palette():
    for state in ("alive", "zombie", "flatline", "undetermined"):
        assert ui.state_color(state) == P[state]
def test_config_toml_matches_the_palette_and_hides_the_default_menu():
    path = ROOT / ".streamlit" / "config.toml"
    assert path.read_text(encoding="utf-8") == theme.config_toml()
    conf = tomllib.loads(path.read_text(encoding="utf-8"))
    assert conf["theme"]["base"] == "dark"
    assert conf["theme"]["primaryColor"] == P["accent"]
    assert conf["theme"]["backgroundColor"] == P["background"]
    assert conf["theme"]["secondaryBackgroundColor"] == P["surface"]
    assert conf["client"]["showSidebarNavigation"] is False
def test_css_has_rounded_padded_cards_and_the_glow():
    css = theme.css()
    assert f"border-radius: {theme.CARD_RADIUS_PX}px" in css and theme.CARD_RADIUS_PX >= 14
    assert theme.CARD_PADDING_PX >= 16 and theme.CARD_GAP_PX >= 16
    assert "box-shadow" in css and theme.BASE_FONT_PX >= 16
    for key in ("background", "surface", "accent", "text"):
        assert P[key] in css
def test_no_hex_colors_in_app_outside_theme():
    for path in (ROOT / "app").rglob("*.py"):
        if path.name == "theme.py":
            continue
        assert not re.search(r"#[0-9A-Fa-f]{6}\b", path.read_text(encoding="utf-8")), path.name
def _series():
    return [WeeklyPoint(date(2026, 11, d), bac=1000.0, pv=100.0 * d, ev=80.0 * d, ac=90.0 * d,
                         cpi=None, spi=None)
            for d in (1, 8, 15)]
def test_s_curve_labels_and_styles_pv_ev_ac_distinctly():
    fig = charts.build_s_curve_figure(_series(), date(2026, 11, 15), []).figure
    by_name = {t.name: t for t in fig.data}
    assert set(by_name) == {charts.NAME_PV, charts.NAME_EV, charts.NAME_AC}
    for name, acronym in ((charts.NAME_PV, "PV"), (charts.NAME_EV, "EV"), (charts.NAME_AC, "AC")):
        assert name.startswith(acronym + " (")
        assert by_name[name].text[-1] == acronym            # direct end label
    colors = {t.line.color for t in fig.data}
    dashes = {t.line.dash for t in fig.data}
    assert len(colors) == 3 and len(dashes) >= 2
    assert colors <= set(P.values())
    assert fig.layout.yaxis.title.text == "USD"
    assert fig.layout.template.layout.paper_bgcolor == "rgba(0,0,0,0)"
def test_s_curve_with_bac_steps_keeps_the_bac_line():
    steps = [(date(2026, 11, 1), 1000.0), (date(2026, 11, 10), 1200.0)]
    fig = charts.build_s_curve_figure(_series(), date(2026, 11, 15), steps).figure
    assert charts.NAME_BAC in {t.name for t in fig.data}
