"""Tests for lecture notes generation, keyword extraction, transcription, and Kannada PDF export."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import fitz  # PyMuPDF
import pytest

from modules.audio_processor import AudioChunk
from modules.keyword_extractor import (
    ExtractedDefinition,
    ExtractedKnowledge,
    FormulaItem,
    extract_keywords_and_definitions,
)
from modules.pdf_generator import generate_lecture_notes_pdf, generate_transcript_txt
from modules.summarizer import (
    DefinitionItem,
    LectureNotes,
    SummarizerError,
    TopicSection,
    generate_lecture_notes,
)
from modules.transcription import detect_transcript_language, transcribe_audio_chunks


def _sample_notes() -> LectureNotes:
    return LectureNotes(
        lecture_title="ಯಂತ್ರ ಕಲಿಕೆ ಪರಿಚಯ — Introduction to Machine Learning",
        short_overview="This lecture introduces supervised learning and gradient descent in English and Kannada (ಯಂತ್ರ ಕಲಿಕೆ).",
        main_topics=["Supervised Learning", "Gradient Descent (ಗ್ರೇಡಿಯಂಟ್ ಡಿಸೆಂಟ್)"],
        detailed_explanations=[
            TopicSection(
                topic="Supervised Learning",
                explanation="Models learn a mapping from inputs X to outputs y using labeled examples.",
            )
        ],
        important_definitions=[
            DefinitionItem(
                term="Gradient Descent",
                definition="An iterative optimization algorithm to minimize a loss function.",
            )
        ],
        key_points=["Training data requires labels.", "Learning rate controls step size."],
        technical_terminology=["Supervised Learning", "Loss Function", "Learning Rate"],
        examples=["Predicting house prices from square footage."],
        conclusion="Machine learning generalizes patterns from data to unseen inputs.",
    )


def _sample_keywords() -> ExtractedKnowledge:
    return ExtractedKnowledge(
        keywords=["Machine Learning", "Gradient Descent", "ಯಂತ್ರ ಕಲಿಕೆ"],
        technical_terms=[
            ExtractedDefinition(
                term="Loss Function",
                definition="Measures prediction error.",
                category="Technical Term",
            )
        ],
        formulas=[
            FormulaItem(
                name="Weight Update",
                expression="w = w - α * ∇L(w)",
                explanation="Updates parameters opposite to the gradient.",
            )
        ],
        important_names_and_concepts=["Supervised Learning", "Linear Regression"],
    )


def test_generate_lecture_notes_mocked(monkeypatch):
    sample = _sample_notes()
    mock_client = MagicMock()
    mock_client.interactions.create.return_value = SimpleNamespace(
        output_text=sample.model_dump_json()
    )
    monkeypatch.setattr("modules.summarizer.get_gemini_client", lambda key=None: mock_client)

    result = generate_lecture_notes(
        "Today we discuss machine learning and gradient descent.",
        summary_length="Detailed",
        language_label="English",
    )
    assert result.lecture_title == sample.lecture_title
    assert len(result.important_definitions) == 1
    mock_client.interactions.create.assert_called_once()


def test_generate_lecture_notes_rejects_empty():
    with pytest.raises(SummarizerError, match="empty"):
        generate_lecture_notes("   ")


def test_extract_keywords_mocked(monkeypatch):
    sample_kw = _sample_keywords()
    mock_client = MagicMock()
    mock_client.interactions.create.return_value = SimpleNamespace(
        output_text=sample_kw.model_dump_json()
    )
    monkeypatch.setattr("modules.keyword_extractor.get_gemini_client", lambda key=None: mock_client)

    res = extract_keywords_and_definitions("Gradient descent minimizes loss w = w - alpha * grad.")
    assert "Machine Learning" in res.keywords
    assert len(res.formulas) == 1


def test_detect_transcript_language():
    assert "English" in detect_transcript_language("Today we study neural networks and backpropagation.")
    assert "Kannada" in detect_transcript_language("ಇಂದು ನಾವು ಯಂತ್ರ ಕಲಿಕೆ ಬಗ್ಗೆ ಕಲಿಯೋಣ.")
    assert "Mixed" in detect_transcript_language("ಇಂದು ನಾವು Machine Learning ಮತ್ತು Neural Networks ಬಗ್ಗೆ ಕಲಿಯೋಣ.")


def test_transcribe_audio_chunks_primary_mocked(monkeypatch):
    mock_client = MagicMock()
    mock_client.interactions.create.return_value = SimpleNamespace(
        output_text="Welcome to today's lecture on AI.",
        steps=[],
    )
    monkeypatch.setattr("modules.transcription.get_gemini_client", lambda key=None: mock_client)

    chunk = AudioChunk(
        data=b"RIFF\x00\x00\x00\x00WAVEfmt ",
        mime_type="audio/wav",
        extension=".wav",
        chunk_index=0,
        total_chunks=1,
        start_offset_seconds=0.0,
        duration_seconds=1.0,
    )
    res = transcribe_audio_chunks([chunk], language_mode="auto")
    assert "Welcome to today's lecture" in res.text
    assert res.detected_language == "English"
    assert not res.fallback_used


def test_transcribe_audio_chunks_fallback_on_unavailable_model(monkeypatch):
    def fake_interactions_create(**kwargs):
        if kwargs.get("model") == "gemini-3.5-transcribe":
            raise RuntimeError("404 NOT_FOUND: model gemini-3.5-transcribe is not supported")
        return SimpleNamespace(
            output_text='{"detected_language": "Kannada + English", "transcript": "ಇಂದು ನಾವು AI ಕಲಿಯೋಣ.", "segments": []}'
        )

    mock_client = MagicMock()
    mock_client.interactions.create.side_effect = fake_interactions_create
    monkeypatch.setattr("modules.transcription.get_gemini_client", lambda key=None: mock_client)

    chunk = AudioChunk(
        data=b"RIFF\x00\x00\x00\x00WAVEfmt ",
        mime_type="audio/wav",
        extension=".wav",
        chunk_index=0,
        total_chunks=1,
        start_offset_seconds=0.0,
        duration_seconds=1.0,
    )
    res = transcribe_audio_chunks([chunk], language_mode="auto")
    assert res.fallback_used is True
    assert res.model_used == "gemini-4-hydrogen"
    assert "gemini-3.5-transcribe" in res.fallback_notice
    assert "ಇಂದು ನಾವು AI ಕಲಿಯೋಣ." in res.text


def test_pdf_export_renders_kannada_and_english():
    notes = _sample_notes()
    keywords = _sample_keywords()
    pdf_bytes = generate_lecture_notes_pdf(
        notes=notes,
        language="Kannada + English (Mixed)",
        keywords=keywords,
        transcript="ಇಂದು ನಾವು Machine Learning ಕಲಿಯೋಣ.",
    )
    assert pdf_bytes.startswith(b"%PDF")

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    full_text = "\n".join(page.get_text() for page in doc)
    assert "Introduction to Machine Learning" in full_text
    assert "ಯಂತ್ರ ಕಲಿಕೆ" in full_text
    assert doc.page_count >= 1


def test_transcript_txt_export():
    txt_bytes = generate_transcript_txt(
        transcript="ಇಂದು ನಾವು ಕಲಿಯೋಣ.",
        title="Kannada Lecture",
        language="Kannada (kn-IN)",
    )
    decoded = txt_bytes.decode("utf-8")
    assert "Kannada Lecture" in decoded
    assert "ಇಂದು ನಾವು ಕಲಿಯೋಣ." in decoded
