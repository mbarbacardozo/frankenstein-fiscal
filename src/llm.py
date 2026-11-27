"""LLM_Client: the single seam to Amazon Bedrock (Converse API).

Every other module reaches the model only through ``generate_text`` and
``analyze_image``. Credentials come only from environment variables or
Streamlit secrets and are never logged or included in error messages.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Any, Callable, Optional

from src import config

_REGION_DEFAULT = "us-east-1"
_AUTH_ERROR_CODES = {
    "AccessDeniedException",
    "AccessDenied",
    "UnrecognizedClientException",
    "InvalidSignatureException",
    "ExpiredTokenException",
    "InvalidClientTokenId",
    "SignatureDoesNotMatch",
    "UnauthorizedOperation",
}
_RATE_KEY = "_llm_live_calls"

# Fallback counter used when no Streamlit session is available (tests, scripts).
_fallback_calls = 0


class LLMError(Exception):
    """Base class for LLM_Client failures."""


class LLMCredentialsMissingError(LLMError):
    """Credentials were not found in the environment or Streamlit secrets."""


class LLMAuthError(LLMError):
    """Bedrock rejected the credentials or the IAM permission."""


class LLMRateLimitError(LLMError):
    """The Session_Rate_Limit was reached."""


class LLMCallError(LLMError):
    """Any other failure or timeout of a live call, or an unusable response."""


MSG_MISSING_CREDENTIALS = (
    "LLM credentials are missing. Set them in the environment or in Streamlit "
    "secrets, or use the demo portfolio."
)
MSG_AUTH = "Bedrock rejected the request. Check the credentials and the IAM permission."
MSG_RATE_LIMIT = (
    "The live call limit for this session was reached. Continue with the cached "
    "demo content or start a new session."
)
MSG_CALL_FAILED = "The LLM call failed. Try again later."


@dataclass
class LLMVisionResult:
    """Vision output plus the model id used (provenance for the Output_Cache)."""

    visible_progress: float
    description: str
    model_id: str


# --- Credentials -----------------------------------------------------------

def _secret(name: str) -> Optional[str]:
    try:
        import streamlit as st

        value = st.secrets.get(name)  # type: ignore[attr-defined]
    except Exception:
        return None
    return str(value) if value else None


def _lookup(name: str) -> Optional[str]:
    return os.environ.get(name) or _secret(name)


def resolve_credentials() -> dict:
    """Return boto3 client kwargs from env vars or st.secrets.

    Raises LLMCredentialsMissingError when the key pair is absent.
    """
    key = _lookup("AWS_ACCESS_KEY_ID")
    secret = _lookup("AWS_SECRET_ACCESS_KEY")
    if not key or not secret:
        raise LLMCredentialsMissingError(MSG_MISSING_CREDENTIALS)
    kwargs = {
        "aws_access_key_id": key,
        "aws_secret_access_key": secret,
        "region_name": _lookup("AWS_REGION") or _lookup("AWS_DEFAULT_REGION") or _REGION_DEFAULT,
    }
    token = _lookup("AWS_SESSION_TOKEN")
    if token:
        kwargs["aws_session_token"] = token
    return kwargs


def has_credentials() -> bool:
    try:
        resolve_credentials()
    except LLMCredentialsMissingError:
        return False
    return True


# --- Session rate limit ----------------------------------------------------

def _state() -> Optional[Any]:
    try:
        import streamlit as st

        state = st.session_state
        state.get(_RATE_KEY)  # raises outside a script run context in some versions
        return state
    except Exception:
        return None


def calls_used() -> int:
    state = _state()
    if state is not None:
        return int(state.get(_RATE_KEY, 0))
    return _fallback_calls


def calls_remaining() -> int:
    return max(0, config.SESSION_RATE_LIMIT - calls_used())


def reset_rate_limit() -> None:
    """Reset the counter for the current session (tests and new sessions)."""
    global _fallback_calls
    state = _state()
    if state is not None:
        state[_RATE_KEY] = 0
    _fallback_calls = 0


def _consume_call() -> None:
    global _fallback_calls
    if calls_used() >= config.SESSION_RATE_LIMIT:
        raise LLMRateLimitError(MSG_RATE_LIMIT)
    state = _state()
    if state is not None:
        state[_RATE_KEY] = int(state.get(_RATE_KEY, 0)) + 1
    else:
        _fallback_calls += 1


# --- Bedrock plumbing ------------------------------------------------------

def _make_client() -> Any:
    kwargs = resolve_credentials()
    import boto3
    from botocore.config import Config

    return boto3.client(
        "bedrock-runtime",
        config=Config(read_timeout=60, connect_timeout=10, retries={"max_attempts": 2}),
        **kwargs,
    )


# Overridable factory so tests can inject a fake client without network access.
client_factory: Callable[[], Any] = _make_client


def _converse(model_id: str, messages: list, max_tokens: int, system: Optional[str] = None) -> str:
    """Rate-limit, call Converse and return the text. Errors are sanitized."""
    if config.LLM_PROVIDER != "bedrock":
        raise LLMCallError(MSG_CALL_FAILED)
    client = client_factory()  # may raise LLMCredentialsMissingError
    _consume_call()
    request: dict = {
        "modelId": model_id,
        "messages": messages,
        "inferenceConfig": {"maxTokens": max_tokens, "temperature": 0.2},
    }
    if system:
        request["system"] = [{"text": system}]
    try:
        response = client.converse(**request)
        parts = response["output"]["message"]["content"]
        text = "".join(p.get("text", "") for p in parts).strip()
    except LLMError:
        raise
    except Exception as exc:  # sanitized: never surface raw error text
        code = ""
        resp = getattr(exc, "response", None)
        if isinstance(resp, dict):
            code = str(resp.get("Error", {}).get("Code", ""))
        if code in _AUTH_ERROR_CODES:
            raise LLMAuthError(MSG_AUTH) from None
        raise LLMCallError(MSG_CALL_FAILED) from None
    if not text:
        raise LLMCallError(MSG_CALL_FAILED)
    return text


# --- Public operations -----------------------------------------------------

def generate_text(prompt: str, language: str, max_tokens: int = 400) -> str:
    """Generate text in ``language`` ("en" or "es") from ``prompt``."""
    lang_name = "Spanish" if language == "es" else "English"
    system = f"Respond only in {lang_name}."
    messages = [{"role": "user", "content": [{"text": prompt}]}]
    return _converse(config.BEDROCK_TEXT_MODEL_ID, messages, max_tokens, system)


def _image_format(data: bytes) -> str:
    if data.startswith(b"\x89PNG"):
        return "png"
    if data.startswith(b"GIF8"):
        return "gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return "jpeg"


def _parse_vision(text: str) -> tuple[float, str]:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise LLMCallError(MSG_CALL_FAILED)
    try:
        data = json.loads(match.group(0))
        progress = float(data["visible_progress"])
        description = str(data.get("description", "")).strip()
    except (ValueError, KeyError, TypeError):
        raise LLMCallError(MSG_CALL_FAILED) from None
    if progress != progress:  # NaN
        raise LLMCallError(MSG_CALL_FAILED)
    return progress, description


def analyze_image(image_bytes: bytes, prompt: str) -> LLMVisionResult:
    """Estimate visible progress from a photo.

    Returns the parsed estimate and the model id used. The range check
    (0 to 100) belongs to the caller (Req 20.11).
    """
    instruction = (
        f"{prompt}\n\nReply with only a JSON object: "
        '{"visible_progress": <number 0-100>, "description": "<one sentence>"}'
    )
    messages = [
        {
            "role": "user",
            "content": [
                {"image": {"format": _image_format(image_bytes), "source": {"bytes": image_bytes}}},
                {"text": instruction},
            ],
        }
    ]
    model_id = config.BEDROCK_VISION_MODEL_ID
    text = _converse(model_id, messages, 300)
    progress, description = _parse_vision(text)
    return LLMVisionResult(visible_progress=progress, description=description, model_id=model_id)
