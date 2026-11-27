"""Unit tests for src/llm.py. No network: a fake Converse client is injected."""
import pytest

from src import config, llm


class FakeClient:
    def __init__(self, text=None, exc=None):
        self.text, self.exc, self.requests = text, exc, []

    def converse(self, **kwargs):
        self.requests.append(kwargs)
        if self.exc:
            raise self.exc
        return {"output": {"message": {"content": [{"text": self.text}]}}}


class AwsError(Exception):
    def __init__(self, code, raw):
        super().__init__(raw)
        self.response = {"Error": {"Code": code, "Message": raw}}


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_REGION", "AWS_DEFAULT_REGION", "AWS_SESSION_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(llm, "_secret", lambda name: None)
    llm.reset_rate_limit()
    yield
    llm.reset_rate_limit()


def _inject(monkeypatch, client):
    monkeypatch.setattr(llm, "client_factory", lambda: client)


def test_missing_credentials_message():
    with pytest.raises(llm.LLMCredentialsMissingError) as e:
        llm.generate_text("hi", "en")
    assert "demo portfolio" in str(e.value)


def test_credentials_from_env(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "AKIAFAKE")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "s3cret")
    kwargs = llm.resolve_credentials()
    assert kwargs["aws_access_key_id"] == "AKIAFAKE"
    assert llm.has_credentials()


def test_generate_text_uses_config_model_and_language(monkeypatch):
    c = FakeClient("hola")
    _inject(monkeypatch, c)
    assert llm.generate_text("p", "es", 123) == "hola"
    req = c.requests[0]
    assert req["modelId"] == config.BEDROCK_TEXT_MODEL_ID
    assert req["inferenceConfig"]["maxTokens"] == 123
    assert "Spanish" in req["system"][0]["text"]


def test_analyze_image_returns_model_id(monkeypatch):
    c = FakeClient('Sure: {"visible_progress": 42.5, "description": "Pipes laid"}')
    _inject(monkeypatch, c)
    r = llm.analyze_image(b"\x89PNG....", "check")
    assert (r.visible_progress, r.description) == (42.5, "Pipes laid")
    assert r.model_id == config.BEDROCK_VISION_MODEL_ID
    assert c.requests[0]["messages"][0]["content"][0]["image"]["format"] == "png"


def test_unparsable_vision_response(monkeypatch):
    _inject(monkeypatch, FakeClient("no json here"))
    with pytest.raises(llm.LLMCallError):
        llm.analyze_image(b"\xff\xd8", "check")


def test_auth_error_is_sanitized(monkeypatch):
    _inject(monkeypatch, FakeClient(exc=AwsError("AccessDeniedException", "key AKIAFAKE denied")))
    with pytest.raises(llm.LLMAuthError) as e:
        llm.generate_text("p", "en")
    assert "AKIAFAKE" not in str(e.value) and "denied" not in str(e.value)


def test_other_failure_is_sanitized(monkeypatch):
    _inject(monkeypatch, FakeClient(exc=RuntimeError("internal host 10.0.0.1")))
    with pytest.raises(llm.LLMCallError) as e:
        llm.generate_text("p", "en")
    assert "10.0.0.1" not in str(e.value)


def test_session_rate_limit(monkeypatch):
    monkeypatch.setattr(config, "SESSION_RATE_LIMIT", 2)
    c = FakeClient("ok")
    _inject(monkeypatch, c)
    llm.generate_text("p", "en")
    llm.generate_text("p", "en")
    with pytest.raises(llm.LLMRateLimitError):
        llm.generate_text("p", "en")
    assert len(c.requests) == 2
    assert llm.calls_remaining() == 0
