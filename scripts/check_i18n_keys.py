"""MODULE: check_i18n_keys
PURPOSE: Report i18n keys used in app/ (and src/ outside i18n.py) that are missing from src/i18n.py, or that lack
         English or Spanish text. Catches raw keys such as "help.ev" showing up in the UI.
AUTHOR: Frankenstein Fiscal
VERSION: 1.0

Usage: python scripts/check_i18n_keys.py        (exit code 1 when a problem is found)
Only literal first arguments of t("...") calls are checked; calls with a computed key are counted as "dynamic".
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _is_t(func: ast.expr) -> bool:
    return (isinstance(func, ast.Name) and func.id == "t") or (isinstance(func, ast.Attribute) and func.attr == "t")


def _is_metric_help(func: ast.expr) -> bool:
    return (isinstance(func, ast.Name) and func.id == "metric_help") or (
        isinstance(func, ast.Attribute) and func.attr == "metric_help")


def used_keys() -> tuple[dict[str, list[str]], list[str]]:
    literal: dict[str, list[str]] = {}
    dynamic: list[str] = []
    files = [*sorted((ROOT / "app").rglob("*.py")),
             *(p for p in sorted((ROOT / "src").rglob("*.py")) if p.name != "i18n.py")]
    for path in files:
        rel = path.relative_to(ROOT).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=rel)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and _is_t(node.func) and node.args:
                arg = node.args[0]
                where = f"{rel}:{node.lineno}"
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    literal.setdefault(arg.value, []).append(where)
                else:
                    dynamic.append(where)
            elif isinstance(node, ast.Call) and _is_metric_help(node.func) and node.args:
                arg = node.args[0]            # metric_help("ev") reads the key "help.ev"
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    literal.setdefault(f"help.{arg.value}", []).append(f"{rel}:{node.lineno}")
    return literal, dynamic


def problems() -> list[str]:
    from src.i18n import LANGS, STRINGS
    literal, _ = used_keys()
    found = []
    for key, places in sorted(literal.items()):
        entry = STRINGS.get(key)
        if entry is None:
            found.append(f"MISSING key '{key}' (used at {', '.join(places[:3])})")
            continue
        for lang in LANGS:
            if not str(entry.get(lang, "")).strip():
                found.append(f"MISSING {lang.upper()} text for '{key}' (used at {', '.join(places[:3])})")
    from src.glossary import GLOSSARY_TERMS          # the glossary builds "gl.<term>" and "help.<term>" keys
    for term in GLOSSARY_TERMS:
        for key in (f"gl.{term}", f"help.{term}"):
            if key not in STRINGS:
                found.append(f"MISSING key '{key}' (glossary term '{term}' in src/glossary.py)")
    for key, entry in sorted(STRINGS.items()):
        for lang in LANGS:
            if not str(entry.get(lang, "")).strip():
                found.append(f"EMPTY {lang.upper()} text for '{key}' in src/i18n.py")
    return found


if __name__ == "__main__":
    found = problems()
    literal, dynamic = used_keys()
    print(f"i18n check: {len(literal)} literal keys, {len(dynamic)} dynamic calls not checked")
    for line in found:
        print(line)
    print("i18n check: OK" if not found else f"i18n check: {len(found)} problem(s)")
    sys.exit(1 if found else 0)
