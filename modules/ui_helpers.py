"""Shared Streamlit session state, styling, and helper functions."""

from __future__ import annotations

from html import escape
from typing import Optional

import streamlit as st

from config import load_config
from modules.database import LectureRecord, init_db
from modules.keyword_extractor import ExtractedKnowledge
from modules.quiz_generator import QuizSet
from modules.summarizer import LectureNotes

NAV_ITEMS = [
    "Dashboard",
    "New Transcription",
    "My Notes",
    "Quiz Generator",
    "History",
    "Settings",
]


def inject_custom_css() -> None:
    """Apply clean light-mode styling with rounded cards, subtle gradients, and shadows."""
    st.markdown(
        """
        <style>
        .stApp {
            background: radial-gradient(circle at top right, #EEF2FF 0%, #F8FAFC 45%, #F1F5F9 100%);
            color: #0F172A;
        }
        [data-testid="stSidebar"] {
            background: linear-gradient(180deg, #FFFFFF 0%, #F8FAFC 100%);
            border-right: 1px solid #E2E8F0;
        }
        .vn-card {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 14px;
            padding: 1.15rem 1.3rem;
            box-shadow: 0 4px 16px rgba(15, 23, 42, 0.05);
            margin-bottom: 0.9rem;
            transition: border-color 0.2s ease, box-shadow 0.2s ease;
        }
        .vn-card:hover {
            border-color: rgba(79, 70, 229, 0.45);
            box-shadow: 0 6px 20px rgba(79, 70, 229, 0.08);
        }
        .vn-metric-value {
            font-size: 2rem;
            font-weight: 700;
            color: #0F172A;
            line-height: 1.15;
        }
        .vn-metric-label {
            font-size: 0.85rem;
            color: #64748B;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            margin-bottom: 0.35rem;
        }
        .vn-badge {
            display: inline-block;
            padding: 0.22rem 0.65rem;
            border-radius: 999px;
            font-size: 0.78rem;
            font-weight: 600;
            background: #EEF2FF;
            color: #4338CA;
            border: 1px solid #C7D2FE;
            margin-right: 0.4rem;
            margin-bottom: 0.35rem;
        }
        .vn-badge-green {
            background: #ECFDF5;
            color: #047857;
            border-color: #A7F3D0;
        }
        .vn-badge-amber {
            background: #FFFBEB;
            color: #B45309;
            border-color: #FDE68A;
        }
        .vn-hero {
            background: linear-gradient(135deg, #EEF2FF 0%, #FFFFFF 100%);
            border: 1px solid #C7D2FE;
            border-radius: 16px;
            padding: 1.4rem 1.6rem;
            margin-bottom: 1.25rem;
            box-shadow: 0 6px 24px rgba(79, 70, 229, 0.08);
        }
        .vn-hero h1 {
            margin: 0;
            font-size: 1.85rem;
            font-weight: 700;
            color: #1E1B4B;
        }
        .vn-hero p {
            margin: 0.4rem 0 0 0;
            color: #475569;
            font-size: 0.98rem;
        }
        .stButton > button {
            border-radius: 10px;
            font-weight: 600;
            transition: all 0.15s ease;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def init_session_state() -> None:
    """Initialize all expected session state keys safely."""
    init_db()
    defaults = {
        "nav_page": "Dashboard",
        "api_key_override": "",
        "active_lecture_id": None,
        "lecture_title": "Untitled Lecture",
        "uploaded_filename": "",
        "audio_bytes": None,
        "audio_mime": "audio/wav",
        "transcript": "",
        "detected_language": "",
        "transcription_duration": 0.0,
        "transcription_model_used": "",
        "fallback_notice": "",
        "word_timestamps": [],
        "notes": None,
        "summary_length": "Medium",
        "keywords": None,
        "quiz": None,
        "quiz_answers": {},
        "quiz_submitted": False,
        "confirm_delete_id": None,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def get_active_api_key() -> Optional[str]:
    override = st.session_state.get("api_key_override", "")
    return override if override else None


def load_record_into_session(record: LectureRecord) -> None:
    """Load a saved SQLite LectureRecord into active session state."""
    st.session_state.active_lecture_id = record.id
    st.session_state.lecture_title = record.lecture_title
    st.session_state.uploaded_filename = record.uploaded_filename
    st.session_state.transcript = record.transcript
    st.session_state.detected_language = record.detected_language
    st.session_state.audio_bytes = None
    st.session_state.word_timestamps = []
    st.session_state.fallback_notice = ""

    st.session_state.notes = (
        LectureNotes.model_validate_json(record.notes_json) if record.notes_json else None
    )
    st.session_state.keywords = (
        ExtractedKnowledge.model_validate_json(record.keywords_json)
        if record.keywords_json
        else None
    )
    st.session_state.quiz = (
        QuizSet.model_validate_json(record.quiz_json) if record.quiz_json else None
    )
    st.session_state.quiz_answers = {}
    st.session_state.quiz_submitted = False


def render_badge(label: str, variant: str = "default") -> str:
    cls = "vn-badge"
    if variant == "green":
        cls += " vn-badge-green"
    elif variant == "amber":
        cls += " vn-badge-amber"
    return f'<span class="{cls}">{escape(label)}</span>'


def render_metric_card(label: str, value: int | str, subtitle: str = "") -> None:
    sub_html = f'<div style="font-size:0.82rem;color:#64748B;margin-top:0.25rem;">{escape(subtitle)}</div>' if subtitle else ""
    st.markdown(
        f"""
        <div class="vn-card">
            <div class="vn-metric-label">{escape(label)}</div>
            <div class="vn-metric-value">{escape(str(value))}</div>
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )
