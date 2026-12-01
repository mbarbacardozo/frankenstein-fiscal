"""MODULE: vision_accuracy
PURPOSE: Compare the cached photo checks with the hand-labelled visible progress of the demo photos.
AUTHOR: Frankenstein Fiscal
VERSION: 1.0

Usage: python scripts/vision_accuracy.py
Reads data/synthetic/cache/photo_checks.json and data/photos/metadata.json and prints the figures quoted in the
README section "Vision accuracy". Nothing is written.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def compute() -> dict:
    meta = json.loads((ROOT / "data/photos/metadata.json").read_text(encoding="utf-8"))
    checks = json.loads((ROOT / "data/synthetic/cache/photo_checks.json").read_text(encoding="utf-8"))
    rows = []
    for item in meta:
        check = checks.get(item["project_id"], {}).get(item["wbs_code"])
        if check is None:
            continue
        rows.append({
            "project": item["project_id"], "package": item["wbs_code"],
            "labelled": float(item["visible_progress"]), "model": float(check["visible_progress"]),
            "reported": float(item["reported_progress"]), "flagged": bool(check["discrepancy_flagged"]),
        })
    errors = [r["model"] - r["labelled"] for r in rows]
    n = len(rows)
    return {
        "rows": rows, "n": n,
        "mae": sum(abs(e) for e in errors) / n if n else None,
        "bias": sum(errors) / n if n else None,
        "under": sum(e < 0 for e in errors), "over": sum(e > 0 for e in errors),
        "providers": sorted({c["model_id"] for p in checks.values() for c in p.values()}),
    }


if __name__ == "__main__":
    out = compute()
    for r in out["rows"]:
        print(r)
    print({k: v for k, v in out.items() if k != "rows"})
