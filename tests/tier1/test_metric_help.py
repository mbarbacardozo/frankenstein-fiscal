"""Metric tooltips explain the metric in plain words, in EN and ES, with the thresholds from the config."""
import pytest
from app import ui_helpers as ui
from src import config, i18n

METRICS = ["bac", "pv", "ev", "ac", "cv", "sv", "cpi", "spi", "eac", "etc", "vac", "tcpi"]
OTHERS = ["state_alive", "state_zombie", "state_flatline", "state_undetermined",
          "band_high", "band_review", "band_unmatched", "top1", "top3", "top3_column"]


@pytest.mark.parametrize("lang", ["en", "es"])
@pytest.mark.parametrize("name", METRICS + OTHERS)
def test_every_tooltip_exists_without_open_placeholders(lang, name):
    text = ui.metric_help(name, lang)
    assert len(text) > 40
    assert "{" not in text and "}" not in text
    assert text != f"help.{name}"


@pytest.mark.parametrize("lang", ["en", "es"])
def test_formula_is_in_the_text(lang):
    assert "EV / AC" in ui.metric_help("cpi", lang)
    assert "EV / PV" in ui.metric_help("spi", lang)
    assert "BAC / CPI" in ui.metric_help("eac", lang)
    assert "EV - AC" in ui.metric_help("cv", lang)
    assert "EV - PV" in ui.metric_help("sv", lang)
    assert "(BAC - EV) / (BAC - AC)" in ui.metric_help("tcpi", lang)


def test_cpi_example_is_plain_words():
    assert "Below 1.00 means you are spending more than you are earning" in ui.metric_help("cpi", "en")
    assert "Menor que 1.00 significa que gastas más de lo que ganas" in ui.metric_help("cpi", "es")


def test_full_money_value_is_kept():
    text = ui.metric_help("bac", "en", "USD 6,843,210")
    assert "USD 6,843,210" in text and text.startswith(i18n.t("help.bac", "en"))
    assert "Valor completo: USD 6,843,210" in ui.metric_help("bac", "es", "USD 6,843,210")
    assert "Full value" not in ui.metric_help("bac", "en")


def test_state_tooltips_use_config_thresholds(monkeypatch):
    for lang in ("en", "es"):
        zombie = ui.state_help("zombie", lang)
        assert "0.85" in zombie and "0.95" in zombie
        assert "0.95" in ui.state_help("alive", lang)
        flat = ui.state_help("flatline", lang)
        assert "0.85" in flat and "1.15" in flat
    monkeypatch.setattr(config, "ALIVE_THRESHOLD", 0.90)
    assert "0.90" in ui.state_help("alive", "en")
    assert ui.state_help("nonsense", "en") == ui.metric_help("state_undetermined", "en")


def test_band_and_top3_tooltips_use_config_limits():
    assert "0.80" in ui.metric_help("band_high", "en")
    assert "0.60" in ui.metric_help("band_review", "es") and "0.80" in ui.metric_help("band_review", "es")
    assert "0.60" in ui.metric_help("band_unmatched", "en")
    assert "85%" in ui.metric_help("top3", "en") and "85%" in ui.metric_help("top3", "es")
