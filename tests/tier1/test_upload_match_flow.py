"""Upload flow end to end for a new project (P21): store WBS and CBS, run live matching with the
page's progress callback, and check the result. Also guards the t() argument collision."""
import ast
from pathlib import Path
import numpy as np
import pytest
from src import db, i18n, matching, upload

ROOT = Path(__file__).resolve().parents[2]
FIX = ROOT / "tests" / "fixtures"
pytestmark = pytest.mark.tier1


@pytest.fixture(autouse=True)
def clean_registry():
    for sid in list(db._registry):
        db.close_store(sid)
    yield
    for sid in list(db._registry):
        db.close_store(sid)


def _fake_model(monkeypatch):
    class M:
        def encode(self, texts, **kw):
            rng = np.random.default_rng(sum(map(len, texts)))
            return rng.normal(size=(len(texts), 8))
    monkeypatch.setattr(matching, "load_embedding_model", lambda: M())


def test_p21_upload_and_match_with_page_progress_callback(monkeypatch):
    _fake_model(monkeypatch)
    store = db.get_store("p21")[0]
    wbs = upload.ingest_wbs(store, str(FIX / "P21_wbs.csv"))
    assert wbs.ok, wbs.errors
    cbs = upload.ingest_cbs(store, str(FIX / "P21_cbs.csv"))
    assert cbs.ok, cbs.errors
    assert cbs.projects == ["P21"]
    lang = "en"
    texts = []
    # Same lambda body as app/pages/1_Project_Upload.py
    run = upload.match_projects(
        store, cbs.projects,
        lambda frac, key: texts.append(
            i18n.t("up.matching_key", lang, item=key) if key else i18n.t("up.matching_done", lang)))
    assert not run.pending
    assert sum(run.band_counts.values()) == 7          # leaf cost items of the fixture
    assert texts[0] == "Matching project P21..."
    assert texts[-1] == i18n.t("up.matching_done", lang)


@pytest.mark.parametrize("lang", ["en", "es"])
def test_matching_key_text_formats(lang):
    assert "P21" in i18n.t("up.matching_key", lang, item="P21")


def test_no_t_call_passes_key_keyword():
    """t(key, lang, **values) owns the name `key`; passing key= raises TypeError."""
    bad = []
    for path in list((ROOT / "app").rglob("*.py")) + list((ROOT / "src").rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "t"
                    and any(k.arg == "key" for k in node.keywords)):
                bad.append(f"{path.relative_to(ROOT)}:{node.lineno}")
    assert not bad, bad
