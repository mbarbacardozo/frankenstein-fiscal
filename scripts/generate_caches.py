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
  accuracy.json   n, top1, top3, target, meets_target (name plus scope) and
                  name_only_top1, name_only_top3, name_only_meets_target
                  (package text = normalized name only), from compute_accuracy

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
                  embed: Callable[[list[str]], "object"], name_only: bool = False):
    """Return (matches dict, texts list, vectors array, records by key).

    `embed` maps texts to vectors. Records are keyed "project_id/code".
    With `name_only` the package text is `package_embedding_text(name, None)`
    (Scope_Description ignored), used only for the name-only accuracy figures.
    """
    import numpy as np

    items = [r for r in cbs if _is_item(r)]
    pkg_text = {(r["project_id"], r["wbs_code"]):
                package_embedding_text(r["wbs_name"],
                                       None if name_only else r.get("scope_description"))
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


def memo_embed(model) -> Callable[[list[str]], "object"]:
    """Embed function that encodes each distinct text once, in first-seen batches.

    Shared by main() and the name-only accuracy test, so both encode the same
    batches and get the same vectors.
    """
    import numpy as np

    memo: dict[str, "np.ndarray"] = {}

    def embed(texts: list[str]):
        todo = [t for t in texts if t not in memo]
        if todo:
            vecs = model.encode(todo, normalize_embeddings=True, show_progress_bar=False)
            memo.update(zip(todo, vecs))
        return np.asarray([memo[t] for t in texts])

    return embed


def match_both(wbs: list[dict], cbs: list[dict], embed: Callable[[list[str]], "object"]):
    """Name plus scope pass, then name-only pass, with the same embed function.

    Returns (matches, texts, vectors, records, name_only_records).
    """
    matches, texts, vectors, records = build_matches(wbs, cbs, embed)
    _, _, _, name_only_records = build_matches(wbs, cbs, embed, name_only=True)
    return matches, texts, vectors, records, name_only_records


def accuracy_for(records: dict[str, MatchRecord], gt_rows: list[dict],
                 name_only_records: dict[str, MatchRecord]) -> AccuracyReport:
    """Accuracy over top-3 candidates (not the band-masked top-1), both text compositions."""
    truth = {f"{r['project_id']}/{r['code']}": r["wbs_code"] for r in gt_rows}
    return compute_accuracy(records, truth, name_only_records)


def accuracy_json(rep: AccuracyReport) -> dict:
    """accuracy.json content: the original keys unchanged, plus the name-only figures."""
    return {"n": rep.n, "top1": rep.top1, "top3": rep.top3,
            "target": rep.target, "meets_target": rep.meets_target,
            "name_only_top1": rep.name_only_top1, "name_only_top3": rep.name_only_top3,
            "name_only_meets_target": rep.name_only_meets_target}


def readme_block(rep: AccuracyReport, today: str) -> str:
    def status(ok: bool) -> str:
        return "met" if ok else "NOT met"

    target = f"target {rep.target * 100:.0f}%"
    return (f"{START}\n"
            f"Name plus scope (Work_Package name and Scope_Description), {rep.n} Cost_Items:\n"
            f"- Top1 accuracy: {rep.top1 * 100:.1f}%\n"
            f"- Top3 accuracy: {rep.top3 * 100:.1f}% ({target}, {status(rep.meets_target)})\n"
            f"\n"
            f"Baseline (comparison): name only (Work_Package name, Scope_Description ignored), "
            f"{rep.n} Cost_Items:\n"
            f"- Top1 accuracy: {rep.name_only_top1 * 100:.1f}%\n"
            f"- Top3 accuracy: {rep.name_only_top3 * 100:.1f}%\n"
            f"\n"
            f"Last cache run: {today}\n"
            f"{END}")


def shortfall_lines(rep: AccuracyReport) -> list[str]:
    """Shortfall messages for each pair below the Top3 target (target never lowered)."""
    lines = []
    if not rep.meets_target:
        lines.append(
            f"Top3 (name plus scope) is below target by {(rep.target - rep.top3) * 100:.1f} points "
            f"(measured {rep.top3 * 100:.1f}% vs {rep.target * 100:.0f}%). Improve the "
            "generator Scope_Descriptions and the abbreviation list, then rerun.")
    if not rep.name_only_meets_target:
        lines.append(
            f"Top3 (name only) is below target by {(rep.target - rep.name_only_top3) * 100:.1f} "
            f"points (measured {rep.name_only_top3 * 100:.1f}% vs {rep.target * 100:.0f}%). "
            "Measured figure kept; names, scopes and abbreviations are not edited to raise it.")
    return lines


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


VALUE_START, VALUE_END = "<!-- VALUE:START -->", "<!-- VALUE:END -->"


def value_block(rep: AccuracyReport) -> str:
    """README "Value and market" block: the two matching methods side by side (a comparison, Req 40.2)."""
    gain = (rep.top3 - rep.name_only_top3) * 100
    return (f"{VALUE_START}\n"
            f"| Matching method | Top-3 accuracy |\n"
            f"| --- | --- |\n"
            f"| Name plus scope description | {rep.top3 * 100:.1f}% |\n"
            f"| Name only (baseline) | {rep.name_only_top3 * 100:.1f}% |\n"
            f"| Difference | {gain:+.1f} points |\n"
            f"\n"
            f"Top-3 accuracy is the share of cost items whose correct work package is among the three suggestions. "
            f"Adding the scope description of each work package moves it from {rep.name_only_top3 * 100:.1f}% to "
            f"{rep.top3 * 100:.1f}%, a gain of {gain:.1f} points, measured on {rep.n} synthetic cost items against a "
            f"known ground truth.\n"
            f"{VALUE_END}")


def write_value(rep: AccuracyReport, path: Path = None) -> None:
    """Rewrite the block between the VALUE markers; the rest of the README is left as it is."""
    path = path or README
    text = path.read_text(encoding="utf-8")
    if VALUE_START not in text or VALUE_END not in text:
        raise SystemExit("README has no VALUE block: add the markers under 'Value and market'.")
    head, rest = text.split(VALUE_START, 1)
    tail = rest.split(VALUE_END, 1)[1]
    path.write_text(head + value_block(rep) + tail, encoding="utf-8", newline="\n")


def readme_only() -> None:
    """Rewrite both README blocks from accuracy.json, without loading the Embedding_Model."""
    rep = AccuracyReport(**json.loads((CACHE_DIR / "accuracy.json").read_text(encoding="utf-8")))
    text = README.read_text(encoding="utf-8")
    today = text.split("Last cache run: ", 1)[1][:10] if "Last cache run: " in text else date.today().isoformat()
    write_readme(rep, today)
    write_value(rep)


def main() -> None:
    if "--readme-only" in sys.argv:
        readme_only()
        return
    wbs, cbs, gt = _read_csv("wbs.csv"), _read_csv("cbs.csv"), _read_csv("ground_truth.csv")
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(config.EMBEDDING_MODEL_NAME, device="cpu")

    import numpy as np

    matches, texts, vectors, records, name_only_records = match_both(
        wbs, cbs, memo_embed(model))
    rep = accuracy_for(records, gt, name_only_records)

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(CACHE_DIR / "embeddings.npz", texts=np.array(texts), vectors=vectors)
    (CACHE_DIR / "matches.json").write_text(
        json.dumps(matches, ensure_ascii=False, indent=1), encoding="utf-8")
    (CACHE_DIR / "accuracy.json").write_text(
        json.dumps(accuracy_json(rep), indent=1), encoding="utf-8")
    write_readme(rep, date.today().isoformat())

    total = sum(len(v) for v in matches.values())
    bands = {"high": 0, "review": 0, "unmatched": 0}
    for v in matches.values():
        for m in v:
            bands[m["band"]] += 1
    print(f"Wrote embeddings.npz ({len(texts)} texts), matches.json ({total} Cost_Items, "
          f"{len(matches)} projects) and accuracy.json to {CACHE_DIR.relative_to(ROOT)}; bands {bands}")
    print(f"Name plus scope: Top1 {rep.top1:.4f}  Top3 {rep.top3:.4f}  "
          f"target {rep.target:.2f}  (n={rep.n})")
    print(f"Name only:       Top1 {rep.name_only_top1:.4f}  Top3 {rep.name_only_top3:.4f}  "
          f"target {rep.target:.2f}  (n={rep.n})")
    for line in shortfall_lines(rep):
        print(line)


if __name__ == "__main__":
    main()
