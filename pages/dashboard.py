"""Dashboard page for VoiceNotes AI."""

from __future__ import annotations

from html import escape

import streamlit as st

from config import SUPPORTED_AUDIO_EXTENSIONS, load_config, resolve_api_key
from modules.database import DatabaseError, get_dashboard_stats, list_lectures
from modules.ui_helpers import (
    get_active_api_key,
    load_record_into_session,
    render_badge,
    render_metric_card,
)


def render_dashboard() -> None:
    """Render the main VoiceNotes AI dashboard."""
    cfg = load_config()
    api_ready = bool(resolve_api_key(get_active_api_key()))

    st.markdown(
        """
        <div class="vn-hero">
            <h1>Welcome to VoiceNotes AI</h1>
            <p>Listen. Understand. Learn. — Turn Kannada &amp; English lectures into structured notes, key concepts, and interactive quizzes.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not api_ready:
        st.warning(
            "Gemini API key is not configured yet. Add `GEMINI_API_KEY` to your `.env` file "
            "or enter it in **Settings** before transcribing."
        )

    # Metrics row
    try:
        stats = get_dashboard_stats()
    except DatabaseError as exc:
        st.error(str(exc))
        return

    c1, c2, c3 = st.columns(3)
    with c1:
        render_metric_card(
            "Total Transcriptions",
            stats.total_transcriptions,
            "Saved lecture recordings",
        )
    with c2:
        render_metric_card(
            "Total Notes Generated",
            stats.total_notes,
            "Structured study guides",
        )
    with c3:
        render_metric_card(
            "Total Quizzes Generated",
            stats.total_quizzes,
            "Interactive MCQ assessments",
        )

    st.markdown("### Quick Start")
    up_col, rec_col = st.columns(2, gap="large")

    with up_col:
        st.markdown(
            """
            <div class="vn-card">
                <h4 style="margin-top:0;color:#0F172A;">Upload Lecture Audio</h4>
                <p style="color:#475569;font-size:0.9rem;margin-bottom:0.5rem;">
                    Drag and drop MP3, WAV, M4A, or MP4 audio tracks (up to {max_mb} MB).
                </p>
            </div>
            """.format(max_mb=cfg.max_upload_mb),
            unsafe_allow_html=True,
        )
        uploaded = st.file_uploader(
            "Drop audio file here",
            type=[ext.lstrip(".") for ext in SUPPORTED_AUDIO_EXTENSIONS],
            key="dash_uploader",
            label_visibility="collapsed",
        )
        if uploaded is not None:
            st.audio(uploaded.getvalue())
            if st.button("Open in Transcription Studio →", key="dash_use_upload", type="primary", use_container_width=True):
                st.session_state.audio_bytes = uploaded.getvalue()
                st.session_state.uploaded_filename = uploaded.name
                st.session_state.audio_mime = uploaded.type or "audio/mpeg"
                st.session_state.nav_page = "New Transcription"
                st.rerun()

    with rec_col:
        st.markdown(
            """
            <div class="vn-card">
                <h4 style="margin-top:0;color:#0F172A;">Record Audio</h4>
                <p style="color:#475569;font-size:0.9rem;margin-bottom:0.5rem;">
                    Capture live lecture audio directly from your microphone in Kannada or English.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        recorded = st.audio_input("Record lecture audio", key="dash_mic", label_visibility="collapsed")
        if recorded is not None:
            rec_bytes = recorded.getvalue()
            st.audio(rec_bytes, format="audio/wav")
            if st.button("Transcribe Recording →", key="dash_use_mic", type="primary", use_container_width=True):
                st.session_state.audio_bytes = rec_bytes
                st.session_state.uploaded_filename = "mic_recording.wav"
                st.session_state.audio_mime = "audio/wav"
                st.session_state.nav_page = "New Transcription"
                st.rerun()

    st.markdown("### Recent Lecture History")
    try:
        recent = list_lectures(limit=5)
    except DatabaseError as exc:
        st.error(str(exc))
        return

    if not recent:
        st.info("No lectures saved yet. Upload or record an audio lecture to get started.")
        return

    for rec in recent:
        badges = render_badge(rec.detected_language)
        if rec.notes_json:
            badges += render_badge("Notes Ready", "green")
        if rec.quiz_json:
            badges += render_badge("Quiz Ready", "amber")

        col_info, col_btn = st.columns([4, 1])
        with col_info:
            st.markdown(
                f"""
                <div class="vn-card">
                    <div style="font-weight:600;font-size:1.05rem;color:#0F172A;">{escape(rec.lecture_title)}</div>
                    <div style="font-size:0.84rem;color:#64748B;margin:0.2rem 0 0.5rem 0;">
                        File: {escape(rec.uploaded_filename)} &nbsp;•&nbsp; {escape(rec.created_at)}
                    </div>
                    <div>{badges}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with col_btn:
            st.write("")
            if st.button("Open", key=f"dash_open_{rec.id}", use_container_width=True):
                load_record_into_session(rec)
                st.session_state.nav_page = "My Notes" if rec.notes_json else "New Transcription"
                st.rerun()
