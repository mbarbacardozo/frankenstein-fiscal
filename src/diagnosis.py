"""Diagnosis_Generator and Diagnosis_Validator.
MODULE: diagnosis
PURPOSE: One short paragraph per project in management language. The LLM only
         writes text: every number it may quote is computed by Python and
         passed in the context. The Diagnosis_Validator rejects any monetary
         amount, percentage or CPI/SPI/TCPI value that is not in the context
         (Req 12). Nothing here writes to the Data_Store.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations
import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal, Mapping, Optional, Sequence
from src import config, db, llm
from src.i18n import t
from src.models import DiscrepancyInfo, PackageMetrics, ProjectMetrics, ProjectRecord
Kind = Literal["money", "percent", "index"]
Source = Literal["cache", "llm", "template"]
# Displayed precision of each checked kind (decimals).
PRECISION: dict[str, int] = {"money": 0, "percent": 0, "index": 2}
@dataclass(frozen=True)
class CheckedNumber:
    value: float                     # scaled value (e.g. 1.2 millones -> 1200000.0)
    kind: Kind
    raw: str = ""                    # the digits as written, before any magnitude suffix
# --------------------------------------------------------------------------
# Number parsing and extraction
# --------------------------------------------------------------------------
_NUM = r"\d{1,3}(?:[.,]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?"
_DEC = r"\d+(?:[.,]\d+)?"
_CUR = r"(?:US\$|USD|\$)"
_MAG = (r"(?i:mil\s+millones|millones|mill[oó]n|millions?|billion)|MM|M|K|k|(?i:mil)")
_MAG_ONLY = r"(?i:millones|mill[oó]n|millions?)|MM"
_MAG_VALUE = [
    (re.compile(r"(?i)^mil\s+millones$|^billion$"), 1e9),
    (re.compile(r"(?i)^millones$|^mill[oó]n$|^millions?$|^MM$|^M$"), 1e6),
    (re.compile(r"(?i)^mil$|^k$"), 1e3),
]
_MONEY_PATTERNS = (
    re.compile(rf"{_CUR}\s*-?\s*(?P<n>{_NUM})(?:\s*(?P<m>{_MAG})(?![A-Za-z0-9]))?"),
    re.compile(rf"(?P<n>{_NUM})\s*(?:USD|US\$|(?i:d[oó]lares|dollars))(?![A-Za-z])"),
    re.compile(rf"(?P<n>{_NUM})\s*(?P<m>{_MAG_ONLY})(?![A-Za-z0-9])"),
)
_PERCENT = re.compile(rf"(?P<n>{_DEC})\s*(?:%|(?i:per\s?cent|por\s?ciento))")
_INDEX = re.compile(
    rf"(?<![A-Za-z])(?:TCPI|CPI|SPI)(?![A-Za-z])\s*"
    rf"(?:[:=(]|(?i:\b(?:of|de|is|es|at|to|was|fue)\b))?\s*(?P<n>{_DEC})"
)
def parse_decimal(token: str) -> float:
    """Parse a number whose separator is always a decimal mark (percent and indices)."""
    return float(token.replace(",", "."))
def parse_amount(token: str) -> float:
    """Parse a monetary number written with English or Spanish separators.
    Both separators present: the last one is the decimal mark. Repeated
    separator: thousands. A single separator followed by exactly three digits
    (and not a leading 0) is a thousands mark, otherwise a decimal mark.
    """
    s = token.strip()
    dots, commas = s.count("."), s.count(",")
    if dots and commas:
        decimal = "." if s.rfind(".") > s.rfind(",") else ","
        thousands = "," if decimal == "." else "."
        return float(s.replace(thousands, "").replace(decimal, "."))
    sep = "." if dots else ("," if commas else "")
    if not sep:
        return float(s)
    if s.count(sep) > 1:
        return float(s.replace(sep, ""))
    head, tail = s.split(sep)
    if len(tail) == 3 and head != "0":
        return float(head + tail)
    return float(head + "." + tail)
def _magnitude(word: Optional[str]) -> float:
    if not word:
        return 1.0
    w = word.strip()
    for pattern, factor in _MAG_VALUE:
        if pattern.match(w):
            return factor
    return 1.0
def extract_checked_numbers(text: str) -> list[CheckedNumber]:
    """Monetary amounts, percentages and CPI/SPI/TCPI values found in `text`.
    Everything else (WBS codes such as 3.2, kilometers, pipe sizes, dates,
    counts) is out of scope and never returned.
    """
    found: list[tuple[int, CheckedNumber]] = []
    used: list[tuple[int, int]] = []
    def free(span: tuple[int, int]) -> bool:
        return all(span[1] <= a or span[0] >= b for a, b in used)
    for pattern in _MONEY_PATTERNS:
        for m in pattern.finditer(text):
            span = m.span("n")
            if not free(span):
                continue
            used.append(m.span())
            raw = m.group("n")
            mag = m.groupdict().get("m")
            found.append((span[0], CheckedNumber(parse_amount(raw) * _magnitude(mag), "money", raw)))
    for m in _PERCENT.finditer(text):
        span = m.span("n")
        if free(span):
            used.append(span)
            found.append((span[0], CheckedNumber(parse_decimal(m.group("n")), "percent", m.group("n"))))
    for m in _INDEX.finditer(text):
        span = m.span("n")
        if free(span):
            used.append(span)
            found.append((span[0], CheckedNumber(parse_decimal(m.group("n")), "index", m.group("n"))))
    return [n for _, n in sorted(found, key=lambda t: t[0])]
def _round_half_up(value: float, decimals: int) -> float:
    """Absolute value rounded half up on the shortest decimal form (0.785 -> 0.79)."""
    quantum = Decimal(1).scaleb(-decimals)
    return float(Decimal(repr(abs(float(value)))).quantize(quantum, rounding=ROUND_HALF_UP))
def _identifier_numbers(identifiers: Sequence[str]) -> set[float]:
    """Numeric tokens of WBS codes, package names and cost descriptions."""
    out: set[float] = set()
    for token in re.findall(_DEC, " ".join(identifiers)):
        out.add(parse_decimal(token))
        out.add(parse_amount(token))
    return out
def validate_numbers(text: str, context: Mapping[str, Any]) -> bool:
    """True when every in-scope number of `text` is in `context`.
    A number matches when, rounded to the displayed precision of its kind
    (money 0 decimals, percent 0, index 2), it equals a context value of the
    same kind (absolute values, so a deductive total written as a reduction
    matches), or when it appears as a numeric token in the context identifiers.
    """
    allowed = {
        kind: {_round_half_up(v, PRECISION[kind]) for v in (context.get(kind) or {}).values()}
        for kind in PRECISION
    }
    idents = _identifier_numbers(context.get("identifiers") or ())
    for num in extract_checked_numbers(text):
        if _round_half_up(num.value, PRECISION[num.kind]) in allowed[num.kind]:
            continue
        candidates = {num.value}
        if num.raw:
            candidates |= {parse_amount(num.raw)}
            if re.fullmatch(_DEC, num.raw):
                candidates.add(parse_decimal(num.raw))
        if candidates & idents:
            continue
        return False
    return True
_PHOTO_WORDS = re.compile(
    r"(?i)\b(?:photos?|photograph\w*|pictures?|images?|fotos?|fotograf\w*|im[aá]genes?|imagen)\b")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


def validate_photo_package(text: str, context: Mapping[str, Any]) -> bool:
    """True unless the text cites the photo gap with the wrong package.

    Every sentence that mentions the photo must name the photo's package code and no other
    package code. Without photo evidence in the context there is nothing to check."""
    photo = context.get("photo")
    if not photo or not photo.get("code"):
        return True
    own = str(photo["code"])
    known = {str(c) for c in context.get("package_codes") or ()} | {own}
    for sentence in _SENTENCE_SPLIT.split(text):
        if not _PHOTO_WORDS.search(sentence):
            continue
        found = {c for c in known if re.search(rf"(?<![\d.,]){re.escape(c)}(?![\d]|[.,]\d)", sentence)}
        if own not in found or found - {own}:
            return False
    return True


# --------------------------------------------------------------------------
# Context
# --------------------------------------------------------------------------
def build_context(
    metrics: ProjectMetrics,
    state: str,
    driver: Optional[PackageMetrics],
    discrepancy: Optional[DiscrepancyInfo] = None,
    *,
    driver_name: str = "",
    driver_percent: Optional[float] = None,
    identifiers: Sequence[str] = (),
    package_codes: Sequence[str] = (),
) -> dict[str, Any]:
    """Computed values the LLM may quote. Undefined_Metrics (None) are dropped (Req 8.6).
    Amounts are USD. `identifiers` are the WBS codes, package names and cost
    descriptions whose numeric tokens the validator accepts.
    """
    money = {"eac": metrics.eac, "bac_current": metrics.bac,
             "bac_original": metrics.bac_original,
             "approved_total": metrics.approved_total,    # may be negative (deductive orders)
             "pending_total": metrics.pending_total,
             "driver_cv": driver.cv if driver is not None else None}
    percent: dict[str, Optional[float]] = {"driver_percent": driver_percent}
    if discrepancy is not None and discrepancy.flagged:
        percent.update({"photo_reported": discrepancy.reported_percent,
                        "photo_visible": discrepancy.visible_progress,
                        "photo_gap": abs(discrepancy.difference)})
    index = {"cpi": metrics.cpi, "spi": metrics.spi}
    photo = None
    if discrepancy is not None and discrepancy.flagged:
        # Photo evidence is its own fact: it belongs to its own package, not to the variance driver.
        photo = {"code": discrepancy.wbs_code, "reported": discrepancy.reported_percent,
                 "visible": discrepancy.visible_progress, "gap": abs(discrepancy.difference)}
    return {
        "photo": photo,
        "package_codes": [c for c in package_codes if c],
        "state": state,
        "money": {k: v for k, v in money.items() if v is not None},
        "percent": {k: v for k, v in percent.items() if v is not None},
        "index": {k: v for k, v in index.items() if v is not None},
        "driver": ({"code": driver.code, "name": driver_name} if driver is not None else None),
        "photo_discrepancy": bool(discrepancy is not None and discrepancy.flagged),
        "identifiers": [i for i in identifiers if i],
    }
def latest_discrepancy(store: db.SessionStore, project: ProjectRecord) -> Optional[DiscrepancyInfo]:
    """Photo evidence for the diagnosis: from the latest valid check of each package, the newest
    flagged one; when none is flagged, the newest check (not flagged). None without any check."""
    codes = {w.id: w.wbs_code for w in db.get_work_packages(store, project.id)}
    latest: dict[Any, Any] = {}
    for check in db.get_photo_checks(store, project.id):          # newest first
        if (not check.pending and check.visible_progress is not None
                and check.reported_percent is not None):
            latest.setdefault(check.work_package_id, check)
    if not latest:
        return None
    ordered = sorted(latest.values(), key=lambda c: c.id or 0, reverse=True)
    chosen = next((c for c in ordered if c.discrepancy_flagged), ordered[0])
    return DiscrepancyInfo(float(chosen.reported_percent), float(chosen.visible_progress),
                           float(chosen.reported_percent) - float(chosen.visible_progress),
                           bool(chosen.discrepancy_flagged), codes.get(chosen.work_package_id, ""))
def context_for_project(
    store: db.SessionStore,
    project: ProjectRecord,
    discrepancy: Optional[DiscrepancyInfo] = None,
) -> dict[str, Any]:
    """Read metrics from the store (never writes) and build the context.
    The latest photo Discrepancy of the project is included unless one is passed in."""
    if discrepancy is None:
        discrepancy = latest_discrepancy(store, project)
    from src import detail  # local import: detail pulls in the portfolio read model
    view = detail.build_project_detail(store, project)
    wps = db.get_work_packages(store, project.id)
    identifiers = [w.wbs_code for w in wps] + [w.wbs_name for w in wps] + [
        i.description for i in db.get_cost_items(store, project.id)]
    driver = None
    if view.driver is not None:
        driver = next(m for m in view.metrics.packages if m.code == view.driver.code)
    return build_context(
        view.metrics, view.state, driver, discrepancy,
        driver_name=view.driver.name if view.driver else "",
        driver_percent=view.driver.percent_complete if view.driver else None,
        identifiers=identifiers, package_codes=[w.wbs_code for w in wps])
# --------------------------------------------------------------------------
# Text: formatting, template and prompt
# --------------------------------------------------------------------------
_STATE_NAMES = {
    "en": {"alive": "alive", "zombie": "a zombie", "flatline": "flatlining",
           "undetermined": "undetermined"},
    "es": {"alive": "vivo", "zombie": "zombi", "flatline": "en flatline",
           "undetermined": "indeterminado"},
}
def fmt_money(value: float, language: str) -> str:
    """`USD 1,234,567` (en) or `USD 1.234.567` (es); negative values keep a minus sign."""
    shown = int(_round_half_up(value, 0))        # same rounding as the validator
    body = f"{shown:,}"
    if language == "es":
        body = body.replace(",", ".")
    return f"{'-' if value < 0 and shown else ''}USD {body}"
def fmt_percent(value: float) -> str:
    return f"{int(_round_half_up(value, 0))}%"
def fmt_index(value: float, language: str) -> str:
    s = f"{_round_half_up(value, 2):.2f}"
    return s.replace(".", ",") if language == "es" else s
def _action(context: Mapping[str, Any], language: str) -> str:
    driver = context.get("driver")
    code = driver["code"] if driver else ""
    state = context.get("state", "undetermined")
    photo_code = (context.get("photo") or {}).get("code") or ""
    es = language == "es"
    if photo_code:
        return (f"Acción recomendada: auditar los certificados de avance del paquete {photo_code} "
                "frente a las fotos de campo." if es else
                f"Recommended action: audit the progress certificates of package {photo_code} "
                "against the field photos.")
    if state == "flatline" and code:
        return (f"Acción recomendada: auditar los certificados de avance del contratista en el paquete {code}."
                if es else
                f"Recommended action: audit the contractor's progress certificates on package {code}.")
    if state == "zombie" and code:
        return (f"Acción recomendada: revisar con el contratista el plan de recuperación del paquete {code}."
                if es else
                f"Recommended action: review the recovery plan of package {code} with the contractor.")
    if state == "alive" and code:
        return (f"Acción recomendada: mantener el ritmo de control y vigilar el paquete {code}."
                if es else
                f"Recommended action: keep the current control cadence and watch package {code}.")
    return ("Acción recomendada: completar los datos de costo y avance antes de evaluar el proyecto."
            if es else
            "Recommended action: complete the cost and progress data before judging this project.")
def template_diagnosis(context: Mapping[str, Any], language: str) -> str:
    """Diagnosis built only from the computed values (fallback, Req 12.6, 12.7)."""
    es = language == "es"
    lang = "es" if es else "en"
    money, percent, index = context.get("money", {}), context.get("percent", {}), context.get("index", {})
    state_name = _STATE_NAMES[lang].get(context.get("state", "undetermined"),
                                        _STATE_NAMES[lang]["undetermined"])
    parts = [f"El proyecto está {state_name}." if es else f"The project is {state_name}."]
    idx = []
    if "cpi" in index:
        idx.append(f"CPI {fmt_index(index['cpi'], lang)}")
    if "spi" in index:
        idx.append(f"SPI {fmt_index(index['spi'], lang)}")
    if idx:
        parts.append((" y ".join(idx) if es else " and ".join(idx)) + ".")
    if "eac" in money and "bac_current" in money:
        parts.append(f"El EAC es {fmt_money(money['eac'], lang)} frente a un BAC de "
                     f"{fmt_money(money['bac_current'], lang)}." if es else
                     f"EAC is {fmt_money(money['eac'], lang)} against a BAC of "
                     f"{fmt_money(money['bac_current'], lang)}.")
    approved, pending = money.get("approved_total", 0.0), money.get("pending_total", 0.0)
    if "bac_original" in money and (approved or pending):
        orig = fmt_money(money["bac_original"], lang)
        if es:
            sentence = f"El presupuesto original era {orig}; las órdenes de cambio aprobadas suman {fmt_money(approved, lang)}"
            sentence += f" y las pendientes {fmt_money(pending, lang)}." if pending else "."
        else:
            sentence = f"The original budget was {orig}; approved change orders total {fmt_money(approved, lang)}"
            sentence += f" and pending ones {fmt_money(pending, lang)}." if pending else "."
        parts.append(sentence)
    driver = context.get("driver")
    if driver:
        label = f"{driver['code']} {driver['name']}".strip()
        tail = ""
        if "driver_cv" in money:
            tail += (f", con una variación de costo de {fmt_money(money['driver_cv'], lang)}" if es
                     else f", with a cost variance of {fmt_money(money['driver_cv'], lang)}")
        if "driver_percent" in percent:
            tail += (f" y {fmt_percent(percent['driver_percent'])} de avance" if es
                     else f" and {fmt_percent(percent['driver_percent'])} complete")
        parts.append(f"El paquete {label} explica la mayor parte de la variación{tail}." if es else
                     f"Package {label} drives most of the variance{tail}.")
    if "photo_visible" in percent and "photo_reported" in percent:
        pkg = (context.get("photo") or {}).get("code") or ""
        pkg_es = f" del paquete {pkg}" if pkg else ""
        pkg_en = f" of package {pkg}" if pkg else ""
        parts.append(f"La foto{pkg_es} muestra {fmt_percent(percent['photo_visible'])} de avance visible "
                     f"frente a {fmt_percent(percent['photo_reported'])} reportado." if es else
                     f"The field photo{pkg_en} shows {fmt_percent(percent['photo_visible'])} visible progress "
                     f"against {fmt_percent(percent['photo_reported'])} reported.")
    parts.append(_action(context, lang))
    return " ".join(parts)
_MONEY_FACTS = ("eac", "bac_current", "bac_original", "approved_total", "pending_total", "driver_cv",
                "unmatched_total")
_PERCENT_FACTS = ("driver_percent", "photo_reported", "photo_visible", "photo_gap")


def _facts(context: Mapping[str, Any], language: str) -> str:
    """Fact lines of a prompt. Every label is written in the report language through the i18n_Dictionary, and keys
    that only exist for the validator (per-package `cv_3.2`, `pct_3.2`, `found_*`) are not shown as raw keys:
    the report prompt lists those values in its own lines. This keeps English labels and identifiers such as
    `unmatched_total` out of a Spanish prompt (Req 36.2)."""
    lang = "es" if language == "es" else "en"
    lines = [f"- {t('fact.state', lang)}: {context.get('state')}"]
    for key, value in context.get("index", {}).items():
        lines.append(f"- {key.upper()}: {fmt_index(value, language)}")
    for key, value in context.get("money", {}).items():
        if key not in _MONEY_FACTS:
            continue
        if key in ("approved_total", "pending_total") and not value:
            continue                                  # no change orders: nothing to quote
        lines.append(f"- {t(f'fact.{key}', lang)}: {fmt_money(value, language)}")
    for key, value in context.get("percent", {}).items():
        if key in _PERCENT_FACTS and not key.startswith("photo_"):
            lines.append(f"- {t(f'fact.{key}', lang)}: {fmt_percent(value)}")
    driver = context.get("driver")
    if driver:
        lines.append(f"- {t('fact.driver', lang)} {driver['code']} {driver['name']}".rstrip())
    photo = context.get("photo")
    if photo:
        lines.append(t("fact.photo_evidence", lang, code=photo["code"], reported=fmt_percent(photo["reported"]),
                       visible=fmt_percent(photo["visible"]), gap=int(_round_half_up(photo["gap"], 0))))
    return "\n".join(lines)


def build_prompt(context: Mapping[str, Any], language: str) -> str:
    """Prompt that allows only the numbers of the context."""
    lang_name = "Spanish" if language == "es" else "English"
    return (
        "You are a project controls analyst for oil and gas capital projects. Write ONE short "
        f"paragraph (at most 110 words) in {lang_name}, in management language, diagnosing this project.\n"
        "Rules:\n"
        "- Quote only the numbers listed below, exactly as written. Do not compute, round, convert or "
        "invent any other monetary amount, percentage or index.\n"
        "- Cite the state, CPI, SPI, EAC versus BAC, the change order totals when listed, the package "
        "driving the variance and the photo discrepancy when one is listed. Skip any item that is not "
        "listed. A negative change order total is a reduction: you may write it as a positive amount "
        "with the word reduction.\n"
        "- The photo evidence (when listed) belongs ONLY to the package named in its own line. Cite it only "
        "with that package code, never with the variance driver package, and recommend the action on the "
        "photo package when a photo gap is listed.\n"
        "- BAC is the current budget (original plus approved change orders). Pending change orders are "
        "not counted in BAC yet.\n"
        "- Write natural prose: do not copy the fact labels literally and do not repeat words such as "
        "\"98% percent\".\n"
        "- End with exactly one concrete recommended action.\n\n"
        f"Facts (amounts in USD):\n{_facts(context, language)}"
    )
# --------------------------------------------------------------------------
# Generator
# --------------------------------------------------------------------------
MSG_CACHE_MISSING = ("The precomputed diagnosis for this project is missing. Run "
                     "`python scripts/generate_output_cache.py` to create it.")
MSG_RETRY_LATER = "The diagnosis service did not answer. Showing the template diagnosis; press \"Regenerate\" later."
MSG_INVALID_NUMBERS = ("The generated text quoted numbers that were not in the computed data, so it was "
                       "discarded. Showing the template diagnosis; press \"Regenerate\" to try again.")
@dataclass
class DiagnosisResult:
    text: str
    source: Source
    provider: Optional[str] = None
    model_id: Optional[str] = None
    notice: Optional[str] = None     # "cache_missing", "no_credentials", "auth", "rate_limit", "quota", "config", "llm_failed", "invalid_numbers"
    message: str = ""                # user-facing text for the notice
def _cached_entry(cache: Any, project_key: str, language: str) -> Optional[Mapping[str, Any]]:
    try:
        entry = cache[project_key][language]
    except (KeyError, TypeError):
        return None
    return entry if hasattr(entry, "get") and entry.get("text") else None
def generate_diagnosis(
    context: Mapping[str, Any],
    language: str,
    *,
    project_key: str,
    demo_mode: bool,
    regenerate: bool = False,
    cache: Any = None,
    attempts: int = 2,
) -> DiagnosisResult:
    """Diagnosis for one project. Never writes to the Data_Store.
    Demo_Mode reads the Output_Cache and makes no LLM call, unless the user
    presses Regenerate (Req 13.2, 13.4). Otherwise: LLM, validate, retry once,
    then the template (Req 12.6). Failures map to a notice and the template.
    """
    language = "es" if language == "es" else "en"
    template = template_diagnosis(context, language)
    if demo_mode and not regenerate:
        if cache is None:
            try:
                cache = db.load_demo_bundle().caches.get("diagnoses")
            except (db.DemoDataMissingError, OSError, ValueError, KeyError):
                cache = None
        entry = _cached_entry(cache, project_key, language)
        if entry is None:
            return DiagnosisResult(template, "template", notice="cache_missing", message=MSG_CACHE_MISSING)
        prov = db.output_provenance(entry)
        return DiagnosisResult(str(entry["text"]), "cache",
                               provider=prov[0] if prov else None, model_id=prov[1] if prov else None)
    prompt = build_prompt(context, language)
    for _ in range(max(1, attempts)):
        try:
            raw = llm.generate_text(prompt, language, max_tokens=config.DIAGNOSIS_MAX_TOKENS)
        except llm.LLMCredentialsMissingError as exc:
            return DiagnosisResult(template, "template", notice="no_credentials", message=str(exc))
        except llm.LLMAuthError as exc:
            return DiagnosisResult(template, "template", notice="auth", message=str(exc))
        except llm.LLMRateLimitError as exc:
            return DiagnosisResult(template, "template", notice="rate_limit", message=str(exc))
        except llm.LLMQuotaError as exc:
            return DiagnosisResult(template, "template", notice="quota", message=str(exc))
        except llm.LLMConfigError as exc:
            return DiagnosisResult(template, "template", notice="config", message=str(exc))
        except llm.LLMError:
            return DiagnosisResult(template, "template", notice="llm_failed", message=MSG_RETRY_LATER)
        text = " ".join(raw.split())
        if text and validate_numbers(text, context) and validate_photo_package(text, context):
            info = llm.last_call_info()
            return DiagnosisResult(text, "llm", provider=info.provider if info else None,
                                   model_id=info.model_id if info else None)
    return DiagnosisResult(template, "template", notice="invalid_numbers", message=MSG_INVALID_NUMBERS)
