"""Task 8.3: unit tests for the Diagnosis_Validator.
Requirements: 12.5, 12.6, 17.8
"""
import pytest
from src import diagnosis as d
CONTEXT = {
    "state": "flatline",
    "money": {"eac": 10_820_688.4, "bac_current": 8_440_136.0, "driver_cv": -629_836.2},
    "percent": {"driver_percent": 98.0},
    "index": {"cpi": 0.783, "spi": 1.03},
    "driver": {"code": "3.1", "name": "Excavacion de zanja km 4"},
    "identifiers": ["3.1", "3.2", "Excavacion de zanja km 4", "Soldadura tuberia 8in API 5L",
                    "Etapa 30"],
}
GOOD_EN = ("The project is flatlining with CPI 0.78 and SPI 1.03. EAC is USD 10,820,688 against a BAC "
           "of USD 8,440,136. Package 3.1 drives the variance (98% complete). Recommended action: "
           "audit the progress certificates on package 3.1.")
def test_passing_text_is_accepted():
    assert d.validate_numbers(GOOD_EN, CONTEXT)
def test_failing_text_with_invented_amount_is_rejected():
    bad = GOOD_EN.replace("USD 10,820,688", "USD 9,999,999")
    assert not d.validate_numbers(bad, CONTEXT)
def test_failing_text_with_invented_percent_is_rejected():
    assert not d.validate_numbers(GOOD_EN.replace("98%", "57%"), CONTEXT)
def test_failing_text_with_invented_index_is_rejected():
    assert not d.validate_numbers(GOOD_EN.replace("SPI 1.03", "SPI 0.91"), CONTEXT)
def test_wbs_codes_kilometers_and_pipe_sizes_are_ignored():
    text = ("Package 3.2 covers 12 km of 8 in pipe at km 4.5, API 5L, 3 crews, due 2026-11-30. "
            "CPI 0.78.")
    assert d.extract_checked_numbers(text) == [d.CheckedNumber(0.78, "index", "0.78")]
    assert d.validate_numbers(text, CONTEXT)
def test_identifier_numbers_in_context_are_allowed():
    # "30" is a numeric token of the package name "Etapa 30" passed in the context.
    assert d.validate_numbers("Etapa 30% done", CONTEXT) is True
    no_ident = {**CONTEXT, "identifiers": []}
    assert d.validate_numbers("Etapa 30% done", no_ident) is False
def test_numbers_are_compared_after_rounding_to_displayed_precision():
    assert d.validate_numbers("CPI 0.78", CONTEXT)         # 0.783 -> 0.78
    assert not d.validate_numbers("CPI 0.79", CONTEXT)
    assert d.validate_numbers("EAC USD 10,820,688", CONTEXT)
    assert d.validate_numbers("EAC USD 10,820,688.4", CONTEXT)
    assert d.validate_numbers("98.4%", CONTEXT)              # rounds to 98
    assert not d.validate_numbers("EAC USD 10,820,000", CONTEXT)
def test_spanish_separators_are_parsed():
    es = "El EAC es USD 10.820.688 y el CPI es 0,78 con SPI de 1,03; avance de 98 %."
    assert d.validate_numbers(es, CONTEXT)
    kinds = [(n.kind, n.value) for n in d.extract_checked_numbers(es)]
    assert ("money", 10_820_688.0) in kinds and ("index", 0.78) in kinds and ("percent", 98.0) in kinds
def test_magnitude_suffixes_count_as_money():
    nums = d.extract_checked_numbers("Budget of USD 8.4M, or 1,2 millones, or USD 40 mil")
    assert [n.value for n in nums] == [8_400_000.0, 1_200_000.0, 40_000.0]
    assert not d.validate_numbers("EAC of USD 10.8M", CONTEXT)   # not the exact computed value
def test_negative_money_matches_by_absolute_value():
    assert d.validate_numbers("a cost variance of -USD 629,836", CONTEXT)
    assert d.validate_numbers("a reduction of USD 629,836", CONTEXT)
def test_undefined_metric_is_not_required_and_not_allowed():
    ctx = {**CONTEXT, "index": {"spi": 1.03}}               # CPI undefined, dropped
    assert d.validate_numbers("SPI 1.03 and no cost index available", ctx)
    assert not d.validate_numbers("CPI 0.78", ctx)
def test_text_without_numbers_passes():
    assert d.validate_numbers("The project needs attention. Audit package 3.1.", CONTEXT)
def test_kinds_do_not_cross():
    # 98 is a context percent, so "USD 98" (money) must be rejected.
    assert not d.validate_numbers("EAC is USD 98", CONTEXT)
    assert not d.validate_numbers("CPI of 98", CONTEXT)     # 98 is a percent, not an index
    assert d.validate_numbers("98% complete", CONTEXT)
def test_template_diagnosis_always_validates_in_both_languages():
    for lang in ("en", "es"):
        text = d.template_diagnosis(CONTEXT, lang)
        assert d.validate_numbers(text, CONTEXT), text
        assert "3.1" in text
def test_template_with_all_metrics_undefined_has_no_numbers():
    ctx = {"state": "undetermined", "money": {}, "percent": {}, "index": {},
           "driver": None, "identifiers": []}
    for lang in ("en", "es"):
        text = d.template_diagnosis(ctx, lang)
        assert d.extract_checked_numbers(text) == []
        assert text.rstrip().endswith(".")
@pytest.mark.parametrize("token,expected", [
    ("1,234,567", 1234567.0), ("1.234.567", 1234567.0), ("1,234.5", 1234.5),
    ("1.234,5", 1234.5), ("12.5", 12.5), ("12,5", 12.5), ("1.500", 1500.0), ("0,125", 0.125),
])
def test_parse_amount(token, expected):
    assert d.parse_amount(token) == pytest.approx(expected)
