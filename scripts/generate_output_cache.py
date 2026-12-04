"""Output_Cache for the Demo_Portfolio: precomputed LLM outputs.
Run:  python scripts/generate_output_cache.py --section diagnoses
Writes JSON files to data/synthetic/cache/, keyed by project_id:
  diagnoses.json    {project_id: {"es": entry, "en": entry}}
                    entry = {"text", "provider", "model_id"}
  photo_checks.json {project_id: {wbs_code: entry}}
                    entry = {"visible_progress", "description", "reported_percent",
                             "discrepancy_flagged", "file", "label", "provider", "model_id"}
  site_reports.json {project_id: {"es": entry, "en": entry}}
                    entry = {"markdown", "summary", "actions", "period_start", "period_end",
                             "provider", "model_id"}   (no Traceability_Block, no demo footer)
  board_explanations.json {"P03/3.2" | "P03/match": {"es": entry, "en": entry}}
                    entry = {"text", "action", "fingerprint", "provider", "model_id"}   (Deviation Board, one text
                    per Ticket and language; valid only for the same facts, action and evidence numbers)
Commands (each is resumable, rate limited and stops cleanly on a quota error):
  python scripts/generate_output_cache.py --section diagnoses
  python scripts/generate_output_cache.py --section photo_checks
  python scripts/generate_output_cache.py --section photo_descriptions   (text-only translation to Spanish)
  python scripts/generate_output_cache.py --section site_reports
  python scripts/generate_output_cache.py --section board_explanations
  python scripts/generate_output_cache.py --section <name> --status   (no network)
Every entry records the `provider` and the `model_id` that produced it
(Req 13.9); a file with an entry that lacks either field is never written.
Credentials come only from the environment or .streamlit/secrets.toml and are
never printed. Amounts and indices in the texts come from src/evm.py; the LLM
only writes the text and the Diagnosis_Validator checks every number.
"""
from __future__ import annotations
import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Callable, Optional, Sequence
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src import config, db  # noqa: E402
CACHE_DIR = ROOT / config.CACHE_DIR
LANGUAGES = ("es", "en")
SECTION_FILES = {
    "diagnoses": "diagnoses.json",
    "photo_checks": "photo_checks.json",
    "photo_descriptions": "photo_checks.json",     # Spanish translation of the cached descriptions
    "site_reports": "site_reports.json",
    "board_explanations": "board_explanations.json",
}
class CacheError(RuntimeError):
    """Raised when a section cannot be generated or written. The message is safe to print."""
def make_entry(text: str, provider: Optional[str], model_id: Optional[str], **extra: Any) -> dict[str, Any]:
    """One Output_Cache entry. `provider` and `model_id` are required (Req 13.9)."""
    if not provider or not model_id:
        raise CacheError("A cache entry needs both provider and model_id.")
    if not str(text).strip():
        raise CacheError("A cache entry needs a non-empty text.")
    return {"text": str(text), "provider": str(provider), "model_id": str(model_id), **extra}
def write_section(name: str, data: Any, cache_dir: Path = CACHE_DIR) -> Path:
    """Write one section file after checking that every entry records its provenance."""
    if name not in SECTION_FILES:
        raise CacheError(f"Unknown section {name!r}. Known sections: {', '.join(SECTION_FILES)}.")
    missing = db.entries_missing_provenance(data)
    if missing:
        raise CacheError(f"Entries without provider or model_id: {', '.join(missing[:5])}")
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / SECTION_FILES[name]
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")
    return path
MIN_PAUSE_SECONDS = 15.0  # free-tier providers allow only a few requests per minute
PAUSE_SECONDS = MIN_PAUSE_SECONDS
ATTEMPTS = 3              # attempts per diagnosis (each waits PAUSE_SECONDS before the call)
MAX_CONSECUTIVE_FAILURES = 2   # entries in a row without a valid text: stop calling the provider
# Notices that mean every further call would fail too: stop instead of retrying.
_FATAL_NOTICES = {"no_credentials", "auth", "config"}
# Notices that mean the provider quota is used up: stop cleanly, keep progress, report what is left.
_QUOTA_NOTICES = {"quota", "rate_limit"}
EXIT_QUOTA = 3
class QuotaReached(CacheError):
    """The provider answered 429 or a quota error. Finished entries were saved."""
def _existing(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}
def _default_generate(context: dict, language: str, project_key: str):
    from src import diagnosis, llm
    llm.reset_rate_limit()    # the per-session limit protects visitors, not this offline script
    # attempts=1: the script owns the retries so every call waits PAUSE_SECONDS first.
    return diagnosis.generate_diagnosis(context, language, project_key=project_key,
                                        demo_mode=False, attempts=1)
def _audit_ignore(store, project) -> list[str]:
    """Texts that stay in Spanish by design (project, package and cost item names), skipped by the audit."""
    names = [project.name]
    for w in db.get_work_packages(store, project.id):
        names += [w.wbs_name, w.scope_description or ""]
    names += [r.description for r in db.get_cbs_rows(store, project.id)]
    return [n for n in names if n]


def audit_problems(text: str, language: str, store, project) -> list[str]:
    """English phrases in a Spanish text (or Spanish ones in an English text) and raw identifiers (Req 36)."""
    from src import i18n_audit
    return i18n_audit.find_untranslated(text, language, ignore=_audit_ignore(store, project))


def _is_valid_entry(data: Any, key: str, language: str, context: dict, store=None, project=None) -> bool:
    """True when the cached entry exists, records its provenance and passes the Diagnosis_Validator and, when
    the project is given, the untranslated-text audit."""
    from src import diagnosis
    try:
        entry = data[key][language]
    except (KeyError, TypeError):
        return False
    if not isinstance(entry, dict) or db.entries_missing_provenance(entry):
        return False
    text = entry.get("text")
    if not (isinstance(text, str) and text.strip() and diagnosis.validate_numbers(text, context)
            and diagnosis.validate_photo_package(text, context)):
        return False
    return project is None or not audit_problems(text, language, store, project)
def _demo_projects(store) -> list:
    return [p for p in db.list_projects(store) if p.is_demo]
def pending_diagnoses(languages: Sequence[str] = LANGUAGES, cache_dir: Path = CACHE_DIR) -> list[str]:
    """Project/language pairs ("P03/en") that have no valid entry yet. No network, no writes."""
    from src import demo, diagnosis
    store = db.get_store("output-cache-status")[0]
    loaded = demo.load_demo_portfolio(store)
    if not loaded.ok:
        raise CacheError(loaded.error)
    data = _existing(cache_dir / SECTION_FILES["diagnoses"])
    missing = []
    for project in _demo_projects(store):
        context = diagnosis.context_for_project(store, project)
        for language in languages:
            if not _is_valid_entry(data, project.project_id, language, context, store, project):
                missing.append(f"{project.project_id}/{language}")
    return missing
def generate_diagnoses(
    languages: Sequence[str] = LANGUAGES,
    *,
    force: bool = False,
    cache_dir: Path = CACHE_DIR,
    generate: Optional[Callable[[dict, str, str], Any]] = None,
    only: Optional[set[str]] = None,
    pause: float = PAUSE_SECONDS,
    attempts: int = ATTEMPTS,
    out: Callable[[str], None] = print,
) -> Path:
    """Diagnoses (es, en) of the 10 Demo_Portfolio projects through the real provider.
    Resumable: entries already in diagnoses.json that record provenance and pass the
    Diagnosis_Validator are kept, and only the missing project/language pairs are
    generated (`force` regenerates all). Calls are `pause` seconds apart. On a 429 or
    quota error the script saves what it has and raises QuotaReached with the number of
    pairs still missing. A template fallback is never cached.
    """
    from src import demo, diagnosis
    generate = generate or _default_generate
    store = db.get_store("output-cache-generator")[0]
    loaded = demo.load_demo_portfolio(store)
    if not loaded.ok:
        raise CacheError(loaded.error)
    path = cache_dir / SECTION_FILES["diagnoses"]
    data: dict[str, Any] = _existing(path)
    projects = _demo_projects(store)
    contexts = {p.project_id: diagnosis.context_for_project(store, p) for p in projects}
    # An old entry is only replaced by a new valid one (a failed call never removes it),
    # except entries that are no longer valid: they count as missing and are dropped.
    by_key = {p.project_id: p for p in projects}
    valid_before = {(k, lang) for k in contexts for lang in languages
                    if _is_valid_entry(data, k, lang, contexts[k], store, by_key[k])}
    for k in list(data):
        for lang in list(data[k]) if isinstance(data[k], dict) else []:
            if lang in languages and (k, lang) not in valid_before:
                del data[k][lang]
    failures: list[str] = []
    quota_hit = False
    first_call = True
    consecutive_failures = 0
    for project in projects:
        key = project.project_id
        context = contexts[key]
        for language in languages:
            have = (key, language) in valid_before
            if only is not None and f"{key}/{language}" not in only:
                continue
            if quota_hit or (have and not force):
                continue
            if consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
                if not have:
                    failures.append(f"{key}/{language}")
                continue
            done = False
            for attempt in range(1, attempts + 1):
                if not first_call and pause:
                    time.sleep(pause)
                first_call = False
                result = generate(context, language, key)
                if result.source == "llm" and audit_problems(result.text, language, store, project):
                    out(f"{key} {language}: attempt {attempt} rejected by the translation audit "
                        f"({', '.join(audit_problems(result.text, language, store, project))})")
                    continue
                if result.source == "llm" and result.provider and result.model_id:
                    data.setdefault(key, {})[language] = make_entry(
                        result.text, result.provider, result.model_id)
                    write_section("diagnoses", data, cache_dir)     # save after every entry
                    out(f"{key} {language}: ok ({result.provider} / {result.model_id})")
                    done = True
                    break
                if result.notice in _QUOTA_NOTICES:
                    quota_hit = True
                    out(f"{key} {language}: provider quota reached ({result.notice})")
                    break
                if result.notice in _FATAL_NOTICES:
                    write_section("diagnoses", data, cache_dir)
                    raise CacheError(f"{result.notice}: {result.message}")
                out(f"{key} {language}: attempt {attempt} gave {result.notice or result.source}")
            if quota_hit:
                continue
            if done:
                consecutive_failures = 0
            else:
                consecutive_failures += 1
                if not have:
                    failures.append(f"{key}/{language}")
                if consecutive_failures == MAX_CONSECUTIVE_FAILURES:
                    out("Provider keeps failing (outage). Skipping the remaining calls.")
    written = write_section("diagnoses", data, cache_dir)   # progress is kept even on failure
    total = len(projects) * len(languages)
    remaining = [f"{p.project_id}/{lang}" for p in projects for lang in languages
                 if not _is_valid_entry(data, p.project_id, lang, contexts[p.project_id], store, p)]
    if quota_hit:
        raise QuotaReached(
            f"Provider quota reached. {total - len(remaining)} of {total} diagnoses are saved; "
            f"{len(remaining)} remain ({', '.join(remaining)}). Wait for the quota to reset "
            "and run the same command again.")
    if failures:
        raise CacheError(f"No valid diagnosis for: {', '.join(failures)}. The finished entries "
                         "were saved; run the script again to resume.")
    return written
# --- photo_checks (task 2.3) ------------------------------------------------------------------
# Integrity rule (Req 20.12, 20.14): the cached visible_progress is the real output of the
# vision model; the Photo_Metadata_File `visible_progress` (human ground truth) is never read here.

def _photo_targets(store) -> list[dict]:
    """One target per Demo_Photo: project, package, reported percent and image path."""
    from src import vision
    projects = {p.project_id: p for p in _demo_projects(store)}
    targets = []
    for meta in vision.load_photo_metadata():
        project = projects.get(str(meta.get("project_id")))
        if project is None:
            continue
        wp = next((w for w in db.get_work_packages(store, project.id)
                   if w.wbs_code == str(meta.get("wbs_code"))), None)
        if wp is None:
            continue
        targets.append({"project_id": project.project_id, "wbs_code": wp.wbs_code,
                        "wbs_name": wp.wbs_name, "scope": wp.scope_description,
                        "reported_percent": float(wp.percent_complete),
                        "file": str(meta["file"]), "path": vision.PHOTOS_DIR / str(meta["file"])})
    return targets


def _is_valid_photo_entry(data: Any, target: dict) -> bool:
    from src import vision
    try:
        entry = data[target["project_id"]][target["wbs_code"]]
    except (KeyError, TypeError):
        return False
    if not isinstance(entry, dict) or db.entries_missing_provenance(entry):
        return False
    visible = vision.valid_progress(entry.get("visible_progress"))
    if visible is None or entry.get("reported_percent") != target["reported_percent"]:
        return False
    return bool(entry.get("discrepancy_flagged")) == vision.is_discrepancy(target["reported_percent"], visible)


def _default_analyze(image: bytes, target: dict):
    from src import llm, vision
    llm.reset_rate_limit()    # the per-session limit protects visitors, not this offline script
    return vision.check_photo_live(image, target["reported_percent"], target["wbs_code"],
                                   target["wbs_name"], target["scope"])


def _demo_store(name: str):
    from src import demo
    store = db.get_store(name)[0]
    loaded = demo.load_demo_portfolio(store)
    if not loaded.ok:
        raise CacheError(loaded.error)
    return store


def pending_photo_checks(cache_dir: Path = CACHE_DIR) -> list[str]:
    """Demo photos ("P03/3.2") without a valid cached check. No network, no writes."""
    targets = _photo_targets(_demo_store("output-cache-status"))
    data = _existing(cache_dir / SECTION_FILES["photo_checks"])
    return [f"{t['project_id']}/{t['wbs_code']}" for t in targets if not _is_valid_photo_entry(data, t)]


def generate_photo_checks(
    languages: Sequence[str] = LANGUAGES,      # unused: photo checks have no language
    *,
    force: bool = False,
    cache_dir: Path = CACHE_DIR,
    analyze: Optional[Callable[[bytes, dict], Any]] = None,
    pause: float = PAUSE_SECONDS,
    attempts: int = ATTEMPTS,
    out: Callable[[str], None] = print,
) -> Path:
    """Real vision checks of every Demo_Photo, resumable and `pause` seconds apart.
    The file is saved after every entry. On a quota error the finished entries are kept
    and QuotaReached reports what is left; any other failure is retried `attempts` times.
    """
    analyze = analyze or _default_analyze
    store = _demo_store("output-cache-photos")
    targets = _photo_targets(store)
    if not targets:
        raise CacheError("No Demo_Photo matches a demo Work_Package. Check data/photos/metadata.json.")
    path = cache_dir / SECTION_FILES["photo_checks"]
    data: dict[str, Any] = _existing(path)
    first_call, quota_hit, failures, consecutive = True, False, [], 0
    for target in targets:
        key = f"{target['project_id']}/{target['wbs_code']}"
        if quota_hit or (_is_valid_photo_entry(data, target) and not force):
            continue
        if consecutive >= MAX_CONSECUTIVE_FAILURES:
            failures.append(key)
            continue
        try:
            image = Path(target["path"]).read_bytes()
        except OSError:
            failures.append(key)
            out(f"{key}: photo file {target['file']} not found")
            continue
        done = False
        for attempt in range(1, attempts + 1):
            if not first_call and pause:
                time.sleep(pause)
            first_call = False
            check = analyze(image, target)
            if check.status == "ok" and check.provider and check.model_id:
                data.setdefault(target["project_id"], {})[target["wbs_code"]] = {
                    "visible_progress": check.visible_progress,
                    "description": check.description,
                    "reported_percent": target["reported_percent"],
                    "discrepancy_flagged": bool(check.discrepancy),
                    "file": target["file"],
                    "label": "Synthetic demo scenario",
                    "provider": check.provider,
                    "model_id": check.model_id,
                }
                write_section("photo_checks", data, cache_dir)
                out(f"{key}: ok, visible {check.visible_progress:g} vs reported "
                    f"{target['reported_percent']:g} ({check.provider} / {check.model_id})")
                done = True
                break
            if check.status == "rate_limit":
                quota_hit = True
                out(f"{key}: provider quota reached")
                break
            if check.status in ("no_credentials", "unsupported"):
                write_section("photo_checks", data, cache_dir)
                raise CacheError(f"{key}: {check.message}")
            out(f"{key}: attempt {attempt} gave {check.status}")
        if quota_hit:
            continue
        consecutive = 0 if done else consecutive + 1
        if not done:
            failures.append(key)
            if consecutive == MAX_CONSECUTIVE_FAILURES:
                out("Provider keeps failing (outage). Skipping the remaining calls.")
    written = write_section("photo_checks", data, cache_dir)
    remaining = [f"{t['project_id']}/{t['wbs_code']}" for t in targets
                 if not _is_valid_photo_entry(data, t)]
    if quota_hit:
        raise QuotaReached(f"Provider quota reached. {len(targets) - len(remaining)} of {len(targets)} "
                           f"photo checks are saved; {len(remaining)} remain ({', '.join(remaining)}). "
                           "Wait for the quota to reset and run the same command again.")
    if failures:
        raise CacheError(f"No valid photo check for: {', '.join(failures)}. The finished entries "
                         "were saved; run the script again to resume.")
    return written


# --- photo_descriptions: Spanish text of the cached photo checks -----------------------------
# The numbers of a cached photo check are never touched: only `description_es`,
# `description_es_provider` and `description_es_model_id` are added, from the TEXT model.
TRANSLATE_PROMPT = ("Translate this one-sentence description of a construction site photo from English to "
                    "Spanish. Keep every number and unit as is. Reply with only the translation.\n\n{text}")
def _has_spanish(entry: Any) -> bool:
    return (isinstance(entry, dict) and bool(str(entry.get("description_es") or "").strip())
            and bool(entry.get("description_es_model_id")) and bool(entry.get("description_es_provider")))
def _description_targets(data: dict) -> list[tuple[str, str]]:
    return [(p, c) for p, by in sorted(data.items()) if isinstance(by, dict)
            for c, e in sorted(by.items()) if isinstance(e, dict) and str(e.get("description") or "").strip()]
def pending_photo_descriptions(cache_dir: Path = CACHE_DIR) -> list[str]:
    """Cached photo checks ("P03/3.2") without a Spanish description. No network, no writes."""
    data = _existing(cache_dir / SECTION_FILES["photo_descriptions"])
    return [f"{p}/{c}" for p, c in _description_targets(data) if not _has_spanish(data[p][c])]
def _default_translate(text: str):
    """(Spanish text, provider, model_id) from one text-LLM call; raises src.llm errors."""
    from src import llm
    llm.reset_rate_limit()
    out = llm.generate_text(TRANSLATE_PROMPT.format(text=text), "es", max_tokens=300)
    info = llm.last_call_info()
    return out.strip(), (info.provider if info else None), (info.model_id if info else None)
def generate_photo_descriptions(
    languages: Sequence[str] = LANGUAGES,      # unused
    *,
    force: bool = False,
    cache_dir: Path = CACHE_DIR,
    translate: Optional[Callable[[str], Any]] = None,
    pause: float = PAUSE_SECONDS,
    attempts: int = ATTEMPTS,
    out: Callable[[str], None] = print,
) -> Path:
    """Translate the English description of every cached photo check to Spanish (text model only).
    Resumable, `pause` seconds apart, saved after every entry; a quota error keeps progress."""
    from src import llm
    translate = translate or _default_translate
    path = cache_dir / SECTION_FILES["photo_descriptions"]
    data: dict[str, Any] = _existing(path)
    if not _description_targets(data):
        raise CacheError("No cached photo check found. Run --section photo_checks first.")
    first_call, quota_hit, failures, consecutive = True, False, [], 0
    for project, code in _description_targets(data):
        key = f"{project}/{code}"
        entry = data[project][code]
        if quota_hit or (_has_spanish(entry) and not force):
            continue
        if consecutive >= MAX_CONSECUTIVE_FAILURES:
            failures.append(key)
            continue
        done = False
        for attempt in range(1, attempts + 1):
            if not first_call and pause:
                time.sleep(pause)
            first_call = False
            try:
                text, provider, model_id = translate(str(entry["description"]))
            except (llm.LLMQuotaError, llm.LLMRateLimitError):
                quota_hit = True
                out(f"{key}: provider quota reached")
                break
            except (llm.LLMCredentialsMissingError, llm.LLMAuthError) as exc:
                raise CacheError(f"{key}: {exc}") from None
            except llm.LLMError:
                out(f"{key}: attempt {attempt} failed")
                continue
            if str(text).strip() and provider and model_id:
                entry["description_es"] = str(text).strip()
                entry["description_es_provider"] = str(provider)
                entry["description_es_model_id"] = str(model_id)
                write_section("photo_descriptions", data, cache_dir)
                out(f"{key}: ok ({provider} / {model_id})")
                done = True
                break
            out(f"{key}: attempt {attempt} gave an empty translation")
        if quota_hit:
            continue
        consecutive = 0 if done else consecutive + 1
        if not done:
            failures.append(key)
    written = write_section("photo_descriptions", data, cache_dir)
    remaining = pending_photo_descriptions(cache_dir)
    if quota_hit:
        raise QuotaReached(f"Provider quota reached. {len(remaining)} Spanish descriptions remain "
                           f"({', '.join(remaining)}). Wait for the quota to reset and run the same command again.")
    if failures:
        raise CacheError(f"No translation for: {', '.join(failures)}. The finished entries "
                         "were saved; run the script again to resume.")
    return written
# --- site_reports (task 14.3) -------------------------------------------------------------------
def _is_valid_report_entry(data: Any, key: str, language: str, store, project) -> bool:
    """True when the cached report text records its provenance, passes the Diagnosis_Validator and the
    untranslated-text audit (summary, actions and the whole Markdown body)."""
    from src import report
    try:
        entry = data[key][language]
    except (KeyError, TypeError):
        return False
    if not isinstance(entry, dict) or db.entries_missing_provenance(entry):
        return False
    summary, actions = entry.get("summary"), entry.get("actions")
    if not (isinstance(summary, str) and summary.strip() and isinstance(actions, list)
            and 1 <= len(actions) <= report.MAX_ACTIONS and all(isinstance(a, str) and a.strip() for a in actions)):
        return False
    rd = report.collect_report_data(store, project)
    if not report.validate_text(report.ReportText(summary, actions), report.report_context(store, project, rd)):
        return False
    text = "\n".join([summary, *actions])
    return not audit_problems(text, language, store, project)
def _default_report(store, project, language: str):
    from src import llm, report
    llm.reset_rate_limit()    # the per-session limit protects visitors, not this offline script
    return report.generate_site_report(store, project, language, demo_mode=False, attempts=1)
def pending_site_reports(languages: Sequence[str] = LANGUAGES, cache_dir: Path = CACHE_DIR) -> list[str]:
    """Project/language pairs ("P03/en") without a valid cached site report. No network, no writes."""
    store = _demo_store("output-cache-status")
    data = _existing(cache_dir / SECTION_FILES["site_reports"])
    return [f"{p.project_id}/{lang}" for p in _demo_projects(store) for lang in languages
            if not _is_valid_report_entry(data, p.project_id, lang, store, p)]
def generate_site_reports(
    languages: Sequence[str] = LANGUAGES,
    *,
    force: bool = False,
    cache_dir: Path = CACHE_DIR,
    generate: Optional[Callable[[Any, Any, str], Any]] = None,
    only: Optional[set[str]] = None,
    pause: float = PAUSE_SECONDS,
    attempts: int = ATTEMPTS,
    out: Callable[[str], None] = print,
) -> Path:
    """Site reports (es, en) of the 10 Demo_Portfolio projects through the real provider.
    Resumable and `pause` seconds apart, saved after every entry. The cache holds the model-written
    summary and actions plus the Markdown body; the Traceability_Block and the demo footer are never
    stored (Req 23.10, 23.14). A template fallback is never cached.
    """
    generate = generate or _default_report
    store = _demo_store("output-cache-reports")
    path = cache_dir / SECTION_FILES["site_reports"]
    data: dict[str, Any] = _existing(path)
    projects = _demo_projects(store)
    valid_before = {(p.project_id, lang) for p in projects for lang in languages
                    if _is_valid_report_entry(data, p.project_id, lang, store, p)}
    for k in list(data):
        for lang in list(data[k]) if isinstance(data[k], dict) else []:
            if lang in languages and (k, lang) not in valid_before:
                del data[k][lang]
    failures: list[str] = []
    quota_hit, first_call, consecutive = False, True, 0
    for project in projects:
        key = project.project_id
        for language in languages:
            have = (key, language) in valid_before
            if only is not None and f"{key}/{language}" not in only:
                continue
            if quota_hit or (have and not force):
                continue
            if consecutive >= MAX_CONSECUTIVE_FAILURES:
                if not have:
                    failures.append(f"{key}/{language}")
                continue
            done = False
            for attempt in range(1, attempts + 1):
                if not first_call and pause:
                    time.sleep(pause)
                first_call = False
                result = generate(store, project, language)
                if result.source == "llm" and result.text and audit_problems(
                        "\n".join([result.text.summary, *result.text.actions]), language, store, project):
                    out(f"{key} {language}: attempt {attempt} rejected by the translation audit")
                    continue
                if result.source == "llm" and result.provider and result.model_id and result.text:
                    data.setdefault(key, {})[language] = {
                        "markdown": result.body, "summary": result.text.summary,
                        "actions": list(result.text.actions),
                        "period_start": result.period_start.isoformat(),
                        "period_end": result.period_end.isoformat(),
                        "provider": result.provider, "model_id": result.model_id}
                    write_section("site_reports", data, cache_dir)
                    out(f"{key} {language}: ok ({result.provider} / {result.model_id})")
                    done = True
                    break
                if result.notice in _QUOTA_NOTICES:
                    quota_hit = True
                    out(f"{key} {language}: provider quota reached ({result.notice})")
                    break
                if result.notice in _FATAL_NOTICES:
                    write_section("site_reports", data, cache_dir)
                    raise CacheError(f"{result.notice}: {result.message}")
                out(f"{key} {language}: attempt {attempt} gave {result.notice or result.source}")
            if quota_hit:
                continue
            consecutive = 0 if done else consecutive + 1
            if not done:
                if not have:
                    failures.append(f"{key}/{language}")
                if consecutive == MAX_CONSECUTIVE_FAILURES:
                    out("Provider keeps failing (outage). Skipping the remaining calls.")
    written = write_section("site_reports", data, cache_dir)
    total = len(projects) * len(languages)
    remaining = [f"{p.project_id}/{lang}" for p in projects for lang in languages
                 if not _is_valid_report_entry(data, p.project_id, lang, store, p)]
    if quota_hit:
        raise QuotaReached(
            f"Provider quota reached. {total - len(remaining)} of {total} site reports are saved; "
            f"{len(remaining)} remain ({', '.join(remaining)}). Wait for the quota to reset "
            "and run the same command again.")
    if failures:
        raise CacheError(f"No valid site report for: {', '.join(failures)}. The finished entries "
                         "were saved; run the script again to resume.")
    return written
# --- board_explanations (Deviation Board, Req 58.6) ---------------------------------------------------------
# One text per demo Ticket and language. The Ticket facts, the Proposed_Action and the evidence numbers come from
# src/deviation_board.py; the LLM only writes the explanation, and every number in it is checked.
BOARD_MAX_TOKENS = 300


def _board_context(store):
    """(inputs, [(ticket, evidence, action)]) of the demo portfolio loaded in `store`."""
    from src import board_data, deviation_board as dvb
    inputs, tickets = board_data.build_board(store)
    rows = []
    for ticket in tickets:
        ev = dvb.build_evidence(ticket, inputs)
        rows.append((ticket, ev, dvb.propose_action(ticket, ev)))
    return inputs, rows


def _is_valid_board_entry(data: Any, ticket, ev, action: str, language: str, store=None, project=None) -> bool:
    """A cached entry that records provenance, the same action and fingerprint, passes the number check and,
    when the project is given, the untranslated-text audit."""
    from src import deviation_board as dvb
    hit = dvb.cached_text(data, ticket, ev, action, language)
    if hit is None:
        return False
    return project is None or not audit_problems(hit.text, language, store, project)


def _default_board_generate(prompt: str, language: str):
    from src import deviation_board as dvb, llm
    llm.reset_rate_limit()          # the per-session limit protects visitors, not this offline script
    text = llm.generate_text(prompt, language, max_tokens=BOARD_MAX_TOKENS)
    info = llm.last_call_info()
    return dvb.LlmText(text, info.provider if info else "", info.model_id if info else "")


def pending_board_explanations(languages: Sequence[str] = LANGUAGES, cache_dir: Path = CACHE_DIR) -> list[str]:
    """Ticket/language pairs ("P03/3.2/en", "P03/match/es") with no valid entry yet. No network, no writes."""
    from src import demo, deviation_board as dvb
    store = db.get_store("output-cache-status")[0]
    loaded = demo.load_demo_portfolio(store)
    if not loaded.ok:
        raise CacheError(loaded.error)
    data = _existing(cache_dir / SECTION_FILES["board_explanations"])
    _, rows = _board_context(store)
    return [f"{dvb.cache_key(ticket)}/{language}" for ticket, ev, action in rows for language in languages
            if not _is_valid_board_entry(data, ticket, ev, action, language)]


def generate_board_explanations(
    languages: Sequence[str] = LANGUAGES,
    *,
    force: bool = False,
    cache_dir: Path = CACHE_DIR,
    generate: Optional[Callable[[str, str], Any]] = None,
    only: Optional[set[str]] = None,
    pause: float = PAUSE_SECONDS,
    attempts: int = ATTEMPTS,
    out: Callable[[str], None] = print,
) -> Path:
    """Explanations (es, en) of the Deviation Board Tickets of the Demo_Portfolio through the real provider.
    Resumable like `generate_diagnoses`: valid entries are kept, only the missing ticket/language pairs are
    generated (`force` regenerates all), calls are `pause` seconds apart, every finished entry is saved, a quota
    error stops cleanly with QuotaReached, and a template is never cached. `generate(prompt, language)` returns
    an `LlmText` or raises an `llm.LLMError`."""
    from src import demo, deviation_board as dvb, diagnosis, llm
    generate = generate or _default_board_generate
    store = db.get_store("output-cache-generator")[0]
    loaded = demo.load_demo_portfolio(store)
    if not loaded.ok:
        raise CacheError(loaded.error)
    path = cache_dir / SECTION_FILES["board_explanations"]
    data: dict[str, Any] = _existing(path)
    projects = {p.project_id: p for p in _demo_projects(store)}
    inputs, rows = _board_context(store)
    valid_before = {(dvb.cache_key(tk), lang) for tk, ev, action in rows for lang in languages
                    if _is_valid_board_entry(data, tk, ev, action, lang, store, projects.get(tk.project_id))}
    for key in list(data):                                 # entries that are no longer valid count as missing
        node = data[key]
        for lang in list(node) if isinstance(node, dict) else []:
            if lang in languages and (key, lang) not in valid_before:
                del node[lang]
        if not node:
            del data[key]
    failures: list[str] = []
    quota_hit = False
    first_call = True
    consecutive_failures = 0
    for ticket, ev, action in rows:
        key = dvb.cache_key(ticket)
        project = projects.get(ticket.project_id)
        for language in languages:
            have = (key, language) in valid_before
            if only is not None and f"{key}/{language}" not in only:
                continue
            if quota_hit or (have and not force):
                continue
            if consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
                if not have:
                    failures.append(f"{key}/{language}")
                continue
            ctx = dvb.number_context(ticket, ev)
            prompt = dvb.explanation_prompt(ticket, ev, action, language)
            done = False
            for attempt in range(1, attempts + 1):
                if not first_call and pause:
                    time.sleep(pause)
                first_call = False
                try:
                    reply = generate(prompt, language)
                except (llm.LLMQuotaError, llm.LLMRateLimitError):
                    quota_hit = True
                    out(f"{key} {language}: provider quota reached")
                    break
                except (llm.LLMAuthError, llm.LLMCredentialsMissingError, llm.LLMConfigError) as exc:
                    write_section("board_explanations", data, cache_dir)
                    raise CacheError(f"{type(exc).__name__}: {exc}")
                except llm.LLMError:
                    out(f"{key} {language}: attempt {attempt} failed")
                    continue
                text = " ".join(str(reply.text).split())
                if not (text and reply.provider and reply.model_id and diagnosis.validate_numbers(text, ctx)):
                    out(f"{key} {language}: attempt {attempt} rejected by the number check")
                    continue
                problems = audit_problems(text, language, store, project) if project else []
                if problems:
                    out(f"{key} {language}: attempt {attempt} rejected by the translation audit ({', '.join(problems)})")
                    continue
                data.setdefault(key, {})[language] = make_entry(
                    text, reply.provider, reply.model_id, action=action,
                    fingerprint=dvb.fingerprint(ticket, ev, action))
                write_section("board_explanations", data, cache_dir)     # save after every entry
                out(f"{key} {language}: ok ({reply.provider} / {reply.model_id})")
                done = True
                break
            if quota_hit:
                continue
            if done:
                consecutive_failures = 0
            else:
                consecutive_failures += 1
                if not have:
                    failures.append(f"{key}/{language}")
                if consecutive_failures == MAX_CONSECUTIVE_FAILURES:
                    out("Provider keeps failing (outage). Skipping the remaining calls.")
    written = write_section("board_explanations", data, cache_dir)   # progress is kept even on failure
    remaining = [f"{dvb.cache_key(tk)}/{lang}" for tk, ev, action in rows for lang in languages
                 if not _is_valid_board_entry(data, tk, ev, action, lang)]
    total = len(rows) * len(languages)
    if quota_hit:
        raise QuotaReached(
            f"Provider quota reached. {total - len(remaining)} of {total} board explanations are saved; "
            f"{len(remaining)} remain. Wait for the quota to reset and run the same command again.")
    if failures:
        raise CacheError(f"No valid board explanation for {len(failures)} pairs (first: {', '.join(failures[:5])}). "
                         "The finished entries were saved; run the script again to resume.")
    return written


# Section generators are registered here.
SECTIONS: dict[str, Callable[..., Any]] = {"diagnoses": generate_diagnoses,
                                           "photo_checks": generate_photo_checks,
                                           "photo_descriptions": generate_photo_descriptions,
                                           "site_reports": generate_site_reports,
                                           "board_explanations": generate_board_explanations}
PENDING: dict[str, Callable[..., list[str]]] = {
    "diagnoses": lambda languages: pending_diagnoses(languages),
    "photo_checks": lambda languages: pending_photo_checks(),
    "photo_descriptions": lambda languages: pending_photo_descriptions(),
    "site_reports": lambda languages: pending_site_reports(languages),
    "board_explanations": lambda languages: pending_board_explanations(languages),
}


def audit_failures(section: str, languages: Sequence[str] = LANGUAGES, cache_dir: Path = CACHE_DIR) -> list[str]:
    """Entries ("P06/es") of a cached section whose text fails the untranslated-text audit. No network, no writes."""
    from src import demo
    store = db.get_store("output-cache-audit")[0]
    if not demo.load_demo_portfolio(store).ok:
        raise CacheError("The demo data is missing: run python scripts/generate_synthetic.py")
    data = _existing(cache_dir / SECTION_FILES[section])
    failing = []
    for project in _demo_projects(store):
        for language in languages:
            entry = (data.get(project.project_id) or {}).get(language)
            if not isinstance(entry, dict):
                continue
            text = entry.get("text") if section == "diagnoses" else "\n".join(
                [str(entry.get("summary", "")), *map(str, entry.get("actions", []))])
            if section == "site_reports":
                text += "\n" + str(entry.get("markdown", ""))
            if audit_problems(str(text or ""), language, store, project):
                failing.append(f"{project.project_id}/{language}")
    return failing


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Generate the Output_Cache of the Demo_Portfolio.")
    parser.add_argument("--section", choices=sorted(SECTION_FILES), required=True)
    parser.add_argument("--languages", nargs="+", choices=LANGUAGES, default=list(LANGUAGES))
    parser.add_argument("--force", action="store_true",
                        help="regenerate entries that already exist in the cache file")
    parser.add_argument("--pause", type=float, default=PAUSE_SECONDS,
                        help=f"seconds between provider calls (minimum {MIN_PAUSE_SECONDS:g})")
    parser.add_argument("--only-failing-audit", action="store_true",
                        help="regenerate only the entries whose text fails the untranslated-text audit "
                             "(diagnoses and site_reports); other entries are left as they are")
    parser.add_argument("--status", action="store_true",
                        help="list the entries still missing and exit (no network calls)")
    args = parser.parse_args(argv)
    import logging
    logging.basicConfig(level=logging.WARNING, format="%(name)s: %(message)s")  # real cause of each failed call
    if args.status:
        pending = PENDING.get(args.section)
        if pending is None:
            print(f"ERROR: the {args.section!r} section is not implemented yet.", file=sys.stderr)
            return 2
        try:
            missing = pending(tuple(args.languages))
        except CacheError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
        label = args.section.replace("_", " ")
        print(f"{len(missing)} {label} missing" + (f": {', '.join(missing)}" if missing else ""))
        return 0
    if args.pause < MIN_PAUSE_SECONDS:
        print(f"ERROR: --pause must be at least {MIN_PAUSE_SECONDS:g} seconds.", file=sys.stderr)
        return 2
    generator = SECTIONS.get(args.section)
    if generator is None:
        print(f"ERROR: the {args.section!r} section is not implemented yet.", file=sys.stderr)
        return 2
    try:
        kwargs: dict[str, Any] = {}
        if args.only_failing_audit:
            if args.section not in ("diagnoses", "site_reports"):
                print("ERROR: --only-failing-audit applies to diagnoses and site_reports.", file=sys.stderr)
                return 2
            failing = audit_failures(args.section, tuple(args.languages))
            if not failing:
                print("No entry fails the untranslated-text audit.")
                return 0
            print(f"Regenerating {len(failing)} entries that fail the audit: {', '.join(failing)}")
            kwargs = {"only": set(failing), "force": True}
        path = generator(languages=tuple(args.languages), pause=args.pause,
                         **({"force": args.force} if not kwargs else {}), **kwargs)
    except QuotaReached as exc:
        print(f"STOPPED: {exc}", file=sys.stderr)
        return EXIT_QUOTA
    except CacheError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"Wrote {path.relative_to(ROOT)}")
    return 0
if __name__ == "__main__":
    sys.exit(main())
