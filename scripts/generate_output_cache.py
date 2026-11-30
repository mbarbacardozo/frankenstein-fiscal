"""Output_Cache for the Demo_Portfolio: precomputed LLM outputs.
Run:  python scripts/generate_output_cache.py --section diagnoses
Writes JSON files to data/synthetic/cache/, keyed by project_id:
  diagnoses.json    {project_id: {"es": entry, "en": entry}}
                    entry = {"text", "provider", "model_id"}
  photo_checks.json {project_id: {wbs_code: entry}}   (task 2.3, on hold)
  site_reports.json {project_id: {"es": entry, ...}}  (task 14.3)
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
    "site_reports": "site_reports.json",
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
def _is_valid_entry(data: Any, key: str, language: str, context: dict) -> bool:
    """True when the cached entry exists, records its provenance and passes the Diagnosis_Validator."""
    from src import diagnosis
    try:
        entry = data[key][language]
    except (KeyError, TypeError):
        return False
    if not isinstance(entry, dict) or db.entries_missing_provenance(entry):
        return False
    text = entry.get("text")
    return bool(isinstance(text, str) and text.strip() and diagnosis.validate_numbers(text, context))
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
            if not _is_valid_entry(data, project.project_id, language, context):
                missing.append(f"{project.project_id}/{language}")
    return missing
def generate_diagnoses(
    languages: Sequence[str] = LANGUAGES,
    *,
    force: bool = False,
    cache_dir: Path = CACHE_DIR,
    generate: Optional[Callable[[dict, str, str], Any]] = None,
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
    valid_before = {(k, lang) for k in contexts for lang in languages
                    if _is_valid_entry(data, k, lang, contexts[k])}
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
                 if not _is_valid_entry(data, p.project_id, lang, contexts[p.project_id])]
    if quota_hit:
        raise QuotaReached(
            f"Provider quota reached. {total - len(remaining)} of {total} diagnoses are saved; "
            f"{len(remaining)} remain ({', '.join(remaining)}). Wait for the quota to reset "
            "and run the same command again.")
    if failures:
        raise CacheError(f"No valid diagnosis for: {', '.join(failures)}. The finished entries "
                         "were saved; run the script again to resume.")
    return written
# Section generators are registered here. `photo_checks` is added in task 2.3 (on hold until the
# provider credentials exist) and `site_reports` in task 14.3.
SECTIONS: dict[str, Callable[..., Any]] = {"diagnoses": generate_diagnoses}
def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Generate the Output_Cache of the Demo_Portfolio.")
    parser.add_argument("--section", choices=sorted(SECTION_FILES), required=True)
    parser.add_argument("--languages", nargs="+", choices=LANGUAGES, default=list(LANGUAGES))
    parser.add_argument("--force", action="store_true",
                        help="regenerate entries that already exist in the cache file")
    parser.add_argument("--pause", type=float, default=PAUSE_SECONDS,
                        help=f"seconds between provider calls (minimum {MIN_PAUSE_SECONDS:g})")
    parser.add_argument("--status", action="store_true",
                        help="list the diagnoses still missing and exit (no network calls)")
    args = parser.parse_args(argv)
    if args.status:
        if args.section != "diagnoses":
            print("ERROR: --status only supports --section diagnoses.", file=sys.stderr)
            return 2
        try:
            missing = pending_diagnoses(tuple(args.languages))
        except CacheError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
        print(f"{len(missing)} diagnoses missing" + (f": {', '.join(missing)}" if missing else ""))
        return 0
    if args.pause < MIN_PAUSE_SECONDS:
        print(f"ERROR: --pause must be at least {MIN_PAUSE_SECONDS:g} seconds.", file=sys.stderr)
        return 2
    generator = SECTIONS.get(args.section)
    if generator is None:
        print(f"ERROR: the {args.section!r} section is not implemented yet.", file=sys.stderr)
        return 2
    try:
        path = generator(languages=tuple(args.languages), force=args.force, pause=args.pause)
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
