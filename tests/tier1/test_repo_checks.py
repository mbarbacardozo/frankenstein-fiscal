"""Task 10.2: repository checks (secrets, ignored files, local paths, offline test run).
Requirements: 14.6, 16.2, 16.3, 16.7, 17.9, 19.7
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
import pytest
ROOT = Path(__file__).resolve().parents[2]
NESTED = "FF_NESTED_OFFLINE_RUN"
SELF = Path(__file__).resolve().relative_to(ROOT).as_posix()
def _git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
needs_git = pytest.mark.skipif(
    shutil.which("git") is None or not (ROOT / ".git").exists(), reason="not a git checkout")
def _candidate_files() -> list[Path]:
    """Files git tracks plus new files that are not ignored (what a commit would contain)."""
    out = _git("ls-files", "--cached", "--others", "--exclude-standard").stdout.splitlines()
    return [ROOT / f for f in out if f and (ROOT / f).is_file()]
def _text(path: Path):
    try:
        return path.read_text(encoding="utf-8-sig")
    except (UnicodeDecodeError, OSError):
        return None                                  # binary file
# --- credential patterns -----------------------------------------------------------------------
# Built from pieces so this file never matches its own patterns.
CREDENTIAL_PATTERNS = {
    "AWS access key id": re.compile(r"\b(?:AK" + r"IA|AS" + r"IA)[0-9A-Z]{16}\b"),
    "Google API key": re.compile(r"AI" + r"za[0-9A-Za-z_\-]{35}"),
    "private key block": re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE" + r" KEY-----"),
    "AWS secret key": re.compile(r"(?i)aws_secret_access_key\s*[=:]\s*[\"']?[A-Za-z0-9/+=]{40}\b"),
    "API key literal": re.compile(r"(?:GEMINI_API_KEY|LLM_API_KEY)\s*=\s*[\"']?[A-Za-z0-9_\-]{20,}"),
    "provider secret token": re.compile(r"\bsk-[A-Za-z0-9]{32,}\b"),
}
def find_credentials(text: str) -> list[str]:
    return [name for name, pattern in CREDENTIAL_PATTERNS.items() if pattern.search(text)]
def test_the_scanner_detects_each_credential_shape():
    samples = {
        "AWS access key id": "id = " + "AK" + "IA" + "ABCDEFGHIJKLMNOP",
        "Google API key": "key = " + "AI" + "za" + "A" * 35,
        "private key block": "-----BEGIN RSA PRIVATE" + " KEY-----",
        "AWS secret key": 'aws_secret_access_key = "' + "a" * 40 + '"',
        "API key literal": "GEMINI_API_KEY = " + "x" * 24,
        "provider secret token": "sk-" + "a" * 40,
    }
    for name, sample in samples.items():
        assert name in find_credentials(sample), name
    for harmless in ("GEMINI_API_KEY=", 'GEMINI_API_KEY = "..."', "AKIAFAKE", "gem-key-123",
                     "AWS_SECRET_ACCESS_KEY="):
        assert find_credentials(harmless) == [], harmless
@needs_git
def test_no_credential_patterns_in_tracked_source():
    hits = []
    for path in _candidate_files():
        rel = path.relative_to(ROOT).as_posix()
        text = _text(path)
        if text is None or rel == SELF:
            continue
        hits += [f"{rel}: {name}" for name in find_credentials(text)]
    assert not hits, "possible credentials committed: " + "; ".join(hits)
# --- ignored files --------------------------------------------------------------------------------
@needs_git
@pytest.mark.parametrize("path", ["data/app.db", ".env", ".streamlit/secrets.toml"])
def test_secret_and_database_files_are_git_ignored_and_untracked(path):
    assert _git("check-ignore", "-q", path).returncode == 0, f"{path} is not git-ignored"
    assert _git("ls-files", "--error-unmatch", path).returncode != 0, f"{path} is tracked"
def test_env_example_and_requirements_exist():
    assert (ROOT / ".env.example").is_file()
    assert "--extra-index-url https://download.pytorch.org/whl/cpu" in \
        (ROOT / "requirements.txt").read_text(encoding="utf-8")
def test_env_example_is_not_ignored_so_the_placeholders_ship():
    if shutil.which("git") and (ROOT / ".git").exists():
        assert _git("check-ignore", "-q", ".env.example").returncode != 0
# --- absolute local paths ------------------------------------------------------------------------------
LOCAL_PATH_PATTERNS = {
    "Windows drive path": re.compile(r"(?<![A-Za-z])[A-Za-z]:\\\\?(?:Users|Documents|Windows|Program)"),
    "Windows drive path (forward slashes)": re.compile(r"(?<![A-Za-z])[A-Za-z]:/(?:Users|Documents|Windows|Program)"),
    "Unix home path": re.compile(r"(?<![\w.:/])/(?:home|Users)/[A-Za-z0-9_.-]+/"),
}
def find_local_paths(text: str) -> list[str]:
    return [name for name, pattern in LOCAL_PATH_PATTERNS.items() if pattern.search(text)]
def test_the_path_scanner_detects_local_paths_and_ignores_urls():
    assert find_local_paths("open C:" + "\\Users\\ana\\file.csv")
    assert find_local_paths("open C:/" + "Users/ana/file.csv")
    assert find_local_paths("cd /home/" + "ana/project")
    assert find_local_paths("/Users/" + "ana/project")
    for harmless in ("https://example.com/Users/x", "data/synthetic/cache/matches.json",
                     "pages/1_Project_Upload.py", "see docs/readme"):
        assert find_local_paths(harmless) == [], harmless
@needs_git
def test_no_absolute_local_paths_are_committed():
    hits = []
    for path in _candidate_files():
        rel = path.relative_to(ROOT).as_posix()
        text = _text(path)
        if text is None or rel == SELF:
            continue
        hits += [f"{rel}: {name}" for name in find_local_paths(text)]
    assert not hits, "absolute local paths found: " + "; ".join(hits)
# --- the offline run -----------------------------------------------------------------------------------------
def test_the_blocking_plugin_stops_outside_connections():
    code = ("import tests.no_network_plugin, socket\n"
            "try:\n"
            "    socket.create_connection(('203.0.113.7', 80), timeout=1)\n"
            "except tests.no_network_plugin.NetworkBlocked:\n"
            "    print('blocked')\n")
    done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert done.stdout.strip() == "blocked", done.stderr
CREDENTIAL_VARS = ("LLM_PROVIDER", "GEMINI_API_KEY", "LLM_API_KEY", "AWS_ACCESS_KEY_ID",
                   "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN", "AWS_REGION", "AWS_DEFAULT_REGION",
                   "AWS_PROFILE")
@pytest.mark.skipif(os.environ.get(NESTED) == "1", reason="already inside the offline run")
def test_tier1_suite_passes_with_credentials_unset_and_sockets_blocked():
    """Runs the Tier 1 tests in a child process: no credentials in the environment, no outside network.
    The shipped-cache completeness test is deselected here only; it is checked by the normal run."""
    env = {k: v for k, v in os.environ.items() if k not in CREDENTIAL_VARS}
    env[NESTED] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    cmd = [sys.executable, "-m", "pytest", "-q", "tests/tier1", "-p", "tests.no_network_plugin",
           "-p", "no:cacheprovider",
           "--deselect", "tests/tier1/test_output_cache_diagnoses.py::"
                         "test_shipped_diagnoses_are_complete_validated_and_record_the_provider"]
    done = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, timeout=900)
    lines = done.stdout.splitlines()
    tail = "\n".join(lines[-15:])
    if done.returncode != 0:                         # keep the real cause visible, not only the summary
        tail += "\n--- details ---\n" + "\n".join(
            l for l in lines if "HealthCheck" in l or "Unsatisfiable" in l or l.startswith(("E  ", "FAILED")))[:6000]
    assert done.returncode == 0, f"offline Tier 1 run failed:\n{tail}"
# --- the .kiro folder is part of the repository (Req 39.4) ----------------------------------------------------------------
KIRO_FILES = (
    [f".kiro/specs/frankenstein-fiscal-platform/{n}" for n in ("requirements.md", "design.md", "tasks.md")]
    + [f".kiro/steering/{n}" for n in ("domain-oilgas-evm.md", "product.md", "structure.md", "tech.md")]
    + [f".kiro/hooks/{n}" for n in ("i18n-guard.kiro.hook", "secrets-guard.kiro.hook")])
@needs_git
def test_kiro_folder_is_tracked_and_not_ignored():
    """Judges must see the specs, steering files and hooks: none of them may be git-ignored, and each must be
    part of what a commit holds (tracked, or new and not ignored)."""
    assert _git("check-ignore", "-q", ".kiro").returncode != 0, ".kiro/ is ignored"
    candidates = {p.relative_to(ROOT).as_posix() for p in _candidate_files()}
    for path in KIRO_FILES:
        assert (ROOT / path).is_file(), f"{path} is missing"
        assert _git("check-ignore", "-q", path).returncode != 0, f"{path} is git-ignored"
        assert path in candidates, f"{path} would not be committed"
    ignored = [line for line in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
               if re.match(r"^\s*/?\.kiro(/|\s*$)", line)]
    assert not ignored, f".gitignore lists .kiro: {ignored}"
