"""MODULE: readme_facts
PURPOSE: Compute the facts of the README section "How it was built with Kiro" from the repository (requirements,
         properties, tasks, hooks, steering files and the number of tests) and write them between the
         <!-- KIRO:START --> and <!-- KIRO:END --> markers. No number in that block is typed by hand.
AUTHOR: Frankenstein Fiscal
VERSION: 1.0

Usage: python scripts/readme_facts.py            rewrite the README block
       python scripts/readme_facts.py --check    exit 1 when the README block is out of date
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[1]
START, END = "<!-- KIRO:START -->", "<!-- KIRO:END -->"
SPEC = Path(".kiro/specs/frankenstein-fiscal-platform")
# What each steering file enforces (text, not a count).
STEERING_ABOUT = {
    "domain-oilgas-evm.md": "EVM formulas, Alive/Zombie/Flatline thresholds, matching bands and report rules; "
                            "the LLM never computes a number",
    "product.md": "scope, the cut rule and the non-negotiables: synthetic data only, every screen works end to end",
    "structure.md": "logic in `src/`, UI only in `app/`, English by default, colors only in `app/theme.py`",
    "tech.md": "stack, the 1 GB memory limit, one in-memory database per session, the LLM provider and conventions",
}
CHECKBOX = re.compile(r"^\s*- \[( |x)\]\*? ", re.MULTILINE)


def count_tests(root: Path = ROOT) -> Optional[int]:
    """Number of tests pytest collects in `tests/` (None when pytest cannot be run)."""
    done = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", "tests"],
                          cwd=root, capture_output=True, text=True)
    found = re.search(r"(\d+) tests? collected", done.stdout)
    return int(found.group(1)) if found else None


def facts(root: Path = ROOT, tests: Optional[int] = None) -> dict:
    """The numbers and names of the block, read from `root`."""
    spec = root / SPEC
    requirements = (spec / "requirements.md").read_text(encoding="utf-8")
    design = (spec / "design.md").read_text(encoding="utf-8")
    tasks = (spec / "tasks.md").read_text(encoding="utf-8")
    boxes = CHECKBOX.findall(tasks)
    hooks = []
    for path in sorted((root / ".kiro" / "hooks").glob("*.kiro.hook")):
        data = json.loads(path.read_text(encoding="utf-8"))
        hooks.append({"name": data.get("name", path.stem), "description": data.get("description", "")})
    steering = []
    for path in sorted((root / ".kiro" / "steering").glob("*.md")):
        first = next((line for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("# ")), path.stem)
        steering.append({"file": path.name, "title": STEERING_ABOUT.get(path.name, first.lstrip("# ").strip())})
    return {
        "requirements": len(re.findall(r"^### Requirement \d+", requirements, re.MULTILINE)),
        "properties": len(re.findall(r"^### Property \d+", design, re.MULTILINE)),
        "tasks_done": boxes.count("x"), "tasks_total": len(boxes),
        "hooks": hooks, "steering": steering,
        "tests": count_tests(root) if tests is None else tests,
    }


def render_block(f: dict) -> str:
    lines = [START,
             f"- **Spec** (`{SPEC.as_posix()}/`): {f['requirements']} requirements in `requirements.md`, "
             f"{f['properties']} correctness properties in `design.md`, and {f['tasks_done']} of {f['tasks_total']} "
             f"tasks done in `tasks.md`.",
             f"- **Hooks** ({len(f['hooks'])}, in `.kiro/hooks/`):"]
    lines += [f"  - **{h['name']}**: {h['description']}" for h in f["hooks"]]
    lines.append(f"- **Steering** ({len(f['steering'])} files, in `.kiro/steering/`):")
    lines += [f"  - `{s['file']}`: {s['title']}" for s in f["steering"]]
    tests = "unknown" if f["tests"] is None else str(f["tests"])
    lines += [f"- **Tests**: {tests} collected by pytest. Run them with `python -m pytest -q` (no network and no "
              f"credentials needed).", END]
    return "\n".join(lines)


def write_readme(readme: Path, f: dict) -> None:
    text = readme.read_text(encoding="utf-8")
    if START not in text or END not in text:
        raise SystemExit("README has no KIRO block: add the markers under 'How it was built with Kiro'.")
    head, rest = text.split(START, 1)
    tail = rest.split(END, 1)[1]
    readme.write_text(head + render_block(f) + tail, encoding="utf-8", newline="\n")


def current_block(readme: Path) -> str:
    text = readme.read_text(encoding="utf-8")
    return text[text.index(START):text.index(END) + len(END)]


if __name__ == "__main__":
    readme = ROOT / "README.md"
    computed = facts()
    if "--check" in sys.argv:
        ok = current_block(readme) == render_block(computed)
        print("README block is up to date" if ok else "README block is out of date: run python scripts/readme_facts.py")
        sys.exit(0 if ok else 1)
    write_readme(readme, computed)
    print("README KIRO block rewritten")
