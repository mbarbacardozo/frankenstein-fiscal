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
PAUSE_SECONDS = 7.0       # keeps a free-tier provider under its requests-per-minute limit
ATTEMPTS = 3              # attempts per diagnosis (each one already retries once on invalid numbers)
MAX_CONSECUTIVE_FAILURES = 2   # entries in a row without a valid text: stop calling the provider
# Notices that mean every further call would fail too: stop instead of retrying.
_FATAL_NOTICES = {"no_credentials", "auth", "config"}
def _existing(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}
def _default_generate(context: dict, language: str, project_key: str):
    from src import diagnosis, llm
    llm.reset_rate_limit()    # the per-session limit protects visitors, not this offline script
    return diagnosis.generate_diagnosis(context, language, project_key=project_key, demo_mode=False)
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
    Each text passed the Diagnosis_Validator against its computed context; a template
    fallback is never cached. Entries already in diagnoses.json are kept unless
    `force`, so an interrupted run can be resumed: finished entries are saved and
    a CacheError lists the ones that failed.
    """
    from src import demo, diagnosis
    generate = generate or _default_generate
    store = db.get_store("output-cache-generator")[0]
    loaded = demo.load_demo_portfolio(store)
    if not loaded.ok:
        raise CacheError(loaded.error)
    path = cache_dir / SECTION_FILES["diagnoses"]
    # With `force` every entry is regenerated, but an old entry is only replaced by a new
    # valid one: a failed call never removes what the file already had.
    data: dict[str, Any] = _existing(path)
    failures: list[str] = []
    first_call = True
    consecutive_failures = 0
    for project in db.list_projects(store):
        if not project.is_demo:
            continue
        key = project.project_id
        context = diagnosis.context_for_project(store, project)
        for language in languages:
            have = (key in data and language in data[key]
                    and not db.entries_missing_provenance(data[key][language]))
            if have and not force:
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
                    out(f"{key} {language}: ok ({result.provider} / {result.model_id})")
                    done = True
                    break
                if result.notice in _FATAL_NOTICES:
                    raise CacheError(f"{result.notice}: {result.message}")
                out(f"{key} {language}: attempt {attempt} gave {result.notice or result.source}")
            if done:
                consecutive_failures = 0
            else:
                consecutive_failures += 1
                if not have:
                    failures.append(f"{key}/{language}")
                if consecutive_failures == MAX_CONSECUTIVE_FAILURES:
                    out("Provider keeps failing (quota or outage). Skipping the remaining calls.")
    written = write_section("diagnoses", data, cache_dir)   # progress is kept even on failure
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
    args = parser.parse_args(argv)
    generator = SECTIONS.get(args.section)
    if generator is None:
        print(f"ERROR: the {args.section!r} section is not implemented yet.", file=sys.stderr)
        return 2
    try:
        path = generator(languages=tuple(args.languages), force=args.force)
    except CacheError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"Wrote {path.relative_to(ROOT)}")
    return 0
if __name__ == "__main__":
    sys.exit(main())
