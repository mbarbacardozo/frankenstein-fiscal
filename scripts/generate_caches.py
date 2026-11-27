"""Embedding_Cache and match cache for the Demo_Portfolio.

Run:  python scripts/generate_caches.py

Reads data/synthetic/{wbs,cbs}.csv, embeds Work_Package names and Cost_Item
descriptions with the Embedding_Model (CPU), and writes to data/synthetic/cache/:
  embeddings.npz  texts (unicode array) and vectors (float32, L2-normalised),
                  one row per distinct text
  matches.json    {project_id: [{"cbs_row", "description", "work_package_code",
                  "score", "band"}, ...]}  one record per Cost_Item, in CBS
                  order within the project (cbs_row is 1-based, as in
                  ground_truth.csv). Top-1 cosine match inside the same project.
                  Band limits come from Threshold_Config (src/config.py).
                  "work_package_code" is null when the band is "unmatched".

This script is the only place besides the live path that loads the model.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src import config  # noqa: E402
from src.matching import band_for_score  # noqa: E402

SYNTH_DIR = ROOT / config.SYNTHETIC_DIR
CACHE_DIR = ROOT / config.CACHE_DIR


def _read_csv(name: str) -> list[dict]:
    path = SYNTH_DIR / name
    if not path.exists():
        print(f"ERROR: {path.relative_to(ROOT)} is missing. "
              "Run: python scripts/generate_synthetic.py", file=sys.stderr)
        sys.exit(1)
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def build_matches(wbs: list[dict], cbs: list[dict],
                  embed: Callable[[list[str]], "object"]):
    """Return (matches dict, texts list, vectors array). `embed` returns unit vectors."""
    import numpy as np

    texts = sorted({r["wbs_name"] for r in wbs} | {r["description"] for r in cbs})
    vectors = np.asarray(embed(texts), dtype=np.float32)
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    vectors = vectors / norms
    vec = {t: vectors[i] for i, t in enumerate(texts)}

    pkgs: dict[str, list[dict]] = {}
    for r in wbs:
        pkgs.setdefault(r["project_id"], []).append(r)

    matches: dict[str, list[dict]] = {}
    row_no: dict[str, int] = {}
    for r in cbs:
        pid = r["project_id"]
        row_no[pid] = row_no.get(pid, 0) + 1
        packages = pkgs.get(pid, [])
        if packages:
            sims = np.array([float(vec[r["description"]] @ vec[p["wbs_name"]]) for p in packages])
            j = int(np.argmax(sims))
            score = float(min(1.0, max(0.0, sims[j])))
            code = packages[j]["wbs_code"]
        else:
            score, code = 0.0, None
        band = band_for_score(score)
        matches.setdefault(pid, []).append({
            "cbs_row": row_no[pid],
            "description": r["description"],
            "work_package_code": code if band != "unmatched" else None,
            "score": round(score, 4),
            "band": band,
        })
    return matches, texts, vectors


def main() -> None:
    wbs, cbs = _read_csv("wbs.csv"), _read_csv("cbs.csv")
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(config.EMBEDDING_MODEL_NAME, device="cpu")

    def embed(texts: list[str]):
        return model.encode(texts, normalize_embeddings=True, show_progress_bar=False)

    matches, texts, vectors = build_matches(wbs, cbs, embed)

    import numpy as np

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(CACHE_DIR / "embeddings.npz", texts=np.array(texts), vectors=vectors)
    (CACHE_DIR / "matches.json").write_text(
        json.dumps(matches, ensure_ascii=False, indent=1), encoding="utf-8")

    total = sum(len(v) for v in matches.values())
    bands = {"high": 0, "review": 0, "unmatched": 0}
    for v in matches.values():
        for m in v:
            bands[m["band"]] += 1
    print(f"Wrote embeddings.npz ({len(texts)} texts) and matches.json "
          f"({total} Cost_Items, {len(matches)} projects) to {CACHE_DIR.relative_to(ROOT)}; bands {bands}")


if __name__ == "__main__":
    main()
