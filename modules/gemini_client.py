"""Shared Gemini API client, retry logic, and error translation."""

from __future__ import annotations

import time
from typing import Callable, Optional, TypeVar

from google import genai

from config import is_valid_api_key, resolve_api_key

T = TypeVar("T")


class GeminiAPIError(Exception):
    """User-friendly error raised for Gemini API failures."""

    def __init__(self, message: str, *, is_model_unavailable: bool = False) -> None:
        super().__init__(message)
        self.is_model_unavailable = is_model_unavailable


def get_gemini_client(api_key: Optional[str] = None) -> genai.Client:
    """Create a configured google-genai Client using v1beta for full feature support."""
    key = resolve_api_key(api_key)
    if not is_valid_api_key(key):
        raise GeminiAPIError(
            "Gemini API key is missing or invalid. Please configure GEMINI_API_KEY in your .env file "
            "or enter it in Settings."
        )
    return genai.Client(api_key=key, http_options={"api_version": "v1beta"})


def classify_gemini_error(exc: Exception) -> GeminiAPIError:
    """Translate raw SDK/HTTP exceptions into clear, secret-free user messages."""
    raw = str(exc)
    lower = raw.lower()

    if "api_key" in lower or "api key" in lower or "401" in lower or "unauthenticated" in lower:
        return GeminiAPIError(
            "Authentication failed: your Gemini API key appears invalid or revoked. "
            "Please verify it in Settings or your .env file."
        )

    if "429" in lower or "quota" in lower or "rate limit" in lower or "resource_exhausted" in lower:
        return GeminiAPIError(
            "Gemini API quota or rate limit exceeded. Please wait a moment and try again, "
            "or check your Google AI Studio billing/quota limits."
        )

    if "404" in lower or "not found" in lower or "not_found" in lower or "is not supported" in lower:
        return GeminiAPIError(
            f"The requested Gemini model is unavailable for this account ({raw[:160]}).",
            is_model_unavailable=True,
        )

    if "403" in lower or "permission_denied" in lower or "permission denied" in lower:
        return GeminiAPIError(
            "Access denied for this Gemini model or endpoint. Please check API key permissions.",
            is_model_unavailable=True,
        )

    if any(tok in lower for tok in ("timeout", "timed out", "connection", "network", "dns", "503", "502", "500")):
        return GeminiAPIError(
            "Network or temporary Gemini service error. Please check your internet connection and retry."
        )

    return GeminiAPIError(f"Gemini API request failed: {raw[:240]}")


def _is_transient(exc: Exception) -> bool:
    lower = str(exc).lower()
    return any(tok in lower for tok in ("429", "500", "502", "503", "504", "timeout", "timed out", "connection"))


def call_with_retry(
    fn: Callable[[], T],
    *,
    max_attempts: int = 3,
    base_delay: float = 1.5,
) -> T:
    """Execute a Gemini API call with exponential backoff on transient errors."""
    last_exc: Optional[Exception] = None
    for attempt in range(1, max_attempts + 1):
        try:
            return fn()
        except Exception as exc:
            last_exc = exc
            if attempt < max_attempts and _is_transient(exc):
                time.sleep(base_delay * (2 ** (attempt - 1)))
                continue
            raise classify_gemini_error(exc) from exc

    assert last_exc is not None
    raise classify_gemini_error(last_exc) from last_exc
