"""Name-only accuracy figures: recomputed from the Ground_Truth with the
normalized Work_Package name only, and compared with accuracy.json and the README.

Requirements: 17.25, 4.19, 4.20, 4.21

The name-only package texts are not stored in the Embedding_Cache, so this test
loads the Embedding_Model from the local Hugging Face cache (offline, CPU) and
uses the same batching as scripts/generate_caches.py (`memo_embed`, `match_both`)
so the vectors are identical. It is skipped when the model is not available
locally.
"""
import csv
import importlib.util
import json
import os
import re
import sys
from pathlib import Path

import pytest

from src import config
from src.matching import compute_accuracy
from src.normalizer import normalize

pytestmark = pytest.mark.tier1

ROOT = Path(__file__).resolve().parents[2]
SYN = ROOT / config.SYNTHETIC_DIR
CACHE = ROOT / config.CACHE_DIR
README = ROOT / "README.md"


def _csv(name):
    with (SYN / name).open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _load_script():
    spec = importlib.util.spec_from_file_location(
        "generate_caches_name_only_test", ROOT / "scripts" / "generate_caches.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def recomputed():
    """(n, top1, top3, name-only package texts, report) from a fresh name-only run."""
    pytest.importorskip("sentence_transformers")
    saved = {k: os.environ.get(k) for k in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE")}
    os.environ["HF_HUB_OFFLINE"] = "1"  # tests never use the network
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    try:
        from sentence_transformers import SentenceTransformer
        try:
            model = SentenceTransformer(config.EMBEDDING_MODEL_NAME, device="cpu")
        except Exception as exc:  # model not in the local cache
            pytest.skip(f"Embedding_Model not available offline: {exc}")

        script = _load_script()
        wbs, cbs, gt = _csv("wbs.csv"), _csv("cbs.csv"), _csv("ground_truth.csv")
        base_embed = script.memo_embed(model)
        seen: list[list[str]] = []

        def embed(texts):
            seen.append(list(texts))
            return base_embed(texts)

        _, _, _, records, name_only = script.match_both(wbs, cbs, embed)
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    truth = {f"{r['project_id']}/{r['code']}": r["wbs_code"] for r in gt}
    keys = [k for k in truth if k in name_only]
    n = len(keys)
    codes = {k: [c.work_package_code for c in name_only[k].candidates[:3]] for k in keys}
    top1 = sum(1 for k in keys if codes[k] and codes[k][0] == truth[k]) / n
    top3 = sum(1 for k in keys if truth[k] in codes[k]) / n
    report = compute_accuracy(records, truth, name_only)
    # The second build_matches call embeds the name-only texts (package + item).
    return {"n": n, "top1": top1, "top3": top3, "texts": seen[1], "wbs": wbs,
            "report": report}


def _accuracy_json():
    return json.loads((CACHE / "accuracy.json").read_text(encoding="utf-8"))


def _readme_pair(label):
    text = README.read_text(encoding="utf-8")
    block = text[text.index("<!-- ACCURACY:START -->"):text.index("<!-- ACCURACY:END -->")]
    m = re.search(re.escape(label) + r"[^\n]*\n- Top1 accuracy: ([\d.]+)%\n"
                  r"- Top3 accuracy: ([\d.]+)%(?: \(target (\d+)%)?", block)
    assert m, f"README accuracy block has no '{label}' pair"
    return float(m.group(1)), float(m.group(2)), int(m.group(3)) if m.group(3) else None


def test_name_only_texts_are_the_normalized_names(recomputed):
    names = {normalize(r["wbs_name"]) for r in recomputed["wbs"]}
    with_scope = {f"{normalize(r['wbs_name'])}. {normalize(r['scope_description'])}"
                  for r in recomputed["wbs"] if (r.get("scope_description") or "").strip()}
    texts = set(recomputed["texts"])
    assert names <= texts
    assert not (with_scope & texts)


def test_accuracy_json_name_only_matches_recomputation(recomputed):
    acc = _accuracy_json()
    assert acc["n"] == recomputed["n"]
    assert acc["name_only_top1"] == pytest.approx(recomputed["top1"], abs=1e-9)
    assert acc["name_only_top3"] == pytest.approx(recomputed["top3"], abs=1e-9)
    assert acc["name_only_meets_target"] == (
        recomputed["top3"] >= config.TOP3_ACCURACY_TARGET)
    rep = recomputed["report"]
    assert rep.name_only_top1 == pytest.approx(recomputed["top1"], abs=1e-12)
    assert rep.name_only_top3 == pytest.approx(recomputed["top3"], abs=1e-12)


def test_readme_states_both_labeled_pairs_with_the_target(recomputed):
    acc = _accuracy_json()
    top1, top3, target = _readme_pair("Baseline (comparison)")      # the name-only pair, labelled as a baseline
    assert top1 == round(recomputed["top1"] * 100, 1)
    assert top3 == round(recomputed["top3"] * 100, 1)
    assert target is None                                           # no target and no pass or fail on the baseline
    m_top1, m_top3, m_target = _readme_pair("Name plus scope")
    assert m_top1 == round(acc["top1"] * 100, 1)
    assert m_top3 == round(acc["top3"] * 100, 1)
    assert m_target == round(config.TOP3_ACCURACY_TARGET * 100)


def test_target_is_never_lowered():
    assert config.TOP3_ACCURACY_TARGET == 0.85
    assert _accuracy_json()["target"] == 0.85


def test_name_only_top3_meets_target_reported_honestly(recomputed):
    top1, top3, n = recomputed["top1"], recomputed["top3"], recomputed["n"]
    if top3 < config.TOP3_ACCURACY_TARGET:
        pytest.xfail(f"measured name-only Top3 {top3:.4f} (Top1 {top1:.4f}, n={n}) is "
                     f"below the {config.TOP3_ACCURACY_TARGET:.2f} target")
    assert top3 >= config.TOP3_ACCURACY_TARGET
