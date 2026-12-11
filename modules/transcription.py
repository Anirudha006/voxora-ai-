"""Speech-to-text transcription engine using Gemini 3.5 Transcribe with fallback."""

from __future__ import annotations

import base64
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from pydantic import BaseModel, Field

from config import INLINE_AUDIO_LIMIT_BYTES, load_config
from modules.audio_processor import AudioChunk
from modules.gemini_client import GeminiAPIError, call_with_retry, get_gemini_client


class TranscriptionError(Exception):
    """Raised when speech-to-text transcription fails."""


@dataclass
class WordTimestamp:
    """Word-level timing information."""

    word: str
    start_seconds: float
    end_seconds: float


@dataclass
class TranscriptionResult:
    """Complete transcription output."""

    text: str
    detected_language: str
    model_used: str
    duration_seconds: float
    word_timestamps: List[WordTimestamp] = field(default_factory=list)
    fallback_used: bool = False
    fallback_notice: str = ""


class _FallbackSegment(BaseModel):
    start_time: str = Field(description="Timestamp in MM:SS format")
    text: str = Field(description="Transcribed segment text")


class _FallbackTranscriptSchema(BaseModel):
    detected_language: str = Field(
        description="Detected language(s), e.g. 'Kannada', 'English', or 'Kannada + English'"
    )
    transcript: str = Field(
        description="Complete punctuated transcript preserving technical terms and original script"
    )
    segments: List[_FallbackSegment] = Field(default_factory=list)


def detect_transcript_language(text: str, language_hint: str = "auto") -> str:
    """Identify whether transcript text is Kannada, English, or code-mixed."""
    if not text or not text.strip():
        return "Unknown"

    kannada_chars = sum(1 for ch in text if "\u0C80" <= ch <= "\u0CFF")
    latin_chars = sum(1 for ch in text if ("a" <= ch.lower() <= "z"))
    total_alpha = kannada_chars + latin_chars

    if total_alpha == 0:
        if language_hint == "kn-IN":
            return "Kannada (kn-IN)"
        if language_hint.startswith("en"):
            return f"English ({language_hint})"
        return "Unknown"

    kn_ratio = kannada_chars / total_alpha
    en_ratio = latin_chars / total_alpha

    if kn_ratio >= 0.12 and en_ratio >= 0.12:
        return "Kannada + English (Mixed)"
    if kn_ratio > 0.5:
        return "Kannada (kn-IN)"
    if en_ratio > 0.5:
        return "English"
    return "Kannada + English (Mixed)"


def _parse_offset_seconds(offset_val: object, base_offset: float) -> float:
    """Parse duration strings like '1.25s' or numeric seconds into float."""
    if offset_val is None:
        return base_offset
    if isinstance(offset_val, (int, float)):
        return base_offset + float(offset_val)
    raw = str(offset_val).strip().rstrip("s")
    try:
        return base_offset + float(raw)
    except ValueError:
        return base_offset


def _extract_word_timestamps(response: object, base_offset: float) -> List[WordTimestamp]:
    """Extract word_info annotations from an Interaction response if present."""
    timestamps: List[WordTimestamp] = []
    steps = getattr(response, "steps", None) or []
    for step in steps:
        if getattr(step, "type", None) != "model_output":
            continue
        contents = getattr(step, "content", None) or []
        for item in contents:
            if getattr(item, "type", None) == "word_info":
                word = getattr(item, "text", None) or ""
                if not word:
                    continue
                start_s = _parse_offset_seconds(getattr(item, "start_offset", None), base_offset)
                end_s = _parse_offset_seconds(getattr(item, "end_offset", None), base_offset)
                timestamps.append(
                    WordTimestamp(word=word, start_seconds=start_s, end_seconds=end_s)
                )
    return timestamps


def _build_audio_input(client: object, chunk: AudioChunk) -> tuple[dict, Optional[str]]:
    """Build inline base64 or Files API audio content block. Returns (content_dict, uploaded_file_name)."""
    if len(chunk.data) <= INLINE_AUDIO_LIMIT_BYTES:
        encoded = base64.b64encode(chunk.data).decode("utf-8")
        return (
            {
                "type": "audio",
                "data": encoded,
                "mime_type": chunk.mime_type,
            },
            None,
        )

    with tempfile.NamedTemporaryFile(suffix=chunk.extension, delete=False) as tmp:
        tmp.write(chunk.data)
        tmp_path = Path(tmp.name)

    try:
        uploaded = call_with_retry(
            lambda: client.files.upload(file=str(tmp_path), config={"mime_type": chunk.mime_type})
        )
        return (
            {
                "type": "audio",
                "uri": uploaded.uri,
                "mime_type": getattr(uploaded, "mime_type", None) or chunk.mime_type,
            },
            getattr(uploaded, "name", None),
        )
    finally:
        tmp_path.unlink(missing_ok=True)


def _cleanup_uploaded_file(client: object, file_name: Optional[str]) -> None:
    if not file_name:
        return
    try:
        client.files.delete(name=file_name)
    except Exception:
        pass


def _transcribe_chunk_primary(
    client: object,
    model: str,
    chunk: AudioChunk,
    language_codes: List[str],
    include_word_timestamps: bool,
) -> tuple[str, List[WordTimestamp]]:
    """Transcribe one chunk using gemini-3.5-transcribe."""
    audio_block, uploaded_name = _build_audio_input(client, chunk)
    try:
        if include_word_timestamps:
            mode_cfg: object = {
                "type": "verbatim",
                "timestamp_granularities": ["word"],
            }
        else:
            mode_cfg = "smart"

        trans_cfg: dict = {"mode": mode_cfg}
        if language_codes:
            trans_cfg["language_codes"] = language_codes

        response = call_with_retry(
            lambda: client.interactions.create(
                model=model,
                input=[audio_block],
                generation_config={"transcription_config": trans_cfg},
            )
        )
        text = (getattr(response, "output_text", None) or "").strip()
        words = _extract_word_timestamps(response, chunk.start_offset_seconds)
        return text, words
    finally:
        _cleanup_uploaded_file(client, uploaded_name)


def _transcribe_chunk_fallback(
    client: object,
    model: str,
    chunk: AudioChunk,
    language_hint: str,
) -> tuple[str, str]:
    """Fallback audio transcription using Gemini multimodal model (e.g., gemini-4-hydrogen)."""
    audio_block, uploaded_name = _build_audio_input(client, chunk)
    lang_instruction = (
        "Auto-detect the spoken language (Kannada, English, or Kannada-English code-mixed)."
        if language_hint == "auto"
        else f"The primary spoken language hint is '{language_hint}', though code-switching may occur."
    )
    prompt = (
        "Transcribe the attached lecture audio accurately into well-punctuated paragraphs. "
        f"{lang_instruction} Preserve Kannada script for Kannada speech, English for English speech, "
        "and keep all technical terminology intact. Do not invent or summarize content; transcribe what is spoken."
    )
    try:
        response = call_with_retry(
            lambda: client.interactions.create(
                model=model,
                input=[{"type": "text", "text": prompt}, audio_block],
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": _FallbackTranscriptSchema.model_json_schema(),
                },
            )
        )
        raw_text = (getattr(response, "output_text", None) or "").strip()
        if not raw_text:
            raise TranscriptionError("Fallback transcription model returned an empty response.")
        parsed = _FallbackTranscriptSchema.model_validate_json(raw_text)
        return parsed.transcript.strip(), parsed.detected_language.strip()
    finally:
        _cleanup_uploaded_file(client, uploaded_name)


def transcribe_audio_chunks(
    chunks: List[AudioChunk],
    *,
    api_key: Optional[str] = None,
    language_mode: str = "auto",
    include_word_timestamps: bool = False,
) -> TranscriptionResult:
    """Transcribe one or more sequential audio chunks into a unified transcript.

    Uses ``gemini-3.5-transcribe`` by default. If unavailable to the configured
    account, automatically falls back to ``gemini-4-hydrogen`` with a clear notice.
    """
    if not chunks:
        raise TranscriptionError("No audio chunks provided for transcription.")

    cfg = load_config()
    try:
        client = get_gemini_client(api_key)
    except GeminiAPIError as exc:
        raise TranscriptionError(str(exc)) from exc

    language_codes: List[str] = []
    if language_mode == "kn-IN":
        language_codes = ["kn-IN"]
    elif language_mode == "en-IN":
        language_codes = ["en-IN"]
    elif language_mode == "en-US":
        language_codes = ["en-US"]
    elif language_mode == "kn+en":
        language_codes = ["kn-IN", "en-IN"]

    started = time.perf_counter()
    transcript_parts: List[str] = []
    all_words: List[WordTimestamp] = []
    fallback_used = False
    fallback_notice = ""
    detected_langs: List[str] = []
    model_used = cfg.transcription_model

    for chunk in chunks:
        if not fallback_used:
            try:
                text, words = _transcribe_chunk_primary(
                    client=client,
                    model=cfg.transcription_model,
                    chunk=chunk,
                    language_codes=language_codes,
                    include_word_timestamps=include_word_timestamps,
                )
                if text:
                    transcript_parts.append(text)
                all_words.extend(words)
                continue
            except GeminiAPIError as exc:
                if exc.is_model_unavailable:
                    fallback_used = True
                    model_used = cfg.fallback_transcription_model
                    fallback_notice = (
                        f"Primary transcription model '{cfg.transcription_model}' is unavailable for this "
                        f"API key/account. Automatically switched to supported multimodal model "
                        f"'{cfg.fallback_transcription_model}'."
                    )
                else:
                    raise TranscriptionError(str(exc)) from exc

        # Fallback path
        try:
            text, lang_label = _transcribe_chunk_fallback(
                client=client,
                model=cfg.fallback_transcription_model,
                chunk=chunk,
                language_hint=language_mode,
            )
            if text:
                transcript_parts.append(text)
            if lang_label:
                detected_langs.append(lang_label)
        except GeminiAPIError as exc:
            raise TranscriptionError(str(exc)) from exc

    full_transcript = "\n\n".join(part for part in transcript_parts if part).strip()
    if not full_transcript:
        raise TranscriptionError(
            "Transcription completed but no speech was detected in the audio recording."
        )

    detected_language = (
        detected_langs[0]
        if detected_langs
        else detect_transcript_language(full_transcript, language_hint=language_mode)
    )
    elapsed = time.perf_counter() - started

    return TranscriptionResult(
        text=full_transcript,
        detected_language=detected_language,
        model_used=model_used,
        duration_seconds=elapsed,
        word_timestamps=all_words,
        fallback_used=fallback_used,
        fallback_notice=fallback_notice,
    )
