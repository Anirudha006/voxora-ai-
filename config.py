"""Application configuration for VoiceNotes AI."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"
LOGO_PATH = ASSETS_DIR / "logo.png"

# Load .env from project root if present
load_dotenv(BASE_DIR / ".env", override=False)

SUPPORTED_AUDIO_EXTENSIONS = (".mp3", ".wav", ".m4a", ".mp4")

AUDIO_MIME_TYPES = {
    ".mp3": "audio/mp3",
    ".wav": "audio/wav",
    ".m4a": "audio/mp4",
    ".mp4": "video/mp4",
}

DEFAULT_TRANSCRIPTION_MODEL = "gemini-3.5-transcribe"
DEFAULT_FALLBACK_TRANSCRIPTION_MODEL = "gemini-4-hydrogen"
DEFAULT_LLM_MODEL = "gemini-4-hydrogen"

# Inline audio limit is 20 MB total request size; use Files API above 15 MB
INLINE_AUDIO_LIMIT_BYTES = 15 * 1024 * 1024

# Gemini 3.5 Transcribe unary audio limit is 60 min (30 min with word timestamps)
MAX_CHUNK_DURATION_SECONDS = 25 * 60  # 25 minutes per chunk for safe processing


@dataclass(frozen=True)
class AppConfig:
    """Immutable runtime configuration loaded from environment variables."""

    gemini_api_key: str
    max_upload_mb: int
    transcription_model: str
    fallback_transcription_model: str
    llm_model: str
    database_path: Path

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


def _parse_int_env(name: str, default: int, minimum: int = 1) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        val = int(raw)
        return max(val, minimum)
    except ValueError:
        return default


def load_config() -> AppConfig:
    """Load application configuration from environment variables."""
    load_dotenv(BASE_DIR / ".env", override=False)
    db_raw = os.getenv("DATABASE_PATH", "").strip()
    db_path = Path(db_raw) if db_raw else (BASE_DIR / "voicenotes.db")
    if not db_path.is_absolute():
        db_path = BASE_DIR / db_path

    return AppConfig(
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        max_upload_mb=_parse_int_env("MAX_UPLOAD_MB", 100, minimum=1),
        transcription_model=os.getenv("TRANSCRIPTION_MODEL", DEFAULT_TRANSCRIPTION_MODEL).strip()
        or DEFAULT_TRANSCRIPTION_MODEL,
        fallback_transcription_model=os.getenv(
            "FALLBACK_TRANSCRIPTION_MODEL", DEFAULT_FALLBACK_TRANSCRIPTION_MODEL
        ).strip()
        or DEFAULT_FALLBACK_TRANSCRIPTION_MODEL,
        llm_model=os.getenv("LLM_MODEL", DEFAULT_LLM_MODEL).strip() or DEFAULT_LLM_MODEL,
        database_path=db_path,
    )


def is_valid_api_key(key: Optional[str]) -> bool:
    """Return True if an API key is non-empty and not a placeholder."""
    if not key:
        return False
    cleaned = key.strip()
    if not cleaned:
        return False
    placeholders = {"your_api_key_here", "replace_me", "api_key", "none"}
    return cleaned.lower() not in placeholders and len(cleaned) >= 10


def resolve_api_key(session_override: Optional[str] = None) -> str:
    """Resolve the active Gemini API key from session override or environment."""
    if session_override and is_valid_api_key(session_override):
        return session_override.strip()
    cfg = load_config()
    if is_valid_api_key(cfg.gemini_api_key):
        return cfg.gemini_api_key
    return ""
