"""New Transcription page: audio upload/recording, Gemini STT, and transcript editor."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from config import SUPPORTED_AUDIO_EXTENSIONS, load_config
from modules.audio_processor import (
    AudioProcessingError,
    AudioValidationError,
    prepare_audio_chunks,
    validate_audio,
)
from modules.database import DatabaseError, save_lecture, update_lecture
from modules.keyword_extractor import KeywordExtractionError, extract_keywords_and_definitions
from modules.pdf_generator import generate_transcript_txt
from modules.summarizer import SummarizerError, generate_lecture_notes
from modules.transcription import TranscriptionError, transcribe_audio_chunks
from modules.ui_helpers import get_active_api_key, render_badge


_LANGUAGE_OPTIONS = {
    "Auto-detect (Kannada / English / Mixed)": "auto",
    "Kannada (kn-IN)": "kn-IN",
    "English - India (en-IN)": "en-IN",
    "English - US (en-US)": "en-US",
    "Kannada + English Mixed": "kn+en",
}


def render_transcription_page() -> None:
    """Render audio input, transcription controls, and editable transcript workspace."""
    cfg = load_config()
    st.markdown("## New Transcription")
    st.caption(
        f"Supports MP3, WAV, M4A, and MP4 audio tracks (max {cfg.max_upload_mb} MB). "
        "Long recordings are automatically split into sequential chunks."
    )

    tab_upload, tab_record = st.tabs(["Upload Audio File", "Record via Microphone"])

    with tab_upload:
        uploaded = st.file_uploader(
            "Drag and drop or browse an audio file",
            type=[ext.lstrip(".") for ext in SUPPORTED_AUDIO_EXTENSIONS],
            key="trans_uploader",
        )
        if uploaded is not None:
            st.session_state.audio_bytes = uploaded.getvalue()
            st.session_state.uploaded_filename = uploaded.name
            st.session_state.audio_mime = uploaded.type or "audio/mpeg"

    with tab_record:
        recorded = st.audio_input("Click the microphone to record lecture audio", key="trans_mic")
        if recorded is not None:
            st.session_state.audio_bytes = recorded.getvalue()
            st.session_state.uploaded_filename = "mic_recording.wav"
            st.session_state.audio_mime = "audio/wav"

    audio_bytes = st.session_state.get("audio_bytes")
    filename = st.session_state.get("uploaded_filename") or "lecture_audio.wav"

    if audio_bytes:
        st.markdown("#### Audio Preview")
        st.audio(audio_bytes, format=st.session_state.get("audio_mime", "audio/wav"))

        try:
            meta = validate_audio(audio_bytes, filename, cfg.max_upload_bytes)
            dur_label = f"{meta.duration_seconds:.1f}s" if meta.duration_seconds else "Unknown"
            size_mb = meta.size_bytes / (1024 * 1024)
            st.markdown(
                render_badge(f"File: {meta.filename}")
                + render_badge(f"Size: {size_mb:.2f} MB")
                + render_badge(f"Duration: {dur_label}"),
                unsafe_allow_html=True,
            )
        except AudioValidationError as exc:
            st.error(str(exc))
            meta = None

        if meta is not None:
            opt1, opt2 = st.columns([2, 1])
            with opt1:
                lang_label = st.selectbox(
                    "Spoken Language",
                    options=list(_LANGUAGE_OPTIONS.keys()),
                    index=0,
                )
            with opt2:
                st.write("")
                st.write("")
                include_timestamps = st.checkbox(
                    "Word-level timestamps",
                    value=False,
                    help="Uses verbatim mode to return word-level start/end timestamps.",
                )

            if st.button("Transcribe Lecture", type="primary", use_container_width=True):
                with st.status("Processing audio & transcribing with Gemini...", expanded=True) as status:
                    try:
                        status.write("Preparing sequential audio chunks...")
                        chunks = prepare_audio_chunks(audio_bytes, meta)
                        status.write(
                            f"Transcribing {len(chunks)} audio segment(s) with Gemini..."
                        )
                        result = transcribe_audio_chunks(
                            chunks,
                            api_key=get_active_api_key(),
                            language_mode=_LANGUAGE_OPTIONS[lang_label],
                            include_word_timestamps=include_timestamps,
                        )

                        st.session_state.transcript = result.text
                        st.session_state.detected_language = result.detected_language
                        st.session_state.transcription_duration = result.duration_seconds
                        st.session_state.transcription_model_used = result.model_used
                        st.session_state.fallback_notice = result.fallback_notice
                        st.session_state.word_timestamps = result.word_timestamps
                        st.session_state.lecture_title = Path(filename).stem.replace("_", " ").title()
                        st.session_state.notes = None
                        st.session_state.keywords = None
                        st.session_state.quiz = None
                        st.session_state.quiz_answers = {}
                        st.session_state.quiz_submitted = False

                        lecture_id = save_lecture(
                            lecture_title=st.session_state.lecture_title,
                            uploaded_filename=filename,
                            transcript=result.text,
                            detected_language=result.detected_language,
                        )
                        st.session_state.active_lecture_id = lecture_id
                        status.update(label="Transcription complete!", state="complete", expanded=False)
                    except (AudioProcessingError, TranscriptionError, DatabaseError) as exc:
                        status.update(label="Transcription failed", state="error", expanded=True)
                        st.error(str(exc))

    if st.session_state.get("fallback_notice"):
        st.info(st.session_state.fallback_notice)

    if st.session_state.get("transcript"):
        st.divider()
        st.markdown("### Transcript Workspace")

        meta_badges = render_badge(
            f"Detected Language: {st.session_state.detected_language}", "green"
        )
        if st.session_state.get("transcription_duration"):
            meta_badges += render_badge(
                f"Processing Time: {st.session_state.transcription_duration:.2f}s"
            )
        if st.session_state.get("transcription_model_used"):
            meta_badges += render_badge(f"Model: {st.session_state.transcription_model_used}")
        st.markdown(meta_badges, unsafe_allow_html=True)

        title_input = st.text_input(
            "Lecture Title",
            value=st.session_state.lecture_title,
            key="trans_title_input",
        )
        edited_transcript = st.text_area(
            "Edit Transcript (changes are preserved for notes, quiz, and exports)",
            value=st.session_state.transcript,
            height=300,
            key="trans_editor_area",
        )

        c_save, c_txt, c_notes = st.columns(3)
        with c_save:
            if st.button("Save Transcript Edits", use_container_width=True):
                st.session_state.lecture_title = title_input.strip() or "Untitled Lecture"
                st.session_state.transcript = edited_transcript
                try:
                    if st.session_state.active_lecture_id:
                        update_lecture(
                            st.session_state.active_lecture_id,
                            lecture_title=st.session_state.lecture_title,
                            transcript=edited_transcript,
                        )
                    else:
                        st.session_state.active_lecture_id = save_lecture(
                            lecture_title=st.session_state.lecture_title,
                            uploaded_filename=filename,
                            transcript=edited_transcript,
                            detected_language=st.session_state.detected_language or "Unknown",
                        )
                    st.success("Transcript saved to history.")
                except DatabaseError as exc:
                    st.error(str(exc))

        with c_txt:
            txt_bytes = generate_transcript_txt(
                transcript=edited_transcript,
                title=title_input,
                language=st.session_state.detected_language or "Auto-detected",
            )
            st.download_button(
                "Download Transcript (.txt)",
                data=txt_bytes,
                file_name=f"{Path(filename).stem}_transcript.txt",
                mime="text/plain",
                use_container_width=True,
            )

        with c_notes:
            if st.button("Generate Notes & Keywords →", type="primary", use_container_width=True):
                st.session_state.lecture_title = title_input.strip() or "Untitled Lecture"
                st.session_state.transcript = edited_transcript
                with st.spinner("Generating structured lecture notes & extracting concepts..."):
                    try:
                        notes = generate_lecture_notes(
                            edited_transcript,
                            summary_length=st.session_state.summary_length,
                            language_label=st.session_state.detected_language or "Auto-detected",
                            api_key=get_active_api_key(),
                        )
                        keywords = extract_keywords_and_definitions(
                            edited_transcript,
                            notes_context=notes.short_overview,
                            api_key=get_active_api_key(),
                        )
                        st.session_state.notes = notes
                        st.session_state.keywords = keywords
                        st.session_state.lecture_title = notes.lecture_title
                        if st.session_state.active_lecture_id:
                            update_lecture(
                                st.session_state.active_lecture_id,
                                lecture_title=notes.lecture_title,
                                transcript=edited_transcript,
                                notes_json=notes.model_dump_json(),
                                keywords_json=keywords.model_dump_json(),
                            )
                        st.session_state.nav_page = "My Notes"
                        st.rerun()
                    except (SummarizerError, KeywordExtractionError, DatabaseError) as exc:
                        st.error(str(exc))

        timestamps = st.session_state.get("word_timestamps") or []
        if timestamps:
            with st.expander(f"Word-Level Timestamps ({len(timestamps)} words)"):
                preview = timestamps[:250]
                lines = [
                    f"`[{w.start_seconds:.2f}s - {w.end_seconds:.2f}s]` {w.word}"
                    for w in preview
                ]
                st.markdown("  ".join(lines))
                if len(timestamps) > 250:
                    st.caption(f"Showing first 250 of {len(timestamps)} words.")
