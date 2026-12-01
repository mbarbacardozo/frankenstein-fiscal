"""Suite-wide guard: no test may read real LLM credentials or call a provider.
Credentials are removed from the environment and Streamlit secrets, so the
default LLM_Client behaves as "credentials missing". Tests that exercise a
provider inject their own fake clients (see tests/tier1/test_llm.py).
"""
import pytest
from hypothesis import HealthCheck, settings
from src import llm

# Registered here, not in tests/strategies.py: @given snapshots the active profile when the decorator runs,
# so a test module imported before strategies.py would miss it and could fail the too_slow health check on a
# loaded machine. 100 examples, no deadline; no network access is used anywhere in these strategies.
settings.register_profile(
    "frankenstein",
    max_examples=100,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.load_profile("frankenstein")
_CREDENTIAL_VARS = ("LLM_PROVIDER", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_REGION",
                    "AWS_DEFAULT_REGION", "AWS_SESSION_TOKEN", "GEMINI_API_KEY")
@pytest.fixture(autouse=True)
def no_live_llm(monkeypatch):
    for name in _CREDENTIAL_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(llm, "_secret", lambda name: None)
    llm.reset_rate_limit()
    yield
