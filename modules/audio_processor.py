"""Audio validation, metadata inspection, and chunking utilities."""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import tempfile
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from config import AUDIO_MIME_TYPES, MAX_CHUNK_DURATION_SECONDS, SUPPORTED_AUDIO_EXTENSIONS


class AudioValidationError(Exception):
    """Raised when an uploaded or recorded audio file is invalid or unsupported."""


class AudioProcessingError(Exception):
    """Raised when audio inspection or chunking fails."""


@dataclass
class AudioMetadata:
    """Validated metadata for an audio file."""

    filename: str
    extension: str
    mime_type: str
    size_bytes: int
    duration_seconds: Optional[float]


@dataclass
class AudioChunk:
    """A single audio segment ready for transcription."""

    data: bytes
    mime_type: str
    extension: str
    chunk_index: int
    total_chunks: int
    start_offset_seconds: float
    duration_seconds: Optional[float]


def _has_valid_magic_bytes(data: bytes, ext: str) -> bool:
    """Check basic container/frame signatures to reject non-audio or corrupted files."""
    if len(data) < 12:
        return False

    if ext == ".wav":
        return data[:4] == b"RIFF" and data[8:12] == b"WAVE"

    if ext == ".mp3":
        # ID3v2 tag or MPEG audio frame sync (0xFF followed by 0xE0 mask)
        if data[:3] == b"ID3":
            return True
        for i in range(min(len(data) - 1, 4096)):
            if data[i] == 0xFF and (data[i + 1] & 0xE0) == 0xE0:
                return True
        return False

    if ext in (".m4a", ".mp4"):
        # ISO Base Media File Format: 'ftyp' box at offset 4
        return data[4:8] == b"ftyp"

    return False


def _inspect_duration(data: bytes, ext: str) -> Optional[float]:
    """Extract duration in seconds using stdlib wave or mutagen."""
    if ext == ".wav":
        try:
            with wave.open(io.BytesIO(data), "rb") as wf:
                frames = wf.getnframes()
                rate = wf.getframerate()
                if rate > 0:
                    return frames / float(rate)
        except Exception:
            return None

    try:
        import mutagen

        audio = mutagen.File(io.BytesIO(data))
        if audio is not None and getattr(audio, "info", None) is not None:
            length = getattr(audio.info, "length", None)
            if length is not None and length > 0:
                return float(length)
    except Exception:
        return None
    return None


def validate_audio(
    data: bytes,
    filename: str,
    max_upload_bytes: int,
) -> AudioMetadata:
    """Validate audio bytes, extension, size, and container structure."""
    if not data:
        raise AudioValidationError("The audio file is empty. Please upload or record a valid audio clip.")

    if len(data) > max_upload_bytes:
        max_mb = max_upload_bytes / (1024 * 1024)
        actual_mb = len(data) / (1024 * 1024)
        raise AudioValidationError(
            f"File size ({actual_mb:.1f} MB) exceeds the configured limit of {max_mb:.0f} MB."
        )

    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_AUDIO_EXTENSIONS:
        supported = ", ".join(SUPPORTED_AUDIO_EXTENSIONS)
        raise AudioValidationError(
            f"Unsupported format '{ext or 'unknown'}'. Supported formats: {supported}."
        )

    if not _has_valid_magic_bytes(data, ext):
        raise AudioValidationError(
            f"The file '{filename}' appears corrupted or is not a valid {ext.upper()} audio file."
        )

    duration = _inspect_duration(data, ext)
    if ext == ".wav" and (duration is None or duration <= 0):
        raise AudioValidationError("The WAV file has no playable audio frames.")

    return AudioMetadata(
        filename=filename,
        extension=ext,
        mime_type=AUDIO_MIME_TYPES[ext],
        size_bytes=len(data),
        duration_seconds=duration,
    )


def _split_wav_chunks(
    data: bytes,
    chunk_duration_seconds: int,
) -> List[AudioChunk]:
    """Split a WAV file into fixed-duration chunks using Python's wave module."""
    chunks: List[AudioChunk] = []
    with wave.open(io.BytesIO(data), "rb") as src:
        params = src.getparams()
        rate = params.framerate
        total_frames = params.nframes
        frames_per_chunk = int(rate * chunk_duration_seconds)

        if rate <= 0 or total_frames <= 0:
            raise AudioProcessingError("WAV file contains invalid sample rate or zero frames.")

        if total_frames <= frames_per_chunk:
            return [
                AudioChunk(
                    data=data,
                    mime_type="audio/wav",
                    extension=".wav",
                    chunk_index=0,
                    total_chunks=1,
                    start_offset_seconds=0.0,
                    duration_seconds=total_frames / float(rate),
                )
            ]

        raw_segments: List[tuple[bytes, float, float]] = []
        offset_frames = 0
        while offset_frames < total_frames:
            src.setpos(offset_frames)
            frames_data = src.readframes(frames_per_chunk)
            actual_frames = len(frames_data) // (params.sampwidth * params.nchannels)
            if actual_frames == 0:
                break
            buf = io.BytesIO()
            with wave.open(buf, "wb") as dst:
                dst.setparams(params)
                dst.writeframes(frames_data)
            raw_segments.append(
                (
                    buf.getvalue(),
                    offset_frames / float(rate),
                    actual_frames / float(rate),
                )
            )
            offset_frames += actual_frames

        total = len(raw_segments)
        for idx, (seg_bytes, start_sec, dur_sec) in enumerate(raw_segments):
            chunks.append(
                AudioChunk(
                    data=seg_bytes,
                    mime_type="audio/wav",
                    extension=".wav",
                    chunk_index=idx,
                    total_chunks=total,
                    start_offset_seconds=start_sec,
                    duration_seconds=dur_sec,
                )
            )
    return chunks


def _split_with_ffmpeg(
    data: bytes,
    ext: str,
    mime_type: str,
    duration_seconds: float,
    chunk_duration_seconds: int,
) -> List[AudioChunk]:
    """Split compressed audio (MP3/M4A/MP4) using ffmpeg if available."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise AudioProcessingError(
            "This recording exceeds the single-request duration limit and requires 'ffmpeg' "
            "to split compressed audio into chunks. Please install ffmpeg or upload a WAV file."
        )

    chunks: List[AudioChunk] = []
    with tempfile.TemporaryDirectory() as tmpdir:
        in_path = Path(tmpdir) / f"input{ext}"
        in_path.write_bytes(data)

        out_ext = ".mp3" if ext == ".mp3" else ".m4a"
        out_mime = "audio/mp3" if out_ext == ".mp3" else "audio/mp4"
        pattern = str(Path(tmpdir) / f"chunk_%03d{out_ext}")

        cmd = [
            ffmpeg_bin,
            "-y",
            "-i",
            str(in_path),
            "-vn",
            "-f",
            "segment",
            "-segment_time",
            str(chunk_duration_seconds),
            "-c",
            "copy",
            pattern,
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            raise AudioProcessingError(
                f"Failed to split audio with ffmpeg: {proc.stderr.strip()[:200]}"
            )

        chunk_files = sorted(Path(tmpdir).glob(f"chunk_*{out_ext}"))
        if not chunk_files:
            raise AudioProcessingError("Audio splitting produced no output segments.")

        total = len(chunk_files)
        for idx, cf in enumerate(chunk_files):
            seg_bytes = cf.read_bytes()
            start_offset = float(idx * chunk_duration_seconds)
            seg_dur = _inspect_duration(seg_bytes, out_ext)
            chunks.append(
                AudioChunk(
                    data=seg_bytes,
                    mime_type=out_mime,
                    extension=out_ext,
                    chunk_index=idx,
                    total_chunks=total,
                    start_offset_seconds=start_offset,
                    duration_seconds=seg_dur,
                )
            )
    return chunks


def prepare_audio_chunks(
    data: bytes,
    metadata: AudioMetadata,
    chunk_duration_seconds: int = MAX_CHUNK_DURATION_SECONDS,
) -> List[AudioChunk]:
    """Split audio into sequential chunks if it exceeds chunk_duration_seconds."""
    if metadata.extension == ".wav" and metadata.duration_seconds and metadata.duration_seconds > chunk_duration_seconds:
        return _split_wav_chunks(data, chunk_duration_seconds)

    if metadata.duration_seconds and metadata.duration_seconds > chunk_duration_seconds:
        return _split_with_ffmpeg(
            data=data,
            ext=metadata.extension,
            mime_type=metadata.mime_type,
            duration_seconds=metadata.duration_seconds,
            chunk_duration_seconds=chunk_duration_seconds,
        )

    return [
        AudioChunk(
            data=data,
            mime_type=metadata.mime_type,
            extension=metadata.extension,
            chunk_index=0,
            total_chunks=1,
            start_offset_seconds=0.0,
            duration_seconds=metadata.duration_seconds,
        )
    ]
