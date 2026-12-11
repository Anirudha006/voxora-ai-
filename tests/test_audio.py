"""Tests for audio validation, chunking, and configuration loading."""

from __future__ import annotations

import io
import wave

import pytest

from config import is_valid_api_key, load_config
from modules.audio_processor import (
    AudioValidationError,
    prepare_audio_chunks,
    validate_audio,
)


def _make_wav_bytes(duration_seconds: float = 1.0, sample_rate: int = 8000) -> bytes:
    buf = io.BytesIO()
    nframes = int(duration_seconds * sample_rate)
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * nframes)
    return buf.getvalue()


def test_config_loading_and_key_validation(monkeypatch):
    monkeypatch.setenv("MAX_UPLOAD_MB", "42")
    monkeypatch.setenv("GEMINI_API_KEY", "your_api_key_here")
    cfg = load_config()
    assert cfg.max_upload_mb == 42
    assert cfg.max_upload_bytes == 42 * 1024 * 1024
    assert not is_valid_api_key(cfg.gemini_api_key)
    assert is_valid_api_key("AIzaSyDummyValidKey12345")


def test_validate_audio_valid_wav():
    wav_bytes = _make_wav_bytes(1.5)
    meta = validate_audio(wav_bytes, "lecture.wav", max_upload_bytes=10 * 1024 * 1024)
    assert meta.extension == ".wav"
    assert meta.mime_type == "audio/wav"
    assert meta.duration_seconds is not None
    assert abs(meta.duration_seconds - 1.5) < 0.05


def test_validate_audio_rejects_empty():
    with pytest.raises(AudioValidationError, match="empty"):
        validate_audio(b"", "empty.wav", max_upload_bytes=1024 * 1024)


def test_validate_audio_rejects_oversized():
    wav_bytes = _make_wav_bytes(1.0)
    with pytest.raises(AudioValidationError, match="exceeds"):
        validate_audio(wav_bytes, "big.wav", max_upload_bytes=100)


def test_validate_audio_rejects_unsupported_extension():
    with pytest.raises(AudioValidationError, match="Unsupported format"):
        validate_audio(b"123456789012345", "notes.ogg", max_upload_bytes=1024 * 1024)


def test_validate_audio_rejects_corrupted_header():
    with pytest.raises(AudioValidationError, match="corrupted"):
        validate_audio(b"NOT_A_WAV_FILE_DATA_HERE", "fake.wav", max_upload_bytes=1024 * 1024)


def test_prepare_wav_chunks_splits_long_audio():
    wav_bytes = _make_wav_bytes(duration_seconds=5.0, sample_rate=8000)
    meta = validate_audio(wav_bytes, "long.wav", max_upload_bytes=10 * 1024 * 1024)
    chunks = prepare_audio_chunks(wav_bytes, meta, chunk_duration_seconds=2)
    assert len(chunks) == 3
    assert chunks[0].start_offset_seconds == 0.0
    assert abs(chunks[1].start_offset_seconds - 2.0) < 0.05
    assert abs(chunks[2].start_offset_seconds - 4.0) < 0.05
    assert all(c.total_chunks == 3 for c in chunks)
