"""Abbreviation_Normalizer: expands domain abbreviations before embedding.

The normalized text is embedding input only; stored text is never modified.
"""
from __future__ import annotations

import re
from functools import lru_cache
from typing import Sequence

from src import config

_WS = re.compile(r"\s+")


@lru_cache(maxsize=16)
def _compile(entries: tuple) -> tuple[re.Pattern | None, tuple[str, ...]]:
    if not entries:
        return None, ()
    ordered = sorted(entries, key=lambda e: len(e.abbr), reverse=True)
    parts = []
    for e in ordered:
        body = re.escape(e.abbr)
        parts.append(f"({body})" if e.case_sensitive else f"((?i:{body}))")
    pattern = re.compile(r"(?<!\w)(?:" + "|".join(parts) + r")(?!\w)")
    return pattern, tuple(e.expansion for e in ordered)


def normalize(text: str, entries: Sequence[config.AbbreviationEntry] = config.ABBREVIATIONS) -> str:
    """Expand whole-token abbreviations in one pass and collapse whitespace."""
    pattern, expansions = _compile(tuple(entries))
    if pattern is not None:
        text = pattern.sub(lambda m: expansions[m.lastindex - 1], text)
    return _WS.sub(" ", text).strip()
