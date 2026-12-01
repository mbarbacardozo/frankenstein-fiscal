"""Untranslated-text audit (pure, no Streamlit).
MODULE: i18n_audit
PURPOSE: Find English words in Spanish text (and Spanish words in English text) and raw identifiers such as
         `unmatched_total` or `help.ev` that must never reach a user. Used by tests over the dictionary, the
         rendered pages, the templates and the Output_Cache, and by the cache script to pick the entries to
         regenerate. Detection is rule based: a closed list of marker words plus identifier patterns.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations

import re
from typing import Iterable, Mapping

# Terms that are the same in both languages and are not a translation problem: EVM acronyms, units, product
# and technology names, the state names. Compared in lower case.
ALLOW: frozenset[str] = frozenset({
    "usd", "evm", "cpi", "spi", "eac", "bac", "etc", "vac", "tcpi", "cv", "sv", "pv", "ev", "ac", "wbs", "cbs",
    "api", "ai", "llm", "pmi", "gao", "iso", "csv", "xlsx", "docx", "html", "markdown", "excel", "word", "pdf",
    "md", "url", "id", "top", "top-1", "top-3", "pts", "pct", "km", "in", "hp",
    "alive", "zombie", "flatline", "frankenstein", "fiscal", "fantasma", "kiro", "kiroween", "streamlit",
    "gemini", "bedrock", "amazon", "nova", "google", "plotly", "python", "pandas", "openpyxl", "sqlite",
    "sentence-transformers", "transformers", "pytorch", "graphviz", "hypothesis", "pytest", "git",
    "gemini-3.1-flash-lite", "amazon.nova-lite-v1:0", "us-east-2", "agpl-3.0", "mit",
    "ok", "n/d", "p01", "p02", "p03", "p04", "p05", "p06", "p07", "p08", "p09", "p10",
})

# Words that are valid, with the same spelling, in both languages: they do not make a text "untranslated".
SHARED: frozenset[str] = frozenset({
    "manual", "original", "visible", "total", "base", "general", "final", "plan", "error", "control", "demo",
    "match", "matches", "no", "sí", "ok",
})
# Dictionary entries whose Spanish text is, on purpose, the English text (official titles, names).
ALLOW_IDENTICAL_KEYS: frozenset[str] = frozenset({
    "guide.ref_pmi", "guide.ref_gao_cost", "guide.ref_gao_schedule", "mt.manual_suffix",
})

# English words and phrases that are not Spanish words. A Spanish text that contains one of them is flagged.
EN_MARKERS: frozenset[str] = frozenset({
    "the", "and", "of", "with", "for", "from", "to", "is", "are", "was", "were", "be", "by", "on", "this", "that",
    "which", "than", "more", "less", "not", "still", "should", "must", "will", "can", "your", "you", "its", "their",
    "unmatched", "matched", "cost", "costs", "item", "items", "budget", "project", "projects",
    "package", "packages", "progress", "report", "reports", "summary", "status", "schedule", "variance", "planned",
    "change", "changes", "order", "orders", "approved", "pending", "current", "remaining", "review", "assign",
    "assigned", "verify", "overstated", "reported", "behind", "ahead", "below", "above", "between", "against",
    "drives", "driving", "work", "spent", "earned", "value", "totals", "audit", "reconcile", "update",
    "check", "open", "download", "upload", "generated", "generate", "file", "files", "photo", "photos", "data",
    "alert", "alerts", "state", "cutoff", "overrun", "forecast", "finish", "start", "step", "next", "back",
})
ES_MARKERS: frozenset[str] = frozenset({
    "el", "la", "los", "las", "de", "del", "que", "para", "por", "con", "una", "un", "es", "está", "están",
    "se", "su", "sus", "y", "o", "al", "como", "más", "menos", "pero", "sin", "sobre", "entre", "hay",
    "proyecto", "proyectos", "presupuesto", "partidas", "avance", "paquete", "paquetes", "reporte", "estado",
    "cronograma", "variación", "orden", "órdenes", "aprobadas", "pendientes", "vigente", "restante", "revisar",
    "asignar", "verificar", "descargar", "cargar", "generar", "archivo", "foto", "fotos", "datos", "alerta",
})

_WORD = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ][A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9'’\-\.]*[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9]|[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]")
_SNAKE = re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b")
_KEY_PREFIXES = ("nav", "tip", "help", "gl", "sr", "mt", "kpi", "alert", "guide", "chart", "ev", "hm", "vi", "pr",
                 "common", "mascot", "welcome", "board", "profile", "state", "band", "report", "fact", "stitch",
                 "badge", "tour", "chat", "error", "demo", "footer", "lang", "app", "role", "type", "flag", "up")
_RAW_KEY = re.compile(r"\b(?:" + "|".join(_KEY_PREFIXES) + r")\.[a-z][a-z0-9_]*(?:\.[a-z0-9_]+)*\b")
_CODE = re.compile(r"`[^`]*`")                 # code spans such as `wbs_code` are file column names, not prose
_ICON = re.compile(r":material/[a-z_]+:")        # Streamlit icon names, not words
# Official titles kept in English on purpose (Req 52.4).
OFFICIAL_TITLES: tuple[str, ...] = (
    "PMI, The Standard for Earned Value Management",
    "U.S. GAO, Cost Estimating and Assessment Guide (GAO-20-195G)",
    "U.S. GAO, Schedule Assessment Guide (GAO-16-89G)",
)
_PLACEHOLDER = re.compile(r"\{[^{}]*\}")
_URL = re.compile(r"https?://\S+")


def _clean(text: str, ignore: Iterable[str]) -> str:
    text = _ICON.sub(" ", _CODE.sub(" ", _URL.sub(" ", text)))
    for title in OFFICIAL_TITLES:
        text = text.replace(title, " ")
    text = _PLACEHOLDER.sub(" ", text)
    for phrase in sorted((p for p in ignore if p), key=len, reverse=True):
        text = re.sub(re.escape(phrase), " ", text, flags=re.IGNORECASE)
    return text


def find_untranslated(text: str, lang: str, ignore: Iterable[str] = ()) -> list[str]:
    """Offending phrases of `text` for the language `lang` ("es": English markers; "en": Spanish markers).

    Consecutive marker words are reported as one phrase ("unmatched cost items"). Raw identifiers
    (`unmatched_total`, `help.ev`) are reported in both languages. `ignore` lists phrases to remove first, such as
    project and package names that stay in Spanish by design. Allow-listed terms are never reported.
    """
    markers = EN_MARKERS if lang == "es" else ES_MARKERS
    cleaned = _clean(text, ignore)
    found: list[str] = [m.group(0) for m in _SNAKE.finditer(cleaned)]
    found += [m.group(0) for m in _RAW_KEY.finditer(cleaned)]
    cleaned = _SNAKE.sub(" ", _RAW_KEY.sub(" ", cleaned))
    run: list[str] = []
    for m in _WORD.finditer(cleaned):
        word = m.group(0).strip(".-'’")
        low = word.lower()
        if low in ALLOW:
            continue
        # A marker that is also a normal word of the other language is only reported when the text is not
        # simply that language: single short words ("in", "a", "y") are too ambiguous on their own.
        if low in markers and len(low) > 1:
            run.append(word)
        else:
            if run:
                found.append(" ".join(run))
                run = []
    if run:
        found.append(" ".join(run))
    if lang == "es":                      # one lone short English word is noise; two words or a long word is not
        found = [f for f in found if " " in f or len(f) > 3 or "_" in f or "." in f]
    return found


def audit_strings(strings: Mapping[str, Mapping[str, str]],
                  allow_identical: Iterable[str] = ALLOW_IDENTICAL_KEYS) -> list[tuple[str, str]]:
    """(key, problem) for every dictionary entry with an untranslated Spanish text, a Spanish English text, or a
    Spanish text equal to the English one that is not allowed."""
    allowed = {k for k in allow_identical}
    problems: list[tuple[str, str]] = []
    for key, entry in strings.items():
        en, es = entry.get("en", ""), entry.get("es", "")
        if key in allowed and en.strip() == es.strip():
            continue                                  # an official title or a name kept on purpose
        if en.strip() == es.strip() and key not in allowed and _has_translatable_words(en):
            problems.append((key, f"Spanish text equals the English text: {es!r}"))
        for phrase in find_untranslated(es, "es"):
            problems.append((key, f"English in Spanish text: {phrase!r}"))
        for phrase in find_untranslated(en, "en"):
            problems.append((key, f"Spanish in English text: {phrase!r}"))
    return problems


def _has_translatable_words(text: str) -> bool:
    cleaned = _clean(text, ())
    for m in _WORD.finditer(cleaned):
        low = m.group(0).lower().strip(".-'’")
        if len(low) > 2 and low not in ALLOW and low not in SHARED:
            return True
    return False
