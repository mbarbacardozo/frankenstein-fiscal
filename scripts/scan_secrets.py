"""MODULE: scan_secrets
PURPOSE: Warn when a changed file holds something shaped like an API key or secret. Used by the "secrets guard"
         Kiro hook. The same shapes as tests/tier1/test_repo_checks.py, plus a looser AWS secret check.
AUTHOR: Frankenstein Fiscal
VERSION: 1.0

Usage: python scripts/scan_secrets.py [file ...]
Without arguments it scans the files git reports as modified or new. .streamlit/secrets.toml and .env are skipped
on purpose: they are the places where secrets belong (and both are git-ignored).
Exit code 1 when something is found.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ALLOWED = {".streamlit/secrets.toml", ".env"}
# Patterns are built from pieces so this file does not match its own checks.
PATTERNS = {
    "Google API key": re.compile(r"AI" + r"za[0-9A-Za-z_\-]{35}"),
    "AWS access key id": re.compile(r"\b(?:AK" + r"IA|AS" + r"IA)[0-9A-Z]{16}\b"),
    "AWS secret key": re.compile(r"(?i)aws_" + r"secret(?:_access_key)?\s*[=:]\s*[\"']?(?!\.\.\.|your|xxx|changeme)[A-Za-z0-9/+=]{20,}"),
    "API key literal": re.compile(r"(?:GEMINI_API_KEY|LLM_API_KEY)\s*=\s*[\"']?[A-Za-z0-9_\-]{20,}"),
    "private key block": re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE" + r" KEY-----"),
    "provider secret token": re.compile(r"\bsk-[A-Za-z0-9]{32,}\b"),
}


def changed_files() -> list[str]:
    out = subprocess.run(["git", "ls-files", "--modified", "--others", "--exclude-standard"],
                         cwd=ROOT, capture_output=True, text=True).stdout
    return [line for line in out.splitlines() if line]


def scan(rel: str) -> list[str]:
    rel = Path(rel).as_posix()
    if rel in ALLOWED:
        return []
    path = ROOT / rel
    if not path.is_file():
        return []
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (UnicodeDecodeError, OSError):
        return []
    return [f"{rel}: possible {name}" for name, pattern in PATTERNS.items() if pattern.search(text)]


if __name__ == "__main__":
    files = sys.argv[1:] or changed_files()
    hits = [hit for f in files for hit in scan(f)]
    for hit in hits:
        print(f"WARNING {hit}. Move it to .streamlit/secrets.toml or .env and rotate the key if it was committed.")
    print(f"secrets scan: {len(files)} file(s) checked, {'no secrets found' if not hits else f'{len(hits)} warning(s)'}")
    sys.exit(1 if hits else 0)
