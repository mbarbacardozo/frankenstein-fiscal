"""Failure diagnostics and Gemini response parsing in src/llm.py. No network."""
import logging
import types

import pytest

from src import config, llm

SECRET = "gem-key-xyz"
PROMPT = "secret prompt body"


class _Raises:
    def __init__(self, exc=None, response=None):
        self.exc, self.response = exc, response
        self.models = types.SimpleNamespace(generate_content=self._gen)
        self.requests = []

    def _gen(self, **kw):
        self.requests.append(kw)
        if self.exc:
            raise self.exc
        return self.response


class ServerError(Exception):
    def __init__(self):
        super().__init__(f"504 DEADLINE_EXCEEDED key={SECRET}")
        self.code, self.status = 504, "DEADLINE_EXCEEDED"


def _resp(parts, finish="MAX_TOKENS", out=0, thoughts=380, text=None):
    cand = types.SimpleNamespace(content=types.SimpleNamespace(parts=parts),
                                 finish_reason=types.SimpleNamespace(name=finish))
    return types.SimpleNamespace(text=text, candidates=[cand], usage_metadata=types.SimpleNamespace(
        candidates_token_count=out, thoughts_token_count=thoughts))


@pytest.fixture(autouse=True)
def _gemini(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    llm.reset_rate_limit()


def _use(monkeypatch, client):
    monkeypatch.setattr(llm, "gemini_client_factory", lambda: client)


def test_server_error_is_logged_with_code_status_and_elapsed(monkeypatch, caplog):
    _use(monkeypatch, _Raises(exc=ServerError()))
    with caplog.at_level(logging.WARNING, logger="src.llm"), pytest.raises(llm.LLMCallError):
        llm.generate_text(PROMPT, "en")
    f = llm.last_failure()
    assert (f.exc_class, f.http_code, f.status, f.empty_text) == ("ServerError", 504, "DEADLINE_EXCEEDED", False)
    assert f.elapsed_s >= 0
    log = caplog.text
    assert "http=504" in log and "DEADLINE_EXCEEDED" in log and "elapsed=" in log
    assert SECRET not in log and PROMPT not in log


def test_empty_text_records_finish_reason_and_thought_tokens(monkeypatch, caplog):
    _use(monkeypatch, _Raises(response=_resp([types.SimpleNamespace(text="plan", thought=True)])))
    with caplog.at_level(logging.WARNING, logger="src.llm"), pytest.raises(llm.LLMCallError):
        llm.generate_text(PROMPT, "en")
    f = llm.last_failure()
    assert f.empty_text and f.finish_reason == "MAX_TOKENS" and f.thought_tokens == 380
    assert "empty_text=True" in caplog.text and PROMPT not in caplog.text


def test_text_is_read_from_parts_when_response_text_is_empty(monkeypatch):
    parts = [types.SimpleNamespace(text="thinking", thought=True),
             types.SimpleNamespace(text="Visible answer.", thought=False)]
    _use(monkeypatch, _Raises(response=_resp(parts, finish="STOP", text=None)))
    assert llm.generate_text(PROMPT, "en") == "Visible answer."


def test_response_text_property_that_raises_falls_back_to_parts(monkeypatch):
    class R:
        candidates = [types.SimpleNamespace(content=types.SimpleNamespace(
            parts=[types.SimpleNamespace(text="Ok.", thought=None)]), finish_reason=None)]
        usage_metadata = None

        @property
        def text(self):
            raise ValueError("multi-part")
    _use(monkeypatch, _Raises(response=R()))
    assert llm.generate_text(PROMPT, "en") == "Ok."


def test_thinking_off_and_diagnosis_token_room(monkeypatch):
    c = _Raises(response=types.SimpleNamespace(text="x", candidates=[], usage_metadata=None))
    _use(monkeypatch, c)
    llm.generate_text(PROMPT, "en", 900)
    cfg = c.requests[0]["config"]
    assert cfg["thinking_config"] == {"thinking_budget": 0}
    assert config.DIAGNOSIS_MAX_TOKENS >= 800
    assert 10 <= config.GEMINI_TIMEOUT_SECONDS <= 120
