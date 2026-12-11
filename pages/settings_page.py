"""Settings page: runtime API key configuration, model info, and session controls."""

from __future__ import annotations

import streamlit as st

from config import is_valid_api_key, load_config, resolve_api_key
from modules.ui_helpers import get_active_api_key, render_badge


def render_settings_page() -> None:
    """Render application settings and API key status without exposing secrets."""
    cfg = load_config()
    st.markdown("## Settings")
    st.caption("Manage your Gemini API key for the current session and inspect active configuration.")

    active_key = resolve_api_key(get_active_api_key())
    env_configured = is_valid_api_key(cfg.gemini_api_key)
    session_override = bool(st.session_state.get("api_key_override"))

    status_badge = (
        render_badge("API Key: Configured", "green")
        if active_key
        else render_badge("API Key: Missing", "amber")
    )
    source_label = (
        "Session Override"
        if session_override
        else (".env / Environment Variable" if env_configured else "Not Set")
    )
    st.markdown(status_badge + render_badge(f"Source: {source_label}"), unsafe_allow_html=True)

    with st.form("settings_api_form"):
        new_key = st.text_input(
            "Session Gemini API Key Override (stored in memory only, never saved to database)",
            type="password",
            placeholder="Paste your GEMINI_API_KEY to override .env for this session",
        )
        col_apply, col_clear = st.columns(2)
        with col_apply:
            submitted = st.form_submit_button("Apply Session Key", type="primary", use_container_width=True)
        with col_clear:
            cleared = st.form_submit_button("Clear Session Override", use_container_width=True)

        if submitted:
            if is_valid_api_key(new_key):
                st.session_state.api_key_override = new_key.strip()
                st.success("Session API key updated in memory.")
                st.rerun()
            else:
                st.error("Please enter a valid Gemini API key (at least 10 characters, non-placeholder).")
        elif cleared:
            st.session_state.api_key_override = ""
            st.info("Session API key override cleared.")
            st.rerun()

    st.divider()
    st.markdown("### Active Configuration")
    st.markdown(
        f"""
        <div class="vn-card">
            <div><strong>Primary Transcription Model:</strong> <code>{cfg.transcription_model}</code></div>
            <div><strong>Fallback Transcription Model:</strong> <code>{cfg.fallback_transcription_model}</code></div>
            <div><strong>LLM Reasoning Model:</strong> <code>{cfg.llm_model}</code></div>
            <div><strong>Max Upload Size:</strong> <code>{cfg.max_upload_mb} MB</code></div>
            <div><strong>Local History Database:</strong> <code>{cfg.database_path.name}</code></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("### Workspace")
    if st.button("Clear Current Lecture Workspace", use_container_width=False):
        for key in (
            "active_lecture_id",
            "audio_bytes",
            "uploaded_filename",
            "transcript",
            "detected_language",
            "transcription_duration",
            "transcription_model_used",
            "fallback_notice",
            "word_timestamps",
            "notes",
            "keywords",
            "quiz",
            "quiz_answers",
            "quiz_submitted",
        ):
            st.session_state[key] = None if key in ("notes", "keywords", "quiz", "audio_bytes", "active_lecture_id") else ""
        st.session_state.lecture_title = "Untitled Lecture"
        st.session_state.word_timestamps = []
        st.session_state.quiz_answers = {}
        st.session_state.quiz_submitted = False
        st.success("Workspace cleared.")
