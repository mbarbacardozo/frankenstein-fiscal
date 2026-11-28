"""Embedding_Cache, match cache and accuracy figures for the Demo_Portfolio.

Run:  python scripts/generate_caches.py

Reads data/synthetic/{wbs,cbs,ground_truth}.csv, embeds Work_Packages and
Cost_Items with the Embedding_Model (CPU) and writes to data/synthetic/cache/:
  embeddings.npz  texts (unicode array) and vectors (float32, L2-normalised),
                  one row per distinct embedding text
  matches.json    {project_id: [{"code", "description", "work_package_code",
                  "score", "band", "candidates": [{"work_package_code",
                  "score"}, ... up to 3]}, ...]}, one record per Cost_Item
                  (Chapter_Rows skipped), in BOQ order. "code" is the BOQ code.
                  "work_package_code" is null when the band is "unmatched".
  accuracy.json   n, top1, top3, target, meets_target (compute_accuracy)

Embedding texts come only from package_embedding_text and item_embedding_text
in src/matching.py, the same functions the live Matcher uses. The README block
between the ACCURACY markers is rewritten with the measured figures.
"""
from __future__ import annotations

import csv
import json
import sys
from datetime import date
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src import config  # noqa: E402
from src.matching import (  # noqa: E402
    AccuracyReport, band_for_score, compute_accuracy, item_embedding_text,
    package_embedding_text, top_candidates,
)
from src.models import MatchRecord  # noqa: E402

SYNTH_DIR = ROOT / config.SYNTHETIC_DIR
CACHE_DIR = ROOT / config.CACHE_DIR
README = ROOT / "README.md"
START, END = "<!-- ACCURACY:START -->", "<!-- ACCURACY:END -->"


def _read_csv(name: str) -> list[dict]:
    path = SYNTH_DIR / name
    if not path.exists():
        print(f"ERROR: {path.relative_to(ROOT)} is missing. "
              "Run: python scripts/generate_synthetic.py", file=sys.stderr)
        sys.exit(1)
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _is_item(row: dict) -> bool:
    """Cost_Items carry a unit; Chapter_Rows do not."""
    return bool((row.get("unit") or "").strip())


def build_matches(wbs: list[dict], cbs: list[dict],
                  embed: Callable[[list[str]], "object"]):
    """Return (matches dict, texts list, vectors array, records by key).

    `embed` maps texts to vectors. Records are keyed "project_id/code".
    """
    import numpy as np

    items = [r for r in cbs if _is_item(r)]
    pkg_text = {(r["project_id"], r["wbs_code"]):
                package_embedding_text(r["wbs_name"], r.get("scope_description"))
                for r in wbs}
    item_text = {(r["project_id"], r["code"]): item_embedding_text(r["description"])
                 for r in items}
    texts = sorted(set(pkg_text.values()) | set(item_text.values()))
    vectors = np.asarray(embed(texts), dtype=np.float32)
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    vectors = vectors / norms
    vec = {t: vectors[i] for i, t in enumerate(texts)}

    pkgs: dict[str, list[dict]] = {}
    for r in wbs:
        pkgs.setdefault(r["project_id"], []).append(r)

    matches: dict[str, list[dict]] = {}
    records: dict[str, MatchRecord] = {}
    for n, r in enumerate(items):
        pid = r["project_id"]
        packages = pkgs.get(pid, [])
        iv = vec[item_text[(pid, r["code"])]]
        scores = [float(iv @ vec[pkg_text[(pid, p["wbs_code"])]]) for p in packages]
        cands = top_candidates(scores, [p["wbs_code"] for p in packages], 3)
        score = cands[0].score if cands else 0.0
        code = cands[0].work_package_code if cands else None
        band = band_for_score(score)
        top_code = code if band != "unmatched" else None
        records[f"{pid}/{r['code']}"] = MatchRecord(
            n, top_code, score, band, False, cands)
        matches.setdefault(pid, []).append({
            "code": r["code"],
            "description": r["description"],
            "work_package_code": top_code,
            "score": round(score, 4),
            "band": band,
            "candidates": [{"work_package_code": c.work_package_code,
                            "score": round(c.score, 4)} for c in cands],
        })
    return matches, texts, vectors, records


def accuracy_for(records: dict[str, MatchRecord], gt_rows: list[dict]) -> AccuracyReport:
    """Accuracy over top-3 candidates (not the band-masked top-1)."""
    truth = {f"{r['project_id']}/{r['code']}": r["wbs_code"] for r in gt_rows}
    return compute_accuracy(records, truth)


def readme_block(rep: AccuracyReport, today: str) -> str:
    status = "met" if rep.meets_target else "NOT met"
    return (f"{START}\n"
            f"- Top1 accuracy: {rep.top1 * 100:.1f}% ({rep.n} Cost_Items)\n"
            f"- Top3 accuracy: {rep.top3 * 100:.1f}% (target {rep.target * 100:.0f}%, {status})\n"
            f"- Last cache run: {today}\n"
            f"{END}")


def write_readme(rep: AccuracyReport, today: str) -> None:
    text = README.read_text(encoding="utf-8") if README.exists() else ""
    block = readme_block(rep, today)
    if START in text and END in text and text.index(START) < text.index(END):
        head, rest = text.split(START, 1)
        tail = rest.split(END, 1)[1]
        text = head + block + tail
    else:
        text = text.rstrip("\n") + "\n\n## Matcher accuracy\n\n" + block + "\n"
    README.write_text(text, encoding="utf-8", newline="\n")


def main() -> None:
    wbs, cbs, gt = _read_csv("wbs.csv"), _read_csv("cbs.csv"), _read_csv("ground_truth.csv")
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(config.EMBEDDING_MODEL_NAME, device="cpu")

    def embed(texts: list[str]):
        return model.encode(texts, normalize_embeddings=True, show_progress_bar=False)

    matches, texts, vectors, records = build_matches(wbs, cbs, embed)
    rep = accuracy_for(records, gt)

    import numpy as np

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(CACHE_DIR / "embeddings.npz", texts=np.array(texts), vectors=vectors)
    (CACHE_DIR / "matches.json").write_text(
        json.dumps(matches, ensure_ascii=False, indent=1), encoding="utf-8")
    (CACHE_DIR / "accuracy.json").write_text(json.dumps({
        "n": rep.n, "top1": rep.top1, "top3": rep.top3,
        "target": rep.target, "meets_target": rep.meets_target}, indent=1), encoding="utf-8")
    write_readme(rep, date.today().isoformat())

    total = sum(len(v) for v in matches.values())
    bands = {"high": 0, "review": 0, "unmatched": 0}
    for v in matches.values():
        for m in v:
            bands[m["band"]] += 1
    print(f"Wrote embeddings.npz ({len(texts)} texts), matches.json ({total} Cost_Items, "
          f"{len(matches)} projects) and accuracy.json to {CACHE_DIR.relative_to(ROOT)}; bands {bands}")
    print(f"Top1 {rep.top1:.4f}  Top3 {rep.top3:.4f}  target {rep.target:.2f}  (n={rep.n})")
    if not rep.meets_target:
        print(f"Top3 is below target by {(rep.target - rep.top3) * 100:.1f} points "
              f"(measured {rep.top3 * 100:.1f}% vs {rep.target * 100:.0f}%). Improve the "
              "generator Scope_Descriptions and the abbreviation list, then rerun.")


if __name__ == "__main__":
    main()
