"""Suite-wide guard: no test may read real LLM credentials or call a provider.
Credentials are removed from the environment and Streamlit secrets, so the
default LLM_Client behaves as "credentials missing". Tests that exercise a
provider inject their own fake clients (see tests/tier1/test_llm.py).
"""
import pytest
from src import llm
_CREDENTIAL_VARS = ("LLM_PROVIDER", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_REGION",
                    "AWS_DEFAULT_REGION", "AWS_SESSION_TOKEN", "GEMINI_API_KEY")
@pytest.fixture(autouse=True)
def no_live_llm(monkeypatch):
    for name in _CREDENTIAL_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(llm, "_secret", lambda name: None)
    llm.reset_rate_limit()
    yield
