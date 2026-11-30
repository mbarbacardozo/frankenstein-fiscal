"""Property 21: Diagnosis number fidelity.
The Diagnosis_Validator accepts a text if and only if every in-scope number
(money, percent, CPI/SPI/TCPI) equals, after rounding to the displayed
precision of its kind, a context value of the same kind, or is a numeric token
of the context identifiers. Numbers outside those kinds never cause a rejection.
"""
import re
from decimal import ROUND_HALF_UP, Decimal
from hypothesis import given, settings, strategies as st
from src import diagnosis as d
def _r(value: float, decimals: int) -> float:
    q = Decimal(1).scaleb(-decimals)
    return float(Decimal(repr(abs(value))).quantize(q, rounding=ROUND_HALF_UP))
def _sep(n: int, es: bool) -> str:
    body = f"{n:,}"
    return body.replace(",", ".") if es else body
IDENT_TOKENS = [30, 45, 70]                       # numeric tokens of "Etapa 30" style names
IDENTIFIERS = ["3.1", "Etapa 30", "Hito 45 y 70", "Soldadura tuberia 8in API 5L"]
# Every numeric token of the identifiers (3.1, 30, 45, 70, 8, 5). A "foreign" number must avoid all of them.
IDENT_NUMBERS = {float(t) for t in re.findall(r"\d+(?:\.\d+)?", " ".join(IDENTIFIERS))}
_money_vals = st.lists(st.integers(1, 10**9).map(lambda n: n + 0.5 * (n % 2)), min_size=1, max_size=4)
_pct_vals = st.lists(st.integers(0, 2000).map(lambda n: n / 10), min_size=1, max_size=3)
_idx_vals = st.lists(st.integers(0, 5000).map(lambda n: n / 1000), min_size=1, max_size=3)
@st.composite
def contexts(draw):
    return {
        "state": draw(st.sampled_from(["alive", "zombie", "flatline", "undetermined"])),
        "money": {f"m{i}": v * (-1 if i % 2 else 1) for i, v in enumerate(draw(_money_vals))},
        "percent": {f"p{i}": v for i, v in enumerate(draw(_pct_vals))},
        "index": {f"i{i}": v for i, v in enumerate(draw(_idx_vals))},
        "driver": None,
        "identifiers": IDENTIFIERS,
    }
_NOISE = ["package 3.2", "12 km of 8 in pipe", "API 5L", "dated 2026-11-30", "3 crews", "km 4.5",
          "item 1.1.3", "pipe of 24 in"]
@st.composite
def fragments(draw, ctx):
    """One fragment with the expected verdict: (text, is_valid)."""
    es = draw(st.booleans())
    kind = draw(st.sampled_from(["money", "percent", "index", "noise", "ident"]))
    if kind == "noise":
        return draw(st.sampled_from(_NOISE)), True
    if kind == "ident":
        return f"{draw(st.sampled_from(IDENT_TOKENS))}%", True
    valid = draw(st.booleans())
    if kind == "money":
        shown = {_r(v, 0) for v in ctx["money"].values()}
        if valid:
            n = int(_r(draw(st.sampled_from(sorted(ctx["money"].values()))), 0))
        else:
            n = draw(st.integers(1, 10**9).filter(
                lambda x: float(x) not in shown and float(x) not in IDENT_NUMBERS))
        form = draw(st.sampled_from(["prefix", "suffix"]))
        return (f"USD {_sep(n, es)}" if form == "prefix" else f"{_sep(n, es)} USD"), valid
    if kind == "percent":
        shown = {_r(v, 0) for v in ctx["percent"].values()}
        if valid:
            v = draw(st.sampled_from(sorted(ctx["percent"].values())))
            return (f"{v:.1f}".replace(".", ",") if es else f"{v:.1f}") + "%", True
        n = draw(st.integers(0, 3000).filter(
            lambda x: float(x) not in shown and float(x) not in IDENT_NUMBERS))
        return f"{n}%", False
    shown = {_r(v, 2) for v in ctx["index"].values()}
    label = draw(st.sampled_from(["CPI", "SPI", "TCPI"]))
    if valid:
        n = _r(draw(st.sampled_from(sorted(ctx["index"].values()))), 2)
    else:
        n = draw(st.integers(0, 600).map(lambda x: x / 100).filter(
            lambda x: _r(x, 2) not in shown and x not in IDENT_NUMBERS))
    text = f"{n:.2f}"
    return f"{label} {text.replace('.', ',') if es else text}", valid
@st.composite
def cases(draw):
    ctx = draw(contexts())
    frags = [draw(fragments(ctx)) for _ in range(draw(st.integers(1, 6)))]
    return ctx, frags
# Feature: frankenstein-fiscal-platform, Property 21: Diagnosis number fidelity
@settings(max_examples=300, deadline=None)
@given(cases())
def test_validator_accepts_iff_every_in_scope_number_is_in_context(case):
    """**Validates: Requirements 12.5**"""
    ctx, frags = case
    text = ". ".join(t for t, _ in frags) + "."
    assert d.validate_numbers(text, ctx) == all(ok for _, ok in frags), text
@settings(max_examples=200, deadline=None)
@given(contexts(), st.sampled_from(["en", "es"]))
def test_template_diagnosis_always_passes_its_own_validator(ctx, language):
    """**Validates: Requirements 12.5, 12.6**"""
    text = d.template_diagnosis(ctx, language)
    assert d.validate_numbers(text, ctx), text
