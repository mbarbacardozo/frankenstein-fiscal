"""Task 6.5: loading the demo never loads the Embedding_Model.

Requirements: 2.3, 17.10, 19.3
"""
import subprocess
import sys
from pathlib import Path

from src import db, demo, match_view, matching

ROOT = Path(__file__).resolve().parents[2]

_SCRIPT = """
import sys
from src import db, demo, match_view
store, _ = db.get_store("iso")
res = demo.load_demo_portfolio(store)
assert res.ok and res.projects_loaded == 10
for p in db.list_projects(store):
    assert not match_view.retry_matching(store, p.project_id).pending
assert "sentence_transformers" not in sys.modules, "sentence_transformers imported"
assert "torch" not in sys.modules, "torch imported"
print("OK")
"""


def test_demo_load_does_not_import_the_model_libraries():
    """Fresh interpreter, so other tests cannot hide an import."""
    r = subprocess.run([sys.executable, "-c", _SCRIPT], cwd=ROOT,
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-800:]
    assert r.stdout.strip().endswith("OK")


def test_model_loader_is_never_called_on_demo_load(monkeypatch):
    calls = []
    monkeypatch.setattr(matching, "load_embedding_model", lambda: calls.append(1))
    store, _ = db.get_store("nm")
    try:
        assert demo.load_demo_portfolio(store).ok
        for p in db.list_projects(store):
            match_view.retry_matching(store, p.project_id)
    finally:
        db.close_store("nm")
    assert calls == []
