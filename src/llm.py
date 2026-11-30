"""LLM_Client: the single seam to the LLM providers.

Two providers sit behind the same two operations, ``generate_text`` and
``analyze_image``:

* ``gemini``  - Google Gemini through the ``google-genai`` SDK (default).
* ``bedrock`` - Amazon Bedrock through the Converse API.

The provider is chosen with ``LLM_PROVIDER`` (environment variable or Streamlit
secret, falling back to ``config.LLM_PROVIDER``). The rate limit, the vision
parser and the sanitized error classes are shared. Credentials come only from
environment variables or Streamlit secrets and are never logged or included
in error messages.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Any, Callable, Optional

from src import config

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
_GEMINI_AUTH_STATUSES = {"PERMISSION_DENIED", "UNAUTHENTICATED"}
_RATE_KEY = "_llm_live_calls"

# Fallback counter used when no Streamlit session is available (tests, scripts).
_fallback_calls = 0


class LLMError(Exception):
    """Base class for LLM_Client failures."""


class LLMConfigError(LLMError):
    """LLM_PROVIDER holds an unsupported value."""


class LLMCredentialsMissingError(LLMError):
    """Credentials were not found in the environment or Streamlit secrets."""


class LLMAuthError(LLMError):
    """The provider rejected the credentials or the permission."""


class LLMRateLimitError(LLMError):
    """The Session_Rate_Limit was reached."""


class LLMQuotaError(LLMError):
    """The provider answered 429 or a quota/throttling error (free tier exhausted)."""
class LLMCallError(LLMError):
    """Any other failure or timeout of a live call, or an unusable response."""


MSG_MISSING_CREDENTIALS = (
    "LLM credentials are missing. Set them in the environment or in Streamlit "
    "secrets, or use the demo portfolio."
)
MSG_AUTH = "The LLM provider rejected the request. Check the credentials and the provider permission."
MSG_RATE_LIMIT = (
    "The live call limit for this session was reached. Continue with the cached "
    "demo content or start a new session."
)
MSG_CALL_FAILED = "The LLM call failed. Try again later."
MSG_QUOTA = "The LLM provider quota or rate limit was reached. Wait and try again later."


@dataclass
class LLMCallInfo:
    """Provenance of one result (stored with every Output_Cache entry)."""

    provider: str
    model_id: str


@dataclass
class LLMVisionResult:
    """Vision output plus the provider and model id used."""

    visible_progress: float
    description: str
    model_id: str
    provider: str = ""


# --- Provider selection and credentials ------------------------------------

def _secret(name: str) -> Optional[str]:
    try:
        import streamlit as st

        value = st.secrets.get(name)  # type: ignore[attr-defined]
    except Exception:
        return None
    return str(value) if value else None


def _lookup(name: str) -> Optional[str]:
    return os.environ.get(name) or _secret(name)


def active_provider() -> str:
    """Return the selected provider name; raise LLMConfigError if unsupported."""
    name = (_lookup("LLM_PROVIDER") or config.LLM_PROVIDER or "").strip().lower()
    if name not in config.LLM_PROVIDERS:
        accepted = ", ".join(config.LLM_PROVIDERS)
        raise LLMConfigError(f"Unsupported LLM_PROVIDER. Accepted values: {accepted}.")
    return name


def resolve_bedrock_credentials() -> dict:
    """Return boto3 client kwargs from env vars or st.secrets."""
    key = _lookup("AWS_ACCESS_KEY_ID")
    secret = _lookup("AWS_SECRET_ACCESS_KEY")
    if not key or not secret:
        raise LLMCredentialsMissingError(MSG_MISSING_CREDENTIALS)
    kwargs = {
        "aws_access_key_id": key,
        "aws_secret_access_key": secret,
        "region_name": _lookup("AWS_REGION") or _lookup("AWS_DEFAULT_REGION") or config.BEDROCK_REGION_DEFAULT,
    }
    token = _lookup("AWS_SESSION_TOKEN")
    if token:
        kwargs["aws_session_token"] = token
    return kwargs


def resolve_gemini_key() -> str:
    key = _lookup("GEMINI_API_KEY")
    if not key:
        raise LLMCredentialsMissingError(MSG_MISSING_CREDENTIALS)
    return key


def resolve_credentials() -> dict:
    """Credentials of the selected provider (Bedrock kwargs, or {"api_key": ...})."""
    if active_provider() == "gemini":
        return {"api_key": resolve_gemini_key()}
    return resolve_bedrock_credentials()


def has_credentials() -> bool:
    try:
        resolve_credentials()
    except LLMError:
        return False
    return True


# --- Session rate limit (shared by both providers) --------------------------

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


# --- Client factories (overridable in tests, no network without them) -------

def _make_bedrock_client() -> Any:
    kwargs = resolve_bedrock_credentials()
    import boto3
    from botocore.config import Config

    return boto3.client(
        "bedrock-runtime",
        config=Config(read_timeout=60, connect_timeout=10, retries={"max_attempts": 2}),
        **kwargs,
    )


def _make_gemini_client() -> Any:
    key = resolve_gemini_key()
    from google import genai

    return genai.Client(api_key=key)


bedrock_client_factory: Callable[[], Any] = _make_bedrock_client
gemini_client_factory: Callable[[], Any] = _make_gemini_client

_last_call: Optional[LLMCallInfo] = None


def last_call_info() -> Optional[LLMCallInfo]:
    """Provider and model id of the latest successful call."""
    return _last_call


# --- Adapters ---------------------------------------------------------------
# Neutral request: system text, user text, optional image bytes.

def _image_format(data: bytes) -> str:
    if data.startswith(b"\x89PNG"):
        return "png"
    if data.startswith(b"GIF8"):
        return "gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return "jpeg"


def _bedrock_complete(client: Any, model_id: str, system: Optional[str], text: str,
                      image: Optional[bytes], max_tokens: int) -> str:
    content: list = []
    if image is not None:
        content.append({"image": {"format": _image_format(image), "source": {"bytes": image}}})
    content.append({"text": text})
    request: dict = {
        "modelId": model_id,
        "messages": [{"role": "user", "content": content}],
        "inferenceConfig": {"maxTokens": max_tokens, "temperature": 0.2},
    }
    if system:
        request["system"] = [{"text": system}]
    response = client.converse(**request)
    parts = response["output"]["message"]["content"]
    return "".join(p.get("text", "") for p in parts).strip()


def _gemini_complete(client: Any, model_id: str, system: Optional[str], text: str,
                     image: Optional[bytes], max_tokens: int) -> str:
    parts: list = []
    if image is not None:
        parts.append({"inline_data": {"mime_type": "image/" + _image_format(image), "data": image}})
    parts.append({"text": text})
    cfg: dict = {
        "max_output_tokens": max_tokens,
        "temperature": 0.2,
        "thinking_config": {"thinking_budget": 0},
    }
    if system:
        cfg["system_instruction"] = system
    response = client.models.generate_content(
        model=model_id, contents=[{"role": "user", "parts": parts}], config=cfg
    )
    return (response.text or "").strip()


def _is_auth_error(provider: str, exc: Exception) -> bool:
    if provider == "bedrock":
        resp = getattr(exc, "response", None)
        code = str(resp.get("Error", {}).get("Code", "")) if isinstance(resp, dict) else ""
        return code in _AUTH_ERROR_CODES
    code = getattr(exc, "code", None)
    status = str(getattr(exc, "status", "") or "")
    if code in (401, 403) or status in _GEMINI_AUTH_STATUSES:
        return True
    # An invalid key comes back as HTTP 400; classify only, the text is never kept.
    return "API_KEY_INVALID" in str(exc) or "API key not valid" in str(exc)


_BEDROCK_QUOTA_CODES = {"ThrottlingException", "TooManyRequestsException", "ServiceQuotaExceededException"}
def _is_quota_error(provider: str, exc: Exception) -> bool:
    """True for a provider 429 / quota / throttling error. Classification only; text is never kept."""
    if provider == "bedrock":
        resp = getattr(exc, "response", None)
        code = str(resp.get("Error", {}).get("Code", "")) if isinstance(resp, dict) else ""
        return code in _BEDROCK_QUOTA_CODES
    code = getattr(exc, "code", None)
    status = str(getattr(exc, "status", "") or "")
    return code == 429 or status == "RESOURCE_EXHAUSTED"
def _run(system: Optional[str], text: str, image: Optional[bytes], max_tokens: int,
         vision: bool) -> tuple[str, LLMCallInfo]:
    """Rate-limit, call the selected provider and return (text, provenance)."""
    global _last_call
    provider = active_provider()
    if provider == "gemini":
        model_id = config.GEMINI_VISION_MODEL_ID if vision else config.GEMINI_TEXT_MODEL_ID
        client = gemini_client_factory()  # may raise LLMCredentialsMissingError
        complete = _gemini_complete
    else:
        model_id = config.BEDROCK_VISION_MODEL_ID if vision else config.BEDROCK_TEXT_MODEL_ID
        client = bedrock_client_factory()
        complete = _bedrock_complete
    _consume_call()
    try:
        out = complete(client, model_id, system, text, image, max_tokens)
    except LLMError:
        raise
    except Exception as exc:  # sanitized: never surface raw error text
        if _is_auth_error(provider, exc):
            raise LLMAuthError(MSG_AUTH) from None
        if _is_quota_error(provider, exc):
            raise LLMQuotaError(MSG_QUOTA) from None
        raise LLMCallError(MSG_CALL_FAILED) from None
    if not out:
        raise LLMCallError(MSG_CALL_FAILED)
    info = LLMCallInfo(provider=provider, model_id=model_id)
    _last_call = info
    return out, info


# --- Public operations -----------------------------------------------------

def generate_text(prompt: str, language: str, max_tokens: int = 400) -> str:
    """Generate text in ``language`` ("en" or "es") from ``prompt``."""
    lang_name = "Spanish" if language == "es" else "English"
    out, _ = _run(f"Respond only in {lang_name}.", prompt, None, max_tokens, vision=False)
    return out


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

    Returns the parsed estimate with the provider and model id used. The range
    check (0 to 100) belongs to the caller (Req 20.11).
    """
    instruction = (
        f"{prompt}\n\nReply with only a JSON object: "
        '{"visible_progress": <number 0-100>, "description": "<one sentence>"}'
    )
    text, info = _run(None, instruction, image_bytes, 300, vision=True)
    progress, description = _parse_vision(text)
    return LLMVisionResult(
        visible_progress=progress, description=description,
        model_id=info.model_id, provider=info.provider,
    )
