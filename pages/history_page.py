"""History page: browse, search, open, and delete saved lectures."""

from __future__ import annotations

from html import escape

import streamlit as st

from modules.database import DatabaseError, delete_lecture, list_lectures
from modules.ui_helpers import load_record_into_session, render_badge


def render_history_page() -> None:
    """Render searchable SQLite lecture history with safe delete confirmation."""
    st.markdown("## Lecture History")
    st.caption("Browse, search, reopen, or delete previously transcribed lectures.")

    search_query = st.text_input(
        "Search history by title, filename, language, or transcript keywords",
        placeholder="e.g. Neural Networks, Kannada, lecture_01...",
    )

    try:
        records = list_lectures(search_query=search_query, limit=100)
    except DatabaseError as exc:
        st.error(str(exc))
        return

    if not records:
        st.info("No matching lecture records found.")
        return

    for rec in records:
        badges = render_badge(rec.detected_language)
        if rec.notes_json:
            badges += render_badge("Notes", "green")
        if rec.quiz_json:
            badges += render_badge("Quiz", "amber")

        preview = (rec.transcript[:180] + "...") if len(rec.transcript) > 180 else rec.transcript

        col_main, col_actions = st.columns([3.5, 1.5])
        with col_main:
            st.markdown(
                f"""
                <div class="vn-card">
                    <div style="font-weight:700;font-size:1.05rem;color:#F8FAFC;">{escape(rec.lecture_title)}</div>
                    <div style="font-size:0.83rem;color:#94A3B8;margin:0.2rem 0 0.45rem 0;">
                        File: {escape(rec.uploaded_filename)} &nbsp;•&nbsp; Saved: {escape(rec.created_at)}
                    </div>
                    <div style="margin-bottom:0.45rem;">{badges}</div>
                    <div style="font-size:0.88rem;color:#CBD5E1;">{escape(preview)}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        with col_actions:
            st.write("")
            if st.button("Open Notes", key=f"hist_open_notes_{rec.id}", use_container_width=True):
                load_record_into_session(rec)
                st.session_state.nav_page = "My Notes" if rec.notes_json else "New Transcription"
                st.rerun()

            if rec.quiz_json:
                if st.button("Open Quiz", key=f"hist_open_quiz_{rec.id}", use_container_width=True):
                    load_record_into_session(rec)
                    st.session_state.nav_page = "Quiz Generator"
                    st.rerun()

            if st.session_state.get("confirm_delete_id") == rec.id:
                st.warning("Delete this lecture?")
                c_yes, c_no = st.columns(2)
                with c_yes:
                    if st.button("Confirm", key=f"hist_del_yes_{rec.id}", type="primary", use_container_width=True):
                        try:
                            delete_lecture(rec.id)
                            if st.session_state.get("active_lecture_id") == rec.id:
                                st.session_state.active_lecture_id = None
                            st.session_state.confirm_delete_id = None
                            st.rerun()
                        except DatabaseError as exc:
                            st.error(str(exc))
                with c_no:
                    if st.button("Cancel", key=f"hist_del_no_{rec.id}", use_container_width=True):
                        st.session_state.confirm_delete_id = None
                        st.rerun()
            else:
                if st.button("Delete", key=f"hist_del_{rec.id}", use_container_width=True):
                    st.session_state.confirm_delete_id = rec.id
                    st.rerun()
