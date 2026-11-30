"""Task 10.1: deployment files and docs.
Requirements: 16.3, 16.6, 18.1, 18.3, 19.7, 19.11
"""
import ast
import re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
README = (ROOT / "README.md").read_text(encoding="utf-8")
def test_requirements_pull_the_cpu_only_torch_build_and_every_dependency():
    lines = [ln.strip() for ln in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()]
    assert "--extra-index-url https://download.pytorch.org/whl/cpu" in lines
    names = {re.split(r"[<>=!~ ]", ln)[0].lower() for ln in lines if ln and not ln.startswith(("#", "-"))}
    assert {"torch", "streamlit", "pandas", "numpy", "openpyxl", "plotly", "sentence-transformers",
            "boto3", "google-genai", "pytest", "hypothesis", "python-dotenv"} <= names
def test_env_example_has_only_placeholders_for_the_provider_settings():
    values = {}
    for line in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            key, _, value = line.partition("=")
            values[key.strip()] = value.strip()
    assert {"LLM_PROVIDER", "GEMINI_API_KEY", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY",
            "AWS_REGION"} <= set(values)
    assert all(values[k] == "" for k in ("GEMINI_API_KEY", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"))
def test_readme_documents_the_deployment_steps():
    for needle in ("app/Home.py", "streamlit run app/Home.py", "Streamlit Community Cloud", "Secrets",
                   "GEMINI_API_KEY", "bedrock:InvokeModel", "LLM_PROVIDER", "generate_output_cache.py",
                   "--status", "Memory strategy", "AGPL-3.0"):
        assert needle in README, needle
    assert "app/main.py" not in README                      # the old, wrong entry point
def _imports_outside_functions(tree: ast.Module) -> set[str]:
    """Top-level (module scope) imports, including those inside if/try blocks but not in functions."""
    found: set[str] = set()
    def visit(nodes):
        for node in nodes:
            if isinstance(node, ast.Import):
                found.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                found.add(node.module.split(".")[0])
            elif isinstance(node, (ast.If, ast.Try, ast.With)):
                visit(getattr(node, "body", []))
                visit(getattr(node, "orelse", []))
                visit(getattr(node, "finalbody", []))
                for handler in getattr(node, "handlers", []):
                    visit(handler.body)
    visit(tree.body)
    return found
def test_torch_and_sentence_transformers_are_imported_only_inside_functions():
    heavy = {"torch", "sentence_transformers"}
    for folder in ("src", "app"):
        for path in (ROOT / folder).rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8-sig"))
            assert not (_imports_outside_functions(tree) & heavy), str(path.relative_to(ROOT))
def test_the_live_matching_path_is_the_only_place_that_imports_the_model():
    users = []
    for folder in ("src", "app"):
        for path in (ROOT / folder).rglob("*.py"):
            code = path.read_text(encoding="utf-8-sig")
            tree = ast.parse(code)
            for node in ast.walk(tree):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    mod = node.module if isinstance(node, ast.ImportFrom) else node.names[0].name
                    if mod and mod.split(".")[0] in {"torch", "sentence_transformers"}:
                        users.append(path.name)
    assert set(users) == {"matching.py"}
