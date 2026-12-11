"""My Notes page: structured lecture notes, keyword/definition cards, and PDF/TXT export."""

from __future__ import annotations

from html import escape
from pathlib import Path

import streamlit as st

from modules.database import DatabaseError, save_lecture, update_lecture
from modules.keyword_extractor import KeywordExtractionError, extract_keywords_and_definitions
from modules.pdf_generator import (
    PDFGenerationError,
    generate_lecture_notes_pdf,
    generate_transcript_txt,
)
from modules.summarizer import SummarizerError, generate_lecture_notes
from modules.ui_helpers import get_active_api_key, render_badge


def render_notes_page() -> None:
    """Render structured lecture notes, extracted keywords, and export controls."""
    st.markdown("## My Notes")

    transcript = (st.session_state.get("transcript") or "").strip()
    if not transcript:
        st.info(
            "No active lecture transcript found. Upload or record audio in **New Transcription**, "
            "or open a saved lecture from **History**."
        )
        return

    ctrl1, ctrl2, ctrl3 = st.columns([2, 1, 1])
    with ctrl1:
        length_choice = st.select_slider(
            "Summary Length",
            options=["Short", "Medium", "Detailed"],
            value=st.session_state.get("summary_length", "Medium"),
        )
        st.session_state.summary_length = length_choice

    with ctrl2:
        st.write("")
        btn_label = "Regenerate Notes" if st.session_state.get("notes") else "Generate Notes"
        if st.button(btn_label, type="primary", use_container_width=True):
            with st.spinner(f"Generating {length_choice.lower()} structured lecture notes..."):
                try:
                    notes = generate_lecture_notes(
                        transcript,
                        summary_length=length_choice,
                        language_label=st.session_state.detected_language or "Auto-detected",
                        api_key=get_active_api_key(),
                    )
                    keywords = extract_keywords_and_definitions(
                        transcript,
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
                            notes_json=notes.model_dump_json(),
                            keywords_json=keywords.model_dump_json(),
                        )
                    else:
                        st.session_state.active_lecture_id = save_lecture(
                            lecture_title=notes.lecture_title,
                            uploaded_filename=st.session_state.uploaded_filename or "lecture",
                            transcript=transcript,
                            detected_language=st.session_state.detected_language or "Unknown",
                            notes_json=notes.model_dump_json(),
                            keywords_json=keywords.model_dump_json(),
                        )
                    st.success("Structured notes and concepts updated!")
                except (SummarizerError, KeywordExtractionError, DatabaseError) as exc:
                    st.error(str(exc))

    with ctrl3:
        st.write("")
        if st.button("Go to Quiz Generator →", use_container_width=True):
            st.session_state.nav_page = "Quiz Generator"
            st.rerun()

    notes = st.session_state.get("notes")
    keywords = st.session_state.get("keywords")

    if notes is None:
        st.warning("Click **Generate Notes** above to create structured study notes from your transcript.")
        return

    # Export row
    safe_stem = Path(st.session_state.get("uploaded_filename") or "lecture").stem
    exp1, exp2 = st.columns(2)
    with exp1:
        try:
            pdf_bytes = generate_lecture_notes_pdf(
                notes=notes,
                language=st.session_state.detected_language or "Auto-detected",
                keywords=keywords,
                quiz=st.session_state.get("quiz"),
                transcript=transcript,
            )
            st.download_button(
                "Download Full Lecture Notes (PDF)",
                data=pdf_bytes,
                file_name=f"{safe_stem}_notes.pdf",
                mime="application/pdf",
                use_container_width=True,
            )
        except PDFGenerationError as exc:
            st.error(str(exc))

    with exp2:
        txt_bytes = generate_transcript_txt(
            transcript=transcript,
            title=notes.lecture_title,
            language=st.session_state.detected_language or "Auto-detected",
        )
        st.download_button(
            "Download Transcript (TXT)",
            data=txt_bytes,
            file_name=f"{safe_stem}_transcript.txt",
            mime="text/plain",
            use_container_width=True,
        )

    st.divider()

    # Structured Lecture Notes Display (all 9 sections)
    st.markdown(f"### {notes.lecture_title}")
    st.markdown(
        render_badge(st.session_state.detected_language or "Auto-detected", "green")
        + render_badge(f"Depth: {st.session_state.summary_length}"),
        unsafe_allow_html=True,
    )

    st.markdown(
        f"""
        <div class="vn-card">
            <h4 style="margin-top:0;color:#4338CA;">Short Overview</h4>
            <p style="margin-bottom:0;color:#1E293B;">{escape(notes.short_overview)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    col_topics, col_keys = st.columns(2, gap="large")
    with col_topics:
        st.markdown("#### Main Topics")
        for idx, topic in enumerate(notes.main_topics, start=1):
            st.markdown(f"{idx}. **{topic}**")

    with col_keys:
        st.markdown("#### Key Points")
        for kp in notes.key_points:
            st.markdown(f"- {kp}")

    st.markdown("#### Detailed Explanations")
    for sec in notes.detailed_explanations:
        with st.expander(sec.topic, expanded=True):
            st.write(sec.explanation)

    if notes.important_definitions:
        st.markdown("#### Important Definitions")
        d_cols = st.columns(2)
        for idx, item in enumerate(notes.important_definitions):
            with d_cols[idx % 2]:
                st.markdown(
                    f"""
                    <div class="vn-card">
                        <div style="font-weight:700;color:#4338CA;margin-bottom:0.25rem;">{escape(item.term)}</div>
                        <div style="font-size:0.93rem;color:#334155;">{escape(item.definition)}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

    ex_col, term_col = st.columns(2, gap="large")
    with ex_col:
        st.markdown("#### Examples")
        if notes.examples:
            for ex in notes.examples:
                st.markdown(f"- {ex}")
        else:
            st.caption("No explicit examples were mentioned in this lecture.")

    with term_col:
        st.markdown("#### Technical Terminology")
        if notes.technical_terminology:
            st.markdown(
                "".join(render_badge(t) for t in notes.technical_terminology),
                unsafe_allow_html=True,
            )

    st.markdown(
        f"""
        <div class="vn-card">
            <h4 style="margin-top:0;color:#047857;">Conclusion</h4>
            <p style="margin-bottom:0;color:#1E293B;">{escape(notes.conclusion)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Keyword & Definition Extraction Cards
    if keywords:
        st.divider()
        st.markdown("### Extracted Keywords, Definitions & Formulas")

        if keywords.keywords:
            st.markdown("**Core Keywords**")
            st.markdown(
                "".join(render_badge(kw, "green") for kw in keywords.keywords),
                unsafe_allow_html=True,
            )

        if keywords.important_names_and_concepts:
            st.markdown("**Important Names & Concepts**")
            st.markdown(
                "".join(render_badge(nc, "amber") for nc in keywords.important_names_and_concepts),
                unsafe_allow_html=True,
            )

        if keywords.technical_terms:
            st.markdown("**Technical Terms & Definitions**")
            t_cols = st.columns(2)
            for idx, td in enumerate(keywords.technical_terms):
                with t_cols[idx % 2]:
                    st.markdown(
                        f"""
                        <div class="vn-card">
                            <div style="display:flex;justify-content:space-between;align-items:center;">
                                <span style="font-weight:700;color:#0F172A;">{escape(td.term)}</span>
                                {render_badge(td.category)}
                            </div>
                            <div style="font-size:0.92rem;color:#334155;margin-top:0.35rem;">{escape(td.definition)}</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

        if keywords.formulas:
            st.markdown("**Formulas & Equations**")
            for f in keywords.formulas:
                st.markdown(
                    f"""
                    <div class="vn-card">
                        <div style="font-weight:700;color:#B45309;">{escape(f.name)}</div>
                        <div style="font-family:monospace;font-size:1.05rem;color:#0F172A;margin:0.35rem 0;">{escape(f.expression)}</div>
                        <div style="font-size:0.9rem;color:#334155;">{escape(f.explanation)}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
