"""Unit tests for src/llm.py. No network: fake SDK clients are injected."""
import types

import pytest

from src import config, db, llm

SECRETS = ("AKIAFAKE", "s3cret", "gem-key-123")


class FakeConverse:
    def __init__(self, text=None, exc=None):
        self.text, self.exc, self.requests = text, exc, []

    def converse(self, **kwargs):
        self.requests.append(kwargs)
        if self.exc:
            raise self.exc
        return {"output": {"message": {"content": [{"text": self.text}]}}}


class FakeGemini:
    def __init__(self, text=None, exc=None):
        self.text, self.exc, self.requests = text, exc, []
        self.models = types.SimpleNamespace(generate_content=self._gen)

    def _gen(self, **kwargs):
        self.requests.append(kwargs)
        if self.exc:
            raise self.exc
        return types.SimpleNamespace(text=self.text)


class AwsError(Exception):
    def __init__(self, code, raw):
        super().__init__(raw)
        self.response = {"Error": {"Code": code, "Message": raw}}


class GeminiError(Exception):
    def __init__(self, code, status, raw):
        super().__init__(raw)
        self.code, self.status = code, status


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for name in ("LLM_PROVIDER", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_REGION",
                 "AWS_DEFAULT_REGION", "AWS_SESSION_TOKEN", "GEMINI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(llm, "_secret", lambda name: None)
    # Any attempt to build a real SDK client fails the test.
    def _boom():
        raise AssertionError("real client requested")
    monkeypatch.setattr(llm, "_make_bedrock_client", _boom)
    monkeypatch.setattr(llm, "_make_gemini_client", _boom)
    llm.reset_rate_limit()
    yield
    llm.reset_rate_limit()


def _bedrock(monkeypatch, client):
    monkeypatch.setenv("LLM_PROVIDER", "bedrock")
    monkeypatch.setattr(llm, "bedrock_client_factory", lambda: client)


def _gemini(monkeypatch, client):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setattr(llm, "gemini_client_factory", lambda: client)


# --- provider selection --------------------------------------------------

def test_default_provider_is_gemini():
    assert config.LLM_PROVIDER == "gemini"
    assert llm.active_provider() == "gemini"


def test_provider_from_env(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "Bedrock")
    assert llm.active_provider() == "bedrock"


def test_unknown_provider_rejected(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    with pytest.raises(llm.LLMConfigError) as e:
        llm.generate_text("hi", "en")
    assert "bedrock" in str(e.value) and "gemini" in str(e.value)


def test_provider_from_streamlit_secret(monkeypatch):
    monkeypatch.setattr(llm, "_secret", lambda name: "bedrock" if name == "LLM_PROVIDER" else None)
    assert llm.active_provider() == "bedrock"


# --- credentials ---------------------------------------------------------

def test_missing_credentials_gemini():
    with pytest.raises(llm.LLMCredentialsMissingError) as e:
        llm.generate_text("hi", "en")
    assert "demo portfolio" in str(e.value)
    assert not llm.has_credentials()


def test_missing_credentials_bedrock(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "bedrock")
    monkeypatch.setattr(llm, "bedrock_client_factory", llm.resolve_bedrock_credentials)
    with pytest.raises(llm.LLMCredentialsMissingError):
        llm.generate_text("hi", "en")


def test_gemini_key_from_env_and_secret(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "gem-key-123")
    assert llm.resolve_credentials() == {"api_key": "gem-key-123"}
    monkeypatch.delenv("GEMINI_API_KEY")
    monkeypatch.setattr(llm, "_secret", lambda name: "from-secrets" if name == "GEMINI_API_KEY" else None)
    assert llm.resolve_gemini_key() == "from-secrets"


def test_bedrock_credentials_and_default_region(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "bedrock")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "AKIAFAKE")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "s3cret")
    kwargs = llm.resolve_credentials()
    assert kwargs["aws_access_key_id"] == "AKIAFAKE"
    assert kwargs["region_name"] == "us-east-2"
    assert llm.has_credentials()
    monkeypatch.setenv("AWS_REGION", "us-west-2")
    assert llm.resolve_credentials()["region_name"] == "us-west-2"


# --- bedrock -------------------------------------------------------------

def test_bedrock_generate_text(monkeypatch):
    c = FakeConverse("hola")
    _bedrock(monkeypatch, c)
    assert llm.generate_text("p", "es", 123) == "hola"
    req = c.requests[0]
    assert req["modelId"] == config.BEDROCK_TEXT_MODEL_ID == "amazon.nova-lite-v1:0"
    assert req["inferenceConfig"]["maxTokens"] == 123
    assert "Spanish" in req["system"][0]["text"]
    assert llm.last_call_info() == llm.LLMCallInfo("bedrock", "amazon.nova-lite-v1:0")


def test_bedrock_analyze_image(monkeypatch):
    c = FakeConverse('Sure: {"visible_progress": 42.5, "description": "Pipes laid"}')
    _bedrock(monkeypatch, c)
    r = llm.analyze_image(b"\x89PNG....", "check")
    assert (r.visible_progress, r.description) == (42.5, "Pipes laid")
    assert (r.provider, r.model_id) == ("bedrock", config.BEDROCK_VISION_MODEL_ID)
    assert c.requests[0]["messages"][0]["content"][0]["image"]["format"] == "png"


# --- gemini --------------------------------------------------------------

def test_gemini_generate_text(monkeypatch):
    c = FakeGemini("hello")
    _gemini(monkeypatch, c)
    assert llm.generate_text("p", "en", 77) == "hello"
    req = c.requests[0]
    assert req["model"] == config.GEMINI_TEXT_MODEL_ID
    assert req["config"]["max_output_tokens"] == 77
    assert "English" in req["config"]["system_instruction"]
    assert req["contents"][0]["parts"] == [{"text": "p"}]
    assert llm.last_call_info() == llm.LLMCallInfo("gemini", config.GEMINI_TEXT_MODEL_ID)


def test_gemini_analyze_image(monkeypatch):
    c = FakeGemini('{"visible_progress": 60, "description": "Trench open"}')
    _gemini(monkeypatch, c)
    r = llm.analyze_image(b"\xff\xd8\xff", "check")
    assert (r.visible_progress, r.description) == (60.0, "Trench open")
    assert (r.provider, r.model_id) == ("gemini", config.GEMINI_VISION_MODEL_ID)
    part = c.requests[0]["contents"][0]["parts"][0]["inline_data"]
    assert part["mime_type"] == "image/jpeg" and part["data"] == b"\xff\xd8\xff"


# --- shared behavior, both providers -------------------------------------

@pytest.fixture(params=["bedrock", "gemini"])
def provider(request, monkeypatch):
    def make(text=None, exc=None):
        if request.param == "bedrock":
            c = FakeConverse(text, exc)
            _bedrock(monkeypatch, c)
        else:
            c = FakeGemini(text, exc)
            _gemini(monkeypatch, c)
        return c
    make.name = request.param
    return make


def test_unparsable_vision_response(provider):
    provider("no json here")
    with pytest.raises(llm.LLMCallError):
        llm.analyze_image(b"\xff\xd8", "check")


def test_empty_text_is_call_error(provider):
    provider("")
    with pytest.raises(llm.LLMCallError):
        llm.generate_text("p", "en")


def test_auth_error_is_sanitized(provider):
    if provider.name == "bedrock":
        exc = AwsError("AccessDeniedException", "key AKIAFAKE s3cret denied")
    else:
        exc = GeminiError(403, "PERMISSION_DENIED", "key gem-key-123 denied")
    provider(exc=exc)
    with pytest.raises(llm.LLMAuthError) as e:
        llm.generate_text("p", "en")
    text = str(e.value)
    assert not any(s in text for s in SECRETS) and "denied" not in text


def test_gemini_invalid_key_400_is_auth_error(monkeypatch):
    _gemini(monkeypatch, FakeGemini(exc=GeminiError(400, "INVALID_ARGUMENT", "API key not valid gem-key-123")))
    with pytest.raises(llm.LLMAuthError) as e:
        llm.generate_text("p", "en")
    assert "gem-key-123" not in str(e.value)


def test_other_failure_is_sanitized(provider):
    provider(exc=RuntimeError("internal host 10.0.0.1 key gem-key-123"))
    with pytest.raises(llm.LLMCallError) as e:
        llm.generate_text("p", "en")
    assert "10.0.0.1" not in str(e.value) and "gem-key-123" not in str(e.value)
    assert e.value.__cause__ is None and e.value.__suppress_context__


def test_no_secret_in_logs(provider, caplog, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "gem-key-123")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "s3cret")
    provider("ok")
    llm.generate_text("p", "en")
    assert not any(s in caplog.text for s in SECRETS)


def test_rate_limit_is_shared_across_providers(monkeypatch):
    monkeypatch.setattr(config, "SESSION_RATE_LIMIT", 2)
    b, g = FakeConverse("ok"), FakeGemini("ok")
    _bedrock(monkeypatch, b)
    llm.generate_text("p", "en")
    _gemini(monkeypatch, g)
    llm.generate_text("p", "en")
    with pytest.raises(llm.LLMRateLimitError):
        llm.generate_text("p", "en")
    assert len(b.requests) == 1 and len(g.requests) == 1
    assert llm.calls_remaining() == 0


def test_provider_error_does_not_consume_before_credentials(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setattr(llm, "gemini_client_factory", llm.resolve_gemini_key)
    with pytest.raises(llm.LLMCredentialsMissingError):
        llm.generate_text("p", "en")
    assert llm.calls_used() == 0


# --- Output_Cache provenance ----------------------------------------------

def test_output_provenance_reads_provider_and_model():
    assert db.output_provenance({"provider": "gemini", "model_id": "m"}) == ("gemini", "m")
    assert db.output_provenance({"provider": "gemini"}) is None
    assert db.output_provenance({"model_id": "m"}) is None
    assert db.output_provenance("not a mapping") is None
def test_gemini_429_is_quota_error(monkeypatch):
    _gemini(monkeypatch, FakeGemini(exc=GeminiError(429, "RESOURCE_EXHAUSTED", "quota gem-key-123")))
    with pytest.raises(llm.LLMQuotaError) as info:
        llm.generate_text("p", "en")
    assert "gem-key-123" not in str(info.value)
def test_bedrock_throttling_is_quota_error(monkeypatch):
    _bedrock(monkeypatch, FakeConverse(exc=AwsError("ThrottlingException", "slow down")))
    with pytest.raises(llm.LLMQuotaError):
        llm.generate_text("p", "en")
