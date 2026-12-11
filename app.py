"""VoiceNotes AI — Multilingual AI Lecture Assistant (Streamlit Entry Point)."""

from __future__ import annotations

import streamlit as st

from config import LOGO_PATH
from modules.ui_helpers import NAV_ITEMS, init_session_state, inject_custom_css
from pages.dashboard import render_dashboard
from pages.history_page import render_history_page
from pages.notes_page import render_notes_page
from pages.quiz_page import render_quiz_page
from pages.settings_page import render_settings_page
from pages.transcription_page import render_transcription_page

st.set_page_config(
    page_title="VoiceNotes AI — Listen. Understand. Learn.",
    page_icon=str(LOGO_PATH) if LOGO_PATH.exists() else None,
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_custom_css()
init_session_state()

with st.sidebar:
    if LOGO_PATH.exists():
        col_logo, col_brand = st.columns([1, 3])
        with col_logo:
            st.image(str(LOGO_PATH), width=48)
        with col_brand:
            st.markdown(
                "<div style='font-size:1.25rem;font-weight:700;color:#0F172A;line-height:1.2;'>VoiceNotes AI</div>"
                "<div style='font-size:0.78rem;color:#64748B;'>Listen. Understand. Learn.</div>",
                unsafe_allow_html=True,
            )
    else:
        st.markdown("### VoiceNotes AI")
        st.caption("Listen. Understand. Learn.")

    st.divider()

    selected = st.radio(
        "Navigation",
        options=NAV_ITEMS,
        index=NAV_ITEMS.index(st.session_state.nav_page)
        if st.session_state.nav_page in NAV_ITEMS
        else 0,
        label_visibility="collapsed",
    )
    if selected != st.session_state.nav_page:
        st.session_state.nav_page = selected
        st.rerun()

    st.divider()
    if st.session_state.get("transcript"):
        st.caption("Active Lecture")
        st.markdown(f"**{st.session_state.get('lecture_title', 'Untitled Lecture')}**")
        if st.session_state.get("detected_language"):
            st.caption(f"Language: {st.session_state.detected_language}")

PAGE_ROUTER = {
    "Dashboard": render_dashboard,
    "New Transcription": render_transcription_page,
    "My Notes": render_notes_page,
    "Quiz Generator": render_quiz_page,
    "History": render_history_page,
    "Settings": render_settings_page,
}

PAGE_ROUTER.get(st.session_state.nav_page, render_dashboard)()
